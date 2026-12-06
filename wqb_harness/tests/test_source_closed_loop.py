# Regression tests for the 6 source-level closed-loop fixes.
from __future__ import annotations

import hashlib
import json

import pytest

from wqb_harness import state_gov
from wqb_harness.confirmation_desk import build_health_card
from wqb_harness.core.operator_contracts import (
    _extract_number,
    load_contracts,
    validate_operator_contracts,
)
from wqb_harness.core.task_exchange import write_signed_audit
from wqb_harness.skeptic_gate import (
    pack_skeptic,
    save_verdict,
    validate_exhaustion_claim,
    validate_verdict,
)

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

def _signed_pack(camp, alpha="A1", **extra):
    audits = camp / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    bundle = {
        "checks": [{"name": "LOW_SHARPE", "result": "PASS"}],
        "pnl_verdict": {"yearly_stats": [{"year": 2024, "pnl": 1.0}]},
        "self_corr": 0.30, "prod_corr": 0.42, "margin_bps": 20.0,
        **extra,
    }
    return pack_skeptic(alpha, campaign_dir=camp, **bundle)


def _save_signed(camp, pack, alpha="A1"):
    raw = {"pack_sha256": pack["pack_sha256"], "verdict": "PROCEED",
           "risks": ["r1", "r2"]}
    v = validate_verdict(raw, pack=pack)
    v["pack_sha256"] = pack["pack_sha256"]
    save_verdict(alpha, v, campaign_dir=camp)


def _sign_gate_audits(camp, alpha="A1", *, prod_corr=0.30, local_sc=0.31,
                      end_gate="PASS"):
    """Write the five HMAC-signed audits required by the confirmation desk."""
    audits = camp / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    base = {"alpha_id": alpha, "verdict": "PASS", "max_corr": local_sc,
            "prod_corr": prod_corr, "missing_count": 0}
    for name in (f"screen_{alpha}.json", f"end-gate_{alpha}.json",
                 f"selfcorr_{alpha}.json", f"prodcorr_{alpha}.json",
                 f"robust_{alpha}.json"):
        payload = dict(base)
        # BUG-3: end-gate verdict now comes solely from the signed audit.
        if name.startswith("end-gate_"):
            payload["verdict"] = end_gate
        write_signed_audit(audits / name, payload)


# --- Task 1: confirmation desk false positives -----------------------------

def test_index_row_matches_by_header_not_first_cell(tmp_path):
    """alpha_id is NOT the first column; header-based lookup must still find it."""
    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "gate_status\tprod_corr\tlocal_sc\tend_gate\talpha_id\n"
        "PASS\t0.42\t0.30\tPASS\tTARGET\n",
        encoding="utf-8",
    )
    _sign_gate_audits(camp, "TARGET")
    pack = _signed_pack(camp, alpha="TARGET")
    _save_signed(camp, pack, "TARGET")
    card = build_health_card("TARGET", camp)
    assert card["dimensions"]["base_gate"]["status"] == "PASS"
    assert card["dimensions"]["pc_sc"]["status"] == "PASS"
    assert card["submit_enabled"] is True


def test_pc_sc_rejects_over_limit_and_bad_format(tmp_path):
    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True)
    pack = _signed_pack(camp)
    _save_signed(camp, pack)
    # 0.75 >= pc_hard_max 0.70 -> REJECT
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t0.75\t0.30\tPASS\n", encoding="utf-8",
    )
    card = build_health_card("A1", camp)
    assert card["dimensions"]["pc_sc"]["status"] == "REJECT"
    assert card["submit_enabled"] is False
    # PENDING / non-numeric and missing local_sc also fail closed
    for text in ("PENDING", "abc", ""):
        (camp / "alpha-index.tsv").write_text(
            f"alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
            f"A1\tPASS\t{text}\t0.30\tPASS\n", encoding="utf-8",
        )
        assert build_health_card("A1", camp)["dimensions"]["pc_sc"]["status"] == "REJECT"


