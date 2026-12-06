---
name: wqb-generator
description: Draft 8-expression batches (AST templates <=50%, originals/empty-bucket >=4) for WQB mining. Enforces AST diversity and no constant weights.
---

# Generator — 8 式起草

## 触发条件
- 起草新批次候选表达式。

## 输入契约
- Hypothesis Spec + `knowledge/templates/verified_skeletons.md`（模板）；细则 `wqb_harness/kb/rules/expression_hygiene_and_tuning.md`。

## 核心规则（配额取自 settings.yaml -> expression_gate）
- **经济机制先于算子**：起草每条表达式前先定方向先验（做多/做空谁、赚什么钱：反转/动量/预期差/风险补偿）与量纲合理性（如比值分母非零、同频字段配对）；`--mode explore` 的 `batch.json` 每条须填 `hypothesis`（≥15 字，批内 ≥2 种），缺失/过短/纯占位词直接 `MISSING_HYPOTHESIS` 或 `DUPLICATE_HYPOTHESIS` 拒签。
- **假说要可证伪**：每条 hypothesis 须点名具体字段/算子与因果方向，禁止"测试一下/待办/TBD"式敷衍；同一句话复制 8 条视为零假说，不予过闸。
- T2.2: 模板不再手填配额——AST 骨架实测占比 ≤50%（`precheck_explore_max_template_ratio`），原创/空桶探索 ≥4；覆盖 ≥2 算子主题、≥30% 含非高频算子（旧 5+3 手填配额作废）。
- 单结构桶占比 ≤50%（`precheck_explore_max_bucket_share`）；命中冷却桶或近 4 次复用骨架直接拒签；同字段+同骨架仅换窗口 ≤2 条（`precheck_explore_max_same_skeleton`）。
- 禁常数权重合成、禁裸 VECTOR、禁叠武器、禁 `+0.001` 救 NaN。
- 搜索期 Lesson 61 仅打 `route_hint="PPA_NATIVE_SHAPE"` 不阻断，严禁硬塞无关字段凑数破坏经济归因；PPA 槽维持 `ops≤8 & fields≤3`；双标可加 `--allow-ppa-dual`。
- 全部走函数式算子树；长度 ≤400；`group_backfill ≤2`；总算子 ≤24、不同算子 ≤16。

## 核心命令
```bash
# 探索批必须显式 --mode explore，触发 AST 多样性与骨架占比硬拦截
uv run wqb precheck --draft batch.json --channel RA --mode explore --campaign campaigns/<id>
# 其余通道：换 --channel ATOM|PPA，双标追加 --allow-ppa-dual
uv run wqb precheck --draft batch.json --channel PPA --allow-ppa-dual --mode explore --campaign campaigns/<id>
# 需完整报告/令牌：追加 --json，输出含 precheck_token 字段
uv run wqb precheck --draft batch.json --channel RA --mode explore --campaign campaigns/<id> --json
```
- `--mode` 接受 `probe|explore|repair|diagnose|robust`（默认 probe）；`probe` 仅限首次单点探活，禁用于绕过 `explore` 多样性闸门；预检 ok 时 stdout 打印 `precheck_ok token=<nonce>`，供 `wqb sim` 消费。

## 退出条件
exit 0（8 条全部 lint/dedup + 骨架配额放行）并拿到 precheck token；否则修结构，不微调窗口。

## REJECT
- 常数权重 / 伪变异（仅改窗口）/ 复制已测指纹 / 骨架 <4 种或同骨架 >2。
