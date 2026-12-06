"""Field Semantic Profile & Evidence Pack (SQLite Source of Truth -> Per-Dataset JSON View).

Grounded in WQB community empirical references:
  * forum_42335133087127: Producer -> Verifier semantic grouping (4-9 economic categories,
    strict 0-missing / 0-duplicate / 0-fabricated field_id verification).
  * forum_40272635231127 & forum_45126006645143 & forum_37581194344215:
    Distinguish cross-sectional `coverage` from time-series `dateCoverage`;
    field-level `coverage == 0` means UNKNOWN (retain, do not drop);
    VECTOR `dateCoverage` may overestimate active days.
  * forum_42451774058007: Crowding tier + dataset-relative crowding percentile.
  * forum_43623479962007: Compact Field Evidence Pack handoff (facts & pitfalls only;
    never pre-prescribe static operator chains that cause homogeneous alphas).
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.core.task_exchange import atomic_write_text

REPO_ROOT = PACKAGE_ROOT.parent
DEFAULT_DB_PATH = PACKAGE_ROOT / "data" / "wqb_state.db"
DEFAULT_PROFILES_DIR = REPO_ROOT / "data" / "field_profiles"


def _classify_coverage_regime(
    coverage: float | None,
    date_coverage: float | None,
    field_type: str,
) -> tuple[str, list[str]]:
    """Classify (coverage, dateCoverage) into actionable regimes without dropping cov==0."""
    pitfalls: list[str] = []
    ft = str(field_type or "MATRIX").strip().upper()
    if ft == "VECTOR":
        pitfalls.append("VECTOR field: wrap with vec_*() BEFORE any ts_*/group_*/rank op")
        if date_coverage is not None:
            pitfalls.append(
                "VECTOR dateCoverage may overestimate active days (broker1 trap); verify non-zero days"
            )
    if coverage is None or coverage <= 0.0:
        pitfalls.append("field-level coverage<=0 means unmeasured/unknown (retain and probe, do not drop)")
        return "unknown_probe_needed", pitfalls
    dc = date_coverage if (date_coverage is not None and date_coverage > 0.0) else None
    if coverage >= 0.70 and (dc is None or dc >= 0.80):
        return "core_daily", pitfalls
    if coverage < 0.70 and (dc is None or dc >= 0.80):
        pitfalls.append("Low cross-sectional coverage: consider ts_backfill or event-driven gating")
        return "event_sparse", pitfalls
    if coverage >= 0.70 and dc is not None and dc < 0.80:
        pitfalls.append("Low dateCoverage (<0.80): check 5Y+ active span and avoid short ts_delta(x, 5)")
        return "periodic_full", pitfalls
    pitfalls.append("Sparse in both cross-section and time: probe active years before committing legs")
    return "sparse_both", pitfalls


def _classify_crowding_tier(user_count: int | None, alpha_count: int | None) -> str:
    """Crowding tier based on platform userCount / alphaCount (crowded checked FIRST)."""
    if alpha_count is not None and alpha_count > 200:
        return "crowded"
    if user_count is not None and user_count == 0 and (alpha_count is None or alpha_count == 0):
        return "virgin"
    if (
        user_count is not None and user_count < 10
        and (alpha_count is None or alpha_count < 30)
    ):
        return "low"
    if alpha_count is not None and alpha_count < 30 and user_count is None:
        return "low"
    if alpha_count is not None or user_count is not None:
        return "medium"
    return "unknown"


def _compute_crowding_percentiles(fields_map: dict[str, dict[str, Any]]) -> None:
    """Annotate each field with dataset-relative `crowding_pct` (0=least crowded, 100=most)."""
    scored = [
        (fid, int(info["alpha_count"]))
        for fid, info in fields_map.items()
        if info.get("alpha_count") is not None
    ]
    if not scored:
        return
    if len(scored) == 1:
        fields_map[scored[0][0]]["crowding_pct"] = 0.0
        return
    vals = sorted(v for _, v in scored)
    denom = float(len(vals) - 1)
    for fid, ac in scored:
        # Mid-rank percentile among dataset peers
        lo = vals.index(ac)
        hi = len(vals) - 1 - vals[::-1].index(ac)
        pct = round(((lo + hi) / 2.0) / denom * 100.0, 1)
        fields_map[fid]["crowding_pct"] = pct


def _extract_date_coverage(row: dict[str, Any]) -> float | None:
    dc = row.get("date_coverage")
    if dc is not None:
        try:
            return float(dc)
        except (TypeError, ValueError):
            pass
    raw = row.get("raw_json")
    if raw:
        try:
            obj = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(obj, dict) and obj.get("dateCoverage") is not None:
                return float(obj["dateCoverage"])
        except (ValueError, TypeError):
            pass
    return None


def _load_banned_fields(conn: sqlite3.Connection, region: str, delay: int) -> set[str]:
    """Read active 90-day banned field ids from SQLite if the ban table exists."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    banned: set[str] = set()
    for tbl in ("fields_banned", "field_bans", "banned_fields"):
        if tbl not in tables:
            continue
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
        if "field_id" not in cols:
            continue
        try:
            if {"region", "delay"}.issubset(cols):
                rows = conn.execute(
                    f"SELECT field_id FROM {tbl} WHERE UPPER(region)=? AND delay=?",
                    (region.upper(), int(delay)),
                ).fetchall()
            else:
                rows = conn.execute(f"SELECT field_id FROM {tbl}").fetchall()
            banned.update(str(r[0]).strip() for r in rows if r and r[0])
        except sqlite3.Error:
            continue
    return banned


