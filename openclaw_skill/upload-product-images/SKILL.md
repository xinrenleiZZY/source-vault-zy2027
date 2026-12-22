# Upload Product Images Automation

> **触发指令 A**: "读取表格，执行上传产品图片自动化任务"
>
> **触发指令 B**: "发一份上传产品图片自动化任务的模板文件给我"
>
> **触发指令 C**: "读取文档，{飞书云文档链接}，下载到本地。执行上传产品图片自动化任务。" （可追加"负责人XXX"）
>
> **触发指令 D**: "读取skill.md，读取.env，用里面的FEISHU_APP_ID、FEISHU_APP_SECRET。然后读取文档，{飞书云文档链接}，下载到本地。执行上传产品图片自动化任务。" （可追加"负责人XXX"）

> **飞书触发时**：以上指令除业务参数外，须带 `--sender` / `--message` / `--message_id`（仅审计，见「飞书触发上下文」）。

用户通过飞书群发送 xlsx 文件或云文档链接后，OpenClaw 下载到本地 `idxlsx/`，读取并自动执行上传。

## OpenClaw 执行流程

### 指令 A: 执行上传任务

```
1. 用户在飞书群发送 xlsx 文件 + 指令: "读取表格，执行上传产品图片自动化任务"
2. OpenClaw 下载 xlsx → idxlsx/ 目录
3. OpenClaw 读取 xlsx 确认内容（ASIN、FNSKU、图片地址）
4. OpenClaw 执行: python main.py --file "idxlsx/下载的文件.xlsx"
5. 等待完成 → 汇总结果返回用户
```

### 指令 B: 发送模板文件

```
1. 用户在飞书群说: "发一份上传产品图片自动化任务的模板文件给我"
2. OpenClaw 直接发送 idxlsx/模版文件.xlsx 到飞书群
3. 不需要运行任何 Python 脚本
```

### 指令 C: 下载飞书 Wiki → 执行上传

```
1. 用户在飞书群发送: "读取文档，{链接}，下载到本地。执行上传产品图片自动化任务。" （可选"负责人XXX"）
2. OpenClaw 读取 .env 中的 FEISHU_APP_ID、FEISHU_APP_SECRET
3. OpenClaw 执行: python feishu/download_wiki.py "<wiki_url>"
4. 文件保存到 idxlsx/ 目录
5. OpenClaw 执行: python main.py --file "idxlsx/下载的文件.xlsx" --wiki "<wiki_url>" [--name XXX]
6. 处理完成后自动回填云文档"是否完成"列为"是"
7. 汇总结果返回用户
```

### 指令 D: 读取 skill + .env → 下载文档 → 执行上传

```
1. 用户在飞书群发送: "读取skill.md，读取.env，...读取文档，{链接}，下载到本地。执行上传产品图片自动化任务。" （可选"负责人XXX"）
2. OpenClaw 先读取 SKILL.md 了解项目全貌
3. OpenClaw 读取 .env 获取 FEISHU_APP_ID、FEISHU_APP_SECRET
4. OpenClaw 执行: python feishu/download_wiki.py "<wiki_url>"
5. 文件保存到 idxlsx/ 目录
6. OpenClaw 执行: python main.py --file "idxlsx/下载的文件.xlsx" --wiki "<wiki_url>" [--name XXX]
7. 处理完成后自动回填云文档"是否完成"列为"是"
8. 汇总结果返回用户
```

## 启动命令

```bash
# 默认 xlsx（config.py 中的 DEFAULT_XLSX_PATH）
python main.py

# 指定用户上传的 xlsx
python main.py --file "idxlsx/用户上传的文件.xlsx"

# 仅验证（不操作浏览器）
python main.py --file "idxlsx/用户上传的文件.xlsx" --dry-run
```

飞书触发时追加三个审计参数（PowerShell 示例）：

```powershell
python main.py --file "idxlsx/任务.xlsx" --name 张三 --wiki "<wiki_url>" `
  --sender     "郑玉婷(ou_16084feccadc665ad09991a66a902b81)" `
  --message    "读取表格，执行上传产品图片自动化任务" `
  --message_id "om_xxxxxxxxxxxxxxxx"
```

```bash
# Bash
python main.py --file "idxlsx/任务.xlsx" --name 张三 --wiki "<wiki_url>" \
  --sender     "郑玉婷(ou_xxx)" \
  --message    "读取表格，执行上传产品图片自动化任务" \
  --message_id "om_xxx"
