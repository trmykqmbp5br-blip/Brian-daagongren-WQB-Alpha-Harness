---
title: "decay 调优不是单点找最优：decay × turnover × neutralization 的联动，附一条防单点过拟合的 OS 检查（USA/TOP3000/D1）"
type: forum_insight
permalink: memory/forum_insights/forum_42065280848407_decay-decay-turnover
item_id: 42065280848407
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# decay 调优不是单点找最优：decay × turnover × neutralization 的联动，附一条防单点过拟合的 OS 检查（USA/TOP3000/D1）

## Observations
- [summary] 论坛里 decay 调优的帖子（比如"decay参数调优：从Sharpe到Fitness的平衡点"那篇）大多是单维扫 decay 找 sharpe 峰值。但 decay 从来不是孤立参数，它和 turnover、neutralization 三者耦合，单维找出来的"最优"往往就是过拟合。分享三条联动经验 + 一条 OS 门槛。

1. decay 的 sharpe 峰值常是单点最优。
USA/TOP3000/D1 上扫 decay 5/10/20/30，如果只有 decay=10 时 sharpe 突出、两边都塌，这不是找到最优，是过拟合到某一个 lookback。我的做法是要求相邻档位 sharpe 平滑过渡，宁可选次高但稳的档——单点尖峰在 OS 刷新后基本必塌。

2. decay 和 neutralization 有先后交互。
先
`group_neutralize(industry)`
再
`ts_decay_linear`
，和先 decay 再 neutralize，结果不一样。先中性化后 decay，时间平滑会让行业暴露重新漏出来一点；反过来（先 decay 后中性化）行业暴露更干净。算子顺序本身就是一个隐藏超参，别默认无所谓。

3. decay 压 turnover 有天花板。
decay 拉长压 turnover 的边际是递减的，过了某个点 turnover 不再降、sharpe 却继续掉。USA/TOP3000/D1 上我见过 decay 超过 20 之后 turnover 基本不动了，再加就是纯亏 sharpe。找那个"turnover 还在降"的拐点就够了，别一味加大。

防过拟合的 OS 检查：
decay 定下来后，用 yearly stats 拉逐年 OS sharpe，看是不是每年都正。单点最优的 decay 常表现为某一两年特别高、其他年为负——总 sharpe 好看，OS 刷新到弱年就露馅。逐年都正才敢用这个 decay。

想问下大家：你们调 decay 是固定其他参数单维扫，还是把 neutralization 顺序、turnover 拐点一起联合搜？
- [code_template] `group_neutralize(industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