def test_end_gate_uses_real_verdict_not_robust(tmp_path):
    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    pack = _signed_pack(camp)
    _save_signed(camp, pack)
    # robust PASS but end_gate CLOSE -> the end gate is a hard reject and the desk
    # must stop, not hand back another rerun command (P0-3).
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t0.42\t0.30\tCLOSE\n", encoding="utf-8",
    )
    _sign_gate_audits(camp, end_gate="CLOSE")
    card = build_health_card("A1", camp)
    assert card["dimensions"]["end_gate"]["status"] == "REJECT"
    assert card["next_cmd"] == "STOP_REJECTED"
    assert card["submit_enabled"] is False
    assert card["dimensions"]["robust"]["status"] == "PASS"
    # BUG-3: an unsigned index cell / pnl_verdict fallback can never make
    # end_gate PASS; only a signed end-gate audit counts. Dropping the TSV cell
    # leaves the SIGNED CLOSE audit in place, so the verdict stays REJECT.
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\n"
        "A1\tPASS\t0.42\t0.30\n", encoding="utf-8",
    )
    assert build_health_card("A1", camp)["dimensions"]["end_gate"]["status"] == "REJECT"
    # With no signed audit at all the dimension is unknown, never a pass.
    (audits / "end-gate_A1.json").unlink()
    assert build_health_card("A1", camp)["dimensions"]["end_gate"]["status"] == "UNKNOWN"


def test_skeptic_rejects_unsigned_and_tampered_verdict(tmp_path):
    camp = tmp_path / "camp"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    pack = _signed_pack(camp)
    # Raw subagent output written directly -> UNKNOWN/REJECT, never PASS
    (audits / "skeptic_verdict_A1.json").write_text(
        json.dumps({"verdict": "PASS", "pack_sha256": pack["pack_sha256"]}), encoding="utf-8"
    )
    assert build_health_card("A1", camp)["dimensions"]["skeptic"]["status"] == "REJECT"
    # Signed + hash match -> PASS
    _save_signed(camp, pack)
    assert build_health_card("A1", camp)["dimensions"]["skeptic"]["status"] == "PASS"
    # Tamper pack hash -> REJECT
    verdict = json.loads((audits / "skeptic_verdict_A1.json").read_text(encoding="utf-8"))
    verdict["pack_sha256"] = "0" * 64
    (audits / "skeptic_verdict_A1.json").write_text(json.dumps(verdict), encoding="utf-8")
    assert build_health_card("A1", camp)["dimensions"]["skeptic"]["status"] == "REJECT"


# --- Task 2: state_gov strict validation -----------------------------------

def test_check_constitution_fails_on_missing_skill(tmp_path, monkeypatch):
    import wqb_harness.state_gov as sg
    monkeypatch.setattr(sg, "REPO_ROOT", tmp_path)
    (tmp_path / "AGENTS.md").write_text("x" * 100, encoding="utf-8")
    for name in sg.EXPECTED_SKILLS[:-1]:
        p = tmp_path / ".agents" / "skills" / name / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("---\nname: x\n---\n", encoding="utf-8")
    assert sg.check_constitution() == 1  # last skill missing


def test_check_constitution_fails_on_wild_agents(tmp_path, monkeypatch):
    import wqb_harness.state_gov as sg
    monkeypatch.setattr(sg, "REPO_ROOT", tmp_path)
    (tmp_path / "AGENTS.md").write_text("x" * 100, encoding="utf-8")
    for name in sg.EXPECTED_SKILLS:
        p = tmp_path / ".agents" / "skills" / name / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("---\nname: x\n---\n", encoding="utf-8")
    assert sg.check_constitution() == 0
    (tmp_path / "wild" / "AGENTS.md").parent.mkdir(parents=True)
    (tmp_path / "wild" / "AGENTS.md").write_text("other", encoding="utf-8")
    assert sg.check_constitution() == 1


