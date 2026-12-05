"""Regression: a QUICK report must never PASS a check it never measured.

QUICK (simulationMode=QUICK) reports carry only generic metrics - the platform omits
the GLB AMER/EMEA/APAC split and every MATCHES_THEMES / MATCHES_PYRAMID row. Reading
that absence as PASS would promote an alpha nobody ever validated for the very checks
a GLB or PPA slot exists to satisfy.
"""
from __future__ import annotations

from wqb_harness import quality_gate
from wqb_harness.core.models import SimResult, SimSettings

QUICK_CHECKS = [
    {"name": "LOW_SHARPE", "result": "PASS", "limit": 1.0, "value": 1.4},
    {"name": "LOW_FITNESS", "result": "PASS", "limit": 0.5, "value": 0.9},
    {"name": "LOW_2Y_SHARPE", "result": "PASS", "limit": 0.4, "value": 1.0},
]
GLB_CHECKS = QUICK_CHECKS + [
    {"name": "LOW_GLB_AMER_SHARPE", "result": "PASS", "limit": 1.0, "value": 1.2},
    {"name": "LOW_GLB_EMEA_SHARPE", "result": "PASS", "limit": 1.0, "value": 1.1},
    {"name": "LOW_GLB_APAC_SHARPE", "result": "PASS", "limit": 1.0, "value": 1.3},
]
THEME_CHECKS = [
    {"name": "MATCHES_THEMES", "result": "PASS",
     "themes": [{"id": "VDkqJly", "name": "EUR/D1 TOP800 Theme", "multiplier": 2.0}]},
    {"name": "MATCHES_PYRAMID", "result": "PASS", "effective": 1, "multiplier": 1.1,
     "pyramids": [{"name": "EUR/D1/FUNDAMENTAL", "multiplier": 1.1}]},
]
FULL_GLB = GLB_CHECKS + THEME_CHECKS


def _sim(cid, region, checks, mode="QUICK", classifications=None):
    settings = SimSettings(region=region, universe="TOPDIV3000", delay=1,
                           simulation_mode=mode)
    return SimResult(alpha_id=cid, expression="rank(x)", settings=settings, checks=checks,
                     # §2.1: a FULL PPA slot is graded on the platform's own
                     # eligibility verdict, so the fixture must carry it.
                     classifications=classifications or [],
                     pnl_series={"0": 0.0, "1": 1.0, "2": 2.0},
                     sharpe=1.4, fitness=0.9, turnover=0.2, margin_bps=20.0)


PPA_ELIGIBLE = [
    {"group": "POWER_POOL", "value": "POWER_POOL_ELIGIBLE"},
]


def test_quick_glb_ppa_report_is_unknown_not_pass():
    """QUICK omits LOW_GLB_*_SHARPE and the theme rows; that must read UNKNOWN."""
    out = quality_gate.screen([_sim("A1", "GLB", QUICK_CHECKS)], channel="PPA")
    assert out["verdict"] == "UNKNOWN"
    assert out["kept"] == []
    assert out["missing_count"] == 1
    assert out["evidence_rows"][0]["unverified_required_checks"] == [
        "LOW_GLB_AMER_SHARPE", "LOW_GLB_EMEA_SHARPE", "LOW_GLB_APAC_SHARPE",
        "MATCHES_THEMES", "MATCHES_PYRAMID",
    ]


def test_full_glb_ppa_report_passes():
    out = quality_gate.screen(
        [_sim("A2", "GLB", FULL_GLB, mode="FULL", classifications=PPA_ELIGIBLE)],
        channel="PPA",
    )
    assert out["verdict"] == "PASS", out["rejected"]
    assert out["kept"] == ["A2"]
    assert out["evidence_rows"][0]["unverified_required_checks"] == []
    assert out["evidence_rows"][0]["ppa_eligibility"]["eligible"] is True


def test_full_report_is_taken_at_face_value():
    """A FULL report's CHECKS are never second-guessed; the platform says what it
    measured. Eligibility is a separate fact and must still be present (§2.1)."""
    out = quality_gate.screen(
        [_sim("A4", "GLB", GLB_CHECKS, mode="FULL", classifications=PPA_ELIGIBLE)],
        channel="PPA",
    )
    assert out["verdict"] == "PASS", out["rejected"]
    assert out["kept"] == ["A4"]


def test_quick_ppa_theme_rows_are_required_even_without_region_split():
    """On a PPA slot the theme rows are the deliverable - their absence is UNKNOWN."""
    out = quality_gate.screen([_sim("A5", "USA", QUICK_CHECKS)], channel="PPA")
    assert out["verdict"] == "UNKNOWN"
    assert out["evidence_rows"][0]["unverified_required_checks"] == [
        "MATCHES_THEMES", "MATCHES_PYRAMID",
    ]


def test_quick_ra_report_outside_glb_unaffected():
    """A plain RA slot in a non-GLB region keeps its PASS on a QUICK report."""
    out = quality_gate.screen([_sim("A3", "USA", QUICK_CHECKS)], channel="RA")
    assert out["verdict"] == "PASS"
    assert out["kept"] == ["A3"]
