---
title: "GLB TOPDIV3000 Universe的特点与研究建议"
type: forum_insight
permalink: memory/forum_insights/forum_43721026217751_glb-topdiv3000-universe
item_id: 43721026217751
votes: 0
tags: [forum, low_sub_universe_sharpe]
---

# GLB TOPDIV3000 Universe的特点与研究建议

## Observations
- [summary] GLB TOPDIV3000 Universe 的特点

GLB TOPDIV3000 Universe 旨在通过
更好的流动性
、
更广泛的覆盖范围
（约 2,200 个标的）以及
更加均衡的全球市场分布
，提升 Alpha 的研究和开发效果。

其大致地区分布如下：

美国（USA）：
略高于 50%

亚洲和欧洲（Asia & Europe）：
各约 25%

美洲地区（AMR）：
还包含额外的市场覆盖

提高研究效果的一些建议

将之前开发的
GLB Alpha
放到新的 GLB TOPDIV3000 Universe 中重新测试。

由于该 Universe 具有更好的流动性和更广的股票覆盖，一些之前无法通过
Sub-Universe Test
的 Alpha，在 TOPDIV3000 中可能有机会获得更好的结果。

可以尝试将已有的
USA、EUR 和 ASI Alpha
转移到 GLB TOPDIV3000 Universe 中，测试其在全球市场中的表现。

尽量使用
价格相对指标
（例如比率 Ratio），而不是直接使用原始价格（Raw Price），从而提高不同股票和市场之间的可比性。

使用
Double Neutralization（双重中性化）
提高 Alpha 的稳定性：

Country Neutralization（国家中性化）：
通过相对于各个国家的均值进行中性化，降低国家层面的系统性风险。

Sector/Industry Neutralization（行业/产业中性化）：
在国家中性化的基础上，进一步消除 Sector 或 Industry 因素带来的影响。

例如：
`new_group = group_cartesian_product(country, industry)`

可以从
TOP3000
或
MINVOL1M
Universe 中选择合适的 Component Alphas，并在
GLB TOPDIV3000
Universe 下将它们组合成
SuperAlphas
，以进一步提升整体表现。
- [code_template] `group_cartesian_product(country, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SUB_UNIVERSE_SHARPE]]