def test_verify_skeptic_and_save_verify_current(tmp_path, monkeypatch):
    # R3 closure: verify-skeptic SIGNS a caller-written verdict, so it is gated
    # behind the explicit offline switch. This test exercises that legacy path on
    # purpose; production goes through the black-box `uv run wqb skeptic`.
    monkeypatch.setenv("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", "1")
    camp = tmp_path / "camp"
    camp.mkdir()
    pack = _signed_pack(camp)
    raw = tmp_path / "raw.json"
    raw.write_text(json.dumps({"pack_sha256": pack["pack_sha256"],
                               "verdict": "PROCEED", "risks": ["r1", "r2"]}),
                   encoding="utf-8")
    res = state_gov.verify_skeptic("A1", raw, camp)
    assert res["verdict"] == "PASS" and res["saved"]
    from wqb_harness.core.task_exchange import verify_signed_audit

    ok, signed, _why = verify_signed_audit(camp / "audits" / "skeptic_verdict_A1.json")
    assert ok, "R3: the verdict must be HMAC-signed, not plain-written"
    assert signed["signed_by"] == "PYTHON_SKEPTIC_RUNNER"
    assert signed["pack_sha256"] == pack["pack_sha256"]

    doc = {"campaign": "camp", "alpha_index": {"rows": 1},
           "do_not_reload": ["batches/"], "extra": {}}
    inp = tmp_path / "input.json"
    inp.write_text(json.dumps(doc), encoding="utf-8")
    saved = state_gov.save_current_from_input(camp, inp)
    v = state_gov.verify_current(camp)
    assert v["ok"] is True and v["sha256"] == saved["sha256"]
    # Tamper -> fail closed
    cur = json.loads((camp / "CURRENT.json").read_text(encoding="utf-8"))
    cur["extra"] = {"tampered": True}
    (camp / "CURRENT.json").write_text(json.dumps(cur), encoding="utf-8")
    assert state_gov.verify_current(camp)["ok"] is False


def test_verify_current_checks_evidence_hashes(tmp_path):
    camp = tmp_path / "camp"
    camp.mkdir()
    ev = camp / "alpha-index.tsv"
    ev.write_text("alpha_id\nA1\n", encoding="utf-8")
    doc = {"campaign": "camp", "alpha_index": {"rows": 1},
           "do_not_reload": ["batches/"],
           "evidence_sha256": {"alpha-index.tsv": hashlib.sha256(ev.read_bytes()).hexdigest()}}
    inp = tmp_path / "input.json"
    inp.write_text(json.dumps(doc), encoding="utf-8")
    state_gov.save_current_from_input(camp, inp)
    assert state_gov.verify_current(camp)["ok"] is True
    ev.write_text("alpha_id\nA2\n", encoding="utf-8")
    assert state_gov.verify_current(camp)["ok"] is False


# --- Task 3: ghost constitution removed ------------------------------------

def test_no_ghost_constitutions_in_repo():
    from wqb_harness.core.config import PACKAGE_ROOT
    assert not (PACKAGE_ROOT / "AGENTS.md").exists()
    assert not (PACKAGE_ROOT / "SKILL.md").exists()
    assert state_gov._find_wild_constitutions() == []


def test_wild_constitution_in_wqb_v2_is_flagged(tmp_path, monkeypatch):
    """Any AGENTS.md outside root -- incl. side projects -- fails the guard."""
    import wqb_harness.state_gov as sg
    monkeypatch.setattr(sg, "REPO_ROOT", tmp_path)
    (tmp_path / "AGENTS.md").write_text("root", encoding="utf-8")
    wild = tmp_path / "wqb_v2" / "AGENTS.md"
    wild.parent.mkdir(parents=True)
    wild.write_text("shadow", encoding="utf-8")
    assert sg._find_wild_constitutions() == [wild]
    assert sg.check_constitution() == 1


# --- Task 4: exhaustion mode ------------------------------------------------

def _exhaustion_pack(positive=("datasetA", "forumB"), negative=("modelC", "fieldD")):
    # P0-2: an exhaustion claim now needs disk-derived coverage under it. These four
    # keys are exactly what _exhaustion_from_index supplies; a hand-built bundle that
    # omits them is rejected as "no measured basis" (see the dedicated rejection test).
    return {
        "alpha_id": "E1",
        "exhaustion_evidence": {
            "dataset": ["ds1"], "forum": ["forum-post"],
            "operator": ["rank", "ts_mean", "zscore"],
            "template": ["S1"], "field": ["f1"],
            "total_legs": 12, "shape_bucket_count": 3,
            "positive_terms": list(positive), "negative_terms": list(negative),
        },
    }


def test_exhaustion_mode_passes_and_rejects():
    pack = _exhaustion_pack()
    raw = {"pack_sha256": "x", "verdict": "PROCEED", "risks": ["r1", "r2"]}
    # validate_exhaustion_claim is independent of pack hash
    assert validate_exhaustion_claim(raw, pack)["verdict"] == "PASS"
    # Missing dimension -> REJECT
    bad = _exhaustion_pack()
    bad["exhaustion_evidence"]["forum"] = []
    assert validate_exhaustion_claim(raw, bad)["verdict"] == "REJECT"
    # Overlap >=20% -> REJECT
    overlap = _exhaustion_pack(positive=("a", "b"), negative=("a", "c"))
    assert validate_exhaustion_claim(raw, overlap)["verdict"] == "REJECT"
    # Full verdict with exhaustion mode
    full = {**pack, "checks": [], "evidence_completeness": {"complete": True},
            "pack_sha256": "h"}
    verdict = {"pack_sha256": "h", "verdict": "PROCEED", "risks": ["r1", "r2"]}
    assert validate_verdict(verdict, pack=full, mode="exhaustion")["verdict"] == "PASS"
    assert validate_verdict(verdict, pack=full, mode="bogus")["verdict"] == "REJECT"


