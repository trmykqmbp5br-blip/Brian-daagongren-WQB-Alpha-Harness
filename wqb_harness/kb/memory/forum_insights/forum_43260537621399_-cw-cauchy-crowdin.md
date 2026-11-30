---
title: "【实证】CW 墙的物理学：cauchy 重尾才是 Crowding 的主因，换轻尾 driver 才能把 truncation 杠杆救回来"
type: forum_insight
permalink: memory/forum_insights/forum_43260537621399_-cw-cauchy-crowdin
item_id: 43260537621399
votes: 0
tags: [forum, low_sharpe, low_2y_sharpe, concentrated_weight]
---

# 【实证】CW 墙的物理学：cauchy 重尾才是 Crowding 的主因，换轻尾 driver 才能把 truncation 杠杆救回来

## Observations
- [summary] 分享一段 KOR/TOP600 战役里连续 40 个模拟槽位换来的结论。背景：一个双腿半方差信号，Sharpe 1.63+、2Y 2.1+、FailedRA=0，唯一过不去的是 CROWDING 检查（CW 长期 0.22-0.44，线是 0.1）。
我们把这 40 个槽位当成一次受控实验，逐个杠杆排除：

覆盖率轴
：coverage=1.0，排除 NaN 假象；

有界压缩轴
：s_log_1p 把 CW 压到 0.13，但 2Y Sharpe 崩到 0.57-0.73 —— 压缩把信号本身压没了；tanh 保住 CW 但 Sharpe 掉到 1.03；

truncation 轴（cauchy 下）
：0.08 收紧到 0.02，CW 只降 19%（0.279→0.227），压不动；

decay 轴
：decay 12/16/20 逐位相同（下界 0.24），且 Sharpe 崩到 1.21；

源平滑轴
：ts_mean 源平滑反而把 CW 抬到 0.315-0.406。

所有传统杠杆闭合后，回头看 driver：信号的核心是
`quantile(F, driver='cauchy')`
。cauchy 是超重尾分布，尾部权重天然把横截面质量推向极端 —— 这才是 CW 的来源。
换成 gaussian 轻尾后，CW 直接从 0.4 量级降到 0.1108
（差 0.0108 过线），且 Sharpe 升到 1.71（全战役最高），说明信号依赖的是突刺事件特征而不是重尾本身。
更有意思的是 cw7 的发现：
truncation 杠杆在 gaussian 下复活了
。cw4 里压不动 cauchy 超重尾的 trunc，在 gaussian 轻尾下 0.05 就够，四个 trunc 档位（0.03/0.04/0.05）全部 FailedRA=0。终局配置：gaussian × 量能突刺（volume/ts_mean(volume,20)）× trunc≥0.05 = CW<0.1 全 PASS。
一句话总结：
CW 高不一定是信号拥挤，先查 driver 的尾型
。你压不动 truncation 的时候，可能不是参数不对，而是 cauchy 尾部在跟检查对着干。
- [code_template] `quantile(F, driver='cauchy')`
- [code_template] `ts_mean(volume,20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
