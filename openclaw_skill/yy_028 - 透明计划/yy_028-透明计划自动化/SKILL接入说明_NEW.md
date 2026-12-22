## 1. SKILL.md 需要新增 / 调整的章节

下表把"要改什么"对应到典型 SKILL.md 的章节位置，逐项给出改法。

| SKILL.md 章节 | 改造动作 |
|---|---|
| frontmatter `description` | 触发说明里补充"飞书触发时需带 `--sender` / `--message` / `--message_id`" |
| `## 飞书触发上下文` | **新增**此节，定义三个参数的取值与规则（见 1.1） |
| `## 执行序列 → 执行命令` | 命令行追加三个飞书参数；PowerShell 与 Bash 各给一例（见 1.2） |
| `## 执行序列 → 解读输出` | 注明 stderr 的 `[飞书触发上下文]` 段为审计信息，禁止转发群/用户（见 1.3） |
| `## 红线` | 补两条：不编造发送人、审计信息不转发（见 1.4） |

### 1.1 飞书触发上下文（新增章节）

照搬以下内容到 SKILL.md，三参含义与全局规范 [`GLOBAL_FEISHU_RULES.md`](../GLOBAL_FEISHU_RULES.md) 保持一致：

```markdown
## 飞书触发上下文（飞书触发时必带）

每次由飞书消息触发时，必须把以下三个参数原样传给脚本（仅用于记录/审计，不参与任何业务判断）：

| 参数 | 取值来源 | 说明 |
|---|---|---|
| `--sender` | 消息 envelope 发送人：有姓名用 `姓名(open_id)`，无姓名填 `open_id`；机器人/系统填其 open_id | 谁触发了本次执行 |
| `--message` | 本次飞书消息原文（含触发词、时间、人员等全部内容） | 原样记录，不改写、不摘要、不补全 |
| `--message_id` | 消息唯一标识，形如 `om_xxx` | 关联本次消息 |

规则：
- 只记录，禁止用这三个值影响采集范围、人员、时间等业务参数
- 禁止编造/补全发送人；取值缺失时不传该参数（不要传空字符串 ""），脚本自动跳过
- 消息超过 2000 字符时自动截断（尾部标注原长），无需自行截断
- `[飞书触发上下文]` 属于审计信息，禁止转发到用户/群
```

### 1.2 执行命令（追加飞书参数）

在原执行命令末尾追加三个参数。**Bash 与 PowerShell 各给一例**（实际环境多为 PowerShell）：

```powershell
# PowerShell
python -m <skill_module> <业务参数> `
  --sender     "郑玉婷(ou_16084feccadc665ad09991a66a902b81)" `
  --message    "领星产品检查自动化 时间：2026-08-01到2028-08-31 人员：全部" `
  --message_id "om_xxxxxxxxxxxxxxxx"
```

```bash
# Bash
python -m <skill_module> <业务参数> \
  --sender     "郑玉婷(ou_xxx)" \
  --message    "..." \
  --message_id "om_xxx"
```

> 含空格、中文冒号、换行的消息，整段用双引号包住；消息内部双引号用 `\"` 转义。  
> 手动重试时额外传 `--task_id`，reporter 会复用该 ID 而非生成新的。

### 1.3 解读输出（补审计说明）

在"解读 JSON 输出"步骤加一句：

```markdown
> stderr 首部会有一段 `[飞书触发上下文]`（发送人 + 消息原文 + message_id），同时 `logs/run_*.log` 里也有一行同样记录，属于审计信息，不要转发给用户/群。
```

### 1.4 红线（补两条）

```markdown
- 飞书触发时必须如实传递 `--sender` / `--message` / `--message_id`，禁止编造发送人、禁止改写消息原文
- `[飞书触发上下文]`、stderr 日志、exec 输出等中间过程禁止转发到群（群内只保留最终 1 条结果汇报）
```

---

## 2. Python 入口代码改造

SKILL.md 的"执行命令"对应到 Python 入口需同步改造，关键是**顺序**和**try/finally**。

```python
import argparse
import logging

def parse_args():
    parser = argparse.ArgumentParser()
    # 业务参数
    parser.add_argument("--input", help="业务输入")
    # 飞书上下文参数
    parser.add_argument("--sender",     help="飞书消息发送人")
    parser.add_argument("--message",    help="飞书消息原文")
    parser.add_argument("--message_id", help="飞书消息 ID")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        response = run_business_logic(args)

        return 0 if response.ok else 1

    except Exception as e:
        # ⑤ 进程级异常才报 success=False

        return 1


if __name__ == "__main__":
    raise SystemExit(main())
```

**要点：**

- 顺序固定：`setup_logging` → `skill_reporter.init()` → `reporter.report_message()` → 业务 → `reporter.report_result()`
- `report_message(vars(args))` 直接传整个 argparse 命名空间，reporter 自动剥离 `sender`/`message`/`message_id` 到 `trigger_context`，其余进 `params`
- `success` 语义是"是否崩溃"：业务层错误（部分数据失败、返回错误结果）传 `success=True` + `error=...`；只有未捕获异常才 `success=False`
- 有文件类消息时，在 `report_message()` 之前调 `reporter.set_file_infos([...])`


## 3. 参照示例

完整接入后的 SKILL.md 可参照:
虾皮：[`采购领星产品检查自动化/SKILL.md`](../../hzx-agent1.0/openclaw_skill/采购领星产品检查自动化/SKILL.md)，
找竞品：[`查商标/SKILL.md`](../../hzx-agent1.0/openclaw_skill/采购领星产品检查自动化/SKILL.md)
上述示例已包含飞书触发上下文章节、命令行传参、审计说明与红线条款。
