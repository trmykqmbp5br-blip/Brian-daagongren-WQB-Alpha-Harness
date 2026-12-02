"""Continuous 300s-locked ProdCorr Audit Daemon with:
  0. A2 TTL re-queue: a ProdCorr older than ``correlation.prod_corr_ttl_hours`` (24h)
     goes back in the queue below untested candidates, so nothing is stranded in Tier B
  1. FailureCooldown persistence (avoids hammering transient failing IDs)
  2. Opt-in known ProdCorr backfill from config/known_prodcorr.json
  3. Local daily-increment SelfCorr > prune_corr_threshold (default 0.85) pre-pruning
     so 300s official ProdCorr slots are never wasted on near-duplicate tail variants.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from wqb_harness.core.config import DEFAULT_DATA_DIR, PACKAGE_ROOT, load_settings
from wqb_harness.core.corr_policy import pc_hard_max, pc_ttl_hours
from wqb_harness.core.local_corr import (
    compute_local_self_corr_stats,
    evaluate_local_corr_dual_mode,
)
from wqb_harness.pipelines.payout_common import (
    extract_fields,
    make_storage_and_adapter,
    normalize_margin_bps,
    resolve_db_path,
)

logger = logging.getLogger("wqb_harness.prodcorr_daemon")

KNOWN_PRODCORR_PATH = PACKAGE_ROOT / "config" / "known_prodcorr.json"


def load_known_prodcorr(path: Path | None = None) -> dict[str, float]:
    """Load verified ProdCorr records from config/known_prodcorr.json."""
    target = path or KNOWN_PRODCORR_PATH
    if not target.is_file():
        return {}
    raw = json.loads(target.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        if "values" in raw and isinstance(raw["values"], dict):
            raw = raw["values"]
        elif "known_prodcorr" in raw and isinstance(raw["known_prodcorr"], dict):
            raw = raw["known_prodcorr"]
        return {str(k): float(v) for k, v in raw.items() if isinstance(v, (int, float))}
    return {}


class FailureCooldown:
    """Persistent per-alpha cooldown store for transient ProdCorr check failures."""

    def __init__(self, path: str | Path, *, cooldown_s: float = 3600.0) -> None:
        self.path = Path(path)
        self.cooldown_s = float(cooldown_s)
        self._data: dict[str, float] = self._load()

    def _load(self) -> dict[str, float]:
        if not self.path.is_file():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {str(k): float(v) for k, v in raw.items()}
        except (OSError, ValueError):
            pass
        return {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data, indent=2), encoding="utf-8")

    def mark_failed(
        self,
        alpha_id: str,
        *,
        now: float | None = None,
        reason: str | None = None,
    ) -> int:
        """Record a failed ProdCorr check; returns the consecutive-failure count.

        A3: consecutive failures matter because they separate transient 429s from an
        alpha whose ProdCorr simply never resolves - the latter must eventually stop
        consuming the scarce 300s lock (KB 45026356255767).
        """
        ts = time.time() if now is None else float(now)
        key = str(alpha_id)
        prev = self._data.get(key)
        if isinstance(prev, dict):
            fails = int(prev.get("fails", 0)) + 1
        else:
            fails = 1 if prev is not None else 1
        self._data[key] = {
            "ts": ts,
            "fails": fails,
            "last_reason": (str(reason)[:200] if reason else None),
        }
        self._save()
        return fails

    def _entry(self, alpha_id: str) -> tuple[float, int, str | None]:
        raw = self._data.get(str(alpha_id))
        if isinstance(raw, dict):
            try:
                return (
                    float(raw.get("ts") or 0.0),
                    int(raw.get("fails") or 1),
                    (str(raw["last_reason"]) if raw.get("last_reason") else None),
                )
            except (TypeError, ValueError):
                return 0.0, 1, None
        if isinstance(raw, (int, float)):
            # Legacy flat-timestamp entries written before A3.
            return float(raw), 1, None
        return 0.0, 0, None

    def failure_count(self, alpha_id: str) -> int:
        """How many consecutive ProdCorr checks failed for this alpha."""
        return self._entry(alpha_id)[1]

    def should_abandon(self, alpha_id: str, *, max_failures: int = 5) -> bool:
        """True once an alpha has failed too often to be worth another 300s slot."""
        if max_failures <= 0:
            return False
        return self._entry(alpha_id)[1] >= int(max_failures)

    def is_cooling(self, alpha_id: str, *, now: float | None = None) -> bool:
        ts, _fails, _reason = self._entry(alpha_id)
        if ts <= 0.0:
            return False
        cur = time.time() if now is None else float(now)
        return (cur - ts) < self.cooldown_s


def _parse_pnl(raw: str | None) -> dict[str, float]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items() if v is not None}
    except Exception:
        return {}
    return {}


def _load_checked_reference_pnls(
    db_path: Path, region: str, *, pc_ceiling: float = 0.70
) -> tuple[dict[str, dict[str, float]], dict[str, tuple[float, dict[str, float]]]]:
    failed_pnls: dict[str, dict[str, float]] = {}
    passed_info: dict[str, tuple[float, dict[str, float]]] = {}
    con = sqlite3.connect(str(db_path))
    try:
        rows = con.execute(
            """
            SELECT alpha_id, sharpe, prod_corr, pnl_json
            FROM alphas_record
            WHERE region = ?
              AND fail_ra_count = 0
              AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE', 'QUICK_PROMOTED')
              AND prod_corr IS NOT NULL
              AND alpha_id IS NOT NULL
              AND pnl_json IS NOT NULL
            """,
            (region.upper(),),
        ).fetchall()
    finally:
        con.close()

    for aid, sh, pc, pnl_raw in rows:
        pnl = _parse_pnl(pnl_raw)
        if not pnl:
            continue
        if float(pc) >= float(pc_ceiling):
            failed_pnls[str(aid)] = pnl
        else:
            passed_info[str(aid)] = (float(sh or 0.0), pnl)
    return failed_pnls, passed_info


def _candidate_fields(cand: dict[str, Any]) -> set[str]:
    try:
        return set(extract_fields(str(cand.get("expression") or "")))
    except Exception:
        return set()


def _hits_crowded_fields(cand: dict[str, Any], crowded_fields: dict[str, Any]) -> bool:
    """True when the candidate is built from a known PC-saturated field group (A4)."""
    if not crowded_fields:
        return False
    used = _candidate_fields(cand)
    if not used:
        return False
    for key in crowded_fields:
        group = {f for f in str(key).split("|") if f}
        if group and group.issubset(used):
            return True
    return False


def should_prune_candidate(
    cand: dict[str, Any],
    failed_pnls: dict[str, dict[str, float]],
    passed_info: dict[str, tuple[float, dict[str, float]]],
    *,
    prune_corr_threshold: float = 0.85,
) -> tuple[bool, str]:
    """Prune candidate if local daily-increment SelfCorr > threshold vs known PC-FAIL or superior PC-PASS."""
    cand_pnl = cand.get("pnl") or {}
    if not cand_pnl:
        return False, ""

    if failed_pnls:
        f_stats = compute_local_self_corr_stats(cand_pnl, failed_pnls, pnl_is_cumulative=True)
        if float(f_stats["max_corr"]) > prune_corr_threshold:
            return (
                True,
                f"SelfCorr={f_stats['max_corr']:.3f} > {prune_corr_threshold:.2f} vs PC-FAIL {f_stats['max_alpha_id']}",
            )

    cand_sh = float(cand.get("sharpe", 0.0))
    superior_passed = {
        aid: pnl for aid, (sh, pnl) in passed_info.items() if sh >= cand_sh - 0.02
    }
    if superior_passed:
        p_stats = compute_local_self_corr_stats(cand_pnl, superior_passed, pnl_is_cumulative=True)
        if float(p_stats["max_corr"]) > prune_corr_threshold:
            return (
                True,
                f"SelfCorr={p_stats['max_corr']:.3f} > {prune_corr_threshold:.2f} vs superior PC-PASS {p_stats['max_alpha_id']}",
            )

    return False, ""


def _backfill_known(db_path: Path) -> int:
    known = load_known_prodcorr()
    if not known:
        return 0
    con = sqlite3.connect(str(db_path))
    updated = 0
    try:
        for aid, pc in known.items():
            cur = con.execute(
                "UPDATE alphas_record SET prod_corr = ? WHERE alpha_id = ? AND prod_corr IS NULL",
                (float(pc), aid),
            )
            updated += cur.rowcount
        con.commit()
    finally:
        con.close()
    return updated


def _load_checked_families(db_path: Path, region: str) -> set[str]:
    con = sqlite3.connect(str(db_path))
    try:
        rows = con.execute(
            """
            SELECT DISTINCT COALESCE(NULLIF(family_id, ''), NULLIF(dataset_id, ''), 'default_family')
            FROM alphas_record
            WHERE region = ? AND prod_corr IS NOT NULL
            """,
            (region.upper(),),
        ).fetchall()
    finally:
        con.close()
    return {str(r[0]) for r in rows if r[0]}


def _load_checked_datasets(db_path: Path, region: str) -> set[str]:
    con = sqlite3.connect(str(db_path))
    try:
        rows = con.execute(
            """
            SELECT DISTINCT dataset_id
            FROM alphas_record
            WHERE region = ? AND prod_corr IS NOT NULL
              AND dataset_id IS NOT NULL AND dataset_id != ''
            """,
            (region.upper(),),
        ).fetchall()
    finally:
        con.close()
    return {str(r[0]) for r in rows if r[0]}


def run_daemon(
    *,
    region: str = "DEU",
    min_sharpe: float = 1.50,
    min_fitness: float = 1.15,
    max_checks: int = 40,
    poll_interval: float = 60.0,
    prune_corr_threshold: float = 0.85,
    dry_run: bool = False,
    db_path: str | Path | None = None,
    backfill: bool | None = None,
    config_path: str | Path | None = None,
    once: bool = False,
) -> dict[str, Any]:
    """Run the 300s-locked ProdCorr audit daemon with SelfCorr pre-pruning."""
    cfg = load_settings(config_path)
    pc_cfg = cfg.get("prodcorr_daemon") or {}
    resolved_db = resolve_db_path(dry_run=dry_run, db_path=db_path)
    storage, adapter = make_storage_and_adapter(cfg, dry_run=dry_run, db_path=resolved_db)

    do_backfill = bool(pc_cfg.get("backfill_default", False)) if backfill is None else bool(backfill)
    backfilled = _backfill_known(resolved_db) if do_backfill else 0

    cooldown_s = float(pc_cfg.get("failure_cooldown_s", 3600.0))
    if db_path is not None:
        cooldown_path = resolved_db.parent / "prodcorr_cooldown.json"
    else:
        raw_side = pc_cfg.get("failure_side_table")
        if raw_side:
            p = Path(str(raw_side))
            cooldown_path = p if p.is_absolute() else (PACKAGE_ROOT / p)
        else:
            cooldown_path = resolved_db.parent / "prodcorr_cooldown.json"
    cooldown = FailureCooldown(cooldown_path, cooldown_s=cooldown_s)
    crowded_path = resolved_db.parent / "prodcorr_crowded_families.json"
    crowded_families: dict[str, Any] = {}
    if crowded_path.is_file():
        try:
            crowded_families = dict(json.loads(crowded_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            crowded_families = {}
    crowded_fields_path = resolved_db.parent / "prodcorr_crowded_fields.json"
    crowded_fields: dict[str, Any] = {}
    if crowded_fields_path.is_file():
        try:
            crowded_fields = dict(json.loads(crowded_fields_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            crowded_fields = {}
    # A2: a ProdCorr snapshot is only evidence for one TTL window (default 24h). The
    # old query was ``AND prod_corr IS NULL``, so once a value aged out of Tier A in
    # payout_ranker it was never re-measured and the alpha was stuck in Tier B forever.
    ttl_hours = pc_ttl_hours(cfg)
    ceiling = pc_hard_max(cfg)
    family_rep_only = bool(pc_cfg.get("family_representative_only", True))
    local_corr_mode = str(pc_cfg.get("local_corr_mode", "SELF_ONLY")).upper()
    max_ppac_corr = float(pc_cfg.get("max_ppac_corr", 0.50))
    crowded_field_pc_threshold = float(pc_cfg.get("crowded_field_pc_threshold", 0.85))
    max_pc_failures = int(pc_cfg.get("max_consecutive_failures", 5))

    checked = 0
    passed_70 = 0
    passed_55 = 0
    failed_70 = 0
    pruned = 0
    errors = 0
    skipped_ids: set[str] = set()
    results: list[dict[str, Any]] = []

    while checked < int(max_checks):
        failed_pnls, passed_info = _load_checked_reference_pnls(
            resolved_db, region, pc_ceiling=ceiling
        )
        reg_os_pnls = storage.get_os_pnls(region) if local_corr_mode == "PPA_AND_SELF" else {}
        ppa_os_pnls = storage.get_ppa_pnls(region) if local_corr_mode == "PPA_AND_SELF" else {}
        checked_families = _load_checked_families(resolved_db, region) if family_rep_only else set()
        checked_datasets = _load_checked_datasets(resolved_db, region) if family_rep_only else set()
        # A2: re-queue candidates whose ProdCorr is missing, unstamped, or older than
        # the TTL. Untested candidates sort ahead of expired-but-high-quality ones so a
        # fresh idea never waits behind a re-measurement.
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=float(ttl_hours))).isoformat()
        con = sqlite3.connect(str(resolved_db))
        try:
            rows = con.execute(
                """
                SELECT alpha_id, dataset_id, family_id, expression, sharpe, fitness, turnover, margin, pnl_json
                FROM alphas_record
                WHERE region = ?
                  AND fail_ra_count = 0
                  AND status NOT IN ('QUICK_SIMULATED', 'QUICK_CANDIDATE', 'QUICK_PROMOTED')
                  AND (
                      prod_corr IS NULL
                      OR prod_corr_at IS NULL
                      OR prod_corr_at < ?
                  )
                  AND alpha_id IS NOT NULL
                  AND COALESCE(sharpe, 0) >= ?
                  AND COALESCE(fitness, 0) >= ?
                ORDER BY (prod_corr IS NOT NULL) ASC, (
                    COALESCE(sharpe, 0) * 0.45
                    + COALESCE(fitness, 0) * 0.40
                    + MIN(CASE WHEN ABS(COALESCE(margin, 0)) < 1.0 THEN COALESCE(margin, 0) * 10000.0 ELSE COALESCE(margin, 0) END, 45.0) * 0.015
                ) DESC
                LIMIT 50
                """,
                (region.upper(), cutoff, float(min_sharpe), float(min_fitness)),
            ).fetchall()
        finally:
            con.close()

        eligible: list[dict[str, Any]] = []
        for aid, ds, fam, expr, sh, fit, tvr, mgn, pnl_raw in rows:
            s_aid = str(aid)
            if s_aid in skipped_ids or cooldown.is_cooling(s_aid):
                continue
            if cooldown.should_abandon(s_aid, max_failures=max_pc_failures):
                # A3: this alpha keeps failing its ProdCorr check; stop spending the
                # scarce 300s window on it.
                skipped_ids.add(s_aid)
                logger.info(
                    "[PRODCORR] ABANDONED %s after %d consecutive failures",
                    s_aid,
                    cooldown.failure_count(s_aid),
                )
                continue
            fam_key = str(fam or ds or "default_family")
            cand = {
                "alpha_id": s_aid,
                "dataset_id": str(ds or ""),
                "family_key": fam_key,
                "expression": str(expr or ""),
                "sharpe": float(sh or 0.0),
                "fitness": float(fit or 0.0),
                "turnover": float(tvr or 0.0),
                "margin_bps": normalize_margin_bps(mgn),
                "pnl": _parse_pnl(pnl_raw),
            }
            if local_corr_mode == "PPA_AND_SELF" and cand["pnl"] and (reg_os_pnls or ppa_os_pnls):
                dual = evaluate_local_corr_dual_mode(
                    cand["pnl"],
                    reg_os_pnls,
                    ppa_os_pnls,
                    mode=local_corr_mode,
                    max_ppac_corr=max_ppac_corr,
                )
                if not dual["passed"]:
                    pruned += 1
                    skipped_ids.add(s_aid)
                    logger.info("[PRODCORR] PRUNED %s (%s): %s", s_aid, cand["dataset_id"], "; ".join(dual["reasons"]))
                    continue
            do_prune, reason = should_prune_candidate(
                cand, failed_pnls, passed_info, prune_corr_threshold=prune_corr_threshold
            )
            if do_prune:
                pruned += 1
                skipped_ids.add(s_aid)
                logger.info("[PRODCORR] PRUNED %s (%s): %s", s_aid, cand["dataset_id"], reason)
                continue
            eligible.append(cand)

        chosen: dict[str, Any] | None = None
        if eligible:
            non_crowded = [c for c in eligible if c["family_key"] not in crowded_families]
            pool = non_crowded or eligible
            # A4: ``crowded_fields`` used to be written and never read. An alpha built
            # only from 1-2 fields that already blew past the PC threshold is the most
            # likely next 0.70+ reject (KB 42451774058007: check field occupancy FIRST).
            if crowded_fields:
                uncrowded_fields = [c for c in pool if not _hits_crowded_fields(c, crowded_fields)]
                hit = [c for c in pool if _hits_crowded_fields(c, crowded_fields)]
                for c in hit:
                    c["crowded_field_hit"] = True
                if uncrowded_fields:
                    pool = uncrowded_fields
            if family_rep_only:
                unchecked_ds = [c for c in pool if c["dataset_id"] and c["dataset_id"] not in checked_datasets]
                unchecked_fam = [c for c in pool if c["family_key"] not in checked_families]
                if unchecked_ds:
                    chosen = unchecked_ds[0]
                elif unchecked_fam:
                    chosen = unchecked_fam[0]
                else:
                    chosen = pool[0]
            else:
                chosen = pool[0]

        if chosen is None:
            if once or dry_run:
                break
            time.sleep(float(poll_interval))
            continue

        aid = chosen["alpha_id"]
        try:
            pc = float(adapter.check_prod_correlation(aid))
            con = sqlite3.connect(str(resolved_db))
            try:
                # A2: stamp the observation time so a stale PC can be aged out.
                con.execute(
                    "UPDATE alphas_record SET prod_corr = ?, prod_corr_at = ? WHERE alpha_id = ?",
                    (pc, datetime.now(timezone.utc).isoformat(), aid),
                )
                con.commit()
            finally:
                con.close()
            checked += 1
            if pc < ceiling:
                passed_70 += 1
                if pc < 0.55:
                    passed_55 += 1
            else:
                failed_70 += 1
                crowded_families[chosen["family_key"]] = {
                    "alpha_id": aid,
                    "dataset_id": chosen["dataset_id"],
                    "prod_corr": round(pc, 4),
                }
                try:
                    crowded_path.parent.mkdir(parents=True, exist_ok=True)
                    crowded_path.write_text(json.dumps(crowded_families, indent=2), encoding="utf-8")
                except OSError:
                    pass
                if pc >= crowded_field_pc_threshold and chosen.get("expression"):
                    fids = sorted(extract_fields(chosen["expression"]))
                    if 1 <= len(fids) <= 2:
                        crowded_fields["|".join(fids)] = {
                            "alpha_id": aid,
                            "dataset_id": chosen["dataset_id"],
                            "fields": fids,
                            "prod_corr": round(pc, 4),
                        }
                        try:
                            crowded_fields_path.write_text(json.dumps(crowded_fields, indent=2), encoding="utf-8")
                        except OSError:
                            pass
            results.append(
                {
                    "alpha_id": aid,
                    "dataset_id": chosen["dataset_id"],
                    "sharpe": chosen["sharpe"],
                    "prod_corr": round(pc, 4),
                }
            )
        except Exception as exc:
            errors += 1
            cooldown.mark_failed(aid, reason=str(exc))
            skipped_ids.add(aid)
            logger.error("[PRODCORR] Error on %s: %s", aid, exc)
            if once or dry_run:
                break
            time.sleep(15.0)

    return {
        "region": region.upper(),
        "backfilled": backfilled,
        "checked": checked,
        "passed_lt_70": passed_70,
        "passed_lt_55": passed_55,
        "failed_ge_70": failed_70,
        "pruned_by_self_corr": pruned,
        "errors": errors,
        "crowded_families": list(crowded_families.keys()),
        "results": results,
    }
