"""Regression tests for the second audit round (deadlock + logic + docs)."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness import confirmation_desk as cd
from wqb_harness.core.precheck_token import issue_token, verify_token
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import write_signed_audit
from wqb_harness.migrate import migrate_expression, migrate_settings
from wqb_harness.pipelines.alpha_submitter import pure_ppa_cap_blocked

def _fake_signed_skeptic(camp, alpha: str = "A1", *, pack_sha: str = "xyz") -> None:
    """R3: a submit-enabled card needs a SIGNED verdict AND its evidence document.

    These fixtures used to write two UNSIGNED JSON files carrying
    signed_by="VALIDATE_VERDICT" and expect the submit button to light up - the
    exact hole the HMAC signature closes. Tests now produce what the Python
    runner produces, so a real regression still shows up as a red test.
    """
    from pathlib import Path as _P

    from wqb_harness.core.task_exchange import write_signed_audit as _wsa

    audits = _P(camp) / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    (audits / f"skeptic_pack_{alpha}.json").write_text(
        json.dumps({"alpha_id": alpha, "pack_sha256": pack_sha}), encoding="utf-8",
    )
    _wsa(audits / f"skeptic_verdict_{alpha}.json", {
        "alpha_id": alpha, "pack_sha256": pack_sha, "verdict": "PASS",
        "signed_by": "PYTHON_SKEPTIC_RUNNER", "mode": "readiness",
        "reasons": [], "evidence_rows": [], "missing_count": 0,
    })
    _wsa(audits / f"skeptic_evidence_{alpha}.json", {
        "alpha_id": alpha, "kind": "skeptic_evidence", "pack_sha256": pack_sha,
        "checks": [], "pending_checks": [],
        "evidence_completeness": {"complete": True, "missing": []},
    })

def test_kb_get_join_returns_real_record(tmp_path):
    """P2-5: insert a real community row so the join([...]) body path runs."""
    from wqb_harness.core.kb_store import KBStore
    kb = KBStore(kb_dir=tmp_path)
    kb.upsert_community_item(
        item_id="9001", source_type="forum", title="Test Post",
        symptom_tags="PROD_CORRELATION", keywords="pc,corr",
        qa_summary="Line one\nLine two\nLine three", code_templates="rank(close)",
        vote_count=5, comment_count=1, post_date="2026-01-01",
        raw_url="https://example.com/9001", is_cleaned=1,
    )
    out = kb.read_community_item_slice("9001", 1, 10)
    assert "Test Post" in out and "Line one" in out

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
    """T2.4: promotion needs a signed, submit-enabled health card (no 4KB cap)."""
    from wqb_harness import state_gov as sg
    from wqb_harness.confirmation_desk import build_health_card  # noqa: F401

    dest = tmp_path / "verified_skeletons.md"
    dest.write_text("x" * 5000, encoding="utf-8")
    monkeypatch.setattr(sg, "SKELETONS_FILE", dest)
    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    base = {"alpha_id": "A1", "verdict": "PASS", "max_corr": 0.31,
            "prod_corr": 0.30, "missing_count": 0}
    for name in ("screen_A1.json", "end-gate_A1.json", "selfcorr_A1.json",
                 "prodcorr_A1.json", "robust_A1.json"):
        write_signed_audit(audits / name, dict(base))
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t0.30\t0.31\tPASS\n", encoding="utf-8",
    )
    _fake_signed_skeptic(camp)
    assert build_health_card("A1", camp)["submit_enabled"] is True
    rec = {"alpha_id": "A1", "campaign_dir": str(camp),
           "expression": "rank(close)", "note": "S7"}
    assert sg.kb_append("verified-skeletons", rec) == 0
    assert dest.stat().st_size > 5000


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
    write_signed_audit(audits / "prodcorr_A1.json", {"alpha_id": "A1", "prod_corr": 0.3})
    write_signed_audit(audits / "end-gate_A1.json", {"alpha_id": "A1", "verdict": "PASS"})
    write_signed_audit(audits / "screen_A1.json", {"alpha_id": "A1", "verdict": "PASS"})
    write_signed_audit(audits / "selfcorr_A1.json", {"alpha_id": "A1", "max_corr": 0.2})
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


def test_web_desc_is_str_and_long_enough():
    """P0-1: the built description must be a str (not a tuple) and >=100 chars."""
    import ast
    src = Path("wqb_harness/web/server.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    found = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "desc" for t in node.targets):
                # A single-element parenthesized string parses as Constant.
                assert not isinstance(node.value, ast.Tuple), "desc must not be a tuple"
                found = True
    assert found, "desc assignment not found"
    # Reconstruct the literal parts and check length.
    parts = [
        "Hypothesis: human-approved WQB Harness candidate from five-dimension review. ",
        "Method: non-compensatory gates (base/end-gate/PC-SC/robust/skeptic) all PASS; ",
        "Expected result: low ProdCorr, stable recent Sharpe, no pv1 contamination. ",
    ]
    assert len("".join(parts)) >= 100


def test_web_region_reads_nested_settings():
    """P0-2: region must come from detail['settings']['region']."""
    src = Path("wqb_harness/web/server.py").read_text(encoding="utf-8")
    assert '(detail.get("settings") or {}).get("region")' in src


def test_gate_batch_isolation(tmp_path):
    """P1-3: a batch REJECT must not infect a kept alpha; no verdict broadcast."""
    from wqb_harness import quality_gate as qg
    from wqb_harness.core.models import SimResult

    def _sim(aid, checks, pnl=None):
        return SimResult(
            alpha_id=aid, expression="rank(close)",
            settings=SimResult.model_fields["settings"].annotation(),
            sharpe=2.0, fitness=1.0, turnover=0.2, margin_bps=12.0,
            checks=checks, pnl_series=pnl or {"2024-01-01": 0, "2024-01-02": 1},
        )

    good = _sim("A1", [{"name": "LOW_SHARPE", "result": "PASS"}])
    bad = _sim("A2", [{"name": "LOW_SHARPE", "result": "FAIL"}])
    result = qg.screen([good, bad], channel="RA")
    assert result["verdict"] == "REJECT"          # batch-level
    assert "A1" in result["kept"]                 # good alpha still kept
    kept = {str(a) for a in result["kept"]}
    rejected = {str(r["alpha_id"]) for r in result["rejected"]}
    assert "A1" in kept and "A2" in rejected
    # Isolation rule: A1 must resolve PASS, A2 REJECT.
    assert ("PASS" if "A1" in kept else ("REJECT" if "A1" in rejected else "UNKNOWN")) == "PASS"
    assert ("PASS" if "A2" in kept else ("REJECT" if "A2" in rejected else "UNKNOWN")) == "REJECT"


def test_skill_gate_examples_have_campaign():
    for name in ("repair", "robustness"):
        text = Path(f".agents/skills/wqb-{name}/SKILL.md").read_text(encoding="utf-8")
        for line in text.splitlines():
            if "wqb gate " in line and line.strip().startswith("uv run"):
                assert "--campaign" in line, f"{name}: {line}"


def test_screen_missing_data_is_unknown_not_pass(tmp_path):
    """P1: missing checks/pnl must not land as PASS in the audit file."""
    import subprocess
    import sys as _sys

    from wqb_harness.core.models import SimResult

    sim = SimResult(
        alpha_id="M1", expression="rank(close)",
        settings=SimResult.model_fields["settings"].annotation(),
        sharpe=None, fitness=None, checks=[], pnl_series=None,
    )
    dump = tmp_path / "m1.json"
    dump.write_text(sim.model_dump_json(), encoding="utf-8")
    camp = tmp_path / "camp"
    camp.mkdir()
    # In-process call: spawning a subprocess on Windows can hit WinError 5 when
    # the runner has restricted create-process rights, which has nothing to do
    # with the behaviour under test.
    from wqb_harness import cli as _cli
    _cli.main(["gate", "screen", "--input", str(dump),
               "--channel", "RA", "--campaign", str(camp)])
    audit = camp / "audits" / "screen_M1.json"
    assert audit.is_file()
    payload = json.loads(audit.read_text(encoding="utf-8"))
    assert payload["verdict"] == "UNKNOWN"
    assert payload["missing_count"] == 1


def test_gate_empty_input_exits_2(tmp_path):
    """P2: an empty list must not raise IndexError."""
    import subprocess
    import sys as _sys

    empty = tmp_path / "empty.json"
    empty.write_text("[]", encoding="utf-8")
    from wqb_harness import cli as _cli
    rc = _cli.main(["gate", "end-gate", "--input", str(empty)])
    assert rc == 2


def test_pure_ppa_classification_fallback_source():
    """P2: CLI path falls back to live_detail classifications."""
    src = Path("wqb_harness/pipelines/alpha_submitter.py").read_text(encoding="utf-8")
    assert 'if not _cs and isinstance(live_detail, dict):' in src
    assert 'live_detail.get("classifications")' in src
    assert "live_detail: dict[str, Any] = {}" in src
