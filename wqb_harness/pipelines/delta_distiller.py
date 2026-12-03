"""Task 5: Delta Gate Evaluation, Automatic 3-Fail Blocker Promotion, and Zero-Key Knowledge Distillation."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import BlockerRule, KBStore, PlaybookEntry
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError

logger = logging.getLogger(__name__)


class DistilledPlaybookItem(BaseModel):
    """Single positive experience prescription distilled from a Delta-Gate breakthrough."""

    run_id: int = Field(..., ge=1)
    title: str = Field(..., min_length=1)
    symptom: str = Field(..., min_length=1)
    tactic_signature: str = Field(..., min_length=1)
    operator_pattern: str = Field(..., min_length=1)
    evidence: str = Field(..., min_length=1)
    boundary: str = Field(..., min_length=1)
    target_scope: Literal["region_category", "region_general", "global"] = "region_category"


class DistillationBatchResponse(BaseModel):
    """Batch response schema for zero-Key ``ingest-distill``."""

    entries: list[DistilledPlaybookItem] = Field(..., min_length=1)


class DistillationSummary(BaseModel):
    """Summary returned after atomically persisting distilled entries to Layer 1 Playbooks."""

    distilled_count: int = 0
    marked_run_ids: list[int] = Field(default_factory=list)
    written_files: list[str] = Field(default_factory=list)


def evaluate_delta_gate(
    run_record: dict[str, Any],
    cfg: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Deterministically evaluate whether an optimization child passes the Delta Gate for distillation.

    Positive pass conditions (either A or B, provided SelfCorr degradation <= ``max_self_corr_degradation``):
      - Condition A (Symptom Cured): ``parent_fail_ra_count > 0`` and ``child_fail_ra_count == 0``
        and ``child_sharpe >= parent_sharpe - 0.05``
      - Condition B (Significant Leap): ``delta_sharpe >= min_delta_sharpe`` (0.25)
        and ``delta_margin_bps >= min_delta_margin_bps`` (2.0)
        and ``child_fail_ra_count <= parent_fail_ra_count``
    """
    full_cfg = cfg if cfg is not None else load_settings()
    d_cfg = full_cfg.get("delta_distiller", full_cfg)

    min_d_sharpe = float(d_cfg.get("min_delta_sharpe", 0.25))
    min_d_margin = float(d_cfg.get("min_delta_margin_bps", 2.0))
    max_sc_deg = float(d_cfg.get("max_self_corr_degradation", 0.10))

    p_sh = run_record.get("parent_sharpe")
    c_sh = run_record.get("child_sharpe")
    p_mg = run_record.get("parent_margin_bps")
    c_mg = run_record.get("child_margin_bps")
    p_ra = run_record.get("parent_fail_ra_count")
    c_ra = run_record.get("child_fail_ra_count")
    p_sc = run_record.get("parent_self_corr")
    c_sc = run_record.get("child_self_corr")

    if p_sc is not None and c_sc is not None:
        sc_diff = float(c_sc) - float(p_sc)
        if sc_diff > max_sc_deg + 1e-9:
            return False, f"SelfCorr degraded by +{sc_diff:.4f} (> {max_sc_deg:.2f})"

    d_sharpe = (
        float(run_record["delta_sharpe"])
        if run_record.get("delta_sharpe") is not None
        else (float(c_sh) - float(p_sh) if c_sh is not None and p_sh is not None else None)
    )
    d_margin = (
        float(run_record["delta_margin_bps"])
        if run_record.get("delta_margin_bps") is not None
        else (float(c_mg) - float(p_mg) if c_mg is not None and p_mg is not None else None)
    )

    # Condition A: RA cleared with negligible Sharpe loss
    ra_cleared = p_ra is not None and int(p_ra) > 0 and c_ra is not None and int(c_ra) == 0
    if ra_cleared and c_sh is not None and p_sh is not None and float(c_sh) >= float(p_sh) - 0.05 - 1e-9:
        return True, f"Condition A (RA cleared {p_ra}->0, child_sharpe={float(c_sh):.3f})"

    # Condition B: Significant Sharpe & Margin leap without RA regression
    ra_not_worse = p_ra is None or c_ra is None or int(c_ra) <= int(p_ra)
    if (
        d_sharpe is not None
        and d_margin is not None
        and d_sharpe >= min_d_sharpe - 1e-9
        and d_margin >= min_d_margin - 1e-9
        and ra_not_worse
    ):
        return True, f"Condition B (delta_sharpe=+{d_sharpe:.3f}, delta_margin=+{d_margin:.2f} bps)"

    return (
        False,
        f"Below Delta Gate (delta_sharpe={d_sharpe}, delta_margin={d_margin}, ra={p_ra}->{c_ra})",
    )


