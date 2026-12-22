# 03_Agents — Agent SKILL 文件引用

各 Agent 的 SKILL.md 保留在原始路径下，此处为引用标记目录。

## 引用的 Agent

| Agent | SKILL路径 | Python模块替代 |
|:------|:----------|:--------------|
| 产品画像Agent | `skills/产品画像Agent（Seller Sprite）/SKILL.md` | `04_Scripts/工具/data_fetcher.py` (MCP调用封装) |
| 关键词采集Agent | `skills/关键词采集Agent/SKILL.md` | `04_Scripts/工具/data_fetcher.py` (3路采集) |
| 关键词清洗Agent | `skills/关键词清洗Agent/SKILL.md` | `04_Scripts/工具/keyword_cleaner.py` |
| 关键词打分Agent | `skills/关键词打分Agent/SKILL.md` | `04_Scripts/工具/keyword_scorer.py` |
| 关键词分层与角色定义Agent | `skills/关键词分层与角色定义Agent/SKILL.md` | `04_Scripts/工具/keyword_layer.py` |
| 广告投放关键词Agent | `skills/广告投放关键词Agent/SKILL.md` | `04_Scripts/工具/ad_keyword_gen.py` |
| Listing生成Agent | `skills/Listing生成Agent/SKILL.md` | `04_Scripts/工具/listing_gen.py` |
| Listing交付报告生成Agent | `skills/Listing交付报告生成Agent/SKILL.md` | `04_Scripts/工具/report_gen.py` |

## 使用说明

- **优先使用Python模块**：Agent的SKILL.md仍保留完整规则描述，但数据处理环节可直接调用`04_Scripts/工具/`下的Python模块，不再需要AI Agent手动逐条拼接。
- **调用方式**：在主会话中 `from 模块名 import 类名` 即可使用（参见 `Auto Listing SKILL 文件结构说明.md` 的 AI 调用参考章节）。
- **规则中心**：所有规则逻辑已从SKILL.md中提取并代码化到对应Python模块中；SKILL.md仅保留规则描述供AI理解。
- **流程编排**：`04_Scripts/工具/pipeline_runner.py` 可一键串联所有Agent的功能，逐ASIN逐阶段执行。
