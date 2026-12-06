# Global General Playbook (Baseline Prescriptions)

> Obsidian-compatible Layer 1 personal playbook. Human-editable; parsed losslessly by `core/kb_store.py`.

### [P-GLOBAL-001] LOW_SUB_UNIVERSE_SHARPE | 去极值+子行业中性化
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_SUB_UNIVERSE_SHARPE
- **Tactic Signature**: winsorize_std3+group_subindustry
- **Operator Pattern**: `group_neutralize(winsorize({x}, std=3), subindustry)`
- **Evidence**: 抑制极端值对小市值子池的方差放大，通常显著修复 sub-universe Sharpe
- **Boundary**: 若 settings.neutralization 已为 SUBINDUSTRY，改用 group_rank 或切换 INDUSTRY/SECTOR

### [P-GLOBAL-002] HIGH_TURNOVER | 线性衰减+Hump换手缓冲
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: HIGH_TURNOVER
- **Tactic Signature**: ts_decay_linear_10+hump_001
- **Operator Pattern**: `hump(ts_decay_linear({x}, 10), hump=0.01)`
- **Evidence**: 结合时序衰减与换手阈值缓冲，平滑日频跳变、压低换手率并保持主信号方向
- **Boundary**: 仅适用于日频或高频波动导致的换手过高；若信号本身极低频则慎用大窗口衰减

### [P-GLOBAL-003] LOW_MARGIN | 时序平滑+适度截断提Margin
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_MARGIN
- **Tactic Signature**: ts_decay_linear_15+rank
- **Operator Pattern**: `rank(ts_decay_linear({x}, 15))`
- **Evidence**: 通过拉长有效持仓周期降低无效交易摩擦，直接提升单笔收益 Margin（bps）
- **Boundary**: 需确认衰减后 Sharpe 降幅可控，避免过度滞后导致快信号失效

### [P-GLOBAL-004] LOW_2Y_SHARPE | 近年波动率归一化与截尾稳健化
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: LOW_2Y_SHARPE
- **Tactic Signature**: ts_zscore_63+winsorize_std4
- **Operator Pattern**: `winsorize(ts_zscore({x}, 63), std=4)`
- **Evidence**: 对近 63 日滚动分布做标准化，适应近年市场结构/波动体制变化，改善近 2 年 Sharpe
- **Boundary**: 不适用于更新极慢的年度财务指标（窗口需改用 252 日）

### [P-GLOBAL-005] CONCENTRATED_WEIGHT | 截面Rank压缩+行业组内均衡
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: CONCENTRATED_WEIGHT
- **Tactic Signature**: group_rank_industry+winsorize_std3
- **Operator Pattern**: `group_rank(winsorize({x}, std=3), industry)`
- **Evidence**: 将极端右偏分布均匀映射到组内分位，显著降低单票最大权重集中度
- **Boundary**: 若信号已做过截断且单票暴露来自低覆盖字段，需先检查字段覆盖度

### [P-GLOBAL-006] SELF_CORRELATION | 正交中性化+非线性分位变换
- **Scope**: region=GLOBAL | category=ALL
- **Symptom**: SELF_CORRELATION
- **Tactic Signature**: group_neutralize_sector+signed_power_05
- **Operator Pattern**: `group_neutralize(signed_power(rank({x}) - 0.5, 0.5), sector)`
- **Evidence**: 改变截面尾部权重分布与行业残差结构，降低与既有线性 OS 因子的相关性
- **Boundary**: 若根因是重复使用高频 seen 字段，应优先替换核心字段而非仅做外层变换
