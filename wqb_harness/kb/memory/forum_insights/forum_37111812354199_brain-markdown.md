---
title: "BRAIN平台操作符大全 markdown 文件"
type: forum_insight
permalink: memory/forum_insights/forum_37111812354199_brain-markdown
item_id: 37111812354199
votes: 0
tags: [forum, general]
---

# BRAIN平台操作符大全 markdown 文件

## Observations
- [summary] # BRAIN平台操作符大全

## 概述

本文档详细介绍了WorldQuant BRAIN平台支持的所有操作符（Operators），包括算术运算符、逻辑运算符、时间序列运算符、截面运算符、分组运算符等。这些操作符是构建Alpha表达式的核心工具，理解它们的用法和策略应用对于开发高质量的Alpha至关重要。

## 数据类型说明

在BRAIN平台中，数据主要分为三种类型：Matrix（矩阵）、Vector（向量）和Group（分组）。理解这些数据类型对于正确使用操作符至关重要。

### Matrix（矩阵）数据类型

**定义**: 二维数据表，通常表示多只股票在多个时间点的数据。例如，一个N×T矩阵表示N只股票在T个时间点的收盘价。

**特点**:

- 行代表股票，列代表时间点

- 大多数常规数据字段都是矩阵类型

- 可以直接使用大多数操作符进行处理

**示例**: `close`（收盘价矩阵）、`volume`（成交量矩阵）

### Vector（向量）数据类型

**定义**: 一维数组，表示单只股票的多个值或多个股票的单个值。在BRAIN平台中，向量通常指包含多个值的字段，如过去多个季度的财务数据。

**重要规则**: **向量数据必须先用vec_开头的运算符处理，将其转换为matrix类型**才能参与其他运算。

**处理流程**:

1. 识别向量数据字段（通常包含多个值）

2. 使用`vec_sum`、`vec_avg`等vec_开头的运算符进行聚合

3. 将向量数据转换为matrix类型后才能参与其他运算

**关键区别**:

- **Matrix类型**: 可以直接使用，参与各种运算

- **Vector类型**: 不能直接使用，必须先用vec_开头的运算符转换为matrix类型

**示例**:

- `past_4_quarters_revenue`（过去4个季度营收向量）

- 正确用法: `vec_avg(past_4_quarters_revenue)` → 转换为matrix类型，可以参与后续运算

- 错误用法: 直接使用`past_4_quarters_revenue`参与算术运算（会导致错误）

### Group（分组）数据类型

**定义**: 分类变量，用于将股票分成不同的组别。例如行业代码、国家代码、市值分层等。

**特点**:

- 通常是整数或字符串类型的分类变量

- 不能直接参与算术运算

- 主要用于分组运算符（group_前缀）的分组依据

**示例**: `industry`（行业代码）、`country`（国家代码）、`bucket(cap, 10)`（市值分层）

### 数据类型转换规则

1. **向量→矩阵**: 必须使用vec_开头的运算符（`vec_sum`、`vec_avg`等）将向量数据转换为矩阵类型

2. **分组→使用**: 只能作为分组运算符的第二个参数，不能直接参与算术运算

3. **矩阵→使用**: 可以直接参与大多数运算，无需特殊转换

4. **混合运算**: 确保数据类型兼容，vector类型必须先用vec_运算符转换为matrix类型后才能参与运算

## Alpha类型说明

### REGULAR Alpha

用于构建Regular Alpha。表达式的核心是返回一个代表对每只股票评分的数值向量。

### SELECTION Alpha

仅用于Super Alpha的选股表达式。结果必须是一个布尔值或数值权重，用于筛选股票池。
- [code_template] `vec_avg(past_4_quarters_revenue)`
- [code_template] `bucket(cap, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
