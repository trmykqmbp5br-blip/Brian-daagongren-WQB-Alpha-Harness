---
title: "【Community Leader - 因子构造】alpha表达式语法解析器"
type: forum_insight
permalink: memory/forum_insights/forum_36796179185943_-community-leader---alpha
item_id: 36796179185943
votes: 0
tags: [forum, general]
---

# 【Community Leader - 因子构造】alpha表达式语法解析器

## Observations
- [summary] 在AI生成alpha的过程中, 表达式的解析、校验越来越重要;

论坛已有正则表达式、ast解析表达式的方法, 但是有些局限性:

- 正则表达式难以处理复杂表达式, 难以覆盖所有情况

- python ast依赖正则表达式预处理为python代码, 同样存在上面的问题, 且无法区分reverse、subtract等

本文使用表达式解析器lark定义语法, 实现alpha表达式解析, 语法简洁, 逐步完善可以实现完备的解析能力

## 使用示例

```python

code = '''

g = industry;

-group_normalize(ts_mean(vec_choose(nws18_sse, nth=-1), 66), densify(g))

'''

# 假设您想调用的是 parse_fast_exp

result = parse_fast_exp(code)

print(result)

```

输出示例

```

{

"ops": [ //操作符

"densify",

"group_normalize",

"reverse",

"ts_mean",

"vec_choose"

],

"ops_count": 5,

"fields": [ //字段

"industry",

"nws18_sse"

],

"fields_count": 2,

"defined_vars": { //定义的中间变量

"g"

}

}

```

## 代码定义

```python

from lark import Lark, Transformer

# 语法定义

grammar = r"""

start: (assignment | expr_with_semicolon)*

assignment: NAME EQUAL expr SEMICOLON

expr_with_semicolon: expr SEMICOLON?

?expr: expr PLUS expr     -> binary_expr

| expr MINUS expr    -> binary_expr

| expr STAR expr     -> binary_expr

| expr SLASH expr    -> binary_expr

| expr EQEQ expr     -> binary_expr
- [code_template] `group_normalize(ts_mean(vec_choose(nws18_sse, nth=-1), 66), densify(g))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
