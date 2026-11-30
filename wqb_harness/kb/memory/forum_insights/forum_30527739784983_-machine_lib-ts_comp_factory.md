---
title: "优化machine_lib文件中ts_comp_factory方法"
type: forum_insight
permalink: memory/forum_insights/forum_30527739784983_-machine_lib-ts_comp_factory
item_id: 30527739784983
votes: 0
tags: [forum, general]
---

# 优化machine_lib文件中ts_comp_factory方法

## Observations
- [summary] 基于有些ts_xx operator第二个参数并不是day,二十一些字段 例如

对ts_comp_factory函数进行优化,以下是代码

`def ts_comp_factory(op, field, x, factor, paras): output = [] # 如果 x 是字符串，则包装成列表（注意：如果 x 本身已是列表则不影响） if isinstance(x, str): x = [x] l1, l2 = x, paras comb = list(product(l1, l2)) for day, para in comb: # 使用 %s 格式符来处理 day，这样无论是数字还是字符串都能正确格式化 if isinstance(para, float): alpha = "%s(%s, %s, %s=%.1f)" % (op, field, day, factor, para) elif isinstance(para, int): alpha = "%s(%s, %s, %s=%d)" % (op, field, day, factor, para) else: alpha = "%s(%s, %s, %s=%s)" % (op, field, day, factor, para) output.append(alpha) return output`

调用时直接传值就可以
- [code_template] `ts_comp_factory(op, field, x, factor, paras): output = [] # 如果 x 是字符串，则包装成列表（注意：如果 x 本身已是列表则不影响） if isinstance(x, str)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
