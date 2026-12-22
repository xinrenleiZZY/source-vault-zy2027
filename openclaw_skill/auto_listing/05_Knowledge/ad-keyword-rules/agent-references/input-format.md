# 输入数据格式参考

## 数据源1：Layered Keywords JSON

```json
{
  "statistics": {
    "total_keywords": 553,
    "core": {"count": 126, "pct": 22.8},
    "scenario": {"count": 122, "pct": 22.1},
    "traffic": {"count": 12, "pct": 2.2},
    "test": {"count": 293, "pct": 53.0}
  },
  "layers": {
    "core": [
      {
        "keyword": "fiesta party decorations",
        "assigned_role": "核心词",
        "source_tags": ["ASIN反查"],
        "relevance_score": 5,
        "traffic_score": 5,
        "competition_score": 5,
        "conversion_score": 4,
        "total_score": 19
      }
    ],
    "scenario": [...],
    "traffic": [...],
    "test": [...]
  }
}
```

## 数据源2：Scored Keywords JSON

```json
{
  "total_keywords": 553,
  "scored_keywords": [
    {
      "keyword": "fiesta party decorations",
      "search_volume": 59315,
      "competition": "low",
      "source_tags": ["ASIN反查"],
      "relevance_score": 5,
      "traffic_score": 5,
      "competition_score": 5,
      "conversion_score": 4,
      "total_score": 19
    }
  ]
}
```

## 数据源3：Product Profile JSON

```json
{
  "product_info": {
    "asin": "B01FS7W9MQ",
    "title": "35PCS Fiesta Paper Fan...",
    "category_path": "Home & Kitchen > Event & Party Supplies > Decorations > Tissue Pom Poms"
  },
  "search_insights": {
    "high_intent_keywords": [
      {"keyword": "fiesta decorations", "cpc": 0.55},
      {"keyword": "party decorations", "cpc": 0.45}
    ]
  }
}
```
