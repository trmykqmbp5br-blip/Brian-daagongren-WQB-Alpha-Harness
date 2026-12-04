"""Post-submission ACTIVE verification (read-only platform GET + local status sync).

Forum guidance (kb/memory/forum_insights/forum_42621709269527_brain-tips.md):
  "Getting a 201 Created response when submitting doesn't mean your alpha is live.
   You must verify status changes to ACTIVE... check the is.checks array for SELF_CORRELATION."

This module ONLY calls the read-only GET /alphas/{id}. It never submits, never blue-marks,
never mutates the platform. Local DB status is updated to mirror the observed platform state.
"""
from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass, field, asdict
from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.brain_api import get_simulation_result_json
from wqb_harness.core.storage import StorageManager

logger = logging.getLogger("wqb_harness.verify_active")


@dataclass
class VerifyResult:
    alpha_id: str
    platform_status: str = "UNKNOWN"
    stage: str = "UNKNOWN"           # Gap 4: must read back stage == "OS"
    is_active: bool = False
    self_corr_failed: bool = False
    failed_checks: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def verified(self) -> bool:
        return self.is_active and not self.self_corr_failed


def parse_alpha_detail(payload: dict[str, Any]) -> tuple[str, bool, list[str]]:
    """Extract (status, self_corr_failed, failed_checks) from GET /alphas/{id} JSON."""
    status = str(payload.get("status") or "UNKNOWN").upper()
    failed: list[str] = []
    self_corr_failed = False
    is_block = payload.get("is") if isinstance(payload.get("is"), dict) else {}
    checks = is_block.get("checks")
    if checks is None:
        checks = payload.get("checks")
    if isinstance(checks, list):
        for c in checks:
            if not isinstance(c, dict):
                continue
            name = str(c.get("name") or "")
            result = str(c.get("result") or c.get("status") or "").upper()
            if result in {"FAIL", "ERROR"} or (c.get("pass") is False):
                failed.append(name or "UNNAMED_CHECK")
                if "SELF_CORRELATION" in name.upper():
                    self_corr_failed = True
    return status, self_corr_failed, failed


def verify_alpha(adapter: Any, alpha_id: str) -> VerifyResult:
    """Read-only platform status check for one alpha."""
    r = VerifyResult(alpha_id=alpha_id)
    try:
        adapter._ensure_session()
        payload = get_simulation_result_json(adapter.http, alpha_id)
    except Exception as exc:
        r.notes.append("GET /alphas/%s failed: %s" % (alpha_id, exc))
        return r
    status, scf, failed = parse_alpha_detail(payload)
    r.platform_status = status
    raw_stage = payload.get("stage")
    r.stage = str(raw_stage or "UNKNOWN").upper()
    # Fail closed on an explicitly different stage; legacy payloads without the
    # field keep the historical ACTIVE-only behaviour (never a fabricated pass).
    stage_ok = raw_stage is None or r.stage == "OS"
    r.is_active = status == "ACTIVE" and stage_ok
    r.self_corr_failed = scf
    r.failed_checks = failed
    if not r.is_active:
        r.notes.append("status=%s stage=%s (expected ACTIVE/OS)" % (status, r.stage))
    if scf:
        r.notes.append("SELF_CORRELATION check FAILED — alpha may stay UNSUBMITTED")
    return r


def verify_and_sync(
    adapter: Any,
    storage: StorageManager,
    alpha_ids: list[str],
    *,
    write_back: bool = False,
) -> list[VerifyResult]:
    results = [verify_alpha(adapter, aid) for aid in alpha_ids]
    if write_back:
        for r in results:
            if r.is_active and not r.self_corr_failed:
                with storage._connect() as conn:
                    conn.execute(
                        "UPDATE alphas_record SET status='APPROVED', "
                        "review_json=COALESCE(review_json, ?) WHERE alpha_id=?",
                        (json.dumps({"verified_platform_status": "ACTIVE", "failed_checks": r.failed_checks}),
                         r.alpha_id),
                    )
    return results


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Verify alphas reached ACTIVE on platform (read-only GET)")
    p.add_argument("--alpha-ids", nargs="+", required=True, help="Alpha IDs to verify")
    p.add_argument("--db-path", default=None)
    p.add_argument("--config", default=None)
    p.add_argument("--write-back", action="store_true", help="Mirror ACTIVE status to local DB")
    p.add_argument("--dry-run", action="store_true", help="Offline: use local DB, no network")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    cfg = load_settings(args.config)
    from wqb_harness.pipelines.payout_common import resolve_db_path
    db = resolve_db_path(dry_run=args.dry_run, db_path=args.db_path)
    storage = StorageManager(db_path=db, config=cfg)

    if args.dry_run:
        results = []
        for aid in args.alpha_ids:
            with storage._connect() as conn:
                row = conn.execute("SELECT status FROM alphas_record WHERE alpha_id=?", (aid,)).fetchone()
            r = VerifyResult(alpha_id=aid)
            r.notes.append("dry-run: local status=%s (no platform GET)" % (row["status"] if row else "MISSING"))
            results.append(r)
    else:
        from wqb_harness.core.wqb_adapter import WQBAdapter
        adapter = WQBAdapter(config=cfg, storage=storage)
        results = verify_and_sync(adapter, storage, args.alpha_ids, write_back=args.write_back)

    print(json.dumps([asdict(r) | {"verified": r.verified} for r in results], ensure_ascii=False, indent=2))
    return 0 if all(r.verified for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
