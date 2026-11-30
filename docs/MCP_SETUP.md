# MCP 服务器安装说明

旧目录 `D:\打工人` 里只有一个 MCP 服务器：`brain-mcp`（`platform_functions.py`，提供
`mcp_brain-api_*` 系列工具，用于实时查看平台数据/论坛）。它原本在旧项目的
`.mcp.json` / `.codex/config.toml` 里注册；MCP 服务器的注册由 DSH/IDE 管理，
不在本仓库代码的职责范围内，需要在 DSH 设置里添加。

## 在本会话启用

把下面这段加入 DSH 的 MCP 配置（设置 → MCP 服务器 → 添加），路径用你机器上的实际位置：

```json
{
  "mcpServers": {
    "brain-mcp": {
      "type": "stdio",
      "command": "cmd",
      "args": [
        "/c",
        "D:\\打工人\\.venv\\Scripts\\python.exe",
        "D:\\打工人\\platform_functions.py"
      ],
      "env": {
        "MCP_CONFIG_FILE": "D:\\打工人\\user_config.json",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8"
      }
    }
  }
}
```

> 注意：凭据文件仅被该 MCP 进程读取，永远不要把它或其中内容提交进仓库。

## 验证

启用后本会话应出现 `mcp__brain-mcp__*` 工具；调用任意 `mcp_brain-api_*` 能返回平台数据即成功。
