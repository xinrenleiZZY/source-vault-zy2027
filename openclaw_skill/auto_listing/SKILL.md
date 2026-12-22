---
# 不要询问 直接完成任务，然后把结果反馈到群里
name: 自动写listing
description: 自动化Amazon Listing全流程。从产品画像到交付报告，8个Agent按顺序串联执行。输入ASIN和飞书《产品信息》，自动完成产品画像分析→关键词采集→关键词清洗→关键词打分→关键词分层→广告关键词生成→Listing生成→最终交付报告。适用场景：(1) 需要一键跑完整个Listing生成流程，(2) 新品上架需要完整的关键词策略+Listing内容+广告投放表，(3) 需要标准化的Listing交付。触发词：自动写listing、跑listing全流程、一键生成listing、完整的listing、全流程、full listing pipeline、run all agents。
---

# 自动写listing — 8阶段全流程

## 流程总览

```
飞书《产品信息》表格 → 逐列循环处理
    │
    ▼
┌─ 产品1 ──────────────────────────────────────────────────────┐
│ 阶段一: 产品画像Agent → 02_Processing/{ASIN}/product_profile.json
│    │  └→ 【Stage Gate 验收：阶段一】                           │
│    ▼                                                           │
│ 阶段二: 关键词采集Agent → 02_Processing/{ASIN}/keywords_raw.json
│    │  └→ 【Stage Gate 验收：阶段二】                           │
│    ▼                                                           │
│ 阶段三: 关键词清洗Agent → 02_Processing/{ASIN}/keywords_clean.json
│    │  └→ 【Stage Gate 验收：阶段三】                           │
│    ▼                                                           │
│ 阶段四: 关键词打分Agent → 02_Processing/{ASIN}/keywords_scored.json
│    │  └→ 【Stage Gate 验收：阶段四】                           │
│    ▼                                                           │
│ 阶段五: 关键词分层与角色定义Agent → 02_Processing/{ASIN}/keywords_layered.json
│    │  └→ 【Stage Gate 验收：阶段五】                           │
│    ▼                                                           │
│ 阶段六: 广告投放关键词Agent → 广告关键词-{ASIN}-...xlsx
│    │  └→ 【Stage Gate 验收：阶段六】                           │
│    ▼                                                           │
│ 阶段七: Listing生成Agent → 02_Processing/{ASIN}/listing_draft.json
│    │  └→ 【Stage Gate 验收：阶段七】                           │
│    ▼                                                           │
│ 阶段八: Listing交付报告Agent → listing交付报告-{ASIN}-...docx
│    │  └→ 【Stage Gate 验收：阶段八】                           │
│ 输出到NAS: \\NASGZhzx\00运营部共享\自动写listing成品\{运营}\ │
└─────────────────────────────────────────────────────────────────┘
    │ (一个产品完成 → 循环下一个)
    ▼
┌─ 产品2 ─── ... ──────────────────────────────────────────────┐
└───────────────────────────────────────────────────────────────┘
    │
    ▼
全部产品完成 → 输出完成报告
```

## 数据流

| 阶段输出 | 流向 | 阶段输入 |
|---------|:----:|---------|
| `02_Processing/{ASIN}/product_profile.json` | → 阶段二 | 关键词采集Agent的种子词来源 |
| `02_Processing/{ASIN}/product_profile.json` | → 阶段三 | 关键词清洗Agent的产品画像判断 |
| `02_Processing/{ASIN}/keywords_clean.json` + `02_Processing/{ASIN}/product_profile.json` | → 阶段四 | 四维评分输入 |
| `02_Processing/{ASIN}/keywords_scored.json` | → 阶段五 | 分层规则输入 |
| `02_Processing/{ASIN}/keywords_layered.json` + `02_Processing/{ASIN}/keywords_scored.json` + `02_Processing/{ASIN}/product_profile.json` | → 阶段六 | 广告关键词表 |
| `02_Processing/{ASIN}/keywords_layered.json` + `02_Processing/{ASIN}/product_profile.json` + 飞书产品信息 | → 阶段七 | Listing内容生成 |
| 阶段一~七所有输出 + 飞书《产品信息》表格 | → 阶段八 | 最终交付报告 |

