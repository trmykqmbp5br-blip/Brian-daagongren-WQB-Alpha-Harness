---
name: wqb-migrate
description: Cross-region / cross-universe alpha migration (settings + semantic field bridges). Activate when replicating a verified alpha to another region. Dry-run first.
---

# Migrate — 跨区迁移

## 触发条件
- 把已验证 alpha 复制到 EUR/ASI/USA/GLB 等其他区域/宇宙。

## 输入契约
- 已验证 alpha-id + targets；目标区合法宇宙/中性化组合。

## 核心规则
- 先走设置迁移：按 `official_settings` 查目标区同 ID 字段，ASI/MEA 自动 `maxTrade=ON`。
- 字段缺失时输出结构化缺口，走语义字段桥替换（禁 `inst_pnl`/`convert` 隐式引入 pv1）。
- 用 AST 提取字段，不用正则（避免把 `std` 误当字段导致 429）。

## 核心命令
```bash
uv run wqb migrate --alpha-id <ID> --expr "<expr>" --settings settings.json --targets EUR,ASI,USA --dry-run
```

## 退出条件
合法迁移矩阵或明确语义缺口。

## REJECT
- 未 dry-run 直接提交 / 非法宇宙/中性化 / 隐式破坏 ATOM 资格。
