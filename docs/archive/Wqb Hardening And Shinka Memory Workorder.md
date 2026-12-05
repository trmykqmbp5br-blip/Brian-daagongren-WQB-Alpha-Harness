# WQB Alpha Harness 加固与反路径依赖记忆闭环施工单（基于 `68ee2fa`）

> 目标：在严格遵守 `REFACTOR_BLUEPRINT.md`（`core/` 无状态纯函数 + 薄门面 + 零重依赖 + 单一人工提交入口）的前提下，一次性堵死逐行审查发现的 P0/P1 防幻觉与权限漏洞，并将 ShinkaEvolve（arXiv:2509.19349v1）消融实验验证有效的 **复用衰减公式** 与 **本地确定性新颖度拒采** 真正焊进活跃主链路，彻底消除「说了但没调用」的孤岛代码。

## 一、审计基准与主链路边界

静态导入图分析显示，以 `wqb_harness.cli`、`daemon_scheduler`、`web.app` 为入口时，当前真正运行的活跃主链路仅由 9 个文件构成：

`cli.py` → `ast_sandbox.py` → `sim_runner.py` → `ledger_digest.py` → `quality_gate.py` → `skeptic_gate.py` → `confirmation_desk.py` + `state_gov.py` + `brief.py`

以下模块当前在主链路中**完全不可达**（禁止继续向孤岛堆叠功能，本次仅复活 `core/expr_shape.py` 并接回主链路）：
- `core/expr_shape.py`（本次复活并接线）
- `core/memory_graph.py`（仅被不可达的 `pipelines/delta_distiller.py` 调用，保持冻结不扩写）
- `pipelines/` 下 25+ 个历史流水线模块（`hypothesis_compiler`、`delta_distiller`、`diversification_radar`、`auto_evolve_payout` 等，不纳入本单）

### 待修复漏洞总览（代码级实证）

| 编号 | 级别 | 问题摘要 | 涉及文件与行号 |
| :--- | :--- | :--- | :--- |
| V1 | P0 | `precheck` / `sim` 默认 `mode="probe"`，不传 `--mode explore` 即可绕过全部探索配额、历史骨架去重与防刷屏校验 | `cli.py:213, 253, 266`、`ast_sandbox.py:303, 381, 424` |
| V2 | P0 | `ast_sandbox.py` 未传 `storage`，而 `expression_gate.py:381` 判 `if storage is not None:`，导致裸 VECTOR 拦截与 90 天禁用表在主链路 0 次执行 | `ast_sandbox.py:362`、`core/expression_gate.py:350, 381` |
| V3 | P0 | `dataset_snapshots` 缺失或未完整同步时，`catalogue` 被静默置空并放行（fail-open），AI 编造字段可直接过闸 | `core/expression_gate.py:368-376` |
| V4 | P0 | `precheck_repair_max_rounds` 与 `precheck_repair_max_gap_pct` 仅存在于配置与文档，全仓 0 行代码读取 | `settings.yaml:155-156`、`ast_sandbox.py` |
| V5 | P0 | `sim_runner` 单赛道 `max_legs` 默认为 0（不限），且 AI 传 `--max-legs 999` 可当场调高预算；`max_polish_legs_per_seed` 无人校验；`_read_budget/_write_budget` 重复两遍 | `sim_runner.py:146-159, 220-231` |
| V6 | P0 | `kb_append` 轻信入参手填 `fail_count/pc` 或任意非空 `--human-review`，不回读磁盘审计；`verified_skeletons.md` 无去重与容量上限（`S13` 已重复追加） | `state_gov.py:397-429`、`verified_skeletons.md` |
| V7 | P0 | 确认台五维健康卡有 4 维直读未签名 JSON/TSV，AI 直接改写文件即可伪造 `submit_enabled=True` | `confirmation_desk.py:175-210` |
| V8 | P1 | 确认台 `_pc_sc_dimension()` 写死 `pc_hard_max(cfg)`（0.70），未对 PPA 通道执行 PPAC 阈值（0.50） | `confirmation_desk.py:72` |
| V9 | P1 | `skeptic_gate` 可由主 Agent 自己编造 JSON 自签，`exhaustion` 模式的 5 维证据与词表纯靠 AI 自填 | `skeptic_gate.py:132-215`、`state_gov.py:509-545` |
| V10 | P1 | 探索批硬锁 `min_templates >= 5`（62.5% 强制套旧模板）且 `source` 为 AI 自填字符串，是路径依赖的直接制度根源 | `AGENTS.md:44`、`wqb-generator/SKILL.md:15`、`ast_sandbox.py:250-254` |
| V11 | P1 | `update_campaign_counters()` 仅挂在手动 CLI 上，全仓无自动调用，防死磕冷却易漏调失效 | `state_gov.py:263, 493` |

