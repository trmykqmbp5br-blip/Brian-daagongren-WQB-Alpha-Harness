---
title: "vector_neut 运算符排错"
type: forum_insight
permalink: memory/forum_insights/forum_34006934719767_vector_neut
item_id: 34006934719767
votes: 0
tags: [forum, self_correlation]
---

# vector_neut 运算符排错

## Observations
- [summary] vector_neut用于对给定的两个向量进行“中性化”。它的作用是：

输入
：两个向量 x 和 y。

操作
：计算 x 在 y 方向上的投影，然后将投影从 x 中减去，从而得到一个与 y 正交（垂直）的新向量 x*。

目的
：通过消除 x 中与 y 相关的部分，降低相关性，帮助改善数据独立性或减少互相关。

简而言之，vector_neut(x, y) 生成一个与 y 没有相关性的 x 的“净化”版本。

1.用通俗的方式解释中性化：

什么是中性化？

想象你在测量一个篮球运动员的得分能力：

原始数据
：球员场均得分25分

干扰因素
：他的身高2米

问题
：我们不知道他到底是因为身高占优势才得分多，还是真的技术好

中性化的目的

就是要排除掉某些"天然优势"的影响，只保留真正的"实力"部分：

消除身高带来的得分优势

看到真实的技术水平

2.在金融数据中的应用

比如我们研究股票收益率：

# 对收益率进行市值中性化

vector_neut(stock_returns, market_cap)

这样做是为了：

✂️ 剔除大公司天然具有的优势

🎯 找到真正有效的投资信号

🔍 避免只是因为公司规模大而产生的假象

简单来说，中性化就像是"去除先天优势，只看真实实力"的过程。

3.实际应用示例
💼

以股票收益率对市值进行中性化为例：

# 原始数据

returns = [0.05, 0.03, 0.08]     # 三只股票的收益率

market_cap = [100, 50, 25]       # 对应的市值（亿）

# 使用vector_neut

neutralized_returns = vector_neut(returns, market_cap)

# 得到的结果会消除市值对收益率的影响

4.问题：

在表达式回测，vector_neut(  winsorize( ts_backfill(oth460_1l_ompd, 120),  std=4 ),    cap )

错误信息说：Incompatible unit for input of "vector_neut" at index 1, expected "Unit[]", found "Unit[CSPrice:1,CSShare:1]"

这表明：

vector_neut 操作符在第二个参数(cap)的单位类型不匹配

期望的是无单位的数值 Unit[]

但传入的 cap(市值)的单位是 Unit[CSPrice:1,CSShare:1] (价格×股数)

5.修复方案:

需要对 cap 进行单位转换，可以使用 rank() 或 zscore() 将市值转换为无量纲的数值：

这样修改后，生成的表达式中的 cap 就会被替换为 rank(cap)，从而消除了市值的单位问题。例如：
- [code_template] `vector_neut(x, y)`
- [code_template] `vector_neut(stock_returns, market_cap)`
- [code_template] `vector_neut(returns, market_cap)`
- [code_template] `vector_neut( winsorize( ts_backfill(oth460_1l_ompd, 120), std=4 ), cap )`
- [code_template] `rank() 或 zscore()`
- [code_template] `rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
