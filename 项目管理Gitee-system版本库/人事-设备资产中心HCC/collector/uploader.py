# -*- coding: utf-8 -*-
"""回传：直接写汇总机共享目录；失败落 outbox，下次打开自动补传。"""
import glob
import json
import os
import time

from . import config

PERSON_FIELDS = ("姓名", "部门", "职务")


def month_dir(share):
    return os.path.join(share, time.strftime("%Y-%m"))


def build_payload(rec, profile):
    payload = dict(rec)
    for k in PERSON_FIELDS:
        payload[k] = profile.get(k, "")
    payload["上报时间"] = time.strftime("%Y-%m-%d %H:%M:%S")
    payload["上报来源"] = "collector"
    return payload


def _write_atomic(path, payload):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _put(share, name, payload):
    """写入一个共享目录，返回完整路径。"""
    d = month_dir(share)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, name)
    _write_atomic(path, payload)
    return path


def _mirror(main_share, name, payload):
    """再往镜像地址写一份；失败只记日志，不影响主上传结果。"""
    done = []
    key = main_share.rstrip("\\").lower()
    for share in config.mirror_candidates():
        if share.rstrip("\\").lower() == key:
            continue
        ok, note = config.ensure_share(share)
        if not ok:
            config.log("镜像跳过 %s：%s" % (share, note))
            continue
        try:
            _put(share, name, payload)
            done.append(share)
            config.log("镜像已写 %s" % share)
        except OSError as e:
            config.log("镜像失败 %s：%s" % (share, e))
    return done


def upload(rec, profile, mirror=True):
    """返回 (ok, 说明)。按候选地址换着试，全不行才入队。"""
    payload = build_payload(rec, profile)
    name = config.record_filename(rec, profile)
    notes = []
    for share in config.share_candidates(profile):
        ok, note = config.ensure_share(share)
        if not ok:
            notes.append("%s：%s" % (share, note))
            continue
        try:
            path = _put(share, name, payload)
        except OSError as e:
            notes.append("%s：写入失败 %s" % (share, getattr(e, "strerror", None) or e))
            continue
        extra = _mirror(share, name, payload) if mirror else []
        if extra:
            return True, "%s（并镜像到 %s）" % (path, "、".join(extra))
        return True, path
    queue(payload, name)
    if not notes:
        return False, "未配置共享路径（缺 share.txt），已存本地待传队列"
    return False, "全部地址不可达（%s），已存本地待传队列" % "；".join(notes[:2])


def queue(payload, name):
    path = os.path.join(config.outbox_dir(), name)
    _write_atomic(path, payload)
    config.log("入队待传：%s" % path)
    return path


def pending_count():
    return len(glob.glob(os.path.join(config.outbox_dir(), "*.json")))


def flush_pending(profile):
    """把 outbox 里的记录补传上去，返回 (成功数, 失败数)。"""
    share = None
    for cand in config.share_candidates(profile):
        ok, _ = config.ensure_share(cand)
        if ok:
            share = cand
            break
    if not share:
        return 0, pending_count()
    ok_n = fail = 0
    for path in sorted(glob.glob(os.path.join(config.outbox_dir(), "*.json"))):
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            d = month_dir(share)
            os.makedirs(d, exist_ok=True)
            _write_atomic(os.path.join(d, os.path.basename(path)), payload)
            _mirror(share, os.path.basename(path), payload)   # 补传也要镜像，不然 104 缺这几条
            os.remove(path)
            ok_n += 1
        except (OSError, ValueError) as e:
            config.log("补传失败 %s：%s" % (path, e))
            fail += 1
    if ok_n:
        config.log("补传完成：成功 %d 条" % ok_n)
    return ok_n, fail
