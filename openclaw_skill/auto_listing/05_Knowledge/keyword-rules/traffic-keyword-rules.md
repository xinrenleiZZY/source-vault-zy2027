# 流量大词识别规则（Top Keywords）

## 筛选条件（全部满足）

| 条件 | 要求 |
|:----|:----|
| 搜索量百分位数 | Top 5% |
| relevance_score | >= 4 |
| traffic_score | = 5 |
| competition_score | = 1 |
| conversion_score | >= 4 |

## 特征参考

核心品类词、泛化程度高、覆盖人群广、通常竞争强。

## 特殊修正规则

若关键词属于**核心类目词（Category Root Keyword）**，即使搜索量略低，也可上调为流量大词。

- 示例：`party decorations`、`easter basket`
- 原因：属于用户主入口词

## 输出

`待选流量大词名单.json`，按综合分数（total_score）从高到低排序。

## 重要

禁止主观判断，禁止凭感觉分类。

## 来源

Listing生成Agent/SKILL.md → Search Terms → 步骤1
