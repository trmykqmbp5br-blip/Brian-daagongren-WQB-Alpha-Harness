"""T04 live-fixture replay tests (offline, no quota)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.wqb_adapter import parse_pnl_payload, parse_prod_corr_payload

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "live" / "20261130_155458"


def _entries() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for path in sorted(FIXTURE_DIR.glob("*_record.json")):
        entries.append(json.loads(path.read_text(encoding="utf-8")))
    return entries


def _body(entry: dict[str, Any]) -> Any:
    return json.loads(entry["body"]) if entry.get("body") else {}


def test_fixtures_recorded_and_scrubbed() -> None:
    entries = _entries()
    assert len(entries) >= 20
    for entry in entries:
        assert entry["method"] in {"GET", "POST", "OPTIONS", "PATCH"}
        assert "email" not in json.dumps(entry.get("headers", {})).lower()
    raw = " ".join(e.get("body", "") for e in entries)
    assert "@" not in raw or "***@***" in raw


def test_parent_poll_response_has_children() -> None:
    entries = _entries()
    parent = [e for e in entries if e["url"].endswith("3JuKWJdEd4Bj8ZDBilPVPwI")]
    done = [e for e in parent if "children" in _body(e)]
    assert done
    children = _body(done[-1])["children"]
    assert len(children) == 4


def test_child_response_has_alpha_field() -> None:
    entries = _entries()
    child = [e for e in entries if "/simulations/" in e["url"] and "children" not in _body(e) and "alpha" in _body(e)]
    assert len(child) >= 4
    assert all(_body(e)["alpha"] for e in child[:4])


def test_alpha_detail_checks_have_expected_fields() -> None:
    entries = _entries()
    details = [e for e in entries if "/alphas/" in e["url"] and "recordsets" not in e["url"] and "correlations" not in e["url"]]
    assert details
    checks = _body(details[0])["is"]["checks"]
    assert checks
    assert any({"name", "result", "limit", "value"}.issubset(c.keys()) for c in checks)


def test_pnl_and_yearly_stats_replay() -> None:
    entries = _entries()
    pnls = [e for e in entries if e["url"].endswith("/recordsets/pnl") and _body(e)]
    assert pnls
    series = parse_pnl_payload(_body(pnls[0]))
    assert series and all(isinstance(v, float) for v in series.values())
    yearly = [e for e in entries if e["url"].endswith("/recordsets/yearly-stats") and _body(e)]
    assert yearly
    assert _body(yearly[0]).get("records")


def test_prod_corr_replay() -> None:
    entries = _entries()
    corr = [e for e in entries if "correlations/prod" in e["url"] and _body(e)]
    assert corr
    value = parse_prod_corr_payload(_body(corr[0]))
    assert isinstance(value, float) and 0.0 <= value <= 1.0
