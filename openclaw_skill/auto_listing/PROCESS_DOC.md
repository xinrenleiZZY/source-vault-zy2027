# 自动写listing — 详细说明文档

> 文件版本：2026-07-14  
> 主流程：`SKILL.md`（AI Agent 编排）
> MCP 服务：`sellersprite-mcp`（卖家精灵数据源）
> 工作目录：`C:\Users\Administrator\.openclaw\workspace-ceo`

---

## 目录

1. [整体架构](#1-整体架构)
2. [详细流程说明](#2-详细流程说明)
   - 2.1 [批量调度层：多产品串行循环](#21-批量调度层多产品串行循环)
   - 2.2 [阶段一：产品画像Agent](#22-阶段一产品画像agent)
   - 2.3 [阶段二：关键词采集Agent](#23-阶段二关键词采集agent)
   - 2.4 [阶段三：关键词清洗Agent](#24-阶段三关键词清洗agent)
   - 2.5 [阶段四：关键词打分Agent](#25-阶段四关键词打分agent)
   - 2.6 [阶段五：关键词分层与角色定义Agent](#26-阶段五关键词分层与角色定义agent)
   - 2.7 [阶段六：广告投放关键词Agent](#27-阶段六广告投放关键词agent)
   - 2.8 [阶段七：Listing生成Agent](#28-阶段七listing生成agent)
   - 2.9 [阶段八：Listing交付报告Agent](#29-阶段八listing交付报告agent)
   - 2.10 [NAS归集流程](#210-nas归集流程)
3. [重点关注内容](#3-重点关注内容)
4. [已出现的问题及处理方式](#4-已出现的问题及处理方式)
5. [文件与目录结构](#5-文件与目录结构)
6. [关键参数速查](#6-关键参数速查)
7. [05_Knowledge 知识库结构](#7-05_knowledge-知识库结构)

---

## 1. 整体架构

```
飞书《产品信息》表格 ← 输入源（搜索最新版本）
    │
    ▼
┌─ 批量调度：逐列循环 ──────────────────────────────────────┐
│  for 产品 in 表格列:                                        │
│    ├─ 阶段一: 产品画像Agent → product_profile.json          │
│    │    └→ 【Stage Gate 自检】                              │
│    ├─ 阶段二: 关键词采集Agent → keywords_raw.json           │
│    │    └→ 【Stage Gate 自检】                              │
│    ├─ 阶段三: 关键词清洗Agent → keywords_clean.json         │
│    │    └→ 【Stage Gate 自检】                              │
│    ├─ 阶段四: 关键词打分Agent → keywords_scored.json        │
│    │    └→ 【Stage Gate 自检】                              │
│    ├─ 阶段五: 关键词分层Agent → keywords_layered.json       │
│    │    └→ 【Stage Gate 自检】                              │
│    ├─ 阶段六: 广告关键词Agent → 广告关键词-{ASIN}.xlsx      │
│    │    └→ 【Stage Gate 自检 + NAS归集】                    │
│    ├─ 阶段七: Listing生成Agent → listing_draft.json         │
│    │    └→ 【Stage Gate 自检（禁用词扫描）】                 │
│    └─ 阶段八: 交付报告Agent → listing交付报告-{ASIN}.docx   │
│         └→ 【Stage Gate 自检 + NAS归集】                    │
└──────────────────────────────────────────────────────────────┘
    │
    ▼
全部产品完成 → 输出完成报告
```

**核心依赖：**
- **卖家精灵MCP（sellersprite-mcp）**：通过 `mcporter` 调用，提供ASIN画像、关键词、流量等数据。
- **飞书云空间**：存储《产品信息》Excel表格，按日期命名，按时间取最新版。
- **Python环境**：`python-docx` 生成交付报告 docx，`openpyxl` 生成广告关键词 xlsx。
- **NAS路径**：`\\NASGZhzx\00运营部共享\自动写listing成品\` 最终交付物归集。

**执行约束：**
- **逐产品串行**：一个产品完整跑完8阶段 + NAS归集后，才能开始下一个产品。
- **Stage Gate 自检**：每阶段完成后必须立即自检输出文件，通过后才进入下一阶段。
- **主会话执行**：全流程必须在主会话中执行，禁止委托给子代理（`sessions_spawn`）。

---

## 2. 详细流程说明

### 2.1 批量调度层：多产品串行循环

```
启动
 │
 ├─ 搜索飞书最新《产品信息》表格
 │    ├─ 云空间搜索文件名含"产品信息"的文件
 │    ├─ 按时间排序，取最新版本（如 产品信息20260601）
 │    └─ 未找到 → 报错提示
 │
 └─ 逐列循环（N列 = N个产品）
       │
       ├─ 读取列数据：
       │    运营 | 核心参考ASIN | 产品名称 | 核心关键词 | 产品包含
       │    产品数量 | 产品尺寸 | 产品材质 | 核心卖点 | 禁止词 | 其他事项
       │
       ├─ 执行阶段一至八（完整8阶段）
       │    每阶段执行完成后 → Stage Gate 自检
       │    自检不通过 → 自我修正（最多2次）
       │    持续失败 → 记录失败原因，跳过该产品
       │
       ├─ 广告关键词Excel → NAS归集（阶段六后）
       ├─ 交付报告docx → NAS归集（阶段八后）
       │
       └─ 标记产品完成，继续下一个产品...
```

**数据来源说明（《产品信息》表格结构）：**

| 行字段 | 说明 | 必填 |
|:------|:----|:----:|
| 运营 | 运营负责人姓名（用于NAS归集文件夹名） | ✅ |
| 核心参考ASIN | 目标产品ASIN | ✅ |
| 产品名称 | 产品中文名称 | ✅ |
| 核心关键词 | 产品核心关键词（英文） | ✅ |
| 产品包含 | 组件清单 | ✅ |
| 产品数量 | 总件数 | ✅ |
| 产品尺寸 | 各组件尺寸 | ✅ |
| 产品材质 | 材质说明 | ✅ |
| 核心卖点 | 差异化卖点 | ❌ |
| 禁止词/避免方向 | 需要避免的关键词 | ❌ |
| 其他事项 | 额外信息 | ❌ |

**读取方式：** 飞书Bitable/Excel（feishu_drive搜索 → feishu_bitable读取），或本地Excel。

---

### 2.2 阶段一：产品画像Agent

**执行内容：** 使用卖家精灵MCP获取ASIN数据，构建7部分结构化产品画像。

**输入：** ASIN

**输出文件：** `02_Processing/{ASIN}/product_profile.json`

**MCP调用顺序（严格按以下6步）：**

```
1. asin_detail        → 产品基础信息（品牌、类目、价格、评分、Features、LQS）
2. traffic_source     → 流量结构、竞品ASIN
3. review(size=50)    → 用户评价（差评优先1-2星 → 中评3星）
4. traffic_keyword(size=50) → 流量关键词（按搜索量降序）
5. traffic_listing_stat    → 关联流量、竞品关系
6. asin_prediction    → 月度销量预测、峰值月识别
```

**输出画像结构（7部分）：**

| # | 部分 | 核心内容 | 数据来源 |
|:-:|:----|:--------|:---------|
| 1 | 产品基础信息 | 品牌、类目、价格、评分、BSR、LQS等 | asin_detail |
| 2 | 核心功能与卖点 | 5-8个关键功能/Feature | asin_detail → features |
| 3 | 用户痛点 | 差评优先分析，5-8条痛点（含置信度） | review → title+content+star |
| 4 | 使用场景 | 5-7个主要使用场景 | traffic_keyword + review |
| 5 | 用户购买决策因素 | 5-7个关键决策因素 | asin_detail + review + traffic_keyword |
| 6 | 产品差异化 | 核心优势 + 弱点 + 优化方向 | asin_detail + traffic_listing_stat |
| 7 | 产品定位总结 | 目标用户/核心需求/解决方案/使用场景 | 综合 |

**BSR分类标准（产品阶段判断）：**

| BSR范围 | 产品阶段 |
|:--------|:---------|
| <10K | 成熟品 |
| 10K-100K | 成长品 |
| >100K | 新品/弱品 |

**MCP调用格式（PowerShell参考）：**
```powershell
mcporter call sellersprite-mcp.asin_detail "asin={ASIN}" "marketplace=US"
mcporter call sellersprite-mcp.traffic_source "q={ASIN}" "marketplace=US"
mcporter call sellersprite-mcp.review "asin={ASIN}" "marketplace=US" "size=50"
mcporter call sellersprite-mcp.traffic_keyword "asin={ASIN}" "marketplace=US" "size=50" "order.field=searches" "order.desc=true"
mcporter call sellersprite-mcp.traffic_listing_stat "asin={ASIN}" "marketplace=US"
mcporter call sellersprite-mcp.asin_prediction "asin={ASIN}" "marketplace=US"
```

**详细规则：** 见 `05_Knowledge/product-profile-rules/product-profile-structure.md`

---

### 2.3 阶段二：关键词采集Agent

**执行内容：** 从产品画像提取种子词，使用5种方法系统化采集关键词。

**输入：** ASIN + `02_Processing/{ASIN}/product_profile.json`

**输出文件：** `02_Processing/{ASIN}/keywords_raw.json`（50-1500个关键词）

**5种采集方法（严格按顺序执行）：**

```
方法1：ASIN流量词明细反查
  ├─ 从 product_profile 获取峰值月（peakMonth）
  ├─ 翻页拉取 traffic_keyword 全部关键词（非仅size=50）
  └─ 获取搜索量、购买率、竞价等指标

方法2：ASIN转化词反查
  ├─ 调用 keyword_order 接口
  └─ 获取转化优质词 / 平稳词 / 流失词 / 无效曝光词

方法3：ASIN批量关键词扩展
  ├─ 调用 traffic_extend 接口
  └─ 按ASIN筛选高价值关键词

方法4：种子关键词扩展
  ├─ 从 product_profile 提取3-5个种子词
  └─ 调用 keyword_miner 扩展

方法5：场景关键词扩展
  ├─ 组合场景词组（基于使用场景）
  └─ 调用 keyword_research 验证
```

**峰值月选择规则：** `05_Knowledge/keyword-rules/peak-month-selection.md`

**合并策略：** 5种方法结果合并 → 去重（大小写+语义） → 按搜索量降序排列 → 输出50-1500个关键词

**详细规则：** 见 `skills/关键词采集Agent/SKILL.md`、`05_Knowledge/keyword-rules/`

---

### 2.4 阶段三：关键词清洗Agent

**执行内容：** 对关键词池进行标准化、去重、剔除无关词、整合来源标签。

**输入：** `02_Processing/{ASIN}/keywords_raw.json` + `02_Processing/{ASIN}/product_profile.json`

**输出文件：** `02_Processing/{ASIN}/keywords_clean.json`

**5步执行顺序（严格按顺序）：**

```
Step 1: 数据归一化
  ├─ 统一大小写（首字母大写除外）
  ├─ 去除首尾空白和多余空格
  ├─ 去除特殊字符（&, /, -, 括号等保留有意义的部分）
  └─ 标准化单复数/分词形式

Step 2: 语义去重
  ├─ 完全相同的词合并
  ├─ 单复数/分词形式不同的词合并
  └─ 保留搜索量最高的词条

Step 3: 无关剔除（保留优先策略）
  ├─ 对比 product_profile 判断类目相关性
  ├─ 明显无关词（如不同品类词汇）剔除
  └─ 保留有争议的词（宁可保留不可误杀）

Step 4: 来源标签合并
  ├─ 每个词保留完整的来源列表
  └─ 标记来自哪个采集方法

Step 5: 字段完整性检查
  ├─ 确认包含：keyword / searches / purchaseRate / bid / sources
  └─ 缺失字段补充默认值
```

**详细规则：** 见 `skills/关键词清洗Agent/SKILL.md`、`05_Knowledge/keyword-rules/keyword-cleaning-rules.md`

---

### 2.5 阶段四：关键词打分Agent

**执行内容：** 对Clean Pool每个关键词进行四维系统评分（1-5分）。

**输入：** `02_Processing/{ASIN}/keywords_clean.json` + `02_Processing/{ASIN}/product_profile.json`

**输出文件：** `02_Processing/{ASIN}/keywords_scored.json`

**四维评分标准：**

| 维度 | 分值范围 | 评分依据 | 权重 |
|:----|:--------:|:---------|:----:|
| 相关性 (Relevance) | 1-5 | 与产品画像匹配度 | 高 |
| 流量性 (Traffic) | 1-5 | 月搜索量（Searches）| 高 |
| 竞争度 (Competition) | 1-5 | **反向评分**（竞价越低分越高） | 中 |
| 转化性 (Conversion) | 1-5 | 购买率（PurchaseRate）| 高 |

**评分规则细化：**
- 相关性：基于产品类目、功能、场景匹配度打分
- 流量性：搜索量高分段位（如>10000=5分，1000-10000=4分等）
- 竞争度：竞价低分高（低竞争=高分），反映性价比
- 转化性：购买率高分段位

**详细规则：** 见 `skills/关键词打分Agent/SKILL.md`、`05_Knowledge/keyword-rules/four-dimension-scoring.md`

---

### 2.6 阶段五：关键词分层与角色定义Agent

**执行内容：** 将四维评分后的关键词分配到4个战术角色池。

**输入：** `02_Processing/{ASIN}/keywords_scored.json`

**输出文件：** `02_Processing/{ASIN}/keywords_layered.json`

**分层规则（严格优先级，从上到下依次匹配）：**

```
                     ┌─────────────────────────────┐
                     │  Relevance ≥ 4 AND Conv ≥ 4 │ → 核心词
                     │  （高相关 + 高转化）          │    (Core)
                     ├─────────────────────────────┤
                     │  Relevance ≥ 3 AND Traffic≥3 │ → 场景词
                     │  （中高相关 + 中高流量）       │    (Scenario)
                     ├─────────────────────────────┤
                     │  Traffic ≥ 4 AND Conv ≤ 2   │ → 流量词
                     │  （高流量 + 低转化）           │    (Traffic)
                     ├─────────────────────────────┤
                     │  余下所有                     │ → 测试词
                     │                              │    (Test)
                     └─────────────────────────────┘
```

**每个关键词最终归属一个角色池**（满足上层条件就不再向下匹配）。

**详细规则：** 见 `skills/关键词分层与角色定义Agent/SKILL.md`、`05_Knowledge/keyword-rules/keyword-layering-rules.md`

---

### 2.7 阶段六：广告投放关键词Agent

**执行内容：** 生成可直接导入Amazon广告后台的结构化关键词Excel表。

**输入：** `02_Processing/{ASIN}/keywords_layered.json` + `02_Processing/{ASIN}/keywords_scored.json` + `02_Processing/{ASIN}/product_profile.json`

**临时输出：** `C:\Users\Administrator\Downloads\广告关键词-{ASIN}-{产品名称}-{运营}.xlsx`

**最终归集：** `\\NASGZhzx\00运营部共享\自动写listing成品\{运营}\广告关键词-{ASIN}-{产品名称}-{运营}.xlsx`

**Excel表格结构（10列）：**

| 列 | 说明 | 数据来源 |
|:---|:-----|:---------|
| 关键词 | Keyword | keywords_layered |
| 匹配类型 | 广泛/词组/精准 | 根据角色推荐 |
| 建议竞价 | Suggested Bid | bidding-rules 计算 |
| 竞价依据 | 低/中/高/动态 | 竞争度+转化性 |
| 优先级 | 高/中/低 | 四维得分综合 |
| 分层角色 | 核心/场景/流量/测试 | keywords_layered |
| 月搜索量 | Monthly Searches | keywords_scored |
| 竞争度 | Competition | keywords_scored |
| 转化性 | Conversion | keywords_scored |
| 来源标签 | Source Tags | keywords_scored |

**角色配色规则：** 核心词=红色底，场景词=蓝色底，流量词=绿色底，测试词=无色

**NAS归集前验证：**
1. 确认文件为 `.xlsx` 格式
2. 确认包含10列且角色配色保留
3. 文件名格式：`广告关键词-{ASIN}-{产品名称}-{运营}.xlsx`
4. 文件大小 > 1KB

**详细规则：** 见 `skills/广告投放关键词Agent/SKILL.md`、`05_Knowledge/ad-keyword-rules/`

---

### 2.8 阶段七：Listing生成Agent

**执行内容：** 基于分层关键词 + 产品画像 + 飞书《产品信息》，生成完整Listing内容。

**输入：** `02_Processing/{ASIN}/keywords_layered.json` + `02_Processing/{ASIN}/product_profile.json` + 飞书《产品信息》当前列数据

**输出文件：** `02_Processing/{ASIN}/listing_draft.json`

**输出JSON字段：**

| 字段 | 说明 | 约束 |
|:----|:-----|:-----|
| title | 产品标题 | 标准版/分体版，200字符内 |
| bullets | 五点描述（5条） | 标准结构 |
| scqa_bullets | SCQA结构的五点（5条） | SCQA结构 |
| a_plus | A+内容（4段） | 标准结构 |
| scqa_a_plus | SCQA结构的A+（4段） | SCQA结构 |
| search_terms | 后端搜索词 | ≤100字节，无重复词根 |

**两轮生成流程：**

```
第一轮：草稿生成
  ├─ 标题：标准版/分体版选择（根据产品类型）
  ├─ 五点：标准结构（what's included → 材质/尺寸 → 场景 → 差异化 → 保障）
  ├─ SCQA五点：情景→冲突→问题→回答 结构
  ├─ A+：标准4段结构（Hero → 场景 → 差异化 → 规格）
  └─ SCQA A+：SCQA结构A+页面

第二轮：禁用词替换检查
  ├─ 搜索全文禁用词（unique, perfect, durable, premium等）
  ├─ 替换为合规表达
  └─ 确认Search Terms: ≤100字节、无重复词根、来源正确
```

**标题规则：**

| 规则 | 说明 |
|:----|:-----|
| 标准版 | `[产品数量]+[流量大词]+[核心关键词]+[次流量词]+[适用场景/人群]` |
| 分体版 | `{Item Name}: {Item Highlight}` |
| 元素顺序 | 详见 `05_Knowledge/title-rules/title-element-order.md` |
| 字符限制 | 详见 `05_Knowledge/character-limits/all-character-limits.md` |
| 写法禁忌 | 详见 `05_Knowledge/title-rules/title-prohibitions.md` |

**Stage Gate自检（阶段七关键）：**
1. JSON全文搜索禁用词（`unique`, `perfect`, `durable` 等）
2. Search Terms ≤ 100字节、无重复词根
3. Bullet结构合规、标题无重复词、标题尺寸无违规

**详细规则：** 见 `skills/Listing生成Agent/SKILL.md`、`05_Knowledge/title-rules/`、`05_Knowledge/bullet-point-rules/`、`05_Knowledge/a-plus-rules/`、`05_Knowledge/search-terms-rules/`、`05_Knowledge/forbidden-words/`

---

### 2.9 阶段八：Listing交付报告Agent

**执行内容：** 融合所有前序Agent输出和飞书《产品信息》表格，生成最终docx交付报告。

**输入：** 阶段一~七所有输出 + 飞书《产品信息》当前列数据

**临时输出：** `C:\Users\Administrator\Downloads\listing交付报告-{ASIN}-{产品名称}-{运营}.docx`

**最终归集：** `\\NASGZhzx\00运营部共享\自动写listing成品\{运营}\listing交付报告-{ASIN}-{产品名称}-{运营}.docx`

**报告结构（9部分）：**

| 部分 | 内容 | 数据来源 |
|:----|:-----|:---------|
| 1. 产品信息摘要 | ASIN、产品名称、运营、核心卖点 | 飞书 + 阶段一 |
| 2. 产品画像 | 7部分画像摘要 | 阶段一 |
| 3. 标题 | 标准版 + 分体版 | 阶段七 |
| 4. 五点（标准） | 5条Bullet Points | 阶段七 |
| 5. 五点（SCQA） | 5条SCQA Bullet Points | 阶段七 |
| 6. A+（标准） | 4段A+内容 | 阶段七 |
| 7. A+（SCQA） | 4段SCQA A+内容 | 阶段七 |
| 8. Search Terms | 后端搜索词字段 | 阶段七 |
| 9. 风险说明 + 导出文件 | 禁用词已替换说明、NAS文件清单 | 阶段七 + 阶段六 |

**NAS归集前验证：**
1. 确认文件为 `.docx` 格式（由 `python-docx` 生成）
2. 文件名格式：`listing交付报告-{ASIN}-{产品名称}-{运营}.docx`
3. 文件大小 > 1KB

**详细规则：** 见 `skills/Listing交付报告生成Agent/SKILL.md`、`05_Knowledge/delivery-report-rules/report-structure.md`

---

### 2.10 NAS归集流程

```
文件归集
 │
 ├─ 判断是否为第一次执行
 │    ├─ 是 → 目标路径: \\NASGZhzx\00运营部共享\自动写listing成品\{运营}\
 │    └─ 否 → 目标路径: \\NASGZhzx\00运营部共享\重写存放点\{运营}\
 │             文件名前缀: 重写{YYYYMMDDHHMM}-
 │             （不得覆盖已有同名文件）
 │
 ├─ 阶段六归集（广告关键词Excel）
 │    ├─ 归集前验证：.xlsx格式 / 10列 / 命名规范 / >1KB
 │    ├─ 复制到目标路径
 │    └─ 验证：文件存在 / 大小一致 / 时间戳一致 / 命名规范
 │
 ├─ 阶段八归集（交付报告docx）
 │    ├─ 归集前验证：.docx格式 / 命名规范 / >1KB
 │    ├─ 复制到目标路径
 │    └─ 验证：文件存在 / 大小一致 / 时间戳一致 / 命名规范
 │
 └─ 运营文件夹不存在时，自动创建
```

**NAS验证步骤（强制）：**
1. `dir \\NASGZhzx\00运营部共享\自动写listing成品\{运营}\` 确认文件存在
2. 对比Downloads中文件和NAS文件大小
3. 确认修改时间一致（同一份文件）
4. 文件名格式匹配 `{前缀}-{ASIN}-{产品名称}-{运营}.{ext}`
5. 文件大小 > 1KB（防止空文件）

**详细规则：** 见 `05_Knowledge/nas-rules/` 目录下三个文件

---

## 3. 重点关注内容

### 3.1 逐产品串行执行

一个产品必须**完整跑完8个阶段**（含NAS归集）后，才能开始下一个产品。不允许多产品并行，也不允许跨产品跳阶段执行。

### 3.2 Stage Gate 自检机制

每个阶段完成后**必须**停在原地检查该阶段输出：

| 阶段 | 自检要点 |
|:----|:---------|
| 阶段二 | 抽查 `keywords_raw.json` 是否存在类目无关词（如 `sunglasses`、`toys` 等） |
| 阶段三 | 确认无关词剔除已执行，来源标签和字段完整性未丢失 |
| 阶段七 | JSON全文搜索禁用词、Search Terms ≤100字节无重复词根、Bullet结构合规 |
| 阶段六/八 | NAS归集后验证文件存在、命名正确、大小合理 |

- 自检不通过 → 立即修正当前阶段，不得带问题进入下一阶段
- 同一问题连续失败 → 重新读取对应知识规则后再执行
- 持续循环无法通过 → 记录失败原因，跳过该产品，继续下一个

### 3.3 主会话执行要求

全流程必须在**主会话**中逐阶段执行，禁止把全流程委托给子代理（`sessions_spawn`）。子代理不适合承担以下关键自检：
- 禁用词替换检查
- 五点结构规则检查
- 标题重复词与尺寸违规检查
- NAS文件大小、时间戳、命名验证

允许委托给子代理的仅限低耦合辅助任务：单次API调用、单个MCP数据抓取、文件下载、简单格式转换。

### 3.4 断点续传

每个阶段完成后保留输出文件到 `02_Processing/{ASIN}/`，支持从任意阶段重新执行。执行前检查每个阶段输出文件是否存在，存在则跳过（标注 ✅ 已存在），不存在则执行。

断点续传也适用于多产品场景，每个产品独立检查。

### 3.5 卖家精灵MCP配置

| 项目 | 配置 |
|:----|:-----|
| 服务 | `sellersprite-mcp` |
| 调用方式 | `mcporter call sellersprite-mcp.{tool_name}` |
| 工作目录 | `C:\Users\Administrator\.openclaw\workspace-ceo` |
| MCP Server | `https://mcp.sellersprite.com/mcp`（需要secret-key） |

### 3.6 飞书表格数据源

- 搜索文件名包含"产品信息"的文件，按时间排序取最新版本
- 每列 = 一个产品，行 = 字段
- 核心必填字段：运营、核心参考ASIN、产品名称、核心关键词、产品包含、产品数量、产品尺寸、产品材质

### 3.7 重写文件归集规则

**判断条件：** 非第一次执行（因修正错误/调整规则等原因重新跑的某个或某些阶段）

- 归集路径改为：`\\NASGZhzx\00运营部共享\重写存放点\{运营}\`
- 文件名前缀：`重写{YYYYMMDDHHMM}-`（24小时制，12位）
  - 示例：`重写202606091101-listing交付报告-{ASIN}-{产品名称}-{运营}.docx`
- 不得覆盖重写存放点中已有的同名文件

---

## 4. 已出现的问题及处理方式

### 问题 1：阶段输出文件被跳过（未执行真正的自检）

**现象：** 某些阶段执行后直接跳入下一阶段，未验证输出文件质量，导致后续阶段使用错误数据。

**处理方式：** 强制在每个阶段完成后执行 Stage Gate 自检：
- 阶段二/三：抽查关键词是否存在类目无关词
- 阶段七：JSON全文扫描禁用词、Search Terms合规性
- 阶段六/八：NAS归集后验证文件存在性和命名规范

---

### 问题 2：NAS 归集后未验证文件

**现象：** 文件复制到NAS后直接汇报"已完成"，实际目标路径文件缺失或命名异常（如带 `_v2` 后缀）。

**处理方式：** 归集后执行5步验证流程：
1. `dir` 确认文件存在
2. 对比Downloads和NAS文件大小
3. 确认修改时间一致
4. 文件名格式匹配规范
5. 文件大小 >1KB

---

### 问题 3：禁用词替换不彻底

**现象：** Listing 中仍包含 `unique`、`perfect`、`durable`、`premium` 等Amazon禁用/受限词，可能导致Listing被拒或降权。

**处理方式：** 阶段七第二阶段执行全量禁用词扫描，逐条检查 title / bullets / a+ / search_terms 所有字段。

---

### 问题 4：Search Terms 超过100字节

**现象：** Search Terms 字段超过Amazon规定的100字节限制，导致后端搜索词被截断。

**处理方式：** 生成后严格按UTF-8编码计算字节长度，超过时自动裁剪并移除重复词根。

---

### 问题 5：广告关键词Excel配色丢失

**现象：** 生成的 xlsx 文件中角色配色（核心词红色、场景词蓝色等）未被正确应用。

**处理方式：** 使用 openpyxl 的 `PatternFill` 按角色设置单元格底色，归集前验证配色是否存在。

---

### 问题 6：多产品串行被错误改为并行

**现象：** 批量调度时同时处理多个ASIN，导致输出文件混淆、ASIN不匹配。

**处理方式：** 严格遵循逐产品串行规则，一个产品完成所有阶段后才开始下一个。每个产品的输出独立存储在 `02_Processing/{ASIN}/` 目录下。

---

### 问题 7：全流程被委托给子代理

**现象：** 使用 `sessions_spawn` 把整个 pipeline 丢给子代理执行，导致 Stage Gate 自检被跳过、NAS验证缺失。

**处理方式：** 强制主会话直接执行全流程编排和最终自检。子代理仅限单次MCP调用等低耦合任务。

---

### 问题 8：飞书表格读取失败（文件版本错误）

**现象：** 读取了错误的日期版本，或文件名不包含"产品信息"导致搜索不到。

**处理方式：** 文件名必须带日期（如 `产品信息20260601`），搜索时按时间排序取最新版本。搜索不到时明确报错提示。

---

### 问题 9：阶段七生成的Listing JSON中包含禁用词

**现象：** 即使在草稿中使用过禁用词，但第二轮替换检查未能100%覆盖。

**处理方式：** 在第二阶段使用自动化全量搜索脚本，对所有文本字段执行禁用词列表匹配，替换后再进行第二轮验证。

---

### 问题 10：交付报告docx无法正常打开

**现象：** 生成的 docx 文件因 `python-docx` 版本兼容性问题或内容格式错误导致无法打开。

**处理方式：** 生成后立即在本地尝试打开验证。确认使用了正确的 `python-docx` API，避免写入损坏的XML结构。

---

## 5. 文件与目录结构

```
auto_listing/
├── SKILL.md                          ← 主流程编排文件（入口）
├── PROCESS_DOC.md                    ← 本文档（详细说明）
├── 00_Config/
│   └── sellersprite_schema.json      ← 卖家精灵MCP schema（所有工具定义）
├── 01_Input/
│   └── feishu/
│       └── README.md                 ← 飞书输入说明
├── 02_Processing/                    ← 各ASIN处理中间文件
│   ├── {ASIN}/
│   │   ├── product_profile.json      ← 阶段一输出
│   │   ├── keywords_raw.json         ← 阶段二输出
│   │   ├── keywords_clean.json       ← 阶段三输出
│   │   ├── keywords_scored.json      ← 阶段四输出
│   │   ├── keywords_layered.json     ← 阶段五输出
│   │   ├── listing_draft.json        ← 阶段七输出
│   │   └── listing_draft_alt.json    ← 阶段七备选方案
│   ├── B0F7LLV8B7/                   ← 示例ASIN目录
│   ├── B0F4R3M4SV/                   ← 示例ASIN目录
│   └── ...（更多ASIN）
└── 05_Knowledge/                     ← 知识库（规则/示例/参考）
    ├── a-plus-rules/                 ← A+内容规则
    ├── ad-keyword-rules/             ← 广告关键词规则
    ├── bullet-point-rules/           ← 五点描述规则
    ├── character-limits/             ← 字符限制
    ├── data-source-rules/            ← MCP数据来源规则
    ├── delivery-report-rules/        ← 交付报告规则
    ├── examples/                     ← 各模块示例
    ├── forbidden-words/              ← 禁用词列表和替换规则
    ├── keyword-rules/                ← 关键词全流程规则
    ├── listing-rules/                ← Listing生成规则
    ├── naming-conventions/           ← 文件命名规范
    ├── nas-rules/                    ← NAS归集规则
    ├── process-rules/                ← 流程执行规则
    ├── product-profile-rules/        ← 产品画像规则
    ├── search-terms-rules/           ← Search Terms规则
    ├── seasonal-category-rules/      ← 季节性品类规则
    └── title-rules/                  ← 标题规则
```

---

## 6. 关键参数速查

### 全局参数

| 参数 | 类型 | 来源 | 说明 |
|:----:|:----:|:----:|------|
| ASIN | string | 飞书《产品信息》逐列读取 | 目标产品ASIN |
| 产品名称 | string | 飞书《产品信息》 | 产品中文/英文名称 |
| 运营 | string | 飞书《产品信息》 | 运营负责人姓名 |
| 产品数量 | number | 飞书列数 | 表格中共几个产品 |
| marketplace | string | 固定值 | `US` |
| peakMonth | string | 阶段一计算 | YYYYMM格式 |

### 阶段输出文件

| 阶段 | 文件名 | 路径 |
|:----:|:------|:----|
| 一 | `product_profile.json` | `02_Processing/{ASIN}/` |
| 二 | `keywords_raw.json` | `02_Processing/{ASIN}/` |
| 三 | `keywords_clean.json` | `02_Processing/{ASIN}/` |
| 四 | `keywords_scored.json` | `02_Processing/{ASIN}/` |
| 五 | `keywords_layered.json` | `02_Processing/{ASIN}/` |
| 六 | `广告关键词-{ASIN}-{产品名称}-{运营}.xlsx` | Downloads → NAS |
| 七 | `listing_draft.json` | `02_Processing/{ASIN}/` |
| 八 | `listing交付报告-{ASIN}-{产品名称}-{运营}.docx` | Downloads → NAS |

### 卖家精灵MCP接口速查

| 接口 | 用途 | 阶段 |
|:----|:-----|:----:|
| `asin_detail` | 产品基础信息 | 一 |
| `traffic_source` | 流量结构、竞品 | 一 |
| `review` | 用户评价(差评优先) | 一 |
| `traffic_keyword` | 流量关键词 | 一、二 |
| `traffic_listing_stat` | 关联流量 | 一 |
| `asin_prediction` | 销量预测、峰值月 | 一 |
| `keyword_order` | 转化词反查 | 二 |
| `traffic_extend` | 批量扩展 | 二 |
| `keyword_miner` | 种子扩展 | 二 |
| `keyword_research` | 场景验证 | 二 |

### NAS路径

| 用途 | 路径 |
|:----|:-----|
| 首次归集 | `\\NASGZhzx\00运营部共享\自动写listing成品\{运营}\` |
| 重写归集 | `\\NASGZhzx\00运营部共享\重写存放点\{运营}\` |

---

## 7. 05_Knowledge 知识库结构

```
05_Knowledge/
├── a-plus-rules/
│   ├── aplus-material-rule.md          ← A+素材规则
│   ├── scqa-aplus-structure.md         ← SCQA A+结构
│   └── standard-aplus-structure.md     ← 标准A+结构
├── ad-keyword-rules/
│   ├── agent-references/               ← Agent参考（输入/输出格式）
│   ├── ad-keyword-color-rules.md       ← 角色配色规则
│   ├── ad-keyword-sorting.md           ← 排序规则
│   ├── ad-keyword-table-fields.md      ← 表格字段说明
│   └── bidding-rules.md                ← 竞价建议规则
├── bullet-point-rules/
│   ├── bullet1-whats-included.md       ← 第一条（包含内容）
│   ├── bullet3-size-material.md        ← 第三条（尺寸/材质）
│   ├── scqa-bullet-structure.md        ← SCQA结构
│   ├── size-source-rule.md             ← 尺寸来源规则
│   └── standard-bullet-structure.md    ← 标准五点结构
├── character-limits/
│   └── all-character-limits.md         ← 所有字符限制
├── data-source-rules/
│   └── mcp-data-source-rules.md        ← MCP数据来源规则
├── delivery-report-rules/
│   └── report-structure.md             ← 交付报告结构
├── examples/
│   ├── ad-keyword-examples.md          ← 广告关键词示例
│   ├── aplus-examples.md               ← A+示例
│   ├── keyword-collection-examples.md  ← 关键词采集示例
│   ├── product-profile-examples.md     ← 产品画像示例
│   ├── scqa-examples.md                ← SCQA示例
│   ├── search-terms-examples.md        ← Search Terms示例
│   └── title-examples.md               ← 标题示例
├── forbidden-words/
│   ├── forbidden-words-list.md         ← 禁用词列表
│   └── two-round-replacement.md        ← 两轮替换规则
├── keyword-rules/
│   ├── agent-references/               ← Agent参考
│   ├── four-dimension-scoring.md       ← 四维评分
│   ├── irrelevant-keyword-filter.md    ← 无关词过滤
│   ├── keyword-cleaning-rules.md       ← 清洗规则
│   ├── keyword-layering-rules.md       ← 分层规则
│   ├── keyword-pool-merge-rules.md     ← 词组合并规则
│   ├── peak-month-selection.md         ← 峰值月选择
│   └── traffic-keyword-rules.md        ← 流量词规则
├── listing-rules/
│   ├── agent-references/               ← Agent参考
│   └── no-reference-asin-in-listing.md ← Listing中禁用参考ASIN
├── naming-conventions/
│   └── all-naming-conventions.md       ← 所有文件命名规范
├── nas-rules/
│   ├── file-format-validation.md       ← 文件格式验证
│   ├── nas-collection-rules.md         ← NAS归集规则
│   ├── nas-verification-rules.md       ← NAS验证规则
│   └── rewrite-collection-rules.md     ← 重写归集规则
├── process-rules/
│   ├── main-session-only-full-pipeline.md ← 主会话执行规则
│   └── stage-self-check-rules.md       ← 阶段自检规则
├── product-profile-rules/
│   └── product-profile-structure.md    ← 产品画像结构
├── search-terms-rules/
│   ├── search-terms-byte-limit.md      ← 字节限制
│   └── search-terms-rules.md           ← Search Terms规则
├── seasonal-category-rules/
│   └── seasonal-category-rules.md      ← 季节性品类规则
└── title-rules/
    ├── title-element-order.md          ← 标题元素顺序
    ├── title-prohibitions.md           ← 标题写法禁忌
    ├── title-rule-01-standard.md       ← 标准版标题
    └── title-rule-02-item-name-highlight.md ← 分体版标题
```

---

## 附录：执行方式速查

### 完整流程执行（飞书群触发）
```
在飞书群@虾掌柜 → 自动写listing
→ 自动搜索最新《产品信息》表格
→ 解析表格所有列（每列=1个产品）
→ 逐产品执行阶段一至八
→ 每个产品完成后文件归集到NAS
→ 所有产品完成后输出完成报告
```

### 手动指定表格
```
自动写listing 表格:{飞书表格链接/文件路径}
```

### 单产品执行
```
自动写listing ASIN:{ASIN} 产品:{产品名称} 运营:{运营名}
```

### 完成报告格式
```
📊 自动写listing完成报告
━━━━━━━━━━━━━━━━━━━━━━━━━
📋 产品总数量：N（飞书表格列数）
✅ 成功数量：M（完整跑完8阶段并成功归集NAS）
❌ 失败数量：K

📝 失败明细：
  产品1（ASIN: XXXX）：
    ├─ 卡在阶段：阶段三
    └─ 原因：xxx

📂 NAS输出路径：
  \\NASGZhzx\00运营部共享\自动写listing成品\
```
