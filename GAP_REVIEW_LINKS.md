# WQB Alpha Harness — 五大缺口改造 · Git 审核索引

> 提交：[ced11a4](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/commit/ced11a4eac0291e2c177d4f7ff063faf50c60ff7) — `feat(gaps): close five architecture gaps across P0-P2 waves`
> 分支：`master`（`4c3396d..ced11a4` 已推送） · 改动：20 文件，+1291 / -98 · 测试：531 passed
> 说明：下列链接均固定到该提交 SHA，审核时看到的即本次落地版本。

## 一、缺口一 · 架构净身（P0）

| 文件 | 说明 |
| :--- | :--- |
| [state_gov.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/state_gov.py) | 递归扫描 `AGENTS.md` + `SKILL.md`；野生治理文件判 FAIL |
| [core/gates.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/core/gates.py) | 新增唯一权威 `evaluate_channel_checks` 通道判定 |
| [quality_gate.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/quality_gate.py) | 删除重复通道判定，改为调用 core；新增末端健康闸 |
| [REFACTOR_BLUEPRINT.md](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/REFACTOR_BLUEPRINT.md) | 定版分层契约与单一提交入口蓝图 |
| [.gitignore](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/.gitignore) | 排除 `wqb_v2/`、`notebooklm/`、`*.zip` 等本地产物 |

## 二、缺口三 · 前置物理闸门（P0）

| 文件 | 说明 |
| :--- | :--- |
| [core/precheck_token.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/core/precheck_token.py) | 新增：HMAC 一次性 `precheck_ok` 令牌签发/验签/消费 |
| [ast_sandbox.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/ast_sandbox.py) | 双层指纹库（MD5 + 骨架哈希）、`--mode`、5+3 配额、ATOM 污染拦截 |
| [cli.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/cli.py) | `precheck --mode`、签发令牌；`sim --precheck-token` 验签 |
| [config/settings.yaml](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/config/settings.yaml) | 新增闸门阈值（PPA 上限、配额、ATOM 黑名单等） |

## 三、缺口四 · ProdCorr 漏斗与提交闭环（P1）

| 文件 | 说明 |
| :--- | :--- |
| [core/corr_policy.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/core/corr_policy.py) | 三角不等式 PC 下限 `lower_bound_prod_corr` / 预剪枝判定 |
| [core/local_corr.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/core/local_corr.py) | 同批 `|corr|>=0.90` 聚类代表筛选 |
| [core/wqb_adapter.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/core/wqb_adapter.py) | `ProdCorrLock` 慢响应熔断（>2.5× 中位数且 >8s → 300s） |
| [quality_gate.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/quality_gate.py) | 末端 1.4 Sharpe / 60 天停更健康闸 |
| [pipelines/verify_active.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/pipelines/verify_active.py) | 提交回读 `stage == "OS"` 确权 |
| [pipelines/alpha_submitter.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/pipelines/alpha_submitter.py) | ATOM+PPA 优先排序 + 纯 PPA≥10 红牌 |

## 四、缺口二 · 混合检索与知识飞轮（P2）

| 文件 | 说明 |
| :--- | :--- |
| [core/kb_store.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/core/kb_store.py) | 4 列 TSV 摘要方法 + 知识文档切片读取（≤120 行） |
| [cli.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/cli.py) | `kb search` 四列输出、新增 `kb get --lines` |
| [state_gov.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/state_gov.py) | `state check-kb`（4KB 硬锁）、`state kb-append`（拒 `TECH_FAIL`/命中数计分） |

## 五、缺口五 · 逃生阀与外环（P1）

| 文件 | 说明 |
| :--- | :--- |
| [state_gov.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/state_gov.py) | `CURRENT.json` 逃生计数器 + `state resume-check` |
| [daemon_scheduler.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/daemon_scheduler.py) | `classifications[].id` 精确分类、OS 缺口感知、续跑规划器 |
| [cli.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/cli.py) | `daemon --os-gap-json` / `--resume-after-abnormal` |
| [config/settings.yaml](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/config/settings.yaml) | 逃生阀计数阈值、续跑冷却/日上限 |

## 六、测试与验收

| 文件 | 说明 |
| :--- | :--- |
| [tests/test_ast_sandbox.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/tests/test_ast_sandbox.py) | 令牌、配额、骨架层、ATOM 污染用例 |
| [tests/test_source_closed_loop.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/tests/test_source_closed_loop.py) | 野生 SKILL 扫描、提交红线、KB 硬锁用例 |
| [tests/test_gap4_funnel.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/tests/test_gap4_funnel.py) | 三角下限、聚类、阶段回读、PPA 排序用例 |
| [tests/test_gap5_escape.py](https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/blob/ced11a4eac0291e2c177d4f7ff063faf50c60ff7/wqb_harness/tests/test_gap5_escape.py) | 逃生计数、OS 缺口分类、续跑规划用例 |

## 七、审核命令速查

```bash
# 在线查看本次提交（GitHub）
# https://github.com/trmykqmbp5br-blip/Brian-daagongren-WQB-Alpha-Harness/commit/ced11a4eac0291e2c177d4f7ff063faf50c60ff7

# 本地复验
uv run pytest -q
uv run wqb state check-constitution
uv run wqb state check-kb
```
