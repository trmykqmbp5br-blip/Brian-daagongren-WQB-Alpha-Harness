"""Stage 1 regression matrix (R1 / R2 / R4-a / R5).

Each test pins one specific cross-module regression that the previous commit
left behind. They are deliberately written against the OBSERVED failure mode
(what the operator actually hit), not against the implementation detail, so a
future refactor can change internals without silently re-opening the hole.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from wqb_harness.ast_sandbox import precheck_batch
from wqb_harness.cli import main
from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.confirmation_desk import build_health_card
from wqb_harness.core.task_exchange import write_signed_audit

REPO = Path(__file__).resolve().parent.parent.parent


def _camp(tmp_path: Path) -> Path:
    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True, exist_ok=True)
    (camp / "audits").mkdir(parents=True, exist_ok=True)
    return camp


def _batch(camp: Path, records: list[dict]) -> Path:
    path = camp / "batches" / "batch_001_results.json"
    path.write_text(json.dumps({"results": records}), encoding="utf-8")
    return path


# --- R1: the QUICK -> FULL promotion path -------------------------------

def test_upgrade_full_draft_is_a_legal_two_expression_batch(tmp_path):
    """R1(2): one promoted alpha must not die on min_batch_size=2."""
    from wqb_harness.cli import _build_upgrade_draft

    camp = _camp(tmp_path)
    _batch(camp, [{
        "alpha_id": "Q1", "expression": "ts_delta(close, 5)",
        "settings": {"region": "USA", "universe": "TOP3000", "delay": 1,
                     "simulation_mode": "QUICK"},
    }])
    built = _build_upgrade_draft(camp, ["Q1"])
    assert "error" not in built, built
    draft = built["draft"]
    assert len(draft["expressions"]) == 2
    assert draft["expressions"][0] == "ts_delta(close, 5)"
    # The second leg is the rank() sibling: real robustness evidence, not filler.
    assert draft["expressions"][1] == "rank(ts_delta(close, 5))"
    assert draft["settings"]["simulation_mode"] == "FULL"
    assert draft["upgrade_full"] is True


def test_upgrade_full_accepts_several_alphas(tmp_path):
    """R1: --upgrade-full takes nargs="+" so a batch of promotions is one call."""
    from wqb_harness.cli import _build_upgrade_draft

    camp = _camp(tmp_path)
    _batch(camp, [
        {"alpha_id": "Q1", "expression": "ts_delta(close, 5)",
         "settings": {"region": "USA", "universe": "TOP3000", "delay": 1}},
        {"alpha_id": "Q2", "expression": "zscore(volume)",
         "settings": {"region": "USA", "universe": "TOP3000", "delay": 1}},
    ])
    built = _build_upgrade_draft(camp, ["Q1", "Q2"])
    assert len(built["draft"]["expressions"]) == 4
    assert built["draft"]["upgrade_alpha_ids"] == ["Q1", "Q2"]


def test_upgrade_full_reports_a_missing_alpha(tmp_path):
    from wqb_harness.cli import _build_upgrade_draft

    camp = _camp(tmp_path)
    _batch(camp, [{"alpha_id": "Q1", "expression": "rank(close)",
                   "settings": {"region": "USA", "universe": "TOP3000", "delay": 1}}])
    built = _build_upgrade_draft(camp, ["NOPE"])
    assert "not found" in built["error"]


def test_quick_projection_does_not_block_full_upgrade(tmp_path):
    """R1(1): the P0-1 projection wrote the QUICK row that then killed the FULL run.

    End-to-end shape of the original deadlock: QUICK sim -> rows land in
    alphas_record -> FULL promotion precheck sees the same MD5 and refuses. The
    mode column is what lets the promotion through EXACTLY once.
    """
    fp = tmp_path / "fp.sqlite"
    db = tmp_path / "state.db"
    storage = StorageManager(db_path=db, config=load_settings())
    camp = _camp(tmp_path)
    settings = SimSettings(region="USA", universe="TOP3000", delay=1,
                           simulation_mode="QUICK")
    storage.upsert_campaign_candidate(
        "Q1", campaign_dir=str(camp), expression="ts_delta(close, 5)",
        region="USA", delay=1, universe="TOP3000",
        metrics={"sharpe": 0.9}, simulation_mode="QUICK",
    )
    draft = {"expressions": ["ts_delta(close, 5)"],
             "settings": {"region": "USA", "universe": "TOP3000", "delay": 1}}
    # A repeat QUICK is still a duplicate.
    quick = precheck_batch(draft, channel="RA", cfg={}, fingerprint_db=fp,
                           history_storage=storage, mode="explore",
                           sim_mode="QUICK")
    assert quick.ok is False
    assert any("Duplicate" in e for i in quick.items for e in i.errors)
    # The FULL promotion is legal and carries an explicit warning.
    full = precheck_batch(draft, channel="RA", cfg={}, fingerprint_db=fp,
                          history_storage=storage, mode="upgrade_full",
                          sim_mode="FULL")
    assert full.ok is True, [i.errors for i in full.items]
    assert any("Upgrading prior QUICK" in w for i in full.items for w in i.warnings)
    # ... and a SECOND FULL is permanent history.
    again = precheck_batch(
        {**draft, "settings": {**draft["settings"], "simulation_mode": "FULL"}},
        channel="RA", cfg={}, fingerprint_db=fp, history_storage=storage,
        mode="upgrade_full", sim_mode="FULL", persist=True,
    )
    redo = precheck_batch(
        {**draft, "settings": {**draft["settings"], "simulation_mode": "FULL"}},
        channel="RA", cfg={}, fingerprint_db=fp, history_storage=storage,
        mode="upgrade_full", sim_mode="FULL",
    )
    assert again.ok is True
    assert redo.ok is False


def test_project_live_results_records_simulation_mode(tmp_path):
    """R1: the projection is downstream of the mode decision, so it must carry it."""
    from wqb_harness.sim_runner import _project_live_results

    storage = StorageManager(db_path=tmp_path / "s.db", config=load_settings())
    camp = _camp(tmp_path)
    res = SimResult(
        alpha_id="A1", expression="rank(close)",
        settings=SimSettings(region="USA", universe="TOP3000", delay=1,
                             simulation_mode="QUICK"),
        sharpe=1.0,
    )
    assert _project_live_results(storage, [res], camp=camp, channel="RA") == 1
    row = storage.get_alpha_record("A1")
    assert row["simulation_mode"] == "QUICK"
    # A later FULL measurement upgrades the same row; a later QUICK never downgrades.
    res.settings = res.settings.model_copy(update={"simulation_mode": "FULL"})
    _project_live_results(storage, [res], camp=camp, channel="RA")
    assert storage.get_alpha_record("A1")["simulation_mode"] == "FULL"
    res.settings = res.settings.model_copy(update={"simulation_mode": "QUICK"})
    _project_live_results(storage, [res], camp=camp, channel="RA")
    assert storage.get_alpha_record("A1")["simulation_mode"] == "FULL"


def test_get_existing_md5_modes_returns_the_strongest_mode(tmp_path):
    from wqb_harness.core.storage.schema import compute_alpha_md5

    storage = StorageManager(db_path=tmp_path / "s.db", config=load_settings())
    settings = SimSettings(region="USA", universe="TOP3000", delay=1)
    md5 = compute_alpha_md5("rank(close)", settings)
    storage.upsert_campaign_candidate(
        "A1", expression="rank(close)", region="USA", delay=1,
        universe="TOP3000", simulation_mode="QUICK",
    )
    assert storage.get_existing_md5_modes([md5]) == {md5: "QUICK"}
    storage.upsert_campaign_candidate(
        "A1", expression="rank(close)", region="USA", delay=1,
        universe="TOP3000", simulation_mode="FULL",
    )
    assert storage.get_existing_md5_modes([md5]) == {md5: "FULL"}
    assert storage.get_existing_md5_modes([]) == {}


# --- R2: end-gate is channel specific -----------------------------------

def _green_minus_end_gate(camp: Path, alpha: str, channel: str) -> None:
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\tchannel\n"
        f"{alpha}\tPASS\t0.42\t0.30\tPASS\t{channel}\n",
        encoding="utf-8",
    )
    base = {"alpha_id": alpha, "verdict": "PASS", "max_corr": 0.30,
            "prod_corr": 0.42, "channel": channel, "missing_count": 0}
    for name in (f"screen_{alpha}.json", f"selfcorr_{alpha}.json",
                 f"prodcorr_{alpha}.json"):
        write_signed_audit(camp / "audits" / name, dict(base))


@pytest.mark.parametrize("channel", ["RA", "ATOM", "PPA"])
def test_next_cmd_end_gate_carries_the_channel(tmp_path, channel):
    """R2: PPA 1.00 / ATOM 1.10 / RA 1.25 / D0 1.40 all live behind --channel."""
    camp = _camp(tmp_path)
    _green_minus_end_gate(camp, "A1", channel)
    card = build_health_card("A1", camp)
    cmd = card["next_cmd"]
    assert cmd.startswith("uv run wqb gate end-gate"), cmd
    assert f"--channel {channel}" in cmd, cmd
    assert f"--campaign {camp}" in cmd


def test_skeptic_next_cmd_uses_the_black_box_runner(tmp_path):
    """R3 follow-through: the exit command performs the review itself."""
    camp = _camp(tmp_path)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "A1\tPASS\t0.42\t0.30\tPASS\n",
        encoding="utf-8",
    )
    base = {"alpha_id": "A1", "verdict": "PASS", "max_corr": 0.30,
            "prod_corr": 0.42, "missing_count": 0}
    for name in ("screen_A1.json", "end-gate_A1.json", "selfcorr_A1.json",
                 "prodcorr_A1.json", "robust_A1.json"):
        write_signed_audit(camp / "audits" / name, dict(base))
    cmd = build_health_card("A1", camp)["next_cmd"]
    assert cmd == f"uv run wqb skeptic --alpha-id A1 --campaign {camp}"


# --- R4-a: no implicit campaign guessing ---------------------------------

def test_precheck_explore_without_campaign_exits_2(tmp_path, capsys):
    draft = tmp_path / "d.json"
    draft.write_text(json.dumps({"expressions": ["rank(close)", "rank(volume)"]}),
                     encoding="utf-8")
    rc = main(["precheck", "--draft", str(draft), "--mode", "explore"])
    capsys.readouterr()
    assert rc == 2


@pytest.mark.parametrize("mode", ["repair", "diagnose", "robust"])
def test_scoped_modes_refuse_to_guess_a_campaign(tmp_path, capsys, mode):
    draft = tmp_path / "d.json"
    draft.write_text(json.dumps({"expressions": ["rank(close)", "rank(volume)"]}),
                     encoding="utf-8")
    assert main(["precheck", "--draft", str(draft), "--mode", mode]) == 2
    capsys.readouterr()


def test_brief_reports_ambiguous_instead_of_reading_the_newest(tmp_path, monkeypatch, capsys):
    """R4-a: with several live campaigns a read must NAME them, not guess."""
    from wqb_harness import brief as brief_mod

    root = tmp_path / "campaigns"
    for name in ("a", "b"):
        d = root / name
        d.mkdir(parents=True)
        (d / "CURRENT.json").write_text(json.dumps({
            "campaign": name, "alpha_index": {"rows": 0},
            "do_not_reload": [], "extra": {}, "sha256": "",
        }), encoding="utf-8")
    monkeypatch.setattr(brief_mod, "REPO_ROOT", tmp_path)
    camp, ambiguous = brief_mod.resolve_campaign(None)
    assert camp is None and ambiguous is True
    one, ambiguous_one = brief_mod.resolve_campaign(str(root / "a"))
    assert one == root / "a" and ambiguous_one is False


# --- R4: cross-process 429 throttle persistence -------------------------

def test_429_in_one_controller_is_visible_to_the_next(tmp_path):
    """R4: a 429 in process A must demote process B BEFORE it fires a request."""
    from wqb_harness.core.concurrency import DynamicConcurrencyController

    shared = tmp_path / "concurrency_state.json"
    a = DynamicConcurrencyController(state_path=shared, success_to_promote=1)
    for _ in range(5):
        a.record_success()
    assert a.get_current_concurrent() == 8
    a.record_failure_429()
    assert a.get_current_concurrent() == 1
    # A NEW process builds its own controller and immediately starts demoted.
    b = DynamicConcurrencyController(state_path=shared)
    assert b.get_current_concurrent() == 1
    assert b.shared_cooldown_remaining() > 0


def test_stale_shared_state_expires_instead_of_pinning_the_pool(tmp_path):
    from wqb_harness.core import concurrency as conc

    shared = tmp_path / "concurrency_state.json"
    conc._write_shared_state(
        {"current_concurrent": 1, "cooldown_until_ts": time.time() - 7200,
         "success_streak": 0}, shared,
    )
    fresh = conc.DynamicConcurrencyController(
        state_path=shared, shared_ttl_s=1800,
    )
    # The demotion is two hours old -> expired, so the pool starts at its default.
    assert fresh.get_current_concurrent() == 3


def test_controller_can_opt_out_of_shared_state(tmp_path):
    from wqb_harness.core.concurrency import DynamicConcurrencyController

    shared = tmp_path / "concurrency_state.json"
    a = DynamicConcurrencyController(state_path=shared)
    a.record_failure_429()
    isolated = DynamicConcurrencyController(state_path=shared, sync_shared=False)
    assert isolated.get_current_concurrent() == 3


# --- R5: the outer loop is a PASS, not a loop ----------------------------

def test_start_daemon_is_a_single_shot_pass():
    text = (REPO / "start_daemon.bat").read_text(encoding="utf-8", errors="replace")
    assert "goto loop" not in text
    assert "timeout /t" not in text
    assert "loop:" not in text.replace(":maybe_sync_fields", "")
    # It must still run the three read-only steps and RETURN the exit code.
    assert "sync-weekly" in text
    assert "daemon --region" in text
    assert "exit /b %_RC%" in text


def test_brief_stale_hint_is_zero_network(tmp_path, monkeypatch):
    from wqb_harness import brief as brief_mod

    monkeypatch.setattr(
        brief_mod, "_stale_block",
        lambda: {"line": "stale=datafields_cache=30d old -> uv run wqb state sync-fields"},
    )
    blocks = {
        "constitution": "ok",
        "campaign": {"campaign": "c", "sha256_ok": True, "rows": 0, "directives": []},
        "slots": {"regular": 4, "super": 1, "atom_recovery": False},
        "kb": "kb", "knowledge_files": [], "memory": {},
        "stale": brief_mod._stale_block(),
        "next": "go",
    }
    lines = brief_mod.render_brief(blocks)
    assert any(line.startswith("stale=") for line in lines)

# --- Defect from the knowledge audit: an unactionable batch gate ---

THEME_FAMILIES = (
    "A_conditional_freeze", "B_denoise_backfill", "C_tail_truncation",
    "D_orthogonal_projection", "E_correlation_structure", "F_turnover_scale",
)


def test_theme_gate_error_names_what_is_missing():
    """The theme table lives in core/, which a mining agent may not read.

    A bare "covers 1 themes < 2" left exactly one way forward: switch to a mode
    that skips the gate (the observed workaround was --mode probe, which bypasses
    the whole exploration rule set while burning live quota). The error must name
    the covered themes, what each expression contributed, and what to add.
    """
    from wqb_harness.core.optimization_guard import evaluate_explore_batch_diversity

    plain = ["ts_delta(close, 5)", "ts_delta(volume, 5)", "zscore(cap)", "rank(vwap)"]
    res = evaluate_explore_batch_diversity(plain, min_distinct_themes=2)
    assert res["errors"], "a zero-theme batch must be rejected"
    msg = res["errors"][0]
    assert ("hit=none" in msg) or ("covered: none" in msg)
    assert "per-expression:" in msg
    # §6.2: the message must also name the available families WITH operators, so a
    # mining agent that cannot read core/ can act on it without bypassing the gate.
    assert "available=" in msg
    assert "cheapest fix:" in msg
    assert any(family in msg for family in THEME_FAMILIES), msg


def test_theme_gate_passes_once_two_families_are_present():
    from wqb_harness.core.optimization_guard import evaluate_explore_batch_diversity

    mixed = [
        "trade_when(volume > 0, rank(close), -1)",
        "group_neutralize(ts_delta(close, 5), sector)",
    ]
    res = evaluate_explore_batch_diversity(
        mixed, min_distinct_themes=2, max_bucket_share=1.0, max_template_ratio=1.0,
        min_non_frequent_expr_ratio=0.0,
    )
    assert not res["errors"], res["errors"]
    assert len(res["themes"]) >= 2


def test_batch_diversity_rulebook_is_agent_readable():
    """The gate the agent CANNOT pass must be documented in the readable layer."""
    from wqb_harness.core.kb_store import KBStore

    books = KBStore().load_rulebooks()
    names = {b["name"] for b in books}
    assert "batch_diversity_gates" in names
    body = next(b["content"] for b in books if b["name"] == "batch_diversity_gates")
    for family in THEME_FAMILIES:
        assert family in body, family
    assert "--json" in body
