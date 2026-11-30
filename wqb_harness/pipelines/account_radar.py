"""Account Pyramid Multiplier Gap & Competition Radar (Converted from `brain-nextmove-analysis`).

Collects read-only WQB account signals (OS alpha distribution, Pyramid multipliers, Value Factor
diversity score, and active competitions) and outputs a deterministic ranked table of high-multiplier
`Region × Category` research opportunities with zero LLM token usage.
"""
from __future__ import annotations

import json
import logging
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from wqb_harness.core.config import DEFAULT_REPORTS_DIR, load_settings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import BRAIN_API_URL, WQBAdapter

logger = logging.getLogger(__name__)

_STANDARD_PYRAMID_CATEGORIES: tuple[str, ...] = (
    "fundamental",
    "analyst",
    "model",
    "news",
    "sentiment",
    "socialmedia",
    "pv",
    "option",
    "insiders",
    "institutions",
    "macro",
    "other",
)


class PyramidGapOpportunity(BaseModel):
    """Single ranked `Region × Category` research target."""

    region: str
    category: str
    multiplier: float = 1.0
    submitted_count: int = 0
    priority_score: float = 1.0
    rationale: str = ""


class CompetitionBrief(BaseModel):
    """Active WQB competition summary with scope constraints."""

    competition_id: str
    title: str
    status: str = "ACTIVE"
    end_date: str = ""
    scoring: str = ""


class AccountRadarReport(BaseModel):
    """Deterministic account health & high-multiplier opportunity report."""

    generated_at: str
    dry_run: bool = False
    total_cached_os_alphas: int = 0
    os_by_region: dict[str, int] = Field(default_factory=dict)
    diversity_score: float | None = None
    active_competitions: list[CompetitionBrief] = Field(default_factory=list)
    top_opportunities: list[PyramidGapOpportunity] = Field(default_factory=list)
    markdown_path: str = ""


def rank_pyramid_opportunities(
    *,
    multipliers: list[dict[str, Any]],
    submitted_counts: dict[tuple[str, str], int],
    configured_regions: list[str],
    top_n: int = 12,
) -> list[PyramidGapOpportunity]:
    """Score `Region × Category` slots by `multiplier / (1 + 0.25 * submitted_count)`."""
    seen_pairs: set[tuple[str, str]] = set()
    items: list[PyramidGapOpportunity] = []

    for row in multipliers:
        reg = str(row.get("region") or row.get("settings", {}).get("region") or "").strip().upper()
        cat_raw = row.get("category") or row.get("pyramid") or row.get("name") or ""
        cat = str(cat_raw.get("id") if isinstance(cat_raw, dict) else cat_raw).strip().lower()
        if not reg or not cat:
            continue
        try:
            mult = float(row.get("multiplier") or row.get("value") or 1.0)
        except (TypeError, ValueError):
            mult = 1.0
        key = (reg, cat)
        if key in seen_pairs:
            continue
        seen_pairs.add(key)
        cnt = int(submitted_counts.get(key, 0))
        score = round(mult / (1.0 + 0.25 * cnt), 4)
        items.append(
            PyramidGapOpportunity(
                region=reg,
                category=cat,
                multiplier=round(mult, 3),
                submitted_count=cnt,
                priority_score=score,
                rationale=(
                    f"High multiplier x{mult:.2f} with {cnt} submitted OS alpha(s)"
                    if cnt == 0
                    else f"Multiplier x{mult:.2f}, current OS count={cnt}"
                ),
            )
        )

    # Fallback baseline grid when offline / dry-run has no live multiplier payload
    if not items:
        for reg in configured_regions:
            reg_total = sum(v for (r, _), v in submitted_counts.items() if r == reg)
            for cat in ("fundamental", "analyst", "model", "sentiment", "pv"):
                cnt = int(submitted_counts.get((reg, cat), 0))
                # Regions with fewer OS alphas receive higher diversification priority
                est_mult = 1.2 if reg_total == 0 else 1.0
                score = round(est_mult / (1.0 + 0.3 * cnt + 0.02 * reg_total), 4)
                items.append(
                    PyramidGapOpportunity(
                        region=reg,
                        category=cat,
                        multiplier=est_mult,
                        submitted_count=cnt,
                        priority_score=score,
                        rationale=f"Local portfolio gap scan (region_os={reg_total}, category_os={cnt})",
                    )
                )

    items.sort(key=lambda x: (-x.priority_score, x.submitted_count, x.region, x.category))
    return items[:top_n]


