# 禁止使用子代理执行自动写listing全流程

## 强制规则

自动写listing全流程必须在**主会话**中逐阶段执行，禁止把全流程委托给子代理（`sessions_spawn`）完成。

## 原因

子代理不适合承担以下关键自检：
- 禁用词替换检查
- 五点结构规则检查
- 标题重复词与尺寸违规检查
- NAS 文件大小、时间戳、命名验证
- 阶段七/八人工口径一致性检查

## 允许委托的范围

只有独立的、低耦合的辅助任务可以委托给子代理，例如：
- 单次 API 调用
- 单个 MCP 数据抓取
- 文件下载
- 简单格式转换

## 禁止委托的范围

以下工作必须由主会话直接执行并验收：
- 多产品串行执行
- 阶段一至八的完整编排
- 任何阶段完成后的最终自检
- NAS 归集后的最终核验

## 推荐执行方式（主会话直接调用Python模块）

建议在主会话中直接 import 并调用 `04_Scripts/工具/` 下的Python模块，而非通过子代理执行。

```python
# 方式一：全流程一键编排（推荐）
from pipeline_runner import PipelineRunner
runner = PipelineRunner(asins=['B0XXXXX'])
runner.run_all()

# 方式二：逐阶段手动调用
from keyword_cleaner import KeywordCleaner
from keyword_scorer import KeywordScorer
from keyword_layer import KeywordLayering
from ad_keyword_gen import AdKeywordGenerator
from listing_gen import ListingGenerator
from report_gen import ReportGenerator

# S3
cleaner = KeywordCleaner(product_profile=profile)
clean_result = cleaner.clean(raw_keywords)
# S4
scorer = KeywordScorer(product_profile=profile)
scored_result = scorer.score(clean_result['clean_keyword_pool'])
# S5
layerer = KeywordLayering()
layer_result = layerer.layer(scored_result['scored_keywords'])
# ... 以此类推 S6-S8

# 方式三：命令行（无需Python环境交互）
# python pipeline_runner.py B0XXXXX
```

详细模块用法见 `Auto Listing SKILL 文件结构说明.md` → 第2节"AI 调用参考"。

## 执行要求

1. 每个阶段完成后，调用 `text_validator.py` 中的对应校验方法立即自检输出文件。
2. 不依赖子代理汇报"已完成"作为最终结论。
3. 只有主会话完成核验后，才能对外汇报。

## 来源

自动写listing/SKILL.md → 教训14