## 前置条件

- 卖家精灵MCP已配置（`mcporter`可用）
- 工作目录：`C:\Users\Administrator\.openclaw\workspace-ceo`
- 飞书《产品信息》表格可访问（搜索带日期的文件名）
- Python环境 + `python-docx`（阶段八生成docx）
- NAS路径可访问：`\\NASGZhzx\00运营部共享\自动写listing成品\`

## 参数（全局变量）

| 参数 | 类型 | 来源 | 说明 |
|:----:|:----:|:----:|------|
| ASIN | string | 飞书《产品信息》逐列读取 | 目标产品ASIN |
| 产品名称 | string | 飞书《产品信息》逐列读取 | 产品中文/英文名称 |
| 运营 | string | 飞书《产品信息》逐列读取 | 运营负责人姓名 |
| 产品数量 | number | 飞书《产品信息》列数 | 表格中共几个产品 |
| marketplace | string | 固定值 | `US` |
| peakMonth | string | 阶段一计算 | YYYYMM格式 |

## 触发方式（新增）

### 飞书群触发
在飞书群@虾掌柜 说：**`自动写listing`**

系统自动执行：
1. ✅ **自动搜索最新《产品信息》表格**
   - 在飞书云空间搜索文件名包含 `产品信息` 的文件
   - 按时间排序，取**最新版本**（文件名带日期：如 `产品信息20260601`、`产品信息20260602`）
   - 如果找不到 → 报错提示"未找到产品信息表格，请确认文件名"

2. ✅ **解析表格结构**
   - 每列 = 一个产品
   - 行 = 字段（核心参考ASIN、产品名称、产品包含、产品数量、产品尺寸、产品材质、核心卖点、禁止词、其他事项、运营等）
   - 提取所有列的产品数据

### 手动指定触发
```
自动写listing 表格:{飞书表格链接}
自动写listing ASIN:{ASIN} 产品:{产品名称} 运营:{运营名}
```

## 执行流程（多产品循环）

### 逐产品循环规则

```
表格有 N 列（N个产品）
for i = 1 to N:
   读取第 i 列的产品信息
   → 提取 ASIN、产品名称、运营、产品包含、尺寸、材质等字段
   → 执行阶段一至八（完整8阶段流程）
   → 生成广告关键词Excel
   → 生成Listing交付报告docx
   → 两个文件转存到NAS对应运营文件夹
   → 标记产品i完成
   继续产品i+1...
