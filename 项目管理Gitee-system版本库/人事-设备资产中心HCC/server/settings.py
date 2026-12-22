# -*- coding: utf-8 -*-
"""汇总机配置：共享路径、台账、推送。改 settings.json，不用改代码。"""
import json
import os

from .config import server_dir

DEFAULTS = {
    "共享路径": "",              # 员工回传的根目录，如 \\SERVER\主机采集
    "台账路径": "",              # 人员台账 xlsx（含 姓名/部门/职务 列），建议放共享目录由人事维护
    "本地共享目录": "",          # 汇总机在共享主机本机时填本地路径（如 D:\主机采集），绕开 UNC 环回
    "试用期计入未采集": False,    # False = 试用期（标黄或状态=试用）不算漏采
    "排除名单": "",              # 离职/报损 json，留空用默认位置
    "输出目录": "",              # 留空用 %APPDATA%\HostSummary\reports
    "报表目录": [],              # 出表落盘：第一个为主，其余镜像；留空用内置两个（104 + 本机）
    "飞书webhook": "",           # 自定义机器人 webhook；留空则不推送
    "飞书app_id": "",             # 应用机器人（群里已有的那个）
    "飞书app_secret": "",
    "飞书chat_id": "",             # 留空则按「飞书群名」去机器人所在的群里找
    "飞书群名": "",                # 如「人事行政群」，支持部分匹配
    "接收人": [],                # 直接写 open_id 时用：[{"姓名":"梁慧仪","open_id":"ou_xxx"}]
    "接收人姓名": [],            # 只写姓名：["梁慧仪"]，程序读群成员自动换 open_id
    "采集日": [1, 5],            # 采集窗口（仅提示用）
    "汇总时间": "16:00",
}


def settings_path():
    return os.path.join(server_dir(), "settings.json")


def load():
    data = dict(DEFAULTS)
    path = settings_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            data.update({k: v for k, v in raw.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass
    return data


def save(data):
    path = settings_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path


def seed_dir():
    """随包携带的配置文件所在目录：打包后是 exe 旁边，源码模式是项目根。"""
    import sys
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ensure():
    """首次运行落一份配置；exe 旁边带了 settings.json 就直接用它（免手改）。"""
    path = settings_path()
    if os.path.exists(path):
        return path
    seed = os.path.join(seed_dir(), "settings.json")
    if os.path.exists(seed):
        try:
            with open(seed, "r", encoding="utf-8") as f:
                raw = json.load(f)
            save({k: v for k, v in dict(DEFAULTS, **raw).items() if k in DEFAULTS})
            return path
        except (OSError, ValueError):
            pass
    save(dict(DEFAULTS))
    return path
