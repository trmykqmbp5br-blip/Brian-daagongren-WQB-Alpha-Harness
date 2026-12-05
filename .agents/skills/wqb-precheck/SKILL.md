---
name: wqb-precheck
description: Deterministic pre-simulation guard. Activate before any expression reaches the simulator. Runs AST self-heal, ghost-op rejection, vector wrapping, Lesson 61 routing and MD5 dedup in under 1 second.
---

# Precheck — 仿真前确定性闸门

## 触发条件
- 任何表达式落盘后、调用 `wqb sim` 之前。

## 输入契约
- `campaigns/<id>/batch_draft.json`（`expressions` 或 `batch`）+ `--channel RA|ATOM|PPA`。
- 单字段 Pure ATOM 双标可加 `--allow-ppa-dual`（或 `delay==0` 自动豁免），免于为躲强制分流硬堆 9+ 算子。
- `--mode probe|explore|repair|diagnose`（默认 probe）：explore 触发 模板≤50%（AST 骨架实测） + 原创/空桶≥4 + AST 多样性硬门；repair 为近门腿打磨（≤2 轮 / ≤16 腿、差距 ≤25%，2 轮仍 0 达标打 `REPAIR_EXHAUSTED` 永久跳过）；diagnose 为单父代单变量扫描（≤8 腿，独立诊断账本）。
- 配额与令牌 TTL 取自 `settings.yaml -> expression_gate`（`precheck_token_ttl_s: 900`）。

## 核心命令（precheck → sim）
```bash
# 1) 预检：ok 时 stdout 打印 precheck_ok token=<nonce>；--json 时输出 precheck_token 字段
uv run wqb precheck --draft batch.json --channel RA --mode explore --campaign campaigns/<id>
# 2) 离线 sim（DryRun 默认）：token 可选，传入则按 draft/channel/mode 校验
uv run wqb sim --campaign campaigns/<id> --draft batch.json --channel RA --mode explore --precheck-token <nonce>
# 3) 实盘 sim（--live）：硬性要求 --precheck-token，缺失即 fail closed（exit 1）
uv run wqb sim --campaign campaigns/<id> --draft batch.json --channel RA --mode explore --precheck-token <nonce> --live
# 修复批：--mode repair，同样把 token 传给 sim
uv run wqb precheck --draft repaired.json --channel RA --mode repair --campaign campaigns/<id>
uv run wqb sim --campaign campaigns/<id> --draft repaired.json --channel RA --mode repair --precheck-token <nonce> --live
```
- `--precheck-token` 是 **sim** 的参数（不是 precheck 的）：一次性签名令牌，绑定 draft/channel/mode，有效期 900 秒；失配/过期即 `sim FAILED stage=precheck_token`。
- precheck 复用 `ast_sandbox`：expression_gate + op_compressor + optimization_guard + MD5；默认只读指纹库（persist=False）。
- exit 0 放行 / 1 有 REJECT / 2 非法调用。

## 退出条件
precheck exit 0 且拿到 token；sim exit 0（live 必须 token 有效）；否则按错误修结构，不做参数微调。

## REJECT
- 幽灵算子 / 栈武器 / 常数权重 / 非 PPA 被强制路由 / 重复或伪变异指纹 / live 缺 token。
