# 输出格式参考

## 文件结构

输出的JSON文件包含三个顶级部分：

```json
{
  "statistics": { ... },
  "cleaning_log": [ ... ],
  "clean_keyword_pool": [ ... ]
}
```

## 1. Statistics

```json
{
  "raw_keyword_count": 1489,
  "searches_gt_0": 573,
  "cleaned_keyword_count": 553,
  "removed_keyword_count": 10,
  "duplicate_merged_count": 0,
  "irrelevant_removed_count": 10
}
```

| 字段 | 说明 |
|------|------|
| raw_keyword_count | 原始ASIN反查关键词总数 |
| searches_gt_0 | 有搜索量的关键词数 |
| cleaned_keyword_count | 清洗后保留的关键词数 |
| removed_keyword_count | 移除的关键词总数 |
| duplicate_merged_count | 去重合并数 |
| irrelevant_removed_count | 无关剔除数 |

## 2. Cleaning Log

```json
[
  {
    "keyword": "mexican dress for women",
    "action": "removed",
    "reason": "irrelevant_category_or_function"
  }
]
```

每条记录一个删除动作，包含关键词和执行原因。

## 3. Clean Keyword Pool

```json
[
  {
    "keyword": "cinco de mayo decorations",
    "original_keyword": "cinco de mayo decorations",
    "search_volume": 285960,
    "competition": "medium",
    "source_tags": ["ASIN反查"],
    "missing_fields": [],
    "cleaning_actions": ["lowercase", "normalize_format"],
    "status": "kept"
  }
]
```

| 字段 | 类型 | 说明 |
|------|------|------|
| keyword | string | 归一化后的关键词 |
| original_keyword | string | 原始关键词 |
| search_volume | number | 月搜索量 |
| competition | string | 竞争度 high/medium/low/unknown |
| source_tags | string[] | 来源列表（可多个） |
| missing_fields | string[] | 缺失字段列表（空数组表示完整） |
| cleaning_actions | string[] | 执行过的清洗动作列表 |
| status | string | kept（保留）/ removed（移除） |

## 下游Agent使用

该输出文件可直接作为以下Agent的输入：

- **关键词评分分类Agent**: 读取 `clean_keyword_pool` 数组进行评分
- **Listing写作Agent**: 读取关键词用于Listing内容优化
- **广告投放工具**: 提取关键词用于广告关键词管理
