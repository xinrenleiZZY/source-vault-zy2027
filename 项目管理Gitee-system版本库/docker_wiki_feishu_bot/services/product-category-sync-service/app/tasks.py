"""前端「任务面板」用的任务清单（id 与 `timetable.CRON_JOBS` 的 `job` 一一对应）。"""

from __future__ import annotations

__all__ = ["TASKS", "TASK_IDS"]

TASKS = (
    {
        "id": "run_once",
        "title": "新品分类",
        "description": (
            "读分类表里的待分类新品 → 下载采购对接表 → Dify 视觉 + DeepSeek 判定 → "
            "本地复核与闸门 → 试算/写回 C/D/E/G → 飞书群提醒。"
        ),
        "default_cron": "0,30 9-20 * * 1-6",
        "dry_run_meaning": "只试算、不写回分类表",
        "effects": "会调用 Dify / DeepSeek；有新品时发群消息",
    },
    {
        "id": "remind",
        "title": "审核提醒",
        "description": (
            "分类表里「审核状态为空、其余列填完（效果图/链接可空）」的行，"
            "在群里 @孙玥 并同时私聊她一份提醒审核（最多列 5 条）。"
        ),
        "default_cron": "0 16 * * 1-6",
        "dry_run_meaning": "只预览待审数量和消息，不发群也不私聊",
        "effects": "只读分类表；有未审核行时发群消息 + 私聊审核人",
    },
    {
        "id": "check_names",
        "title": "品名检查",
        "description": (
            "读新品分配表的「新品品名」（从第 N 条记录起）→ 与产品分类表的末级类目比对，"
            "不合格就发群并 @「开发」列对应的人（每条都发）。"
        ),
        "default_cron": "0 8-21 * * *",
        "dry_run_meaning": "只预览、不发群、不写当日状态",
        "effects": "只读两张表；有不合格品名时发群消息",
    },
    {
        "id": "name_summary",
        "title": "品名汇总",
        "description": (
            "把当天品名检查发现过的全部问题（按开发分组）汇总成一条，"
            "私聊 `REVIEW_OPEN_ID`（与审核提醒共用）。"
        ),
        "default_cron": "40 17 * * *",
        "dry_run_meaning": "只预览汇总正文，不私聊",
        "effects": "读当日状态文件；有问题时私聊审核人",
    },
)

TASK_IDS = tuple(str(item["id"]) for item in TASKS)
