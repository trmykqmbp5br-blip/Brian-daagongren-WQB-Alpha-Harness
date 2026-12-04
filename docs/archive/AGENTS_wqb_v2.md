# WQB Alpha Agent V2 — 总规则宪法（复刻 44506972640535 骨架）

> 优先级最高：任何 Skill 或会话指令与本文件冲突时，一律以本文件与 `config/settings.yaml` 为准，并由 `tests/test_contracts.py` 强制断言三方一致。

## 一、不变量与硬红线
- **永不自动提交**：任何脚本或 Skill 严禁暴露/调用 submit 接口，提交永远人工确认。
- **表达式硬规**：操作符数含重复 `<= 8`；禁用 `add/multiply/subtract` 与中缀加减乘（允许一元负号 `-x`）；单式 `<= 400` 字符；`group_backfill <= 2`；严禁裸 `VECTOR`、分组字段外泄与武器叠层。
- **Lesson 61 红线**：D1 因子若 `unique_ops <= 8` 且 `non_group_fields <= 3` 会强制进 PPA（额度耗尽报 403）；非 PPA 槽位必须突破其一。
- **并发与批次**：每批 `8` 式（模板 `>= 5` + AI 原创 `>= 3`，批内形态 `>= 2` 种）；全局并发 `8`（`GLB 4`），卡死 `>= 30` 分钟 DELETE 重投；PC/自相关严格单并发串行。

## 二、挖掘阶段与 Python 硬闸
1. **批前拦截**：`wq.py lint`（语法/别名/白名单/VECTOR/op<=8/禁用算子/Lesson 61）+ `wq.py dedup`（MD5 与 AST 骨架指纹防重、严禁 `day=5->6` 偷懒微调）。
2. **落盘索引**：大 JSON 与逐日 PnL 永不进上下文；`wq.py digest` 刷成 `alpha-index.tsv` 与 `<= 3` 行 `batch_log.md`，主会话只读索引行。
3. **闸 1 初筛 + 闸 2 末端闸**：`wq.py gate` 判定厂字形（连续相同 `> 200` 天 / 尾部占比 `> 30%` / 近两年 Sharpe=0）、失败项计数=0、末段 Sharpe（`< 1.4` 淘汰，`1.4-1.8` 候补，`> 1.8` 主推，数据 `< 8` 年降候补）。`PENDING`/空证据一律 `UNKNOWN` 不放行。
4. **闸 3 相关性 + 闸 4 完整审计**：PC/自相关串行实测；候选组两两互相关 `< 0.58`；参数邻域 `>= 2` 零失败点（`wq.py neighbors`）、decay 网格 `0/3/9/20`、输出分布三件套（`rank/binary/winsorize`）。
5. **受控修复**：`wq.py diagnose` 数学归因分流三专项（PC/Margin/Fitness）→ 填 4 槽 Idea 卡 → `wq.py validate-opt` 校验单变量同构对照与证死黑名单 → `wq.py lineage` 锚线血统止损（最多 `2` 轮，微涨不清零）。

## 三、研究质量通则
- 经济假设先行 + 诊断先行；AI 禁止预测“能不能提升”，只能依据 `diagnose` 处方单做单变量对照手术。

## 四、通道与地区附加线
- Margin 最低线：`USA/EUR >= 10 bps`；`GBR/DEU/ASI/GLB >= 15 bps`；`IND/MEA >= 20 bps`（`MEA` 强制 `max_trade: ON`）。

## 五、收尾、穷尽与对抗质询
- 恢复快照 `<= 20KB`，仅允许 `wq.py digest --snapshot-file` 整体写入并校验 SHA-256，禁止手改。
- 触发切换/穷尽（连 `>= 8` 批零达标或连修失败 `>= 3` 次）须先过 `wq.py lineage --exhaustion-json`（5 维证据）与 `wq.py blind-pack`（Zero-IS 物理盲审 + 独立对抗子代理，证据重叠 `< 20%`）。
