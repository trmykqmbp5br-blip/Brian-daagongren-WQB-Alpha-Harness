---
title: "初试Claude Code集成WorldQuant BRAIN MCP"
type: forum_insight
permalink: memory/forum_insights/forum_34864752260887_-claude-code-worldquant-brain
item_id: 34864752260887
votes: 0
tags: [forum, general]
---

# 初试Claude Code集成WorldQuant BRAIN MCP

## Observations
- [summary] 第一步：环境准备
1.1 Python环境要求
确保Python 3.10+已安装，这是cnhkmcp库的最低要求。

python --version
1.2 Claude Code安装
下载地址：
https://claude.ai/code
支持Windows、macOS、Linux系统

第二步：WorldQuant BRAIN MCP工具安装
2.1 安装cnhkmcp库
pip install cnhkmcp
如果遇到Python版本不匹配错误，请升级到Python 3.10或以上版本。

2.2 验证安装
python -c "import cnhkmcp; print('安装成功')"

第三步：Claude Code MCP配置
3.1 打开Claude Code MCP设置
启动Claude Code
进入Settings (设置)
选择Providers (提供商)
点击MCP Servers配置

3.2 添加BRAIN平台MCP服务器
在MCP配置中添加：

{
"mcpServers": {
"worldquant-brain-platform": {
"command": "python",
"args": [
"/path/to/your/local/cnhkmcp/untracked/platform_functions.py"
],
"descr
- [code_template] `ts_std_dev(income, 12) / abs(ts_mean(income, 12)))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
