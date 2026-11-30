---
title: "关于robustness test的代码复现"
type: forum_insight
permalink: memory/forum_insights/forum_32024598760471_-robustness-test
item_id: 32024598760471
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# 关于robustness test的代码复现

## Observations
- [summary] 我这个帖子是参考了
WD90077大佬帖子
的有关robustness test的框架，并把它代码复现。里面讲到：

3.
集中度测试
：使用rank，sign，power(rank(),2)等，并设定相应的阈值，分别对拟提交alpha进行测试。

例如观察rank(alpha)的sharp是否仍然≥ alpha sharp的50%；

sign(alpha)的sharp是否仍然≥ alpha sharp的40%；

power(rank(alpha)，2)的sharp是否仍然≥ alpha sharp的80%等。

如果收益指标不足某个阈值，或者风险指标大约某个阈值（例如出现turnover大幅上升）则可能需要进一步考虑该alpha是否存在影响OS的一些因素，例如该alpha的表现可能对于某些标的的配置特别敏感，头寸过度集中在少数标的上。

4.
Universe扩展测试
：观察拟提交alpha 在super universe和sub universe的表现是否仍有一定程度的信号。例如如果alpha的universe是TOP1000的，则可以把universe调整为TOP3000和TOP500，观察sharp是否仍然保持大于等于某个阈值。

复现的代码有两部分，第一部分是回测。把一个想测试的表达式转换为多个robustness test的表达式（例如rank，sign，power(rank(),2)). 或者表达式不变，universe和neutralization进行拓展。

在命名方面，如果原表达式的命名是：so_analyst4_ASI_D1（代表二阶，analyst4数据，ASI,D1),代码是xxx, 则该表达式会改为：XXX_ro_
ori
_so_analyst4_ASI_D1。例如进行了rank测试，它的名字是：XX_ro_
RANK
_so_analyst4_ASI_D1. 这里的ori，RANK等在跑第二个脚本会使用到。

回测结束后，第二个脚本是把所有robustness test新产生的alpha在汇总起来。再根据设置的阈值来判断该因子是否通过了robustness test.

注意：除了machine_lib以外，我的脚本还使用了
rockyd wqb库

此外在第二个脚本我还写了函数 get_filter_by_name ; 因为所有robustness test的表达式名称的前缀都包含有XXX; get_filter_by_name就可以搜索所有包含次前缀的alphas.

第一个脚本：simulation_robust

`from wqb import WQBSession, print import json from qmt_utils import record_log import asyncio import time from tqdm import tqdm import os import subprocess #===========config===============# region = 'ASI' batch_size=5 ro_list = ['baKwOjp','bawz05R'] #自行替换 #=====================================`
- [code_template] `rank(),2)`
- [code_template] `rank(alpha)，2)`
- [code_template] `rank(),2))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
