---
name: wqb-generator
description: Draft 8-expression batches (5 templates + 3 original) for WQB mining. Activate when writing new candidate expressions. Enforces skeleton diversity and no constant weights.
---

# Generator — 8 式起草

## 触发条件
- 起草新批次候选表达式。

## 输入契约
- Hypothesis Spec + `knowledge/templates/verified_skeletons.md`（模板）；细则 `wqb_harness/kb/rules/expression_hygiene_and_tuning.md`。

## 核心规则（配额取自 settings.yaml -> expression_gate）
- 每批 8 式 = 模板 ≥5（`precheck_explore_min_templates`）+ 原创/裸信号 ≥3（`precheck_explore_min_originals`）。
- 探索批批内不同骨架签名 ≥4（`precheck_explore_min_skeletons`；旧"≥2"作废）；同字段+同骨架仅换窗口 ≤2 条（`precheck_explore_max_same_skeleton`），伪变异整批打回。
- 禁常数权重合成、禁裸 VECTOR、禁叠武器、禁 `+0.001` 救 NaN。
- 非 PPA 槽满足 `unique_ops>8` 或 `non_group_fields>3`（Lesson 61）；PPA 槽 `ops≤8 & fields≤3`；双标可加 `--allow-ppa-dual`。
- 全部走函数式算子树；长度 ≤400；`group_backfill ≤2`；总算子 ≤24、不同算子 ≤16。

## 核心命令
```bash
# 探索批必须显式 --mode explore，触发 5+3 配额与骨架 ≥4 硬拦截
uv run wqb precheck --draft batch.json --channel RA --mode explore
# 其余通道：换 --channel ATOM|PPA，双标追加 --allow-ppa-dual
uv run wqb precheck --draft batch.json --channel PPA --allow-ppa-dual --mode explore
# 需完整报告/令牌：追加 --json，输出含 precheck_token 字段
uv run wqb precheck --draft batch.json --channel RA --mode explore --json
```
- `--mode` 仅接受 `probe|explore|repair`（默认 probe）；预检 ok 时 stdout 打印 `precheck_ok token=<nonce>`，供 `wqb sim` 消费。

## 退出条件
exit 0（8 条全部 lint/dedup + 骨架配额放行）并拿到 precheck token；否则修结构，不微调窗口。

## REJECT
- 常数权重 / 伪变异（仅改窗口）/ 复制已测指纹 / 骨架 <4 种或同骨架 >2。
