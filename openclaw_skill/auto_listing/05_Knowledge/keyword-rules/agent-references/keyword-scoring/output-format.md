# 输出格式参考

## 文件结构

输出JSON包含三个顶级部分：

```json
{
  "statistics": { ... },
  "top_keywords": [ ... ],
  "scored_keywords": [ ... ]
}
```

## 1. Statistics

```json
{
  "total_keywords": 553,
  "avg_relevance": 3.0,
  "avg_traffic": 2.6,
  "avg_competition": 2.6,
  "avg_conversion": 3.5,
  "avg_total": 11.7,
  "distribution": {
    "relevance": {"1": 21, "2": 166, "3": 206, "4": 110, "5": 50},
    "traffic": {"1": 110, "2": 166, "3": 166, "4": 83, "5": 28},
    "competition": {"1": 174, "3": 309, "5": 70},
    "conversion": {"1": 8, "2": 128, "4": 406, "5": 11}
  }
}
```

## 2. Top Keywords（Top 50）

按总分降序排列的前50个关键词，用于快速查看最佳关键词。

## 3. Scored Keywords（全部）

```json
{
  "keyword": "cinco de mayo party decorations",
  "search_volume": 59315,
  "competition": "low",
  "source_tags": ["ASIN反查"],
  "relevance_score": 5,
  "relevance_reason": "类目+场景+文化",
  "traffic_score": 5,
  "traffic_reason": "Top3%",
  "competition_score": 5,
  "competition_reason": "低竞争",
  "conversion_score": 4,
  "conversion_reason": "场景转化",
  "total_score": 19
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| keyword | string | 关键词 |
| search_volume | number | 月搜索量 |
| competition | string | 竞争度 low/medium/high/unknown |
| source_tags | string[] | 来源标签 |
| relevance_score | 1-5 | 相关性评分 |
| relevance_reason | string | 10字以内理由 |
| traffic_score | 1-5 | 流量性评分（分位数） |
| traffic_reason | string | 10字以内理由 |
| competition_score | 1-5 | 竞争度评分（反向） |
| competition_reason | string | 10字以内理由 |
| conversion_score | 1-5 | 转化性评分 |
| conversion_reason | string | 10字以内理由 |
| total_score | 4-20 | 四维总分 |

## 下游使用建议

- **广告投放**：筛选 total_score >= 14 且 competition_score >= 3 的关键词
- **Listing优化**：筛选 relevance_score >= 4 的关键词
- **长尾布局**：筛选 total_score >= 12 且 traffic_score <= 3 的关键词