```

**严格约束：**
- 一个产品必须**完整跑完8个阶段**（含NAS归集）后，才能开始下一个产品
- 每阶段执行完成后必须执行 Stage Gate 验收，通过才进入下一阶段
- 如果某个产品在某阶段验收不通过 → 自我修正循环，通过后才继续
- 持续循环无法通过时 → 记录失败原因，跳过该产品，继续下一个产品
- 失败产品不阻塞后续产品

### 数据来源说明

《产品信息》表格结构中，每一列代表一个产品，行字段对应：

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

### 读取方式
- **飞书Bitable/Excel**：使用 feishu_drive 搜索最新版本 → 使用 feishu_bitable 或飞书API读取数据
- **本地Excel**：从飞书下载后读取，或直接使用飞书在线表格

---

## 各阶段详细说明

> ⚠️ 以下每个阶段均引用了独立的 SKILL.md 文件，完整执行细节请参阅对应文件。
> 本文件为**流程编排文件**，不修改各阶段原始SKILL内容。

---

### 阶段一：产品画像Agent

**执行内容：** 使用**卖家精灵MCP**获取ASIN数据，构建结构化产品画像。

**输入：** ASIN

**输出文件：** `02_Processing/{ASIN}/product_profile.json`

**详细规则：** 见 `skills/产品画像Agent/SKILL.md`、`05_Knowledge/product-profile-rules/product-profile-structure.md`

**执行顺序：**
1. `asin_detail` → 2. `traffic_source` → 3. `review`(size=50) → 4. `traffic_keyword`(size=50) → 5. `traffic_listing_stat` → 6. `asin_prediction`
→ 输出结构化画像

---

### 阶段二：关键词采集Agent

**执行内容：** 从产品画像提取种子词，使用5种方法系统化采集关键词（ASIN流量词明细、ASIN转化词反查、ASIN批量扩展、种子扩展、场景扩展）。

**输入：** ASIN + `02_Processing/{ASIN}/product_profile.json`

**输出文件：** `02_Processing/{ASIN}/keywords_raw.json`

**详细规则：** 见 `skills/关键词采集Agent/SKILL.md`、`05_Knowledge/keyword-rules/peak-month-selection.md`

**执行顺序：**
1. **方法1：ASIN流量词明细反查** — 确定峰值月 → 翻页拉取 `traffic_keyword` 全部关键词
2. **方法2：ASIN转化词反查** — 调用 `keyword_order` 获取转化优质词/平稳词/流失词/无效曝光词
3. **方法3：ASIN批量关键词扩展** — 调用 `traffic_extend` 按ASIN筛选高价值关键词
4. **方法4：种子关键词扩展** — 提取3-5个种子词 → `keyword_miner` 扩展
5. **方法5：场景关键词扩展** — 组合场景词组 → `keyword_research` 验证
6. 合并去重、排序、输出50-1500个关键词

---

### 阶段三：关键词清洗Agent

**执行内容：** 对关键词池进行标准化、去重、剔除无关词、整合来源标签。

**输入：** `02_Processing/{ASIN}/keywords_raw.json` + `02_Processing/{ASIN}/product_profile.json`

**输出文件：** `02_Processing/{ASIN}/keywords_clean.json`

**详细规则：** 见 `skills/关键词清洗Agent/SKILL.md`、`05_Knowledge/keyword-rules/keyword-cleaning-rules.md`

**执行顺序（5步严格按顺序）：**
1. 数据归一化 → 2. 语义去重 → 3. 无关剔除(保留优先策略) → 4. 来源标签合并 → 5. 字段完整性检查

---

### 阶段四：关键词打分Agent

**执行内容：** 对Clean Pool每个关键词进行四维系统评分（1-5分）。

**输入：** `02_Processing/{ASIN}/keywords_clean.json` + `02_Processing/{ASIN}/product_profile.json`

**输出文件：** `02_Processing/{ASIN}/keywords_scored.json`

**详细规则：** 见 `skills/关键词打分Agent/SKILL.md`、`05_Knowledge/keyword-rules/four-dimension-scoring.md`

**四维评分：** 相关性(1-5) / 流量性(1-5) / 竞争度(1-5反向) / 转化性(1-5)

---

### 阶段五：关键词分层与角色定义Agent

**执行内容：** 将四维评分后的关键词分配到4个战术角色池（核心词/场景词/流量词/测试词）。

**输入：** `02_Processing/{ASIN}/keywords_scored.json`

**输出文件：** `02_Processing/{ASIN}/keywords_layered.json`

**详细规则：** 见 `skills/关键词分层与角色定义Agent/SKILL.md`、`05_Knowledge/keyword-rules/keyword-layering-rules.md`

**分层规则（严格优先级）：**
```
relevance≥4 AND conversion≥4 → 核心词
relevance≥3 AND traffic≥3   → 场景词
traffic≥4 AND conversion≤2   → 流量词
余下所有                      → 测试词
```

---

### 阶段六：广告投放关键词Agent

**执行内容：** 生成可直接导入Amazon广告后台的结构化关键词Excel表。

**输入：** `02_Processing/{ASIN}/keywords_layered.json` + `02_Processing/{ASIN}/keywords_scored.json` + `02_Processing/{ASIN}/product_profile.json`

**临时输出：** `C:\Users\Administrator\Downloads\广告关键词-{ASIN}-{产品名称}-{运营}.xlsx`

**最终归集：** `\\NASGZhzx\00运营部共享\自动写listing成品\{运营}\广告关键词-{ASIN}-{产品名称}-{运营}.xlsx`

**详细规则：** 见 `skills/广告投放关键词Agent/SKILL.md`、`05_Knowledge/ad-keyword-rules/`

**表格：** 10列（关键词/匹配类型/建议竞价/竞价依据/优先级/分层角色/月搜索量/竞争度/转化性/来源标签）+ 角色配色

---

### 阶段七：Listing生成Agent

**执行内容：** 基于分层关键词+产品画像+飞书《产品信息》，生成完整Listing内容。

**输入：** `02_Processing/{ASIN}/keywords_layered.json` + `02_Processing/{ASIN}/product_profile.json` + 飞书《产品信息》当前列数据

**输出文件：** `02_Processing/{ASIN}/listing_draft.json`

**详细规则：** 见 `skills/Listing生成Agent/SKILL.md`、`05_Knowledge/title-rules/`、`05_Knowledge/bullet-point-rules/`、`05_Knowledge/a-plus-rules/`、`05_Knowledge/search-terms-rules/`、`05_Knowledge/forbidden-words/`

**输出JSON字段：** title / bullets(5条) / SCQA bullets(5条) / a+(4段) / SCQA a+(4段) / search_terms

**两轮生成：** 草稿 → 禁用词替换检查

---

### 标题规则

标题规则已迁移至 `05_Knowledge/title-rules/`。

| 规则 | 路径 |
|:----|:-----|
| 标题规则1（标准版） | `05_Knowledge/title-rules/title-rule-01-standard.md` |
| 标题规则2（分体版） | `05_Knowledge/title-rules/title-rule-02-item-name-highlight.md` |
| 标题元素顺序 | `05_Knowledge/title-rules/title-element-order.md` |
| 标题字符限制 | `05_Knowledge/character-limits/all-character-limits.md` |
| 标题写法禁忌 | `05_Knowledge/title-rules/title-prohibitions.md` |
| 标题示例 | `05_Knowledge/examples/title-examples.md` |

**标准版结构：** `[产品数量]+[流量大词]+[核心关键词]+[次流量词]+[适用场景/人群]`
**分体版结构：** `{Item Name}: {Item Highlight}`

完整规则见各Knowledge文件。

---

### 阶段八：Listing交付报告Agent

**执行内容：** 融合所有前序Agent输出和飞书《产品信息》表格，生成最终docx交付报告。

**输入：** 阶段一~七所有输出 + 飞书《产品信息》当前列数据

**临时输出：** `C:\Users\Administrator\Downloads\listing交付报告-{ASIN}-{产品名称}-{运营}.docx`

**最终归集：** `\\NASGZhzx\00运营部共享\自动写listing成品\{运营}\listing交付报告-{ASIN}-{产品名称}-{运营}.docx`

**详细规则：** 见 `skills/Listing交付报告生成Agent/SKILL.md`、`05_Knowledge/delivery-report-rules/report-structure.md`

**报告结构（9部分）：** 产品信息摘要 / 标题 / 五点(标准+SCQA) / A+(标准+SCQA) / Search Terms / 风险说明 / 导出文件

---

## NAS归集规则

### 目标路径
```
\\NASGZhzx\00运营部共享\自动写listing成品\{运营姓名}\
```

### 归集规则
| 文件类型 | 自动归集到 |
|---------|-----------|
| `广告关键词-{ASIN}-{产品名称}-{运营}.xlsx` | `...\自动写listing成品\{运营}\广告关键词-{ASIN}-{产品名称}-{运营}.xlsx` |
| `listing交付报告-{ASIN}-{产品名称}-{运营}.docx` | `...\自动写listing成品\{运营}\listing交付报告-{ASIN}-{产品名称}-{运营}.docx` |

### 归集时机
- **阶段六完成后**：立即将广告关键词Excel转存到NAS
- **阶段八完成后**：立即将交付报告docx转存到NAS
- 转存后检查目标文件是否存在，确认成功

### 运营文件夹不存在时
- 自动创建 `\NASGZhzx\00运营部共享\自动写listing成品\{运营}\` 文件夹

### 重新执行归集规则
**重新执行定义：** 非第一次执行的任务（因修正错误/调整规则等原因重新跑的某个或某些阶段）。

- 重新执行生成的文件统一归到：`\\NASGZhzx\00运营部共享\重写存放点\`
- 文件名在原有基础上新增前缀 `重写{年月日时分}`（24小时制：YYYYMMDDHH，共10位）
  示例：
  - `重写2026060911-listing交付报告-{ASIN}-{产品名称}-{运营}.docx`
  - `重写2026060911-广告关键词-{ASIN}-{产品名称}-{运营}.xlsx`
- 不得覆盖存放点中已有的同名文件（每次新写一个文件）

---


## 完成报告

跑完**全部产品**后输出汇总报告，格式如下：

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
  产品2（ASIN: XXXX）：
    ├─ 卡在阶段：阶段一
    └─ 原因：xxx

📂 NAS输出路径：
  \\NASGZhzx\00运营部共享\自动写listing成品\
```

