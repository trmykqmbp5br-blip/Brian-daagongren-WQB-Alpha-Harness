---
title: "【MCP WorkFlow】AI排障手册"
type: forum_insight
permalink: memory/forum_insights/forum_36724348166551_-mcp-workflow-ai
item_id: 36724348166551
votes: 0
tags: [forum, general]
---

# 【MCP WorkFlow】AI排障手册

## Observations
- [summary] 在使用AI时，总是会遇到一些问题，在每次遇到问题，我都让AI记录了下来，方便后续进行快速排查，分享给大家，希望有所帮助。

`## 🔍 错误诊断流程

### 快速诊断检查表

遇到错误时，按以下顺序检查：

1. **参数层面** (80%的错误原因)
- [ ] region/delay/universe组合是否合法？
- [ ] 参数命名是否正确？
- [ ] ASI地区是否设置了max_trade="ON"？

2. **表达式层面** (15%的错误原因)
- [ ] 字段名是否存在且拼写正确？
- [ ] VECTOR字段是否先用vec_*()处理？
- [ ] 操作符是否支持该输入类型？

## 🚨 常见错误类型及解决方案

### 1. 数据类型错误 (最高频)

#### 错误现象
```
Operator rank/zscore/scale does not support event/vector inputs
Operator ... does not support event inputs
```

#### 错误原因
VECTOR/EVENT类型字段直接用于截面操作符

#### 解决方案
```python
# ❌ 错误写法
"rank(anl69_best_eps_4wk_up)"

# ✅ 正确写法
"rank(vec_avg(anl69_best_eps_4wk_up))"
"rank(vec_sum(anl69_best_net_chg_pct))"

# EVENT类型处理
"if_else(earnings_announce_date == today, 1, 0)"
```

#### 诊断工具
```python
# 查看字段数据类型
mcp_tool("worldquant-brain-platform", "get_datafields", {
"search": "anl69",
"region": "USA", "delay": 1, "universe": "TOP1000"
})
# 关注返回结果中的 "type" 字段: MATRIX/VECTOR/EVENT
```

### 2. 配置参数错误

#### 错误现象
```
Invalid parameter combination
400 Bad Request
Parameter validation failed
```

#### 解决方案
```python
# 1. 获取合法配置组合
valid_configs = mcp_tool("worldquant-brain-platform", "get_platform_setting_options", {})

# 2. 常见合法组合参考
usa_config = {"region": "USA", "delay": 1, "universe": "TOP1000"}
glb_config = {"region": "GLB", "delay": 1, "universe": "TOP3000"}
eur_config = {"region": "EUR", "delay": 1, "universe": "TOP1200"}
asi_config = {"region": "ASI", "delay": 1, "universe": "MINVOL1M", "max_trade": "ON"}
chn_config = {"region": "CHN", "delay": 1, "universe": "TOP2000U"}
```

#### 常见错误配置
```python
# ❌ 这些组合不存在
{"region": "GLB", "delay": 0} # GLB没有D0
{"region": "ASI", "universe": "TOP3000"} # ASI没有TOP3000
{"region": "USA", "universe": "MINVOL1M"}`
- [code_template] `rank(anl69_best_eps_4wk_up)`
- [code_template] `rank(vec_avg(anl69_best_eps_4wk_up))`
- [code_template] `rank(vec_sum(anl69_best_net_chg_pct))`
- [code_template] `if_else(earnings_announce_date == today, 1, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
