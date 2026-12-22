---
name: Auto Listing SKILL 文件结构说明
description: 自动写listing流程涉及的SKILL和文件的完整目录结构说明。包含00-99子目录的用途、各阶段Python模块引用、AI调用方式。
---

# Auto Listing SKILL 文件结构说明

## 1. 目录结构

```
auto_listing/
├── 00_Config/                        # 配置文件、MCP 配置、API 凭证
│   └── sellersprite_schema.json      # 卖家精灵API Schema参考
│
├── 01_Input/                         # 输入数据、飞书产品信息（只放原始数据，不允许加工）
│   └── feishu/
│       └── product_info_latest.xlsx  # 飞书《产品信息》原始表格只读备份
│
├── 02_Processing/                    # 各阶段产出的JSON文件，按ASIN归类
│   ├── {ASIN}/
│   │   ├── asin_detail_raw.json         # S1: MCP原始返回（产品详情）
│   │   ├── traffic_source_raw.json      # S1: MCP原始返回（流量结构）
│   │   ├── review_raw.json              # S1: MCP原始返回（评价）
│   │   ├── traffic_keyword_raw.json     # S1: MCP原始返回（流量词）
│   │   ├── traffic_listing_stat_raw.json# S1: MCP原始返回（关联流量）
│   │   ├── asin_prediction_raw.json     # S1: MCP原始返回（销量预测）
│   │   ├── product_profile.json         # S1成品: 结构化产品画像
│   │   ├── keywords_raw.json            # S2成品: 3路关键词采集合并池
│   │   ├── keywords_clean.json          # S3成品: 归一化+去重+无关剔除后
│   │   ├── keywords_scored.json         # S4成品: 四维评分后
│   │   ├── keywords_layered.json        # S5成品: 分层分类后
│   │   ├── ad_keywords_data.json        # S6成品: 广告关键词结构化数据
│   │   ├── listing_draft.json           # S7成品: 完整Listing草稿
│   │   └── delivery_report.json         # S8: 交付报告结构化数据
│
├── 03_Agents/                        # 各Agent的SKILL.md引用
│   └── README.md                     # 含Python模块映射表
│
├── 04_Scripts/                       # 自动化脚本（新Python模块 + 旧JS存档）
│   ├── 阶段过渡/                     # 旧版JS脚本（存档，不再维护）
│   │   ├── stage3_kw_clean.js
│   │   ├── stage4_kw_score.js
│   │   ├── stage5_kw_layer.js
│   │   ├── stage6_ad_keywords.py
│   │   └── stage7_listing_gen.py
│   └── 工具/                         # 新版Python模块（推荐使用）
│       ├── data_fetcher.py           # S1/S2: MCP数据采集 + 产品画像构建
│       ├── keyword_cleaner.py        # S3: 关键词清洗
│       ├── keyword_scorer.py         # S4: 四维打分
│       ├── keyword_layer.py          # S5: 关键词分层 + 流量大词识别
│       ├── ad_keyword_gen.py         # S6: 广告关键词Excel输出
│       ├── listing_gen.py            # S7: Listing内容生成
│       ├── report_gen.py             # S8: 交付报告docx生成
│       ├── text_validator.py         # QA Gate: 统一规则校验
│       └── pipeline_runner.py        # 编排器: S1~S8串联
│
├── 05_Knowledge/                     # 规则文档（~35个MD文件）
│   ├── title-rules/                  # 标题规则（标准版/分体版/禁止事项/元素顺序）
│   ├── keyword-rules/                # 关键词规则（清洗/打分/分层/流量词/峰值月）
│   ├── forbidden-words/              # 禁用词表 + 两轮替换机制
│   ├── bullet-point-rules/           # 五点规则（标准/SCQA/What's Included/尺寸材质）
│   ├── a-plus-rules/                 # A+规则（标准/SCQA/素材规则）
│   ├── ad-keyword-rules/             # 广告关键词规则（字段/竞价/排序/配色）
│   ├── search-terms-rules/           # Search Terms规则（内容/字节限制）
│   ├── product-profile-rules/        # 产品画像结构
│   ├── character-limits/             # 字符限制汇总
│   ├── delivery-report-rules/        # 交付报告结构
│   ├── data-source-rules/            # MCP接口规则
│   ├── process-rules/                # 流程规则（禁止子代理/阶段自检）
│   ├── seasonal-category-rules/      # 季节性品类规则
│   ├── nas-rules/                    # NAS归集规则
│   ├── naming-conventions/           # 命名规范
│   └── examples/                     # 示例文档
│
├── 06_Output/                        # 输出结果
│   ├── docx/                         # listing交付报告-{ASIN}-{产品名称}-{运营}.docx
│   └── xlsx/                         # 广告关键词-{ASIN}-{产品名称}-{运营}.xlsx
│
├── 07_Cache/                         # API调用结果缓存
│
└── 99_Archive/                       # 历史版本、旧文件
```

