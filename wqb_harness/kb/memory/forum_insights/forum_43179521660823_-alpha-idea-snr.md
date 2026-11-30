---
title: "【Alpha Idea】不看幅度看'显著性'：一个信噪比（SNR）模板在 USA / GLB / EUR 三个市场的因子化尝试"
type: forum_insight
permalink: memory/forum_insights/forum_43179521660823_-alpha-idea-snr
item_id: 43179521660823
votes: 0
tags: [forum, general]
---

# 【Alpha Idea】不看幅度看"显著性"：一个信噪比（SNR）模板在 USA / GLB / EUR 三个市场的因子化尝试

## Observations
- [summary] 三个表面毫不相干的表达式——一个用美国市场的企业价值、一个用全球宇宙的季度利润、一个用欧洲市场的自由现金流收益率——在逐算子拆解之后，露出了同一副骨架。这篇帖子记录我发现这个同构模板的过程、它的经济学假设、跨三个市场的参数化实现与回测结果，以及抽象成可复用模板后的边界与疑问。

一、核心 Idea

1.1 灵感来源：一次"找不同"引发的发现

起因是我复盘手头几条表达式时（在 AI 辅助下做逐算子对齐，后文详述），发现下面三条 alpha 虽然字段不同、窗口不同、分组不同、
甚至市场都不同
，但结构完全同构：

`# Alpha A（USA，估值）
a = winsorize(enterprise_value, std=5);
group_neutralize(-divide(ts_zscore(a, 63), ts_std_dev(ts_zscore(a, 5), 33)), subindustry)

# Alpha B（GLB，盈利）
a = fnd6_newqint_ibq;
b = divide(ts_zscore(a, 508), ts_std_dev(ts_zscore(a, 63), 252));
signed_power(group_zscore(b, country), 2)

# Alpha C（EUR，现金流收益率）
a = ts_backfill(fnd31_pfcomtt, 120);
b = divide(ts_zscore(a, 500), ts_std_dev(ts_zscore(a, 63), 252));
-group_zscore(b, subindustry)`

剥掉参数，三条表达式是同一个东西。把字段换成任意 X、窗口换成任意 W、分组换成任意 G，固定不变的核心骨架是这段 BRAIN 表达式（a 为清洗后的 X，三个占位符 W_long / W_short / W_vol 是时间窗口）：

`b = divide( ts_zscore(a, W_long), # 分子：偏离强度
ts_std_dev(ts_zscore(a, W_short), W_vol) ); # 分母：噪音强度

alpha = group_zscore( b, G ) # σ = +1 或 −1，定方向；G = 分组字段
（或 group_neutralize( b, G )）`

对照三条真实表达式看：它们的差异全在四个填空处——X 用什么字段、W 填什么窗口、G 按什么分组、σ 取正还是负；而
`divide( ts_zscore(a, …), ts_std_dev(ts_zscore(a, …), …) )`
这个信噪比核心，加上"定方向 → 组内比较"的尾巴，一条不差地出现了三次。

分子

`ts_zscore(a, W_long)`
：当前基本面相对自身长期历史的偏离，以标准差计——衡量"信号强度"；

分母

`ts_std_dev(ts_zscore(a, W_short), W_vol)`
：短周期 z-score 在 W_vol 窗口内的波动率——衡量"噪音强度"；

比值

`b`
：分子除以分母，形式上就是一个 t 统计量。它回答的不是"基本面变了多少"，而是"
这个变化在统计上有多显著
"；

尾巴
：σ 定多空方向，group_zscore / group_neutralize 把比值放到同类公司（同子行业 / 同国家）里做横截面比较。

也就是说，这是一个
信噪比（Signal-to-Noise）模板
：用基本面偏离的显著性（而非幅度）来选股，再在同组（子行业/国家）内做横截面比较。而三条表达式分别在 USA、GLB、EUR 三个市场落地，等于做了一次"同模板跨市场稳健性检验"。

1.2 为什么这个逻辑可能带来超额收益
- [code_template] `winsorize(enterprise_value, std=5)`
- [code_template] `group_neutralize(-divide(ts_zscore(a, 63), ts_std_dev(ts_zscore(a, 5), 33)), subindustry)`
- [code_template] `ts_zscore(a, 508), ts_std_dev(ts_zscore(a, 63), 252))`
- [code_template] `signed_power(group_zscore(b, country), 2)`
- [code_template] `ts_backfill(fnd31_pfcomtt, 120)`
- [code_template] `ts_zscore(a, 500), ts_std_dev(ts_zscore(a, 63), 252))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
