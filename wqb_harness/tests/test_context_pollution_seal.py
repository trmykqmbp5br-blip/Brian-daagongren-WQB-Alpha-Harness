"""补充施工 §1: ledger 防上下文污染封口测试。"""
from __future__ import annotations

import json

from wqb_harness.ledger_digest import INDEX_COLUMNS, _audit_backfill, read_index_view, refresh_index
from wqb_harness.cli import main


def _campaign(tmp_path, n=3):
    camp = tmp_path / "c"
    (camp / "batches").mkdir(parents=True)
    results = [
        {"alpha_id": f"A{i}", "expression": "rank(close)",
         "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
         "sharpe": 1.5, "fitness": 1.0, "turnover": 0.15, "margin_bps": 12.0,
         "returns": 0.09, "drawdown": 0.05}
        for i in range(n)
    ]
    (camp / "batches" / "batch_001_results.json").write_text(
        json.dumps({"results": results}), encoding="utf-8"
    )
    return camp


def test_new_index_columns_present():
    assert "2y_sharpe" in INDEX_COLUMNS
    assert "local_sc" in INDEX_COLUMNS
    assert "failed_checks" in INDEX_COLUMNS


def test_audit_backfill_fills_empty_tail_columns(tmp_path):
    camp = _campaign(tmp_path)
    (camp / "audits").mkdir()
    # P2-1: only HMAC-signed audits may backfill the index.
    from wqb_harness.core.task_exchange import write_signed_audit

    write_signed_audit(camp / "audits" / "screen_A0.json", {
        "verdict": "PASS", "alpha_id": "A0",
        "evidence_rows": [{"alpha_id": "A0", "failed_checks": ["LOW_SHARPE"]}],
        "rejected": [],
    })
    write_signed_audit(camp / "audits" / "selfcorr_A0.json", {
        "verdict": "PASS", "max_corr": 0.31, "alpha_id": "A0",
    })
    fill = _audit_backfill(camp)
    assert fill["A0"]["gate_status"] == "PASS"
    assert fill["A0"]["local_sc"] == "0.31"
    assert fill["A0"]["failed_checks"] == "LOW_SHARPE"
    refresh_index(camp)
    header = (camp / "alpha-index.tsv").read_text(encoding="utf-8").splitlines()[0].split("\t")
    row0 = (camp / "alpha-index.tsv").read_text(encoding="utf-8").splitlines()[1].split("\t")
    row = dict(zip(header, row0))
    assert row["gate_status"] == "PASS"
    assert row["local_sc"] == "0.31"


def test_read_index_view_tail_and_top(tmp_path):
    camp = _campaign(tmp_path, n=5)
    refresh_index(camp)
    tail = read_index_view(camp, tail=2)
    top = read_index_view(camp, top=1)
    assert len(tail) == 3  # header + 2
    assert tail[-1].split("\t")[0] == "A4"
    assert len(top) == 2 and top[-1].split("\t")[0] == "A0"


def test_digest_tail_cli(tmp_path, capsys):
    camp = _campaign(tmp_path, n=5)
    rc = main(["digest", "--campaign", str(camp), "--tail", "2"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "digest view rows=2" in out
    view_lines = [l for l in out.splitlines() if l.startswith("A") and "\t" in l]
    assert len(view_lines) == 2 and view_lines[-1].startswith("A4")
