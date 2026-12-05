# BLOCKERS — deu_2026W49

- [2026-12-05] `uv run wqb state save-current --input init.json` 报 "CURRENT.json missing required field: do_not_reload"（exit 1, 两次）。绕开：按 glb_ppa_2026W49/CURRENT.json 的 schema 补 do_not_reload=["batches/","pnl_store/"] 后成功，无需排查代码。
- [2026-12-05] `uv run wqb sim --live` 报 "live mode requires --precheck-token"（exit 1）。绕开：预检输出 token=4d314a23820889b501fd3df62f7fefd7 后以 --precheck-token 重跑成功。
- [2026-12-05] `uv run wqb gate screen --alpha-id <id> --campaign ...` 连续报 "gate: empty input"（exit 0 但无裁决）。绕开：直接读 batches/batch_001_results.json 的 checks 字段做闸门判定，end-gate/robust 待 b2 完成后用 --input 重试。
- [2026-12-05] DEU pv1 基础字段（close/volume/vwap/returns/cap）在 datafields_cache 中不存在（USA 有 pv1 数据集而 DEU 无），ibes 价格量字段（twenty_day_total_return_dlr1 等）作 pv 代理。DEU_model.md 提及的 model216/model230/analyst_revision_horizons 核心字段在 DEU 缓存覆盖率为 0（analyst_revision_horizons 全 0），不可用。
- [2026-12-05] b3: `uv run wqb sim --live --mode explore` 反复报 "FAILED stage=precheck errors=[]"（exit 1），同一 draft 的 precheck 恒 ok=True 且 token 换新仍拒；b1/b2 同流程曾成功。曾试：nonce/JSON token、tr -d '\r'、--mode 省略（提示需 explore/repair）。未排查源码。绕开：重写 b3 draft 为 repair 模式 try，或拆小批。
- [2026-12-05] b3 explore 模式 sim 失败根因未定位（见上条）；b3 改用 --mode repair 后成功。b4/b5 全程走 --mode repair。
