# 输入数据格式参考

## 1. Clean Keyword Pool（关键词清洗Agent输出）

**文件命名：** `clean_pool_full_{ASIN}.json`

### 必需字段

| 字段 | 类型 | 说明 |
|------|------|------|
| keyword | string | 归一化后的关键词 |
| search_volume | number | 月搜索量（用于流量性分位数评分） |
| competition | string | 竞争度（high/medium/low/unknown） |
| source_tags | string[] | 来源标签列表 |

## 2. Product Profile（产品画像Agent输出）

**文件命名：** `product_profile_{ASIN}.json`

### 用于相关性评分的字段

```json
{
  "product_positioning": {
    "product_type": "...",      
    "target_users": ["..."]    
  },
  "differentiation": {
    "competitive_advantages": ["..."]
  },
  "use_scenarios": {
    "core_scenarios": [{"name": "..."}],
    "extension_opportunities": [{"name": "..."}]
  },
  "search_insights": {
    "high_intent_keywords": [{"keyword": "..."}]
  }
}
```
