"""Step 2 thin facade: deterministic precheck for one draft batch.

Reuses existing wheels without reimplementation:
  * ``core.expression_gate.check_expression`` - AST self-heal, ghost-op rejection,
    VECTOR wrap, stacked-weapon / constant-weight hygiene, Lesson 61 routing.
  * ``core.op_compressor.measure_expression_complexity`` - channel-specific gate
    (``ppa_forced_route``) applied to non-PPA slots.
  * ``core.optimization_guard.is_pure_parameter_finetune`` - rejects numeric tweaks.
  * ``core.storage.schema.compute_alpha_md5`` + ``SimSettings`` - MD5 fingerprint.
  * ``core.task_exchange.atomic_write_text`` - fingerprint store writes.

No submission, no network, no heavy dependency. Fail closed on any rejection.
"""
from __future__ import annotations

import functools
import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT, load_settings
from wqb_harness.core.expression_gate import check_expression
from wqb_harness.core.models import SimSettings
from wqb_harness.core.op_compressor import measure_expression_complexity
from wqb_harness.core.optimization_guard import (
    expression_structural_skeleton,
    is_pure_parameter_finetune,
)
from wqb_harness.core.storage.schema import compute_alpha_md5

REPO_ROOT = PACKAGE_ROOT.parent
DEFAULT_FINGERPRINT_DB = REPO_ROOT / ".state" / "global_sim_fingerprints.sqlite"
VALID_CHANNELS = ("RA", "ATOM", "PPA")


@dataclass
class PrecheckItem:
    """One expression's precheck result."""
    index: int
    expression: str
    ok: bool
    repaired_expression: str = ""
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    md5: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "expression": self.expression,
            "ok": self.ok,
            "repaired_expression": self.repaired_expression or self.expression,
            "errors": self.errors,
            "warnings": self.warnings,
            "md5": self.md5,
        }


@dataclass
class PrecheckReport:
    """Batch precheck report; stdout-friendly compact summary."""
    channel: str
    total: int
    passed: int
    rejected: int
    items: list[PrecheckItem]
    batch_errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.rejected == 0 and not self.batch_errors

    def as_dict(self) -> dict[str, Any]:
        return {
            "channel": self.channel,
            "total": self.total,
            "passed": self.passed,
            "rejected": self.rejected,
            "ok": self.ok,
            "items": [i.as_dict() for i in self.items],
            "batch_errors": self.batch_errors,
        }


def _channel_enforcement(channel: str, *, allow_ppa_dual: bool = False,
                         delay: int = 1) -> str:
    """Lesson 61 mode: PPA strict; non-PPA warns unless dual-exempt.

    ``--allow-ppa-dual`` (or ``delay==0``, which the platform never force-routes)
    suppresses the non-PPA route ERROR: the alpha genuinely wants the
    [Power Pool + ATOM] dual label, so it must NOT be padded to 9+ ops.
    PPA admission itself stays strict regardless of the flag.
    """
    if channel == "PPA":
        return "hard"
    if allow_ppa_dual or int(delay) == 0:
        return "off"
    return "warn"


def _check_channel(expr: str, channel: str, *, delay: int,
                   allow_ppa_dual: bool = False, cfg: dict | None = None) -> list[str]:
    """Lesson 61 by-channel split with dual-exemption for Pure ATOM / D0.

    * PPA slot: require genius_distinct_ops <= 8 and fields <= 3 (platform native).
    * non-PPA slot: require ppa_forced_route == False (ops > 8 OR fields > 3),
      EXCEPT when ``allow_ppa_dual`` is set or ``delay==0``: a single-dataset
      Pure ATOM then keeps its legitimate low-op shape instead of being padded
      with 9+ operators to dodge the route trap.
    """
    if channel not in VALID_CHANNELS:
        return [f"Invalid channel {channel!r}; expected one of {VALID_CHANNELS}"]
    m = measure_expression_complexity(expr, delay=delay)
    max_ops, max_fields = _ppa_limits(cfg or load_settings())
    if channel == "PPA":
        if m.genius_distinct_ops > max_ops or m.field_count > max_fields:
            return [
                f"PPA slot requires genius_distinct_ops<={max_ops} and fields<={max_fields}; "
                f"got {m.genius_distinct_ops} ops / {m.field_count} fields"
            ]
        return []
    if allow_ppa_dual or int(delay) == 0:
        return []
    if m.ppa_forced_route:
        return [
            f"non-{channel} slot would be force-routed to PPA (Lesson 61): "
            f"genius_distinct_ops={m.genius_distinct_ops}<=8 and fields={m.field_count}<=3; "
            "use --allow-ppa-dual for [Power Pool + ATOM] single-field Pure ATOM"
        ]
    return []