def test_exhaustion_evidence_persists_in_pack():
    pack = pack_skeptic("E2", exhaustion_evidence=_exhaustion_pack()["exhaustion_evidence"])
    assert "exhaustion_evidence" in pack
    assert pack["mode"] == "exhaustion"


def test_exhaustion_claim_without_disk_coverage_is_rejected():
    """P0-2: a claim with zero measured legs / operators / buckets is premature."""
    bare = {
        "alpha_id": "E9",
        "exhaustion_evidence": {
            "dataset": ["ds1"], "forum": ["forum-post"], "operator": ["rank"],
            "template": ["S1"], "field": ["f1"],
            "positive_terms": ["a"], "negative_terms": ["b"],
        },
    }
    raw = {"verdict": "PROCEED", "risks": ["r1", "r2"]}
    result = validate_exhaustion_claim(raw, bare)
    assert result["verdict"] == "REJECT"
    assert any("total_legs" in r for r in result["reasons"])

    # A campaign that ran a single leg is also not exhausted.
    thin = {
        "alpha_id": "E9",
        "exhaustion_evidence": {
            **bare["exhaustion_evidence"],
            "total_legs": 1, "operator": ["rank"], "shape_bucket_count": 1,
        },
    }
    thin_res = validate_exhaustion_claim(raw, thin)
    assert thin_res["verdict"] == "REJECT"
    assert thin_res["disk_evidence"]["total_legs"] == 1


def test_exhaustion_evidence_requires_nonempty_term_sets():
    pack = _exhaustion_pack(positive=(), negative=())
    raw = {"verdict": "PROCEED", "risks": ["r1", "r2"]}
    result = validate_exhaustion_claim(raw, pack)
    assert result["verdict"] == "REJECT"
    assert any("positive_terms" in r for r in result["reasons"])
    assert any("negative_terms" in r for r in result["reasons"])


def test_gate_cli_accepts_sim_batch_envelope(tmp_path):
    """`wqb sim` writes a batch envelope; gate screen must consume it directly.

    The default draft runs QUICK (settings simulation.default_mode), and a QUICK
    PPA report cannot prove MATCHES_THEMES/MATCHES_PYRAMID, so the batch verdict
    is UNKNOWN -> exit 1 (fail-closed). The regression here is that the envelope
    is CONSUMED without a parse/validate crash and the verdict is surfaced.
    A FULL-mode draft must still PASS end-to-end.
    """
    import json
    from wqb_harness.cli import main

    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    draft = tmp_path / "draft.json"
    draft.write_text(
        json.dumps({"expressions": ["ts_rank(close, 20)", "ts_rank(volume, 20)"],
                    "settings": {"simulation_mode": "QUICK"}}),
        encoding="utf-8",
    )
    assert main(["sim", "--campaign", str(camp), "--draft", str(draft),
                 "--channel", "PPA", "--dry-run",
                 "--fingerprint-db", str(tmp_path / "fp.sqlite")]) == 0
    batch = next((camp / "batches").glob("batch_*_results.json"))
    # QUICK PPA: theme rows unmeasured -> UNKNOWN, which is exit 1 by contract.
    assert main(["gate", "screen", "--input", str(batch),
                 "--channel", "PPA"]) == 1

    # FULL-mode envelope -> PASS -> exit 0.
    draft_full = tmp_path / "draft_full.json"
    draft_full.write_text(
        json.dumps({"expressions": ["ts_rank(close, 20)", "ts_rank(volume, 20)"],
                    "settings": {"simulation_mode": "FULL"}}),
        encoding="utf-8",
    )
    assert main(["sim", "--campaign", str(camp), "--draft", str(draft_full),
                 "--channel", "PPA", "--dry-run",
                 "--fingerprint-db", str(tmp_path / "fp.sqlite")]) == 0
    batch_full = sorted((camp / "batches").glob("batch_*_results.json"))[-1]
    assert main(["gate", "screen", "--input", str(batch_full),
                 "--channel", "PPA"]) == 0


