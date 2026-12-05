"""Workorder: live stuck-point fixes (#1/#2/#3/#4/#5/#6/#8)."""
from __future__ import annotations

import json

import pytest

from wqb_harness.cli import main
from wqb_harness.core.expr_shape import compute_memory_landscape


def _campaign(tmp_path, n=3):
    camp = tmp_path / "c"
    (camp / "batches").mkdir(parents=True)
    (camp / "audits").mkdir()
    recs = [{
        "alpha_id": f"A{i}", "expression": "rank(close)",
        "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
        "sharpe": 1.5, "fitness": 1.0, "turnover": 0.15,
        "margin_bps": 12.0, "returns": 0.09, "drawdown": 0.05,
        "pnl_series": {"2024-01-01": 0.0, "2024-01-02": 1.0},
    } for i in range(n)]
    (camp / "batches" / "batch_001_results.json").write_text(
        json.dumps({"results": recs}), encoding="utf-8")
    return camp


def test_quick_rows_with_empty_gate_status_never_cooldown():
    """#6: 10 QUICK rows with gate_status='' must not trigger cooldown."""
    rows = [{
        "alpha_id": f"q{i}", "expression": "rank(close)",
        "rank_score": "1.0", "sharpe": "1.0", "fitness": "1.0",
        "gate_status": "",
    } for i in range(10)]
    land = compute_memory_landscape(rows, cooldown_zero_batches=3)
    assert land["cooldown_buckets"] == []


def test_cooldown_requires_12_adjudicated_samples():
    """#6: below 12 adjudicated FAIL rows, no bucket is blacklisted."""
    rows = [{
        "alpha_id": f"f{i}", "expression": "rank(close)",
        "rank_score": "1.0", "sharpe": "1.0", "fitness": "1.0",
        "gate_status": "FAIL",
    } for i in range(11)]
    from wqb_harness.core.expr_shape import expression_shape
    b = expression_shape("rank(close)")["bucket"]
    assert compute_memory_landscape(rows, cooldown_zero_batches=3,
                                    expected_buckets=(b,))["cooldown_buckets"] == []
    rows12 = rows + [dict(rows[0], alpha_id="f11")]
    out = compute_memory_landscape(rows12, cooldown_zero_batches=3,
                                   expected_buckets=(b,))
    assert b in out["cooldown_buckets"]


def test_gate_screen_from_campaign_without_input(tmp_path, capsys):
    """#4: wqb gate screen --campaign <dir> --alpha-id <ID> without --input."""
    from wqb_harness.core.task_exchange import write_signed_audit

    camp = _campaign(tmp_path, 1)
    # screen needs SimResult; auto-loaded from batch. Verify one alpha is graded.
    rc = main(["gate", "screen", "--campaign", str(camp), "--alpha-id", "A0"])
    capsys.readouterr()
    assert rc in (0, 1)  # verdict may pass or reject; must not crash with empty input
    audit = camp / "audits" / "screen_A0.json"
    assert audit.is_file()


def test_gate_screen_newest_batch_without_alpha_id(tmp_path, capsys):
    """#4: no --input, no --alpha-id loads newest batch in full."""
    camp = _campaign(tmp_path, 3)
    rc = main(["gate", "screen", "--campaign", str(camp)])
    capsys.readouterr()
    assert rc in (0, 1)
    for i in range(3):
        assert (camp / "audits" / f"screen_A{i}.json").is_file()


def test_save_current_allows_empty_do_not_reload(tmp_path):
    """#2: do_not_reload: [] is a legitimate value."""
    from wqb_harness.state_gov import save_current_from_input

    doc = {"campaign": "c", "alpha_index": {}, "do_not_reload": [],
           "extra": {"budget": {"max_legs": 120, "used_legs": 0}}}
    inf = tmp_path / "in.json"
    inf.write_text(json.dumps(doc), encoding="utf-8")
    res = save_current_from_input(tmp_path, inf)
    assert len(res["sha256"]) == 64
    saved = json.loads((tmp_path / "CURRENT.json").read_text(encoding="utf-8"))
    assert saved["do_not_reload"] == []


def test_exhaustion_disk_overrides_ai_input(tmp_path):
    """#2 tail: disk stats override AI --input (regression from 518b345)."""
    camp = tmp_path / "c"
    camp.mkdir()
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\texpression\tuniverse\nA1\trank(close)\tUSA\n",
        encoding="utf-8")
    bundle = {"exhaustion_evidence": {"total_legs": 9999, "dataset_count": 999}}
    bf = tmp_path / "b.json"
    bf.write_text(json.dumps(bundle), encoding="utf-8")
    assert main(["state", "pack-skeptic", "--alpha-id", "E9",
                 "--mode", "exhaustion", "--input", str(bf),
                 "--campaign", str(camp)]) == 0
    pack = json.loads((camp / "audits" / "skeptic_pack_E9.json").read_text(encoding="utf-8"))
    ev = pack["exhaustion_evidence"]
    assert ev["total_legs"] == 1 and ev["dataset_count"] == 1



def test_sim_precheck_batch_errors_surfaced_and_token_preserved(tmp_path):
    """#1/#5: batch_errors surface in errors; a precheck failure does not burn token."""
    from wqb_harness.core.precheck_token import issue_token, verify_token
    from wqb_harness.sim_runner import run_sim

    camp = tmp_path / "c"
    camp.mkdir()
    draft = tmp_path / "d.json"
    # 8 all-frequent expressions in explore mode -> diversity batch_errors.
    exprs = [f"rank(ts_sum(close, {20 + i}))" for i in range(8)]
    draft.write_text(json.dumps({"expressions": exprs}), encoding="utf-8")
    tok = issue_token(draft, channel="RA",
                      verdict={"total": 8, "passed": 8, "rejected": 0, "ok": True},
                      ttl_s=900, mode="explore")
    res = run_sim(camp, draft, mode="explore", live=False,
                  precheck_token=tok, token_mode="explore")
    assert res["ok"] is False and res["stage"] == "precheck"
    assert res["errors"], "batch_errors must surface even when item errors are empty"
    # dry_run never consumes; token still valid.
    ok, _ = verify_token(tok, draft, channel="RA", mode="explore", consume=False)
    assert ok is True



def test_consume_token_is_inside_slot_block():
    """Structural guard: _consume_token() must be called within _sem.slots()."""
    import inspect
    from wqb_harness import sim_runner

    src = inspect.getsource(sim_runner.run_sim)
    with_pos = src.find("with _sem.slots(")
    consume_pos = src.find("_consume_token()", with_pos)
    assert with_pos > 0 and consume_pos > with_pos, (
        "precheck token consumption must happen inside the slot context"
    )


def test_corr_retry_on_empty_then_valid():
    """#8: first {} then valid payload -> retry succeeds."""
    from wqb_harness.core.brain_api import _poll_corr_endpoint

    class _Resp:
        def __init__(self, text, headers=None):
            self.text = text
            self.headers = headers or {}
            self.status_code = 200

        def json(self):
            return json.loads(self.text) if self.text else {}

    class _Http:
        def __init__(self):
            self.calls = 0

        def poll(self, url, *, max_wait_s, done):
            self.calls += 1
            if self.calls == 1:
                return _Resp("")
            return _Resp(json.dumps({"schema": {"max": 0.31}, "records": []}))

    http = _Http()
    # The default budget (300s) is a TIME bound now; the fake returns instantly, so
    # this exercises the transient-empty retry, not a sleep schedule.
    out = _poll_corr_endpoint(http, "/alphas/X/correlations/self", max_wait_s=5.0)
    assert out["schema"]["max"] == 0.31
    assert http.calls == 2
