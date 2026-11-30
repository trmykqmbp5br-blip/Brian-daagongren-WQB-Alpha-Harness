"""Task 2: Offline Bare-Signal Generation, Field Denoising/Bucketing, and Deterministic Cleaning."""
from __future__ import annotations

import logging
import math
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from wqb_harness.core.ast_corrector import (
    expand_vector_fields,
    extract_identifiers,
    load_operator_whitelist,
    repair_and_validate,
)
from wqb_harness.core.config import DEFAULT_DATA_DIR, load_settings
from wqb_harness.core.llm_client import BaseLLMClient
from wqb_harness.core.prompts import (
    BareSignalBatchResponse,
    build_bare_signal_prompts,
    sanitize_fields_for_prompt,
)
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter

logger = logging.getLogger(__name__)


class SeedGenSummary(BaseModel):
    """Structured statistics returned by ``SeedGeneratorPipeline.run``."""

    region: str
    delay: int
    universe: str
    dataset_id: str
    total_fields_fetched: int = 0
    fields_after_filter: int = 0
    field_batches_processed: int = 0
    raw_signals_generated: int = 0
    syntax_repaired_count: int = 0
    syntax_rejected_count: int = 0
    vec_expanded_count: int = 0
    banned_90d_rejected_count: int = 0
    all_heavy_rejected_count: int = 0
    duplicate_skipped_count: int = 0
    inserted_seed_count: int = 0
    inserted_seed_ids: list[int] = Field(default_factory=list)
    drop_reasons: dict[str, int] = Field(default_factory=dict)


_SEMANTIC_DOMAIN_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("01_income_profitability", ("rev", "sales", "ebit", "ebitda", "income", "profit", "margin", "cogs", "cost", "eps", "roe", "roa")),
    ("02_balance_sheet_capital", ("asset", "liab", "debt", "equity", "book", "cash", "invent", "receiv", "payab", "capital", "invest")),
    ("03_cashflow_payout", ("cf", "cashflow", "fcf", "capex", "div", "buyback", "repurch", "oper_cf", "accrual")),
    ("04_valuation_multiples", ("pe", "pb", "ps", "ev", "yield", "val", "mktcap", "cap", "enterprise", "price_to")),
    ("05_analyst_expectations", ("est", "forecast", "target", "consens", "revis", "surp", "analyst", "rating", "rec")),
    ("06_price_volume_liquidity", ("close", "open", "high", "low", "vwap", "vol", "adv", "ret", "turn", "spread", "amihud")),
    ("07_sentiment_news_flow", ("sent", "news", "buzz", "social", "tone", "pos", "neg", "insid", "inst", "hold", "short")),
)


def classify_field_semantic_domain(field: dict[str, Any]) -> tuple[str, str]:
    """Assign `(semantic_domain, id_prefix)` so economically complementary fields share a batch."""
    fid = str(field.get("id") or "").strip().lower()
    desc = str(field.get("description") or "").strip().lower()
    blob = f"{fid} {desc}"
    for domain_label, kw_tuple in _SEMANTIC_DOMAIN_KEYWORDS:
        if any(kw in blob for kw in kw_tuple):
            prefix = fid.split("_", 1)[0] if "_" in fid else fid[:4]
            return domain_label, prefix
    prefix = fid.split("_", 1)[0] if "_" in fid else fid[:4]
    return "08_other_general", prefix


def _bucket_fields(
    eligible_fields: list[dict[str, Any]],
    heavy_field_ids: set[str],
    *,
    batch_size: int,
    max_heavy_ratio: float,
) -> list[list[dict[str, Any]]]:
    """Group semantically clustered fields into batches while capping heavy fields per batch."""
    sort_key = lambda f: (*classify_field_semantic_domain(f), str(f["id"]))
    non_heavy = sorted(
        [f for f in eligible_fields if str(f["id"]) not in heavy_field_ids],
        key=sort_key,
    )
    heavy = sorted(
        [f for f in eligible_fields if str(f["id"]) in heavy_field_ids],
        key=sort_key,
    )
    if not non_heavy and not heavy:
        return []

    max_heavy_per_batch = int(math.floor(batch_size * max_heavy_ratio))
    non_heavy_cap = max(1, batch_size - max_heavy_per_batch)

    batches: list[list[dict[str, Any]]] = []
    nh_idx = 0
    h_idx = 0

    while nh_idx < len(non_heavy):
        chunk = non_heavy[nh_idx : nh_idx + non_heavy_cap]
        nh_idx += len(chunk)

        if h_idx < len(heavy) and max_heavy_per_batch > 0:
            # Ensure heavy ratio <= max_heavy_ratio even for a short final batch
            allowed_heavy = min(
                max_heavy_per_batch,
                int(math.floor((len(chunk) * max_heavy_ratio) / max(1e-9, 1.0 - max_heavy_ratio))),
                batch_size - len(chunk),
            )
            if allowed_heavy > 0:
                heavy_chunk = heavy[h_idx : h_idx + allowed_heavy]
                h_idx += len(heavy_chunk)
                chunk = sorted(chunk + heavy_chunk, key=lambda f: str(f["id"]))
        batches.append(chunk)

    return batches


