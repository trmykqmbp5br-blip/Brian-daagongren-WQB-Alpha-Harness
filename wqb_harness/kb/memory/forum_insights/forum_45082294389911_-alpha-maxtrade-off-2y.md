---
title: "【alpha经验】maxTrade OFF：一个开关解开 2Y-Sharpe 跷跷板的三域验证"
type: forum_insight
permalink: memory/forum_insights/forum_45082294389911_-alpha-maxtrade-off-2y
item_id: 45082294389911
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, low_2y_sharpe]
---

# 【alpha经验】maxTrade OFF：一个开关解开 2Y-Sharpe 跷跷板的三域验证

## Observations
- [summary] 写在前面
先讲一个被打脸的故事。我们的慢信号矿（订单失衡 eei）在四批格点后得出一个"定理"：水平版 sh 1.81/2Y 0.95 锁，Δ版 2Y 1.95/sh 1.34 锁——
2Y-sh 跷跷板，无双全格点
。两条腿各扶一门，怎么看都像信号本质。然后有人问了一句："maxTrade 试过关掉吗？" 一个开关，sh 2.76 + 2Y 2.36
同腿双过
，所谓跷跷板当场消失。这个帖子把这条"settings 钥匙"在三域的验证写完整，希望后来人别像我们一样把约束伪影当信号本质。
1、结果先行
表达式（FASTEXPR）：
`quantile(
group_rank(ts_rank(ts_backfill(eei, 120), 756), country),
driver = gaussian
) @ neutralization=COUNTRY, decay=90, maxTrade=OFF`
指标 值 门槛 结果
Sharpe 2.76 1.58 PASS
Fitness 1.85 1.00 PASS
2Y Sharpe 2.36 1.58 PASS
Sub-Universe Sharpe 1.45 —  PASS
Cluster 1.87 — PASS
Returns 6.6% — —
同批王座8 腿 4 腿七门全过
升级链的关键一格不是算子，是 settings 那一格。上一批同骨架 ON 版最好成绩 sh 1.81/2Y 0.95。
2、字段：订单失衡（order-flow imbalance）是什么
eei 数据集的字段是
订单簿订单失衡的 ML 分桶输出
——vendor 把买盘/卖盘的挂单量失衡做成 sign（方向桶）/net（净差桶）两类离散分桶字段。bucketed 版是 vendor 做过分桶预处理的原生形态（另一个坑见第七节）。
经济学假设：订单失衡是
短期订单流压力的直接测量
。买盘持续厚过卖盘的股票，说明有资金在持续吸筹——这种吸筹要么是知情行为（后续涨），要么是流动性挤兑（后续崩）。慢窗 rank 提取的是"过去三年里，失衡处于高位的时间占比"，赚的是
持续吸筹与价格慢速收敛之间的滞后
：失衡领先价格，价格用几百天完成收敛。
这个"慢"字是全帖的题眼：信号越慢，越怕 maxTrade ON——下面专讲。
3、骨架逐算子拆解
第 1 层 ts_backfill(x, 120)
—— 分桶字段不是每天每票都有输出，120 天回填。
第 2 层 ts_rank(x, 756)
—— 三年时序分位。窗谱双峰：252（2.63）/756（2.76），504 反而是谷（2.27）。一年窗抓"近端状态"，三年窗抓"长周期位置"——两个机制都活，别只扫一个窗。
第 3 层 group_rank(…, country)
—— 国家内排序。组谱粗组王：sector(2.70)≈country(2.69) > market > industry。粗组剥宏观共动，细组剥行业细节——慢信号配细组会把信号节奏切碎（对照组 industry 组当批塌）。
第 4 层 quantile(…, driver=gaussian)
—— 高斯分位映射。gauss 壳在这个域 1.5 倍 pyramid OTHER 加成，OFF+gauss 是结构双钥匙。再次强调：driver 是域属性，本矿 gaussian 王，特质反转矿 uniform 王（姊妹帖）。
settings 双钥匙
：decay=90（慢信号的 decay 配比跟着窗走，756 窗配 d90）+
maxTrade=OFF
4、maxTrade OFF 为什么是 2Y 钥匙：三域验证
maxTrade ON 的机制：限制单票最大持仓/交易量，超过流动性上限的仓位被截断。对快信号这是
- [code_template] `group_rank(ts_rank(ts_backfill(eei, 120), 756), country)`
- [code_template] `ts_backfill(x, 120)`
- [code_template] `ts_rank(x, 756)`
- [code_template] `group_rank(…, country)`
- [code_template] `quantile(…, driver=gaussian)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