---

## 二、Phase 1：P0 安全与防幻觉止血（优先执行，5 个文件）

### T1.1 封死 `mode="probe"` 绕过探索闸门（修 V1）
- **修改文件**：`wqb_harness/cli.py`、`wqb_harness/ast_sandbox.py`
- **具体改动**：
  1. 在 `cli.py` 的 `sim` 子命令中，若 `--live` 为真且 `mode == "probe"`：
     - 仅允许草稿表达式数量 `<= 2`（轻量单点探针），超过 2 条直接 fail-closed 报错：`live simulation with >2 expressions requires --mode explore or --mode repair`。
  2. `cli.py` 的 `precheck` 子命令保留 `--mode` 可选值 `probe|explore|repair`，但当 `len(expressions) > 2` 且 `mode == "probe"` 时在 stdout 明确打印 `WARN: probe token cannot be used for live multi-sim (>2 exprs); use --mode explore|repair`。

### T1.2 打通裸 VECTOR 拦截、90 天禁表与字段目录 fail-closed（修 V2、V3）
- **修改文件**：`wqb_harness/core/expression_gate.py`、`wqb_harness/ast_sandbox.py`
- **具体改动**：
  1. `check_expression()` 新增参数 `strict_catalogue: bool = False`。
  2. 将 `core/expression_gate.py:381` 的 `if storage is not None:` 改为 `if _sm is not None:`，使裸 VECTOR 检查（`_find_bare_vector_fields`）与 90 天禁用表检查（`_sm.check_fields_allowed`）在 `wqb precheck` 与 `wqb sim` 两条主路径上全部生效。
  3. 当 `gc.validate_fields and used_fields` 且 `catalogue` 为空时：
     - 若 `strict_catalogue=True`，直接向 `errors` 追加：`field catalogue not synced for {region}/{delay}/{universe}; run 'uv run wqb state sync-fields' first`（fail-closed）；
     - 若 `strict_catalogue=False`（仅限离线单测或 `dry-run`），向 `warnings` 追加同步缺失告警，禁止静默跳过。
  4. `ast_sandbox.py::precheck_batch()` 增加 `strict_catalogue: bool = False` 并透传 `storage=history_storage` 与 `strict_catalogue=strict_catalogue` 给 `check_expression()`；在 `cli.py`（`mode in ("explore", "repair")`）与 `sim_runner.py`（`live=True`）默认开启 `strict_catalogue=True`。

### T1.3 封死预算默认关闭与 AI 自提上限漏洞（修 V5）
- **修改文件**：`wqb_harness/sim_runner.py`、`wqb_harness/config/settings.yaml`
- **具体改动**：
  1. 在 `settings.yaml -> simulation` 增加默认赛道硬上限：`default_track_max_legs: 40`、`default_max_polish_legs_per_seed: 8`。
  2. 删除 `sim_runner.py:220-231` 处重复的第二段 `_read_budget/_write_budget` 逻辑，统一封装为 `_enforce_track_budget(camp, incoming_legs, *, max_legs, cfg)`：
     - 若 `CURRENT.json` 尚未初始化 `budget.max_legs`，取 `min(max_legs, default_track_max_legs)`（未传 `max_legs` 时直接取 `default_track_max_legs`，永不为 0）；
     - 若 `CURRENT.json` 已有 `existing_max > 0` 且调用方传入更大的 `max_legs`，**拒绝放大**（保留 `existing_max` 或直接报错 `BUDGET_ESCALATION_FORBIDDEN`），只允许收紧；
     - 在 `mode == "repair"` 时校验单父代精修腿数不超过 `max_polish_legs_per_seed`。

