"""Zero-AI 6-Step Datafield Prober (KA64574 Exploration Guide -> Pure Python).

Packs deterministic probe expressions into Exact-4 simulation batches (`neutralization="NONE"`,
`decay=0`, `test_period="P0Y0M"`) to measure real non-zero coverage, actual update frequency
(daily/weekly vs monthly/quarterly vs static), and value bounds without spending any LLM tokens.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import BaseModel, Field

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines.enhancer import SimBudgetTracker

logger = logging.getLogger(__name__)

_UNIVERSE_SIZE_MAP: dict[str, int] = {
    "TOP3000": 3000,
    "TOP2000U": 2000,
    "TOP1200": 1200,
    "TOP1000": 1000,
    "TOP800": 800,
    "TOP500": 500,
    "TOP400": 400,
    "TOP200": 200,
    "TOPSP500": 500,
    "ILLIQUID_MINVOL1M": 1500,
}


class FieldProbeItem(BaseModel):
    """Structured diagnostic card for a single probed datafield."""

    field_id: str
    field_type: str = "MATRIX"
    universe_size: int = 3000
    base_coverage: float = 0.0
    nonzero_coverage: float = 0.0
    weekly_change_ratio: float = 0.0
    quarterly_change_ratio: float = 0.0
    update_frequency: str = "UNKNOWN"
    bounds_gt1_ratio: float | None = None
    negative_ratio: float | None = None
    recommended_ops: list[str] = Field(default_factory=list)


class FieldProbeSummary(BaseModel):
    """Summary returned by ``FieldProberPipeline.run``."""

    region: str
    delay: int
    universe: str
    dataset_id: str
    fields_probed: int = 0
    sims_spent: int = 0
    profiles: list[FieldProbeItem] = Field(default_factory=list)


def infer_universe_size(universe: str) -> int:
    u = universe.strip().upper()
    if u in _UNIVERSE_SIZE_MAP:
        return _UNIVERSE_SIZE_MAP[u]
    m = re.search(r"(\d+)", u)
    return int(m.group(1)) if m else 3000


def build_field_probe_batch(field_id: str, *, is_vector: bool = False, vec_op: str = "vec_avg") -> list[str]:
    """Build the core 4-probe Exact-4 batch (Steps 1-4) for one datafield:
      1. Basic coverage: `f`
      2. Non-zero coverage: `f != 0 ? 1 : 0`
      3. Weekly update test (`N=5`): `ts_std_dev(f, 5) != 0 ? 1 : 0`
      4. Quarterly update test (`N=66`): `ts_std_dev(f, 66) != 0 ? 1 : 0`
    """
    f = f"{vec_op}({field_id})" if is_vector else field_id
    return [
        f,
        f"{f} != 0 ? 1 : 0",
        f"ts_std_dev({f}, 5) != 0 ? 1 : 0",
        f"ts_std_dev({f}, 66) != 0 ? 1 : 0",
    ]


def build_field_probe_extended_batch(field_id: str, *, is_vector: bool = False, vec_op: str = "vec_avg") -> list[str]:
    """Build Steps 5-6 Exact-4 batch for bounds, sign distribution, and monthly change:
      1. Bounds |f| > 1: `abs(f) > 1 ? 1 : 0`
      2. Negative share: `f < 0 ? 1 : 0`
      3. Monthly update test (`N=22`): `ts_delta(f, 22) != 0 ? 1 : 0`
      4. Cross-sectional rank dispersion: `rank(f)`
    """
    f = f"{vec_op}({field_id})" if is_vector else field_id
    return [
        f"abs({f}) > 1 ? 1 : 0",
        f"{f} < 0 ? 1 : 0",
        f"ts_delta({f}, 22) != 0 ? 1 : 0",
        f"rank({f})",
    ]


def classify_probe_metrics(
    *,
    field_id: str,
    field_type: str,
    universe_size: int,
    base_ls_count: int,
    nonzero_long_count: int,
    std5_ls_count: int,
    std66_ls_count: int,
) -> FieldProbeItem:
    """Interpret IS `longCount` / `shortCount` from the 4 probe simulations into a field profile."""
    denom = float(max(1, universe_size))
    base_cov = min(1.0, round(base_ls_count / denom, 4))
    nz_cov = min(1.0, round(nonzero_long_count / denom, 4))
    wk_ratio = round(std5_ls_count / float(max(1, base_ls_count)), 4) if base_ls_count > 0 else 0.0
    qt_ratio = round(std66_ls_count / float(max(1, base_ls_count)), 4) if base_ls_count > 0 else 0.0

    if base_cov < 0.25 or qt_ratio < 0.15:
        freq = "STATIC_OR_SPARSE"
        rec_ops = ["ts_backfill", "group_backfill", "winsorize"]
    elif wk_ratio >= 0.65:
        freq = "DAILY_OR_WEEKLY"
        rec_ops = ["ts_rank", "ts_zscore", "ts_decay_linear", "hump"]
    elif qt_ratio >= 0.50:
        freq = "MONTHLY_OR_QUARTERLY"
        rec_ops = ["ts_backfill", "group_rank", "group_zscore", "ts_zscore"]
    else:
        freq = "IRREGULAR_EVENT"
        rec_ops = ["days_from_last_change", "ts_backfill", "trade_when"]

    return FieldProbeItem(
        field_id=field_id,
        field_type=field_type.upper(),
        universe_size=universe_size,
        base_coverage=base_cov,
        nonzero_coverage=nz_cov,
        weekly_change_ratio=wk_ratio,
        quarterly_change_ratio=qt_ratio,
        update_frequency=freq,
        recommended_ops=rec_ops,
    )


class FieldProberPipeline:
    """Runs zero-AI Exact-4 field health & frequency probes and persists profiles to SQLite."""

    def __init__(
        self,
        adapter: WQBAdapter,
        storage: StorageManager,
        *,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.adapter = adapter
        self.storage = storage
        self.cfg = config if config is not None else load_settings()

    def run(
        self,
        *,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        field_ids: list[str] | None = None,
        budget: SimBudgetTracker,
        limit_fields: int = 4,
        include_extended: bool = False,
    ) -> FieldProbeSummary:
        reg = region.upper()
        univ = universe.upper()
        univ_size = infer_universe_size(univ)

        all_fields = self.adapter.get_datafields(reg, int(delay), univ, dataset_id)
        type_by_id = {str(f.get("id", "")).strip(): str(f.get("type", "MATRIX")).upper() for f in all_fields}

        targets = [f.strip() for f in (field_ids or []) if f.strip()]
        if not targets:
            tiers = self.storage.get_submitted_field_tiers(reg)
            banned = set(tiers["banned_90d"])
            targets = [
                str(f["id"]).strip()
                for f in all_fields
                if f.get("id") and str(f["id"]).strip() not in banned
            ][: int(limit_fields)]

        probe_settings = SimSettings(
            region=reg,
            delay=int(delay),
            universe=univ,
            neutralization="NONE",
            decay=0,
            truncation=0.0,
            test_period="P0Y0M",
        )

        summary = FieldProbeSummary(
            region=reg,
            delay=int(delay),
            universe=univ,
            dataset_id=dataset_id,
        )

        for fid in targets:
            if not budget.can_spend(4):
                logger.info("[FieldProber] Simulation budget exhausted; stopping probes.")
                break
            ftype = type_by_id.get(fid, "MATRIX")
            batch_exprs = build_field_probe_batch(fid, is_vector=(ftype == "VECTOR"))
            budget.spend(4)
            res4 = self.adapter.submit_multi_simulation(
                batch_exprs, probe_settings, fetch_pnl=False, fetch_yearly_stats=False
            )
            summary.sims_spent += 4
            summary.fields_probed += 1

            def _ls(r: Any) -> int:
                return int(r.long_count or 0) + int(r.short_count or 0)

            profile = classify_probe_metrics(
                field_id=fid,
                field_type=ftype,
                universe_size=univ_size,
                base_ls_count=_ls(res4[0]),
                nonzero_long_count=int(res4[1].long_count or _ls(res4[1])),
                std5_ls_count=_ls(res4[2]),
                std66_ls_count=_ls(res4[3]),
            )

            # Optional Steps 5-6: value bounds (|f|>1), negative ratio, monthly update
            if include_extended and budget.can_spend(4):
                ext_exprs = build_field_probe_extended_batch(fid, is_vector=(ftype == "VECTOR"))
                budget.spend(4)
                ext4 = self.adapter.submit_multi_simulation(
                    ext_exprs, probe_settings, fetch_pnl=False, fetch_yearly_stats=False
                )
                summary.sims_spent += 4
                base_ls = max(1, _ls(res4[0]))
                gt1_cnt = int(ext4[0].long_count or _ls(ext4[0]))
                neg_cnt = int(ext4[1].long_count or _ls(ext4[1]))
                profile.bounds_gt1_ratio = round(min(1.0, gt1_cnt / float(base_ls)), 4)
                profile.negative_ratio = round(min(1.0, neg_cnt / float(base_ls)), 4)
                if profile.bounds_gt1_ratio > 0.25 and "winsorize" not in profile.recommended_ops:
                    profile.recommended_ops.append("winsorize")

            self.storage.upsert_field_probe_profile(
                region=reg,
                delay=int(delay),
                universe=univ,
                dataset_id=dataset_id,
                field_id=fid,
                base_coverage=profile.base_coverage,
                nonzero_coverage=profile.nonzero_coverage,
                update_frequency=profile.update_frequency,
                probe_details=profile.model_dump(),
            )
            summary.profiles.append(profile)

        return summary