## 2. AI 调用参考 — 各阶段Python模块

每个阶段的Python模块可在主会话中直接 import 调用，无需子代理。

### 阶段一：产品画像 (`data_fetcher.py`)

```python
from data_fetcher import McpFetcher, build_product_profile

# 采集MCP数据（需mcporter环境）
fetcher = McpFetcher(asin='B0XXXXX', marketplace='US')
raw_data = fetcher.fetch_all_for_profile()

# 构建结构化画像
profile = build_product_profile('B0XXXXX', raw_data, product_info={})
# 输出: 02_Processing/{ASIN}/product_profile.json
```

### 阶段二：关键词采集 (`data_fetcher.py`)

```python
from data_fetcher import McpFetcher

fetcher = McpFetcher(asin='B0XXXXX', marketplace='US')
result = fetcher.collect_keywords(
    seed_words=['party decoration', 'birthday banner'],
    scene_words=['birthday', 'party', 'shower'],
)
# 输出: 02_Processing/{ASIN}/keywords_raw.json
```

### 阶段三：关键词清洗 (`keyword_cleaner.py`)

```python
from keyword_cleaner import KeywordCleaner

cleaner = KeywordCleaner(product_profile=profile_json)
result = cleaner.clean(raw_keyword_list, top_n=150)
# 清洗流程: 归一化 → 去重 → 无关剔除（保留优先）
# 输出: 02_Processing/{ASIN}/keywords_clean.json
```

### 阶段四：关键词打分 (`keyword_scorer.py`)

```python
from keyword_scorer import KeywordScorer

scorer = KeywordScorer(product_profile=profile_json)
result = scorer.score(clean_keyword_pool)
# 四维: 相关性(1-5) + 流量性(1-5) + 竞争度(1-5) + 转化性(1-5)
# 输出: 02_Processing/{ASIN}/keywords_scored.json
```

### 阶段五：关键词分层 (`keyword_layer.py`)

```python
from keyword_layer import KeywordLayering

layerer = KeywordLayering()
result = layerer.layer(scored_keyword_list)

# 流量大词识别
top_kws = layerer.identify_top_keywords(scored_keyword_list, all_volumes)
# 分层规则严格优先级:
#   核心词 = relevance>=4 AND conversion>=4
#   场景词 = relevance>=3 AND traffic>=3
#   流量词 = traffic>=4 AND conversion<=2
#   测试词 = 其余
# 输出: 02_Processing/{ASIN}/keywords_layered.json
```

### 阶段六：广告关键词 (`ad_keyword_gen.py`)

```python
from ad_keyword_gen import AdKeywordGenerator

gen = AdKeywordGenerator(product_name='名称', operator='运营', asin='B0XXXXX')
data = gen.generate(layered_data, scored_data, profile_data)
gen.to_xlsx(data, '广告关键词-{ASIN}-{产品}-{运营}.xlsx')
# 10列: 关键词/匹配类型/建议竞价/竞价依据/优先级/分层角色/月搜索量/竞争度/转化性/来源标签
# 输出: 06_Output/xlsx/广告关键词-{ASIN}-{产品}-{运营}.xlsx
```

### 阶段七：Listing生成 (`listing_gen.py`)

```python
from listing_gen import ListingGenerator

gen = ListingGenerator(layered_data, profile, product_info)
result = gen.generate()
# 自动: 两轮禁用词替换 + 字符长度修正
# 输出: 02_Processing/{ASIN}/listing_draft.json
```

### 阶段八：交付报告 (`report_gen.py`)

```python
from report_gen import ReportGenerator

gen = ReportGenerator(listing_data, product_info, profile, keyword_stats,
                      asin='B0XXXXX', product_name='名称', operator='运营')
report_data = gen.generate()
gen.to_docx(report_data, 'listing交付报告-{ASIN}-{产品}-{运营}.docx')
# 9节: 产品摘要/标题/五点/SCQA五点/A+/SCQA A+/Search Terms/风险/文件清单
# 输出: 06_Output/docx/listing交付报告-{ASIN}-{产品}-{运营}.docx
```

