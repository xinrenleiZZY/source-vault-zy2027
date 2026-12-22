# 无关关键词剔除规则

## 核心原则

采用【保留优先】策略。

**禁止先判断是否删除。**

必须先依次检查关键词是否满足以下 **7项保留条件**。

只要满足任意 **1项**，即判定为【保留】。

只有 **7项全部不满足**，才允许删除。

---

## 保留条件

### ① 类目相关

关键词与产品所属类目存在合理关联。

示例：

```
Cinco de Mayo Banner
→ mexican decorations
→ fiesta decorations

保留
```

### ② 功能相关

关键词与产品核心功能存在关联。

示例：

```
Inflatable Serving Bar
→ ice bucket

保留
```

### ③ 用户相关

关键词与目标购买用户存在合理关联。

示例：

```
Teacher Gifts
→ teachers

保留
```

### ④ 场景相关

关键词与主要使用场景存在合理关联。

示例：

```
Graduation Decorations
→ graduation party

保留
```

### ⑤ 主题相关

关键词属于相同节日、文化、国家、风格、主题体系。

示例：

```
Cinco de Mayo Decorations
→ taco party
→ sombrero
→ mariachi
→ margarita decorations

保留
```

### ⑥ 联合购买相关

关键词属于买家经常一起购买的商品。

示例：

```
Birthday Banner
→ balloons
→ cupcake toppers
→ photo booth props

保留
```

### ⑦ 搜索结果相关

在亚马逊搜索结果 Top100 中出现过同类商品。

保留

---

## 删除条件

只有同时满足以下条件，才允许删除：

① 不满足7项保留条件

② 属于明确错误关键词

---

## 明确错误关键词

**错误类目**

```
cat toys
dog food
baby stroller
```

**错误功能**

```
recipe
tutorial
how to make
invitation template
```

**错误用户**

与目标用户完全无关

**错误场景**

与主要使用场景完全无关

**服饰类**

```
shirts
dress
clothing
attire
```

**拼写错误**

```
conco de mayo
deko
```

**平台名称**

```
amazon mexico
```

---

## 最终原则

**删除原则：** 仅删除明确错误关键词。

**保留原则：** 只要存在合理购买路径、主题关联、联合购买关系、潜在搜索意图，即使相关性较弱，也优先保留。

宁可多保留10%的边界关键词，也不要误删1个高价值关键词。

---

## 输出格式

```
关键词：
判断结果：保留 / 删除
命中规则：
判断理由：
```

## 来源

手工更新（2026-06-18），替代原四维剔除判断法。
