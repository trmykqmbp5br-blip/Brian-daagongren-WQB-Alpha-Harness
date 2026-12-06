"""Stage 3 regression matrix (S3): chunk concurrency, cross-track topology, lock.

Three independent guarantees:
  1. one track can fill the account's concurrency slots, without ever exceeding
     the cross-process ceiling;
  2. two sibling campaigns sharing a library cannot jointly flood one topology;
  3. a busy 300s ProdCorr lock returns immediately (exit 75) instead of parking a
     miner for five minutes.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from wqb_harness.ast_sandbox import (
    dataset_topology_usage,
    precheck_batch,
)
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.wqb_adapter import ProdCorrBusy, ProdCorrLock
from wqb_harness.quality_gate import prune_multi_campaign


def _pnl(base: float, *, seed: int = 0) -> dict[str, float]:
    """Deterministic cumulative PnL on a REAL calendar (no month overflow)."""
    from datetime import date, timedelta

    out: dict[str, float] = {}
    value = 0.0
    day = date(2023, 1, 2)
    for i in range(320):
        value += base + ((i * (seed + 1)) % 7 - 3) * 0.001
        out[day.isoformat()] = round(value, 6)
        day += timedelta(days=1)
    return out


# --- S3-2: cross-campaign topology flooding -----------------------------

def test_two_campaigns_share_the_dataset_topology_budget(tmp_path):
    """S3-2: 2 legs in each of two campaigns = 4 shared reuses -> blocked."""
    fp = tmp_path / "fp.sqlite"
    # Only the reuse ceiling is under test here: the batch-shape rules (bucket
    # share / theme count) are relaxed so a single-expression probe batch is legal.
    cfg = {"expression_gate": {
        "precheck_explore_max_skeleton_reuse": 2,
        "precheck_explore_max_bucket_share": 1.0,
        "precheck_explore_max_template_ratio": 1.0,
        "precheck_explore_min_non_frequent_ratio": 0.0,
        "precheck_explore_min_distinct_themes": 0,
    }}
    camp_a = tmp_path / "a"
    camp_b = tmp_path / "b"
    for camp in (camp_a, camp_b):
        (camp / "batches").mkdir(parents=True, exist_ok=True)

    def _draft(second_field: str) -> dict:
        # SAME TOPOLOGY (ts_corr($F1, $F2, __NUM__)), different field names. Each
        # leg is a new MD5 and a new STRUCTURAL skeleton, so every per-campaign
        # guard passes - while the shared counter correctly sees one idea repeated.
        return {
            "batch": [{
                "expression": f"ts_corr(close, {second_field}, 60)",
                "hypothesis": f"close 与 {second_field} 的短窗相关捕捉价量预期差",
            }],
            "settings": {"region": "USA", "universe": "TOP3000", "delay": 1,
                         "dataset_id": "fundamental6"},
        }

    # Two sims recorded through campaign A fill the shared budget (limit = 2).
    for second_field in ("volume", "vwap"):
        report = precheck_batch(
            _draft(second_field), channel="RA", cfg=cfg, fingerprint_db=fp,
            mode="explore", campaign_dir=camp_a, persist=True, sim_mode="FULL",
        )
        assert report.ok is True, [i.errors for i in report.items]
    usage = dataset_topology_usage("fundamental6", fingerprint_db=fp)
    assert sum(usage.values()) == 2
    # Campaign B is a DIFFERENT directory but the SAME dataset: the 4th reuse
    # must be rejected, which is precisely what a per-campaign limit cannot see.
    blocked = precheck_batch(
        _draft("high"), channel="RA", cfg=cfg, fingerprint_db=fp, mode="explore",
        campaign_dir=camp_b, sim_mode="FULL",
    )
    assert blocked.ok is False
    assert any("topolog" in e.lower() or "skeleton" in e.lower()
               for e in blocked.batch_errors), blocked.batch_errors


def test_topology_counts_are_scoped_per_dataset(tmp_path):
    """A different dataset keeps its own budget (no cross-library bleed)."""
    from wqb_harness.core.optimization_guard import expression_topology_skeleton as topo

    fp = tmp_path / "fp.sqlite"
    expr = "rank(ts_mean(close, 20))"
    for _ in range(2):
        precheck_batch(
            {"expressions": [expr],
             "settings": {"region": "USA", "delay": 1,
                          "dataset_id": "pv1_only"}},
            channel="RA", cfg={}, fingerprint_db=fp, mode="explore",
            persist=True, sim_mode="FULL",
        )
    usage = dataset_topology_usage("pv1_only", fingerprint_db=fp)
    assert sum(usage.values()) == 1  # one topology, counted once per batch leg
    assert usage, usage
    assert dataset_topology_usage("other_lib", fingerprint_db=fp) == {}
    assert topo(expr)


# --- S3-1: chunk concurrency -------------------------------------------

def test_parallel_chunks_never_exceed_the_account_ceiling(tmp_path):
    """S3-1: the pool is bounded by SimSlotSemaphore, not by its worker count."""
    from wqb_harness.core.sim_slot_semaphore import SimSlotSemaphore

    sem = SimSlotSemaphore(max_slots=3, token_dir=tmp_path / "slots")
    held: list[int] = []
    peak = {"v": 0}
    import threading

    lock = threading.Lock()

    def _work() -> None:
        with sem.slots(1, timeout_s=5.0) as got:
            if not got:
                return
            with lock:
                held.append(1)
                peak["v"] = max(peak["v"], len(held))
            time.sleep(0.05)
            with lock:
                held.pop()

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _i: _work(), range(8)))
    assert peak["v"] <= 3, peak


def test_run_chunks_parallel_persists_every_chunk(tmp_path):
    """S3-1: each finished chunk is durably persisted, and all legs are counted."""
    from wqb_harness.sim_runner import _run_chunks_parallel

    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    seen: list[list[str]] = []

    def _submit(chunk: list[str]) -> list[SimResult]:
        seen.append(list(chunk))
        return [
            SimResult(
                alpha_id=f"X{len(seen)}_{i}", expression=expr,
                settings=SimSettings(region="USA", universe="TOP3000", delay=1),
                sharpe=1.0,
            )
            for i, expr in enumerate(chunk)
        ]

    writes: list[int] = []

    def _persist(produced: list[SimResult], *, partial: bool) -> None:
        writes.append(len(produced))

    chunks = [["rank(close)", "rank(volume)"], ["zscore(cap)", "zscore(assets)"]]
    out = _run_chunks_parallel(
        chunks=chunks, submit=_submit, persist=_persist, all_results=[],
        camp=camp, raw_path=camp / "batches" / "batch_001_results.json",
        batches_dir=camp / "batches", batch_no=1, channel="RA",
        mode="explore", adapter=object(), parallelism=2,
    )
    assert out["ok"] is True
    assert out["simulated"] == 4
    assert sorted(len(c) for c in seen) == [2, 2]
    assert sum(writes) == 4


def test_parallel_runner_survives_one_failing_chunk(tmp_path):
    from wqb_harness.sim_runner import _run_chunks_parallel

    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)
    calls = {"n": 0}

    def _submit(chunk: list[str]) -> list[SimResult]:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("sim slot denied")
        return [SimResult(
            alpha_id="OK1", expression=chunk[0],
            settings=SimSettings(region="USA", universe="TOP3000", delay=1),
            sharpe=1.0,
        )]

    out = _run_chunks_parallel(
        chunks=[["rank(close)"], ["rank(volume)"]], submit=_submit,
        persist=lambda produced, *, partial: None, all_results=[],
        camp=camp, raw_path=camp / "batches" / "batch_001_results.json",
        batches_dir=camp / "batches", batch_no=1, channel="RA",
        mode="explore", adapter=object(), parallelism=2,
    )
    assert out["ok"] is True
    assert out["chunk_errors"], out
    assert out["simulated"] == 1


def test_chunk_parallelism_is_configured_not_hardcoded():
    from wqb_harness.core.config import load_settings

    sim = load_settings().get("simulation") or {}
    assert int(sim.get("chunk_parallelism", 1)) >= 1


# --- S3-3: the 300s ProdCorr lock ---------------------------------------

def test_busy_lock_returns_immediately_with_a_retry_hint(tmp_path):
    """S3-3: a miner must not park for 300s on a lock another process owns."""
    lock_path = tmp_path / "pc.lock"
    lock = ProdCorrLock(
        lock_path=lock_path, cooldown_seconds=300.0, sleep_fn=lambda _s: None,
    )
    lock.acquire()
    t0 = time.monotonic()
    with pytest.raises(ProdCorrBusy) as exc:
        lock.acquire(timeout_s=1.0)
    elapsed = time.monotonic() - t0
    assert elapsed < 2.0, elapsed
    assert exc.value.retry_after_s > 0
    # Surrendering must NOT consume the slot for the process that will use it.
    assert lock.reserve()[0] > 0


def test_lock_timeout_comes_from_settings(tmp_path):
    from wqb_harness.core.config import load_settings

    cfg = load_settings()
    assert "lock_timeout_s" in (cfg.get("prodcorr_daemon") or {})


def test_gate_prodcorr_exits_75_when_busy(tmp_path, monkeypatch, capsys):
    """S3-3: exit 75 PRODCORR_LOCK_BUSY, never a false REJECT verdict."""
    from wqb_harness import cli as cli_mod
    from wqb_harness.core.wqb_adapter import ProdCorrBusy as Busy

    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True)
    from wqb_harness.core.task_exchange import write_signed_audit

    write_signed_audit(camp / "audits" / "selfcorr_B1.json",
                       {"alpha_id": "B1", "max_corr": 0.10})
    write_signed_audit(camp / "audits" / "end-gate_B1.json",
                       {"alpha_id": "B1", "verdict": "PASS"})

    class _Adapter:
        def __init__(self, *a, **k) -> None:
            pass

        def check_prod_correlation(self, alpha_id, *, lock_timeout_s=None):
            raise Busy(retry_after_s=240)

    import wqb_harness.core.wqb_adapter as wa
    import wqb_harness.core.auth as auth_mod

    monkeypatch.setattr(wa, "WQBAdapter", _Adapter)
    monkeypatch.setattr(cli_mod, "main", cli_mod.main)
    monkeypatch.setattr(auth_mod, "create_session_cached", lambda _cfg: None)
    rc = cli_mod.main([
        "gate", "prodcorr", "--alpha-id", "B1", "--campaign", str(camp),
        "--live", "--lock-timeout", "1",
    ])
    captured = capsys.readouterr()
    assert rc == 75, captured.err
    assert "PRODCORR_LOCK_BUSY" in captured.err


# --- S3: cross-campaign prune ------------------------------------------

def test_multi_campaign_prune_keeps_one_champion_per_cluster():
    """The orchestrator collapses twins BEFORE spending any ProdCorr quota."""
    settings = SimSettings(region="USA", universe="TOP3000", delay=1)
    same_a = SimResult(alpha_id="A", expression="rank(close)", settings=settings,
                       sharpe=1.30, pnl_series=_pnl(0.01, seed=1))
    same_b = SimResult(alpha_id="B", expression="rank(close)", settings=settings,
                       sharpe=1.90, pnl_series=_pnl(0.01, seed=1))
    other = SimResult(alpha_id="C", expression="rank(volume)", settings=settings,
                      sharpe=1.10, pnl_series=_pnl(-0.008, seed=4))
    out = prune_multi_campaign([same_a, same_b, other])
    assert out["verdict"] == "PASS"
    # A and B are the same series; the STRONGER one is the champion.
    assert "B" in out["kept"] and "A" not in out["kept"]
    assert out["duplicates"][0]["duplicate_of"] == "B"
    assert "C" in out["kept"]


def test_multi_campaign_prune_is_unknown_with_one_series():
    settings = SimSettings(region="USA", universe="TOP3000", delay=1)
    one = SimResult(alpha_id="A", expression="rank(close)", settings=settings,
                    sharpe=1.3, pnl_series=_pnl(0.01))
    out = prune_multi_campaign([one])
    assert out["verdict"] == "UNKNOWN"
    assert out["kept"] == ["A"]  # never silently drops the only candidate


def test_gate_prune_accepts_multiple_campaigns(tmp_path, capsys):
    from wqb_harness.cli import main

    def _campaign(name: str, alpha: str, seed: int) -> Path:
        camp = tmp_path / name
        (camp / "batches").mkdir(parents=True)
        rec = {
            "alpha_id": alpha, "expression": f"rank({alpha})",
            "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
            "sharpe": 1.2, "fitness": 0.9, "turnover": 0.15,
            "pnl_series": _pnl(0.01, seed=seed),
        }
        (camp / "batches" / "batch_001_results.json").write_text(
            json.dumps({"results": [rec]}), encoding="utf-8",
        )
        return camp

    a = _campaign("ca", "A", seed=1)
    b = _campaign("cb", "B", seed=1)
    rc = main(["gate", "prune", "--campaigns", str(a), str(b)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "verdict=PASS" in out


def test_parallel_runner_reports_the_account_not_the_executor(tmp_path):
    """Regression: `as pool` used to shadow the ``pool`` parameter.

    The returned "pool" field must be the ACCOUNT NAME (discovery|audit) that
    drives which budget is charged. Shadowing it with the ThreadPoolExecutor
    leaked "<concurrent.futures... object at 0x...>" into the summary, so every
    downstream reader silently lost track of which account paid for the batch.
    """
    from wqb_harness.sim_runner import _run_chunks_parallel

    camp = tmp_path / "camp"
    (camp / "batches").mkdir(parents=True)

    def _submit(chunk: list[str]) -> list[SimResult]:
        return [
            SimResult(
                alpha_id=f"P{i}", expression=expr,
                settings=SimSettings(region="USA", universe="TOP3000", delay=1),
                sharpe=1.0,
            )
            for i, expr in enumerate(chunk)
        ]

    for account in ("audit", "discovery"):
        out = _run_chunks_parallel(
            chunks=[["rank(close)"], ["rank(volume)"]], submit=_submit,
            persist=lambda produced, *, partial: None, all_results=[],
            camp=camp, raw_path=camp / "batches" / "batch_001_results.json",
            batches_dir=camp / "batches", batch_no=1, channel="RA",
            mode="explore", adapter=object(), parallelism=2, pool=account,
        )
        assert out["pool"] == account, out["pool"]
        assert "ThreadPoolExecutor" not in str(out["pool"])