def profile_path_for(
    region: str,
    delay: int,
    universe: str,
    dataset_id: str,
    *,
    out_dir: str | Path | None = None,
) -> Path:
    base = Path(out_dir) if out_dir else DEFAULT_PROFILES_DIR
    scope_dir = f"{region.strip().upper()}_{int(delay)}_{universe.strip().upper()}"
    return base / scope_dir / f"{dataset_id.strip()}.json"


def export_dataset_profile(
    *,
    region: str,
    delay: int,
    universe: str,
    dataset_id: str,
    db_path: str | Path | None = None,
    out_dir: str | Path | None = None,
    instrument_type: str = "EQUITY",
    probe_items: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Export one dataset's Field Evidence Pack JSON from SQLite `datafields_cache`."""
    db = Path(db_path) if db_path else DEFAULT_DB_PATH
    if not db.is_file():
        raise FileNotFoundError(f"datafields_cache SQLite DB not found: {db}")

    reg = region.strip().upper()
    univ = universe.strip().upper()
    inst = instrument_type.strip().upper()
    dly = int(delay)
    ds = dataset_id.strip()

    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        cols = {r[1] for r in conn.execute("PRAGMA table_info(datafields_cache)").fetchall()}
        dc_expr = "date_coverage" if "date_coverage" in cols else "NULL AS date_coverage"
        rows = conn.execute(
            f"""
            SELECT field_id, field_type, coverage, {dc_expr}, description, category,
                   user_count, alpha_count, pyramid_multiplier, raw_json
            FROM datafields_cache
            WHERE region = ? AND delay = ? AND universe = ? AND instrument_type = ? AND dataset_id = ?
            ORDER BY field_id ASC
            """,
            (reg, dly, univ, inst, ds),
        ).fetchall()
        banned_ids = _load_banned_fields(conn, reg, dly)

    if not rows:
        raise ValueError(
            f"No fields found in datafields_cache for {reg}/{dly}/{univ}/{ds}. "
            f"Run `wqb state sync-fields --targets {reg}/{dly}/{univ}` first."
        )

    out_path = profile_path_for(reg, dly, univ, ds, out_dir=out_dir)
    existing_categories: list[dict[str, Any]] = []
    if out_path.is_file():
        try:
            old_doc = json.loads(out_path.read_text(encoding="utf-8-sig"))
            if isinstance(old_doc, dict) and isinstance(old_doc.get("categories"), list):
                existing_categories = old_doc["categories"]
        except (OSError, ValueError):
            existing_categories = []

    fields_map: dict[str, dict[str, Any]] = {}
    matrix_cnt = 0
    vector_cnt = 0
    blue_ocean_cnt = 0
    banned_cnt = 0
    probes = probe_items or {}

    for r in rows:
        rd = dict(r)
        fid = str(rd["field_id"]).strip()
        ftype = str(rd.get("field_type") or "MATRIX").strip().upper()
        if ftype == "VECTOR":
            vector_cnt += 1
        else:
            matrix_cnt += 1
        cov = float(rd["coverage"]) if rd.get("coverage") is not None else None
        dc = _extract_date_coverage(rd)
        uc = int(rd["user_count"]) if rd.get("user_count") is not None else None
        ac = int(rd["alpha_count"]) if rd.get("alpha_count") is not None else None

        regime, pitfalls = _classify_coverage_regime(cov, dc, ftype)
        crowding = _classify_crowding_tier(uc, ac)
        is_banned = fid in banned_ids
        if is_banned:
            banned_cnt += 1
            pitfalls.append("90-day banned field: do not use in new alphas")
        if crowding in {"virgin", "low"} and not is_banned:
            blue_ocean_cnt += 1

        entry: dict[str, Any] = {
            "type": ftype,
            "description": str(rd.get("description") or "").strip(),
            "category": str(rd.get("category") or "").strip(),
            "coverage": cov,
            "date_coverage": dc,
            "coverage_regime": regime,
            "crowding_tier": crowding,
            "is_virgin": crowding == "virgin",
            "crowding_pct": None,
            "user_count": uc,
            "alpha_count": ac,
            "pyramid_multiplier": rd.get("pyramid_multiplier"),
            "banned": is_banned,
            "vector_wrap_required": ftype == "VECTOR",
            "pitfalls": pitfalls,
        }
        if fid in probes:
            p = probes[fid]
            entry["probe_stats"] = {
                "nonzero_coverage": p.get("nonzero_coverage"),
                "update_frequency": p.get("update_frequency"),
                "negative_ratio": p.get("negative_ratio"),
            }
        fields_map[fid] = entry

    _compute_crowding_percentiles(fields_map)

    taxonomy_stale = False
    if existing_categories:
        stale_errs = validate_field_taxonomy(
            set(fields_map.keys()), {"categories": existing_categories}
        )
        taxonomy_stale = bool(stale_errs)

    profile = {
        "schema_version": "1.1",
        "scope": {
            "region": reg,
            "delay": dly,
            "universe": univ,
            "instrument_type": inst,
            "dataset_id": ds,
        },
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {
            "total_fields": len(fields_map),
            "matrix_count": matrix_cnt,
            "vector_count": vector_cnt,
            "blue_ocean_count": blue_ocean_cnt,
            "banned_count": banned_cnt,
            "has_taxonomy": bool(existing_categories) and not taxonomy_stale,
            "taxonomy_stale": taxonomy_stale,
        },
        "categories": existing_categories,
        "fields": fields_map,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out_path, json.dumps(profile, ensure_ascii=False, indent=2))
    return {"ok": True, "profile_path": str(out_path), "summary": profile["summary"]}


def validate_field_taxonomy(
    raw_field_ids: set[str],
    taxonomy: dict[str, Any],
    *,
    max_categories: int = 9,
) -> list[str]:
    """Deterministic Verifier (forum_42335133087127): 0 missing, 0 duplicate, 0 fabricated ids."""
    errors: list[str] = []
    if not isinstance(taxonomy, dict):
        return ["taxonomy JSON must be an object with a `categories` list"]
    cats = taxonomy.get("categories")
    if not isinstance(cats, list) or not cats:
        return ["taxonomy `categories` must be a non-empty list"]
    if len(cats) > max_categories:
        errors.append(f"too many categories ({len(cats)} > {max_categories})")

    seen: set[str] = set()
    duplicates: set[str] = set()
    unknown: set[str] = set()

    for idx, cat in enumerate(cats):
        if not isinstance(cat, dict):
            errors.append(f"category #{idx} must be an object")
            continue
        name = str(cat.get("name") or "").strip()
        meaning = str(cat.get("economic_meaning") or "").strip()
        fids = cat.get("field_ids")
        if not name:
            errors.append(f"category #{idx} missing `name`")
        if len(meaning) < 8:
            errors.append(f"category #{idx} ({name or 'unnamed'}) missing meaningful `economic_meaning`")
        if not isinstance(fids, list) or not fids:
            errors.append(f"category #{idx} ({name or 'unnamed'}) must have non-empty `field_ids`")
            continue
        for raw_fid in fids:
            fid = str(raw_fid).strip()
            if fid not in raw_field_ids:
                unknown.add(fid)
            elif fid in seen:
                duplicates.add(fid)
            else:
                seen.add(fid)

    missing = raw_field_ids - seen
    if missing:
        errors.append(f"missing {len(missing)} field(s): {', '.join(sorted(missing)[:10])}")
    if duplicates:
        errors.append(f"duplicate {len(duplicates)} field(s): {', '.join(sorted(duplicates)[:10])}")
    if unknown:
        errors.append(f"unknown/fabricated {len(unknown)} field(s): {', '.join(sorted(unknown)[:10])}")
    return errors


def merge_field_taxonomy(
    profile_path: str | Path,
    taxonomy_path: str | Path,
) -> dict[str, Any]:
    """Validate Producer/Verifier taxonomy JSON and merge into the dataset profile JSON."""
    pp = Path(profile_path)
    tp = Path(taxonomy_path)
    profile = json.loads(pp.read_text(encoding="utf-8-sig"))
    taxonomy = json.loads(tp.read_text(encoding="utf-8-sig"))
    raw_ids = set((profile.get("fields") or {}).keys())

    errors = validate_field_taxonomy(raw_ids, taxonomy)
    if errors:
        return {"ok": False, "errors": errors}

    profile["categories"] = taxonomy["categories"]
    if isinstance(profile.get("summary"), dict):
        profile["summary"]["has_taxonomy"] = True
        profile["summary"]["taxonomy_stale"] = False
        profile["summary"]["category_count"] = len(taxonomy["categories"])
    atomic_write_text(pp, json.dumps(profile, ensure_ascii=False, indent=2))
    return {
        "ok": True,
        "profile_path": str(pp),
        "categories": len(taxonomy["categories"]),
        "fields_covered": len(raw_ids),
    }


def read_profile_slice(
    profile_path: str | Path,
    *,
    category: str | None = None,
    crowding: str | None = None,
    fallback_limit: int = 30,
) -> dict[str, Any]:
    """Context-safe two-stage reader: directory first, then targeted slice.

    When a dataset has no taxonomy yet (e.g. small dataset <=25 fields or pre-grouping),
    gracefully returns a compact list of up to `fallback_limit` non-banned fields sorted
    by dataset-relative crowding percentile so miners are never dead-ended.
    """
    pp = Path(profile_path)
    profile = json.loads(pp.read_text(encoding="utf-8-sig"))
    fields_map: dict[str, dict[str, Any]] = profile.get("fields") or {}
    cats: list[dict[str, Any]] = profile.get("categories") or []

    if not category and not crowding:
        if cats:
            return {
                "scope": profile.get("scope"),
                "summary": profile.get("summary"),
                "categories": [
                    {
                        "name": c.get("name"),
                        "economic_meaning": c.get("economic_meaning"),
                        "recommended_pairs": c.get("recommended_pairs", []),
                        "field_count": len(c.get("field_ids") or []),
                    }
                    for c in cats
                ],
            }
        # Graceful fallback when taxonomy is absent: compact sorted preview
        ordered = sorted(
            (
                (fid, info)
                for fid, info in fields_map.items()
                if not info.get("banned")
            ),
            key=lambda kv: (
                kv[1].get("crowding_pct") if kv[1].get("crowding_pct") is not None else 101.0,
                kv[0],
            ),
        )
        sliced = ordered[: max(1, int(fallback_limit))]
        return {
            "scope": profile.get("scope"),
            "summary": profile.get("summary"),
            "fallback_mode": "no_taxonomy_sorted_by_crowding",
            "truncated": len(ordered) > len(sliced),
            "fields": {
                fid: {
                    "type": info.get("type"),
                    "description": info.get("description"),
                    "coverage_regime": info.get("coverage_regime"),
                    "crowding_tier": info.get("crowding_tier"),
                    "crowding_pct": info.get("crowding_pct"),
                    "pitfalls": info.get("pitfalls", []),
                }
                for fid, info in sliced
            },
        }

    selected_ids: list[str]
    selected_cat_meta: dict[str, Any] | None = None
    if category:
        target = category.strip().lower()
        match = next((c for c in cats if str(c.get("name") or "").strip().lower() == target), None)
        if match is None:
            match = next((c for c in cats if target in str(c.get("name") or "").strip().lower()), None)
        if match is None:
            raise KeyError(
                f"Category {category!r} not found. Available: {[c.get('name') for c in cats]}"
            )
        selected_cat_meta = match
        selected_ids = [str(f) for f in (match.get("field_ids") or []) if str(f) in fields_map]
    else:
        selected_ids = sorted(fields_map.keys())

    if crowding:
        tier = crowding.strip().lower()
        selected_ids = [
            fid for fid in selected_ids
            if str(fields_map[fid].get("crowding_tier") or "").lower() == tier
        ]

    return {
        "scope": profile.get("scope"),
        "category": selected_cat_meta,
        "matched_count": len(selected_ids),
        "fields": {fid: fields_map[fid] for fid in selected_ids},
    }


__all__ = [
    "DEFAULT_PROFILES_DIR",
    "export_dataset_profile",
    "merge_field_taxonomy",
    "profile_path_for",
    "read_profile_slice",
    "validate_field_taxonomy",
]