---

## 断点续传机制

每个阶段完成后保留输出文件，支持从任意阶段重新执行：

```
阶段一完成 → 02_Processing/{ASIN}/product_profile.json 已生成
阶段二完成 → 02_Processing/{ASIN}/keywords_raw.json 已生成
阶段三完成 → 02_Processing/{ASIN}/keywords_clean.json 已生成
阶段四完成 → 02_Processing/{ASIN}/keywords_scored.json 已生成
阶段五完成 → 02_Processing/{ASIN}/keywords_layered.json 已生成
阶段六完成 → 广告关键词-{ASIN}-{产品名称}-{运营}.xlsx + NAS已归集
阶段七完成 → 02_Processing/{ASIN}/listing_draft.json 已生成
阶段八完成 → listing交付报告-{ASIN}-{产品名称}-{运营}.docx + NAS已归集
```

**断点续传规则：**
1. 执行前检查每个阶段输出文件是否存在于Downloads
2. 存在 → 跳过该阶段（标注 ✅ 已存在）
3. 不存在 → 执行该阶段
4. 支持指定起始阶段（如从阶段四开始）
5. 多产品场景下，每个产品独立检查

---

## 执行方式

### 完整流程执行（推荐）
```
触发词：自动写listing
→ 自动搜索最新《产品信息》表格
→ 解析表格所有列（每个列=1个产品）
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

---

## 输出文件汇总

| 阶段 | 临时文件（02_Processing{ASIN}/ 或 Downloads） | 最终归集（NAS） |
|:----:|:---------------------------------------------|:--------------|
| 一 | `02_Processing/{ASIN}/product_profile.json` | 不归集 |
| 二 | `02_Processing/{ASIN}/keywords_raw.json` | 不归集 |
| 三 | `02_Processing/{ASIN}/keywords_clean.json` | 不归集 |
| 四 | `02_Processing/{ASIN}/keywords_scored.json` | 不归集 |
| 五 | `02_Processing/{ASIN}/keywords_layered.json` | 不归集 |
| 六 | `Downloads\广告关键词-{ASIN}-{产品名称}-{运营}.xlsx` | ✅ `...\自动写listing成品\{运营}\` |
| 七 | `02_Processing/{ASIN}/listing_draft.json` | 不归集 |
| 八 | `Downloads\listing交付报告-{ASIN}-{产品名称}-{运营}.docx` | ✅ `...\自动写listing成品\{运营}\` |

---

## 约束

1. **禁止修改原始SKILL** — 本文件仅编排流程，不修改 `skills/` 下的8个原始SKILL文件
2. **阶段间数据传递** — 必须通过JSON文件传递，每个阶段独立读取上一阶段输出
3. **断点续传** — 支持重新执行、跳过已完成阶段
4. **ASIN一致性** — 所有阶段使用的ASIN必须一致，最终报告中ASIN与阶段一输出一致
5. **逐产品串行** — 一个产品跑完才能开始下一个，不允许多产品并行
6. **NAS归集** — 阶段六/八的输出文件必须转存到NAS对应运营文件夹
7. **异常处理** — 单个产品失败不阻塞后续产品，记录失败原因
8. **P0 阶段验收** — 每阶段执行完成后必须先经过 Stage Gate 验收（最多2次自我修正），未通过则标记该阶段失败、跳过产品

---

## P0 阶段验收机制（Stage Gate）

### 适用范围

阶段一、阶段二、阶段三、阶段四、阶段五、阶段六、阶段七、阶段八

### 执行规则

每个阶段执行完成后，**禁止**直接进入下一阶段。

必须先执行【当前阶段验收任务】：

```
阶段一执行完成
    │
    ▼