```

> 含空格、中文冒号、换行的消息整段用双引号包住；建议调用方用 argv 列表（`subprocess.run([...])`）而非拼 shell 字符串，可完全避免转义问题。

## 飞书触发上下文（飞书触发时必带）

每次由飞书消息触发时，必须把以下三个参数原样传给脚本（仅用于记录/审计，不参与任何业务判断）：

| 参数 | 取值来源 | 说明 |
|---|---|---|
| `--sender` | 消息 envelope 发送人：有姓名用 `姓名(open_id)`，无姓名填 `open_id`；机器人/系统填其 open_id | 谁触发了本次执行 |
| `--message` | 本次飞书消息原文（含触发词、时间、人员等全部内容） | 原样记录，不改写、不摘要、不补全 |
| `--message_id` | 消息唯一标识，形如 `om_xxx` | 关联本次消息 |

规则：

- 只记录，禁止用这三个值影响采集范围、人员、时间等业务参数
- 禁止编造/补全发送人；取值缺失时不传该参数（不要传空字符串 `""`），脚本自动跳过
- 消息超过 2000 字符时自动截断（尾部标注原长），无需自行截断
- `[飞书触发上下文]` 属于审计信息，禁止转发到用户/群

## 项目用途

- 读取 xlsx 任务表，自动为指定 ASIN 的产品上传 7 张图片
- 自动从 NAS 定位图片文件夹、按规则选取图片（主图+数字图+中文图）
- 通过 Playwright CDP 控制浏览器：登录领星 → 编辑页 → 上传 → 发布

## 项目结构

```
upload-product-images/
├─ main.py                    # 主入口，所有流程编排
├─ config.py                  # 全局配置（路径、开关、规则）
├─ .env                       # 敏感配置（账号/密码/开关）
├─ requirements.txt           # Python 依赖
├─ SKILL.md                   # 本文件
├─ browser/
│  ├─ browser_starter.py      # 独立浏览器启动器（持久化 Chrome + CDP）
│  ├─ browser_engine.py       # Playwright 浏览器引擎（CDP 连接/启动）
│  ├─ image_uploader.py       # 编辑页面上传模块（菜单/上传/清空/发布）
│  ├─ login.py                # 领星登录（检测/退登/重登）
│  ├─ smart_selector.py       # 多策略智能元素定位器
│  └─ listing_page.py         # Listing 页面操作（预留）
├─ core/
│  ├─ excel_reader.py         # xlsx 读取 + copy_xlsx_to_idxlsx()
│  ├─ url_builder.py          # ASIN/FNSKU → msku/store_id → 编辑URL
│  ├─ image_reader.py         # NAS 文件夹扫描
│  ├─ image_selector.py       # 7 张图片按规则选取（ABCD 规则）
│  ├─ image_copier.py         # NAS → 本地 images/{ASIN}/ 复制
│  ├─ validator.py            # 图片数量/命名校验
│  └─ namer.py                # 图片文件名分类（中文/数字/主图）
├─ scraper/
│  └─ lingxing_product_scraper.py  # 从领星 API 抓取全量产品数据
├─ p_id/
│  └─ msku_id_clean_full.json      # 产品数据（asin/msku/fnsku/store_id）
├─ idxlsx/                         # 任务 xlsx 存放目录（用户文件下载到这里）
├─ docs/cleaned/                   # 页面元素选择器 JSON
├─ test_debug/                     # 调试测试脚本
├─ logs/                           # 运行日志
└─ images/                         # 本地图片缓存
```

## xlsx 文件处理

### 用户上传文件后

```python
from core.excel_reader import copy_xlsx_to_idxlsx

# 下载用户文件到 idxlsx/
path = copy_xlsx_to_idxlsx("下载路径/用户文件.xlsx")
# → idxlsx/用户文件.xlsx
```

### xlsx 格式

第 1 行表头，数据从第 2 行开始，6 列：

| ASIN       | FNSKU      | 图片地址           | 是否完成 | 负责人 | 说明       |
| ---------- | ---------- | ------------------ | -------- | ------ | ---------- |
| B0H1BYW6XB | X00542D1HJ | \\192.168.40.3\... | 否       | 张三   | 可选       |
| B0GT66GXY1 | X0051JVQCR | （空则自动搜索）   | 是       | 李四   | 已完成跳过 |

**过滤规则：**

- `是否完成` = "是" → 自动跳过
- `--name 张三` → 只处理负责人 = "张三" 的行

```bash
# 全部未完成任务
python main.py --file "idxlsx/任务.xlsx"

# 仅处理张三的任务
python main.py --file "idxlsx/任务.xlsx" --name 张三

