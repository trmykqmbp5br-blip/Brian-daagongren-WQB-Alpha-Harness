# Decision Tree Structured Prescriptions (wq-alpha-research Curated)

> Parsed automatically alongside `kb/playbooks/` by `KBStore`. Edit or add `### [DT-...]` blocks freely.

### [DT-WQR-001] WEAK_SHARPE_WITH_POTENTIAL | 时序分位+子行业截面分位黄金组合
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: WEAK_SHARPE_WITH_POTENTIAL
- **Tactic Signature**: wqr_ts_rank_126_group_rank_subind
- **Operator Pattern**: `group_rank(ts_rank({x}, 126), subindustry)`
- **Evidence**: wq-alpha-research 黄金组合：先提取单股半年历史分位趋势，再在子行业内横向排位剥离行业噪音
- **Boundary**: 若 settings.neutralization 已为 SUBINDUSTRY，内层分组可改用 industry 或 sector

### [DT-WQR-002] LOW_SHARPE | 短长双窗口时序背离提纯
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_SHARPE
- **Tactic Signature**: wqr_dual_window_ts_zscore_diff
- **Operator Pattern**: `group_rank(ts_zscore({x}, 21) - ts_zscore({x}, 126), industry)`
- **Evidence**: 剥离静态水平偏差，聚焦近期相对中期的边际加速变化，提升信噪比
- **Boundary**: 适用于日频或月频更新字段；纯年报静态字段慎用 21 日短窗

### [DT-WQR-003] LOW_FITNESS | 目标换手自适应衰减优化
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_FITNESS
- **Tactic Signature**: wqr_target_tvr_decay_010
- **Operator Pattern**: `ts_target_tvr_decay({x}, lambda_min=0, lambda_max=1, target_tvr=0.1)`
- **Evidence**: Fitness = Sharpe * sqrt(|Returns| / max(TO, 0.125))；当换手偏高拖累 Fitness 时，动态锚定 10% 换手直接拉升分母效率
- **Boundary**: 若原信号 Turnover 已低于 12.5%，继续压换手不会提升 Fitness，应改拉 Returns/Margin

### [DT-WQR-004] LOW_FITNESS | 去极值组内ZScore放大有效尾部收益
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_FITNESS
- **Tactic Signature**: wqr_winsorize_group_zscore
- **Operator Pattern**: `group_zscore(winsorize({x}, std=3), subindustry)`
- **Evidence**: 相比纯 rank 平权压缩，受控去极值后的 zscore 保留高确信度标的权重弹性，提高年化 Returns 与 Margin
- **Boundary**: 需确认覆盖度充足（long+short >= 500），防止单股权重触碰 10% 红线

### [DT-WQR-005] HIGH_TURNOVER | 显著变化条件触发调仓（trade_when）
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: HIGH_TURNOVER
- **Tactic Signature**: wqr_trade_when_abs_zscore
- **Operator Pattern**: `trade_when(abs(ts_zscore({x}, 21)) > 0.5, {x}, -1)`
- **Evidence**: 仅在信号发生超 0.5 倍标准差显著突破时更新仓位，其余交易日冻结旧仓位，大幅削减噪音换手
- **Boundary**: 阈值不宜设得过高（如 > 2.0），否则会导致长期零调仓变死因子

### [DT-WQR-006] LOW_TURNOVER | 截面重标定激活低换手僵死信号
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_TURNOVER
- **Tactic Signature**: wqr_ts_delta_21_group_rank
- **Operator Pattern**: `group_rank(ts_delta({x}, 21), subindustry)`
- **Evidence**: 对变化极慢的累积型基本面变量取 21 日增量并做组内排位，使日均换手回到 1% 合规线以上
- **Boundary**: 若字段为季报离散跳变，可配合 ts_decay_linear(..., 10) 平滑跳变日换手尖峰

### [DT-WQR-007] CONCENTRATED_WEIGHT | 历史回填扩覆盖+全截面均匀分位
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: CONCENTRATED_WEIGHT
- **Tactic Signature**: wqr_backfill_63_rank
- **Operator Pattern**: `rank(ts_backfill({x}, lookback=63))`
- **Evidence**: 消除因局部 NaN 缺失导致的少数股票独揽权重，强制映射至 [0, 1] 均匀分布并配合 truncation=0.05
- **Boundary**: 回填窗口不宜超过 126 日以免引入陈旧失效信息

### [DT-WQR-008] LOW_SUB_UNIVERSE_SHARPE | 行业组内回填+组内分位消除小票倾斜
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_SUB_UNIVERSE_SHARPE
- **Tactic Signature**: wqr_group_backfill_group_rank
- **Operator Pattern**: `group_rank(group_backfill(winsorize({x}, std=3), industry, 63), subindustry)`
- **Evidence**: 解决 TOP1000/大盘子宇宙表现弱于小盘的核心痛点，在组内对齐分布避免市值因子混入
- **Boundary**: 若 settings.neutralization 已为 SUBINDUSTRY，外层保持 group_rank 不构成双中和冲突