def test_gate_prune_cli_on_sim_batch(tmp_path):
    """`gate prune` must consume sim output without a dict/SimResult crash."""
    from wqb_harness.cli import main

    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    draft = tmp_path / "draft.json"
    draft.write_text(
        json.dumps({"expressions": ["ts_rank(close, 20)", "ts_rank(volume, 20)"],
                    "settings": {"simulation_mode": "QUICK"}}),
        encoding="utf-8",
    )
    assert main(["sim", "--campaign", str(camp), "--draft", str(draft),
                 "--channel", "PPA", "--dry-run",
                 "--fingerprint-db", str(tmp_path / "fp2.sqlite")]) == 0
    batch = next((camp / "batches").glob("batch_*_results.json"))
    assert main(["gate", "prune", "--input", str(batch)]) == 0



def test_exhaustion_ai_input_cannot_override_disk_stats(tmp_path):
    """FIX: --input exhaustion_evidence must not override alpha-index.tsv stats."""
    from wqb_harness.cli import main

    camp = tmp_path / "camp"
    camp.mkdir()
    # Give the campaign a real index with a known leg count.
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\texpression\tuniverse\n"
        "A1\trank(close)\tUSA\n"
        "A2\trank(volume)\tUSA\n", encoding="utf-8",
    )
    bundle = {
        "exhaustion_evidence": {
            "total_legs": 9999,        # AI tries to inflate
            "dataset_count": 999,      # AI tries to inflate
            "operator_set": ["fake_op"],
            "supplementary_note": "AI prose is allowed",
        },
    }
    bf = tmp_path / "bundle.json"
    bf.write_text(json.dumps(bundle), encoding="utf-8")
    assert main(["state", "pack-skeptic", "--alpha-id", "E4",
                 "--mode", "exhaustion", "--input", str(bf),
                 "--campaign", str(camp)]) == 0
    pack = json.loads((camp / "audits" / "skeptic_pack_E4.json").read_text(encoding="utf-8"))
    ev = pack["exhaustion_evidence"]
    # Disk-derived core stats win.
    assert ev["total_legs"] == 2
    assert ev["dataset_count"] == 1
    assert "fake_op" not in ev["operator_set"]
    # Supplementary prose survives.
    assert ev["supplementary_note"] == "AI prose is allowed"


def test_cli_pack_and_verify_skeptic_exhaustion(tmp_path, monkeypatch):
    """End-to-end: state pack-skeptic -> verify-skeptic --mode exhaustion."""
    from wqb_harness.cli import main

    monkeypatch.setenv("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", "1")

    camp = tmp_path / "camp"
    camp.mkdir()
    # P0-2: the disk half of the claim must be real, so the campaign needs actual
    # legs. Without an index the pack correctly reports total_legs=0 and rejects.
    # Three distinct operator families and two shape buckets: the disk half of an
    # exhaustion claim is enforced, so a monochrome index would (correctly) fail.
    motifs = [
        "rank(close) + ts_mean(volume, {n})",
        "zscore(ts_delta(returns, {n}))",
        "group_rank(cap, subindustry) - rank(volume)",
    ]
    rows = ["alpha_id\texpression\tregion\tuniverse\tdelay"]
    rows += [
        f"A{i}\t" + motifs[i % len(motifs)].format(n=i + 2) + "\tUSA\tTOP3000\t1"
        for i in range(10)
    ]
    (camp / "alpha-index.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    bundle = {
        "checks": [],  # no readiness checks needed in exhaustion mode
        "exhaustion_evidence": _exhaustion_pack()["exhaustion_evidence"],
    }
    bundle_file = tmp_path / "bundle.json"
    bundle_file.write_text(json.dumps(bundle), encoding="utf-8")
    assert main(["state", "pack-skeptic", "--alpha-id", "E3",
                 "--mode", "exhaustion",
                 "--input", str(bundle_file), "--campaign", str(camp)]) == 0
    pack = json.loads((camp / "audits" / "skeptic_pack_E3.json").read_text(encoding="utf-8"))
    assert pack["mode"] == "exhaustion"

    verdict_file = tmp_path / "verdict.json"
    verdict_file.write_text(json.dumps({
        "pack_sha256": pack["pack_sha256"],
        "verdict": "PROCEED",
        "risks": ["r1", "r2"],
    }), encoding="utf-8")
    assert main(["state", "verify-skeptic", "--alpha-id", "E3",
                 "--verdict-file", str(verdict_file),
                 "--campaign", str(camp), "--mode", "exhaustion"]) == 0
    from wqb_harness.core.task_exchange import verify_signed_audit as _vsa2

    _ok2, signed, _why2 = _vsa2(camp / "audits" / "skeptic_verdict_E3.json")
    assert _ok2, "R3: the verdict must be HMAC-signed, not plain-written"
    assert signed["signed_by"] == "PYTHON_SKEPTIC_RUNNER"
    assert signed["mode"] == "exhaustion"
    assert signed["pack_sha256"] == pack["pack_sha256"]


