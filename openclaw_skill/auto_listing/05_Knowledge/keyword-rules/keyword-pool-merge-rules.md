# 关键词池整合合并规则

## 合并规则

1. **去重：** 按keyword去重，同一个词出现在多种来源时仅保留一次，来源用`/`连接（如"ASIN反查/种子扩展"）
2. **排序：** 按SearchVolume降序排列
3. **输出行数：** 50-150个关键词

## 竞争度分类

统一按 `click_concentration` 阈值分类：
- >0.3 → high
- >0.15 → medium
- ≤0.15 → low

## 来源

关键词采集Agent/SKILL.md
