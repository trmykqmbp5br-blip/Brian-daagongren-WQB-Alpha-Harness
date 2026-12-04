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
    # Registry lacks ts_decay_exp_window -> dynamic fallback to ts_decay_linear.
    assert res.repaired_expression == "ts_decay_linear(close, 10)"


def test_bare_vector_wrapped(tmp_path):
    """③ A bare VECTOR field is wrapped via vec_avg."""
    from wqb_harness.core.ast_corrector import expand_vector_fields

    t = time.time()
    variants = expand_vector_fields("rank(my_vec_field)", {"my_vec_field"})
    assert time.time() - t < 1.0
    assert variants and "vec_" in variants[0]
    assert variants[0].startswith("rank(vec_")


def test_lesson61_non_ppa_low_ops_rejected(tmp_path):
    """④ A low-op / low-field expression on a non-PPA slot is force-route blocked."""
    expr = "group_rank(ts_delta(close, 20), ts_std_dev(volume, 60))"
    t = time.time()
    errors = _check_channel(expr, "RA", delay=1)
    assert time.time() - t < 1.0
    assert any("Lesson 61" in e or "PPA" in e for e in errors)


def test_ppa_dual_exemption_allows_single_field_atom(tmp_path):
    """--allow-ppa-dual and delay=0 exempt Pure ATOM from route padding."""
    expr = "rank(ts_delta(close, 20))"  # 2 unique ops, 1 field -> PPA-forced on D1
    assert _check_channel(expr, "ATOM", delay=1)
    assert _check_channel(expr, "ATOM", delay=1, allow_ppa_dual=True) == []
    assert _check_channel(expr, "RA", delay=0) == []  # D0 never routed
    # PPA admission stays strict regardless of the dual flag.
    assert _check_channel(expr, "PPA", delay=1, allow_ppa_dual=True) == []
    wide = "rank(add(add(add(close, open), high), low))"  # 4 non-group fields
    assert _check_channel(wide, "PPA", delay=1, allow_ppa_dual=True)


def test_duplicate_md5_and_pure_finetune(tmp_path):
    """⑤ Repeat MD5 and a 5->6 numeric tweak are both intercepted."""
    fp = _fp(tmp_path, "dedup")
    exprs = ["ts_rank(close, 20)", "ts_rank(close, 21)"]
    t = time.time()
    report = precheck_batch(
        {"expressions": exprs}, channel="PPA", cfg={}, fingerprint_db=fp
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