class SeedGeneratorPipeline:
    """Stage 0 offline bare-signal generator with deterministic AST, vector, and 90-day field cleaning."""

    def __init__(
        self,
        adapter: WQBAdapter,
        storage: StorageManager,
        llm_client: BaseLLMClient,
        *,
        config: dict[str, Any] | None = None,
        operators_registry_path: str | Path | None = None,
    ) -> None:
        self.adapter = adapter
        self.storage = storage
        self.llm_client = llm_client
        self.cfg = config if config is not None else load_settings()
        self.operators_registry_path = (
            Path(operators_registry_path)
            if operators_registry_path is not None
            else getattr(adapter, "operators_cache_path", DEFAULT_DATA_DIR / "operators_registry.json")
        )

    def _resolve_operator_whitelist(self) -> set[str]:
        ast_cfg = self.cfg.get("ast_and_vector", {})
        basic_ops = set(ast_cfg.get("bare_signal_basic_ops", []))
        vec_ops = set(ast_cfg.get("default_vec_ops", []))

        registry_ops = load_operator_whitelist(self.operators_registry_path)
        if registry_ops:
            return registry_ops | vec_ops
        # Fallback if registry file hasn't been synced in an isolated test environment
        return basic_ops | vec_ops

    def run(
        self,
        region: str,
        delay: int,
        universe: str,
        dataset_id: str,
        *,
        category: str = "",
        max_field_batches: int | None = None,
        dry_run: bool = False,
    ) -> SeedGenSummary:
        """Fetch dataset fields, filter & bucket, call Instant LLM, clean, and persist seeds."""
        region_upper = region.upper()
        universe_upper = universe.upper()
        phase2_cfg = self.cfg.get("phase2", {})
        ast_cfg = self.cfg.get("ast_and_vector", {})

        min_coverage = float(phase2_cfg.get("field_min_coverage", 0.50))
        field_batch_size = int(phase2_cfg.get("field_batch_size", 50))
        max_heavy_ratio = float(phase2_cfg.get("max_heavy_fields_ratio", 0.20))
        target_signals = int(phase2_cfg.get("signals_per_field_batch", 30))

        default_vec_ops = list(ast_cfg.get("default_vec_ops", ["vec_avg", "vec_sum", "vec_stddev"]))
        max_vec_expansions = int(ast_cfg.get("max_vec_expansions_per_seed", 3))
        vec_ops_capped = default_vec_ops[:max_vec_expansions]
        basic_ops = list(ast_cfg.get("bare_signal_basic_ops", []))

        summary = SeedGenSummary(
            region=region_upper,
            delay=int(delay),
            universe=universe_upper,
            dataset_id=dataset_id,
        )

        def _bump_drop(reason: str) -> None:
            summary.drop_reasons[reason] = summary.drop_reasons.get(reason, 0) + 1

        # 1. Fetch & filter dataset fields on the Python side (never leak metadata to LLM)
        all_fields = self.adapter.get_datafields(region_upper, int(delay), universe_upper, dataset_id)
        summary.total_fields_fetched = len(all_fields)

        tiers = self.storage.get_submitted_field_tiers(region_upper)
        banned_90d: set[str] = set(tiers["banned_90d"])
        heavy_field_ids: set[str] = set(tiers["heavy_fields"].keys())

        all_dataset_field_ids: set[str] = set()
        vector_fields: set[str] = set()
        eligible_fields: list[dict[str, Any]] = []

        for f in all_fields:
            fid = str(f.get("id", "")).strip()
            if not fid:
                continue
            all_dataset_field_ids.add(fid)
            if str(f.get("type", "")).upper() == "VECTOR":
                vector_fields.add(fid)

            if fid in banned_90d:
                continue
            desc = str(f.get("description", "") or "").strip()
            if not desc:
                continue
            cov = f.get("coverage")
            if cov is not None:
                try:
                    if float(cov) < min_coverage:
                        continue
                except (TypeError, ValueError):
                    pass
            eligible_fields.append(f)

        summary.fields_after_filter = len(eligible_fields)
        batches = _bucket_fields(
            eligible_fields,
            heavy_field_ids,
            batch_size=field_batch_size,
            max_heavy_ratio=max_heavy_ratio,
        )
        if max_field_batches is not None:
            batches = batches[: int(max_field_batches)]

        op_whitelist = self._resolve_operator_whitelist()
        seen_expressions = self.storage.get_existing_seed_expressions(
            region=region_upper,
            delay=int(delay),
            universe=universe_upper,
            dataset_id=dataset_id,
        )

        # 2. Generate bare signals batch-by-batch using Instant LLM profile
        for batch_idx, raw_batch in enumerate(batches, start=1):
            clean_payload = sanitize_fields_for_prompt(raw_batch)
            if not clean_payload:
                continue
            summary.field_batches_processed += 1

            sys_prompt, usr_prompt = build_bare_signal_prompts(
                dataset_id=dataset_id,
                allowed_basic_ops=basic_ops,
                fields=clean_payload,
                target_count=target_signals,
            )
            response = self.llm_client.generate_structured(
                "bare_signal_instant",
                sys_prompt,
                usr_prompt,
                BareSignalBatchResponse,
            )
            summary.raw_signals_generated += len(response.signals)

            # 3. Deterministic local cleaning pipeline
            for item in response.signals:
                check = repair_and_validate(
                    item.expression,
                    allowed_operators=op_whitelist,
                    allowed_fields=all_dataset_field_ids,
                )
                if check.repairs:
                    summary.syntax_repaired_count += 1
                if not check.valid:
                    summary.syntax_rejected_count += 1
                    _bump_drop("syntax_or_hallucination")
                    continue

                repaired_expr = check.repaired_expression
                expanded_exprs = expand_vector_fields(
                    repaired_expr,
                    vector_fields=vector_fields,
                    vec_ops=vec_ops_capped,
                )
                if len(expanded_exprs) > 1 or (expanded_exprs and expanded_exprs[0] != repaired_expr):
                    summary.vec_expanded_count += len(expanded_exprs)

                for scalar_expr in expanded_exprs:
                    try:
                        _, used_fields = extract_identifiers(scalar_expr)
                    except SyntaxError:
                        summary.syntax_rejected_count += 1
                        _bump_drop("post_expand_syntax_error")
                        continue

                    if not used_fields:
                        summary.syntax_rejected_count += 1
                        _bump_drop("no_fields_used")
                        continue

                    field_check = self.storage.check_fields_allowed(used_fields, region_upper)
                    if not field_check["allowed"]:
                        summary.banned_90d_rejected_count += 1
                        _bump_drop("banned_90d")
                        continue

                    if used_fields.issubset(heavy_field_ids):
                        summary.all_heavy_rejected_count += 1
                        _bump_drop("all_heavy_fields")
                        continue

                    norm_key = re.sub(r"\s+", "", scalar_expr)
                    if norm_key in seen_expressions:
                        summary.duplicate_skipped_count += 1
                        _bump_drop("duplicate_seed")
                        continue

                    seen_expressions.add(norm_key)
                    seed_id = self.storage.insert_seed_signal(
                        region=region_upper,
                        delay=int(delay),
                        universe=universe_upper,
                        category=category or dataset_id,
                        dataset_id=dataset_id,
                        expression=scalar_expr,
                        hypothesis=item.hypothesis,
                        economic_mechanism=item.economic_mechanism,
                        fields=sorted(used_fields),
                        status="PENDING",
                    )
                    summary.inserted_seed_ids.append(seed_id)
                    summary.inserted_seed_count += 1

            logger.info(
                "[SeedGen] Batch %d/%d processed (%d clean fields) -> cumulative inserted=%d (dry_run=%s)",
                batch_idx,
                len(batches),
                len(clean_payload),
                summary.inserted_seed_count,
                dry_run,
            )

        return summary
