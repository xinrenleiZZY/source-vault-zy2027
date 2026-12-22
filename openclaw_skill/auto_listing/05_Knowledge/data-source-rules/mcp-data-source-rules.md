# MCP数据来源规则

## 卖家精灵MCP接口

### 数据采集接口

| 接口 | 参数 | 用途 |
|:----|:-----|:-----|
| `asin_detail` | `asin={ASIN}` `marketplace=US` | 产品基础信息（品牌、类目、价格、评分、Features、LQS） |
| `traffic_source` | `q={ASIN}` `marketplace=US` | 流量结构、竞品ASIN |
| `review` | `asin={ASIN}` `marketplace=US` `size=50` | 用户评价（痛点分析、差评优先） |
| `traffic_keyword` | `asin={ASIN}` `marketplace=US` `size=50` `order.field=searches` `order.desc=true` | 流量关键词、搜索量、购买率、竞价 |
| `traffic_listing_stat` | `asin={ASIN}` `marketplace=US` | 关联流量、竞品关系 |
| `asin_prediction` | `asin={ASIN}` `marketplace=US` | 月度销量预测、峰值月识别 |
| `keyword_miner` | `keyword={seed}` `marketplace=US` | 种子关键词扩展（关键词采集阶段） |
| `keyword_research` | `keyword={phrase}` `marketplace=US` | 场景关键词验证（关键词采集阶段） |

### 调用格式（PowerShell）

```powershell
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
cd C:\Users\Administrator\.openclaw\workspace-ceo
mcporter call sellersprite-mcp.{tool_name} "param1=value1" "param2=value2"
```

### 流量词格式化命令

```powershell
mcporter call sellersprite-mcp.traffic_keyword "asin={ASIN}" "marketplace=US" "size=50" "order.field=searches" "order.desc=true" 
| ConvertFrom-Json | Select-Object -ExpandProperty data | Select-Object -ExpandProperty items | ForEach-Object {
    $kw=$_.keyword; $sr=$_.searches; $tr=$_.trafficPercentage; $pur=$_.purchaseRate;
    if ($sr -and $sr -gt 0) {
        [PSCustomObject]@{Keyword=$kw; Searches=$sr; TrafficPct=$tr; PurchaseRate=$pur; Bid=$_.bid}
    }
} | Sort-Object Searches -Descending | Format-Table -AutoSize
```

### mcporter配置

- 工作目录：`C:\Users\Administrator\.openclaw\workspace-ceo`
- 调用方式：`mcporter call sellersprite-mcp.{tool_name}`

---

## SIF MCP接口（双数据源版专用）

### SIF数据维度

通过 `sif-mcp` 获取同一ASIN的深度搜索洞察数据：

| 数据维度 | 说明 |
|:--------:|------|
| 搜索行为 | 用户如何搜索该产品、搜索频次、搜索方式 |
| 用户搜索路径 | 用户从哪些词开始，最终到达该ASIN的路径 |
| 场景关键词 | 与产品相关的使用场景类关键词 |
| 长尾需求 | 细分的、低竞争长尾搜索需求 |
| 情绪价值 | 用户搜索中体现的情感/情绪需求 |
| 用户动机 | 用户购买/搜索该产品的深层动机 |
| 文化心理 | 与产品相关的文化背景、节日、心理因素 |
| 隐藏需求 | 用户未直接表达但搜索行为反映出的需求 |
| 用户语言模式 | 用户描述该产品的自然语言模式 |
| 场景延展机会 | 产品可拓展到的新使用场景 |

### 调用方式

```powershell
mcporter call sif-mcp.{tool_name} "asin={ASIN}" "marketplace=US"
```

### 数据分配原则

- **卖家精灵数据优先用于**：产品基础信息、流量数据、销售数据、评价分析
- **SIF数据优先用于**：用户动机、情绪价值、文化心理、隐藏需求、语言模式、场景延展
- **交叉验证**：两个数据源对同一维度提供信息时，优先采用融合判断

---

## 文件保存路径

- **Seller Sprite版：** `02_Processing/{ASIN}/product_profile.json`
- **双数据源版：** 当前工作目录（`.openclaw\workspace-ceo\`），文件名 `product_profile_{ASIN}.json`

## 来源

产品画像Agent（双数据源版）/SKILL.md + 产品画像Agent（Seller Sprite版）/SKILL.md + 关键词采集Agent/SKILL.md
