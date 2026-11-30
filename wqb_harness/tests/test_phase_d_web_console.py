"""End-to-end unit tests for Phase D: Local Dark-Theme Web Console Server & REST APIs."""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.web.server import HarnessAppContext, create_server


def _http_get(url: str) -> tuple[int, str, dict[str, str]]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, resp.read().decode("utf-8"), dict(resp.headers)


def _http_post(url: str, payload: dict, host_header: str | None = None) -> tuple[int, dict]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if host_header:
        headers["Host"] = host_header
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_web_console_serves_ui_overview_kb_editor_and_zero_key_job_flow(tmp_path: Path) -> None:
    # Seed isolated workspace directories while copying decision_trees for KB test
    kb_dir = tmp_path / "kb"
    (kb_dir / "decision_trees").mkdir(parents=True)
    for src in (PACKAGE_ROOT / "kb" / "decision_trees").glob("*.md"):
        (kb_dir / "decision_trees" / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    ctx = HarnessAppContext(
        data_dir=tmp_path / "data",
        kb_dir=kb_dir,
        tasks_dir=tmp_path / "tasks",
        reports_dir=tmp_path / "reports",
    )
    server = create_server("127.0.0.1", 0, ctx=ctx)
    port = server.server_port
    base_url = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        # 1. Serve dark-theme HTML UI & health check
        st_html, html_body, _ = _http_get(f"{base_url}/")
        assert st_html == 200
        assert "WQB Alpha Harness 工作台" in html_body
        assert "STAGE 01" in html_body and "STAGE 02" in html_body and "STAGE 03" in html_body

        # 2. Loopback security: reject spoofed external Host header on POST
        st_forbid, err_body = _http_post(f"{base_url}/api/radar", {"dry_run": True}, host_header="evil.example.com")
        assert st_forbid == 403
        assert "Loopback" in err_body["error"]

        # 3. Overview & KB Decision Tree live read/edit
        _, ov_raw, _ = _http_get(f"{base_url}/api/overview?region=USA&dataset=fundamental6&dry_run=true")
        ov = json.loads(ov_raw)
        assert ov["region"] == "USA"
        assert ov["kb_stats"]["decision_tree_prescriptions"] >= 12

        _, docs_raw, _ = _http_get(f"{base_url}/api/kb/docs")
        docs = json.loads(docs_raw)["docs"]
        assert any(d["rel_path"] == "decision_trees/MASTER_DECISION_TREE.md" for d in docs)

        _, dt_raw, _ = _http_get(f"{base_url}/api/kb/doc?path=decision_trees/MASTER_DECISION_TREE.md")
        dt_content = json.loads(dt_raw)["content"]
        st_save, _ = _http_post(
            f"{base_url}/api/kb/doc",
            {"path": "decision_trees/MASTER_DECISION_TREE.md", "content": dt_content + "\n<!-- web-edited -->\n"},
        )
        assert st_save == 200

        # 4. Run dry-run prepare-seeds job & submit zero-Key result through Web API
        st_job, job_resp = _http_post(
            f"{base_url}/api/jobs/run",
            {
                "command": "prepare-seeds",
                "region": "USA",
                "delay": 1,
                "universe": "TOP3000",
                "dataset": "fundamental6",
                "max_field_batches": 1,
                "dry_run": True,
            },
        )
        assert st_job == 200

        # Wait briefly for background CLI job to finish
        for _ in range(30):
            _, ov2_raw, _ = _http_get(f"{base_url}/api/overview?region=USA&dataset=fundamental6&dry_run=true")
            ov2 = json.loads(ov2_raw)
            if ov2["pending_tasks"]:
                break
            time.sleep(0.1)
        assert len(ov2["pending_tasks"]) == 1
        fname = ov2["pending_tasks"][0]["filename"]

        st_sub, _ = _http_post(
            f"{base_url}/api/tasks/submit",
            {
                "filename": fname,
                "dry_run": True,
                "result_json": json.dumps(
                    {
                        "signals": [
                            {
                                "expression": "fund_ebitda / fund_assets",
                                "hypothesis": "Return on assets",
                                "economic_mechanism": "Operating efficiency",
                                "fields": ["fund_ebitda", "fund_assets"],
                            }
                        ]
                    }
                ),
            },
        )
        assert st_sub == 200

        for _ in range(30):
            _, ov3_raw, _ = _http_get(f"{base_url}/api/overview?region=USA&dataset=fundamental6&dry_run=true")
            ov3 = json.loads(ov3_raw)
            if ov3["counts"]["pending_seeds"] >= 1:
                break
            time.sleep(0.1)
        assert ov3["counts"]["pending_seeds"] == 1

        # 5. Test single delete and clear_all on pending mailbox tasks
        (tmp_path / "tasks" / "seed_task_dummy1.json").write_text("{}", encoding="utf-8")
        (tmp_path / "tasks" / "seed_task_dummy2.json").write_text("{}", encoding="utf-8")
        st_del1, del1 = _http_post(f"{base_url}/api/tasks/delete", {"filename": "seed_task_dummy1.json"})
        assert st_del1 == 200 and del1["deleted"] == ["seed_task_dummy1.json"]
        assert not (tmp_path / "tasks" / "seed_task_dummy1.json").exists()

        st_clr, clr = _http_post(f"{base_url}/api/tasks/delete", {"clear_all": True})
        assert st_clr == 200 and "seed_task_dummy2.json" in clr["deleted"]
    finally:
        server.shutdown()
        server.server_close()