class AccountRadarPipeline:
    """Fetches read-only WQB account telemetry and ranks next-move dataset targets."""

    def __init__(
        self,
        adapter: WQBAdapter,
        storage: StorageManager,
        *,
        config: dict[str, Any] | None = None,
        reports_dir: str | Path | None = None,
    ) -> None:
        self.adapter = adapter
        self.storage = storage
        self.cfg = config if config is not None else load_settings()
        self.reports_dir = Path(reports_dir) if reports_dir is not None else DEFAULT_REPORTS_DIR

    def _safe_get_json(self, session: Any, path: str) -> Any:
        try:
            resp = session.get(f"{BRAIN_API_URL}{path}", timeout=20)
            if getattr(resp, "status_code", 0) == 200 and (resp.text or "").strip():
                return resp.json()
        except Exception as exc:
            logger.debug("[Radar] Optional endpoint %s unavailable: %s", path, exc)
        return None

    def run(self, *, dry_run: bool = False) -> AccountRadarReport:
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        configured_regions = [str(r).upper() for r in (self.cfg.get("regions") or {"USA": {}}).keys()]

        os_by_region: dict[str, int] = {}
        submitted_counts: Counter[tuple[str, str]] = Counter()
        with self.storage._connect() as conn:
            rows = conn.execute("SELECT region, expression FROM os_alphas_pnl").fetchall()
            for r in rows:
                reg = str(r["region"]).upper()
                os_by_region[reg] = os_by_region.get(reg, 0) + 1
                expr_low = str(r["expression"] or "").lower()
                matched_cat = next((c for c in _STANDARD_PYRAMID_CATEGORIES if c[:4] in expr_low), "general")
                submitted_counts[(reg, matched_cat)] += 1

        multipliers: list[dict[str, Any]] = []
        competitions: list[CompetitionBrief] = []
        diversity_score: float | None = None

        if not dry_run:
            try:
                session = self.adapter._ensure_session()
                mult_payload = (
                    self._safe_get_json(session, "/users/self/activities/pyramid-multipliers")
                    or self._safe_get_json(session, "/users/self/pyramid-multipliers")
                )
                if isinstance(mult_payload, dict):
                    multipliers = list(mult_payload.get("pyramids") or mult_payload.get("results") or [])
                elif isinstance(mult_payload, list):
                    multipliers = mult_payload

                pyr_alphas = self._safe_get_json(session, "/users/self/activities/pyramid-alphas")
                if isinstance(pyr_alphas, dict):
                    for item in pyr_alphas.get("pyramids") or pyr_alphas.get("results") or []:
                        if isinstance(item, dict):
                            reg = str(item.get("region") or "").upper()
                            cat = str(item.get("category") or item.get("name") or "").lower()
                            cnt = item.get("alphaCount") or item.get("count")
                            if reg and cat and cnt is not None:
                                submitted_counts[(reg, cat)] = int(cnt)

                div_payload = self._safe_get_json(session, "/users/self/activities/diversity")
                if isinstance(div_payload, dict):
                    for key in ("score", "diversityScore", "valueFactor", "value"):
                        if div_payload.get(key) is not None:
                            diversity_score = float(div_payload[key])
                            break

                comp_payload = self._safe_get_json(session, "/competitions")
                comp_list = (
                    comp_payload.get("results")
                    if isinstance(comp_payload, dict)
                    else (comp_payload if isinstance(comp_payload, list) else [])
                )
                for comp in comp_list or []:
                    if not isinstance(comp, dict):
                        continue
                    status = str(comp.get("status") or "").upper()
                    if status in {"ACTIVE", "OPEN", "IN_PROGRESS", "RUNNING"}:
                        competitions.append(
                            CompetitionBrief(
                                competition_id=str(comp.get("id") or ""),
                                title=str(comp.get("name") or comp.get("title") or ""),
                                status=status,
                                end_date=str(comp.get("endDate") or "")[:10],
                                scoring=str(comp.get("scoring") or ""),
                            )
                        )
            except Exception as exc:
                logger.warning("[Radar] Live telemetry skipped (%s); using local OS cache.", exc)

        top_opps = rank_pyramid_opportunities(
            multipliers=multipliers,
            submitted_counts=dict(submitted_counts),
            configured_regions=configured_regions,
        )

        report = AccountRadarReport(
            generated_at=now_str,
            dry_run=dry_run,
            total_cached_os_alphas=sum(os_by_region.values()),
            os_by_region=os_by_region,
            diversity_score=diversity_score,
            active_competitions=competitions,
            top_opportunities=top_opps,
        )

        self.reports_dir.mkdir(parents=True, exist_ok=True)
        md_file = self.reports_dir / "account_radar_latest.md"
        lines = [
            "# WQB Account Pyramid & Opportunity Radar",
            "",
            f"- Generated (UTC): `{now_str}` | Dry-Run: `{dry_run}`",
            f"- Cached Active OS Alphas: `{report.total_cached_os_alphas}` (`{json.dumps(os_by_region)}`)",
            f"- Value Factor / Diversity Score: `{diversity_score if diversity_score is not None else 'N/A'}`",
            "",
            "## Top Pyramid Gap Targets",
            "| Rank | Region | Category | Multiplier | Current OS | Priority Score | Rationale |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for idx, opp in enumerate(top_opps, start=1):
            lines.append(
                f"| {idx} | `{opp.region}` | `{opp.category}` | `x{opp.multiplier:.2f}` "
                f"| {opp.submitted_count} | `{opp.priority_score:.4f}` | {opp.rationale} |"
            )
        if competitions:
            lines.extend(["", "## Active Competitions"])
            for c in competitions:
                lines.append(f"- **`{c.competition_id}`** {c.title} (`{c.status}`, ends `{c.end_date}`)")

        md_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        report.markdown_path = str(md_file)
        return report
