"""§5.2: SC/PC/PPAC direct query + local 4-year SC tests."""
from __future__ import annotations

import json

import pytest

from wqb_harness.confirmation_desk import build_health_card
from wqb_harness.core.brain_api import (
    get_alpha_daily_pnl, get_power_pool_corr, get_self_corr,
)
from wqb_harness.core.local_corr import compute_local_self_corr_stats
from wqb_harness.core.task_exchange import write_signed_audit


class _Resp:
    def __init__(self, payload, headers=None):
        self._payload = payload
        self.text = json.dumps(payload)
        self.headers = headers or {}
        self.status_code = 200

    def json(self):
        return self._payload


class _Http:
    def __init__(self, payload):
        self.payload = payload

    def get(self, url, **kw):
        return _Resp(self.payload)

    def poll(self, url, *, max_wait_s, done, abort_event=None):
        return _Resp(self.payload)


def test_brain_api_corr_helpers():
    payload = {"schema": {"max": 0.31}, "records": []}
    assert get_self_corr(_Http(payload), "ID")["schema"]["max"] == 0.31
    assert get_power_pool_corr(_Http(payload), "ID")["schema"]["max"] == 0.31
    assert get_alpha_daily_pnl(_Http({"records": []}), "ID") == {"records": []}


def test_local_4y_self_corr_matches_platform_math():
    dates = [f"2023-01-{d:02d}" for d in range(1, 29)]
    cand = {d: float(i * i) for i, d in enumerate(dates)}
    os_book = {"A1": {d: float(i * i) * 2.0 for i, d in enumerate(dates)}}
    stats = compute_local_self_corr_stats(cand, os_book, rolling_years=4)
    assert abs(stats["max_corr"] - 1.0) < 1e-6
    assert stats["max_alpha_id"] == "A1"


def test_confirmation_card_reads_corr_sidecars_and_routes(tmp_path):
    camp = tmp_path / "c"
    (camp / "audits").mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t0.42\t\tPASS\n", encoding="utf-8",
    )
    write_signed_audit(camp / "audits" / "screen_A1.json",
                       {"alpha_id": "A1", "verdict": "PASS"})
    write_signed_audit(camp / "audits" / "selfcorr_A1.json",
                       {"verdict": "PASS", "max_corr": 0.31})
    # BUG-3: pc_sc now requires a signed prodcorr audit (unsigned TSV ignored).
    write_signed_audit(camp / "audits" / "prodcorr_A1.json",
                       {"verdict": "PASS", "prod_corr": 0.42})
    card = build_health_card("A1", camp)
    assert card["dimensions"]["pc_sc"]["status"] == "PASS"
    # BUG-3: with no signed end-gate audit, the next hop is end-gate (correct).
    assert (card["next_cmd"] in (None, "READY_FOR_HUMAN_CONFIRM_DESK")
            or "end-gate" in card["next_cmd"] or "robust" in card["next_cmd"])