### [DT-WQR-009] LOW_ROBUST_UNIVERSE_SHARPE | 尾部分位高斯映射稳健化
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_ROBUST_UNIVERSE_SHARPE
- **Tactic Signature**: wqr_quantile_gaussian_smooth
- **Operator Pattern**: `quantile(ts_decay_linear({x}, 5), driver='gaussian', sigma=1.0)`
- **Evidence**: 将非对称厚尾原始信号映射为标准正态分位并做 5 日微平滑，提升跨波动率子池的稳健性
- **Boundary**: 算子数已接近上限时可直接用 winsorize({x}, std=3) 替代

### [DT-WQR-010] SELF_CORRELATION | 同数据集伴随字段正交剥离（vector_neut）
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: SELF_CORRELATION
- **Tactic Signature**: wqr_vector_neut_ts_mean
- **Operator Pattern**: `vector_neut({x}, ts_mean({x}, 63))`
- **Evidence**: 将当期信号对其自身中期均值正交化（或对同数据集伴随规模字段正交化），提取纯正交新息压低日收益自相关
- **Boundary**: ATOM 锁开启期间，第二参数严禁引用外数据集字段

### [DT-WQR-011] LOW_MARGIN | 双重时序分位平滑提单笔收益
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_MARGIN
- **Tactic Signature**: wqr_double_smooth_ts_mean_rank
- **Operator Pattern**: `group_rank(ts_mean(ts_rank({x}, 63), 10), industry)`
- **Evidence**: 先做 63 日时序分位去量纲，再用 10 日均线滤除高频毛刺，显著提高每单位换手贡献的 Margin (bps)
- **Boundary**: 不适合依赖隔夜极短线反转的脉冲信号

### [DT-WQR-012] LOW_2Y_SHARPE | 滚动时序分位高斯化抗体制漂移
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_2Y_SHARPE
- **Tactic Signature**: wqr_ts_quantile_126_gaussian
- **Operator Pattern**: `ts_quantile({x}, 126, driver="gaussian")`
- **Evidence**: 消除通胀/利率环境切换造成的跨年度量纲漂移，让近 2 年信号分布与早期样本保持同分布
- **Boundary**: 需至少半年连续历史数据支撑滚动分位

### [DT-WQR-013] PROD_CORRELATION | 同源正交剥离与高阶拥挤中性化
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: PROD_CORRELATION
- **Tactic Signature**: wqr_prodcorr_vector_neut_ortho
- **Operator Pattern**: `quantile(vector_neut({x}, ts_mean({x}, 126)), driver='gaussian')`
- **Evidence**: 对高生产相关性母本剥离共性趋势 exposure 并重塑高斯截面（不推荐 STATISTICAL 中性化，见 PC-DEAD-02）
- **Boundary**: 仅适用于 PC ∈ [0.70, 0.80)；PC ≥ 0.85 禁止套本处方，直接换低 alphaCount 字段或换数据集；不盲目切 STATISTICAL 中性化（见 PC-DEAD-02）。

### [DT-WQR-014] PROD_CORRELATION | 稀疏状态门控重塑持仓集合
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: PROD_CORRELATION
- **Tactic Signature**: wqr_prodcorr_sparse_regime_gate
- **Operator Pattern**: `trade_when(abs(ts_zscore({x}, 63)) > 0.4, quantile({x}, driver='cauchy'), nan)`
- **Evidence**: 通过改变有效持仓股票集合与尾部压缩分布，显著压低与平台生产库的重叠度
- **Boundary**: 若换手偏低需调低门控阈值至 0.25，避免样本覆写不足

### [DT-WQR-015] IS_LADDER_SHARPE | 单库ATOM提纯与滚动高斯分位抗阶梯衰减
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: IS_LADDER_SHARPE
- **Tactic Signature**: wqr_isladder_atom_ts_quantile_126
- **Operator Pattern**: `ts_quantile({x}, 126, driver="gaussian")`
- **Evidence**: 消除跨年度量纲漂移并保持单数据集ATOM身份以享受IS Ladder宽免
- **Boundary**: 保持单数据集；需至少半年连续历史数据支撑滚动分位

### [DT-WQR-016] IS_LADDER_SHARPE | 子行业内衰减平滑稳定近2年阶梯收益
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: IS_LADDER_SHARPE
- **Tactic Signature**: wqr_isladder_group_rank_decay
- **Operator Pattern**: `group_rank(ts_decay_linear(ts_rank({x}, 63), 10), subindustry)`
- **Evidence**: 通过63日时序排位叠加10日线性衰减与子行业截面归一化抑制近2年回撤
- **Boundary**: 若settings.neutralization已为SUBINDUSTRY可改用industry