# --- Task 6: operator_contracts AST holes ----------------------------------

def test_extract_number_handles_signed_and_bool():
    import ast
    assert _extract_number(ast.parse("-5", mode="eval").body) == -5.0
    assert _extract_number(ast.parse("+3", mode="eval").body) == 3.0
    assert _extract_number(ast.parse("4", mode="eval").body) == 4.0
    assert _extract_number(ast.parse("True", mode="eval").body) is None


def test_operator_contracts_ast_holes():
    from wqb_harness.core.ast_corrector import _parse_fastexpr

    contracts = {
        "min_total_args": {"ts_delta": 2, "winsorize": 2},
        "range_keywords": {"ts_delta": {"d": [1, 2520]}, "winsorize": {"std": [0.0001, 100]}},
        "enum_keywords": {"quantile": {"driver": ["gaussian", "cauchy", "uniform"]}},
        "positional_names": {"ts_delta": ["x", "d"], "winsorize": ["x", "std"]},
        "max_total_args": 2,
    }
    # 1) semicolon multi-statement with missing arg must be caught (mode=exec)
    errs = validate_operator_contracts("x = 1; ts_delta(close)", contracts=contracts)
    assert any("requires at least" in e for e in errs)
    # 2) negative window / negative std caught via _extract_number UnaryOp
    errs = validate_operator_contracts("ts_delta(close, -5)", contracts=contracts)
    assert any("outside" in e for e in errs)
    errs = validate_operator_contracts("winsorize(close, std=-1)", contracts=contracts)
    assert any("outside" in e for e in errs)
    # 3) unquoted illegal enum driver caught
    errs = validate_operator_contracts("quantile(close, driver=bogus)", contracts=contracts)
    assert any("driver" in e for e in errs)
    # 4) std=True -> must be numeric error, not silently allowed
    errs = validate_operator_contracts("winsorize(close, std=True)", contracts=contracts)
    assert any("must be numeric" in e for e in errs)
    # max_total_args
    errs = validate_operator_contracts("scale_down(x, 1, 2, 3)", contracts={**contracts, "max_total_args": 2})
    assert any("max_total_args" in e for e in errs)


