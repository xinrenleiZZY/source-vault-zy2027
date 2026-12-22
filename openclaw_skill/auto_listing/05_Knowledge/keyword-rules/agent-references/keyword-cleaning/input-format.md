# 输入数据格式参考

## 1. 关键词采集Agent数据

### 数据来源
通过 `mcporter` 从卖家精灵MCP的 `traffic_keyword` API获取。

### API调用
```bash
mcporter call sellersprite-mcp.traffic_keyword "asin=B01FS7W9MQ" "marketplace=US" "month=YYYYMM" "size=100" "page=1" "order.field=searches" "order.desc=true"
```

### 返回字段（核心字段）

| 字段 | 类型 | 说明 |
|------|------|------|
| keyword | string | 关键词 |
| keywordCn | string | 中文翻译 |
| searches | number | 月搜索量 |
| purchases | number | 月购买量 |
| purchaseRate | number | 购买率 |
| bid | number | 建议竞价 |
| monopolyClickRate | number | 垄断点击率（用于计算competition） |
| trafficPercentage | number | 流量占比 |
| supplyDemandRatio | number | 供需比 |

### 来源标签规范

| 来源 | 标识 | 获取方式 |
|------|------|----------|
| ASIN反查 | ASIN反查 | traffic_keyword API |
| 种子扩展 | 种子扩展 | keyword_miner API |
| 场景扩展 | 场景扩展 | keyword_research API |

## 2. 产品画像Agent数据

产品画像Agent输出包含以下关键信息，用于相关性过滤：

### 产品基础信息
- product_type: 产品类型（如 "Party Tissue Pom Poms"）
- category_positioning: 类目定位（如 "Home & Kitchen > Event & Party Supplies > Decorations > Tissue Pom Poms"）

### 产品价值信息
- core_functions: 核心功能列表
- target_users: 目标用户列表
- use_cases: 使用场景列表

### 产品边界信息
- non_relevant_categories: 无关类目列表
- excluded_use_cases: 排除场景列表
