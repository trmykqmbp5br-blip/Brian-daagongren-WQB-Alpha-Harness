---
title: "【RAA 挖矿手记】一次写 Parent，多区 Child 一起验收——Region Agnostic 的研究节奏"
type: forum_insight
permalink: memory/forum_insights/forum_43777549264535_-raa-parent-child
item_id: 43777549264535
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, low_2y_sharpe, self_correlation]
---

# 【RAA 挖矿手记】一次写 Parent，多区 Child 一起验收——Region Agnostic 的研究节奏

## Observations
- [summary] 挖 REGULAR 的时候，你常常是「盯着一个 region，把 Failed RA 磨到 0」。RAA 不一样——它更像一场
多区联考
：你写的是一条 Parent 表达式，平台却会把它拆成多个 Regional Child，逐区给你打分。真正过线的标志，不是 Parent 自己看着顺眼，而是：
至少两个 Child 同时 clear

下面把我这段时间挖 Region Agnostic（type=REGION_AGNOSTIC，region=ALL）的研究节奏，按「出门 → 选路 → 考试 → 补考 → 交卷」写一遍，尽量口语、可复用。

一、心态先换轨：你考的不是单科

REGULAR 像单科满分；RAA 像同一张卷子要在多个考场都及格。
心里对照很有用：

平时说「挖 TWN REGULAR」→ 这里说「挖 RAA / region=ALL，一次出多区 Child」

平时说 Failed RA=0 → 这里说
≥2 个 Child clear

平时对 Parent 点 GREEN → 这里也是对
Parent
上色，但资格来自孩子们

有个坑要提前说破：
Parent 的 is.checks 绿了，不代表可以交
。UI 上 Regional Child 面板里，你至少要看到两片绿（failed tests = 0）。CLI 口算 clear、UI 还挂 FAIL——按 UI 为准。

二、出门：只带「全区域目录」里有的字段

冷启动别急着抄 USA Regular 公式。先在
`region=ALL`
（配上你计划用的 RA universe，比如 MEDIUM）把 datasets / fields 过一遍：

出现在 ALL 目录里 ⇒ 才算 RAA 可用

一次盯死
一个主 dataset
；2–3 个 batch 完全没牵引，再换备份库

字段尽量 1–2 个；点塔（金字塔数据类）每个 clear child 建议 ≤2

跨区最容易翻车的是量纲：币种、市值尺度、面值……宁可先做
时间序列归一
（ts_delta / ts_rank / ts_zscore 这类），少在裸截面上硬 rank 一把梭。

种子从哪来？我个人很吃
GLB 已经验证过的信号骨架
——不是 verbatim 粘贴论坛公式，而是抽 motif：窗口、外壳、中性化、符号幂，再改写成 ALL 目录字段版。

三、选路：计划写在前，第一笔 sim 写在后

开工前先写清楚当天的 knobs（哪怕半页纸）：

universe：MEDIUM 起步，必要时扫 LARGE / SMALL

decay：从 0 扫起

maxTrade / maxPosition：默认都 OFF（别两个一起开）

中性化：别一整天锁死一种，batch 间轮换

每批 1–6 条就够。多样性至少动两条轴：外壳、窗口、neut、RA universe……同质
`rank(close)`
刷一天，等于没挖。

四、考试：Child 怎么才叫 clear

经验门槛（可按自己更严）：

Sharpe / Fitness 过线，近两年与子宇宙别塌

自相关别爆

GLB
：AMER / EMEA / APAC 的 regional Sharpe 若是
FAIL
，这个 Child 别硬算 clear；WARNING 可以软过

ASI
：
`LOW_ASI_JPN_SHARPE`
若是 FAIL，同样不算 clear——文档写「可不看 JPN」≠ UI 会给你绿

记住那句硬话：
≥2 clear children
- [code_template] `rank(close)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