def test_load_contracts_warns_on_bad_yaml(tmp_path, caplog):
    import logging
    bad = tmp_path / "bad.yaml"
    bad.write_text("min_total_args: [unclosed", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert load_contracts(bad) == {}
    assert any("failed to load operator contracts" in r.message for r in caplog.records)


# --- Gap 1: recursive governance scan + single submit entry ----------------

def test_wild_skill_md_is_flagged(tmp_path, monkeypatch):
    """Gap 1: a SKILL.md outside .agents/skills/*/ fails check-constitution."""
    import wqb_harness.state_gov as sg
    monkeypatch.setattr(sg, "REPO_ROOT", tmp_path)
    (tmp_path / "AGENTS.md").write_text("root", encoding="utf-8")
    for name in sg.EXPECTED_SKILLS:
        p = tmp_path / ".agents" / "skills" / name / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
    assert sg.check_constitution() == 0
    wild = tmp_path / "wqb_v2" / "skills" / "foo" / "SKILL.md"
    wild.parent.mkdir(parents=True)
    wild.write_text("shadow", encoding="utf-8")
    assert ("SKILL.md", wild) in sg._scan_governance_files()
    assert sg.check_constitution() == 1


def test_archived_skills_are_exempt(tmp_path, monkeypatch):
    import wqb_harness.state_gov as sg
    monkeypatch.setattr(sg, "REPO_ROOT", tmp_path)
    (tmp_path / "AGENTS.md").write_text("root", encoding="utf-8")
    for name in sg.EXPECTED_SKILLS:
        p = tmp_path / ".agents" / "skills" / name / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
    archived = tmp_path / "docs" / "archive" / "old" / "SKILL.md"
    archived.parent.mkdir(parents=True)
    archived.write_text("old", encoding="utf-8")
    assert sg.check_constitution() == 0


def test_no_auto_submit_reference_in_unattended_modules():
    """The irreversible submit function must never be referenced headlessly."""
    from wqb_harness.core.config import PACKAGE_ROOT
    forbidden = ("alpha_submitter", "submit_authorized")
    for rel in ("cli.py", "sim_runner.py", "daemon_scheduler.py", "migrate.py"):
        text = (PACKAGE_ROOT / rel).read_text(encoding="utf-8")
        # Ignore docstring-only mentions that are not call sites.
        for token in forbidden:
            for line in text.splitlines():
                code = line.split("#", 1)[0]
                stripped = code.strip()
                if token in code and not stripped.startswith(('"', "*", "#")):
                    pytest.fail(f"{rel} references {token}: {line.strip()}")



# --- Gap 2: knowledge flywheel hard locks ---

def test_check_kb_enforces_4kb_limit(tmp_path, monkeypatch):
    import wqb_harness.state_gov as sg
    monkeypatch.setattr(sg, "CANONICAL_DIR", tmp_path / "canonical")
    monkeypatch.setattr(sg, "SKELETONS_FILE", tmp_path / "verified_skeletons.md")
    monkeypatch.setattr(sg, "DEAD_PATHS_FILE", tmp_path / "dead-paths.md")
    (tmp_path / "canonical").mkdir()
    (tmp_path / "canonical" / "DEU_model.md").write_text("x" * 100, encoding="utf-8")
    (tmp_path / "verified_skeletons.md").write_text("x", encoding="utf-8")
    (tmp_path / "dead-paths.md").write_text("x", encoding="utf-8")
    assert sg.check_kb() == 0
    (tmp_path / "canonical" / "BIG.md").write_text("x" * 5000, encoding="utf-8")
    assert sg.check_kb() == 1


def test_kb_append_rejects_tech_fail_and_hit_count(tmp_path, monkeypatch):
    import wqb_harness.state_gov as sg
    dp = tmp_path / "dead-paths.md"
    dp.write_text("header\n", encoding="utf-8")
    monkeypatch.setattr(sg, "DEAD_PATHS_FILE", dp)
    assert sg.kb_append("dead-paths", {"batch_id": "B1", "fail_label": "TECH_FAIL",
                                       "fail_basis": "timeout", "sample_n": 2}) == 1
    assert dp.read_text(encoding="utf-8") == "header\n"
    # L3 (revision 3): a well-formed record is still not enough - the permanent-death
    # gates are evaluated from the LEDGER, so a record with no campaign_dir is now
    # refused with exit 2 (was 0 before those gates existed).
    assert sg.kb_append("dead-paths", {"batch_id": "B1", "fail_label": "LOW_SHARPE",
                                       "fail_basis": "sharpe<1", "sample_n": 2}) == 2
    assert dp.read_text(encoding="utf-8") == "header\n"
    sk = tmp_path / "skeletons.md"
    sk.write_text("header\n", encoding="utf-8")
    monkeypatch.setattr(sg, "SKELETONS_FILE", sk)
    # T2.4: hit_count telemetry is banned; verified-skeletons promotion now
    # requires alpha_id + campaign_dir + expression and a signed health card.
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
           "expression": "rank(close)", "note": "S1"}
    assert sg.kb_append("verified-skeletons", {"hit_count": 10, "note": "x"}) == 1
    assert sk.read_text(encoding="utf-8") == "header\n"
    assert sg.kb_append("verified-skeletons", rec) == 0
    assert "alpha_id=A1" in sk.read_text(encoding="utf-8")


def test_kb_get_slice_and_search_summary(tmp_path):
    from wqb_harness.core.kb_store import KBStore
    kb = KBStore()
    rows = kb.search_summary("prod correlation", top=7, explore=3)
    assert isinstance(rows, list)
    for row in rows:
        assert set(row) == {"item_id", "title", "tags", "snippet_80c"}
    text = kb.read_doc_slice("canonical/POLICY.md", 1, 5)
    assert len(text.splitlines()) <= 5
    with pytest.raises(ValueError):
        kb.read_doc_slice("../AGENTS.md", 1, 5)
