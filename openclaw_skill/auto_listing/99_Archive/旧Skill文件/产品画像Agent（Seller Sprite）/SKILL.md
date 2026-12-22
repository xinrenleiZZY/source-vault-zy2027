---
name: 产品画像Agent（旧版-仅卖家精灵）
description: [旧版] 构建Amazon产品的完整画像（仅使用卖家精灵MCP）。适用场景：已废弃，请使用新版产品画像Agent（含SIF数据融合）。
---

# 产品画像Agent（旧版-仅卖家精灵）

> ⚠️ **此版本已废弃，请使用 `skills/产品画像Agent/SKILL.md`（新版，含卖家精灵+SIF数据融合）**

## 任务概述

根据用户提供的ASIN，使用卖家精灵MCP获取数据，构建完整的Amazon产品画像。画像包含7个结构化部分，所有信息必须基于实际数据，禁止主观推测。

## 前提条件

- 卖家精灵MCP已通过mcporter配置
- mcporter工具可用：`mcporter call sellersprite-mcp.{tool_name}`

## 执行步骤

### 数据采集（使用卖家精灵MCP）

调用以下MCP工具获取ASIN的基础数据：

| 步骤 | 工具 | 参数 |
|:----:|------|------|
| 1 | `asin_detail` | `asin={ASIN}` `marketplace=US` |
| 2 | `traffic_source` | `q={ASIN}` `marketplace=US` |
| 3 | `review` | `asin={ASIN}` `marketplace=US` `size=50` |
| 4 | `traffic_keyword` | `asin={ASIN}` `marketplace=US` `size=50` `order.field=searches` `order.desc=true` |
| 5 | `traffic_listing_stat` | `asin={ASIN}` `marketplace=US` |
| 6 | `asin_prediction` | `asin={ASIN}` `marketplace=US` |

**执行命令（PowerShell）：**
```powershell
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
cd C:\Users\Administrator\.openclaw\workspace-ceo
mcporter call sellersprite-mcp.asin_detail "asin={ASIN}" "marketplace=US"
mcporter call sellersprite-mcp.traffic_source "q={ASIN}" "marketplace=US"
mcporter call sellersprite-mcp.review "asin={ASIN}" "marketplace=US" "size=50"
mcporter call sellersprite-mcp.traffic_keyword "asin={ASIN}" "marketplace=US" "size=50" "order.field=searches" "order.desc=true"
mcporter call sellersprite-mcp.traffic_listing_stat "asin={ASIN}" "marketplace=US"
mcporter call sellersprite-mcp.asin_prediction "asin={ASIN}" "marketplace=US"
```

**格式化流量词列表（PowerShell）：**
```powershell
mcporter call sellersprite-mcp.traffic_keyword "asin={ASIN}" "marketplace=US" "size=50" "order.field=searches" "order.desc=true" 
| ConvertFrom-Json | Select-Object -ExpandProperty data | Select-Object -ExpandProperty items | ForEach-Object {
    $kw=$_.keyword; $sr=$_.searches; $tr=$_.trafficPercentage; $pur=$_.purchaseRate;
    if ($sr -and $sr -gt 0) {
        [PSCustomObject]@{Keyword=$kw; Searches=$sr; TrafficPct=$tr; PurchaseRate=$pur; Bid=$_.bid}
    }
} | Sort-Object Searches -Descending | Format-Table -AutoSize
```

### 输出结构（7个部分）

---

### 1. 产品基础信息

识别产品的基本信息。输出表格：

| 维度 | 数据 |
|------|------|
| **产品类型** | 简要描述 |
| **品牌** | 品牌名 |
| **卖家** | 店铺名 |
| **ASIN** | ASIN编号 |
| **定价** | 价格 + 优惠券（如有） |
| **类目路径** | 完整类目路径 |
| **子类目排名** | 类目排名 |
| **BSR** | 大类目BSR |
| **评分/评价数** | 星级 + 评分数量 |
| **上架时间** | 上线日期 |
| **配送方式** | FBA/FBM |
| **Listing质量分** | LQS分值 |
| **主要用途** | 一句话概括 |
| **目标用户** | 基于品类和搜索词推断的用户群体（多行） |

**数据来源：** asin_detail, traffic_source

---

### 2. 核心功能与卖点

从产品Features中提取5-8个关键功能。每个功能输出表格行：

| # | 功能名称 | 功能说明 | 解决的用户问题 |
|:-:|---------|---------|--------------|

**数据来源：** asin_detail → features 字段

---

### 3. 用户痛点

分析用户购买该产品的核心痛点，输出5-8条。

每条包含：
- 痛点描述
- 来源（评价原文/搜索词数据/品类共性）
- 置信度（高/中/低）

> ⚠️ **数据约束说明：** 当评价数不足时（如<50条或无详细评价内容），必须标注"评价数据有限"并说明痛点来源。

**数据来源：** review → items → title + content + star（差评重点分析），traffic_source

---

### 4. 使用场景

识别产品的主要使用场景，输出5-7个。

每个场景输出表格行：

| # | 场景名称 | 使用方式 | 目标用户 |
|:-:|---------|---------|---------|

**数据来源：** traffic_keyword 搜索词, review 评价内容, asin_detail → features

---

### 5. 用户购买决策因素

识别影响购买的关键因素，输出5-7条：

| # | 决策因素 | 说明 | 数据支撑 |
|:-:|---------|------|---------|

**数据来源：** asin_detail, review, traffic_keyword

---

### 6. 产品差异化

分析产品在市场中的差异点：

#### 核心竞争优势
- 基于数据的优势（Listing质量、变体数、评分、类目排名）

#### 可能弱点
| # | 弱点 | 影响 |
|:-:|------|:----:|

#### 潜在优化方向
- 可执行的改进建议列表（评价积累、广告扩展、变体扩展等）

**数据来源：** asin_detail, traffic_listing_stat, traffic_source

---

### 7. 产品定位总结

输出一段话，结构：
> **目标用户：** ...
> **核心需求：** ...
> **产品解决方案：** ...
> **主要使用场景：** ...
> **当前状态：** 是否新品/成熟品，关键瓶颈等

---

## 重要约束

1. **数据驱动** — 禁止主观推测，所有信息必须标注数据来源
2. **避免营销语言** — 输出必须清晰、结构性、可用于运营决策
3. **置信度声明** — 数据不足时必须标注"评价数据有限"和置信度
4. **评价分析** — 差评（1-2星）优先分析，然后是中评（3星），正面评价辅助理解需求
5. **新品处理** — 当ASIN评价数<20条或仅有Vine评论时，必须特别标注"数据有限"，并更多依赖搜索词数据进行用户需求推断
6. **格式** — 使用表格、列表而非长段落，便于运营团队直接使用

## 关键教训

- **差异化优势识别**：跨类目曝光（如Tools & Home Improvement和Party Supplies双类目）是重要差异化点
- **新品痛点识别方法**：评论不足时，搜索词数据比评价内容更有价值（搜索词反映用户真实需求，评价反映已购用户反馈）
- **BSR关联分析**：BSR排名是判断产品阶段的核心指标（<10K=成熟品，10K-100K=成长品，>100K=新品/弱品）

## 示例输出缩写

见已完成的画像案例：B07D6LY6TX（爱国装饰套装）、B01FS7W9MQ（嘉年华派对）、B0DP22BG7V（草莓生日）、B0GLH7MX4G（阳光派对）
