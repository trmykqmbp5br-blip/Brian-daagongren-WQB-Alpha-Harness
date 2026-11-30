---
title: "使用 Cline + MCP 搭建 BRAIN 量化研究环境实战指南"
type: forum_insight
permalink: memory/forum_insights/forum_41256934986903_-cline-mcp-brain
item_id: 41256934986903
votes: 0
tags: [forum, general]
---

# 使用 Cline + MCP 搭建 BRAIN 量化研究环境实战指南

## Observations
- [summary] roocode插件最近一直调用不了MCP，不知道哪里问题，所以改为使用 Cline，整体上跟roocode还是很像的。

一、环境搭建

1. 安装 Cline（VS Code 插件）

在 VS Code 扩展市场搜索 "Cline" 安装即可。Cline 是一个开源的 AI 编程助手，支持自定义 MCP 服务器。

2. 配置 MCP 服务器

在 VS Code 设置中找到 `cline_mcp_settings.json`，添加 BRAIN MCP 服务器配置，跟roocode时的配置一样即可。

3. 验证连接

配置完成后，Cline 会自动加载 MCP 工具。你可以通过以下命令验证：

- `authenticate` - 登录 BRAIN 平台
- `get_datasets` - 查看可用数据集
- `get_datafields` - 查看数据字段

二、实际应用场景

场景1：快速数据探索

以前需要手动在平台上翻找数据集，现在直接让 Cline 调用 MCP 工具："帮我看看 USA EQUITY TOP3000 有哪些可用的数据集和字段"

Cline 会自动调用 `get_datasets` 和 `get_datafields` 工具，快速返回结果。

场景2：Alpha 表达式生成与模拟

可以用自然语言描述策略思路，让 Cline 生成 Alpha 表达式并提交模拟："创建一个基于动量因子的 Alpha，使用 ts_mean(close, 20) 和 ts_stddev(close, 20) 构建"

Cline 会生成表达式并调用 `create_simulation` 提交运行。

场景3：结果分析与优化

模拟完成后，可以分析结果并迭代优化："帮我查看这个 Alpha 的 PnL 和 yearly stats，分析一下哪里可以改进"

三、注意事项

1. __API Rate Limit__: BRAIN API 有每分钟5次的限制，批量操作时需要注意节奏
2. __数据安全__: 不要在公开配置中暴露密码，建议使用环境变量
3. __MCP 工具选择__: 优先使用专门的 MCP 工具（如 `create_simulation`），而不是手动构造 API 请求
- [code_template] `ts_mean(close, 20) 和 ts_stddev(close, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
