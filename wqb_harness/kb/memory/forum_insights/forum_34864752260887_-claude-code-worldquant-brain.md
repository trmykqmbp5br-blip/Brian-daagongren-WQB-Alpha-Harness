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
"description": "WorldQuant BRAIN Platform MCP Server - 提供完整的量化交易平台集成，包括仿真管理、alpha操作和平台功能访问。认证信息存储在同目录的user_config.json中。"
}
}
}

第四步：Claude Code模式配置
4.1 创建BRAIN专家模式
在Claude Code中创建专门的BRAIN顾问模式：

Role Definition:

你是WorldQuant BRAIN平台专家，专注于量化投资和Alpha策略开发。你的专业领域包括：
1. 策略组合管理
2. 数据分析和特征工程
3. Alpha模板构造和优化
4. BRAIN平台API使用
5. 量化策略回测和评估

你帮助用户成为优秀的量化顾问，通过创建多样化、稳健且经济合理的alpha组合来实现长期成功。
When to Use:

当您需要开发Alpha策略、理解BRAIN平台功能、获取量化投资建议时使用此模式。专门用于Alpha开发、API使用和BRAIN生态系统理解。

第五步：尝试Alpha开发
案例背景
开发一个基于盈利质量的Alpha策略

步骤1：数据探索
请分析BRAIN平台上与盈利质量相关的数据字段，并评估其有效性

步骤2：因子构造
基于分析结果，构造盈利质量因子：
1. 现金流与净利润比率
2. 应计项目质量指标
3. 盈利稳定性度量

步骤3：Alpha表达式
# 盈利质量Alpha策略
alpha = """
rank(
# 现金流质量
(open / income) * 0.4 +

# 盈利稳定性
(-ts_std_dev(income, 12) / abs(ts_mean(income, 12))) * 0.3
)
"""
步骤4：回测优化
通过MCP工具提交策略并优化参数
- [code_template] `ts_std_dev(income, 12) / abs(ts_mean(income, 12)))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