【Stage Gate 验收：阶段一】
    │
    ├── 通过 → 进入阶段二
    │
    └── 不通过 → 【自我修正】（最多2次）
                        │
                        ▼
                    重新读取知识库
                    重新执行当前阶段
                    重新验收
                    (若2次仍不通过，记录失败，标记该阶段失败)
```

### 验收规则

1. **读取知识库**：读取当前阶段**实际引用过**的知识库文件集合
   - 验收依据 = 该阶段实际读取过的 `05_Knowledge` 文件，而不是整个目录
   - 如果当前阶段没有读取任何知识库文件 → 判定当前阶段执行失败
   - 必须返回当前阶段，重新查找并读取对应知识库规则，再重新执行
2. **逐项比对**：

   ```
   当前阶段输出结果 VS 实际引用过的知识库规则
   ```

### 通过标准

- 当前阶段输出结果 **100% 符合**当前阶段实际引用过的知识库规则
- 全部符合 → 允许进入下一阶段

### 不通过标准

发现以下任意情况即视为不通过：

| 检查项 | 说明 |
|:------|:-----|
| 遗漏步骤 | 阶段内步骤未按顺序执行 |
| 遗漏规则 | 某条知识库规则未被应用 |
| 输出格式错误 | JSON 结构/xlsx 表格/docx 报告格式不匹配 |
| 关键词规则错误 | 清洗/打分/分层规则不符 |
| 标题规则错误 | 标题1/标题2结构、禁用词、重复词违规 |
| Bullet规则错误 | 五点描述结构、SCQA 结构、Bullet 1/3 规则违规 |
| 属性填写错误 | 产品信息中的属性填写有误 |
| 文件命名错误 | NAS/Downloads 文件名不规范 |
| 使用知识库未定义的方法 | 跨阶段使用非本阶段规则的辅助方法 |
| 使用模型经验替代知识库规则 | 跳过知识库，凭模型经验完成当前阶段 |

### 不通过处理机制

1. **禁止进入下一阶段**
2. **立即执行【自我修正】**（最多2次循环）：
   - 内部记录问题
   - 重新读取知识库（当前阶段实际引用过的文件）
   - 重新执行当前阶段
   - 重新验收
3. 如果2次修正后仍未通过 → 记录失败，标记该阶段失败，跳过该产品
4. **文件覆盖规则**：
   - 重新执行当前阶段时，始终**覆盖**当前阶段的工作文件
   - 禁止创建 `_v2`、`_retry`、`_fixed`、`_final`、`_final2`、`_temp` 等各种后缀的新文件
   - 验收通过之前，当前阶段输出文件视为**临时工作文件**
   - 只有当前阶段验收通过后，文件才视为正式结果
   - 验收循环期间，始终**只有 1 份**当前阶段工作文件存在
   - 下一阶段读取的文件，必须是上一阶段**最后一次验收通过后**的文件
5. **禁止创建以下额外目录**：`rewrite`、`retry`、`history`、`backup`、`stage-gate-rules` 等

### 职责边界

Stage Gate **仅负责校验与修正**：
- ❌ 不负责版本管理
- ❌ 不负责备份管理
- ❌ 不负责历史留存
- ❌ 禁止要求额外的验收清单文件
- ❌ 禁止因为缺少 `stage-gate-rules` 目录而跳过验收

所有修正过程**仅内部记录**，禁止通知用户。

### 禁止行为

| 禁止项 | 说明 |
|:------|:-----|
| 跨阶段读取 | 阶段 N 禁止读取阶段 N+1 的知识库文件（例：阶段三只能读取阶段三相关规则） |
| 通知用户 | 禁止通知用户正在验收、验收失败、修正过程
| 输出验收结果 | 禁止输出「验收通过」「验收失败」「检查项数量」「修正方案」「引用规则文件」 |
| 禁用知识库 | 禁止因为缺少 stage-gate-rules 目录而跳过验收 |

所有检查结果**仅允许内部记录**（如写入本地日志或 JSON 自检字段）。

### 最高优先级原则

```
知识库规则
  ＞ 阶段任务描述
    ＞ 反馈表要求
      ＞ 模型经验
