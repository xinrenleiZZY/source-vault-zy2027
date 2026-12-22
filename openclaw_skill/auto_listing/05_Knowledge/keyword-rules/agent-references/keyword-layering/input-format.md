# 输入数据格式参考

## Scored Keywords（关键词打分Agent输出）

**文件命名：** `scored_keywords_{ASIN}.json`

### 必需字段

每条关键词必须包含：

```json
{
  "keyword": "cinco de mayo party decorations",
  "search_volume": 59315,
  "competition": "low",
  "source_tags": ["ASIN反查"],
  "relevance_score": 5,
  "traffic_score": 5,
  "competition_score": 5,
  "conversion_score": 4,
  "total_score": 19
}
```

| 字段 | 类型 | 范围 | 用途 |
|------|------|:----:|------|
| keyword | string | - | 关键词本身 |
| source_tags | string[] | - | 来源追踪 |
| relevance_score | number | 1-5 | 核心词/场景词判断基础 |
| traffic_score | number | 1-5 | 场景词/流量词判断基础 |
| competition_score | number | 1-5 | 参考信息 |
| conversion_score | number | 1-5 | 核心词/流量词判断基础 |
| total_score | number | 4-20 | 排序参考 |
