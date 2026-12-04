"""Step 3: three-stage concurrent simulation runner (thin orchestration).

Pipeline: precheck (ast_sandbox) -> simulate (injectable adapter, dry-run by default)
-> raw results JSON on disk. stdout carries only a compact TSV; no big JSON/PnL
ever reaches the console. Live mode is a deliberate swap of ``adapter``; this
module never submits an alpha and never auto-authorizes anything.
"""
import json
from pathlib import Path
from typing import Any

from wqb_harness.ast_sandbox import precheck_batch, record_fingerprint
from wqb_harness.core.batch_policy import batch_bounds, chunk_expressions
from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimSettings, SimResult
from wqb_harness.core.task_exchange import atomic_write_text


def _draft_expressions(draft: dict[str, Any]) -> list[str]:
    raw = draft.get("expressions")
    if raw is None:
        raw = [
            item.get("expression", "") if isinstance(item, dict) else str(item)
            for item in (draft.get("batch") or [])
        ]
    return [str(e) for e in raw]


def _settings_from_draft(draft: dict[str, Any], cfg: dict[str, Any]) -> SimSettings:
    sim = dict(cfg.get("simulation") or {})
    sim.update(draft.get("settings") or {})
    return SimSettings(
        region=str(sim.get("region", "USA")),
        universe=str(sim.get("universe", "TOP3000")),
        delay=int(sim.get("delay", 1)),
        neutralization=str(sim.get("neutralization", "SUBINDUSTRY")),
        decay=int(sim.get("decay", 0)),
        truncation=float(sim.get("truncation", 0.08)),
        max_trade=str(sim.get("max_trade", "OFF")),
    )


def results_to_records(results: list[SimResult]) -> list[dict[str, Any]]:
    """Strip heavy PnL series into compact index records (facts stay on disk)."""
    out = []
    for r in results:
        out.append({
            "alpha_id": r.alpha_id,
            "expression": r.expression,
            "region": r.settings.region,
            "universe": r.settings.universe,
            "delay": r.settings.delay,
            "sharpe": r.sharpe,
            "fitness": r.fitness,
            "turnover": r.turnover,
            "margin_bps": r.margin_bps,
            "checks": r.checks,
            "gate_status": "UNKNOWN",
            "failure_reason": "DRY_RUN_NO_LIVE_METRICS",
        })
    return out


def run_sim(
    campaign_dir: str | Path,
    draft_path: str | Path,
    *,
    channel: str = "RA",
    cfg: dict[str, Any] | None = None,
    adapter: Any | None = None,
    history_storage: Any | None = None,
    fingerprint_db: str | Path | None = None,
    allow_ppa_dual: bool = False,
    live: bool = False,
    db: str | Path | None = None,
    mode: str = "probe",  # FIX(ced11a4-audit): forward precheck mode
) -> dict[str, Any]:
    """Run one campaign batch end-to-end and return a compact summary.

    ``adapter`` must expose ``submit_multi_simulation(expressions, settings)``.
    When omitted, DryRunWQBAdapter is used (0 API / 0 quota).
    """
    cfg = cfg if cfg is not None else load_settings()
    camp = Path(campaign_dir)
    if live and history_storage is None and db is not None:
        from wqb_harness.core.storage import StorageManager

        history_storage = StorageManager(db_path=db, config=cfg)
    batches_dir = camp / "batches"
    batches_dir.mkdir(parents=True, exist_ok=True)
    draft = json.loads(Path(draft_path).read_text(encoding="utf-8-sig"))
    expressions = _draft_expressions(draft)
    settings = _settings_from_draft(draft, cfg)

    # Stage 1: deterministic precheck (fail-closed).
    report = precheck_batch(
        draft, channel=channel, cfg=cfg, allow_ppa_dual=allow_ppa_dual,
        fingerprint_db=fingerprint_db, history_storage=history_storage, mode=mode,
    )
    if not report.ok:
        return {
            "ok": False, "stage": "precheck",
            "rejected": report.rejected, "total": report.total,
            "errors": [e for i in report.items for e in i.errors],
        }

    accepted = [i.repaired_expression or i.expression for i in report.items]
    # Stage 2: pack into legal batch windows and simulate.
    if adapter is None:
        if live:
            # Explicit opt-in only: real network + quota. Keyword args required.
            from wqb_harness.core.auth import create_session_cached, invalidate_session_cache
            from wqb_harness.core.wqb_adapter import WQBAdapter

            session = create_session_cached(cfg)
            adapter = WQBAdapter(config=cfg, storage=history_storage, session=session)

            # 401 -> drop the shared session cache and re-login exactly once.
            def _reauth_once() -> None:
                invalidate_session_cache()
                with adapter._session_lock:
                    adapter.session = None
                    adapter.session = create_session_cached(cfg)

            adapter._force_reauthenticate = _reauth_once
        else:
            from wqb_harness.core.dry_run_adapter import DryRunWQBAdapter

            adapter = DryRunWQBAdapter(data_dir=camp, config=cfg)
    _min, _default, max_size = batch_bounds(cfg, settings.region)
    chunks, _remainder = chunk_expressions(accepted, max_size, min_size=_min)
    if _remainder:
        return {
            "ok": False, "stage": "pack",
            "errors": [f"sub-minimum remainder cannot be simulated: {_remainder}"],
        }
    all_results: list[SimResult] = []
    for chunk in chunks:
        all_results.extend(adapter.submit_multi_simulation(chunk, settings))

    # Stage 3: persist facts on disk (raw JSON), compact summary to caller.
    batch_no = len(list(batches_dir.glob("batch_*_results.json"))) + 1
    raw_path = batches_dir / f"batch_{batch_no:03d}_results.json"
    payload = {
        "batch": batch_no,
        "channel": channel,
        "mode": type(adapter).__name__,
        "settings": settings.model_dump(mode="json"),
        "results": [r.model_dump(mode="json") for r in all_results],
    }
    atomic_write_text(raw_path, json.dumps(payload, ensure_ascii=False, indent=2))

    # Post-sim: persist fingerprints so later stages never re-burn quota.
    # FIX: only a REAL simulation may pollute the global fingerprint store.
    # DryRun is a free offline rehearsal - persisting it would make the very next
    # `sim --live` on the same draft fail as "duplicate MD5/skeleton".
    if live:
        for item in report.items:
            record_fingerprint(
                item.md5, item.repaired_expression or item.expression,
                fingerprint_db=fingerprint_db, settings=settings,
            )

    return {
        "ok": True,
        "batch": batch_no,
        "simulated": len(all_results),
        "results_file": str(raw_path.relative_to(camp)),
        "channel": channel,
        "mode": type(adapter).__name__,
    }


__all__ = ["run_sim", "results_to_records"]
