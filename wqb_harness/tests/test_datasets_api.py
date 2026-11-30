"""Dataset dropdown API tests (offline)."""
from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.web.server import HarnessAppContext, create_server


def test_datasets_endpoint(tmp_path: Path) -> None:
    ctx = HarnessAppContext(data_dir=tmp_path, config=load_settings())
    server = create_server("127.0.0.1", 0, ctx=ctx)
    base = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(base + "/api/datasets", headers={"X-Harness-Token": ctx.token})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        ids = [x["id"] for x in data["items"]]
        assert "fundamental6" in ids
        assert len(ids) >= 4
    finally:
        server.shutdown()
        server.server_close()

