# -*- coding: utf-8 -*-
"""打包自检：HostCollector.exe --selftest 真采一次并上传，结果写 exe 目录。"""
import os

from . import config, hardware, uploader


def _write(lines):
    body = "\n".join(lines)
    try:
        with open(os.path.join(config.exe_dir(), "selftest_result.txt"),
                  "w", encoding="utf-8") as f:
            f.write(body + "\n")
    except OSError:
        pass
    config.log("自检：" + body.replace("\n", " | "))


def run():
    lines = []
    share = config.share_path()
    lines.append("共享路径=%s" % (share or "（未配置）"))
    if not share:
        lines.append("结论=没有可用的共享地址：请在 exe 同目录放 share.txt（一行 UNC），否则永远不上传")
        _write(lines)
        return 1
    others = config.share_candidates()[1:]
    if others:
        lines.append("兑底地址=%s" % "、".join(others))
    mirrors = config.mirror_candidates()
    lines.append("镜像地址=%s" % ("、".join(mirrors) if mirrors else "（无）"))
    ok, note = config.ensure_share(share)
    lines.append("连通=%s（%s）" % (ok, note))
    lines.append("AIDA=%s" % (hardware.find_aida64() or "未找到"))
    lines.append("--- 查找依据 ---")
    lines.extend(hardware.describe_aida().split("\n"))
    if ok:
        try:
            rec, meta = hardware.collect()
            lines.append("采集=%.1fs 处理器=%s" % (meta.get("seconds", 0), rec.get("处理器", "")))
            prof = {"姓名": "自检", "部门": "IT信息技术部门"}
            up_ok, info = uploader.upload(rec, prof, mirror=False)   # 自检不镜像，免得污染生产
            lines.append("上传=%s %s" % (up_ok, info))
            if up_ok and os.path.isfile(info):
                os.remove(info)
                lines.append("清理=OK")
        except Exception as e:                 # noqa: BLE001 - 自检必须出结果而不是崩
            lines.append("异常=%r" % e)
    _write(lines)
    return 0 if ok else 1
