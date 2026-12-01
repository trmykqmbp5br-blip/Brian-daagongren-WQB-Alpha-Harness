"""T08 job handlers: real pipeline execution wired to existing harness modules."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable

from wqb_harness.core.config import DEFAULT_DATA_DIR, PACKAGE_ROOT

logger = logging.getLogger(__name__)


def _resolve_storage(storage: Any | None, cfg: dict[str, Any], dry_run: bool) -> Any:
    if storage is not None:
        return storage
    from wqb_harness.core.storage import StorageManager

    db_path = DEFAULT_DATA_DIR / ("wqb_dry_run_state.db" if dry_run else "wqb_state.db")
    return StorageManager(db_path=db_path, config=cfg)


def build_handlers(
    *,
    adapter_factory: Callable[[], Any],
    llm_factory: Callable[[], Any],
    cfg: dict[str, Any],
    kb_dir: Path | None = None,
    storage: Any | None = None,
    dry_run: bool = False,
) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
    """Return mapping job_type -> handler(payload) -> result dict."""

    def _kb_sync(payload: dict[str, Any]) -> dict[str, Any]:
        if dry_run:
            return {"kb_sync": "dry_run_skipped"}
        from wqb_harness.core.kb_digest import build_volumes
        from wqb_harness.core.kb_store import KBStore
        from wqb_harness.core.kb_sync import KBSyncManager

        kb = KBStore(config=cfg, kb_dir=kb_dir)
        syncer = KBSyncManager(kb, config=cfg)
        result = syncer.sync(auto_clean=bool(payload.get("auto_clean", True)))
        if bool(payload.get("build_digest", True)):
            try:
                result["digest"] = {
                    "volumes": build_volumes(kb_dir=kb_dir or (PACKAGE_ROOT / "kb"))
                }
            except Exception as exc:
                result["digest"] = {"error": str(exc)}
        return result

    def _radar(payload: dict[str, Any]) -> dict[str, Any]:
        adapter = adapter_factory()
        if adapter is None:
            return {"radar": "skipped", "reason": "no_adapter"}
        from wqb_harness.pipelines.account_radar import AccountRadarPipeline

        st = _resolve_storage(storage, cfg, dry_run)
        if hasattr(adapter, "attach_storage"):
            adapter.attach_storage(st)
        rep = AccountRadarPipeline(adapter, st, config=cfg).run(dry_run=dry_run)
        return rep.model_dump()

    def _sync_os(payload: dict[str, Any]) -> dict[str, Any]:
        raw_region = str(payload.get("region") or "ALL").upper()
        if dry_run:
            return {"sync_os": raw_region, "dry_run": True, "refreshed": {}}
        adapter = adapter_factory()
        if adapter is None:
            return {"sync_os": "skipped", "reason": "no_adapter"}
        st = _resolve_storage(storage, cfg, dry_run)
        if hasattr(adapter, "attach_storage"):
            adapter.attach_storage(st)
        stale_days = int((cfg.get("phase2") or {}).get("os_pnl_stale_days", 7))
        regions = (
            sorted((cfg.get("regions") or {"USA": {}, "DEU": {}}).keys())
            if raw_region == "ALL"
            else [raw_region]
        )
        refreshed: dict[str, int] = {}
        for reg in regions:
            try:
                refreshed[reg] = int(adapter.sync_os_alphas(reg, st, stale_days=stale_days))
            except Exception as exc:
                logger.warning("[jobs.sync_os] %s failed: %s", reg, exc)
                refreshed[reg] = -1
        return {"sync_os": raw_region, "refreshed": refreshed}

    def _seed_gen(payload: dict[str, Any]) -> dict[str, Any]:
        adapter = adapter_factory()
        llm = llm_factory()
        reg = str(payload.get("region", "USA")).upper()
        dly = int(payload.get("delay", 1))
        univ = str(payload.get("universe", "TOP3000")).upper()
        ds = str(payload.get("dataset", "fundamental6"))
        if adapter is None:
            return {"seed_gen": "skipped", "reason": "no_adapter", "region": reg, "dataset": ds}
        st = _resolve_storage(storage, cfg, dry_run)
        if hasattr(adapter, "attach_storage"):
            adapter.attach_storage(st)
        if llm is None:
            if str(cfg.get("harness", {}).get("mode", "")).lower() == "host_harness":
                import argparse as _ap
                from wqb_harness.core.task_exchange import TaskExchange
                from wqb_harness.pipelines.cli.seeds import handle_prepare_seeds

                exchange = TaskExchange(config=cfg)
                ns = _ap.Namespace(
                    region=reg, delay=dly, universe=univ, dataset=ds,
                    category=str(payload.get("category") or ds),
                    max_field_batches=int(payload.get("max_field_batches", 1)),
                    dry_run=dry_run, db_path=str(st.db_path), kb_dir=str(kb_dir) if kb_dir else None,
                    allow_interactive_persona=False,
                )
                tasks = handle_prepare_seeds(ns, cfg, exchange)
                return {
                    "seed_gen": "WAITING_FOR_AI",
                    "status": "WAITING_FOR_AI",
                    "region": reg,
                    "dataset": ds,
                    "task_paths": [str(t) for t in tasks],
                }
            return {"seed_gen": "deferred", "reason": "no_llm", "region": reg, "dataset": ds}
        from wqb_harness.pipelines.seed_generator import SeedGeneratorPipeline

        pipe = SeedGeneratorPipeline(adapter, st, llm, config=cfg)
        summary = pipe.run(
            reg, dly, univ, ds,
            category=str(payload.get("category") or ds),
            max_field_batches=int(payload.get("max_field_batches", 1)),
            dry_run=dry_run,
        )
        return summary.model_dump()

    def _enhance(payload: dict[str, Any]) -> dict[str, Any]:
        adapter = adapter_factory()
        reg = str(payload.get("region", "USA")).upper()
        dly = int(payload.get("delay", 1))
        univ = str(payload.get("universe", "TOP3000")).upper()
        ds = str(payload.get("dataset", "fundamental6"))
        if adapter is None:
            return {"enhance": "skipped", "reason": "no_adapter", "dataset": ds}
        st = _resolve_storage(storage, cfg, dry_run)
        if hasattr(adapter, "attach_storage"):
            adapter.attach_storage(st)
        from wqb_harness.core.quota import QuotaGuard
        from wqb_harness.pipelines.enhancer import SimBudgetTracker, TieredEnhancerPipeline

        max_sims = int(payload.get("max_sims") or (cfg.get("phase2") or {}).get("default_max_sims", 16))
        quota = None if dry_run else QuotaGuard(st, cfg)
        budget = SimBudgetTracker(max_sims, quota=quota)
        summary = TieredEnhancerPipeline(adapter, st, config=cfg).run(
            reg, dly, univ, ds, budget=budget, dry_run=dry_run
        )
        return summary.model_dump()

    def _distill(payload: dict[str, Any]) -> dict[str, Any]:
        st = _resolve_storage(storage, cfg, dry_run)
        from wqb_harness.core.kb_store import KBStore
        from wqb_harness.core.task_exchange import TaskExchange
        from wqb_harness.pipelines.auto_task_runner import AutoTaskRunner
        from wqb_harness.pipelines.delta_distiller import DeltaDistillerPipeline

        kb = KBStore(config=cfg, kb_dir=kb_dir)
        exchange = TaskExchange(config=cfg)
        distiller = DeltaDistillerPipeline(st, kb, exchange, config=cfg)
        task_path = distiller.prepare_distill(
            region=payload.get("region"),
            dataset_id=payload.get("dataset"),
            dry_run=dry_run,
        )
        if task_path is None:
            return {"distill": "noop_empty", "undistilled": 0}
        llm = llm_factory()
        if llm is None:
            return {"distill": "prepared_task", "task_path": str(task_path)}
        runner = AutoTaskRunner(exchange, llm, cfg)
        res_path = runner.solve(task_path)
        summary = distiller.ingest_distill(result_path=res_path, task_path=task_path)
        return summary.model_dump()

    def _prodcorr(payload: dict[str, Any]) -> dict[str, Any]:
        from wqb_harness.pipelines.prodcorr_daemon import run_daemon

        st = _resolve_storage(storage, cfg, dry_run)
        return run_daemon(
            region=str(payload.get("region", "DEU")).upper(),
            min_sharpe=float(payload.get("min_sharpe", 1.50)),
            min_fitness=float(payload.get("min_fitness", 1.15)),
            max_checks=int(payload.get("max_checks", 1)),
            dry_run=dry_run,
            db_path=st.db_path,
            once=True,
        )

    def _symptom_optimize(payload: dict[str, Any]) -> dict[str, Any]:
        from wqb_harness.core.kb_store import KBStore
        from wqb_harness.core.task_exchange import TaskExchange
        from wqb_harness.pipelines.auto_task_runner import AutoTaskRunner
        from wqb_harness.pipelines.enhancer import SimBudgetTracker
        from wqb_harness.pipelines.symptom_optimizer import SymptomOptimizerPipeline

        adapter = adapter_factory()
        st = _resolve_storage(storage, cfg, dry_run)
        if adapter is not None and hasattr(adapter, "attach_storage"):
            adapter.attach_storage(st)
        reg = str(payload.get("region", "DEU")).upper()
        ds = str(payload.get("dataset", "model109"))
        kb = KBStore(config=cfg, kb_dir=kb_dir)
        exchange = TaskExchange(config=cfg)
        opt = SymptomOptimizerPipeline(adapter, st, kb, exchange, config=cfg)
        task_path = opt.prepare_optimize(
            region=reg,
            dataset_id=ds,
            category=str(payload.get("category", "")),
            alpha_id=payload.get("alpha_id"),
            dry_run=dry_run,
        )
        if task_path is None:
            return {"symptom_optimize": "no_candidates", "region": reg, "dataset": ds}
        llm = llm_factory()
        if llm is None:
            return {
                "symptom_optimize": "WAITING_FOR_AI",
                "status": "WAITING_FOR_AI",
                "region": reg,
                "dataset": ds,
                "task_path": str(task_path),
            }
        runner = AutoTaskRunner(exchange, llm, cfg)
        res_path = runner.solve(task_path)
        budget = SimBudgetTracker(int(payload.get("max_sims", 4)))
        summary = opt.ingest_optimize(
            result_path=res_path, budget=budget, task_path=task_path, dry_run=dry_run,
        )
        return summary.model_dump()

    def _final_audit(payload: dict[str, Any]) -> dict[str, Any]:
        from wqb_harness.pipelines.enhancer import SimBudgetTracker
        from wqb_harness.pipelines.final_auditor import FinalAuditorPipeline

        adapter = adapter_factory()
        llm = llm_factory()
        if adapter is None:
            return {"final_audit": "skipped", "reason": "no_adapter"}
        st = _resolve_storage(storage, cfg, dry_run)
        if hasattr(adapter, "attach_storage"):
            adapter.attach_storage(st)
        reg = str(payload.get("region", "DEU")).upper()
        ds = str(payload.get("dataset", "model109"))
        if llm is None and str(cfg.get("harness", {}).get("mode", "")).lower() == "host_harness":
            import argparse as _ap
            from wqb_harness.core.task_exchange import TaskExchange
            from wqb_harness.pipelines.cli.audit import handle_prepare_audit

            exchange = TaskExchange(config=cfg)
            ns = _ap.Namespace(
                region=reg, dataset=ds, max_sims=int(payload.get("max_sims", 8)),
                skip_prod_corr=bool(payload.get("skip_prod_corr", False)),
                dry_run=dry_run, db_path=str(st.db_path), allow_interactive_persona=False,
            )
            task_path = handle_prepare_audit(ns, cfg, exchange)
            return {
                "final_audit": "WAITING_FOR_AI" if task_path else "no_candidates",
                "status": "WAITING_FOR_AI" if task_path else "no_candidates",
                "region": reg,
                "dataset": ds,
                "task_path": str(task_path) if task_path else None,
            }
        budget = SimBudgetTracker(max_sims=int(payload.get("max_sims", 8)))
        rep = FinalAuditorPipeline(adapter, st, llm, config=cfg).run(
            reg,
            ds,
            budget,
            skip_prod_corr=bool(payload.get("skip_prod_corr", False)),
            dry_run=dry_run,
        )
        return rep.model_dump()

    return {
        "kb_sync": _kb_sync,
        "radar": _radar,
        "sync_os": _sync_os,
        "seed_gen": _seed_gen,
        "enhance": _enhance,
        "distill": _distill,
        "prodcorr": _prodcorr,
        "symptom_optimize": _symptom_optimize,
        "final_audit": _final_audit,
    }