```

- 知识库未定义的行为，**禁止执行**
- 知识库未覆盖的内容，**禁止自主补充**
- **宁可停留在当前阶段，也不要带着错误进入下一阶段**

### 与现有机制的关系

| 现有机制 | 与 Stage Gate 的关系 |
|:---------|:--------------------|
| **经验教训中的自检规则** | Stage Gate 的验收工作直接覆盖这些自检；经验教训中的自检步骤作为 Stage Gate 的辅助检查清单 |
| **断点续传** | 被断点续传跳过的阶段视为「已验收通过」，无需重新验收 |
| **反馈修复** | Stage Gate 的「禁止通知用户」仅限流程执行中的中间状态；最终完成报告和反馈修复汇报不受此限制 |
| **重写存放点** | Stage Gate 的自我修正属于当前阶段内部行为，不触发重写存放点逻辑 |

## 修改完SKILL后必须输出 Diff Summary。
格式：
【新增】
【修改】
【删除】
【未修改】
【风险提示】
禁止静默修改。
任何新增、删除、修改，都必须出现在 Diff Summary 中。
若存在未记录修改，视为执行失败。
---

## 🔴 经验教训索引（已沉淀到 05_Knowledge）

原先写在本 SKILL 内的大段“经验教训”已拆分沉淀到 `skills/auto_listing/05_Knowledge/`，执行时应直接读取对应规则文件，不再在本文件内重复维护。

### 执行流程与自检
- `05_Knowledge/process-rules/stage-self-check-rules.md`
- `05_Knowledge/process-rules/main-session-only-full-pipeline.md`

### NAS归集与重写
- `05_Knowledge/nas-rules/nas-collection-rules.md`
- `05_Knowledge/nas-rules/nas-verification-rules.md`
- `05_Knowledge/nas-rules/rewrite-collection-rules.md`
- `05_Knowledge/nas-rules/file-format-validation.md`

### Listing生成与交付报告
- `05_Knowledge/forbidden-words/two-round-replacement.md`
- `05_Knowledge/forbidden-words/forbidden-words-list.md`
- `05_Knowledge/bullet-point-rules/standard-bullet-structure.md`
- `05_Knowledge/bullet-point-rules/bullet1-whats-included.md`
- `05_Knowledge/bullet-point-rules/bullet3-size-material.md`
- `05_Knowledge/bullet-point-rules/size-source-rule.md`
- `05_Knowledge/bullet-point-rules/scqa-bullet-structure.md`
- `05_Knowledge/a-plus-rules/scqa-aplus-structure.md`
- `05_Knowledge/a-plus-rules/aplus-material-rule.md`
- `05_Knowledge/search-terms-rules/search-terms-rules.md`
- `05_Knowledge/search-terms-rules/search-terms-byte-limit.md`
- `05_Knowledge/title-rules/title-rule-01-standard.md`
- `05_Knowledge/title-rules/title-rule-02-item-name-highlight.md`
- `05_Knowledge/title-rules/title-prohibitions.md`
- `05_Knowledge/listing-rules/no-reference-asin-in-listing.md`
- `05_Knowledge/delivery-report-rules/report-structure.md`

### 关键词相关
- `05_Knowledge/keyword-rules/irrelevant-keyword-filter.md`
- `05_Knowledge/keyword-rules/keyword-cleaning-rules.md`
- `05_Knowledge/keyword-rules/keyword-layering-rules.md`
- `05_Knowledge/keyword-rules/keyword-pool-merge-rules.md`

> 以后新增经验教训，优先写入 `05_Knowledge` 对应专题文件；本 SKILL 只保留索引，不再堆叠长篇规则正文。

