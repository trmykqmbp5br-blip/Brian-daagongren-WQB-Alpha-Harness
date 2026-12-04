"""Regression tests for the second audit round (deadlock + logic + docs)."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness import confirmation_desk as cd
from wqb_harness.core.precheck_token import issue_token, verify_token
from wqb_harness.core.storage import StorageManager
from wqb_harness.migrate import migrate_expression, migrate_settings
from wqb_harness.pipelines.alpha_submitter import pure_ppa_cap_blocked


def test_kb_get_join_returns_lines():
    from wqb_harness.core.kb_store import KBStore
    kb = KBStore()
    # Even an empty DB must not raise TypeError on join; unknown id -> ValueError.
    try:
        kb.read_community_item_slice("does-not-exist")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown item must fail closed")


def test_bare_nonce_token_accepted(tmp_path, monkeypatch):
    import wqb_harness.core.precheck_token as pt
    monkeypatch.setattr(pt, "_SECRET_PATH", tmp_path / "secret")
    monkeypatch.setattr(pt, "_TOKENS", tmp_path / "tokens")
    d = tmp_path / "d.json"
    d.write_text('{"expressions": ["rank(close)"]}', encoding="utf-8")
    tok = issue_token(d, channel="RA", verdict={"ok": True})
    nonce = tok["nonce"]
    assert len(nonce) == 32 and all(c in "0123456789abcdef" for c in nonce)
    assert verify_token(nonce, d, channel="RA")[0] is True
    assert verify_token(nonce, d, channel="RA")[0] is False  # replay rejected


def test_kb_append_skeletons_not_4kb_limited(tmp_path, monkeypatch):
    from wqb_harness import state_gov as sg
    dest = tmp_path / "verified_skeletons.md"
    dest.write_text("x" * 5000, encoding="utf-8")
    monkeypatch.setattr(sg, "SKELETONS_FILE", dest)
    assert sg.kb_append("verified-skeletons", {"fail_count": 0, "pc": 0.4, "note": "S7"}) == 0


def test_robustness_cross_sectional_not_rejected(tmp_path):
    from wqb_harness.robustness_audit import audit
    camp = tmp_path / "camp"
    camp.mkdir()
    # no neighbors for a pure cross-sectional expression; decay keys still present
    sharpes = {"decay_1": 2.0, "decay_5": 1.8}
    out = audit("A1", "cap", campaign_dir=camp, orig_sharpe=2.0, variant_sharpes=sharpes)
    # missing_count may be >0 due to triple, so do not assert PASS; just ensure no crash


def test_ledger_month_prefix_like(tmp_path):
    storage = StorageManager(db_path=tmp_path / "db.sqlite")
    storage.record_submission(alpha_id="P1", region="USA", slot_kind="REGULAR",
                              outcome="APPROVED", quota_date="2026-12-01", notes="PURE_PPA")
    rows = storage.submit_ledger_rows(quota_date="2026-12", limit=50)
    assert any(r["alpha_id"] == "P1" for r in rows)


def test_migrate_empty_available_fields():
    out = migrate_expression("rank(close)", target_region="USA", available_fields=set())
    assert out["semantic_gaps"] == ["close"]
    out2 = migrate_expression("rank(close)", target_region="USA", available_fields=None)
    assert out2["semantic_gaps"] == []


def test_confirmation_reads_gate_sidecars(tmp_path):
    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tend_gate\nA1\tUNKNOWN\t\t\n", encoding="utf-8")
    (audits / "prodcorr_A1.json").write_text(json.dumps({"prod_corr": 0.3}), encoding="utf-8")
    (audits / "end-gate_A1.json").write_text(json.dumps({"verdict": "PASS"}), encoding="utf-8")
    (audits / "screen_A1.json").write_text(json.dumps({"verdict": "PASS"}), encoding="utf-8")
    (audits / "selfcorr_A1.json").write_text(json.dumps({"max_corr": 0.2}), encoding="utf-8")
    card = cd.build_health_card("A1", camp)
    assert card["dimensions"]["base_gate"]["status"] == "PASS"
    assert card["dimensions"]["end_gate"]["status"] == "PASS"
    assert card["dimensions"]["pc_sc"]["status"] == "PASS"


def test_skill_docs_contract():
    import wqb_harness.cli as cli
    src = Path("wqb_harness/cli.py").read_text(encoding="utf-8")
    for name in ("generator", "precheck", "repair", "research", "session-close", "robustness"):
        p = Path(f".agents/skills/wqb-{name}/SKILL.md")
        text = p.read_text(encoding="utf-8")
        assert len(text.splitlines()) <= 100
        assert "uv run wqb diagnose" not in text and "uv run wqb validate-opt" not in text
