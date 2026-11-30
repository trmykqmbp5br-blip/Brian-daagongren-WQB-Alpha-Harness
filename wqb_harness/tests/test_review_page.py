"""T12 human review page API tests (offline)."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.web.server import HarnessAppContext, create_server


def _post(url: str, payload: dict, token: str) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "X-Harness-Token": token}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _get(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={"X-Harness-Token": token})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def test_review_flow(tmp_path: Path) -> None:
    cfg = load_settings()
    db = tmp_path / "wqb_dry_run_state.db"
    st = StorageManager(db_path=db, config=cfg)
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    for aid in ["R1", "R2"]:
        st.record_sim_result(
            SimResult(alpha_id=aid, expression="rank(" + aid + ")", settings=settings, sharpe=1.5),
            dataset_id="d",
        )
        st.update_alpha_audit_result(alpha_id=aid, status="PENDING_REVIEW")
    kb = tmp_path / "kb"
    (kb / "memory").mkdir(parents=True)
    ctx = HarnessAppContext(data_dir=tmp_path, kb_dir=kb, tasks_dir=tmp_path / "tasks", reports_dir=tmp_path / "reports", config=cfg)
    server = create_server("127.0.0.1", 0, ctx=ctx)
    base = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        data = _get(base + "/api/review/list?region=USA&dry_run=true", ctx.token)
        assert data["count"] == 2
        st_rej, resp = _post(base + "/api/review/decide", {
            "items": [{"alpha_id": "R1", "decision": "APPROVED"}, {"alpha_id": "R2", "decision": "REJECTED_BY_USER", "reason": "too correlated"}],
            "dry_run": True,
        }, ctx.token)
        assert st_rej == 200
        assert all(x["ok"] for x in resp["results"])
        with st._connect() as conn:
            rows = {r["alpha_id"]: r["status"] for r in conn.execute("SELECT alpha_id, status FROM alphas_record")}
        assert rows["R1"] == "APPROVED" and rows["R2"] == "REJECTED_BY_USER"
        rej_file = kb / "memory" / "rejections" / (datetime.now().strftime("%Y-%m") + ".md")
        assert rej_file.exists() and "too correlated" in rej_file.read_text(encoding="utf-8")
    finally:
        server.shutdown()
        server.server_close()
