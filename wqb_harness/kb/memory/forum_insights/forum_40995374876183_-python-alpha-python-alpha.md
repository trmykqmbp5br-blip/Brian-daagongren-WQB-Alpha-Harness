---
title: "[Python Alpha 挑战赛] Python Alpha 的一种双模式回测工具设计"
type: forum_insight
permalink: memory/forum_insights/forum_40995374876183_-python-alpha-python-alpha
item_id: 40995374876183
votes: 0
tags: [forum, concentrated_weight]
---

# [Python Alpha 挑战赛] Python Alpha 的一种双模式回测工具设计

## Observations
- [summary] 基于
官方文档
和论坛先锋队的
宝贵经验贴
，我们让deepseek设计了一个简单的双模式回测工具。由此，顺序完成了一些简单alpha的测试，后续可以逐渐从Fast Expression算子复现过渡到自研算子的开发。

=========

写 Python alpha 的时候，最麻烦的是每次都要写一堆样板代码：@alpha 装饰器、data 参数、import、return signal.astype(np.float32)。而且 BRAIN 平台对 Python alpha 的提交有特殊要求——不能用 unitHandling/nanHandling，直接走 REST API 更干净。

核心思路

两个入口，同一个提交管道：

模式 1
：表达式模式 — 快速翻译 Fast Expression 公式 （适合使用Fast Expression算子制作alpha）

直接把 Fast Expression 公式贴在命令行里：

`python simulate_python_alpha.py "ts_mean(rank(cap), 21)" --neut STATISTICAL --truncation 0.001 --decay 5 --lookback 30`

脚本打印中间过程，一目了然：

`◆ Expression mode: ts_mean(rank(cap), 21) → Detected operators: ['rank', 'ts_mean']        ← AST 自动识别 → Detected fields:    ['cap']                     ← 裸字段名，自动加 data. → Rewritten:          ts_mean(rank(data.cap), 21) → Submitting (region=USA, neut=STATISTICAL, lookback=30, decay=5)`

内部流程：
1. AST 解析 — 把表达式 ts_mean(rank(cap), 21) 解析成语法树
2. 算子识别 — ast.walk 找出所有函数调用 → {ts_mean, rank}
3. 字段识别 — 裸名字减去算子名字 → {cap} → 自动生成 @alpha(data=["cap"], store=[])
4. 语义重写 — 有 ts_* 算子的字段 → data.cap（全量数组），纯截面 → data.cap[-1]（最新切片）
5. 算子内联 — 从 python_operators.py 用 AST 提取需要的函数定义（含递归依赖 _last_n 这种 helper），拼接到提交代码里
6. 提交 — POST 到 /simulations，轮询 Retry-After 等结果

模式 2
：文件模式 — 复杂逻辑专用 （适合使用自研算子制作alpha）

信号逻辑超过一行时，写在 alphas/xxx.py 文件里：
- [code_template] `ts_mean(rank(cap), 21)`
- [code_template] `ts_mean(rank(data.cap), 21) → Submitting (region=USA, neut=STATISTICAL, lookback=30, decay=5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