### T1.4 落地 `repair` 模式轮次与近门阈值约束（修 V4）
- **修改文件**：`wqb_harness/ast_sandbox.py`、`wqb_harness/cli.py`
- **具体改动**：
  1. `precheck_batch()` 在 `mode == "repair"` 时接收可选 `campaign_dir: str | Path | None = None`（`cli.py` 新增 `--campaign` 并在 `repair` 模式下校验）。
  2. 读取 `settings.yaml -> expression_gate` 中的 `precheck_repair_max_rounds`（默认 3）与 `precheck_repair_max_gap_pct`（默认 10.0）：
     - 若 draft 中携带 `parent_alpha_id`，从 `campaign_dir/alpha-index.tsv` 统计该父代骨架已进行的 `repair` 次数，达到上限直接拒签；
     - 校验父代主指标距过门阈值的差距不超过 `precheck_repair_max_gap_pct`（如 Sharpe 距门槛差距 > 10% 不允许走 `repair`，强制退回 `explore`）。

### T1.5 修复确认台 PPA 通道阈值错配（修 V8）
- **修改文件**：`wqb_harness/confirmation_desk.py`、`wqb_harness/core/corr_policy.py`
- **具体改动**：
  1. 在 `core/corr_policy.py` 确认/暴露 `ppac_hard_max(cfg)`（默认 `0.50`，若已存在直接复用）。
  2. `confirmation_desk.py::_pc_sc_dimension()` 读取该 alpha 的通道标识（优先 `audits/prodcorr_<id>.json["channel"]`，回退 `row.get("channel")` 或 `audits/screen_<id>.json["channel"]`）：
     - 当通道为 `PPA` 时，`pc_limit = ppac_hard_max(cfg)`；否则走 `pc_hard_max(cfg)`。

---

## 三、Phase 2：Shinka 进化记忆闭环 + 审计防篡改（6 个文件，零新孤岛）

核心设计原则：**不引入向量库、不引入 LLM 新颖度裁判、不维护多表同步状态机**；全部用无状态纯函数从 `alpha-index.tsv` 磁盘事实实时派生，直接接进 `brief`、`precheck`、`desk` 与 `kb-append` 四个必经节点。

### T2.1 复活 `core/expr_shape.py`：实现 Shinka 衰减景观视图并接进 `brief.py`（修 V11）
- **修改文件**：`wqb_harness/core/expr_shape.py`、`wqb_harness/brief.py`
- **核心公式**（来自 ShinkaEvolve 消融唯一高性价比机制）：
  $$w_i = \frac{s_i}{1 + N_W(P_i)}$$
  其中 $s_i$ 为历史骨架基础表现分（`rank_score` 或 `sharpe * fitness`），$N_W(P_i)$ 为该结构骨架/桶在最近 $W$ 批（默认 `window_batches=10`）中的复用次数。
- **新增纯函数签名（`wqb_harness/core/expr_shape.py`）**：
  ```python
  def compute_memory_landscape(
      index_rows: list[dict[str, str]],
      *,
      window_rows: int = 80,
      max_per_bucket: int = 2,
      cooldown_zero_batches: int = 3,
      expected_buckets: tuple[str, ...] = (
          "1f/flat/raw",
          "2-3f/ts/xsec",
          "2-3f/ts/grp+xsec",
          "4-5f/flat/grp",
          "4-5f/ts/grp+xsec",
      ),
  ) -> dict[str, Any]:
      """从 alpha-index.tsv 派生衰减推荐视图、空桶清单与滑动窗口冷却桶。

      返回:
        {
          "memory_top": list[dict],          # 按 bucket 每桶<=max_per_bucket，按 score/(1+N) 降序
          "bucket_counts": dict[str, int],   # 近 window_rows 内各桶计数
          "empty_buckets": list[str],        # 0 覆盖或最薄的探索空桶
          "cooldown_buckets": list[str],     # 连续 >=cooldown_zero_batches 批 0-pass 的桶（自然随窗口滑出遗忘）
          "hot_skeletons": dict[str, int],   # 近期高频骨架计数（供 precheck 过热拒采）
        }
      """
  ```
- **接入 `brief.py`**：
  - `build_brief()` 读取当前 campaign 的 `alpha-index.tsv`，调用 `compute_memory_landscape()`；
  - `render_brief()` 追加最多 3 行紧致输出（总行数保持 `<= 25`）：
    - `memory_top=<bucket:alpha_id(w=...) ...>`
    - `explore_gaps=<empty_buckets top 3>`
    - `cooldown_buckets=<cooldown_buckets>`（非空时输出）
  - 彻底取代依赖人工手调的 `update_campaign_counters()` 冷却路径（旧函数保留兼容，但主循环以磁盘派生为准）。

