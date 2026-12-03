# Task 6C（`pipelines/cli/seeds.py`）状态说明

## 结论

Task 6C 的核心目标——**`seed_generation` 信封的 `context` 内含 `kb_pyramid`（含 rulebooks）**——在代码库中已经满足，不属于未修复项。本轮未对 `cli/seeds.py` 做代码改动，原因如下。

## 证据（当前 `wqb_harness/pipelines/cli/seeds.py`）

- 第 17 行：`from wqb_harness.core.kb_store import KBStore`（手册要求的导入已存在）。
- 第 102 行：`kb = KBStore(config=cfg, kb_dir=getattr(args, "kb_dir", None))`。
- 第 105–111 行：`kb_pyramid = kb.build_pyramid_context(...)`，参数使用运行时真实值：
  - `region=region_upper`（等于 `args.region.upper()`）
  - `delay=int(args.delay)`（该函数内**没有**名为 `delay` 的局部变量）
  - `category=category`（等于 `args.category or dataset_id`）
  - `slot_type=active_slot`（来自 handoff 的 `atom_recovery_priority`，动态取 `PURE_ATOM` 或 `RA`）
  - `query_hint=dataset_id`
- 第 134 行：`create_envelope(task_type="seed_generation", context={..., "kb_pyramid": kb_pyramid, ...})`。

`build_pyramid_context()` 自身就会组装 AEGIS 四层上下文（含 `rulebooks`），因此信封内的 AI 能读到规则手册。

## 为什么不照抄手册的精确代码片段

手册给出的片段是：

```python
"kb_pyramid": KBStore(config=cfg).build_pyramid_context(
    region=region_upper, delay=int(delay), category=dataset_id,
    slot_type="RA", query_hint="seed_generation",
)
```

若照抄会直接触发 `NameError`：`handle_prepare_seeds` 内没有 `delay` 变量（只有 `args.delay`）。现有实现使用 `args.delay`、动态 `slot_type` 和 `query_hint=dataset_id`，语义等价且更贴合运行时状态（例如 ATOM 恢复期自动切 `PURE_ATOM`），因此保留现有写法，不做无意义返工。

## 回归覆盖现状与建议

现有 `tests/test_kb_rules_injection.py` 验证了 `build_pyramid_context` 本身包含 rulebooks，以及各 Station 的**系统提示词**引用了 `context.kb_pyramid.rulebooks`，但没有直接断言 `seed_generation` 信封的 `context.kb_pyramid` 非空。这是测试覆盖的小缺口，不影响功能。若后续补充，可构造 `handle_prepare_seeds` 产生的信封并断言 `context["kb_pyramid"]["rulebooks"]` 非空。
