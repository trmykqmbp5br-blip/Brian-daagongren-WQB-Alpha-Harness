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

import ast
import copy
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
    # L1: "PPA_NATIVE_SHAPE" = the platform will force-route this to Power Pool.
    # Recorded, never blocking during search; the submit stage decides the lane.
    route_hint: str = ""
    # Economic hypothesis for this candidate (explore mode). Persisted into the
    # precheck report so PPA submission can assemble a >=100-char Description.
    hypothesis: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "expression": self.expression,
            "ok": self.ok,
            "repaired_expression": self.repaired_expression or self.expression,
            "errors": self.errors,
            "warnings": self.warnings,
            "md5": self.md5,
            "route_hint": self.route_hint,
            "hypothesis": self.hypothesis,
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
    # V3: batch-level NOTES that do not block. A forced repair (declared symptom,
    # gap above the near-gate band) has to leave a trace; otherwise it is
    # indistinguishable from an ungated bypass when the batch is audited later.
    batch_warnings: list[str] = field(default_factory=list)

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
            "batch_warnings": self.batch_warnings,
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


# L1: modes that are still SEARCHING. In these a PPA-native shape is a routing
# fact, not a defect - padding the expression with junk fields to dodge the route
# trap is exactly what destroyed attribution in the live campaigns.
# R1: upgrade_full is the audit-reserve promotion run. It re-runs an ALREADY
# searched expression, so the lane decision still belongs to the submit stage and
# must not block the promotion that makes the candidate admissible at all.
SEARCH_MODES = frozenset({"explore", "diagnose", "probe", "repair", "robust", "upgrade_full"})


def _check_channel(
    expr: str, channel: str, *, delay: int,
    allow_ppa_dual: bool = False, cfg: dict | None = None,
    mode: str = "explore",
) -> tuple[list[str], list[str], str]:
    """Lesson 61 by-channel split -> ``(errors, warnings, route_hint)``.

    * PPA slot: require genius_distinct_ops <= 8 and fields <= 3 (PLATFORM HARD
      LIMIT - the PPA lane physically cannot take a wider expression).
    * non-PPA slot in a SEARCH mode: a PPA-native shape is reported as
      ``route_hint="PPA_NATIVE_SHAPE"`` plus a warning. It is NOT an error: the
      routing decision belongs to the submit stage, which knows the remaining
      PPA / ATOM quota. Blocking here forced the agent to bolt on junk fields and
      destroy the economic attribution it was testing.
    * non-PPA slot in a FINAL/verify mode: the route is adjudicated now, so a
      forced route stays a hard error.
    """
    if channel not in VALID_CHANNELS:
        return ([f"Invalid channel {channel!r}; expected one of {VALID_CHANNELS}"], [], "")
    m = measure_expression_complexity(expr, delay=delay)
    max_ops, max_fields = _ppa_limits(cfg or load_settings())
    if channel == "PPA":
        if m.genius_distinct_ops > max_ops or m.field_count > max_fields:
            return ([
                f"PPA slot requires genius_distinct_ops<={max_ops} and fields<={max_fields}; "
                f"got {m.genius_distinct_ops} ops / {m.field_count} fields"
            ], [], "")
        return ([], [], "PPA_LANE")
    if allow_ppa_dual or int(delay) == 0:
        return ([], [], "PPA_NATIVE_SHAPE_ALLOWED")
    if not m.ppa_forced_route:
        return ([], [], "")
    hint = "PPA_NATIVE_SHAPE"
    note = (
        f"Lesson 61 route tag: this expression has genius_distinct_ops="
        f"{m.genius_distinct_ops}<=8 and fields={m.field_count}<=3, so the platform "
        "will force-route it to Power Pool. NOT blocked during search - decide the "
        "lane at submit time (PPA slot, [Power Pool + ATOM] dual, or widen with a "
        "genuinely orthogonal leg), never by padding junk fields."
    )
    if str(mode) in SEARCH_MODES:
        return ([], [note], hint)
    return ([
        f"non-{channel} slot would be force-routed to PPA (Lesson 61): "
        f"genius_distinct_ops={m.genius_distinct_ops}<=8 and fields={m.field_count}<=3; "
        "use --allow-ppa-dual for [Power Pool + ATOM] single-field Pure ATOM, or "
        "submit this on the PPA lane"
    ], [], hint)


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


def _strongest_mode(*modes: str | None) -> str | None:
    """Strongest known simulation mode among the given records (None = unknown).

    R1: the SAME expression can be known to two independent fact stores (the
    fingerprint DB and the alphas_record projection). FULL always wins, so a row
    that was pre-screened QUICK and later promoted FULL is treated as permanent
    history rather than being promotable again.
    """
    best: str | None = None
    for raw in modes:
        mode = str(raw or "").strip().upper()
        if mode == "FULL":
            return "FULL"
        if mode == "QUICK":
            best = "QUICK"
    return best


def _init_topology_counts(conn: sqlite3.Connection) -> None:
    """S3: shared (dataset, topology) counter for ORTHOGONAL hypotheses.

    The per-campaign skeleton store cannot see a sibling campaign. Three miners
    each running the same template twice stayed under every per-campaign limit
    while jointly burning six simulations on one idea. This table is keyed by
    DATASET rather than by campaign, so the ceiling applies across directories.
    """
    conn.execute(
        "CREATE TABLE IF NOT EXISTS dataset_topology_counts ("
        "dataset_id TEXT NOT NULL, "
        "topology_skeleton TEXT NOT NULL, "
        "count INTEGER NOT NULL DEFAULT 0, "
        "updated_at TEXT DEFAULT CURRENT_TIMESTAMP, "
        "PRIMARY KEY (dataset_id, topology_skeleton))"
    )
    conn.commit()


def dataset_topology_usage(
    dataset_id: str,
    *,
    fingerprint_db: str | Path | None = None,
) -> dict[str, int]:
    """Current cross-campaign reuse count per topology for one dataset."""
    if not str(dataset_id or "").strip():
        return {}
    conn = _init_fingerprint_store(Path(fingerprint_db or DEFAULT_FINGERPRINT_DB))
    try:
        _init_topology_counts(conn)
        rows = conn.execute(
            "SELECT topology_skeleton, count FROM dataset_topology_counts "
            "WHERE dataset_id = ?", (str(dataset_id),),
        ).fetchall()
        return {str(r[0]): int(r[1] or 0) for r in rows}
    finally:
        conn.close()


