---
title: "【直通不通过内容不符】【Alpha灵感】Alpha策略Game——从简单加减法到多因子融合"
type: forum_insight
permalink: memory/forum_insights/forum_33908765191447_-alpha-alpha-game
item_id: 33908765191447
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# 【直通不通过内容不符】【Alpha灵感】Alpha策略Game——从简单加减法到多因子融合

## Observations
- [summary] 在 BRAIN
这
个基于云的仿真平台
上
，
就好像来到了一个沙盘策略游戏控制台一样，
对设置面板中选择的股票池
（
战争
）
中的所有股票
（
战场
）
进行投资做多或做空
（
预测胜利或失败
）

Alpha
是
在预测各种金融工具未来价格变动的数学模型
，
就好像游戏中装备招式的组合叠加，以达到可以打赢金融量化战场大Boss的战略规划，从而实现预测战争胜率的效果。

在这场策略游戏中，我们玩家作为金融战场指挥官，不断
对原始Alpha
进行
截断（truncation）、中性化、衰减（decay）等操作
优化，不断改良战略规划，挖掘出更加优秀的Alpha战略方案，提交给BRAIN战略平台进行沙盘模拟，
回测PnL
模拟，
绘制盈亏（PnL）
攻击效果图
作为输出
结果进行MVP结算：
在回测结果页面中计算绩效（夏普、换手率、收益率
等
）
反馈多个方面的战损率/伤亡率等情况，最终选择合适的符合要求的
Alpha
战略方案进行Submit提交，提交的最终分数成绩则取决于Alpha的质量和数量。
从最初的简单指标叠加，到复杂的多因子融合，玩家需要像打磨游戏装备一样不断优化策略，最终在回测的“沙盘推演”中交出满意的成绩单。

刚踏入战场的新手小白玩家，我们可以从最简单的“加减法”开始构建Alpha，如直接计算“收盘价-开盘价”的价差，就能生成最基础的交易魔法（close-open）。BRAIN平台提供了直观的“规则代码编写”界面，左侧输入公式，右侧实时显示回测结果，如同游戏中的“即时施法反馈”。

价格反转策略，输入 -returns
即可预测高收益股票下跌、低收益股票上涨，这是利用市场短期“反转效应”的基础操作；

CLV指标，通过((close-low)-(high-close))/(high-low)计算收盘价在当日价格区间的位置，值接近1表明收盘价接近最高价，适合作为反转信号的“预警雷达”；

动量效应，用ts_delta(close,250)/ts_delay(close,250)计算一年期价格涨幅，捕捉中期趋势，但需注意短期反转效应的干扰，需搭配时间窗口调整。

这些基础招式虽简单，却能帮助玩家理解“信号→头寸→收益”的传导逻辑。例如，将CLV与成交量结合，通过-clv * rank(volume)为高成交量股票分配更多仓位，可显著提升夏普比率至1.4以上。

当玩家熟悉基础操作后，需通过“操作符组合技”升级策略。
BRAIN平台提供了数十种“技能符文”（操作符），从截断（truncation）到中性化（neutralization），从衰减（decay）到分组（bucket），每种操作都能精
- [code_template] `ts_delay(close,250)`
- [code_template] `rank(volume)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
