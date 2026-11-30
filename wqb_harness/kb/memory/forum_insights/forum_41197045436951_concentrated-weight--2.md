---
title: "CONCENTRATED WEIGHT 系统性排查与修复手册-2（基于实战经验的 CW 攻防全指南_进阶篇）"
type: forum_insight
permalink: memory/forum_insights/forum_41197045436951_concentrated-weight--2
item_id: 41197045436951
votes: 0
tags: [forum, low_sharpe, concentrated_weight]
---

# CONCENTRATED WEIGHT 系统性排查与修复手册-2（基于实战经验的 CW 攻防全指南_进阶篇）

## Observations
- [summary] 写在前面

我是LC97552，感谢论坛大家对于我的CW修复经验-1的喜爱，以下是我优化CW过程中的新经验，仅代表特定情况，所有方案仅供参考。开头照例：

本篇是CW攻防手册的进阶篇，聚焦CW-1发布以来的新发现，CW-1的链接：

https://support.worldquantbrain.com/hc/en-us/community/posts/40972941718807-CONCENTRATED-WEIGHT-%E7%B3%BB%E7%BB%9F%E6%80%A7%E6%8E%92%E6%9F%A5%E4%B8%8E%E4%BF%AE%E5%A4%8D%E6%89%8B%E5%86%8C-1-%E5%9F%BA%E4%BA%8E%E5%AE%9E%E6%88%98%E7%BB%8F%E9%AA%8C%E7%9A%84-CW-%E6%94%BB%E9%98%B2%E5%85%A8%E6%8C%87%E5%8D%97

一、CW根因的高级分支

类型五：分类编码字段的等值集中

案例：
USA / TOP3000 / D1 / FUNDAMENTAL(fnd14)

特征：
fnd14整数编码字段(如auditor_event_type, 编码1,2,3)作为分母的减法比率结构，FAST中性化下CW全日期结构性FAIL。

根本原因：
分类编码字段的值高度集中在少数几个整数上（如1,2,3），导致截面权重分布极端不均匀。这不是覆盖率问题（覆盖率可达88%），而是值分布的结构性问题。

解决方案：
INDUSTRY中性化 + ts_backfill(150)

INDUSTRY中性化将CW从"全日期结构性FAIL"压缩为"单日超限(0.143)"

ts_backfill(150)进一步修复为PASS

ts_backfill窗口从22增至150，SUB持续提升直至突破动态阈值(limit≈0.72)

测试过的失败方案（全部无效）：

truncation(0.01→0.12)：CW不变——截面裁剪不改变等值集中

signed_power(0.4-0.6)：CW不变——幂变换保留排序

ts_rank嵌套：CW不变且Sharpe暴跌

tdl(ts_decay_linear)窗口12→66：CW值完全相同(0.143)——时间维度操作不影响截面权重
- [code_template] `ts_backfill(150)`
- [code_template] `signed_power(0.4-0.6)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
