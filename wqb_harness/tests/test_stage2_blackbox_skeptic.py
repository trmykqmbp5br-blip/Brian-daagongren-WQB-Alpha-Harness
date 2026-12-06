"""Stage 2 regression matrix (R3): the black-box Zero-IS skeptic.

The three holes this pins:
  1. one 8KB file carried BOTH the reviewer payload and the deterministic
     evidence, so a real 3-field factor overflowed and the IS numbers were
     visible to the reviewer;
  2. the verdict was a plain file the MAIN agent could author;
  3. nothing verified that the risks named anything real.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from wqb_harness import skeptic_runner
from wqb_harness.core.llm_client import MockLLMClient
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.task_exchange import (
    verify_signed_audit,
    write_signed_audit,
)
from wqb_harness.confirmation_desk import build_health_card
from wqb_harness.skeptic_gate import (
    PACK_LIMIT_BYTES,
    pack_from_disk,
    read_evidence_document,
    save_verdict,
    validate_verdict,
)

EXPR = "group_rank(ts_backfill(ts_delta(mdl27_ebit, 63), 120), subindustry)"


def _camp(tmp_path: Path) -> Path:
    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True, exist_ok=True)
    (camp / "audits").mkdir(parents=True, exist_ok=True)
    return camp


def _rich_campaign(tmp_path: Path) -> Path:
    """A REALISTIC 3-field factor: 18 checks and a 10-year yearly table."""
    camp = _camp(tmp_path)
    checks = [
        {"name": name, "result": "PASS", "limit": 1.0}
        for name in (
            "LOW_SHARPE", "LOW_FITNESS", "LOW_TURNOVER", "HIGH_TURNOVER",
            "LOW_SUB_UNIVERSE_SHARPE", "LOW_2Y_SHARPE", "LOW_GLB_AMER_SHARPE",
            "LOW_GLB_EMEA_SHARPE", "LOW_GLB_APAC_SHARPE", "CONCENTRATED_WEIGHT",
            "LOW_DELTA", "IS_LADDER_SHARPE", "MATCHES_PYRAMID", "MATCHES_THEMES",
            "UNITS", "CONCENTRATION", "SUBMISSION_LIMIT", "ALREADY_SUBMITTED",
        )
    ]
    yearly = [
        {"year": 2015 + i, "sharpe": 1.9 + 0.05 * i, "pnl": 0.12}
        for i in range(10)
    ]
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({"results": [{
        "alpha_id": "A1", "expression": EXPR,
        "settings": {"region": "USA", "universe": "TOP3000", "delay": 1,
                     "neutralization": "SUBINDUSTRY", "decay": 4,
                     "truncation": 0.08, "simulation_mode": "FULL"},
        "sharpe": 2.31, "fitness": 1.44, "turnover": 0.177, "margin_bps": 14.2,
        "checks": checks, "yearly_stats": yearly,
    }]}), encoding="utf-8")
    base = {"alpha_id": "A1", "verdict": "PASS", "max_corr": 0.31,
            "prod_corr": 0.42, "missing_count": 0, "channel": "RA",
            "margin_bps": 14.2}
    for name in ("screen_A1.json", "end-gate_A1.json", "selfcorr_A1.json",
                 "prodcorr_A1.json", "robust_A1.json"):
        write_signed_audit(camp / "audits" / name, dict(base))
    return camp


def _redacted(pack: dict) -> str:
    return json.dumps(pack, ensure_ascii=False)


# --- R3-1: pack size + Zero-IS payload ----------------------------------

def test_real_three_field_factor_fits_the_reviewer_pack(tmp_path):
    """R3-1: 18 checks + 10 years must not blow the 8KB reviewer payload."""
    camp = _rich_campaign(tmp_path)
    pack = pack_from_disk("A1", camp)
    size = len(json.dumps(pack, ensure_ascii=False).encode("utf-8"))
    assert size < PACK_LIMIT_BYTES, f"pack is {size}B"
    # The old single-file design put all of this here; it no longer does.
    assert "checks" not in pack
    assert "pnl_verdict" not in pack
    assert "yearly_stats" not in pack
    assert len(pack["check_states"]) == 18
    # ... while the deterministic evidence is complete and signed.
    evidence = read_evidence_document("A1", camp)
    assert len(evidence["checks"]) == 18
    assert len(evidence["yearly_stats"]) == 10
    assert evidence["margin_bps"] == pytest.approx(14.2)


def test_reviewer_payload_contains_no_is_magnitude(tmp_path):
    """R3-1: Zero-IS must be PHYSICAL, not an instruction in the prompt."""
    camp = _rich_campaign(tmp_path)
    blob = _redacted(pack_from_disk("A1", camp))
    for leaked in ("2.31", "1.44", "0.177", "14.2", "1.9", "0.12"):
        assert leaked not in blob, f"IS value {leaked} leaked into the reviewer pack"
    assert "prod_corr" not in blob and "self_corr" not in blob
    # What the reviewer DOES get: mechanism, semantics and boolean gate states.
    pack = pack_from_disk("A1", camp)
    assert pack["expression"] == EXPR
    assert flat_settings(pack)["decay"] == 4
    assert pack["blind_summary"]["base_gate_passed"] is True
    assert pack["ablation_hint"]["field_count"] >= 1


def flat_settings(pack: dict) -> dict:
    return dict(pack.get("settings") or {})


def test_ablation_hint_flags_compression_and_stacked_axes():
    from wqb_harness.skeptic_gate import _ablation_hint

    hint = _ablation_hint("rank(rank(close))")
    assert hint["compressible"] is True
    assert hint["compressed_expression"]
    axes = _ablation_hint("group_rank(cap, subindustry) + group_rank(volume, industry)")
    assert axes["same_axis_redundancy_suspected"] is True
    assert set(axes["neutralization_axes_in_formula"]) >= {"industry", "subindustry"}


# --- R3-2: the black-box runner -----------------------------------------

def _verdict_json(**over) -> dict:
    base = {
        "verdict": "PROCEED",
        "economic_direction": "盈利质量改善被市场低估，做多现金流改善的一侧。",
        "risks": [
            "mdl27_ebit 是季度更新的基本面量，ts_delta(..., 63) 在 63 日窗口下会",
            "group_rank(..., subindustry) 与 SUBINDUSTRY 中性化轴叠加，",
            "存在冗余分支，建议先做消融压缩再 PROCEED",
        ],
        "dimensional_consistency": {"ok": True, "notes": "比率型量纲一致"},
        "redundant_branches": [],
    }
    base.update(over)
    return base


def test_black_box_runner_reviews_and_signs(tmp_path):
    camp = _rich_campaign(tmp_path)
    client = MockLLMClient(responses=[_verdict_json()])
    out = skeptic_runner.run_skeptic("A1", camp, client=client)
    assert out["ok"] is True, out
    assert out["pack_bytes"] < PACK_LIMIT_BYTES
    ok, payload, _why = verify_signed_audit(camp / "audits" / "skeptic_verdict_A1.json")
    assert ok, "the verdict must carry a valid HMAC"
    assert payload["signed_by"] == "PYTHON_SKEPTIC_RUNNER"
    assert payload["pack_sha256"]
    # The reviewer only ever saw the blind payload.
    seen = json.dumps(client.call_history, ensure_ascii=False)
    assert "2.31" not in seen and "1.44" not in seen


def test_black_box_runner_fails_closed_without_a_backend(tmp_path, monkeypatch):
    camp = _rich_campaign(tmp_path)

    def _boom(*a, **k):
        raise RuntimeError("no api key")

    monkeypatch.setattr(skeptic_runner, "_client", _boom)
    out = skeptic_runner.run_skeptic("A1", camp)
    assert out["ok"] is False
    assert out["code"] == skeptic_runner.BACKEND_UNAVAILABLE
    assert out["saved"] is None
    assert not (camp / "audits" / "skeptic_verdict_A1.json").exists()


def test_cli_skeptic_exits_3_when_backend_is_unavailable(tmp_path, monkeypatch, capsys):
    from wqb_harness.cli import main

    camp = _rich_campaign(tmp_path)
    monkeypatch.setattr(skeptic_runner, "_client", lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("down")))
    rc = main(["skeptic", "--alpha-id", "A1", "--campaign", str(camp)])
    capsys.readouterr()
    assert rc == skeptic_runner.EXIT_BACKEND_UNAVAILABLE == 3


def test_cli_skeptic_rejects_a_hand_written_verdict_by_default(tmp_path, capsys):
    """R3-2: --verdict-file is a TEST switch, not a production bypass."""
    from wqb_harness.cli import main

    camp = _rich_campaign(tmp_path)
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps(_verdict_json()), encoding="utf-8")
    monkeypatch_env = os.environ.pop("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", None)
    try:
        rc = main(["skeptic", "--alpha-id", "A1", "--campaign", str(camp),
                   "--verdict-file", str(fake)])
    finally:
        if monkeypatch_env is not None:
            os.environ["WQB_ALLOW_OFFLINE_SKEPTIC_MOCK"] = monkeypatch_env
    capsys.readouterr()
    assert rc == skeptic_runner.EXIT_BACKEND_UNAVAILABLE
    assert not (camp / "audits" / "skeptic_verdict_A1.json").exists()


def test_cli_skeptic_honours_the_explicit_test_switch(tmp_path, monkeypatch, capsys):
    from wqb_harness.cli import main

    camp = _rich_campaign(tmp_path)
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps(_verdict_json()), encoding="utf-8")
    monkeypatch.setenv("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", "1")
    rc = main(["skeptic", "--alpha-id", "A1", "--campaign", str(camp),
               "--verdict-file", str(fake)])
    capsys.readouterr()
    assert rc == 0
    assert (camp / "audits" / "skeptic_verdict_A1.json").is_file()


# --- Reviewer transport: --pack-only + --reviewer-mode subagent -----------

def test_skeptic_subagent_verdict_with_correct_pack_hash_is_signed(tmp_path, monkeypatch, capsys):
    """A subagent verdict that echoes the real pack hash passes and carries transport."""
    from wqb_harness.cli import main

    monkeypatch.delenv("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", raising=False)
    camp = _rich_campaign(tmp_path)
    # Step 1: pack-only writes the pack and prints its hash.
    rc = main(["skeptic", "--alpha-id", "A1", "--campaign", str(camp),
               "--pack-only", "--json"])
    out = capsys.readouterr().out
    assert rc == 0
    payload = json.loads(out)
    pack_path = Path(payload["pack_path"])
    assert pack_path.is_file()
    pack_hash = payload["pack_sha256"]

    # Step 2: subagent returns a verdict echoing that exact hash, no test switch.
    verdict = _verdict_json(pack_sha256=pack_hash)
    vf = tmp_path / "subagent_verdict.json"
    vf.write_text(json.dumps(verdict, ensure_ascii=False), encoding="utf-8")
    rc = main(["skeptic", "--alpha-id", "A1", "--campaign", str(camp),
               "--verdict-file", str(vf), "--reviewer-mode", "subagent"])
    capsys.readouterr()
    assert rc == 0

    signed_path = camp / "audits" / "skeptic_verdict_A1.json"
    assert signed_path.is_file()
    ok, doc, _ = verify_signed_audit(signed_path)
    assert ok is True
    assert str(doc.get("verdict", "")).upper() == "PASS"
    assert doc.get("review_transport") == "harness_subagent"
    assert doc.get("pack_sha256") == pack_hash
    # Confirmation desk surfaces the transport in its evidence.
    card = build_health_card("A1", camp)
    assert card["dimensions"]["skeptic"]["status"] == "PASS"
    assert card["dimensions"]["skeptic"]["evidence"]["review_transport"] == "harness_subagent"


@pytest.mark.parametrize("mutate", ["bad_hash", "vague_risks"])
def test_skeptic_subagent_rejects_bad_hash_or_vague_risks(
    tmp_path, monkeypatch, capsys, mutate,
):
    """A wrong hash or non-concrete risks is hard-rejected (exit 1), never signed."""
    from wqb_harness.cli import main

    monkeypatch.delenv("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", raising=False)
    camp = _rich_campaign(tmp_path)
    pack = pack_from_disk("A1", camp)
    if mutate == "bad_hash":
        verdict = _verdict_json(pack_sha256="0" * 64)
    else:
        verdict = _verdict_json(pack_sha256=pack["pack_sha256"],
                                risks=["风险偏高", "需要进一步观察"])
    vf = tmp_path / "bad_verdict.json"
    vf.write_text(json.dumps(verdict, ensure_ascii=False), encoding="utf-8")
    rc = main(["skeptic", "--alpha-id", "A1", "--campaign", str(camp),
               "--verdict-file", str(vf), "--reviewer-mode", "subagent"])
    capsys.readouterr()
    assert rc == 1
    assert not (camp / "audits" / "skeptic_verdict_A1.json").exists()


# --- R3-3 / R3-4: signature + identifier requirements --------------------

def test_hand_written_verdict_is_treated_as_absent(tmp_path):
    """R3-3: an unsigned PASS must never unlock the submit button."""
    camp = _rich_campaign(tmp_path)
    pack = pack_from_disk("A1", camp)
    (camp / "audits" / "skeptic_verdict_A1.json").write_text(json.dumps({
        "verdict": "PASS", "pack_sha256": pack["pack_sha256"],
        "signed_by": "PYTHON_SKEPTIC_RUNNER",
    }), encoding="utf-8")
    card = build_health_card("A1", camp)
    assert card["dimensions"]["skeptic"]["status"] == "REJECT"
    assert card["submit_enabled"] is False


def test_signed_verdict_without_evidence_document_is_rejected(tmp_path):
    camp = _rich_campaign(tmp_path)
    pack = pack_from_disk("A1", camp)
    (camp / "audits" / "skeptic_evidence_A1.json").unlink()
    save_verdict("A1", {
        "verdict": "PASS", "pack_sha256": pack["pack_sha256"],
        "reasons": [], "evidence_rows": [], "missing_count": 0,
    }, campaign_dir=camp)
    card = build_health_card("A1", camp)
    assert card["dimensions"]["skeptic"]["status"] == "REJECT"


def test_risks_must_name_a_real_identifier(tmp_path):
    camp = _rich_campaign(tmp_path)
    pack = pack_from_disk("A1", camp)
    vacuous = {
        "pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
        "risks": ["宏观环境可能变化", "市场结构可能不同"],
    }
    assert validate_verdict(vacuous, pack=pack, campaign_dir=camp)["verdict"] == "REJECT"
    concrete = {
        "pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
        "risks": ["mdl27_ebit 是季度量，63 日 ts_delta 会混入报告期噪声",
                  "subindustry 中性化与 group_rank 轴重复"],
    }
    assert validate_verdict(concrete, pack=pack, campaign_dir=camp)["verdict"] == "PASS"


def test_dimensional_inconsistency_forces_ablation(tmp_path):
    """R3-4: ok=False or a redundant branch collapses PROCEED into ablation."""
    camp = _rich_campaign(tmp_path)
    pack = pack_from_disk("A1", camp)
    bad_dim = {
        "pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
        "risks": ["mdl27_ebit 与 group_rank 的轴不一致",
                  "ts_backfill 120 与 ts_delta 63 窗口错配"],
        "dimensional_consistency": {"ok": False, "notes": "比率 vs 水平量"},
    }
    out = validate_verdict(bad_dim, pack=pack, campaign_dir=camp)
    assert out["verdict"] == "REJECT"
    assert any("TEST_ABLATION_FIRST" in r for r in out["reasons"])
    redundant = {
        "pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
        "risks": ["mdl27_ebit 与 group_rank 的轴不一致",
                  "ts_backfill 120 与 ts_delta 63 窗口错配"],
        "redundant_branches": ["group_rank(...subindustry) redundancy"],
    }
    out2 = validate_verdict(redundant, pack=pack, campaign_dir=camp)
    assert out2["verdict"] == "REJECT"


def test_compressible_expression_needs_an_ablation_mention(tmp_path):
    """R3-4: a PROCEED that ignores provable redundancy is uninformed."""
    camp = _camp(tmp_path)
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({"results": [{
        "alpha_id": "A9", "expression": "rank(rank(close))",
        "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
        "checks": [{"name": "LOW_SHARPE", "result": "PASS"}],
        "yearly_stats": [{"year": 2024, "pnl": 0.1}], "margin_bps": 15.0,
    }]}), encoding="utf-8")
    base = {"alpha_id": "A9", "verdict": "PASS", "max_corr": 0.30,
            "prod_corr": 0.40, "missing_count": 0}
    for name in ("screen_A9.json", "end-gate_A9.json", "selfcorr_A9.json",
                 "prodcorr_A9.json", "robust_A9.json"):
        write_signed_audit(camp / "audits" / name, dict(base))
    pack = pack_from_disk("A9", camp)
    assert pack["ablation_hint"]["compressible"] is True
    silent = {
        "pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
        "risks": ["close 是价格水平量非收益率，量纲不匹配",
                  "rank(close) 与已有因子算子冗余"],
    }
    assert validate_verdict(silent, pack=pack, campaign_dir=camp)["verdict"] == "PASS"
    blind = {
        "pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
        "risks": ["close 是价格水平量非收益率，量纲不匹配",
                  "neutralization 轴选择需要确认"],
    }
    assert validate_verdict(blind, pack=pack, campaign_dir=camp)["verdict"] == "REJECT"


def test_state_verify_skeptic_is_gated_by_the_offline_switch(tmp_path, monkeypatch, capsys):
    """R3 CLOSURE: the legacy signing path must not be reachable in production.

    `wqb state verify-skeptic` stamps a genuine _hmac onto a file the CALLER wrote,
    which is exactly the bypass R3 exists to prevent. Without the explicit test
    switch it must refuse (exit 2) and leave no signed verdict behind.
    """
    from wqb_harness.cli import main as cli_main

    monkeypatch.delenv("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", raising=False)
    camp = _rich_campaign(tmp_path)
    pack = pack_from_disk("A1", camp)
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps({
        "pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
        "risks": ["mdl27_ebit 量纲不匹配", "group_rank 轴冗余"],
    }), encoding="utf-8")
    rc = cli_main(["state", "verify-skeptic", "--alpha-id", "A1",
                   "--verdict-file", str(fake), "--campaign", str(camp)])
    err = capsys.readouterr().err
    assert rc == 2, err
    assert "REFUSED" in err
    assert not (camp / "audits" / "skeptic_verdict_A1.json").exists()


def test_verify_skeptic_library_call_raises_without_the_switch(tmp_path, monkeypatch):
    """The guard lives in the LIBRARY too: importing the function is not a bypass."""
    from wqb_harness import state_gov

    monkeypatch.delenv("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", raising=False)
    camp = _rich_campaign(tmp_path)
    pack = pack_from_disk("A1", camp)
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps({
        "pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
        "risks": ["mdl27_ebit 量纲不匹配", "group_rank 轴冗余"],
    }), encoding="utf-8")
    with pytest.raises(PermissionError):
        state_gov.verify_skeptic("A1", fake, camp)
    assert not (camp / "audits" / "skeptic_verdict_A1.json").exists()

