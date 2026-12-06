"""Regression tests for GROUP-type gate and sync-os CLI wiring."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

NEGATIVE = [
    'multiply(bucket(rank(cap), range="0,1,0.2"), rank(close))',
    'multiply(densify(industry), rank(close))',
    'add(industry, rank(close))',
]
POSITIVE = [
    'multiply(group_rank(close, subindustry), rank(volume))',
    'group_rank(returns, bucket(rank(cap), range="0,1,0.2"))',
    'group_neutralize(returns, densify(group_cartesian_product(industry, country)))',
]


@pytest.mark.parametrize('expr', NEGATIVE)
def test_group_type_in_matrix_op_is_rejected(expr):
    from wqb_harness.core.expression_gate import _check_group_type_in_matrix_op

    errors = _check_group_type_in_matrix_op(expr)
    assert any('GROUP_TYPE_IN_MATRIX_OP' in e for e in errors), (expr, errors)


@pytest.mark.parametrize('expr', POSITIVE)
def test_group_type_gate_does_not_kill_matrix_group_ops(expr):
    from wqb_harness.core.expression_gate import _check_group_type_in_matrix_op

    assert _check_group_type_in_matrix_op(expr) == [], expr


def test_ts_returns_rejected_when_registry_lacks_it(tmp_path: Path):
    """The operator registry is the ONLY whitelist; no hardcoded ts_returns."""
    from wqb_harness.core.config import load_settings
    from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg

    reg = tmp_path / "operators_registry.json"
    reg.write_text(json.dumps([
        {"name": "rank", "scope": "REGULAR"},
        {"name": "ts_delta", "scope": "REGULAR"},
    ]), encoding="utf-8")
    cfg = load_settings()
    gc = gate_config_from_cfg(cfg)
    gc.operators_registry_path = reg
    gc.use_fastplus = False
    gc.validate_fields = False
    res = check_expression("rank(ts_returns(close, 20))", cfg=cfg, gate_cfg=gc)
    assert not res.ok
    assert any("ts_returns" in e for e in res.errors), res.errors


def test_group_type_gate_wired_into_check_expression():
    from wqb_harness.core.config import load_settings
    from wqb_harness.core.expression_gate import check_expression, gate_config_from_cfg

    cfg = load_settings()
    gc = gate_config_from_cfg(cfg)
    gc.validate_ast = False
    gc.validate_fields = False
    gc.use_fastplus = False
    res = check_expression('add(industry, rank(close))', cfg=cfg, gate_cfg=gc)
    assert not res.ok
    assert any('GROUP_TYPE_IN_MATRIX_OP' in e for e in res.errors)


def test_sync_operators_cli_force_refresh_and_overwrites_registry(tmp_path, monkeypatch):
    """sync-operators must call get_operators(force_refresh=True) and atomically persist."""
    import wqb_harness.core.auth as auth_mod
    import wqb_harness.core.wqb_adapter as adapter_mod
    from wqb_harness import state_gov

    seen: dict[str, bool] = {}
    reg = tmp_path / "operators_registry.json"

    class _FakeAdapter:
        operators_cache_path = reg

        def get_operators(self, *, force_refresh=False):
            seen["force_refresh"] = force_refresh
            from wqb_harness.core.task_exchange import atomic_write_text

            atomic_write_text(reg, json.dumps([{"name": "rank", "scope": "REGULAR"}]))
            return [{"name": "rank", "scope": "REGULAR"}]

    monkeypatch.setattr(auth_mod, "create_session_cached", lambda cfg: object())
    monkeypatch.setattr(adapter_mod, "WQBAdapter",
                        lambda config=None, session=None: _FakeAdapter())
    rc = state_gov._cli_sync_operators(object())
    assert rc == 0
    assert seen.get("force_refresh") is True
    assert json.loads(reg.read_text(encoding="utf-8"))[0]["name"] == "rank"


def test_sync_os_cli_writes_watermark_and_unlocks_empty_region(tmp_path, monkeypatch):
    """CLI sync-os records a verified-empty water mark even for GLB."""
    from types import SimpleNamespace

    from wqb_harness import state_gov
    from wqb_harness.core.models import SimSettings, SimResult

    calls: list[str] = []

    class _FakeAdapter:
        def sync_os_alphas(self, region, storage, *, stale_days=7, force_refresh=False):
            calls.append(region)
            return {"USA": 2, "GLB": 0}.get(region, 0)

    # Redirect the water mark into this test's temp dir.
    monkeypatch.setattr(state_gov, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(state_gov, "create_session_cached", lambda cfg: object(), raising=False)
    # create_session_cached / StorageManager / WQBAdapter are imported INSIDE
    # _cli_sync_os, so patch their source modules instead.
    import wqb_harness.core.auth as auth_mod
    import wqb_harness.core.storage as storage_mod
    import wqb_harness.core.wqb_adapter as adapter_mod

    monkeypatch.setattr(auth_mod, "create_session_cached", lambda cfg: object())
    monkeypatch.setattr(storage_mod, "StorageManager", lambda config=None, **kw: object())
    monkeypatch.setattr(adapter_mod, "WQBAdapter", lambda config=None, session=None: _FakeAdapter())

    rc = state_gov._cli_sync_os(
        SimpleNamespace(regions=["USA", "GLB"], stale_days=7, force=False)
    )
    assert rc == 0
    assert calls == ["USA", "GLB"]
    wm = json.loads((tmp_path / ".state" / "os_sync_state.json").read_text(encoding="utf-8"))
    assert wm["regions"]["USA"]["os_count"] == 2
    assert wm["regions"]["GLB"]["os_count"] == 0
    assert wm["regions"]["GLB"]["verified_empty"] is True

    # The verified-empty flag is exactly what selfcorr accepts as PASS/0.0.
    from wqb_harness.quality_gate import selfcorr

    cand = SimResult(
        alpha_id="T1", expression="rank(close)",
        settings=SimSettings(region="GLB"),
        pnl_series={"2024-01-01": 0.1}, checks=[],
    )
    verdict = selfcorr(
        cand, {}, region_book_verified_empty=wm["regions"]["GLB"]["verified_empty"]
    )
    assert verdict["verdict"] == "PASS"
    assert verdict["max_corr"] == 0.0
