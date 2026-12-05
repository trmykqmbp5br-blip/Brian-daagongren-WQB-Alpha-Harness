"""Step 2 acceptance tests: deterministic precheck interception classes.

Five classes (manual §2.2): ghost op / decay self-heal / bare VECTOR wrap /
Lesson 61 non-PPA guard / duplicate-MD5 or pure-parameter-finetune.
All tests are offline and must complete in <1s each.
"""
import time

from wqb_harness.ast_sandbox import _check_channel, precheck_batch
from wqb_harness.core.expression_gate import check_expression


def _fp(tmp_path, name):
    return str(tmp_path / f"{name}.sqlite")


def test_ghost_operator_rejected(tmp_path):
    """① A hallucinated operator is rejected by the gate whitelist."""
    t = time.time()
    res = check_expression("ts_zzz_fake(close, 10)", cfg={})
    assert time.time() - t < 1.0
    assert not res.ok
    assert any("hallucinated" in e.lower() for e in res.errors)


def test_decay_alias_self_heal(tmp_path):
    """② ts_decay_exponential(..., d=10) is rewritten to positional exp_window."""
    t = time.time()
    res = check_expression("ts_decay_exponential(close, d=10)", cfg={})
    assert time.time() - t < 1.0
    # P0-4: ts_decay_exp_window IS an official operator and now lives in the
    # registry, so the alias self-heals onto it directly. The ts_decay_linear
    # downgrade is only the fallback for a registry that lacks it.
    assert res.repaired_expression == "ts_decay_exp_window(close, 10)"
    assert res.ok


def test_bare_vector_wrapped(tmp_path):
    """③ A bare VECTOR field is wrapped via vec_avg."""
    from wqb_harness.core.ast_corrector import expand_vector_fields

    t = time.time()
    variants = expand_vector_fields("rank(my_vec_field)", {"my_vec_field"})
    assert time.time() - t < 1.0
    assert variants and "vec_" in variants[0]
    assert variants[0].startswith("rank(vec_")


def test_lesson61_non_ppa_low_ops_is_tagged_not_blocked(tmp_path):
    """L1: during SEARCH a low-op / low-field expression is only route-TAGGED."""
    expr = "group_rank(ts_delta(close, 20), ts_std_dev(volume, 60))"
    t = time.time()
    errors, warnings, hint = _check_channel(expr, "RA", delay=1, mode="explore")
    assert time.time() - t < 1.0
    # Nothing blocks the search; the routing fact is recorded for the submit stage.
    assert errors == []
    assert any("Lesson 61" in w or "PPA" in w for w in warnings)
    assert hint == "PPA_NATIVE_SHAPE"
    # A verify-time mode still adjudicates the route as a hard stop.
    late_errors, _wl, _hl = _check_channel(expr, "RA", delay=1, mode="verify")
    assert any("Lesson 61" in e or "PPA" in e for e in late_errors)


def test_ppa_dual_exemption_allows_single_field_atom(tmp_path):
    """--allow-ppa-dual and delay=0 exempt Pure ATOM from route padding."""
    expr = "rank(ts_delta(close, 20))"  # 2 unique ops, 1 field -> PPA-forced on D1
    assert _check_channel(expr, "ATOM", delay=1, mode="verify")[0]
    dual_errors, _w, _h = _check_channel(
        expr, "ATOM", delay=1, allow_ppa_dual=True, mode="verify",
    )
    assert dual_errors == []
    assert _check_channel(expr, "RA", delay=0, mode="verify")[0] == []  # D0 never routed
    # PPA admission stays strict regardless of the dual flag.
    assert _check_channel(expr, "PPA", delay=1, allow_ppa_dual=True)[0] == []
    wide = "rank(add(add(add(close, open), high), low))"  # 4 non-group fields
    assert _check_channel(wide, "PPA", delay=1, allow_ppa_dual=True)[0]


def test_duplicate_md5_and_pure_finetune(tmp_path):
    """⑤ Repeat MD5 and a 5->6 numeric tweak are both intercepted."""
    fp = _fp(tmp_path, "dedup")
    exprs = ["ts_rank(close, 20)", "ts_rank(close, 21)"]
    # Warm up first: the <1s budget is about per-call gate cost, not one-time lazy
    # imports of yaml/sqlite/ast at process start (which the whole suite shares).
    precheck_batch(
        {"expressions": ["ts_rank(open, 5)"]}, channel="PPA", cfg={},
        fingerprint_db=_fp(tmp_path, "warmup"),
    )
    t = time.time()
    # L4: the anti-finetune rule is SEARCH hygiene, deliberately waived in
    # explore / diagnose / robust. This contract is therefore asserted on the
    # verify mode, which still owns that rule.
    report = precheck_batch(
        {"expressions": exprs}, channel="PPA", cfg={}, mode="verify",
        fingerprint_db=fp,
    )
    assert time.time() - t < 1.0
    assert report.items[1].ok is False
    assert any("finetune" in e.lower() for e in report.items[1].errors)
    # Default precheck is read-only: a plain re-run must NOT self-kill.
    report_ro = precheck_batch(
        {"expressions": exprs}, channel="PPA", cfg={}, fingerprint_db=fp
    )
    assert report_ro.items[0].ok is True
    # With persist=True the first run stores fingerprints; the next run sees them.
    precheck_batch(
        {"expressions": exprs}, channel="PPA", cfg={}, fingerprint_db=fp, persist=True
    )
    report2 = precheck_batch(
        {"expressions": exprs}, channel="PPA", cfg={}, fingerprint_db=fp
    )
    assert any("MD5" in e for e in report2.items[0].errors)