### T2.2 解除「5 模板硬绑定」并接入 AST 多样性硬门与 Shinka 本地拒采（修 V10）
- **修改文件**：`wqb_harness/core/optimization_guard.py`、`wqb_harness/ast_sandbox.py`、`wqb_harness/config/settings.yaml`、`AGENTS.md`、`.agents/skills/wqb-generator/SKILL.md`
- **新增纯函数签名（`wqb_harness/core/optimization_guard.py`）**：
  ```python
  def evaluate_explore_batch_diversity(
      expressions: list[str],
      *,
      delay: int = 1,
      known_template_skeletons: set[str] | None = None,
      cooldown_buckets: set[str] | None = None,
      hot_skeleton_counts: dict[str, int] | None = None,
      max_template_ratio: float = 0.50,
      max_bucket_share: float = 0.50,
      min_non_frequent_expr_ratio: float = 0.30,
      min_distinct_themes: int = 2,
      max_skeleton_recent_reuse: int = 4,
  ) -> dict[str, Any]:
      """确定性 AST 探索批次多样性与本地新颖度拒采闸门。

      硬规则（仅 explore 模式生效）:
        1. 模板占比由 AST 骨架比对 known_template_skeletons 判定（不再轻信 AI 手填 source 字段），上限 <= max_template_ratio；
        2. 单 expression_shape()["bucket"] 占比 <= max_bucket_share；
        3. 至少 min_non_frequent_expr_ratio 比例的表达式包含不在 FREQUENT_OPERATORS 内的有效算子；
        4. 整批覆盖 THEME_OPERATORS 主题数 >= min_distinct_themes（len(expressions) < 4 时放宽为 >= 1）；
        5. Shinka 本地拒采：命中 cooldown_buckets 或最近复用次数 >= max_skeleton_recent_reuse 的骨架直接拒签。
      """
  ```
- **同步宪法与技能解耦**：
  - `AGENTS.md:44` 与 `.agents/skills/wqb-generator/SKILL.md:15`：将「模板 ≥5 + 原创 ≥3」修改为「**模板 ≤4（AST 骨架实测 ≤50%）+ 原创/空桶探索 ≥4，且覆盖 ≥2 算子主题、≥30% 含非高频算子**」，同时确认根 `AGENTS.md` 仍严格 `<= 18,432 B`、技能文件 `<= 100` 行。
  - `settings.yaml -> expression_gate`：新增 `precheck_explore_max_template_ratio: 0.50`、`precheck_explore_max_bucket_share: 0.50`、`precheck_explore_min_non_frequent_ratio: 0.30`、`precheck_explore_min_distinct_themes: 2`、`precheck_explore_max_skeleton_reuse: 4`。

### T2.3 统一 `audits/*.json` 本地 HMAC 签名与 `skeptic_gate` 磁盘溯源（修 V7、V9）
- **修改文件**：`wqb_harness/core/task_exchange.py`、`wqb_harness/quality_gate.py`、`wqb_harness/robustness_audit.py`、`wqb_harness/skeptic_gate.py`、`wqb_harness/confirmation_desk.py`、`wqb_harness/state_gov.py`
- **具体改动**：
  1. 在 `core/task_exchange.py` 复用 `.state/precheck_secret`（与 `precheck_token.py` 共享同一只读密钥），新增两个 20 行纯函数：
     - `write_signed_audit(path: Path, payload: dict[str, Any]) -> Path`：写入 canonical JSON 并附 `_hmac`；
     - `verify_signed_audit(path: Path) -> tuple[bool, dict[str, Any] | None, str]`：验签失败返回 `(False, None, "audit_hmac_mismatch")`。
  2. `quality_gate.py`（`screen / end-gate / selfcorr / prodcorr`）与 `robustness_audit.py` 落盘 `audits/*.json` 时全部改走 `write_signed_audit()`。
  3. `confirmation_desk.py::build_health_card()` 读取 `screen / end-gate / selfcorr / prodcorr / robust` 全部走 `verify_signed_audit()`；任何验签失败或缺失（包括尝试只靠手改 `alpha-index.tsv` 绕过 `screen_<id>.json`）一律判 `REJECT`，禁用 `submit_enabled`。
  4. `skeptic_gate.py::pack_skeptic()` 与 `state_gov.py`：
     - `readiness` 模式强制从已验签的 `audits/` 文件读取 `checks / self_corr / prod_corr / robust`，废除命令行手填数值入口；
     - `exhaustion` 模式的 5 维探索覆盖证据强制由 `alpha-index.tsv` 统计生成（数据集数、算子集、结构桶数、总腿数），禁止仅凭 AI 自填词表通过。

