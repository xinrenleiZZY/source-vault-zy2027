# -*- coding: utf-8 -*-
"""无界面自检：原生采集、配置读取和队列状态，结果同时写日志。"""
import json
import os

from . import config, native_collect, profile_store


def run() -> int:
    lines = []
    try:
        rec, meta = native_collect.collect()
        lines.append("采集=成功")
        lines.append("耗时=%.2fs" % meta.get("seconds", 0))
        lines.append("计算机名=%s" % rec.get("计算机名", ""))
        lines.append("处理器=%s" % rec.get("处理器", ""))
        lines.append("主板=%s" % rec.get("主板", ""))
        lines.append("内存=%s" % rec.get("内存", ""))
        lines.append("磁盘=%s" % rec.get("磁盘1", ""))
        lines.append("指纹=%s" % rec.get("机器指纹", ""))
        lines.append("状态=%s %s" % (rec.get("数据状态"), rec.get("异常说明", "")))
        profile = profile_store.load()
        lines.append("人员=%s/%s/%s" % (
            profile.get("姓名", ""), profile.get("部门", ""), profile.get("职务", "")))
        lines.append("服务器=%s" % profile.get("服务器地址", ""))
        code = 0
    except Exception as exc:  # noqa: BLE001
        lines.append("采集=失败")
        lines.append("异常=%r" % exc)
        code = 1
    body = "\n".join(lines)
    config.log("自检：" + body.replace("\n", " | "))
    path = os.path.join(config.exe_dir(), "self_check.txt")
    try:
        with open(path, "w", encoding="utf-8") as output:
            output.write(body + "\n")
    except OSError:
        pass
    print(body)
    return code
