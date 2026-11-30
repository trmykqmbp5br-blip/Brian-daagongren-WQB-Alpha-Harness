---
title: "[Python Alpha 挑战赛] AI Agent 自动将 Fast Expression 转为 Python Alpha 并回测"
type: forum_insight
permalink: memory/forum_insights/forum_40740029001239_-python-alpha-ai-agent
item_id: 40740029001239
votes: 0
tags: [forum, concentrated_weight]
---

# [Python Alpha 挑战赛] AI Agent 自动将 Fast Expression 转为 Python Alpha 并回测

## Observations
- [summary] 本文分享一个 AI Agent 工作流：
无需手写任何 Python alpha 代码
，直接把已有的 Fast Expression 自动转换为符合平台规范的 Python @alpha，并提交回测。

1. Idea

BRAIN 平台推出 Python Alpha 之后，最大的门槛不是经济逻辑，而是
代码迁移成本
。一条 Fast Expression 如
`-ts_zscore(ts_mean(returns, 20), 60)`
在平台上只有一行，但要写成 Python @alpha，需要：

理解
`data.returns`
是
`[time, n_inst]`
2D 数组

把
`ts_mean`
、
`ts_zscore`
翻译成 numpy 操作

处理嵌套 TS 算子时的
`store`
滚动缓冲区

确保代码"完全自包含"（不能 import 任何外部自定义模块）

我们的 Agent 能把这整条链路
全自动完成
，并以 MCP 工具的形式调用。

2. 实现

核心：ExprConverter 转换器

转换器通过递归下降解析 Fast Expression，对每个算子做分类处理：

TS 算子
（ts_mean/ts_zscore/ts_rank …）：字段参数用
`data.field`
（2D），直接内联为 numpy 操作

CS 算子
（rank/zscore/divide …）：字段参数用
`data.field[-1]`
（1D），内联为截面计算

嵌套 TS
（如
`ts_zscore(ts_mean(...))`
）：内层 TS 产生 1D 结果，外层 TS 需要 2D 历史，自动生成
`store`
滚动缓冲区和暖启动函数

真实转换示例

输入 Fast Expression：

`-ts_zscore(ts_mean(returns, 20), 60)`

自动生成的 Python @alpha（完整输出，无任何手工修改）：

`from brain.alphas import alpha
import numpy as np
import numpy.typing as npt
from scipy import stats as scipy_stats

# ── Brain boilerplate ──
def pasteurize(a, u):
a = a.copy()
a[~u.astype(bool)] = np.nan
return a

def neutralize(a):
a0 = np.nan_to_num(a, nan=0, posinf=0, neginf=0)
return a - np.mean(a0)

def scale(a):
a0 = np.nan_to_num(a, nan=0, posinf=0, neginf=0)
norm = np.linalg.norm(a0, ord=1)
return a / norm if norm > 0 else a

def _ts_rank(x2d, d):
w = x2d[-d:]
cur = w[-1]
out = np.nanmean(w <= cur[np.newaxis], axis=0).astype(np.float32)
out[np.isnan(cur)] = np.nan
return out

def _ts_decay_linear(x2d, d):
w = x2d[-d:]
weights = np.arange(1, len(w) + 1, dtype=np.float32)`
- [code_template] `ts_zscore(ts_mean(returns, 20), 60)`
- [code_template] `ts_zscore(ts_mean(...))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
