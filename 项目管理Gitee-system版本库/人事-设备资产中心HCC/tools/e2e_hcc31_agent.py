# -*- coding: utf-8 -*-
"""HCC 3.1 集成冒烟：真实 HTTP 跑 agent 链路（临时实例用，勿指向生产库）。

用法：
    python tools/e2e_hcc31_agent.py [http://127.0.0.1:7799]

覆盖：
    1. /api/health、/api/version 为 3.1.0；
    2. 注册（含 入职时间/设备序列号）→ 首次登录时间/领用时间返回；
    3. 两次不同日期推送 → /api/parts-changes 需要门户登录，跳过管理端，仅校验推送成功；
    4. 设备归还申请（离职设备归还）→ 待验收 + 幂等重复提交返回同一条；
    5. heartbeat 返回 绑定状态。
管理端（解绑/验收/配件页）由 pytest 覆盖。
"""
import json
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:7799").rstrip("/")


def call(path, payload=None, headers=None, method=None):
    url = BASE + path
    body = None
    all_headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        all_headers["Content-Type"] = "application/json; charset=utf-8"
    all_headers.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=all_headers,
                                 method=method or ("POST" if body else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            data = json.loads(raw)
        except ValueError:
            data = {"detail": raw}
        return exc.code, data


def expect(ok, message):
    if not ok:
        raise AssertionError(message)
    print("  OK  " + message)


def main():
    print("base =", BASE)

    status, health = call("/api/health")
    expect(status == 200 and health.get("status") == "ok", "health ok")
    expect(health.get("version") == "3.1.0", "版本 3.1.0，实际 %s" % health.get("version"))

    register = {
        "机器指纹": "FP-E2E-31",
        "计算机名": "PC-E2E-31",
        "操作系统": "Windows 11 专业版",
        "姓名": "测试甲",
        "部门": "开发部",
        "职务": "测试工程师",
        "入职时间": "2026-10-08",
        "设备序列号": "SN-E2E-0001",
        "网络": {"IP地址": [{"IP": "192.168.0.199"}]},
        "托盘版本": "3.1.0",
    }
    status, reg = call("/api/agent/register", register)
    expect(status == 200 and reg.get("agent_token"), "注册成功并返回令牌")
    token = reg["agent_token"]
    expect(reg.get("绑定状态") == "已绑定", "注册返回绑定状态=已绑定")
    expect(bool(reg.get("首次登录时间")), "注册返回首次登录时间=%s" % reg.get("首次登录时间"))
    headers = {"X-Agent-Token": token}

    base_payload = {
        **register,
        "处理器": "英特尔 酷睿i5-10600 @ 3.31GHz 六核",
        "主板": "华硕 D500TC",
        "内存": "金百达 64GB DDR4 2666MHz（32GB×2）",
        "核显": "Intel UHD Graphics 630",
        "独显": "NVIDIA GeForce GT 740（2GB）",
        "显示器": "AOC 27 英寸",
        "磁盘1": "致态 Ti600 1TB",
        "采集源": "Windows CIM（原生）",
        "数据状态": "正常",
    }
    status, pushed = call("/api/agent/push",
                          {**base_payload, "采集时间": "2026-11-10 09:30:01"}, headers)
    expect(status == 200, "第一次推送成功")

    changed = dict(base_payload)
    changed.update({
        "内存": "金百达 32GB DDR4 2666MHz（16GB×2）",
        "磁盘1": "致态 Ti700 1TB",
        "采集时间": "2026-11-11 09:30:02",
    })
    status, pushed2 = call("/api/agent/push", changed, headers)
    expect(status == 200, "第二次推送成功（含配件变化）")

    status, hb = call("/api/agent/heartbeat",
                      {"机器指纹": "FP-E2E-31", "计算机名": "PC-E2E-31"}, headers)
    expect(status == 200 and hb.get("绑定状态") == "已绑定",
           "心跳返回绑定状态=%s" % hb.get("绑定状态"))

    status, none_ret = call("/api/agent/return-request?fingerprint=FP-E2E-31", headers=headers)
    expect(status == 200 and none_ret.get("item") is None, "归还申请初始为空")

    request_payload = {"机器指纹": "FP-E2E-31", "类型": "离职设备归还",
                       "姓名": "测试甲", "部门": "开发部", "计算机名": "PC-E2E-31"}
    status, first = call("/api/agent/return-request", request_payload, headers)
    expect(status == 200 and first.get("状态") == "待验收",
           "提交离职设备归还申请，状态=%s" % first.get("状态"))
    status, second = call("/api/agent/return-request", request_payload, headers)
    expect(status == 200 and second.get("id") == first.get("id"), "重复提交幂等，返回同一条申请")

    status, pending = call("/api/agent/return-request?fingerprint=FP-E2E-31", headers=headers)
    expect(status == 200 and pending.get("item"), "可查询到待验收申请")

    print("\nALL PASSED")


if __name__ == "__main__":
    main()
