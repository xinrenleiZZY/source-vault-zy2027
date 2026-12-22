# 输入数据格式参考

## 数据源1：《产品信息》Excel表格

### 表格结构（行=字段名，列=产品）

| 字段名称 | 产品1 | 产品2 | 产品3 |
|---------|-------|-------|-------|
| 运营 | 柳娟 | 张三 | 李四 |
| 核心参考ASIN1 | B01FS7W9MQ | B0XXXXX | B0YYYYY |
| 核心参考ASIN2 | | | |
| 产品名称 | 七彩扇花套装 | 产品B名称 | 产品C名称 |
| 核心关键词 | paper fan set | keyword B | keyword C |
| 产品包含 | 8 fans, 8 pom poms... | ... | ... |
| 产品数量 | 35PCS | 50PCS | 20PCS |
| 产品尺寸 | fan 7.9",11.8"... | ... | ... |
| 产品材质 | paper | felt | plastic |
| 核心卖点 | Easy to use | Lightweight | Reusable |
| 禁止词/避免方向 | (空) | (空) | (空) |
| 其他事项 | (空) | (空) | (空) |

### 获取方式
- **飞书Bitable：** `feishu_bitable_get_meta` → `feishu_bitable_list_fields` → `feishu_bitable_list_records`
- **本地Excel：** 使用 pandas `read_excel(index_col=0)` 读取

## 数据源2：分层关键词JSON

```json
{
  "layers": {
    "core": [{"keyword": "fiesta party decorations", ...}],
    "scenario": [{"keyword": "birthday decorations", ...}],
    "traffic": [{"keyword": "pom poms", ...}]
  }
}
```

| 角色 | 用途 |
|:----|------|
| core（核心词） | 标题植入+五点核心词 |
| scenario（场景词） | A+文案+场景化描述 |
| traffic（流量词） | Search Terms填充 |

## 数据源3：产品画像JSON

```json
{
  "basic_info": { "title": "...", "brand": "...", "category": "..." },
  "use_scenarios": ["birthday", "fiesta", "baby shower"],
  "user_needs": { "easy_setup": true, "colorful": true }
}
```

| 字段 | 用途 |
|------|------|
| basic_info | 类目定位、品牌信息 |
| use_scenarios | 五点+场景词植入 |
| user_needs | 卖点差异化描述 |