### QA Gate：统一规则校验 (`text_validator.py`)

```python
from text_validator import ListingGate, ForbiddenWordsReplacer, TitleValidator

gate = ListingGate()
report = gate.check_all(title=title, bullets=bullets, search_terms=search_terms)
# 检查项: 禁用词残留/标题符号/尺寸/重复词/字符限制/Search Terms字节/五点结构
```

### 全流程编排器 (`pipeline_runner.py`)

```python
from pipeline_runner import PipelineRunner

runner = PipelineRunner(asins=['B0XXXXX'])
runner.run_all()
# 逐ASIN、逐阶段(S1→S2→...→S8)串行执行，每阶段后自检
# 命令行: python pipeline_runner.py B0XXXXX --skip 1 2
```

## 3. 文件依赖链

```
S1: product_profile.json ←── asin_detail_raw.json, traffic_source_raw.json, review_raw.json, ...
S2: keywords_raw.json   ←── traffic_keyword + keyword_miner + keyword_research (MCP)
S3: keywords_clean.json  ←── keywords_raw.json + product_profile.json
S4: keywords_scored.json ←── keywords_clean.json + product_profile.json
S5: keywords_layered.json ←── keywords_scored.json
S6: ad_keywords_data.json ←── keywords_layered.json + keywords_scored.json + product_profile.json
S7: listing_draft.json   ←── keywords_layered.json + product_profile.json + 产品信息
S8: delivery_report.json ←── listing_draft.json + product_profile.json + keywords_layered.json
```

各阶段执行顺序不可逆。一个ASIN完成S1-S8后，再开始下一个ASIN。

## 4. 输出交付物

| 文件 | 路径 | 用途 |
|:----|:----|:------|
| `listing交付报告-{ASIN}-{产品名称}-{运营}.docx` | `06_Output/docx/` | 给运营的最终Word报告（9节） |
| `广告关键词-{ASIN}-{产品名称}-{运营}.xlsx` | `06_Output/xlsx/` | 给广告投放的Excel表（10列） |
| `listing_draft.json` | `02_Processing/{ASIN}/` | Listing草稿JSON |
| `pipeline_run_{timestamp}.json` | `06_Output/` | 流水线运行日志 |

## 5. 旧版/新版对应关系

| 阶段 | 旧版（存档） | 新版（推荐） |
|:----:|:-----------|:-----------|
| S3 | `04_Scripts/阶段过渡/stage3_kw_clean.js` | `04_Scripts/工具/keyword_cleaner.py` |
| S4 | `04_Scripts/阶段过渡/stage4_kw_score.js` | `04_Scripts/工具/keyword_scorer.py` |
| S5 | `04_Scripts/阶段过渡/stage5_kw_layer.js` | `04_Scripts/工具/keyword_layer.py` |
| S6 | `04_Scripts/阶段过渡/stage6_ad_keywords.py` | `04_Scripts/工具/ad_keyword_gen.py` |
| S7 | `04_Scripts/阶段过渡/stage7_listing_gen.py` | `04_Scripts/工具/listing_gen.py` |
| 编排 | `02_Processing/{ASIN}/full_pipeline.js` | `04_Scripts/工具/pipeline_runner.py` |

## 6. 各Agent与Python模块的对应关系

| Agent | 原输出 | 替代为Python模块 |
|:------|:-------|:----------------|
| 关键词清洗Agent | `stage3_kw_clean.js` → `keywords_clean.json` | `keyword_cleaner.py.clean()` |
| 关键词打分Agent | `stage4_kw_score.js` → `keywords_scored.json` | `keyword_scorer.py.score()` |
| 关键词分层与角色定义Agent | `stage5_kw_layer.js` → `keywords_layered.json` | `keyword_layer.py.layer()` |
| 广告投放关键词Agent | `stage6_ad_keywords.py` → `广告关键词.xlsx` | `ad_keyword_gen.py.generate()` + `to_xlsx()` |
| Listing生成Agent | `stage7_listing_gen.py` → `listing_draft.json` | `listing_gen.py.generate()` |
| Listing交付报告Agent | 手动生成docx | `report_gen.py.generate()` + `to_docx()` |

产品画像Agent和关键词采集Agent仍需通过MCP调用获取原始数据，MCP调用的封装在 `data_fetcher.py` 中。
