---
title: "fast2python关于复现fast op分享"
type: forum_insight
permalink: memory/forum_insights/forum_41655567026967_fast2python-fast-op
item_id: 41655567026967
votes: 0
tags: [forum, self_correlation]
---

# fast2python关于复现fast op分享

## Observations
- [summary] python alpha最大的价值确实不是等价实现fast，但这是新手最容易起步的，当fast2python能得心应手后才更容易探索高阶应用。

虽然论坛有很多关于fast2python的文章，但好像都不太涉及最基础的问题，如果连op的python版等价替换都做不到，fast2python的根基无从谈起。而且只有等价实现出fast op，才算完全吃透这个op，有了python的等价替换对于op的各种性质和等价公式也更容易推导。
比如f(-x)和f(x)的关系, f(x, y)和f(y, x)的关系, f(x)和g(x)有多相似，f(x)是否可以写成h(g(x))等。用上这些性质可以减少无效回测，优化op used和op per。

最好是用AMR或MEA这种回测快的来验证，CHN虽然回测也快，但相同的fast2python在AMR相关性有0.99，但在CHN可能就几乎不相关，可能是CHN信号加负号后不是x轴对称的。

首先是如何判定python op的等价替换是否是对的，自然就是对比fast to python后的指标和相关性，但即使是returns裸字段也无法完全等价，不过相关性有0.999，所以用相关性判断是最方便的，我都是回测完后加到Alpha Lists里对比Inner Corr，也就是全局相关性，对于验证等价来说比只对比4年相关性更精确。

我是把python alpha的官方文档，所有操作符和几个op等价实现的案例丢给AI，但AI给的第一版真正等价的很少，大部分都要改。有些等价不太容易实现，比如ts_entropy, ts_quantile(x, driver = cauchy)等，除去+-*/^, abs, tanh等Arithmetic操作符,我目前验证过的也就50个左右，有些可能也容易等价，只是还没验证到。

本来ts_delay(returns, 0)fast2python就不完全等价，delay的天数越大，相关性就越低, delay10还有个0.994，到delay21就只有0.9381，delay63更是只有0.759,搞不懂这是系统bug还是python alpha故意这么设计的，所以验证时序类的op时最好验证10天内的，我一般就验证到5天。反过来说如果fast的pc或表现过不去且ts_op的天数比较大，不妨试试fast2python说不定有惊喜。

就算已经等价实现了，但python op的扩展度和性能可能还能优化，像ts_sum这种

`def ts_sum(x, d): return np.sum(x[-d:], axis=0)`

直接实现往往不是性能最优的，往往要通过store实现滑动窗口算法, 优化后

`import numpy as np from brain.alphas import alpha d = 1000 @alpha( data = ["returns"], store = [ {"name": "window", "dims": "xi"},  # 存储最近 d 天的数据 {"name": "window_sum", "dims": "i"},  # 当前窗口和 ], ) def f(data, store): x = data.returns[-1] if store.window is None: store.window = np.zeros((d, data.returns.shape[1])) store.window_sum = np.zeros(data.returns.shape[1]) # 获取最旧的一天（第 0 行） oldest = store.window[0] # 滑动窗口更新：减去最旧值，加上最新值 store.wi`
- [code_template] `ts_quantile(x, driver = cauchy)`
- [code_template] `ts_sum(x, d): return np.sum(x[-d:], axis=0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
