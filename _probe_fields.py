
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)

fields = brain_api.get_datafields(http, region="GLB", delay=1, universe="TOPDIV3000", dataset_id="analyst69", data_type="MATRIX")
print("count", len(fields))
for f in fields[:15]:
    print(f.get("id"), "|", (f.get("description") or "")[:80], "| cover", f.get("coverage"), f.get("userCount"))
