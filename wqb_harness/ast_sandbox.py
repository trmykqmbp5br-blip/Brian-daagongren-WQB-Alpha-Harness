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

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT, load_settings
from wqb_harness.core.expression_gate import check_expression
from wqb_harness.core.models import SimSettings
from wqb_harness.core.op_compressor import measure_expression_complexity
from wqb_harness.core.optimization_guard import is_pure_parameter_finetune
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

    @property
    def ok(self) -> bool:
        return self.rejected == 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "channel": self.channel,
            "total": self.total,
            "passed": self.passed,
            "rejected": self.rejected,
            "ok": self.ok,
            "items": [i.as_dict() for i in self.items],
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
                   allow_ppa_dual: bool = False) -> list[str]:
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
    if channel == "PPA":
        if m.genius_distinct_ops > 8 or m.field_count > 3:
            return [
                f"PPA slot requires genius_distinct_ops<=8 and fields<=3; "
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


def _fingerprint_settings(cfg: dict[str, Any]) -> SimSettings:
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
    conn.commit()
    return conn


def record_fingerprint(
    md5: str, expression: str, *, fingerprint_db: str | Path | None = None
) -> None:
    """Persist a fingerprint after a simulation is submitted (Step 3 hook)."""
    db_path = Path(fingerprint_db or DEFAULT_FINGERPRINT_DB)
    conn = _init_fingerprint_store(db_path)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO fingerprints(md5, expression) VALUES (?, ?)",
            (md5, expression),
        )
        conn.commit()
    finally:
        conn.close()


def precheck_batch(
    draft: dict[str, Any],
    *,
    channel: str = "RA",
    cfg: dict[str, Any] | None = None,
    fingerprint_db: str | Path | None = None,
    history_storage: Any | None = None,
    persist: bool = False,
    allow_ppa_dual: bool = False,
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
    settings = _fingerprint_settings(cfg)
    seen: set[str] = {row[0] for row in conn.execute("SELECT md5 FROM fingerprints")}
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
            gate = check_expression(
                expr, cfg=cfg, region=settings.region, delay=settings.delay,
                enforce_lesson61=_channel_enforcement(
                    channel, allow_ppa_dual=allow_ppa_dual, delay=settings.delay
                ),
            )
            errors.extend(gate.errors)
            warnings.extend(gate.warnings)
            repaired = gate.repaired_expression or expr
            errors.extend(_check_channel(
                repaired, channel, delay=settings.delay, allow_ppa_dual=allow_ppa_dual
            ))

            md5 = compute_alpha_md5(repaired, settings)
            if md5 in seen or md5 in history_hits:
                errors.append("Duplicate MD5 fingerprint (already simulated or earlier in batch)")
            seen.add(md5)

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
        if persist:
            conn.commit()
    finally:
        conn.close()

    passed = sum(1 for i in items if i.ok)
    return PrecheckReport(
        channel=channel, total=len(items), passed=passed,
        rejected=len(items) - passed, items=items,
    )


def precheck_from_file(
    path: str | Path,
    *,
    channel: str = "RA",
    cfg: dict[str, Any] | None = None,
    fingerprint_db: str | Path | None = None,
    history_storage: Any | None = None,
    allow_ppa_dual: bool = False,
) -> PrecheckReport:
    """Load a draft JSON file and precheck it."""
    draft = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return precheck_batch(
        draft, channel=channel, cfg=cfg, allow_ppa_dual=allow_ppa_dual,
        fingerprint_db=fingerprint_db, history_storage=history_storage,
    )


__all__ = [
    "PrecheckItem", "PrecheckReport", "precheck_batch", "precheck_from_file",
    "record_fingerprint", "DEFAULT_FINGERPRINT_DB", "VALID_CHANNELS",
]
