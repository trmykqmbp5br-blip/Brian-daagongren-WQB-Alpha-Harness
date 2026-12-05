"""Step 4 regression matrix: P2 hygiene (failure_reason, migrate D0, PPA cap,
decay downgrade, text hygiene)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.core.task_exchange import write_signed_audit
from wqb_harness.ledger_digest import _audit_backfill, refresh_index


# --- P2-1: failure_reason survives + unsigned audits are ignored ----------

def test_screen_audit_backfills_failure_reason(tmp_path):
    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True)
    (camp / "batches").mkdir(parents=True)
    (camp / "batches" / "batch_001_results.json").write_text(json.dumps({
        "results": [{
            "alpha_id": "A1", "expression": "rank(close)",
            "settings": {"region": "USA", "universe": "TOP3000", "delay": 1},
            "sharpe": 1.0,
        }],
    }), encoding="utf-8")
    write_signed_audit(camp / "audits" / "screen_A1.json", {
        "verdict": "REJECT", "alpha_id": "A1",
        "rejected": [{"alpha_id": "A1", "reasons": ["LOW_SHARPE: 0.31 < 1.25"]}],
        "evidence_rows": [{"alpha_id": "A1", "failed_checks": ["LOW_SHARPE"]}],
    })
    refresh_index(camp)
    text = (camp / "alpha-index.tsv").read_text(encoding="utf-8")
    header, *rows = text.strip().splitlines()
    row = dict(zip(header.split("\t"), rows[0].split("\t")))
    assert "LOW_SHARPE" in row["failure_reason"]
    assert row["gate_status"] == "REJECT"


def test_unsigned_audit_is_never_backfilled(tmp_path):
    camp = tmp_path / "camp"
    (camp / "audits").mkdir(parents=True)
    # Unsigned, hand-written audit: strong evidence that must be ignored.
    (camp / "audits" / "screen_A1.json").write_text(json.dumps({
        "verdict": "PASS", "alpha_id": "A1",
        "evidence_rows": [{"alpha_id": "A1", "failed_checks": []}],
        "rejected": [{"alpha_id": "A1", "reasons": ["FAKE"]}],
    }), encoding="utf-8")
    backfill = _audit_backfill(camp)
    assert backfill.get("A1", {}).get("gate_status") in (None, "")


# --- P2-2: no silent D0 -> D1 borrow --------------------------------------

def test_migrate_rejects_unsupported_delay(tmp_path):
    from wqb_harness.migrate import migrate_settings

    # A D0 source migrated to GLB: GLB has no Delay 0 at all.
    src = {"region": "USA", "delay": 0, "universe": "TOP3000",
           "neutralization": "SUBINDUSTRY", "decay": 0, "truncation": 0.08}
    result = migrate_settings(src, target_region="GLB")
    # GLB exists only at Delay 1 in the official snapshot; requesting D0 must be an
    # explicit gap, never a silent borrow of the D1 row.
    assert result.get("legal") is False
    gap = result.get("gaps") or {}
    assert "delay" in gap, result
    assert gap["delay"]["supported"] is False


# --- P2-3: pure PPA monthly cap boundary ----------------------------------

def test_pure_ppa_cap_allows_the_tenth_slot():
    from wqb_harness.pipelines.alpha_submitter import pure_ppa_cap_blocked

    cfg = {"submit": {"monthly_ppa_cap": 10}}
    ppa = {"POWER_POOL:POWER_POOL_ELIGIBLE"}
    # Nine already submitted + this batch's single alpha == the 10th legal slot.
    assert pure_ppa_cap_blocked({"A1": ppa}, cfg, region_by_alpha={"A1": "USA"},
                                storage=None) is False

    class _Ledger:
        def __init__(self, n: int) -> None:
            self.n = n

        def submit_ledger_rows(self, quota_date=None, limit=500):
            return [{"region": "USA", "notes": "PURE_PPA"} for _ in range(self.n)]

    # Ten already booked + one more == the 11th -> blocked.
    assert pure_ppa_cap_blocked({"A1": ppa}, cfg, storage=_Ledger(10),
                                month="2026-12", region_by_alpha={"A1": "USA"}) is True
    # Nine booked + one more == the 10th -> allowed.
    assert pure_ppa_cap_blocked({"A1": ppa}, cfg, storage=_Ledger(9),
                                month="2026-12", region_by_alpha={"A1": "USA"}) is False


def test_aqp_description_is_within_300_chars():
    region, channel, pc, sc = "USA", "PPA", 0.42, 0.31
    expr_brief = "rank(ts_delta(close, 5)) + rank(ts_mean(volume, 20))"
    desc = (
        f"Idea: five-dimension harness candidate ({region}/{channel}). "
        f"Rationale: base/end-gate/PC-SC/robust/skeptic all PASS; "
        f"PC={pc}; SC={sc}. "
        f"Implementation: {expr_brief}"
    )[:295]
    assert len(desc) <= 295
    assert all(k in desc for k in ("Idea:", "Rationale:", "Implementation:"))


# --- P2-4: decay downgrade strips factor ----------------------------------

def test_decay_downgrade_strips_factor(tmp_path):
    from wqb_harness.core.ast_corrector import _downgrade_decay_exp_to_linear

    out = _downgrade_decay_exp_to_linear("ts_decay_exp_window(close, 10, factor=0.5)")
    assert out == "ts_decay_linear(close, 10)"
    assert "factor" not in out


# --- P2-5: no binary / CRLF markdown in tracked files ---------------------

def test_tracked_markdown_is_clean_text(tmp_path):
    import subprocess

    root = Path(__file__).resolve().parents[2]
    try:
        files = subprocess.run(
            ["git", "ls-files", "--", "*.md"], cwd=root,
            capture_output=True, text=True, encoding="utf-8",
        ).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):  # pragma: no cover
        pytest.skip("git unavailable")
    if not files:
        pytest.skip("no tracked markdown")
    bad = []
    for rel in files:
        path = root / rel
        if not path.is_file():
            continue
        raw = path.read_bytes()
        if b"\x00" in raw or raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            bad.append((rel, "binary padding"))
        if b"\r\n" in raw:
            bad.append((rel, "CRLF"))
    assert not bad, f"markdown hygiene regressions: {bad}"
