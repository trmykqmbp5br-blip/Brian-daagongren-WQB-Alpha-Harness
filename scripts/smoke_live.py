"""T04 authorized live smoke test: exercises the full pipeline against WQ BRAIN.

NEVER run without explicit user authorization. Requires --i-understand-this-uses-quota.
Consumes 4 simulations + 1 ProdCorr query. Never marks any alpha BLUE.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wqb_harness.core.config import PACKAGE_ROOT, load_settings
from wqb_harness.core.local_corr import compute_portfolio_marginal_sharpe
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.core.models import SimSettings

logger = logging.getLogger(__name__)
EXPRESSIONS = [
    "rank(-ts_delta(close, 5))",
    "rank(-ts_delta(close, 10))",
    "rank(ts_mean(volume, 20) / volume)",
    "rank(-returns)",
]


def _scrub(value: Any) -> Any:
    """Recursively mask e-mails and sensitive keys in recorded payloads."""
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items() if str(k).lower() not in {"cookie", "set-cookie", "authorization"}}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if isinstance(value, str):
        return re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "***@***", value)
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--i-understand-this-uses-quota", action="store_true")
    args = parser.parse_args(argv)
    if not args.i_understand_this_uses_quota:
        print("Refusing to run: pass --i-understand-this-uses-quota")
        return 2

    cfg = load_settings()
    data_dir = PACKAGE_ROOT / "data"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fixture_dir = PACKAGE_ROOT / "tests" / "fixtures" / "live" / ts
    fixture_dir.mkdir(parents=True, exist_ok=True)
    report_dir = PACKAGE_ROOT / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    counter = {"n": 0}

    def recorder(entry: dict[str, Any]) -> None:
        counter["n"] += 1
        clean = _scrub(dict(entry))
        path = fixture_dir / (f"{counter['n']:03d}_{entry['method'].lower()}_record.json")
        path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")

    storage = StorageManager(db_path=data_dir / "wqb_state.db", config=cfg)
    adapter = WQBAdapter(config=cfg, data_dir=data_dir, storage=storage)
    adapter.http._recorder = recorder
    report: list[str] = ["# T04 冒烟实盘报告 " + ts, ""]

    def step(name: str, fn: Any) -> Any:
        started = time.monotonic()
        try:
            result = fn()
            report.append(f"- ✅ {name} ({time.monotonic() - started:.1f}s)")
            return result
        except Exception as exc:  # report and re-raise
            report.append(f"- ❌ {name}: {exc}")
            raise

    try:
        step("登录", adapter.authenticate)
        step("refresh_sim_options", adapter.refresh_sim_options)
        step("sync_os_alphas(USA)", lambda: adapter.sync_os_alphas("USA", storage))

        settings = SimSettings(
            region="USA", universe="TOP3000", delay=1,
            neutralization="SUBINDUSTRY", decay=0, truncation=0.08, max_trade="OFF",
        )
        results = step("Exact-4 回测", lambda: adapter.submit_multi_simulation(EXPRESSIONS, settings))
        checks_ok = all(
            r.alpha_id and r.sharpe is not None and r.checks and r.pnl_series and len(r.pnl_series) >= 500
            for r in results
        )
        report.append(f"- {'✅' if checks_ok else '❌'} 校验 4 条 alpha_id/sharpe/checks/PnL(>=500天)")

        best = max(results, key=lambda r: r.sharpe or -999)
        if best.alpha_id and best.pnl_series:
            os_pnls = storage.get_all_os_pnls() if hasattr(storage, "get_all_os_pnls") else {}
            try:
                res = compute_portfolio_marginal_sharpe(best.pnl_series, os_pnls)
                delta = res.get("delta_portfolio_sharpe")
                report.append(f"- ✅ 本地 ΔSharpe = {delta} (OS {res.get('os_count')} 条)")
            except Exception as exc:
                report.append(f"- ⚠️ ΔSharpe 计算跳过: {exc}")
            corr = step("check_prod_correlation", lambda: adapter.check_prod_correlation(best.alpha_id))
            report.append(f"- ✅ ProdCorr = {corr:.4f}")
        report.append("- ✅ 未标蓝（按设计）")
    except Exception as exc:
        report.append(f"## 失败: {exc}")
        (report_dir / f"smoke_live_{ts}.md").write_text("\n".join(report), encoding="utf-8")
        print("\n".join(report))
        return 1

    (report_dir / f"smoke_live_{ts}.md").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    return 0 if checks_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
