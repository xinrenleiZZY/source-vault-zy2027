"""系统监控只读 API（图片上传 / 物流追踪）离线测试。"""
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services import monitor_apis as m  # noqa: E402


def test_plan_image_and_logistics():
    calls = m.plan("图片上传今天成功多少", [])
    assert [c["tool"] for c in calls] == ["image_summary", "image_records"]

    calls = m.plan("B0HLDBF21G 图片上传到哪一步了", ["B0HLDBF21G"])
    assert calls[0]["tool"] == "image_records"
    assert calls[0]["params"]["asin"] == "B0HLDBF21G"
    assert calls[0]["params"]["page_size"] == 5

    calls = m.plan("图片最近飞书通知发了什么", [])
    assert calls[0]["tool"] == "image_feishu"

    calls = m.plan("B0HLDBF21G 预计什么时候到货", ["B0HLDBF21G"])
    assert calls[0]["tool"] == "logistics_arrival"
    assert calls[0]["params"]["asins"] == "B0HLDBF21G"


def test_image_get_unwraps_data_and_no_auth():
    captured = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(
                {"code": 0, "message": "ok", "data": {"records_total": 224}}
            ).encode()

    def fake(req, timeout=None):
        captured["method"] = req.get_method()
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.headers.items()}
        return Resp()

    orig = m.urllib.request.urlopen
    m.urllib.request.urlopen = fake
    try:
        data = m._get_sync("image_summary", {}, 5)
    finally:
        m.urllib.request.urlopen = orig
    assert data["records_total"] == 224
    assert captured["method"] == "GET"
    assert "x-api-token" not in captured["headers"]


def test_logistics_requires_token():
    orig = m.LOGISTICS_TOKEN
    m.LOGISTICS_TOKEN = ""
    try:
        try:
            m._get_sync("logistics_summary", {}, 5)
            assert False, "无令牌应报错"
        except m.MonitorAPIError as e:
            assert "访问令牌" in str(e)
    finally:
        m.LOGISTICS_TOKEN = orig


def test_logistics_sends_token():
    captured = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"total": 3374, "records": []}).encode()

    def fake(req, timeout=None):
        captured["token"] = {k.lower(): v for k, v in req.headers.items()}.get("x-api-token")
        captured["method"] = req.get_method()
        return Resp()

    orig_tok, orig_open = m.LOGISTICS_TOKEN, m.urllib.request.urlopen
    m.LOGISTICS_TOKEN = "logi-token"
    m.urllib.request.urlopen = fake
    try:
        m._get_sync("logistics_summary", {}, 5)
    finally:
        m.LOGISTICS_TOKEN = orig_tok
        m.urllib.request.urlopen = orig_open
    assert captured["token"] == "logi-token"
    assert captured["method"] == "GET"


def test_summaries():
    text = "\n".join(
        m._summary_lines(
            "image_summary",
            {
                "records_total": 224, "asins_total": 131,
                "status_counts": {"success": 212, "failed": 12},
                "last_poll_at": "2026-10-29T11:32:04+08:00",
                "last_poll_ok_at": "2026-10-29T11:32:05+08:00",
                "messages_today": 0, "messages_failed": 3,
            },
        )
    )
    assert "224" in text and "212" in text and "失败 12" in text

    text = "\n".join(
        m._summary_lines(
            "image_records",
            {"items": [{"parent_asin": "B0X", "item_name": "N", "status_name": "提交成功"}]},
        )
    )
    assert "B0X" in text and "提交成功" in text


if __name__ == "__main__":
    import traceback

    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
        except Exception:
            failed += 1
            print(f"[FAIL] {fn.__name__}")
            traceback.print_exc()
    print(f"\n{len(fns) - failed}/{len(fns)} 通过")
    sys.exit(1 if failed else 0)
