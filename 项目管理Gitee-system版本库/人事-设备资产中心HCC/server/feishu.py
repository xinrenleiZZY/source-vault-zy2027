# -*- coding: utf-8 -*-
"""飞书推送：出表后把采集大纲发进群，并 @ 指定人。

两种发送方式，配了哪种用哪种：

  A. 应用机器人（群里已经有的那个飞书机器人）
     飞书app_id / 飞书app_secret   —— 开放平台「凭证与基础信息」里拿
     飞书chat_id（或 飞书群名）    —— chat_id 留空时按群名去机器人所在的群里找
     接收人姓名                    —— ["梁慧仪"]，程序读群成员自动换 open_id
  B. 自定义机器人 webhook（没有应用凭据时用）
     飞书webhook = https://open.feishu.cn/open-apis/bot/v2/hook/xxxx

都没配 = 只出表不推送。推送失败只返回说明，绝不影响出表结果。
"""
import json
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 15
HOST = "https://open.feishu.cn"


def _post(url, payload, token=None):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _get(url, token):
    req = urllib.request.Request(
        url, method="GET", headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _names(cfg):
    return [str(n).strip() for n in (cfg.get("接收人姓名") or []) if str(n).strip()]


def _mentions(cfg):
    """配置里直接写了 open_id 的话优先用它：[(姓名, open_id)]。"""
    out = []
    for item in cfg.get("接收人") or []:
        if isinstance(item, dict):
            oid = (item.get("open_id") or "").strip()
            if oid:
                out.append(((item.get("姓名") or "").strip(), oid))
        elif isinstance(item, str) and item.strip():
            out.append(("", item.strip()))
    return out


def _at_tags(mentions):
    """飞书文本消息里真正的 @：<at user_id="ou_xxx">名字</at>；没有就 @所有人。"""
    if not mentions:
        return '<at user_id="all">所有人</at>'
    return "".join('<at user_id="%s">%s</at>' % (oid, name or "同学")
                   for name, oid in mentions)


def build_text(summary, dirs, mentions, month=None):
    """采集情况大纲（群里看的，控制在十几行内）。"""
    month = month or summary.get("month") or ""
    lines = ["主机信息采集 · %s 已出表" % month, ""]
    lines.append("已采集 %d 台 / 台账 %d 人（去重 %d 条，原始记录 %d 条）"
                 % (summary.get("台数", 0), summary.get("台账人数", 0),
                    summary.get("去重", 0), summary.get("原始记录", 0)))
    lines.append("未采集 %d 人 ｜ 异常设备 %d 台 ｜ 台账外 %d 人"
                 % (summary.get("未采集", 0), summary.get("异常", 0),
                    summary.get("台账外", 0)))
    if summary.get("坏文件"):
        lines.append("坏文件 %d 个（需人工看一下）" % summary["坏文件"])
    where = [d for d in (dirs or []) if not d.upper().startswith("\\\\")]
    lines.append("")
    lines.append("报表位置：%s" % (where[0] if where else (dirs or ["—"])[0]))
    lines.append("文件：主机详情 / 未采集清单 / 异常设备清单")
    lines.append("")
    lines.append("%s 请到上面的文件夹看表，未采集名单在「未采集清单」里。"
                 % _at_tags(mentions))
    return "\n".join(lines)


# ------------------------------------------------------------ 自定义机器人
def _send_webhook(hook, text):
    try:
        got = _post(hook, {"msg_type": "text", "content": {"text": text}})
    except urllib.error.HTTPError as e:
        return False, "飞书返回 HTTP %s：%s" % (e.code, e.reason)
    except (urllib.error.URLError, OSError) as e:
        return False, "连不上飞书：%s" % e
    code = got.get("code", got.get("StatusCode", 0))
    if code in (0, None):
        return True, "已发群（自定义机器人）"
    return False, "飞书拒收：%s %s" % (code, got.get("msg") or "")


# ------------------------------------------------------------ 应用机器人
def _tenant_token(app_id, app_secret):
    got = _post(HOST + "/open-apis/auth/v3/tenant_access_token/internal",
                {"app_id": app_id, "app_secret": app_secret})
    if got.get("code") != 0:
        raise RuntimeError("取 token 失败：%s %s" % (got.get("code"), got.get("msg")))
    return got["tenant_access_token"]


def _find_chat(token, want):
    """按群名在机器人所在的群里找 chat_id。want 为空就取第一个群。"""
    got = _get(HOST + "/open-apis/im/v1/chats?page_size=50", token)
    if got.get("code") != 0:
        raise RuntimeError("列群失败：%s %s" % (got.get("code"), got.get("msg")))
    items = (got.get("data") or {}).get("items") or []
    if not items:
        raise RuntimeError("机器人不在任何群里（先把机器人加进群）")
    if not want:
        return items[0]["chat_id"], items[0].get("name", "")
    for it in items:
        if want in (it.get("name") or ""):
            return it["chat_id"], it.get("name", "")
    names = "、".join(it.get("name", "?") for it in items[:10])
    raise RuntimeError("没找到群「%s」，机器人当前在：%s" % (want, names))


def _resolve_names(token, chat_id, names):
    """把「梁慧仪」这类姓名换成 open_id（读群成员），省得手找 ou_ 串。"""
    url = (HOST + "/open-apis/im/v1/chats/%s/members?member_id_type=open_id"
           "&page_size=100" % urllib.parse.quote(chat_id))
    got = _get(url, token)
    if got.get("code") != 0:
        raise RuntimeError("读群成员失败：%s %s（应用可能缺 im:chat:readonly 权限）"
                           % (got.get("code"), got.get("msg")))
    members = (got.get("data") or {}).get("items") or []
    hits = []
    for want in names:
        for m in members:
            if (m.get("name") or "").strip() == want:
                hits.append((want, m.get("member_id") or ""))
                break
    return [(n, i) for n, i in hits if i]


def _send_app(cfg, text, names=None):
    app_id = (cfg.get("飞书app_id") or "").strip()
    secret = (cfg.get("飞书app_secret") or "").strip()
    try:
        token = _tenant_token(app_id, secret)
        chat_id = (cfg.get("飞书chat_id") or "").strip()
        name = ""
        if not chat_id:
            chat_id, name = _find_chat(token, (cfg.get("飞书群名") or "").strip())
        if names and not _mentions(cfg):
            try:
                hits = _resolve_names(token, chat_id, names)
            except RuntimeError:
                hits = []
            if hits:
                text = text.replace('<at user_id="all">所有人</at>', _at_tags(hits))
        got = _post(
            HOST + "/open-apis/im/v1/messages?receive_id_type=chat_id",
            {"receive_id": chat_id, "msg_type": "text",
             "content": json.dumps({"text": text}, ensure_ascii=False)},
            token)
    except urllib.error.HTTPError as e:
        return False, "飞书返回 HTTP %s：%s" % (e.code, e.reason)
    except (urllib.error.URLError, OSError) as e:
        return False, "连不上飞书：%s" % e
    except RuntimeError as e:
        return False, str(e)
    if got.get("code") == 0:
        return True, "已发群（应用机器人 %s）" % (name or chat_id[:12])
    return False, "飞书拒收：%s %s" % (got.get("code"), got.get("msg"))


def send(cfg, text, names=None):
    """按配置挑一条路发出去。返回 (ok, 说明)。"""
    hook = (cfg.get("飞书webhook") or "").strip()
    if (cfg.get("飞书app_id") or "").strip() and (cfg.get("飞书app_secret") or "").strip():
        return _send_app(cfg, text, names or _names(cfg))
    if hook:
        return _send_webhook(hook, text)
    return False, "未配置飞书（跳过推送）"


def notify(cfg, summary, dirs, month=None):
    """出表后调用；返回一行说明写进日志。"""
    mentions = _mentions(cfg)
    text = build_text(summary, dirs, mentions, month)
    ok, detail = send(cfg, text, _names(cfg))
    return ("推送成功：%s" % detail) if ok else ("推送未发：%s" % detail)
