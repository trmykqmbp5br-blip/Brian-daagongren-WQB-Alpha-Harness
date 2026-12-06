"""Tests for L3 death-readiness guardrails (read-only check + human-only confirm)."""
from __future__ import annotations

from pathlib import Path

from wqb_harness import state_gov


def _campaign(tmp_path: Path) -> Path:
    camp = tmp_path / "dead_c"
    camp.mkdir()
    idx = camp / "alpha-index.tsv"
    hdr = "alpha_id\texpression\tregion\tuniverse\tdelay\tsharpe\tfitness\tturnover\tmargin_bps\trank_score\tgate_status\tprod_corr\tend_gate\tfailure_reason\treturns\tdrawdown\t2y_sharpe\tlocal_sc\tfailed_checks\tparent_alpha_id\tmode\tchannel\tnext_action"
    idx.write_text(hdr + "\n", encoding="utf-8")
    return camp


def test_check_dead_readiness_reports_gaps_from_disk(tmp_path, capsys):
    camp = _campaign(tmp_path)
    args = type("A", (), {"state_cmd": "check-dead-readiness", "campaign": str(camp)})()
    rc = state_gov.dispatch(args)
    out = capsys.readouterr().out
    assert rc == 2
    assert "sample_n=0" in out
    assert "gaps=" in out and "NOT L3 death" in out


def test_dead_paths_kb_append_hardcodes_confirmed_false():
    """kb-append --target dead-paths must always write confirmed=false."""
    import inspect
    src = inspect.getsource(state_gov.kb_append)
    assert "confirmed = False" in src
    assert 'record.get("confirmed")' not in src

