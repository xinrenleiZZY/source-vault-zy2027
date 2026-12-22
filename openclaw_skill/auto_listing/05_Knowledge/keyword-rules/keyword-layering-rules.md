# 关键词分层规则

## 规则（严格优先级）

```
relevance_score >= 4 AND conversion_score >= 4 → 核心词（标题/五点）
relevance_score >= 3 AND traffic_score >= 3   → 场景词（A+/场景化文案）
traffic_score >= 4 AND conversion_score <= 2   → 流量词（Search Terms/引流）
余下所有                                      → 测试词（广告小预算测试）
```

## 角色用途

| 角色 | 用途 | 说明 |
|:----|:-----|:-----|
| 核心词 | 标题植入 + 五点核心词 | |
| 场景词 | A+文案 + 场景化Bullet | |
| 流量词 | Search Terms填充 | ⚠️ 此角色≠流量大词识别（traffic-keyword-rules.md）。流量大词是Top 5%搜索量的品类词，此处流量词是traffic_score≥4且conversion_score≤2的分层角色。 |
| 测试词 | 广告小预算测试 | |

## 来源

关键词分层与角色定义Agent/SKILL.md
