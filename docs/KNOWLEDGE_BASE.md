# 知识库（KB）—— 独立工具 + 工作流接入点

> 说明 KB 的定位、两条拉取通道、每周自动刷新机制，以及它在挖矿工作流中的唯一耦合点。

## 一、定位：独立工具，不是工作流的一部分

KB 可以完全脱离挖矿流程单独运行；挖矿流程停了，KB 照常灌库/检索。
反之 KB 空了，挖矿也能跑，只是失去「失败症状 → 处方」的兜底。

独立工具层（可单独执行）:

- uv run wqb kb status                     # 库存盘点（Layer1/Layer2 条数）
- uv run wqb kb sync --source-dir DIR      # 灌库：导入 + 清洗
- uv run wqb kb sync-weekly                # 每周刷新（未到点自动 no-op）
- uv run wqb kb search "<query>"           # 检索（4 列 TSV 摘要）
- uv run wqb kb get <item_id> --lines A:B  # 切片读正文（<=120 行）

唯一接入点（工作流只在这里调用）:

- kb_store.retrieve_for_symptom()            （进程内调用）
  - pipelines/symptom_optimizer.py           —— 症状手术取处方
  - pipelines/auto_evolve_payout.py          —— 自动演进取处方
- Agent 直接读取（CLI 控制平面）
  - wqb kb search "<query>" --top 7 --explore 3   —— wqb-research 检索摘要表
  - wqb kb get <item_id> --lines 1:80             —— 定点读正文
  - wqb kb get canonical/<file>.md --lines 1:80   —— 读 Layer 1 定版知识

## 二、数据分层

| 层 | 内容 | 入库 git | 说明 |
| :--- | :--- | :--- | :--- |
| Layer 1 | knowledge/canonical、knowledge/templates、kb/rules、kb/decision_trees、dead-paths.md | 是 | 静态定版知识，随代码走 |
| Layer 2 | wqb_harness/kb/external/kb_index.db（FTS5） | 否（.gitignore:18） | 需自行灌库，当前 9,421 条 |

检索路由：**Layer 1 优先**；命中数低于 layer2_fallback_min_layer1（默认 2）时才回退 Layer 2。
因此常见症状（PROD_CORRELATION 等）由 Layer 1 解答，冷门症状（DENSIFY / UNITS / DATA_DIVERSITY）自动走论坛语料。

## 三、两条拉取通道

### Channel A：网络拉取（需要外部 CLI）

先安装外部工具，再执行同步：

- uv pip install git+https://github.com/untuitivist/wqb_cli.git
- uv run wqb kb sync-weekly --force   # 走网络通道：拉取 → 导入 → 清洗

- 依赖外部 wqb_cli（非本项目），从 baseline 起就是既有依赖。
- 安装：uv pip install git+https://github.com/untuitivist/wqb_cli.git（当前 0.6.3）。
- 注意：wqb-cli 与本项目的 console script 同名（都叫 wqb）。若两个都装，
  后装的会覆盖前者。本项目通过**发行包元数据**解析外部工具并用
  python -m wqb_cli 调用，因此不受同名入口影响。若 wqb 命令被覆盖，
  执行 uv pip install -e . --no-deps 可恢复本项目入口。
- 登录：config init → config set auth.email → config set-secret auth.password → auth login
  （凭据取自 settings.yaml 的 auth.credentials_file，密码存 keyring，不写仓库）。
- 未安装时不报错，返回安装指引并跳过。
- 外部调用带 600s 超时（knowledge_base.sync_cli_timeout_s），不会阻塞守护进程。
- 自我保护：_resolve_cli_binary 会拒绝把本项目自己的 wqb 启动器当作外部 CLI，
  避免 wqb auth login 递归调用自身而永久挂起。

### Channel B：本地导入（推荐，无外部依赖）

- uv run wqb kb sync --source-dir "G:/我的云端硬盘/kb_drive_export_gdocs"

- 支持 .md / .json / .sqlite。
- 论坛导出带 YAML frontmatter 时，保留真实 item_id / title / votes / tags。
- 天然幂等：已存在的 item_id 会跳过。

## 四、拉取 → 清洗 → 灌库 的联动

`sync` 的两种模式都是**一步到位**的：

| 模式 | 动作链 |
| :--- | :--- |
| Channel A（网络） | sqlitecom sync（增量落 community.db）→ 导入 FTS5 → 清洗 |
| Channel B（本地） | 导入目录内 .md/.json/.sqlite → 清洗 |

关键点：网络拉取只把数据写进 `kb/external/community.db`，而 `kb search` 读的是
`kb/external/kb_index.db`。两者是不同的文件，所以**拉完必须再导入一次**，
否则检索看不到新帖子。本版在 run_weekly_sync 里补上了这一步：

```
manager.sync(auto_clean=True)          # 拉取 + 清洗
    ↓
manager.import_sqlite_file(db)          # community.db → kb_index.db（幂等 upsert）
    ↓
manager.auto_clean_community_corpus()   # 清洗新入库条目
```

增量性：sqlitecom sync 自带分页游标，重复执行只拉新帖；import_sqlite_file 用
`ON CONFLICT(item_id) DO UPDATE`，重复导入只更新不重复。

## 五、每周自动刷新（本版新增）

背景：该功能原先写在 pipelines/planner.py，而 planner 只被历史兼容入口 harness_cli daemon 调用。
真实入口 start_daemon.bat -> wqb daemon 走的是 daemon_scheduler.plan_slots()，从不经过 planner，
因此三个 kb_sync_weekly_* 配置项长期是**无人读取的死配置**。

现在改为控制平面实现（wqb_harness/kb_weekly.py）。配置位于 settings.yaml 的 daemon 段：

- kb_sync_weekly_enabled: true   # 总开关
- kb_sync_weekday: 0             # 0=周一（Python weekday），北京时间
- kb_sync_hour: 2                # 02:00 Asia/Shanghai

执行方式：start_daemon.bat 每轮先调一次 kb sync-weekly（该行位于 :loop 与 daemon 调用之间）。
未到点直接 due=False 退出（一行输出，零副作用），因此每 30 秒一轮也无所谓。

判定是纯函数：kb_weekly.is_due(now, last_run, weekday, hour)

- 输入只有「当前时间 + 上次执行时间」，无网络、无副作用，可确定性测试
- 时区固定 Asia/Shanghai（与配置注释一致），不受主机时区影响
- 上次执行时间持久化在 daemon_state 表的 last_kb_sync 键

手动触发：

- uv run wqb kb sync-weekly                            # 到点才跑
- uv run wqb kb sync-weekly --force                    # 忽略计划，立即跑
- uv run wqb kb sync-weekly --source-dir DIR --force   # 指定本地语料并立即跑

## 六、fail-closed 约定

| 情况 | 行为 |
| :--- | :--- |
| Layer 2 为空 | kb search 退出码 3（不是静默 hits=0）；kb status 退出码 1 并提示灌库命令 |
| 查询无匹配 | 退出码 4 |
| 外部 CLI 未安装 | 返回安装指引，退出码 0（不算失败，因为可走 Channel B） |
| 同步抛异常 | ok=False，不写 last_kb_sync，下轮会重试 |

## 七、当前状态（2026-12-04）

运行 uv run wqb kb status 应显示：layer1 files=6，layer2 items=9421。

语料来源：Google Drive 的 kb_drive_export_gdocs 目录（9,421 篇唯一论坛帖子，41 MB，带 frontmatter）。

注意：notebooklm/ 下的 2,993 篇是旧子集；仓库内 kb_drive_export/ 是空目录且为导出产物目录，
两者均非语料源。
