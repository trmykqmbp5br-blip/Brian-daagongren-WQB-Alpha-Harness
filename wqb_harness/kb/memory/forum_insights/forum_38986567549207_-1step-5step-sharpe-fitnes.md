---
title: "从 1step 到 5step 提升 Sharpe/Fitness"
type: forum_insight
permalink: memory/forum_insights/forum_38986567549207_-1step-5step-sharpe-fitnes
item_id: 38986567549207
votes: 0
tags: [forum, low_fitness, low_sharpe, self_correlation]
---

# 从 1step 到 5step 提升 Sharpe/Fitness

## Observations
- [summary] 最近我把单层挖掘改成了 step1~step5 的分层流程，核心目标不是“多跑表达式”，而是“逐层提高候选质量”。这套流程在 GLB TOP3000 + News 数据上，Sharpe 和 Fitness 的稳定性明显更好（截图我放在文末）。

我用到的核心思路有 5 点：

分层生成，而不是一次性暴力枚举
step1 先做基础一阶表达式，step2~5 只基于上一层“有效种子”继续深挖，减少无效搜索空间。

质量门槛逐层抬升
每层都要求上一层至少达到对应 Sharpe/Fitness，再进入下一层，避免劣质信号扩散。
我当前用的是：

STEP_TARGET_RULES = {
1: (0.75, 0.50),
2: (1.00, 0.65),
3: (1.20, 0.80),
4: (1.40, 0.95),
5: (1.58, 1.00),
}

表达式结构分工明确
step2/4 以 group 类算子做结构化中性化；
step3/5 以 2~3 表达式混合做更深层组合，重点是“稳健增强”而不是“复杂度堆叠”。

records 兼容机制
线上 track 偶尔会漏到可跑种子，所以我把 records 历史结果合并进种子来源，避免“明明有因子却跑不起来”。

工程上优先稳定和可恢复
每层都支持断点续跑，按 tag 写入 records，避免中断后全量重来。

下面是我在流程里用的关键代码思路（简化版）：

def load_seed_pairs(dataset_id, step):
# 来源1：track（按上一层阈值筛选）
track_pairs = get_pairs_from_track(dataset_id, prev_step=step-1)

# 来源2：records（历史可运行结果）
record_pairs = get_pairs_from_records(dataset_id, prev_step=step-1)

# 合并去重
return dedup(track_pairs + record_pairs)

def build_deep_candidates(seed_pairs, step):
if step in {2, 4}:
return build_group_candidates(seed_pairs)      # group_neutralize / group_rank / group_zscore
if step in {3, 5}:
return build_mix_candidates(seed_pairs)        # rank(zscore(a)+zscore(b)) 等组合

我的观察：

step2 之后，因子“可用率”比单层明显提升。

step3~5 的增益来自“种子质量 + 结构约束”，不是盲目加算子。

排队和限流会影响总效率，建议分批运行和错峰提交。

改进方向：

做 step 级自适应阈值，而不是固定阈值。

增加表达式结构相似度去重，降低同质化。

增加相关性约束（self/prod corr）前置过滤，减少后期浪费。

前后对比
- [code_template] `rank(zscore(a)+zscore(b))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
