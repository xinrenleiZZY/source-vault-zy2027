# NAS归集规则

## 目标路径

```
\\NASGZhzx\00运营部共享\自动写listing成品\{运营姓名}\
```

## 归集规则

| 文件类型 | 自动归集到 |
|---------|-----------|
| `广告关键词-{ASIN}-{产品名称}-{运营}.xlsx` | `...\自动写listing成品\{运营}\` |
| `listing交付报告-{ASIN}-{产品名称}-{运营}.docx` | `...\自动写listing成品\{运营}\` |

## 归集时机

- 阶段六完成后：立即将广告关键词Excel转存到NAS
- 阶段八完成后：立即将交付报告docx转存到NAS
- 转存后检查目标文件是否存在，确认成功

## 运营文件夹不存在时

自动创建 `\NASGZhzx\00运营部共享\自动写listing成品\{运营}\` 文件夹

## 来源

自动写listing/SKILL.md → NAS归集规则

## 关联文件（读取顺序）

```
1. nas-collection-rules.md      ← 判断是否第一次归集
2. 如果是第一次 → 用 ns-collection-rules 规则
   如果不是第一次 → 改用 rewrite-collection-rules.md
3. nas-verification-rules.md    ← 最后验证文件是否正确
```

详见 `rewrite-collection-rules.md`（重写归集）和 `nas-verification-rules.md`（验证步骤）
