# 输出格式参考

## 文件结构

```json
{
  "statistics": { ... },
  "layered_keywords": [ ... ],
  "layers": {
    "core": [ ... ],
    "scenario": [ ... ],
    "traffic": [ ... ],
    "test": [ ... ]
  }
}
```

## 1. Statistics

```json
{
  "total_keywords": 553,
  "core": {
    "count": 126,
    "pct": 22.8,
    "usage": "Listing标题/五点必用"
  },
  "scenario": {
    "count": 122,
    "pct": 22.1,
    "usage": "A+页面/场景化文案"
  },
  "traffic": {
    "count": 12,
    "pct": 2.2,
    "usage": "Search Terms/广告引流"
  },
  "test": {
    "count": 293,
    "pct": 53.0,
    "usage": "广告小预算测试"
  }
}
```

## 2. Layered Keywords（合并预览）

前200个关键词（各池Top 50），用于快速预览。

## 3. Layers（完整分层）

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| keyword | string | 关键词 |
| assigned_role | string | 核心词/场景词/流量词/测试词 |
| source_tags | string[] | 来源标签 |
| relevance_score | 1-5 | 相关性评分 |
| traffic_score | 1-5 | 流量性评分 |
| competition_score | 1-5 | 竞争度评分 |
| conversion_score | 1-5 | 转化性评分 |
| total_score | 4-20 | 四维总分 |

## 下游使用

| 角色 | 建议数量 | 使用建议 |
|:----|:-------:|---------|
| 核心词 | 5-15 | 标题植入3-5个，五点各1-2个 |
| 场景词 | 10-20 | A+模块每个场景配2-3个 |
| 流量词 | 5-10 | Search Terms全部填入，自动广告用 |
| 测试词 | 10-20 | 手动广告低预算(1-3$)测试 |
