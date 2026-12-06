"""Step 2 regression matrix: precheck AST rules, operator registry, chunk durability."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.core.ast_corrector import extract_identifiers
from wqb_harness.core.config import DEFAULT_DATA_DIR
from wqb_harness.core.expression_gate import (
    _check_constant_weight_and_offset,
    _count_weapon_layers,
)
from wqb_harness.core.ast_corrector import load_operator_whitelist
from wqb_harness.robustness_audit import _replace_window


# --- P0-4: operator registry completeness ---------------------------------

def test_verified_skeletons_operators_in_registry():
    """Every operator used by the official skeletons must exist in the registry."""
    whitelist = load_operator_whitelist(DEFAULT_DATA_DIR / "operators_registry.json")
    assert whitelist, "operators_registry.json must be loadable"
    # Core operators EVERY account has; account-specific extras (ts_returns,
    # ts_max, ts_decay_exp_window, clamp, ...) are intentionally NOT asserted:
    # the live registry is the single source of truth and the current account
    # may legitimately lack them (that is exactly what the gate enforces).
    for name in ("rank", "ts_delta", "ts_mean", "group_rank", "add"):
        assert name in whitelist, f"{name} missing from operators_registry.json"

    skel = DEFAULT_DATA_DIR.parent.parent / "knowledge" / "templates" / "verified_skeletons.md"
    if not skel.is_file():
        pytest.skip("verified_skeletons.md not present")
    text_all = skel.read_text(encoding="utf-8-sig")
    # Non-registry tokens that legitimately appear in the skeleton document:
    #   * "combo_a" - the KB's documented pseudo-alias wrapper, not a platform op.
    # The old set also carried "compare", a synthetic token the repo used to emit
    # for comparison operators. That token was a bug (it is not a registry name and
    # made every trade_when gate look hallucinated), so it is gone from both sides.
    # Account-scoped legacy operators referenced by older skeletons but removed
    # from THIS account's live registry. They are tolerated here only because the
    # document is historical; the gate itself still REJECTs them (see the
    # ts_returns regression test in test_group_type_and_sync_os.py).
    legacy_absent = {"group_normalize", "ts_max", "ts_max_diff"}
    synthetic = {"combo_a"} | legacy_absent
    # Local aliases are DEFINED in the document (combo_a = ...) and merely called
    # later; they are not operators.
    local_aliases = {
        line.split("=", 1)[0].strip()
        for line in text_all.splitlines()
        if "=" in line and "(" not in line.split("=", 1)[0]
        and line.split("=", 1)[0].strip().isidentifier()
    }
    unknown: set[str] = set()
    for line in text_all.splitlines():
        text = line.strip()
        if not text or text.startswith(("#", "-", "|", "*", ">", "=")):
            continue
        if "(" not in text or "=" in text.split("(", 1)[0]:
            continue
        try:
            ops, _fields = extract_identifiers(text)
        except Exception:  # noqa: BLE001 - prose lines are not expressions
            continue
        unknown |= {
            o for o in ops
            if o not in whitelist and o not in synthetic and o not in local_aliases
            and o not in legacy_absent
        }
    assert not unknown, f"operators referenced but not registered: {sorted(unknown)}"


def test_explore_requires_non_placeholder_hypothesis():
    """Every explore leg needs a >=15-char real hypothesis (MISSING_HYPOTHESIS)."""
    from wqb_harness.ast_sandbox import precheck_batch

    draft = {"batch": [
        {"expression": "rank(close)", "hypothesis": "test"},
        {"expression": "rank(volume)", "rationale": "   "},
    ]}
    report = precheck_batch(draft, mode="explore", cfg={})
    assert not report.ok
    assert any("MISSING_HYPOTHESIS" in e for e in report.batch_errors), report.batch_errors


def test_explore_rejects_duplicate_hypothesis_and_persists_it():
    """A 4-leg batch with one copied hypothesis is DUPLICATE_HYPOTHESIS."""
    from wqb_harness.ast_sandbox import precheck_batch

    one = "做多现金流改善的一侧，赚预期差"  # >=15 chars
    draft = {"batch": [
        {"expression": "rank(a)", "hypothesis": one},
        {"expression": "rank(b)", "hypothesis": one},
        {"expression": "rank(c)", "idea": one},
        {"expression": "rank(d)", "hypothesis": one},
    ]}
    report = precheck_batch(draft, mode="explore", cfg={})
    assert any("DUPLICATE_HYPOTHESIS" in e for e in report.batch_errors), report.batch_errors
    # Hypothesis still travels into the report even when the batch is rejected.
    assert report.items[0].hypothesis == one
    assert report.as_dict()["items"][0]["hypothesis"] == one


# --- P1-1: weapon nesting + constant weights ------------------------------

def test_weapon_layers_siblings_are_not_stacking():
    assert _count_weapon_layers("add(winsorize(a, std=3), rank(winsorize(b, std=3)))") == 1


def test_weapon_layers_detects_multistatement_stacking():
    stacked = "x = quantile(f1, driver='gaussian'); winsorize(x, std=3)"
    assert _count_weapon_layers(stacked) == 2


def test_constant_signal_weight_blocked():
    assert _check_constant_weight_and_offset(
        "add(multiply(0.5, rank(a)), multiply(0.5, rank(b)))"
    )
    assert _check_constant_weight_and_offset("rank(a) * 0.4 + rank(b) * 0.6")
    # Legal: equal-weight fusion, sign flip, operator parameters.
    assert not _check_constant_weight_and_offset("add(rank(a), rank(b))")
    assert not _check_constant_weight_and_offset("-1 * rank(a)")
    assert not _check_constant_weight_and_offset("winsorize(rank(a), std=3)")


def test_micro_nan_offset_blocked():
    assert _check_constant_weight_and_offset("rank(a) + 0.001")
    assert _check_constant_weight_and_offset("add(rank(a), 0.01)")
    # Legal: a real mathematical offset.
    assert not _check_constant_weight_and_offset("log(1 + abs(x))")
    assert not _check_constant_weight_and_offset("add(rank(a), 1)")


# --- P1-6: AST window replacement -----------------------------------------

def test_replace_window_leaves_float_parameters_alone():
    src = "winsorize(ts_mean(close, 20), std=3)"
    assert _replace_window(src, 3, 4) == src
    assert _replace_window("ts_zscore(close, 10) + hump(rank(x), hump=0.005)", 5, 6) == \
        "ts_zscore(close, 10) + hump(rank(x), hump=0.005)"


def test_replace_window_moves_only_the_window_and_has_floor():
    assert _replace_window("ts_rank(close, 20)", 20, 21) == "ts_rank(close, 21)"
    # w=1 must never collapse to an illegal 0 window.
    assert _replace_window("ts_decay_linear(close, 1)", 1, 0) == "ts_decay_linear(close, 1)"


def test_replace_window_ignores_field_names():
    assert _replace_window("ts_delta(model110, 20)", 110, 111) == "ts_delta(model110, 20)"


# --- P1-4: infix operators are counted ------------------------------------

def test_infix_operators_counted():
    ops, fields = extract_identifiers("rank(a) + rank(b)")
    assert "add" in ops
    assert fields == {"a", "b"}


# --- P0-5: chunk durability -----------------------------------------------

class _FlakyAdapter:
    """Simulates chunk 1 fine, then times out on the second chunk."""

    def __init__(self) -> None:
        self.calls = 0

    def submit_multi_simulation(self, expressions, settings):
        from wqb_harness.core.models import SimResult

        self.calls += 1
        if self.calls >= 2:
            raise TimeoutError("slot contention on second chunk")
        return [
            SimResult(alpha_id="A%d" % i, expression=e, settings=settings,
                      sharpe=1.5, fitness=1.0)
            for i, e in enumerate(expressions)
        ]


def test_partial_chunk_results_survive_timeout(tmp_path):
    from wqb_harness.sim_runner import run_sim

    camp = tmp_path / "camp"
    camp.mkdir()
    (camp / "CURRENT.json").write_text(json.dumps({
        "campaign": camp.name, "alpha_index": {}, "do_not_reload": [],
        "sha256": "",
    }), encoding="utf-8")
    # The first expression is intentionally wide so the non-PPA Lesson 61 route
    # check does not reject the batch before the sim stage under test. The second
    # stays within the anti-blend limit so the partial-save path is reached.
    exprs = [
        "rank(ts_delta(close, 5)) + rank(ts_mean(volume, 20)) + rank(ts_std_dev(high, 10))"
        " + rank(ts_zscore(low, 7)) + rank(ts_scale(open, 9)) + rank(ts_quantile(vwap, 4))",
        "subtract(zscore(ts_zscore(adjfactor, 12)), zscore(ts_rank(cap, 8)))",
    ]
    draft = camp / "draft.json"
    draft.write_text(json.dumps({
        "settings": {"region": "USA", "delay": 1, "universe": "TOP3000"},
        "expressions": exprs,
    }), encoding="utf-8")

    # Start from the REAL settings.yaml and override only the batch window: a partial
    # cfg dict would silently drop every other threshold the precheck needs.
    from wqb_harness.core.config import load_settings

    cfg = load_settings()
    cfg["simulation"] = {
        **dict(cfg.get("simulation") or {}),
        "default_batch_size": 1, "max_batch_size": 1, "min_batch_size": 1,
        "default_track_max_legs": 100,
    }
    result = run_sim(
        camp, draft, channel="RA", adapter=_FlakyAdapter(), live=False,
        fingerprint_db=tmp_path / "fp.sqlite", mode="probe", cfg=cfg,
    )
    assert result.get("partial_saved") is True
    assert result.get("saved_count") == 1
    # The first chunk is on disk even though the run failed.
    files = sorted((camp / "batches").glob("batch_*_results.json"))
    assert files, "a completed chunk must be persisted despite the later timeout"
    payload = json.loads(files[0].read_text(encoding="utf-8"))
    assert payload["results"], "completed results must not be dropped"