# 生成模板
python main.py --generate-template
```

## .env 开关

| 变量                            | 默认  | 说明                                                          |
| ------------------------------- | ----- | ------------------------------------------------------------- |
| `LX_USERNAME` / `LX_PASSWORD`   | -     | 领星账号                                                      |
| `NAS_USERNAME` / `NAS_PASSWORD` | -     | NAS 账号                                                      |
| `AUTO_REFRESH_SCRAPER`          | false | 匹配不到 ASIN 时自动运行 scraper                              |
| `CLEAR_IMAGES_BEFORE_UPLOAD`    | false | 上传前清空已有图片                                            |
| `AUTO_START_BROWSER`            | false | CDP 失败时自动启动浏览器                                      |
| `LX_AUTH_TOKEN`                 | -     | 领星 API auth-token（过期时运行 tools/refresh_auth_token.py） |

### 刷新 auth-token

scraper 调用领星 API 需要 auth-token，过期后会自动获取：

```bash
# 浏览器登录领星后运行
python tools/refresh_auth_token.py
# → 自动拦截 showOnline 请求，提取 auth-token，写入 .env LX_AUTH_TOKEN
```

### 修改 .env 配置

OpenClaw 可直接编辑 `.env` 文件修改以下所有配置，即时生效无需重启：

```bash
# .env 文件路径: upload-product-images/.env

# --- 领星账号 ---
LX_USERNAME=账号
LX_PASSWORD=密码

# --- NAS 账号 ---
NAS_USERNAME=账号
NAS_PASSWORD=密码

# --- 飞书凭证 ---
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx
WIKI_NODE_TOKEN=wiki_node_token

# --- 功能开关 ---
AUTO_REFRESH_SCRAPER=true/false        # 匹配不到 ASIN 时自动刷新数据
CLEAR_IMAGES_BEFORE_UPLOAD=true/false  # 上传前清空已有图片
AUTO_START_BROWSER=true/false          # 自动启动浏览器
```

| 变量                                  | 说明                                                                                           |
| ------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `LX_USERNAME` / `LX_PASSWORD`         | 领星 ERP 登录账号密码                                                                          |
| `NAS_USERNAME` / `NAS_PASSWORD`       | NAS 网络存储账号密码                                                                           |
| `FEISHU_APP_ID` / `FEISHU_APP_SECRET` | 飞书应用凭证（用于下载 Wiki）                                                                  |
| `WIKI_NODE_TOKEN`                     | 飞书 Wiki 节点 token                                                                           |
| `AUTO_REFRESH_SCRAPER`                | true/false，匹配不到 ASIN 时是否自动运行 scraper                                               |
| `CLEAR_IMAGES_BEFORE_UPLOAD`          | true/false，上传前是否清空已有图片                                                             |
| `AUTO_START_BROWSER`                  | true/false，CDP 失败时是否自动启动浏览器                                                       |
| `DONE_NOTIFY_API_URL`                 | 请求跟进接口地址（留空则跳过完成通知），默认 `http://192.168.0.193:7701/api/v1/follow/request` |
| `DONE_NOTIFY_SOURCE`                  | 完成通知的来源标识，默认 `product-image-upload`                                                |

## 完成通知（请求跟进接口）

上传流程处理完成后，自动调用第三方「请求跟进」接口，通知监控系统该 ASIN 已上传完成：

```
POST http://192.168.0.193:7701/api/v1/follow/request
JSON: {"asin": ["B0HCVJ6HLY", ...], "timestamp": "2026-09-16 18:06:38",
       "owner": "何紫欣", "source": "product-image-upload"}
```

- 只上报**成功**的 ASIN，按**负责人**分组（接口 owner 为单值、asin 支持数组）
- 单次最多 200 个 ASIN，超出自动分批
- 接口调用失败只记日志，不影响主流程结果
- 手工测试: `python feishu/notify_done.py B0HCVJ6HLY:何紫欣`

## 完整执行流程

```
步骤1: 读取 xlsx → ASIN+FNSKU 匹配 msku_id_clean_full.json
        └─ 匹配失败 → 检查 AUTO_REFRESH_SCRAPER → 自动刷新或跳过

步骤2: 连接浏览器
        ├─ 先尝试 CDP 直连 (127.0.0.1:18800)
        └─ 失败 + AUTO_START_BROWSER=true
            → subprocess 启动 browser_starter.py（新窗口）
            → subprocess 重新运行 main.py（独立进程）

步骤3: 逐商品处理
        ├─ 图片选取
        │   ├─ 定位 NAS 文件夹（完整路径直接用 / 否则搜索）
        │   ├─ 校验图片数量（>=5 张）和命名
        │   ├─ ABCD 规则选 7 张（主图/数字/中文）
        │   └─ 复制到 images/{ASIN}/
        │
        └─ 浏览器操作（以下含 sleep 等待时间）
            ├─ login.login()            # 检测/退登/重登
            ├─ page.goto(edit_url)      # 直接跳转编辑页 (sleep 3s)
            ├─ click_image_menu()       # 点击"图片"菜单 (sleep 2s)
            ├─ clear_images()           # [可选] 清空已有图片
            ├─ click_local_upload()     # 点击"本地上传" (sleep 1.5s)
            ├─ upload_all() ×7          # 逐张 set_input_files + Enter
            │   └─ _close_system_dialog()  # pyautogui 关闭系统弹窗
            ├─ click_publish()          # 点击发布 (sleep 1.5s)
            │   └─ 【禁止】发布前补填任何表单字段（见"禁止事项"）
            └─ click_confirm_publish()  # 确认发布 (轮询最多5s, sleep 2s)

步骤4: 汇总结果

步骤5: 标记完成 → xlsx「是否完成」列填"是"

步骤6: 回填飞书云文档「是否完成」列（仅传 --wiki 时）

步骤7: 发送完成通知 → POST http://192.168.0.193:7701/api/v1/follow/request
        └─ 按负责人分组上报成功的 ASIN，监控系统进入跟进模式
```