def _bump_dataset_topology(
    conn: sqlite3.Connection, dataset_id: str, topologies: list[str],
) -> None:
    """Record one simulation leg per distinct topology under a dataset."""
    if not str(dataset_id or "").strip():
        return
    _init_topology_counts(conn)
    for sk in {str(t) for t in topologies if str(t).strip()}:
        conn.execute(
            "INSERT INTO dataset_topology_counts(dataset_id, topology_skeleton, count) "
            "VALUES (?, ?, 1) ON CONFLICT(dataset_id, topology_skeleton) DO UPDATE SET "
            "count = dataset_topology_counts.count + 1, "
            "updated_at = CURRENT_TIMESTAMP",
            (str(dataset_id), sk),
        )


def _init_fingerprint_store(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS fingerprints ("
        "md5 TEXT PRIMARY KEY, expression TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    # L2: remember WHICH simulation mode produced the fingerprint. Without it a
    # QUICK pre-screen permanently poisoned the MD5, so the FULL re-run needed to
    # promote the very same expression was rejected as a duplicate - a deadlock
    # with no legal exit.
    _cols = {row[1] for row in conn.execute("PRAGMA table_info(fingerprints)")}
    if "sim_mode" not in _cols:
        conn.execute(
            "ALTER TABLE fingerprints ADD COLUMN sim_mode TEXT DEFAULT 'FULL'"
        )
    # Gap 3: second layer - de-parameterized skeleton hash (<W> masking).
    conn.execute(
        "CREATE TABLE IF NOT EXISTS skeletons (skeleton_hash TEXT PRIMARY KEY, "
        "expression TEXT NOT NULL, exact_md5 TEXT NOT NULL, "
        "created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    # L2: the skeleton layer needs the same mode awareness as the MD5 layer, or a
    # QUICK skeleton still blocks its own FULL promotion one level up.
    _scols = {row[1] for row in conn.execute("PRAGMA table_info(skeletons)")}
    if "sim_mode" not in _scols:
        conn.execute("ALTER TABLE skeletons ADD COLUMN sim_mode TEXT DEFAULT 'FULL'")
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
    settings: Any | None = None, sim_mode: str = "FULL",
) -> None:
    """Persist BOTH fingerprint layers after a REAL simulation is submitted.

    ``settings`` scopes the skeleton hash by region/delay/universe exactly like
    ``precheck_batch`` does, so a USA skeleton never blocks a DEU exploration.
    """
    db_path = Path(fingerprint_db or DEFAULT_FINGERPRINT_DB)
    conn = _init_fingerprint_store(db_path)
    try:
        mode_norm = str(sim_mode or "FULL").strip().upper()
        # FULL always supersedes QUICK: a promoted expression must never keep the
        # weaker record and then be blocked from a second FULL run.
        conn.execute(
            "INSERT INTO fingerprints(md5, expression, sim_mode) VALUES (?, ?, ?) "
            "ON CONFLICT(md5) DO UPDATE SET "
            "sim_mode = CASE WHEN excluded.sim_mode = 'FULL' THEN 'FULL' "
            "ELSE COALESCE(fingerprints.sim_mode, 'FULL') END",
            (md5, expression, mode_norm),
        )
        try:
            sk = skeleton_hash(expression, settings)
            conn.execute(
                "INSERT INTO skeletons(skeleton_hash, expression, exact_md5, sim_mode) "
                "VALUES (?, ?, ?, ?) ON CONFLICT(skeleton_hash) DO UPDATE SET "
                "sim_mode = CASE WHEN excluded.sim_mode = 'FULL' THEN 'FULL' "
                "ELSE COALESCE(skeletons.sim_mode, 'FULL') END",
                (sk, expression, md5, mode_norm),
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
        from wqb_harness.core.optimization_guard import expression_topology_skeleton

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
                # L3: topology, so a skeleton with a different field still counts.
                out.add(expression_topology_skeleton(text))
            except Exception:  # noqa: BLE001 - prose lines are not expressions
                continue
        return frozenset(out)
    except Exception:  # noqa: BLE001
        return frozenset()


def _dataset_hint(draft: dict[str, Any]) -> str:
    """Best-effort primary dataset for one draft batch (explicit setting only).

    L7: cooldown state must be scoped per (dataset, bucket). Without a dataset the
    landscape falls back to the field-prefix / global scope, never to another
    library cooldown.
    """
    settings = draft.get("settings") if isinstance(draft.get("settings"), dict) else {}
    for key in ("dataset_id", "dataset"):
        val = str(settings.get(key) or draft.get(key) or "").strip()
        if val:
            return val
    return ""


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
    _bucket_min_n = int(eg.get("precheck_explore_bucket_min_batch_size", 6))
    _tpl_max = (
        float(eg.get("precheck_explore_small_batch_max_template_ratio", 0.75))
        if len(expressions) < _bucket_min_n
        else float(eg.get("precheck_explore_max_template_ratio", 0.50))
    )
    res = evaluate_explore_batch_diversity(
        expressions,
        known_template_skeletons=known_template_skeletons,
        cooldown_buckets=cooldown_buckets,
        hot_skeleton_counts=hot_skeleton_counts,
        max_template_ratio=_tpl_max,
        max_bucket_share=float(eg.get("precheck_explore_max_bucket_share", 0.65)),
        min_non_frequent_expr_ratio=float(eg.get("precheck_explore_min_non_frequent_ratio", 0.30)),
        min_distinct_themes=int(eg.get("precheck_explore_min_distinct_themes", 2)),
        max_skeleton_recent_reuse=int(eg.get("precheck_explore_max_skeleton_reuse", 4)),
        bucket_min_batch_size=_bucket_min_n,
        non_frequent_enforce=str(eg.get("precheck_explore_non_frequent_enforce", "warn")),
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

def _mode_batches_for_parent(
    campaign_dir: str | Path,
    parent_rows: list[dict[str, str]],
    mode: str,
) -> dict[str, int]:
    """Distinct BATCHES (and their legs) one parent spent in a given mode.

    Both caps - repair rounds and diagnose legs - are per-parent, cross-batch and
    MODE-scoped, and they are separate accounts: a diagnose batch must never eat
    into the two repair surgeries. Counting rows instead of batches is what made an
    8-leg batch look like 8 rounds.
    """
    from wqb_harness.ledger_digest import batch_progress

    want = str(mode).strip().lower()
    own_batches = {
        str(r.get("batch") or "").strip()
        for r in parent_rows if str(r.get("batch") or "").strip()
    }
    seen: set[str] = set()
    legs = 0
    for item in batch_progress(campaign_dir):
        key = str(item["batch"])
        if key in seen:
            continue
        if not any(m == want for m in item["modes"]):
            continue
        # A legacy ledger has no batch stamp, so its single grouped entry is the
        # only available evidence that this parent was worked in this mode - the
        # safe (cap-triggering) reading.
        if key in own_batches or key.startswith("legacy:"):
            seen.add(key)
            legs += int(item["rows"])
    return {"batches": len(seen), "legs": legs}


def _repair_ledger(
    campaign_dir: str | Path, parent: str,
) -> dict[str, Any] | None:
    """Repair rounds and legs spent on ONE parent, counted in BATCHES.

    V2 §2.2: the round cap used to count ROWS whose mode was repair. One 8-leg
    repair batch therefore looked like 8 rounds and the cap (3) refused the
    SECOND surgery before it could run - the exact opposite of "2 rounds x 8 legs".
    Rounds are distinct repair batches now; legs stay a separate number so the
    message can say how much was actually spent.

    Returns None when there is no ledger to read (nothing to enforce against).
    """
    from wqb_harness.ledger_digest import PRODUCTIVE_ACTIONS, read_index_rows

    rows = read_index_rows(campaign_dir)
    if not rows:
        return None
    parent_rows = [
        r for r in rows
        if r.get("alpha_id") == parent or str(r.get("parent_alpha_id") or "") == parent
    ]
    # Only a row that IS the parent itself supplies the near-gate Sharpe; a child
    # row carries the post-surgery number, which is not what repair is judged on.
    own = [r for r in parent_rows if r.get("alpha_id") == parent]
    spent = _mode_batches_for_parent(campaign_dir, parent_rows, "repair")
    # Progress: did ANY row of this parent reach the repair tier or better?
    productive = any(
        str(r.get("next_action") or "").strip() in PRODUCTIVE_ACTIONS
        for r in parent_rows
    )
    # A ledger with no routing verdicts anywhere cannot answer "did this advance?".
    # Refreshing the index is what fills next_action, so a stale index would have
    # every row look unproductive and label a perfectly good parent as exhausted.
    # Judgeable only when SOME row carries a verdict.
    judgeable = any(str(r.get("next_action") or "").strip() for r in rows)
    return {
        "parent_rows": own or parent_rows,
        "rounds": spent["batches"],
        "legs": spent["legs"],
        # Only a parent that HAS been repaired can be exhausted; a cap that has
        # never been exercised must not pre-label the parent as dead.
        "exhausted": judgeable and bool(spent["batches"]) and not productive,
    }
    # Progress: did ANY row of this parent reach the repair tier or better?
    from wqb_harness.ledger_digest import PRODUCTIVE_ACTIONS

    productive = any(
        str(r.get("next_action") or "").strip() in PRODUCTIVE_ACTIONS
        for r in parent_rows
    )
    return {
        "parent_rows": own or parent_rows,
        "rounds": len(repair_batches),
        "legs": repair_legs,
        # Only a parent that HAS been repaired can be exhausted; a cap that has
        # never been exercised must not pre-label the parent as dead.
        "exhausted": bool(repair_batches) and not productive,
    }


def _repair_mode_errors(
    draft: dict[str, Any], cfg: dict[str, Any],
    campaign_dir: str | Path | None,
    warnings: list[str] | None = None,
) -> list[str]:
    """FIX(V4): enforce repair round cap + near-gate gap from settings.yaml.

    V3: the gap is a WARNING, not a wall, when the caller explicitly declares a
    symptom (--force-repair). Refusing outright meant a parent at 1.04 against
    the 1.25 RA line - 16.8% short, i.e. exactly the near-gate seed repair exists
    for - could never be operated on, so the only remaining move was to bypass the
    gate with --mode probe and burn a slot unguarded. A forced repair is still
    capped by the round limit and is reported as an audit warning.
    """
    eg = cfg.get("expression_gate") or {}
    max_rounds = int(eg.get("precheck_repair_max_rounds", 2))
    max_gap_pct = float(eg.get("precheck_repair_max_gap_pct", 25.0))
    force = bool(draft.get("force_repair")) or str(draft.get("symptom") or "").strip() != ""
    warn_box = warnings if warnings is not None else []
    errors: list[str] = []
    parent = str(draft.get("parent_alpha_id") or "")
    if not campaign_dir or not parent:
        return errors
    ledger = _repair_ledger(campaign_dir, parent)
    if ledger is None:
        return errors
    parent_rows: list[dict[str, str]] = ledger["parent_rows"]
    rounds = int(ledger["rounds"])
    if rounds >= max_rounds:
        # V2 §2.2: the round cap alone was a bare "you may not". Two full repair
        # rounds with NOTHING at NEXT_ROUND_REPAIR or better is the documented
        # freeze ("same candidate rescued twice, still 0 passes -> skip forever"),
        # so report that instead of merely counting rounds.
        if ledger["exhausted"]:
            errors.append(
                f"REPAIR_EXHAUSTED for parent {parent}: {rounds} repair round(s) "
                f"({ledger['legs']} legs) and no candidate reached "
                f"NEXT_ROUND_REPAIR or better; skip this parent, go back to explore "
                f"or change the skeleton"
            )
        else:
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
        gap_pct = ((gate - sharpe) / gate * 100.0) if gate > 0 else 0.0
        if gap_pct > max_gap_pct:
            if force:
                # A declared symptom turns the gap into an auditable warning: the
                # round cap still applies, so this cannot become infinite polish.
                warn_box.append(
                    f"FORCED_REPAIR_GAP: parent {parent} is {gap_pct:.1f}% below "
                    f"{gate:.2f} (> {max_gap_pct:.0f}%); proceeding on the declared symptom"
                )
            else:
                errors.append(
                    f"repair near-gate gap for parent {parent}: "
                    f"sharpe={sharpe:.3f} is >{max_gap_pct:.0f}% below {gate:.2f}; "
                    "use --mode explore, or --force-repair with an explicit --symptom"
                )
        break
    return errors


def _diagnose_mode_errors(
    draft: dict[str, Any], cfg: dict[str, Any],
    campaign_dir: str | Path | None,
) -> list[str]:
    """L4: ``diagnose`` controls ONE promising parent, one variable at a time.

    The old three-way split left a dead zone: ``explore`` banned reused skeletons,
    ``repair`` demanded a parent within 10% of the gate, and ``probe`` capped the
    batch at 2 - so a Sharpe -1.60 or +0.95 lead (the actual research frontier)
    could not be simulated at all. ``diagnose`` legalises controlled variation on
    a known parent: sign flip / neutralization / decay / truncation only.
    """
    eg = cfg.get("expression_gate") or {}
    sim_cfg = cfg.get("simulation") or {}
    errors: list[str] = []
    parent = str(draft.get("parent_alpha_id") or "")
    if not parent:
        return ["--mode diagnose requires --parent-alpha-id (the alpha being diagnosed)"]
    # V2 §2.1: one diagnose batch is a full 8-variant single-variable sweep
    # (Universe -> neutralization -> Decay(0,5,22,66)). 6 could not even express it.
    cap = int(eg.get("precheck_diagnose_max_variants", 8))
    exprs = [str(e) for e in (draft.get("expressions") or [])]
    if not exprs:
        exprs = [
            str(it.get("expression") or "") if isinstance(it, dict) else str(it)
            for it in (draft.get("batch") or [])
        ]
    if len(exprs) > cap:
        errors.append(
            f"diagnose batch has {len(exprs)} variants > {cap} per-parent cap"
        )
    # V2 §2.1: diagnose has its OWN per-parent leg budget, kept separate from the
    # repair surgeries (default_max_diagnose_legs_per_seed vs
    # default_max_polish_legs_per_seed). Sharing one pool let a wide diagnostic
    # sweep silently consume the two surgeries the seed was saved for.
    diag_cap = int(sim_cfg.get("default_max_diagnose_legs_per_seed", 8))
    if campaign_dir:
        from wqb_harness.ledger_digest import read_index_rows as _rir

        _rows = _rir(campaign_dir)
        _parent_rows = [
            r for r in _rows
            if r.get("alpha_id") == parent
            or str(r.get("parent_alpha_id") or "") == parent
        ]
        _prior = _mode_batches_for_parent(campaign_dir, _parent_rows, "diagnose")["legs"]
        if _prior + len(exprs) > diag_cap:
            errors.append(
                f"diagnose legs per seed exceeded for parent {parent}: "
                f"{_prior} already spent + {len(exprs)} new > {diag_cap} "
                f"(separate from the repair budget)"
            )
    # The batch may only vary ONE axis per variant relative to the parent.
    parent_rec = _parent_expression(campaign_dir, parent)
    if parent_rec:
        p_expr = str(parent_rec.get("expression") or "")
        p_set = parent_rec.get("settings") or {}
        for expr in exprs:
            if not expr or expr == p_expr:
                continue
            changed = _single_axis_change(
                p_expr, expr, draft.get("settings") or {}, p_set,
                cfg=cfg, mode="diagnose",
            )
            if not changed:
                errors.append(
                    "diagnose variant changes multiple axes at once; move one "
                    "variable (sign / neutralization / decay / truncation / "
                    "canonical window) per variant"
                )
                break
    # A batch may span several cross-scale windows (e.g. 21/126/252), but adjacent
    # windows must still be >=1.5x apart. This blocks 60/63/66 clumps that each
    # pass the pairwise test against the parent only by accident.
    if parent_rec:
        from wqb_harness.core.ast_corrector import _parse_fastexpr

        canonical_set = {
            int(w) for w in (cfg.get("anti_overfit_and_dedup") or {}).get("canonical_windows") or []
        }
        p_windows = _window_constants(_parse_fastexpr(p_expr)[0])
        windows: set[int] = set()
        for expr in exprs:
            if not expr:
                continue
            for (old, _), (new, _) in zip(p_windows, _window_constants(_parse_fastexpr(expr)[0])):
                if old != new and old in canonical_set and new in canonical_set:
                    windows.add(new)
        ordered = sorted(windows)
        for a, b in zip(ordered, ordered[1:]):
            if max(a, b) / min(a, b) < 1.5:
                errors.append(
                    f"diagnose window variants {a} and {b} are too close "
                    "(<1.5x); use cross-scale canonical windows"
                )
                break
    return errors


def _parent_expression(campaign_dir: str | Path | None, parent: str) -> dict[str, Any] | None:
    """Locate one parent record (expression + settings) in the campaign batches."""
    if not campaign_dir:
        return None
    batches = Path(campaign_dir) / "batches"
    if not batches.is_dir():
        return None
    for path in sorted(batches.glob("batch_*_results.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        for rec in (payload.get("results") or []) if isinstance(payload, dict) else []:
            if isinstance(rec, dict) and str(rec.get("alpha_id")) == str(parent):
                return rec
    return None


_WINDOW_OPS = frozenset({
    "ts_mean", "ts_delta", "ts_std_dev", "ts_rank", "ts_zscore",
    "ts_corr", "ts_backfill", "group_backfill", "ts_decay_linear",
    "ts_decay_exp_window", "ts_sum", "ts_max", "ts_min", "ts_arg_max",
    "ts_arg_min", "ts_product", "ts_quantile", "ts_scale", "ts_skew",
    "ts_kurtosis", "ts_median", "ts_count_nans", "ts_covariance",
})


def _integer_constants(tree: ast.AST) -> list[tuple[int, int, bool]]:
    """Collect (value, source position, is_window_arg) for every integer literal."""
    window_positions: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.id if isinstance(node.func, ast.Name) else ""
        if name not in _WINDOW_OPS:
            continue
        for arg in node.args:
            if (isinstance(arg, ast.Constant) and isinstance(arg.value, int)
                    and not isinstance(arg.value, bool)):
                window_positions.add(
                    getattr(arg, "col_offset", -1) * 10000 + getattr(arg, "lineno", 0)
                )
    out: list[tuple[int, int, bool]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, int) \
                and not isinstance(node.value, bool):
            pos = getattr(node, "col_offset", -1) * 10000 + getattr(node, "lineno", 0)
            out.append((int(node.value), pos, pos in window_positions))
    return out


def _window_constants(tree: ast.AST) -> list[tuple[int, int]]:
    """Compatibility view: only the window-arg integers of a tree."""
    return [(value, pos) for value, pos, is_window in _integer_constants(tree) if is_window]


def _is_canonical_window_step(
    parent_expr: str, child_expr: str, canonical_windows: list[Any],
    min_ratio: float = 1.5,
) -> bool:
    """True iff the two ASTs differ in exactly one window integer, cross-scale.

    ``60 -> 63`` and ``120 -> 126`` are pseudo-mutations and must stay blocked;
    both endpoints must be canonical and at least ``min_ratio`` apart.
    """
    from wqb_harness.core.ast_corrector import _parse_fastexpr

    try:
        p_tree, _ = _parse_fastexpr(str(parent_expr).strip())
        c_tree, _ = _parse_fastexpr(str(child_expr).strip())
    except (SyntaxError, ValueError):
        return False
    p_mask = copy.deepcopy(p_tree)
    c_mask = copy.deepcopy(c_tree)
    for tree in (p_mask, c_mask):
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, int)
                    and not isinstance(node.value, bool)):
                node.value = 0
        ast.fix_missing_locations(tree)
    if ast.dump(p_mask, include_attributes=False) != ast.dump(c_mask, include_attributes=False):
        return False
    p_ints = _integer_constants(p_tree)
    c_ints = _integer_constants(c_tree)
    if len(p_ints) != len(c_ints):
        return False
    diffs = [
        (pw, cw) for pw, cw in zip(p_ints, c_ints)
        if pw[0] != cw[0] or pw[1] != cw[1]
    ]
    if len(diffs) != 1:
        return False
    (w_old, _, is_window), (w_new, _, is_window_child) = diffs[0]
    if not is_window or not is_window_child:
        return False
    canonical = {int(w) for w in canonical_windows}
    if w_old not in canonical or w_new not in canonical or w_old == w_new:
        return False
    return max(w_old, w_new) / min(w_old, w_new) >= float(min_ratio)


def _single_axis_change(
    parent_expr: str, child_expr: str,
    child_settings: dict[str, Any], parent_settings: dict[str, Any],
    *,
    cfg: dict[str, Any] | None = None,
    mode: str = "",
) -> bool:
    """True when exactly ONE control axis differs (sign/neut/decay/trunc/window)."""
    axes = 0
    if str(parent_expr).strip() != str(child_expr).strip():
        # A sign flip (or reverse(...) wrap) is the ONE permitted expression edit.
        neg = f"-1 * ({parent_expr})"
        rev = f"reverse({parent_expr})"
        if str(child_expr).strip() not in {neg, rev, f"multiply(-1, {parent_expr})"}:
            from wqb_harness.core.config import load_settings as _ls

            _cfg = cfg if cfg is not None else _ls()
            canonical = list(
                (_cfg.get("anti_overfit_and_dedup") or {}).get("canonical_windows") or []
            )
            if str(mode) == "diagnose" and _is_canonical_window_step(
                parent_expr, child_expr, canonical,
            ):
                axes += 1
            else:
                axes += 2  # any other edit counts as a structural change, not a control
    for key in ("neutralization", "decay", "truncation"):
        if str(child_settings.get(key, parent_settings.get(key))) != str(
            parent_settings.get(key, child_settings.get(key))
        ):
            axes += 1
    return axes <= 1


def _robust_mode_errors(
    draft: dict[str, Any], cfg: dict[str, Any],
    campaign_dir: str | Path | None,
) -> list[str]:
    """L4: ``robust`` may ONLY run the deterministic torture-test variants.

    Without this, "robust" is a privileged hole in precheck: an agent could smuggle
    arbitrary new formulas past the finetune/skeleton gates by labelling the batch
    ``--mode robust``. Accepted = the exact strings produced by
    ``build_neighbor_grid`` / ``build_decay_batch`` / ``build_triple_batch`` for the
    declared parent.
    """
    errors: list[str] = []
    parent = str(draft.get("parent_alpha_id") or "")
    if not parent:
        return ["--mode robust requires --parent-alpha-id (the alpha under audit)"]
    rec = _parent_expression(campaign_dir, parent)
    if rec is None:
        return [f"--mode robust: parent {parent} not found in campaign batches"]
    from wqb_harness.robustness_audit import (
        build_decay_batch, build_neighbor_grid, build_triple_batch, decay_variant_key,
        decay_grid_for,
    )

    expr = str(rec.get("expression") or "")
    settings = rec.get("settings") or {}
    try:
        decay = int(settings.get("decay") or 0)
    except (TypeError, ValueError):
        decay = 0
    allowed: set[str] = set(build_neighbor_grid(expr))
    allowed |= set(build_triple_batch(expr))

    # A decay sweep keeps the EXPRESSION identical and varies settings.decay, so a
    # decay point is identified by the (expression, decay) PAIR - never by the
    # expression string alone. The old code added `decay_variant_key(expr, d)`
    # (= "expr [decay=N]") to `allowed` and then compared the DRAFT's bare
    # expression against it, so the two could never match and 100% of decay grids
    # were rejected as "foreign". Decay is judged on the settings channel below.
    allowed_decays: set[int] = {
        int(point["settings"]["decay"])
        for point in build_decay_batch(expr, current_decay=decay)
    }
    draft_settings = draft.get("settings") or {}
    try:
        draft_decay = int(draft_settings.get("decay") or 0)
    except (TypeError, ValueError):
        draft_decay = 0

    exprs = [str(e) for e in (draft.get("expressions") or [])]
    if not exprs:
        exprs = [
            str(it.get("expression") or "") if isinstance(it, dict) else str(it)
            for it in (draft.get("batch") or [])
        ]
    # Only a BARE expression equal to the parent is a legal decay point; anything
    # else (a neighbour or triple variant) must match the expression set exactly.
    is_decay_point = bool(exprs) and all(e.strip() == expr.strip() for e in exprs if e)
    if is_decay_point and draft_decay in allowed_decays:
        return errors
    for point in build_decay_batch(expr, current_decay=decay):
        allowed.add(decay_variant_key(expr, int(point["settings"]["decay"])))
    for e in exprs:
        if e and e not in allowed:
            errors.append(
                "--mode robust only accepts deterministic audit variants "
                "(neighbour grid / decay platform / rank-sign-winsorize triple); "
                f"rejected foreign expression: {e[:80]}"
                + (
                    f" (decay={draft_decay} is not in the platform {sorted(allowed_decays)})"
                    if is_decay_point else ""
                )
            )
            break
    return errors


def _hypothesis_text(item: dict[str, Any]) -> str:
    """Read the economic hypothesis from a draft item (name aliases supported)."""
    for key in ("hypothesis", "rationale", "idea"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


_PLACEHOLDER_HYPOTHESES = {"test", "todo", "tbd", "n/a", "na", "none", "xxx"}


def _hypothesis_errors(
    item_metas: list[dict[str, Any]], *, min_chars: int = 15,
    min_distinct: int = 2,
) -> list[str]:
    """Explore-only hard gate: every leg needs a real, non-placeholder hypothesis."""
    errors: list[str] = []
    hypotheses: list[str] = []
    for idx, meta in enumerate(item_metas, 1):
        text = _hypothesis_text(meta)
        if not text or len(text) < min_chars or text.lower() in _PLACEHOLDER_HYPOTHESES:
            errors.append(
                f"MISSING_HYPOTHESIS: item #{idx} needs a non-placeholder "
                f"hypothesis (>= {min_chars} chars)"
            )
        else:
            hypotheses.append(text)
    if len(item_metas) >= 4 and len(set(hypotheses)) < min_distinct:
        errors.append(
            f"DUPLICATE_HYPOTHESIS: batch of {len(item_metas)} has only "
            f"{len(set(hypotheses))} distinct hypothesis "
            f"(need >= {min_distinct})"
        )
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
    sim_mode: str | None = None,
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
    # L4: probe used to be its own 2-expression dead zone. It is now an ALIAS of
    # diagnose whenever a parent is declared, so old commands keep working while a
    # real controlled-variation batch becomes legal.
    if str(mode) == "probe" and str(draft.get("parent_alpha_id") or ""):
        mode = "diagnose"
    raw = draft.get("expressions")
    if raw is None:
        batch = draft.get("batch") or []
        raw = [item.get("expression", "") if isinstance(item, dict) else str(item) for item in batch]
    expressions = [str(e) for e in raw]
    # Draft item metadata (hypothesis / rationale / idea) travels with each leg
    # into the report so PPA submission can reuse it for its Description.
    _draft_items = draft.get("batch") or draft.get("expressions") or []
    item_metas = [it if isinstance(it, dict) else {"expression": str(it)}
                  for it in _draft_items]

    db_path = Path(fingerprint_db or DEFAULT_FINGERPRINT_DB)
    conn = _init_fingerprint_store(db_path)
    settings = _fingerprint_settings(cfg, draft)
    # L2: mode-aware dedup. ``seen_full`` holds MD5s that were ALREADY simulated at
    # FULL quality; ``seen_modes`` keeps the weaker QUICK record so a FULL upgrade
    # is allowed exactly once.
    incoming_mode = "QUICK" if str(sim_mode or "").strip().upper() == "QUICK" else "FULL"
    seen_modes: dict[str, str] = {}
    for _md5, _m in conn.execute(
        "SELECT md5, COALESCE(sim_mode, 'FULL') FROM fingerprints"
    ):
        seen_modes[str(_md5)] = str(_m or "FULL").upper()
    seen: set[str] = set(seen_modes)
    # Skeleton HISTORY (prior batches) is immutable during this run; in-batch
    # duplicates are arbitrated by _same_skeleton_window_flood, not 1-strike kills.
    history_skeletons: dict[str, str] = {
        str(row[0]): str(row[1] or "FULL").upper()
        for row in conn.execute(
            "SELECT skeleton_hash, COALESCE(sim_mode, 'FULL') FROM skeletons"
        )
    }
    # Only FULL skeletons are hard history; a QUICK skeleton may be promoted once.
    history_skeletons_full = {
        sk for sk, mode in history_skeletons.items() if mode == "FULL"
    }
    # S3: the CROSS-CAMPAIGN reuse counters are read BEFORE this batch is charged,
    # otherwise a batch is judged against legs it is itself paying for (an
    # off-by-one that rejected the second legitimate reuse at limit=2).
    _shared_topology_before: dict[str, int] = {}
    _shared_dataset = _dataset_hint(draft)
    if _shared_dataset:
        try:
            _shared_topology_before = dataset_topology_usage(
                _shared_dataset, fingerprint_db=db_path,
            )
        except Exception:  # noqa: BLE001 - advisory counter
            _shared_topology_before = {}
    # R1: dual-read candidate MD5s against the historical wqb_state.db. That
    # projection now carries simulation_mode, so it must be folded into the SAME
    # mode-aware verdict as the fingerprint store: a QUICK row in alphas_record is
    # promotable exactly once, while a FULL row is permanent history. Reading it as
    # a blind hit set (the old behaviour) meant the projection wrote the very row
    # that then dead-locked the promotion path.
    history_modes: dict[str, str] = {}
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
            _wanted = raw_md5s | repaired_md5s
            _fn = getattr(history_storage, "get_existing_md5_modes", None)
            if callable(_fn):
                history_modes = {
                    str(k): str(v or "FULL").upper() for k, v in _fn(_wanted).items()
                }
            else:  # pragma: no cover - older storage without the mode column
                history_modes = {
                    str(m): "FULL"
                    for m in history_storage.get_existing_md5_set(_wanted)
                }
        except Exception:  # pragma: no cover - defensive: history DB is optional
            history_modes = {}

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
                strict_catalogue=strict_catalogue, mode=mode,
                enforce_lesson61=_channel_enforcement(
                    channel, allow_ppa_dual=allow_ppa_dual, delay=settings.delay
                ),
            )
            errors.extend(gate.errors)
            warnings.extend(gate.warnings)
            repaired = gate.repaired_expression or expr
            _ch_errors, _ch_warnings, _route_hint = _check_channel(
                repaired, channel, delay=settings.delay,
                allow_ppa_dual=allow_ppa_dual, cfg=cfg, mode=mode,
            )
            errors.extend(_ch_errors)
            warnings.extend(_ch_warnings)
            # P1-5: a [PPA+ATOM] DUAL alpha is still a Pure-ATOM submission, so the
            # implied-pv1 guard must run for it too. The old condition skipped the
            # check exactly when allow_ppa_dual was set, which is the only case the
            # dual routing is used for - i.e. the guard never ran where it mattered.
            # RA slots are excluded: a plain RA batch that merely passed the dual
            # flag is not claiming Single-Dataset, so pv1 is legal there.
            if channel == "ATOM" or (allow_ppa_dual and channel != "RA"):
                errors.extend(_atom_contamination(repaired, cfg))

            md5 = compute_alpha_md5(repaired, settings)
            # R1: ONE mode-aware verdict, fed by BOTH fact sources. The fingerprint
            # store is the upstream record; alphas_record is the downstream
            # projection that P0-1 populates. Consulting only one of them (or
            # treating the projection as an unconditional hit) is what dead-locked
            # `wqb sim --upgrade-full --live`: the QUICK row it had just written was
            # read back as "already simulated", before the FULL branch could run.
            _prior_mode = _strongest_mode(seen_modes.get(md5), history_modes.get(md5))
            if _prior_mode == "FULL":
                errors.append(
                    "Duplicate FULL MD5 fingerprint (this expression already has a "
                    "FULL simulation; change the structure or open a new campaign)"
                )
            elif _prior_mode == "QUICK":
                # L2: FULL may legitimately upgrade a QUICK record (the promotion
                # path), while a repeated QUICK is still a duplicate.
                if incoming_mode == "FULL":
                    warnings.append(
                        "Upgrading prior QUICK simulation to FULL (mode-aware MD5)"
                    )
                else:
                    errors.append(
                        "Duplicate MD5 fingerprint (already simulated or earlier in batch)"
                    )
            seen.add(md5)
            seen_modes.setdefault(md5, incoming_mode)
            try:
                sk = skeleton_hash(repaired, settings)
                # FIX: only a skeleton simulated in a PREVIOUS batch blocks here.
                # Intra-batch duplicates are arbitrated by _same_skeleton_window_flood
                # (<= max_same per field+skeleton), so the documented "<=2 window
                # variants per batch" allowance is no longer welded to a 1-strike kill.
                # L2: a QUICK skeleton is NOT permanent history - the FULL promotion
                # of that very skeleton has to get through.
                if str(mode) == "explore" and sk in history_skeletons_full:
                    errors.append("Skeleton already simulated in an earlier batch (same region/delay/universe)")
            except Exception:
                sk = ""

            # FIX: in explore mode the window-flood guard (<=2 per skeleton) owns
            # intra-batch arbitration; a hard 1-strike kill here contradicted it.
            # L4: robust is a deterministic torture test whose whole point IS the
            # +-1 window / decay-grid neighbours, and diagnose controls variation on
            # ONE parent - a finetune ban is meaningless in both.
            # R1: upgrade_full pairs ONE promoted expression with its own rank()
            # sibling, which is by construction a same-structure variant. The
            # finetune ban exists to stop signal hunting, not to veto the audit
            # batch, so the promotion mode is exempt together with the other
            # deliberately-varied modes.
            if str(mode) not in {"explore", "robust", "diagnose", "upgrade_full"}:
                for prev in expressions[:idx]:
                    if prev != expr and is_pure_parameter_finetune(prev, expr):
                        errors.append("Pure parameter finetune of an earlier batch item")
                        break
            elif str(mode) == "diagnose":
                # A cross-scale canonical window is an axis, not a finetune. The
                # 60->63 pseudo-mutation still fails _is_canonical_window_step and
                # stays blocked here; explore/repair keep the blanket ban.
                canonical = list(
                    (cfg.get("anti_overfit_and_dedup") or {}).get("canonical_windows") or []
                )
                for prev in expressions[:idx]:
                    if prev == expr or not is_pure_parameter_finetune(prev, expr):
                        continue
                    if not _is_canonical_window_step(prev, expr, canonical):
                        errors.append("Pure parameter finetune of an earlier batch item")
                        break

            ok = not errors
            items.append(PrecheckItem(
                index=idx, expression=expr, ok=ok,
                repaired_expression=repaired if repaired != expr else "",
                errors=errors, warnings=warnings, md5=md5,
                route_hint=_route_hint if ok else "",
                hypothesis=_hypothesis_text(item_metas[idx - 1])
                if idx - 1 < len(item_metas) else "",
            ))
            if ok and persist:
                conn.execute(
                    "INSERT INTO fingerprints(md5, expression, sim_mode) VALUES (?, ?, ?) "
                    "ON CONFLICT(md5) DO UPDATE SET "
                    "sim_mode = CASE WHEN excluded.sim_mode = 'FULL' THEN 'FULL' "
                    "ELSE COALESCE(fingerprints.sim_mode, 'FULL') END",
                    (md5, repaired, incoming_mode),
                )
                if sk:
                    conn.execute(
                        "INSERT INTO skeletons(skeleton_hash, expression, exact_md5, sim_mode) "
                        "VALUES (?, ?, ?, ?) ON CONFLICT(skeleton_hash) DO UPDATE SET "
                        "sim_mode = CASE WHEN excluded.sim_mode = 'FULL' THEN 'FULL' "
                        "ELSE COALESCE(skeletons.sim_mode, 'FULL') END",
                        (sk, repaired, md5, incoming_mode),
                    )
        if persist:
            # S3: charge the shared dataset budget with the legs this batch actually
            # accepted, AFTER the diversity gate has read the pre-batch counts.
            if _shared_dataset:
                try:
                    from wqb_harness.core.optimization_guard import (
                        expression_topology_skeleton as _topo,
                    )

                    _bump_dataset_topology(
                        conn, _shared_dataset,
                        [_topo(i.repaired_expression or i.expression)
                         for i in items if i.ok],
                    )
                except Exception:  # noqa: BLE001 - shared counter is advisory
                    pass
            conn.commit()
    finally:
        conn.close()

    passed = sum(1 for i in items if i.ok)
    batch_errors: list[str] = []
    batch_warnings: list[str] = []
    if str(mode) == "explore":
        # Economic hypothesis is a first-class exploration input: a leg without
        # a real mechanism is an operator casserole that happened to lint clean.
        batch_errors.extend(_hypothesis_errors(item_metas))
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
                _land = compute_memory_landscape(
                    _rows, channel=channel, dataset_id=_dataset_hint(draft),
                )
                _cooldown = set(_land.get("cooldown_buckets") or [])
                _hot = dict(_land.get("hot_skeletons") or {})
                # L3: the campaign's own history is judged on the operator topology,
                # matching what the diversity gate now compares against.
                from wqb_harness.core.optimization_guard import expression_topology_skeleton
                _known = {
                    expression_topology_skeleton(str(r.get("expression") or ""))
                    for r in _rows
                }
            except Exception:
                pass
        # P1-5: the OFFICIAL verified skeletons count as "known" too. Without them a
        # batch built from knowledge/templates/verified_skeletons.md was scored as
        # 100% novel, so the template-share check (<=50%) never fired on it.
        # Cached: precheck must stay sub-second, and this file changes rarely.
        _known |= _verified_skeleton_hashes()
        # S3: fold in the CROSS-CAMPAIGN reuse counts for this dataset. A miner
        # working alone never sees a sibling track working the same template, so
        # three orthogonal hypotheses each reused it "only twice" and together
        # burned six legs on one idea. The count is keyed by dataset, not campaign,
        # and it is the state BEFORE this batch (see _shared_topology_before).
        for _sk, _n in _shared_topology_before.items():
            if int(_n) > int(_hot.get(_sk, 0) or 0):
                _hot[_sk] = int(_n)
        batch_errors.extend(_batch_quota_errors(
            item_metas, cfg, mode=mode,
            known_template_skeletons=_known, cooldown_buckets=_cooldown,
            hot_skeleton_counts=_hot,
        ))
        if _same_skeleton_window_flood(item_metas, cfg):
            batch_errors.append("explore batch rejected: >2 same-field same-skeleton window-only variants")
    elif str(mode) == "repair":
        batch_errors.extend(
            _repair_mode_errors(draft, cfg, campaign_dir, warnings=batch_warnings)
        )
    elif str(mode) == "diagnose":
        batch_errors.extend(_diagnose_mode_errors(draft, cfg, campaign_dir))
    elif str(mode) == "robust":
        batch_errors.extend(_robust_mode_errors(draft, cfg, campaign_dir))
    # L2 (revision 3): a FROZEN axis is a CODE gate, not advice in a briefing.
    # After 5 batches with no progress the axis (field family x topology x
    # neutralisation) is exhausted, and re-entering it - typically by nudging the
    # window, which is what a spinning agent actually does - must be refused here.
    # Changing any of the three components lifts the freeze, and diagnose /
    # repair / robust are exempt because they are how the axis gets its last honest
    # reading rather than another attempt at the same idea.
    if campaign_dir:
        try:
            from wqb_harness.core.axis_freeze import check_axis

            _axis = check_axis(
                campaign_dir,
                [it.repaired_expression or it.expression for it in items],
                (draft.get("settings") or {}),
                mode=mode,
            )
            for _label in _axis.get("blocked") or []:
                batch_errors.append(
                    "axis FROZEN (5 batches without progress): " + _label
                    + " -> change the field family, the operator skeleton, or the"
                    " neutralisation axis (the freeze lifts automatically); see"
                    " `wqb brief -> stall`"
                )
        except Exception:  # noqa: BLE001 - a broken ledger must not wedge the gate
            pass
    # L3: a confirmed DEAD field family is a hard stop; a candidate is a warning.
    # Splitting them HERE (rather than in the writer) is what makes the human
    # confirmation meaningful: the agent's own conclusion never blocks work, only
    # stops it from being repeated silently.
    try:
        from wqb_harness.state_gov import dead_path_hits

        for _state, _family in dead_path_hits(
            [it.repaired_expression or it.expression for it in items]
        ):
            if _state == "DEAD":
                batch_errors.append(
                    f"field family '{_family}' is a CONFIRMED dead path (L3): see"
                    " .agents/skills/wqb-repair/references/dead-paths.md; a human"
                    " confirmed this, so it will not be retried"
                )
            else:
                batch_warnings.append(
                    f"DEAD_PATH_CANDIDATE field family '{_family}' ({_state}, not"
                    " human-confirmed): review dead-paths.md before spending legs"
                )
    except Exception:  # noqa: BLE001 - knowledge layer must not wedge precheck
        pass
    return PrecheckReport(
        channel=channel, total=len(items), passed=passed,
        rejected=len(items) - passed, items=items, batch_errors=batch_errors,
        batch_warnings=batch_warnings,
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
    sim_mode: str | None = None,
) -> PrecheckReport:
    """Load a draft JSON file and precheck it."""
    draft = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return precheck_batch(
        draft, channel=channel, cfg=cfg, allow_ppa_dual=allow_ppa_dual,
        fingerprint_db=fingerprint_db, history_storage=history_storage, mode=mode,
        strict_catalogue=strict_catalogue, campaign_dir=campaign_dir,
        sim_mode=sim_mode,
    )


__all__ = [
    "PrecheckItem", "PrecheckReport", "precheck_batch", "precheck_from_file",
    "record_fingerprint", "DEFAULT_FINGERPRINT_DB", "VALID_CHANNELS",
]
