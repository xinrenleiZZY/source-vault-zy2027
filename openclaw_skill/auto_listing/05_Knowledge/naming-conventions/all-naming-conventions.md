# 所有文件命名规范

## 阶段输出文件

| 阶段 | 文件名 | 路径 |
|:----|:------|:----|
| 一 | product_profile.json | 02_Processing/{ASIN}/ |
| 二 | keywords_raw.json | 02_Processing/{ASIN}/ |
| 三 | keywords_clean.json | 02_Processing/{ASIN}/ |
| 四 | keywords_scored.json | 02_Processing/{ASIN}/ |
| 五 | keywords_layered.json | 02_Processing/{ASIN}/ |
| 六 | 广告关键词-{ASIN}-{产品名称}-{运营}.xlsx | Downloads→NAS |
| 七 | listing_draft.json | 02_Processing/{ASIN}/ |
| 八 | listing交付报告-{ASIN}-{产品名称}-{运营}.docx | Downloads→NAS |

## 重写文件命名

前缀加重写{YYYYMMDDHH}-
示例：`重写2026060911-广告关键词-{ASIN}-{产品名称}-{运营}.xlsx`

## 来源

自动写listing/SKILL.md（各个阶段定义）
