---
title: "写了一个专门生成提交alpha 的open claw 的skill"
type: forum_insight
permalink: memory/forum_insights/forum_39034638600343_-alpha-open-claw-skil
item_id: 39034638600343
votes: 0
tags: [forum, general]
---

# 写了一个专门生成提交alpha 的open claw 的skill

## Observations
- [summary] 用telegram 去 输入策略想法，open claw 调用skill 来实现生成提交再生迭代

┌─────────────────────────────────────────────────────────────────┐
│                    Alpha Mining Skill 执行流程                    │
└─────────────────────────────────────────────────────────────────┘

用户请求: "帮我挖掘这个 alpha: -rank(ts_delta(close, 20))"
│
▼
┌─────────────────────────────────────────────────────────────────┐
│  Step 1: 认证 (Authentication)                                   │
│  ─────────────────────────────                                   │
│  • 加载 credential.txt                                           │
│  • 调用 WorldQuant API 认证                                      │
│  • 获取 session                                                  │
└─────────────────────────────────────────────────────────────────┘
│
▼
┌─────────────────────────────────────────────────────────────────┐
│  Step 2: 本地验证 (Local Validation) - Fail Fast
- [code_template] `rank(ts_delta(close, 20))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