def _fingerprint_settings(cfg: dict[str, Any], draft: dict[str, Any] | None = None) -> SimSettings:
    """FIX(ced11a4-audit): use the SAME settings as sim_runner (merge draft).

    Previously precheck always used cfg defaults (USA/D1), so a DEU/D0 draft
    collided with Lesson 61 and produced a different MD5 than sim_runner.
    """
    if draft is not None:
        from wqb_harness.sim_runner import _settings_from_draft
        return _settings_from_draft(draft, cfg)
    sim = (cfg.get("simulation") or {})
    return SimSettings(
        region=str(sim.get("region", "USA")),
        universe=str(sim.get("universe", "TOP3000")),
        delay=int(sim.get("delay", 1)),
        neutralization=str(sim.get("neutralization", "SUBINDUSTRY")),
        decay=int(sim.get("decay", 0)),
        truncation=float(sim.get("truncation", 0.08)),
        max_trade=str(sim.get("max_trade", "OFF")),
    )


def _init_fingerprint_store(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS fingerprints ("
        "md5 TEXT PRIMARY KEY, expression TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    # Gap 3: second layer - de-parameterized skeleton hash (<W> masking).
    conn.execute(
        "CREATE TABLE IF NOT EXISTS skeletons (skeleton_hash TEXT PRIMARY KEY, "
        "expression TEXT NOT NULL, exact_md5 TEXT NOT NULL, "
        "created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    conn.commit()
    return conn


def _ppa_limits(cfg) -> tuple[int, int]:
    """Read PPA ceilings from settings.yaml (single source of truth)."""
    eg = cfg.get("expression_gate") or {}
    return (int(eg.get("ppa_max_distinct_ops", 8)), int(eg.get("ppa_max_fields", 3)))


def skeleton_hash(expression: str, settings: Any | None = None) -> str:
    """De-parameterized skeleton hash, scoped by region/delay/universe.

    FIX: a skeleton already explored in USA/D1 must not block DEU/D1 or ASI/D1.
    The scope tuple is part of the digest so each market keeps its own history.
    """
    import hashlib
    payload = expression_structural_skeleton(expression)
    if settings is not None:
        scope = "|".join(str(getattr(settings, k, "") or "") for k in
                         ("region", "delay", "universe"))
        payload = f"{scope}::{payload}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_fingerprint(
    md5: str, expression: str, *, fingerprint_db: str | Path | None = None,
    settings: Any | None = None,
) -> None:
    """Persist BOTH fingerprint layers after a REAL simulation is submitted.

    ``settings`` scopes the skeleton hash by region/delay/universe exactly like
    ``precheck_batch`` does, so a USA skeleton never blocks a DEU exploration.
    """
    db_path = Path(fingerprint_db or DEFAULT_FINGERPRINT_DB)
    conn = _init_fingerprint_store(db_path)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO fingerprints(md5, expression) VALUES (?, ?)",
            (md5, expression),
        )
        try:
            sk = skeleton_hash(expression, settings)
            conn.execute(
                "INSERT OR IGNORE INTO skeletons(skeleton_hash, expression, exact_md5) "
                "VALUES (?, ?, ?)", (sk, expression, md5),
            )
        except Exception:
            pass  # skeleton hashing is best-effort; exact MD5 remains authoritative
        conn.commit()
    finally:
        conn.close()




_ATOM_BLOCKED_FIELDS_DEFAULT = ("cap", "close", "returns", "vwap", "pv1")
_ATOM_BLOCKED_OPS_DEFAULT = ("convert", "inst_pnl")


def _extract_atom_tokens(expr: str) -> set[str]:
    """Cheap token extraction (identifiers) used only for pv1-contamination guard."""
    import re
    return {t.lower() for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", expr)}


def _atom_contamination(expr: str, cfg: dict) -> list[str]:
    eg = cfg.get("expression_gate") or {}
    blocked_fields = {str(x).lower() for x in eg.get("atom_blocked_fields", _ATOM_BLOCKED_FIELDS_DEFAULT)}
    blocked_ops = {str(x).lower() for x in eg.get("atom_blocked_ops", _ATOM_BLOCKED_OPS_DEFAULT)}
    tokens = _extract_atom_tokens(expr)
    hits = sorted((blocked_fields | blocked_ops) & tokens)
    return [f"PURE_ATOM implicit pv1 contamination: {h}" for h in hits]


@functools.lru_cache(maxsize=1)
def _verified_skeleton_hashes() -> frozenset[str]:
    """P1-5: structural skeletons of the OFFICIAL verified_skeletons.md templates.

    Cached for the process: a precheck call must stay well under a second, and the
    template document changes at most once per session.
    """
    try:
        from wqb_harness.core.config import PACKAGE_ROOT
        from wqb_harness.core.optimization_guard import expression_structural_skeleton

        doc = PACKAGE_ROOT.parent / "knowledge" / "templates" / "verified_skeletons.md"
        if not doc.is_file():
            return frozenset()
        out: set[str] = set()
        for line in doc.read_text(encoding="utf-8-sig").splitlines():
            text = line.strip()
            if not text or text.startswith(("#", "-", "|", "*", ">", "`")):
                continue
            if "(" not in text or ")" not in text:
                continue
            try:
                out.add(expression_structural_skeleton(text))
            except Exception:  # noqa: BLE001 - prose lines are not expressions
                continue
        return frozenset(out)
    except Exception:  # noqa: BLE001
        return frozenset()


def _batch_quota_errors(
    items: list[dict], cfg: dict, *, mode: str,
    known_template_skeletons: set[str] | None = None,
    cooldown_buckets: set[str] | None = None,
    hot_skeleton_counts: dict[str, int] | None = None,
) -> list[str]:
    """T2.2(V10): AST-based deterministic explore diversity (no AI source trust)."""
    if str(mode) != "explore":
        return []
    from wqb_harness.core.optimization_guard import evaluate_explore_batch_diversity

    eg = cfg.get("expression_gate") or {}
    expressions = [str(it.get("expression", "")) for it in items]
    res = evaluate_explore_batch_diversity(
        expressions,
        known_template_skeletons=known_template_skeletons,
        cooldown_buckets=cooldown_buckets,
        hot_skeleton_counts=hot_skeleton_counts,
        max_template_ratio=float(eg.get("precheck_explore_max_template_ratio", 0.50)),
        max_bucket_share=float(eg.get("precheck_explore_max_bucket_share", 0.50)),
        min_non_frequent_expr_ratio=float(eg.get("precheck_explore_min_non_frequent_ratio", 0.30)),
        min_distinct_themes=int(eg.get("precheck_explore_min_distinct_themes", 2)),
        max_skeleton_recent_reuse=int(eg.get("precheck_explore_max_skeleton_reuse", 4)),
    )
    return list(res["errors"])


def _same_skeleton_window_flood(items: list[dict], cfg: dict) -> bool:
    """True when >max same-field + same-skeleton window-only variants in one batch."""
    eg = cfg.get("expression_gate") or {}
    max_same = int(eg.get("precheck_explore_max_same_skeleton", 2))
    groups: dict[tuple[frozenset[str], str], int] = {}
    for it in items:
        expr = str(it.get("expression", ""))
        try:
            sk = expression_structural_skeleton(expr)
        except Exception:
            continue
        # FIX: use real AST identifier extraction (returns ops, fields); the old
        # t[0].islower() heuristic mixed lowercase operators into the field set.
        from wqb_harness.core.ast_corrector import extract_identifiers
        try:
            _ops_used, used_fields = extract_identifiers(expr)
            fields = frozenset(str(f).lower() for f in used_fields)
        except Exception:
            fields = frozenset()
        key = (fields, sk)
        groups[key] = groups.get(key, 0) + 1
    return any(n > max_same for n in groups.values())

def _repair_mode_errors(
    draft: dict[str, Any], cfg: dict[str, Any],
    campaign_dir: str | Path | None,
) -> list[str]:
    """FIX(V4): enforce repair round cap + near-gate gap from settings.yaml."""
    eg = cfg.get("expression_gate") or {}
    max_rounds = int(eg.get("precheck_repair_max_rounds", 3))
    max_gap_pct = float(eg.get("precheck_repair_max_gap_pct", 10.0))
    errors: list[str] = []
    parent = str(draft.get("parent_alpha_id") or "")
    if not campaign_dir or not parent:
        return errors
    idx = Path(campaign_dir) / "alpha-index.tsv"
    if not idx.is_file():
        return errors
    try:
        lines = idx.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return errors
    if not lines:
        return errors
    header = lines[0].split("\t")
    rounds = 0
    parent_rows: list[dict[str, str]] = []
    for line in lines[1:]:
        row = dict(zip(header, line.split("\t")))
        if row.get("alpha_id") == parent or str(row.get("parent_alpha_id") or "") == parent:
            parent_rows.append(row)
            if str(row.get("mode") or row.get("gate_mode") or "").lower() == "repair":
                rounds += 1
    if rounds >= max_rounds:
        errors.append(
            f"repair round cap for parent {parent}: {rounds} >= {max_rounds}"
        )
    # Near-gate gap: if the parent's Sharpe sits far below the promotion line,
    # repair is not the right tool — force the batch back to explore.
    for row in parent_rows:
        raw = row.get("sharpe")
        if raw in (None, ""):
            continue
        try:
            sharpe = float(raw)
        except (TypeError, ValueError):
            continue
        # P1-4: the promotion line is channel/delay specific. A hard-coded RA
        # threshold told PPA (1.15) and D0 (1.55) batches the wrong answer.
        qm = cfg.get("quick_mode") or {}
        _ch = str(draft.get("channel") or "").upper()
        _dly = int(draft.get("settings", {}).get("delay", 1) if isinstance(
            draft.get("settings"), dict) else 1)
        if _dly == 0:
            gate = float(qm.get("promote_d0_ra_min_sharpe", 1.55))
        elif _ch == "PPA":
            gate = float(qm.get("promote_ppa_min_sharpe", 1.15))
        else:
            gate = float(qm.get("promote_ra_min_sharpe", 1.25))
        if gate > 0 and (gate - sharpe) / gate * 100.0 > max_gap_pct:
            errors.append(
                f"repair near-gate gap for parent {parent}: "
                f"sharpe={sharpe:.3f} is >{max_gap_pct:.0f}% below {gate:.2f}; use --mode explore"
            )
        break
    return errors


def precheck_batch(
    draft: dict[str, Any],
    *,
    channel: str = "RA",
    cfg: dict[str, Any] | None = None,
    fingerprint_db: str | Path | None = None,
    history_storage: Any | None = None,
    persist: bool = False,
    allow_ppa_dual: bool = False,
    mode: str = "probe",
    strict_catalogue: bool = False,
    campaign_dir: str | Path | None = None,
) -> PrecheckReport:
    """Precheck every expression in a draft batch. Pure and offline.

    ``persist=False`` (default) makes the fingerprint store READ-ONLY: in-batch
    dedup uses the in-memory ``seen`` set only, so a ``wqb precheck`` followed by
    ``wqb sim`` on the same draft does not kill itself. Only ``sim_runner``
    persists, via ``record_fingerprint()`` AFTER a real simulation.

    Draft shape::
        {"expressions": ["expr1", ...]}  or  {"batch": [{"expression": "..."}, ...]}
    """
    cfg = cfg if cfg is not None else load_settings()
    raw = draft.get("expressions")
    if raw is None:
        batch = draft.get("batch") or []
        raw = [item.get("expression", "") if isinstance(item, dict) else str(item) for item in batch]
    expressions = [str(e) for e in raw]

    db_path = Path(fingerprint_db or DEFAULT_FINGERPRINT_DB)
    conn = _init_fingerprint_store(db_path)
    settings = _fingerprint_settings(cfg, draft)
    seen: set[str] = {row[0] for row in conn.execute("SELECT md5 FROM fingerprints")}
    # Skeleton HISTORY (prior batches) is immutable during this run; in-batch
    # duplicates are arbitrated by _same_skeleton_window_flood, not 1-strike kills.
    history_skeletons: set[str] = {
        row[0] for row in conn.execute("SELECT skeleton_hash FROM skeletons")
    }
    # Dual-read candidate MD5s against the historical wqb_state.db (if provided).
    history_hits: set[str] = set()
    if history_storage is not None:
        try:
            raw_md5s = {
                compute_alpha_md5(str(e), settings) for e in expressions
            }
            repaired_md5s = {
                compute_alpha_md5(
                    (gate.repaired_expression or str(e)), settings
                )
                for e in expressions
                for gate in [check_expression(
                    str(e), cfg=cfg, region=settings.region, delay=settings.delay,
                    enforce_lesson61="off",
                )]
            }
            history_hits = set(
                history_storage.get_existing_md5_set(raw_md5s | repaired_md5s)
            )
        except Exception:  # pragma: no cover - defensive: history DB is optional
            history_hits = set()

    items: list[PrecheckItem] = []
    try:
        for idx, expr in enumerate(expressions):
            errors: list[str] = []
            warnings: list[str] = []
            # BUGFIX: `universe` was never forwarded, so the field-catalogue guard
            # queried universe="" and always found an empty scope -> silently skipped.
            # That is how a GLB batch using a EUR-only field (anl69_ltg_dif_*) passed
            # precheck and then burned a simulation slot on a guaranteed ERROR.
            gate = check_expression(
                expr, cfg=cfg, region=settings.region, delay=settings.delay,
                universe=settings.universe, storage=history_storage,
                strict_catalogue=strict_catalogue,
                enforce_lesson61=_channel_enforcement(
                    channel, allow_ppa_dual=allow_ppa_dual, delay=settings.delay
                ),
            )
            errors.extend(gate.errors)
            warnings.extend(gate.warnings)
            repaired = gate.repaired_expression or expr
            errors.extend(_check_channel(
                repaired, channel, delay=settings.delay, allow_ppa_dual=allow_ppa_dual, cfg=cfg,
            ))
            # P1-5: a [PPA+ATOM] DUAL alpha is still a Pure-ATOM submission, so the
            # implied-pv1 guard must run for it too. The old condition skipped the
            # check exactly when allow_ppa_dual was set, which is the only case the
            # dual routing is used for - i.e. the guard never ran where it mattered.
            # RA slots are excluded: a plain RA batch that merely passed the dual
            # flag is not claiming Single-Dataset, so pv1 is legal there.
            if channel == "ATOM" or (allow_ppa_dual and channel != "RA"):
                errors.extend(_atom_contamination(repaired, cfg))

            md5 = compute_alpha_md5(repaired, settings)
            if md5 in seen or md5 in history_hits:
                errors.append("Duplicate MD5 fingerprint (already simulated or earlier in batch)")
            seen.add(md5)
            try:
                sk = skeleton_hash(repaired, settings)
                # FIX: only a skeleton simulated in a PREVIOUS batch blocks here.
                # Intra-batch duplicates are arbitrated by _same_skeleton_window_flood
                # (<= max_same per field+skeleton), so the documented "<=2 window
                # variants per batch" allowance is no longer welded to a 1-strike kill.
                if str(mode) == "explore" and sk in history_skeletons:
                    errors.append("Skeleton already simulated in an earlier batch (same region/delay/universe)")
            except Exception:
                sk = ""

            # FIX: in explore mode the window-flood guard (<=2 per skeleton) owns
            # intra-batch arbitration; a hard 1-strike kill here contradicted it.
            if str(mode) != "explore":
                for prev in expressions[:idx]:
                    if prev != expr and is_pure_parameter_finetune(prev, expr):
                        errors.append("Pure parameter finetune of an earlier batch item")
                        break

            ok = not errors
            items.append(PrecheckItem(
                index=idx, expression=expr, ok=ok,
                repaired_expression=repaired if repaired != expr else "",
                errors=errors, warnings=warnings, md5=md5,
            ))
            if ok and persist:
                conn.execute(
                    "INSERT OR IGNORE INTO fingerprints(md5, expression) VALUES (?, ?)",
                    (md5, repaired),
                )
                if sk:
                    conn.execute(
                        "INSERT OR IGNORE INTO skeletons(skeleton_hash, expression, exact_md5) "
                        "VALUES (?, ?, ?)", (sk, repaired, md5),
                    )
        if persist:
            conn.commit()
    finally:
        conn.close()

    passed = sum(1 for i in items if i.ok)
    batch_errors: list[str] = []
    raw_items = draft.get("batch") or draft.get("expressions") or []
    item_metas = [it if isinstance(it, dict) else {"expression": str(it)} for it in raw_items]
    if str(mode) == "explore":
        # T2.1/T2.2: derive reusable-bucket/cooldown/hot-skeleton facts from the
        # on-disk ledger; no AI-authored source field is trusted.
        _known: set[str] = set()
        _cooldown: set[str] = set()
        _hot: dict[str, int] = {}
        if campaign_dir:
            try:
                from wqb_harness.core.expr_shape import compute_memory_landscape
                _idx = Path(campaign_dir) / "alpha-index.tsv"
                _rows: list[dict[str, str]] = []
                if _idx.is_file():
                    _lines = _idx.read_text(encoding="utf-8-sig").splitlines()
                    if _lines:
                        _hdr = _lines[0].split("\t")
                        _rows = [dict(zip(_hdr, ln.split("\t"))) for ln in _lines[1:]]
                _land = compute_memory_landscape(_rows)
                _cooldown = set(_land.get("cooldown_buckets") or [])
                _hot = dict(_land.get("hot_skeletons") or {})
                from wqb_harness.core.optimization_guard import expression_structural_skeleton
                _known = {
                    expression_structural_skeleton(str(r.get("expression") or ""))
                    for r in _rows
                }
            except Exception:
                pass
        # P1-5: the OFFICIAL verified skeletons count as "known" too. Without them a
        # batch built from knowledge/templates/verified_skeletons.md was scored as
        # 100% novel, so the template-share check (<=50%) never fired on it.
        # Cached: precheck must stay sub-second, and this file changes rarely.
        _known |= _verified_skeleton_hashes()
        batch_errors.extend(_batch_quota_errors(
            item_metas, cfg, mode=mode,
            known_template_skeletons=_known, cooldown_buckets=_cooldown,
            hot_skeleton_counts=_hot,
        ))
        if _same_skeleton_window_flood(item_metas, cfg):
            batch_errors.append("explore batch rejected: >2 same-field same-skeleton window-only variants")
    elif str(mode) == "repair":
        batch_errors.extend(_repair_mode_errors(draft, cfg, campaign_dir))
    return PrecheckReport(
        channel=channel, total=len(items), passed=passed,
        rejected=len(items) - passed, items=items, batch_errors=batch_errors,
    )


def precheck_from_file(
    path: str | Path,
    *,
    channel: str = "RA",
    cfg: dict[str, Any] | None = None,
    fingerprint_db: str | Path | None = None,
    history_storage: Any | None = None,
    allow_ppa_dual: bool = False,
    mode: str = "probe",
    strict_catalogue: bool = False,
    campaign_dir: str | Path | None = None,
) -> PrecheckReport:
    """Load a draft JSON file and precheck it."""
    draft = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return precheck_batch(
        draft, channel=channel, cfg=cfg, allow_ppa_dual=allow_ppa_dual,
        fingerprint_db=fingerprint_db, history_storage=history_storage, mode=mode,
        strict_catalogue=strict_catalogue, campaign_dir=campaign_dir,
    )


__all__ = [
    "PrecheckItem", "PrecheckReport", "precheck_batch", "precheck_from_file",
    "record_fingerprint", "DEFAULT_FINGERPRINT_DB", "VALID_CHANNELS",
]
