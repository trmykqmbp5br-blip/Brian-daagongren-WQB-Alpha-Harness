"""Regressions for the bugs introduced by the recent batch of changes.

Each test pins one specific failure mode that the audit found in the new code.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.sim_slot_semaphore import SimSlotSemaphore
from wqb_harness.core.storage import StorageManager

CFG = load_settings()


# ---------------------------------------------------------------------------
# Bug 1: a slot timeout must return the quota it already reserved
# ---------------------------------------------------------------------------
def test_slot_timeout_releases_reserved_quota(tmp_path: Path, monkeypatch: Any) -> None:
    from wqb_harness.pipelines import wave_executor as we

    st = StorageManager(db_path=tmp_path / "q.db", config=CFG)
    # The FULL gate validates fields against datafields_cache, so the fixtures must exist
    # or the batch is rejected long before it reaches the semaphore.
    with st._connect() as conn:
        for i in range(1, 9):
            conn.execute(
                "INSERT OR IGNORE INTO datafields_cache (region,delay,universe,"
                "instrument_type,dataset_id,field_id,field_type,description,updated_at) "
                "VALUES ('DEU',1,'TOP500','EQUITY','ds1',?,'MATRIX','f',datetime('now'))",
                (f"f{i}",),
            )

    released: list[int] = []

    class _Quota:
        def try_reserve(self, n: int = 2, *, kind: str = "wave") -> bool:
            return True

        def commit(self, n: int = 2) -> None:
            pytest.fail("must not commit after a slot timeout")

        def release(self, n: int = 2) -> None:
            released.append(int(n))

    class _Adapter:
        def submit_multi_simulation(self, *a: Any, **kw: Any):
            pytest.fail("must not submit without a slot")

    class _Sem:
        max_slots = 2

        def acquire(self, **kw: Any):
            return None          # force the timeout path

        def release(self, token: Any) -> None:
            pass

        def _live_tokens(self):
            return [1, 2]

    monkeypatch.setattr(we, "make_storage_and_adapter", lambda *a, **kw: (st, _Adapter()))
    monkeypatch.setattr(we, "QuotaGuard", lambda *a, **kw: _Quota())
    monkeypatch.setattr(we, "SimSlotSemaphore", lambda *a, **kw: _Sem())

    batches = [{
        "dataset_id": "ds1",
        "settings": {"region": "DEU", "universe": "TOP500", "delay": 1,
                     "neutralization": "INDUSTRY", "decay": 6, "truncation": 0.03,
                     "simulation_mode": "FULL"},
        # Must survive the FULL gate (Lesson 61 is hard there), otherwise the batch is
        # rejected before it ever reaches the semaphore and this test proves nothing.
        "expressions": [
            "add(rank(divide(ts_backfill(f1,63), ts_backfill(f2,63))), "
            "rank(divide(ts_backfill(f3,63), ts_backfill(f4,63))))",
            "add(rank(ts_delta(ts_backfill(f5,63), 20)), "
            "add(rank(ts_mean(ts_backfill(f6,63), 10)), "
            "add(rank(ts_std_dev(ts_backfill(f7,63), 20)), "
            "rank(ts_zscore(ts_backfill(f8,63), 60)))))",
        ],
        "slot_type": "PURE_ATOM",
    }]
    res = we.run_wave_batches(batches, dry_run=False, db_path=tmp_path / "q.db", config=CFG)
    assert res["slot_timeouts"] == 1
    assert released == [2], "the reserved batch must be returned on timeout"
    assert res["sims"] == 0


# ---------------------------------------------------------------------------
# Bug 2: promoters must never mix PPA and non-PPA routes in one batch
# ---------------------------------------------------------------------------
def test_promoter_buckets_by_slot_type(tmp_path: Path) -> None:
    from wqb_harness.pipelines.quick_promoter import promote_quick_candidates

    st = StorageManager(db_path=tmp_path / "p.db", config=CFG)
    with st._connect() as conn:
        for fid in ("f1", "a", "b", "c", "d"):
            conn.execute(
                "INSERT OR IGNORE INTO datafields_cache (region,delay,universe,"
                "instrument_type,dataset_id,field_id,field_type,description,updated_at) "
                "VALUES ('DEU',1,'TOP500','EQUITY','ds1',?,'MATRIX','f',datetime('now'))",
                (fid,),
            )
    settings = (
        "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
        "region, delay, universe, neutralization, decay, truncation, dataset_id, sharpe, "
        "fitness, margin, status, created_at, fail_ra_count, portfolio_score, prod_corr, prod_corr_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
    )
    # PPA-route: few fields, few ops. Non-PPA: 4 fields so it clears Lesson 61.
    rows = []
    for i in range(3):
        rows.append((f"ppa{i}", f"P{i}", "rank(ts_backfill(f1, 63))", "rank(ts_backfill(f1, 63))"))
    for i in range(3):
        e = ("add(rank(divide(ts_backfill(a,63), ts_backfill(b,63))), "
             "rank(divide(ts_backfill(c,63), ts_backfill(d,63))))")
        rows.append((f"atom{i}", f"A{i}", e, e))
    with st._connect() as conn:
        for md5, aid, expr, canon in rows:
            conn.execute(
                settings,
                (md5, aid, expr, canon, "DEU", 1, "TOP500", "INDUSTRY", 6, 0.03,
                 f"ds_{aid}", 2.0, 1.8, 30.0, "QUICK_CANDIDATE",
                 "2026-12-03 04:00:00", 0, 0.9, 0.3,
                 "2026-12-03T04:00:00+00:00"),
            )

    res = promote_quick_candidates(
        st, region="DEU", delay=1, allow_ppa=True, max_batches=20, cfg=CFG,
    )
    assert res["batches"], "expected promoted batches"
    for batch in res["batches"]:
        # every expression in a batch must share the batch route, otherwise the FULL
        # gate rejects one of them and drops the whole batch
        from wqb_harness.core.op_compressor import measure_expression_complexity

        delayed = int(batch["settings"]["delay"])
        forced = [
            measure_expression_complexity(e, delay=delayed).ppa_forced_route
            for e in batch["expressions"]
        ]
        assert len(set(forced)) == 1, f"mixed routes in one batch: {batch['expressions']}"
        assert (str(batch["slot_type"]) == "PPA") == forced[0]


# ---------------------------------------------------------------------------
# Bug 3: abandon must complete the envelope instead of deadlocking it
# ---------------------------------------------------------------------------
def test_abandon_returns_empty_result_and_archives(tmp_path: Path) -> None:
    src = Path("wqb_harness/pipelines/hypothesis_compiler.py").read_text(encoding="utf-8")
    # The abandon branch must return, not raise: raising leaves the pending envelope
    # un-ingested and next-action wedges on WAITING_FOR_AI forever.
    start = src.index('if parsed.dataset_verdict == "abandon":')
    block = src[start:start + 2200]
    assert "return {" in block
    assert "archive_task_pair" in block
    assert "TaskResultValidationError" not in block.split("return {")[0]


def test_effective_ds_is_not_a_phantom() -> None:
    """`effective_ds` was computed and never read; the write used ctx downstream."""
    src = Path("wqb_harness/pipelines/hypothesis_compiler.py").read_text(encoding="utf-8")
    assert "effective_ds" not in src


# ---------------------------------------------------------------------------
# Bug 4: the heartbeat must never recreate a released token
# ---------------------------------------------------------------------------
def test_heartbeat_does_not_recreate_released_token(tmp_path: Path) -> None:
    sem = SimSlotSemaphore(
        max_slots=1, token_dir=tmp_path / "s", heartbeat_s=0.02, stale_after_s=1.0,
    )
    for _ in range(20):
        token = sem.acquire(timeout_s=2)
        assert token is not None
        time.sleep(0.03)          # let at least one beat fire
        sem.release(token)
        time.sleep(0.05)          # a racing beat would recreate the file here
        assert not Path(token).exists(), "released token was resurrected by the heartbeat"
        assert sem._live_tokens() == []


def test_heartbeat_keeps_slot_fresh_via_mtime(tmp_path: Path) -> None:
    """os.utime refreshes mtime only, so freshness must read max(json ts, mtime)."""
    sem = SimSlotSemaphore(
        max_slots=1, token_dir=tmp_path / "s", heartbeat_s=0.02, stale_after_s=0.1,
    )
    token = sem.acquire(timeout_s=2)
    assert token is not None
    time.sleep(0.4)               # far beyond stale_after_s
    pid, ts = sem._read_owner(Path(token))
    assert time.time() - ts < 0.1, "heartbeat did not refresh freshness"
    assert sem.reap_stale() == 0, "a live heartbeat was reaped as stale"
    sem.release(token)


# ---------------------------------------------------------------------------
# Minor: prompts must not contradict each other
# ---------------------------------------------------------------------------
def test_station1_system_prompt_drops_lesson61() -> None:
    src = Path("wqb_harness/pipelines/auto_task_runner.py").read_text(encoding="utf-8")
    start = src.index('if task_type == "hypothesis_spec":')
    block = src[start:start + 600]
    assert "obey Lesson 61" not in block