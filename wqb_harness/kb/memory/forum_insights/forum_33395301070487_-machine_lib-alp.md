---
title: "【代码优化】【服务器环境】当machine_lib遇上海量Alpha：从内存溢出到稳定运行的避坑指南"
type: forum_insight
permalink: memory/forum_insights/forum_33395301070487_-machine_lib-alp
item_id: 33395301070487
votes: 0
tags: [forum, general]
---

# 【代码优化】【服务器环境】当machine_lib遇上海量Alpha：从内存溢出到稳定运行的避坑指南

## Observations
- [summary] 原本的
machine_lib.py
的逻辑主要是先将所有的alpha生成，加入一个list。然后，会将这个list读入内存，然后再一批一批调用api去实现回测。
早期的时候，在本地PC因为性能较高，内存较大，没有发现什么问题。

可当我
将回测环境部署到云服务器的时候，问题就显现了。
大部分云服务器都是2C2G（2核芯2G内存），愿意花点钱就是4C4G的。相比较本地的PC性能差异就很大。此时如果你选择的
数据集字段较多
，或者探索alpha的空间较大，
服务器就会直接卡死。
原因就是，原来的machine_lib.py将所有的alpha list都一次性的读入内存。

2C2G（2核芯2G内存）的服务器挂个SSH的vscode后台都会卡。哈哈哈哈。不知道是不是jd服务器的问题。2C2G也不太容易上数据库消息队列啥的。后来我斥巨资（几十块）上了腾讯的4C4G。好太多了。vscode远程很流畅。（非广告，只是分享一下经验，仅供大家参考）

于是，我对machine_lib.py进行了修改。核心就是用
yield生成器
，一次用多少生成多少。这样就算最低配置的服务器2C2G，也不会出现，选字段多的数据集，就可能直接卡死的情况出现。这种技术路线从根本上解决了这个问题。

因为其实只有一阶主要可能涉及大量的alpha list的遍历，于是，以下是对
first_order_factory
这个函数的修改版本。（
注：因为我对machine_lib.py中有些函数参数进行了修改，所以你直接copy可能会报错。你只需要复制上去后，对报错的函数，根据你的machine_lib.py函数的参数进行删减修改即可
）

`def first_order_factory_generator(fields, region, uni, delay, ops_set): """ 这是一个生成器版本的 aalpha factory。 它不会一次性创建所有 alpha 字符串并存入列表， 而是使用 `yield` 关键字逐一生成它们，从而极大地节省内存。 """ days = [5, 31, 63, 152] netrs = ["COUNTRY", "INDUSTRY", "SUBINDUSTRY", "SECTOR"] for field in fields: # yield a single alpha string yield field for op in ops_set: if op == "ts_percentage": # yield from an iterable returned by the helper function yield from ts_comp_factory(op, field, "percentage", [0.5]) elif is_cross_op(op): n`
- [code_template] `ts_comp_factory(op, field, "percentage", [0.5]) elif is_cross_op(op)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
