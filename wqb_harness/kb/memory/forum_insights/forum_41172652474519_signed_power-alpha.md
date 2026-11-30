---
title: "signed_power 操作符完全指南：为什么它是 Alpha 构造中的「隐形利器」"
type: forum_insight
permalink: memory/forum_insights/forum_41172652474519_signed_power-alpha
item_id: 41172652474519
votes: 0
tags: [forum, general]
---

# signed_power 操作符完全指南：为什么它是 Alpha 构造中的「隐形利器」

## Observations
- [summary] ## 一、先看官方定义

来自 BRAIN 操作符文档：

| 属性 | 值 |

|------|-----|

| **操作符** | `signed_power(x, y)` |

| **分类** | Arithmetic（算术类） |

| **作用域** | COMBO / REGULAR / SELECTION |

| **开放等级** | ALL（所有用户可用） |

| **定义** | x 的 y 次方，**但最终结果保留 x 的正负号** |

对照操作符：

| 操作符 | 公式 | 符号保留？ |

|--------|------|-----------|

| `power(x, y)` | x^y | ❌ 不保留（偶数次幂会丢失符号） |

| `signed_power(x, y)` | sign(x) × \|x\|^y | ✅ 保留原符号 |

| `sqrt(x)` | √x（仅非负） | ❌ 负值输入返回 NaN |

| `signed_power(x, 0.5)` | sign(x) × √\|x\| | ✅ 等效「带符号开方」 |

> 🔑 官方说明中特别提到：**如需对负数做开方，请使用 `signed_power(x, 0.5)` 替代 `sqrt(x)`。**

---

## 二、数学本质：`signed_power` 到底做了什么？

### 2.1 数学公式

```

signed_power(x, y) = sign(x) × |x|^y

```

等价于用 BRAIN 操作符写成：

```

sign(x) * power(abs(x), y)

```

### 2.2 直观理解

`signed_power` 做了两件事：

1. **对绝对值做幂运算** → 放大或压缩数值的量级

2. **把原来的 ± 符号贴回去** → 保持多空方向不变

### 2.3 数值对比表

以 `x` 从 -3 到 +3、`y` 分别取 0.5、1.0、2.0、3.0 为例：

| x | y=0.5 | y=1.0 | y=2.0 | y=3.0 |

|---|-------|-------|-------|-------|

| **-3.0** | **-1.732** | **-3.00** | **-9.00** | **-27.00** |

| -2.0 | -1.414 | -2.00 | -4.00 | -8.00 |

| -1.0 | -1.000 | -1.00 | -1.00 | -1.00 |

| 0.0 | 0.000 | 0.00 | 0.00 | 0.00 |

| 1.0 | 1.000 | 1.00 | 1.00 | 1.00 |

| 2.0 | 1.414 | 2.00 | 4.00 | 8.00 |

| **3.0** | **1.732** | **3.00** | **9.00** | **27.00** |

> 观察：无论 y 是多少，**符号始终跟原始 x 一致**。这就是 signed_power 的核心价值。

---

## 三、⚡ 为什么需要 signed_power？—— `power` 的「符号陷阱」

这是新手最容易踩的坑。直
- [code_template] `signed_power(x, y)`
- [code_template] `signed_power(x, y)` | sign(x)`
- [code_template] `signed_power(x, 0.5)` | sign(x)`
- [code_template] `signed_power(x, 0.5)` 替代 `sqrt(x)`
- [code_template] `signed_power(x, y) = sign(x)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
