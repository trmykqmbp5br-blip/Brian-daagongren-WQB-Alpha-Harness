"""Upload the local KB export volumes to the official Gemini Notebook API.

Never commits or logs credentials. The credential file is read at runtime only.

Usage (from workspace root):
  .venv/Scripts/python.exe scripts/notebooklm_upload.py <credential_json_path> --notebook-name "alpha知识库"

Credential JSON (create locally, DO NOT commit):
  {"access_token": "ya29...", "project_id": "your-gcp-project-id"}
Uppercase keys ACCESS_TOKEN / PROJECT_ID are also accepted.
Token expires in ~1 hour; regenerate if the upload returns 401.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

API_ROOT = "https://notebook.googleapis.com/v1"
EXPORT_DIR = Path("notebooklm_export")
MAX_INLINE_BYTES = 1_000_000
POLL_TIMEOUT_S = 600
SOURCE_DELAY_S = 3


def load_credentials(path: Path) -> tuple[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    token = str(data.get("access_token") or data.get("ACCESS_TOKEN") or "").strip()
    project = str(data.get("project_id") or data.get("PROJECT_ID") or "").strip()
    if not token or not project:
        raise ValueError("credential JSON needs access_token and project_id")
    return token, project


def make_session(token: str, project: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Authorization": f"Bearer {token}",
        "x-goog-user-project": project,
        "Content-Type": "application/json",
    })
    return s


def check(resp: requests.Response, what: str) -> dict:
    if resp.status_code == 401:
        raise RuntimeError("401 Unauthorized - access token expired; mint a new one with gcloud")
    if resp.status_code == 403:
        raise RuntimeError("403 Forbidden - check API enablement, notebook scope, personal (non-Workspace) account")
    if not resp.ok:
        raise RuntimeError(f"{what} failed: HTTP {resp.status_code} {resp.text[:400]}")
    return resp.json()


def create_notebook(s: requests.Session, title: str) -> str:
    data = check(s.post(f"{API_ROOT}/notebooks", json={"display_name": title}), "create notebook")
    return str(data["name"])


def add_text_source(s: requests.Session, notebook: str, display: str, content: str) -> str:
    payload = {
        "display_name": display,
        "mime_type": "text/markdown",
        "text_content": {"content": content},
    }
    data = check(s.post(f"{API_ROOT}/{notebook}/sources", json=payload), f"add source {display}")
    return str(data["name"])


def wait_source(s: requests.Session, source: str) -> str:
    deadline = time.time() + POLL_TIMEOUT_S
    while time.time() < deadline:
        data = check(s.get(f"{API_ROOT}/{source}"), f"get source {source}")
        state = str(data.get("state", ""))
        if state == "ACTIVE":
            return state
        if state == "FAILED":
            raise RuntimeError(f"source failed: {data.get('error')}")
        time.sleep(3)
    return "TIMEOUT"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("credential", type=Path, help="path to local credential JSON (never committed)")
    ap.add_argument("--notebook-name", default="alpha知识库")
    ap.add_argument("--export-dir", type=Path, default=EXPORT_DIR)
    args = ap.parse_args()

    token, project = load_credentials(args.credential)
    s = make_session(token, project)
    notebook = create_notebook(s, args.notebook_name)
    print(f"Created notebook: {notebook}")

    files = sorted(args.export_dir.glob("*.md"))
    if not files:
        print("No export files found; run the KB export first.", file=sys.stderr)
        return 2
    results = []
    for idx, f in enumerate(files, 1):
        raw = f.read_text(encoding="utf-8")
        nbytes = len(raw.encode("utf-8"))
        if nbytes > MAX_INLINE_BYTES:
            results.append({"file": f.name, "status": "SKIPPED_TOO_LARGE", "bytes": nbytes})
            print(f"[{idx}/{len(files)}] SKIP {f.name} ({nbytes} bytes > 1MB)")
            continue
        src = add_text_source(s, notebook, f.stem, raw)
        state = wait_source(s, src)
        results.append({"file": f.name, "source": src, "status": state, "bytes": nbytes})
        print(f"[{idx}/{len(files)}] {f.name}: {state}")
        if idx < len(files):
            time.sleep(SOURCE_DELAY_S)

    out = args.export_dir / "upload_result.json"
    out.write_text(json.dumps({"notebook": notebook, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = sum(1 for r in results if r["status"] == "ACTIVE")
    print(f"Done: {ok}/{len(files)} sources ACTIVE. Details: {out}")
    return 0 if ok == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main())