# --- Gap 3: explore/repair modes, skeleton layer, token, ATOM contamination ---

def test_explore_quota_and_skeleton_flood(tmp_path):
    from wqb_harness.ast_sandbox import precheck_batch
    fp = _fp(tmp_path, "quota")
    # T2.2: a 2-expression all-high-frequency batch now fails the AST diversity
    # gate (bucket share + non-frequent operator ratio), not the old 5+3 quota.
    report = precheck_batch(
        {"expressions": ["ts_rank(close, 20)", "ts_rank(close, 21)"]},
        channel="PPA", cfg={}, fingerprint_db=fp, mode="explore",
    )
    assert report.ok is False
    assert any(("bucket" in e or "non-frequent" in e or "themes" in e)
               for e in report.batch_errors)


def test_atom_pv1_contamination_blocked(tmp_path):
    from wqb_harness.ast_sandbox import precheck_batch
    fp = _fp(tmp_path, "atom")
    report = precheck_batch(
        {"expressions": ["rank(ts_delta(close, 20))"]},
        channel="ATOM", cfg={}, fingerprint_db=fp, allow_ppa_dual=False,
    )
    assert any("pv1" in e.lower() for e in report.items[0].errors)
    # P1-5: a [PPA+ATOM] DUAL alpha is still a Pure-ATOM submission, so the
    # implied-pv1 guard now runs under allow_ppa_dual as well. The exemption used to
    # skip exactly the lane the dual routing exists for.
    report2 = precheck_batch(
        {"expressions": ["rank(ts_delta(close, 20))"]},
        channel="ATOM", cfg={}, fingerprint_db=_fp(tmp_path, "atom2"),
        allow_ppa_dual=True,
    )
    assert any("pv1" in e.lower() for e in report2.items[0].errors)
    # A genuinely single-dataset expression still passes on the dual lane.
    clean = precheck_batch(
        {"expressions": ["group_rank(ts_rank(ts_delta(anl4_cfo_value, 20), 20), subindustry)"]},
        channel="ATOM", cfg={}, fingerprint_db=_fp(tmp_path, "atom3"),
        allow_ppa_dual=True,
    )
    assert not any("pv1" in e.lower() for e in clean.items[0].errors)


def test_skeleton_layer_persists_and_blocks_window_tweak(tmp_path):
    from wqb_harness.ast_sandbox import precheck_batch, record_fingerprint, skeleton_hash
    fp = _fp(tmp_path, "skel")
    expr = "ts_rank(close, 20)"
    # Skeleton scope: the same shape in another region must NOT collide.
    from wqb_harness.core.models import SimSettings
    usa = SimSettings(region="USA", universe="TOP3000", delay=1,
                      neutralization="INDUSTRY", decay=0, truncation=0.08, max_trade="OFF")
    deu = usa.model_copy(update={"region": "DEU"})
    assert skeleton_hash(expr, usa) != skeleton_hash(expr, deu)
    # Persist with the same scope precheck will compute.
    record_fingerprint("md5-fake", expr, fingerprint_db=fp, settings=usa)
    report = precheck_batch(
        {"expressions": ["ts_rank(close, 21)"]},
        channel="PPA", cfg={}, fingerprint_db=fp, mode="explore",
    )
    # Previously-simulated (unscoped) skeletons still block in explore mode.
    assert any("skeleton" in e.lower() for e in report.items[0].errors)


def test_one_time_precheck_token(tmp_path, monkeypatch):
    from wqb_harness import core
    from wqb_harness.core.precheck_token import issue_token, verify_token
    d = tmp_path / "draft.json"
    d.write_text('{"expressions": ["rank(close)"]}', encoding="utf-8")
    import wqb_harness.core.precheck_token as pt
    monkeypatch.setattr(pt, "_SECRET_PATH", tmp_path / "secret")
    monkeypatch.setattr(pt, "_TOKENS", tmp_path / "tokens")
    tok = issue_token(d, channel="RA", verdict={"ok": True, "total": 1, "passed": 1, "rejected": 0})
    ok, _ = verify_token(tok, d, channel="RA")
    assert ok is True
    # second use fails (one-time consumption)
    nonce = tok["nonce"]
    ok2, reason = verify_token(nonce, d, channel="RA")
    assert ok2 is False and "signature" not in reason.lower()
    # tampered draft fails identity check
    tok2 = issue_token(d, channel="RA", verdict={"ok": True})
    d.write_text('{"expressions": ["rank(volume)"]}', encoding="utf-8")
    ok3, _ = verify_token(tok2, d, channel="RA")
    assert ok3 is False

