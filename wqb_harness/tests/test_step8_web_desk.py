# Step 8B acceptance: Web desk five-dimension health card + fail-closed decide.
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from wqb_harness.confirmation_desk import DIMENSIONS
from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.core.task_exchange import write_signed_audit
from wqb_harness.skeptic_gate import pack_skeptic, save_verdict, validate_verdict
from wqb_harness.web.server import HarnessAppContext, create_server


def _green_campaign(root: Path, alpha_id: str = "A1") -> Path:
    """Create a campaign under campaigns/ whose five dimensions are all PASS."""
    camp = root / "campaigns" / f"c_{alpha_id}"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tfailure_reason\tprod_corr\tlocal_sc\tend_gate\n"
        f"{alpha_id}\tPASS\t\t0.42\t0.30\tPASS\n",
        encoding="utf-8",
    )
    base = {"alpha_id": alpha_id, "verdict": "PASS", "max_corr": 0.30,
            "prod_corr": 0.30, "missing_count": 0}
    for name in (f"screen_{alpha_id}.json", f"end-gate_{alpha_id}.json",
                 f"selfcorr_{alpha_id}.json", f"prodcorr_{alpha_id}.json",
                 f"robust_{alpha_id}.json"):
        write_signed_audit(audits / name, dict(base))
    pack = pack_skeptic(alpha_id, campaign_dir=camp,
                        checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
                        pnl_verdict={"yearly_stats": [{"year": 2024, "pnl": 1.0}]},
                        self_corr=0.30, prod_corr=0.42, margin_bps=20.0)
    raw = {"pack_sha256": pack["pack_sha256"], "verdict": "PROCEED", "risks": ["r1", "r2"]}
    v = validate_verdict(raw, pack=pack)
    v["pack_sha256"] = pack["pack_sha256"]
    save_verdict(alpha_id, v, campaign_dir=camp)
    return camp


def _post(url: str, payload: dict, token: str) -> tuple[int, dict]:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Harness-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _get(url: str, token: str) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers={"X-Harness-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _serve(tmp_path: Path):
    kb = tmp_path / "kb"
    (kb / "memory").mkdir(parents=True)
    ctx = HarnessAppContext(
        data_dir=tmp_path / "data", kb_dir=kb,
        tasks_dir=tmp_path / "tasks", reports_dir=tmp_path / "reports",
        campaigns_root=tmp_path / "campaigns",
    )
    server = create_server("127.0.0.1", 0, ctx=ctx)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, ctx


def test_review_card_endpoint_and_path_traversal(tmp_path):
    green = _green_campaign(tmp_path)
    server, ctx = _serve(tmp_path)
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        st, card = _get(
            base + "/api/review/card?alpha_id=A1&campaign=" + str(green), ctx.token
        )
        assert st == 200 and card["submit_enabled"] is True
        assert set(card["dimensions"]) == set(DIMENSIONS)
        # path traversal / outside campaigns root -> 400
        st, err = _get(
            base + "/api/review/card?alpha_id=A1&campaign=" + str(tmp_path / "outside"),
            ctx.token,
        )
        assert st == 400 and "error" in err
    finally:
        server.shutdown()
        server.server_close()


def test_review_decide_fail_closed_missing_skeptic(tmp_path):
    camp = tmp_path / "campaigns" / "c_bad"
    audits = camp / "audits"
    audits.mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tprod_corr\tlocal_sc\tend_gate\n"
        "BAD\tPASS\t0.42\t0.30\tPASS\n", encoding="utf-8",
    )
    (audits / "robust_BAD.json").write_text(
        json.dumps({"verdict": "PASS", "missing_count": 0}), encoding="utf-8"
    )
    server, ctx = _serve(tmp_path)
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        st, err = _post(base + "/api/review/decide", {
            "items": [{"alpha_id": "BAD", "decision": "APPROVED", "campaign_dir": str(camp)}],
            "dry_run": True,
        }, ctx.token)
        assert st == 400
        assert err.get("dimensions", {}).get("skeptic", {}).get("status") == "UNKNOWN"
    finally:
        server.shutdown()
        server.server_close()


def test_review_list_carries_campaign_dir_for_decide(tmp_path):
    """List items must expose a validated campaign_dir so approve isn't 400'd."""
    from wqb_harness.core.config import load_settings
    from wqb_harness.core.models import SimResult, SimSettings
    from wqb_harness.core.storage import StorageManager

    green = _green_campaign(tmp_path, "A1")
    db = tmp_path / "data" / "wqb_dry_run_state.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    st = StorageManager(db_path=db, config=load_settings())
    settings = SimSettings(region="USA", universe="TOP3000")
    st.record_sim_result(
        SimResult(alpha_id="A1", expression="rank(close)", settings=settings),
        dataset_id="d",
    )
    st.update_alpha_audit_result(alpha_id="A1", status="PENDING_REVIEW")
    kb = tmp_path / "kb_memory"
    kb.mkdir()
    ctx = HarnessAppContext(
        data_dir=tmp_path / "data", kb_dir=kb,
        tasks_dir=tmp_path / "tasks", reports_dir=tmp_path / "reports",
        campaigns_root=tmp_path / "campaigns",
    )
    server = create_server("127.0.0.1", 0, ctx=ctx)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        st_code, data = _get(base + "/api/review/list?region=USA&dry_run=true", ctx.token)
        assert st_code == 200
        item = next((i for i in data["items"] if i["alpha_id"] == "A1"), None)
        assert item is not None
        assert item["campaign_dir"] == str(green.resolve())
        assert item["submit_enabled"] is True
    finally:
        server.shutdown()
        server.server_close()


def test_review_decide_all_green_passes(tmp_path):
    green = _green_campaign(tmp_path, "A1")
    server, ctx = _serve(tmp_path)
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        st, resp = _post(base + "/api/review/decide", {
            "items": [{"alpha_id": "A1", "decision": "APPROVED", "campaign_dir": str(green)}],
            "dry_run": True,
        }, ctx.token)
        assert st == 200 and resp["results"][0]["ok"] is True
    finally:
        server.shutdown()
        server.server_close()
