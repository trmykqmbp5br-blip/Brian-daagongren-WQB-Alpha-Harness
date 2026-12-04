---
name: wqb-generator
description: Draft 8-expression batches (5 templates + 3 original) for WQB mining. Activate when writing new candidate expressions. Enforces skeleton diversity and no constant weights.
---

# Generator — 8 式起草

## 触发条件
- 起草新批次候选表达式。

## 输入契约
- Hypothesis Spec + `knowledge/templates/verified_skeletons.md`（模板）；细则 `wqb_harness/kb/rules/expression_hygiene_and_tuning.md`。

## 核心规则
- 每批 8 式 = 模板≥5 + 原创≥3；批内唯一骨架 ≥2 种。
- 禁常数权重合成、禁裸 VECTOR、禁叠武器、禁 `+0.001` 救 NaN。
- 非 PPA 槽满足 `unique_ops>8` 或 `non_group_fields>3`（Lesson 61）；PPA 槽 `ops≤8 & fields≤3`；双标可加 `--allow-ppa-dual`。
- 全部走函数式算子树；长度 ≤400；`group_backfill ≤2`。

## 核心命令
```bash
uv run wqb precheck --draft batch.json --channel RA|ATOM|PPA [--allow-ppa-dual]
```

## 退出条件
8 条表达式全部 lint/dedup 放行。

## REJECT
- 常数权重 / 伪变异（仅改窗口） / 复制已测指纹 / 骨架全同。