### T2.4 收紧 `kb_append` 证据溯源与 `verified_skeletons.md` 防膨胀（修 V6）
- **修改文件**：`wqb_harness/state_gov.py`
- **具体改动**：
  1. `kb_append("verified-skeletons", ...)` 废除直接读取 `record["fail_count"]` / `record["pc"]` 与任意非空 `--human-review` 放行的逻辑；改为强制要求提供 `alpha_id` 与 `campaign_dir`，内部调用 `confirmation_desk.build_health_card(alpha_id, campaign_dir)`，仅当 `card["submit_enabled"] is True` 时允许追加。
  2. 追加前提取表达式的 `expression_structural_skeleton()` 与 `expression_shape()["bucket"]`：
     - 若 `verified_skeletons.md` 中已存在相同骨架（避免再次出现双条 `S13`），直接拒收并返回明确提示；
     - 为 `verified_skeletons.md` 增加硬字节上限（例如 `SKELETONS_MAX_BYTES = 24 * 1024`），并纳入 `check_kb()` 校验。

---

## 四、验收测试矩阵与回归命令

每项改动必须配齐确定性 `pytest` 单测，全部通过后方可合并：

| 测试文件 | 必测场景 |
| :--- | :--- |
| `tests/test_p0_gates_hardening.py` | 1) `sim --live` 未传 `--mode explore` 且表达式 >2 条必拒；2) `precheck` 无显式 `storage` 时仍能拦截裸 VECTOR 与 90 天禁用字段；3) `strict_catalogue=True` 且缓存未全量同步时拒签；4) `--max-legs` 无法调高已有预算；5) `repair` 超 3 轮拒签；6) PPA 通道 `prod_corr=0.62` 在确认台判 `REJECT` |
| `tests/test_shinka_memory_landscape.py` | 1) 同桶 10 条高分因子按 `max_per_bucket=2` 封顶；2) `use_count=3` 的高分骨架按 `score/(1+N)` 自动排到低复用新骨架之后；3) 连续 3 批 0-pass 桶进 `cooldown_buckets`，滑出 `window_rows` 后自动解除 |
| `tests/test_explore_diversity_gate.py` | 1) 全高频算子批次被拒；2) 单桶占比 >50% 被拒；3) 旧模板骨架占比 >50%（哪怕 AI 把 `source` 标成 `original`）被拒；4) 命中冷却桶或过热骨架被拒；5) `mode="repair"` 不受探索多样性拦截 |
| `tests/test_signed_audits_and_kb.py` | 1) 手改 `audits/screen_<id>.json` 或 `prodcorr_<id>.json` 任意 1 字节，确认台 `submit_enabled` 变 `False`；2) `kb_append("verified-skeletons")` 伪造 JSON 或空传 `--human-review` 必拒；3) 重复骨架追加 `verified_skeletons.md` 必拒 |

### 全仓验收命令（逐条必须 exit 0）
```bash
uv run pytest -q
uv run wqb state check-constitution
uv run wqb state check-kb
uv run wqb brief --region USA
```

---

## 五、施工红线（不可违背）

1. **严禁破坏 `REFACTOR_BLUEPRINT.md` 分层契约**：所有阈值、衰减、多样性与签名规则只写在 `wqb_harness/core/` 无状态纯函数内，顶层模块只做编排与 I/O。
2. **严禁触碰单一提交入口红线**：`wqb_harness/pipelines/alpha_submitter.py::submit_authorized_alphas` 仍为唯一提交函数，任何 CLI/自动化模块不得引用。
3. **严禁引入重型依赖**：不引入向量库、不新增外部 pip 包、不调用 LLM 做新颖度裁判。
4. **严禁扩写孤岛模块**：不改动 `core/memory_graph.py` 和 `pipelines/` 下未接入主链路的旧模块，避免继续制造死代码。