class DeltaDistillerPipeline:
    """Manages Delta Gate streak tracking, automatic Blocker promotion, and zero-Key distillation."""

    def __init__(
        self,
        storage: StorageManager,
        kb_store: KBStore,
        exchange: TaskExchange,
        *,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.storage = storage
        self.kb_store = kb_store
        self.exchange = exchange
        self.cfg = config if config is not None else load_settings()

    def evaluate_and_track_streak(self, run_record: dict[str, Any]) -> tuple[bool, str, str | None]:
        """Run Delta Gate, update ``blocker_streaks``, and auto-promote multi-parent fail streaks to Blockers.

        Anti-false-positive rules:
          - Only counts failures when ``parent_sharpe >= blocker_min_parent_sharpe`` (default 1.0)
            so weak garbage parents cannot poison valid tactics.
          - Promotes when ``fail_count >= blocker_fail_streak`` AND
            ``distinct_parent_count >= blocker_min_distinct_parents``.
        """
        passed, reason = evaluate_delta_gate(run_record, self.cfg)
        d_cfg = self.cfg.get("delta_distiller", {})
        blocker_threshold = int(d_cfg.get("blocker_fail_streak", 5))
        min_parent_sh = float(d_cfg.get("blocker_min_parent_sharpe", 1.0))
        min_distinct_parents = int(d_cfg.get("blocker_min_distinct_parents", 2))

        p_ra = run_record.get("parent_fail_ra_count")
        c_ra = run_record.get("child_fail_ra_count")
        ra_cleared = p_ra is not None and int(p_ra) > 0 and c_ra is not None and int(c_ra) == 0

        p_sh = run_record.get("parent_sharpe")
        c_sh = run_record.get("child_sharpe")
        d_sharpe = (
            float(run_record["delta_sharpe"])
            if run_record.get("delta_sharpe") is not None
            else (float(c_sh) - float(p_sh) if c_sh is not None and p_sh is not None else None)
        )

        # Ignore weak parent failures so poor base signals do not falsely blacklist good operators
        if p_sh is not None and float(p_sh) < min_parent_sh:
            return passed, reason, None

        # Negative fail streak increments when neither RA cleared nor delta_sharpe >= 0.05
        is_failure = (not ra_cleared) and (d_sharpe is None or d_sharpe < 0.05)
        parent_aid = str(run_record.get("parent_alpha_id") or "")
        evidence_str = (
            f"parent={parent_aid} -> child={run_record.get('child_alpha_id')} "
            f"(d_sharpe={d_sharpe}, ra={p_ra}->{c_ra})"
        )

        streak = self.storage.update_blocker_streak(
            region=str(run_record["region"]),
            category=str(run_record.get("category") or run_record["dataset_id"]),
            dataset_id=str(run_record["dataset_id"]),
            symptom_code=str(run_record["symptom_code"]),
            tactic_signature=str(run_record["tactic_signature"]),
            failed=is_failure,
            evidence=evidence_str,
            parent_alpha_id=parent_aid or None,
        )

        promoted_sig: str | None = None
        parent_cnt = int(streak.get("distinct_parent_count", 1 if parent_aid else 0))
        if (
            int(streak["fail_count"]) >= blocker_threshold
            and parent_cnt >= min_distinct_parents
            and int(streak["promoted_to_blocker"]) == 0
        ):
            tactic_sig = str(run_record["tactic_signature"])
            rule = BlockerRule(
                region=str(run_record["region"]).upper(),
                category=str(run_record.get("category") or run_record["dataset_id"]),
                dataset_id=str(run_record["dataset_id"]),
                symptom=str(run_record["symptom_code"]).upper(),
                tactic_signature=tactic_sig,
                fail_streak=int(streak["fail_count"]),
                reason=(
                    f"Auto-promoted after {streak['fail_count']} failed attempts across "
                    f"{parent_cnt} distinct parent(s) (last evidence: {evidence_str})"
                ),
            )
            blocker_path = self.kb_store.upsert_blocker_rule(rule)
            self.storage.mark_blocker_promoted(int(streak["id"]))
            promoted_sig = tactic_sig
            logger.warning(
                "[DeltaDistiller] Auto-promoted tactic '%s' to Blocker blacklist: %s",
                tactic_sig,
                blocker_path,
            )

        return passed, reason, promoted_sig

    def prepare_distill(
        self,
        *,
        region: str | None = None,
        dataset_id: str | None = None,
        dry_run: bool = False,
        max_items: int | None = None,
    ) -> Path | None:
        """Export Delta-Gate breakthroughs (``delta_gate_passed=1 AND distilled=0``) into a task envelope.

        ``max_items`` batches the round so one large backlog cannot become a single
        all-or-nothing envelope that stalls the whole learning loop.
        """
        if max_items is None:
            max_items = int((self.cfg.get("delta_distiller") or {}).get("batch_size", 10))
        runs = self.storage.fetch_undistilled_breakthroughs(
            region=region, dataset_id=dataset_id, limit=max_items,
        )
        if not runs:
            logger.info("[DeltaDistiller] No undistilled breakthroughs found.")
            return None

        breakthrough_items: list[dict[str, Any]] = []
        run_context_map: dict[str, dict[str, Any]] = {}
        envelope_delay = 1
        for r in runs:
            parent_row = self.storage.get_alpha_by_id(str(r["parent_alpha_id"])) or {}
            if envelope_delay == 1 and parent_row.get("delay"):
                envelope_delay = int(parent_row["delay"])
            parent_expr = parent_row.get("canonical_expression") or parent_row.get("expression") or ""
            breakthrough_items.append(
                {
                    "run_id": int(r["id"]),
                    "region": r["region"],
                    "category": r["category"] or r["dataset_id"],
                    "dataset_id": r["dataset_id"],
                    "symptom_code": r["symptom_code"],
                    "slot_type": r["slot_type"],
                    "prescription_id": r["prescription_id"],
                    "tactic_signature": r["tactic_signature"],
                    "parent_alpha_id": r["parent_alpha_id"],
                    "parent_expression": parent_expr,
                    "child_alpha_id": r["child_alpha_id"],
                    "child_expression": r["child_expression"],
                    "before_after_metrics": {
                        "parent_sharpe": r["parent_sharpe"],
                        "child_sharpe": r["child_sharpe"],
                        "delta_sharpe": r["delta_sharpe"],
                        "parent_margin_bps": r["parent_margin_bps"],
                        "child_margin_bps": r["child_margin_bps"],
                        "delta_margin_bps": r["delta_margin_bps"],
                        "parent_fail_ra_count": r["parent_fail_ra_count"],
                        "child_fail_ra_count": r["child_fail_ra_count"],
                        "ra_cleared": bool(r["ra_cleared"]),
                        "parent_self_corr": r["parent_self_corr"],
                        "child_self_corr": r["child_self_corr"],
                    },
                }
            )
            run_context_map[str(r["id"])] = {
                "region": r["region"],
                "category": r["category"] or r["dataset_id"],
                "symptom_code": r["symptom_code"],
            }

        env = self.exchange.create_envelope(
            task_type="knowledge_distillation",
            context={
                "region": (region or runs[0]["region"]).upper(),
                "dataset_id": dataset_id or runs[0]["dataset_id"],
                "run_context_map": run_context_map,
                "kb_pyramid": self.kb_store.build_pyramid_context(
                    region=(region or runs[0]["region"]).upper(),
                    delay=envelope_delay,
                    category=str(dataset_id or runs[0]["dataset_id"]),
                    slot_type="RA",
                    query_hint="knowledge_distillation",
                ),
            },
            instructions=[
                "Distill each verified Delta-Gate breakthrough into a concise, reusable Layer 1 Playbook prescription.",
                "Specify exact operator_pattern (using {x} placeholder), quantified evidence from before/after metrics, and clear applicability boundary.",
                "Choose target_scope: 'region_category' (default), 'region_general', or 'global' (only if universally applicable).",
                "Return strict JSON matching output_schema.",
            ],
            payload={"breakthroughs": breakthrough_items},
            response_model=DistillationBatchResponse,
        )
        dry_flag = "--dry-run" if dry_run else ""
        task_path = self.exchange.write_task(env, extra_ingest_flags=dry_flag)
        logger.info("[DeltaDistiller] Exported %d breakthrough(s) to %s", len(runs), task_path)
        return task_path

    def ingest_distill(
        self,
        *,
        result_path: Path,
        task_path: Path | None = None,
    ) -> DistillationSummary:
        """Validate distilled playbooks, atomically write to Layer 1 Markdown, and mark runs distilled."""
        resolved_task = task_path if task_path is not None else self.exchange.find_matching_task_path(result_path)
        if resolved_task is None or not resolved_task.is_file():
            raise TaskResultValidationError(
                f"Could not locate matching distill_task_*.json for {result_path}. Pass --task explicitly."
            )

        envelope = self.exchange.load_envelope(resolved_task)
        parsed = self.exchange.load_and_validate_result(result_path, DistillationBatchResponse)
        run_ctx_map: dict[str, dict[str, Any]] = envelope.context.get("run_context_map") or {}
        default_region = str(envelope.context.get("region", "USA")).upper()

        written_files: list[str] = []
        marked_ids: list[int] = []

        for item in parsed.entries:
            meta = run_ctx_map.get(str(item.run_id), {})
            run_region = str(meta.get("region") or default_region).upper()
            run_category = str(meta.get("category") or "general")

            if item.target_scope == "global":
                target_region, target_category = "GLOBAL", "ALL"
            elif item.target_scope == "region_general":
                target_region, target_category = run_region, "general"
            else:
                target_region, target_category = run_region, run_category

            entry = PlaybookEntry(
                prescription_id="",
                symptom=item.symptom.upper(),
                title=item.title,
                region=target_region,
                category=target_category,
                tactic_signature=item.tactic_signature,
                operator_pattern=item.operator_pattern,
                evidence=item.evidence,
                boundary=item.boundary,
                source="layer1",
            )
            written_path = self.kb_store.append_playbook_entry(entry)
            if str(written_path) not in written_files:
                written_files.append(str(written_path))

            # Compile basic-memory Wiki note & promote to core Decision Tree if >= min_parents reproduced
            min_parents_dt = int(self.cfg.get("delta_distiller", {}).get("distill_min_distinct_parents", 2))
            pos_parents = max(
                1,
                self.storage.count_distinct_positive_parents(
                    region=run_region,
                    symptom_code=item.symptom.upper(),
                    tactic_signature=item.tactic_signature,
                ),
            )
            mem_note_path = self.kb_store.memory_graph.write_distilled_note(
                title=item.title,
                symptom=item.symptom.upper(),
                region=target_region,
                category=target_category,
                tactic_signature=item.tactic_signature,
                operator_pattern=item.operator_pattern,
                evidence=item.evidence,
                boundary=item.boundary,
                distinct_parent_count=pos_parents,
                min_parents_for_verified=min_parents_dt,
            )
            if str(mem_note_path) not in written_files:
                written_files.append(str(mem_note_path))

            if pos_parents >= min_parents_dt:
                dt_path = self.kb_store.append_decision_tree_prescription(entry)
                if str(dt_path) not in written_files:
                    written_files.append(str(dt_path))

            marked_ids.append(int(item.run_id))

        self.storage.mark_optimization_runs_distilled(marked_ids)
        self.exchange.archive_task_pair(resolved_task, result_path)

        return DistillationSummary(
            distilled_count=len(parsed.entries),
            marked_run_ids=marked_ids,
            written_files=written_files,
        )
