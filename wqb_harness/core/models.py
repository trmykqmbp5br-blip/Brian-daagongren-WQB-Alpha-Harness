"""Core Pydantic data contracts for WQB Alpha Harness Workflow."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class SimSettings(BaseModel):
    """Simulation settings shared across one multi-simulation batch."""

    region: str = "USA"
    universe: str = "TOP3000"
    delay: int = 1
    neutralization: str = "SUBINDUSTRY"
    decay: int = 0
    truncation: float = 0.08
    max_trade: str = "OFF"
    pasteurization: str = "ON"
    nan_handling: str = "OFF"
    unit_handling: str = "VERIFY"
    language: str = "FASTEXPR"
    instrument_type: str = "EQUITY"
    test_period: str = "P0Y0M"
    visualization: bool = True
    simulation_mode: str = "FULL"

    @field_validator("region", "universe", "neutralization", "max_trade", "pasteurization", "nan_handling", "unit_handling", "language", "instrument_type", "simulation_mode")
    @classmethod
    def _normalize_upper(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("simulation_mode")
    @classmethod
    def _validate_simulation_mode(cls, value: str) -> str:
        norm = value.strip().upper()
        if norm not in {"QUICK", "FULL"}:
            raise ValueError(f"simulation_mode must be 'QUICK' or 'FULL', got {value!r}")
        return norm

    def to_wqb_payload(self) -> dict[str, Any]:
        """Serialize settings to WQB REST API `/simulations` settings payload."""
        vis = False if self.simulation_mode == "QUICK" else self.visualization
        return {
            "instrumentType": self.instrument_type,
            "region": self.region,
            "universe": self.universe,
            "delay": self.delay,
            "decay": self.decay,
            "neutralization": self.neutralization,
            "truncation": self.truncation,
            "pasteurization": self.pasteurization,
            "unitHandling": self.unit_handling,
            "nanHandling": self.nan_handling,
            "language": self.language,
            "visualization": vis,
            "simulationMode": self.simulation_mode,
            "testPeriod": self.test_period,
            "maxTrade": self.max_trade,
        }


class AlphaCandidate(BaseModel):
    """Candidate alpha submitted into the deterministic harness pipeline."""

    expression: str
    settings: SimSettings
    dataset_id: str = ""
    seed_id: int | None = None
    parent_alpha_id: str | None = None
    hypothesis: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class SimResult(BaseModel):
    """Normalized result of a single WQB alpha simulation."""

    alpha_id: str | None = None
    expression: str
    settings: SimSettings
    sharpe: float | None = None
    fitness: float | None = None
    turnover: float | None = None
    margin_bps: float | None = None
    # P0 §1.1: annualised returns / max drawdown from is.* . Both are optional
    # because QUICK reports and synthetic results may omit them.
    returns: float | None = None
    drawdown: float | None = None
    long_count: int | None = None
    short_count: int | None = None
    # Platform-computed correlations, read straight off `/alphas/{id}` -> is.* .
    # Only submitted alphas carry them; unsubmitted ones legitimately stay None.
    self_corr: float | None = None
    prod_corr: float | None = None
    # Platform investability / risk-neutralisation diagnostics (is.* blocks).
    # Both are optional; the platform only emits them on some alphas.
    investability_constrained: dict | None = None
    risk_neutralized: dict | None = None
    checks: list[dict[str, Any]] = Field(default_factory=list)
    # §2.1: the platform's own eligibility verdict. `MATCHES_THEMES` only says the
    # alpha geometrically matched a theme; PPA eligibility is decided by
    # `classifications` (POWER_POOL:POWER_POOL_ELIGIBLE / DATA_USAGE:SINGLE_DATA_SET)
    # plus the POWER_POOL_CORRELATION row. Reading the theme row as the truth source
    # promoted alphas the platform never actually made Power-Pool eligible.
    classifications: list[dict[str, Any]] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    pnl_series: dict[str, float] | None = None
    yearly_stats: list[dict[str, Any]] | None = None
    raw_error: str | None = None

    def classification_ids(self) -> set[str]:
        """Flatten ``classifications`` into a set of "group:value" ids."""
        out: set[str] = set()
        for item in self.classifications or []:
            if not isinstance(item, dict):
                continue
            group = str(item.get("group") or "").strip()
            value = str(item.get("value") or item.get("id") or "").strip()
            if not value:
                continue
            out.add(f"{group}:{value}" if group and ":" not in value else value)
        return out


class SeedSignalContract(BaseModel):
    """Phase 2 reserved contract for bare-signal LLM JSON output."""

    expression: str
    hypothesis: str
    economic_mechanism: str = ""
    fields: list[str] = Field(default_factory=list)
    negative_control: str | None = None


class SyntaxCheckResult(BaseModel):
    """Result returned by the local AST syntax corrector and validator."""

    valid: bool
    original_expression: str
    repaired_expression: str
    used_operators: set[str] = Field(default_factory=set)
    used_fields: set[str] = Field(default_factory=set)
    repairs: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    operator_count: int = 0
    temporal_windows: list[int] = Field(default_factory=list)
