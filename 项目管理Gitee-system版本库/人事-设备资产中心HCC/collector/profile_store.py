# -*- coding: utf-8 -*-
"""员工资料本地留存：%APPDATA%\\HostCollector\\profile.json。"""
import datetime
import json
import os
import re
import time

from . import config

# 入职时间分隔符：兼容 2026-11-16 / 2026/11/16 / 2026.11.16 / 2026 年 11 月 16 日
_DATE_SEPARATORS = re.compile(r"[年月日\s/\.\-]+")


def normalize_date(text) -> str:
    """把入职时间归一化成 YYYY-MM-DD；无法识别返回空字符串。

    日期本身不合法（如 2026-02-30）也返回空；不补零的 2026-1-6 会自动补零。
    """
    raw = str(text or "").strip()
    if not raw:
        return ""
    parts = [p for p in _DATE_SEPARATORS.split(raw) if p]
    if len(parts) != 3:
        return ""
    try:
        year, month, day = (int(p) for p in parts)
        return datetime.date(year, month, day).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return ""


def normalize_onboard_date(text) -> str:
    """语义化别名：入职时间归一化。"""
    return normalize_date(text)


# 3.5：部门主数据的内置兜底列表（服务端 /api/public/departments 不可用时使用）
DEFAULT_DEPARTMENTS = [
    "IT信息技术部门", "JIT运营部", "TEMU运营部", "亚马逊", "人事部",
    "开发部", "财务部", "运营部", "采购部",
]


def department_options(profile) -> list:
    """部门下拉选项：优先缓存（profile["部门列表"]），否则/为空用内置默认。"""
    cached = profile.get("部门列表") if isinstance(profile, dict) else None
    options = []
    for item in cached or []:
        text = str(item or "").strip()
        if text and text not in options:
            options.append(text)
    return options or list(DEFAULT_DEPARTMENTS)


DEFAULTS = {
    "姓名": "",
    "部门": "",
    "职务": "",
    "入职时间": "",
    "设备序列号": "",
    "服务器地址": "http://192.168.0.193:7700",
    "兜底服务器地址": "http://192.168.40.194:7700",
    "注册令牌": "",
    "机器令牌": "",
    "采集时间": "09:30",
    "自动采集": True,
    "暂停采集": False,
    "自动更新": True,
    "开机自启": True,
    "托盘版本": "3.7.1",
    "部门列表": [],
    "部门列表更新时间": "",
    "共享路径": "",
    "图吧路径": "",
    "机器指纹": "",
    "计算机名": "",
    "首采时间": "",
    "上次采集时间": "",
    "最后采集日期": "",
    "最后上传时间": "",
    "最后成功日期": "",
    "最后心跳时间": "",
    "上次状态": "等待首次采集",
    "上次异常": "",
    "绑定状态": "",
    "归还申请时间": "",
    "归还类型": "",
    "归还状态": "",
    # 3.6：待管理员验收 / 需重新登录等待状态（重启后可恢复）
    "等待验收状态": "否",
    "等待开始时间": "",
    "等待原因": "",
    "可用新版本": "",
    "更新下载地址": "",
    "已提醒版本": "",
    "上次记录": {},
}


def load():
    path = config.profile_path()
    data = dict(DEFAULTS)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data.update(json.load(f) or {})
        except (OSError, ValueError):
            config.log("profile.json 读取失败，按默认值启动")
    if not data.get("服务器地址"):
        for seed_path in (
            os.path.join(config.exe_dir(), "agent_seed.json"),
            os.path.join(config.app_dir(), "agent_seed.json"),
        ):
            try:
                with open(seed_path, "r", encoding="utf-8-sig") as source:
                    seed = json.load(source)
                if isinstance(seed, dict):
                    data["服务器地址"] = seed.get("服务器地址") or seed.get("server") or ""
                    data["兜底服务器地址"] = (
                        seed.get("兜底服务器地址")
                        or seed.get("fallback_server")
                        or data["兜底服务器地址"]
                    )
                    data["注册令牌"] = seed.get("注册令牌") or seed.get("register_token") or ""
                    data["采集时间"] = (seed.get("采集时间") or seed.get("collect_time")
                                         or data["采集时间"])
                if data.get("服务器地址"):
                    break
            except (OSError, ValueError):
                continue
    if not data.get("服务器地址"):
        data["服务器地址"] = DEFAULTS["服务器地址"]
    if not data.get("兜底服务器地址"):
        data["兜底服务器地址"] = DEFAULTS["兜底服务器地址"]
    return data


def save(profile):
    path = config.profile_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def is_first_time(profile):
    return not (profile.get("姓名") and profile.get("部门"))


def touch_after_collect(profile, rec, uploaded):
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    profile["上次采集时间"] = now
    profile["上次记录"] = rec
    profile["机器指纹"] = rec.get("机器指纹", "")
    profile["计算机名"] = rec.get("计算机名", "")
    if not profile.get("首采时间"):
        profile["首采时间"] = now
    if uploaded:
        profile["最后上传时间"] = now
    save(profile)