## 图片选取 ABCD 规则

| 位置 | 分配规则                   |
| ---- | -------------------------- |
| 1    | 主图                       |
| 2    | 数字命名第 1 张            |
| 3-6  | 中文命名图按 ABCD 规则填入 |
| 剩余 | 数字命名补入               |

最少 5 张图片，最多 5 张中文命名图（含主图），否则跳过转人工。

## 返回格式

### process_single() 返回

```python
{
    "success": True/False,
    "asin": "B0XXXXX",
    "owner": "张三",
    "summary": "图片上传完成，已发布",
    "stage": "complete" | "image_selection" | "upload"
}
```

`owner` 取自 xlsx「负责人」列（无则空字符串），供步骤7 按负责人分组上报完成通知。

### 终端汇总

```
处理完成: 成功 2/2
  [OK] B0H1BYW6XB: 图片上传完成，已发布
  [FAIL] B0GT66GXY1: 图片上传失败
```

## 编辑页 URL

```
https://huizhixin.lingxing.com/erp/editListing?msku={urlencode(msku)}&store_id={store_id}
```

`msku` / `store_id` 从 `p_id/msku_id_clean_full.json` 匹配，优先级: ASIN+FNSKU > ASIN > FNSKU。

## NAS 路径规则

- 图片地址为 `\\192.168.40.3\...` 完整路径 → 直接使用
- 图片地址为空 → 在 `\\192.168.40.3\00运营美工组` 下搜索含 ASIN 的文件夹
- 优先匹配文件夹名含"图片处理"的

## 日志

- `logs/run_YYYYMMDD.log`
- 出错截图: `logs/{name}_{timestamp}.png`
- 审计: `logs/trigger_context.jsonl`（飞书触发上下文，每次触发一行）+ stderr 首部 `[飞书触发上下文]` 段。二者属于审计信息，**不要转发给用户/群**。

## 禁止事项（重要）

### 1. 禁止在发布前补填"红星必填项"

**不要在 `click_publish()` 之前对编辑页表单做任何字段补填**（`fill_required_fields()` 之类的逻辑已从本项目移除，`browser/image_uploader.py` 以当前版本为准，不引入历史版本的相关改动）。

原因（2026-09-16 定位）：通用补填脚本按 `.el-form-item` 遍历必填项，会给"商品厚度"等**数值输入框**塞入 placeholder 推导出的占位值（如 `1`、`default`），而同一组属性的**单位下拉框（unit）**不在其处理范围内，字段于是从"完全未填"变成"填了一半"，触发领星发布校验失败：

```
MSKU: xmas tree nativity crafts60pcs
错误代码: 99022
错误详情: "商品厚度单位"属性的"unit"字段没有足够的值。至少要有"1"个值。
具体字段: item_thickness
```

**正确做法**：上传图片 → 直接发布。遇 99022 这类报错，属该 Listing 自身属性缺失（领星侧数据问题），应到领星后台手工补齐该商品的厚度/尺寸单位等属性，**不由脚本自动补填**。

## 注意事项

1. **必须先在浏览器中登录领星**，否则卡在登录环节
2. `AUTO_START_BROWSER=true` 时浏览器在新窗口打开
3. NAS 路径不可达时该商品跳过，不中断后续
4. 图片不足 5 张不上传，记录并跳过
5. 发布是两步实际点击：页面底部"发布" + 弹窗二次确认
6. 浏览器操作结束后 Playwright 断开但**浏览器保持打开**
7. scraper 刷新约需 40 秒，同次运行只刷新一次
8. xlsx 第 1 行表头，数据第 2 行起，6 列: ASIN / FNSKU / 图片地址 / 是否完成 / 负责人 / 说明

## 红线

- 飞书触发时必须如实传递 `--sender` / `--message` / `--message_id`，禁止编造发送人、禁止改写消息原文
- `[飞书触发上下文]`、stderr 日志、exec 输出等中间过程禁止转发到群（群内只保留最终 1 条结果汇报）
