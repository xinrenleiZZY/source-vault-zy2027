"""领星网页 API 客户端测试：UPC 筛选 / 响应结构容错 / 会话头构造"""

import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from api.lingxing_web import LingxingWebAPI, find_first_unused_upc, _is_ok


class TestIsOk(unittest.TestCase):
    def test_success_codes(self):
        self.assertTrue(_is_ok({"code": 1}))   # 领星网页接口成功码为 1
        self.assertTrue(_is_ok({"code": 0}))
        self.assertFalse(_is_ok({"code": -999, "msg": "未登录"}))
        self.assertFalse(_is_ok({}))


class TestFindFirstUnusedUPC(unittest.TestCase):
    def test_picks_first_unused_with_empty_remark(self):
        items = [
            {"commodity_code": "730198744584", "is_used_desc": "已使用", "remark": "B0XXX"},
            {"commodity_code": "730198744585", "is_used_desc": "未使用", "remark": "B0G5PQ2B48"},
            {"commodity_code": "730198744586", "is_used_desc": "未使用", "remark": ""},
            {"commodity_code": "730198744587", "is_used_desc": "未使用", "remark": None},
        ]
        upc, item = find_first_unused_upc(items)
        self.assertEqual(upc, "730198744586")
        self.assertIsNotNone(item)

    def test_none_when_all_used_or_remarked(self):
        items = [
            {"commodity_code": "730198744584", "is_used_desc": "未使用", "remark": "X"},
            {"commodity_code": "730198744585", "is_used_desc": "已使用", "remark": ""},
        ]
        self.assertEqual(find_first_unused_upc(items), (None, None))

    def test_empty_or_malformed(self):
        self.assertEqual(find_first_unused_upc([]), (None, None))
        self.assertEqual(find_first_unused_upc([{"is_used_desc": "未使用"}]), (None, None))
        self.assertEqual(find_first_unused_upc(["not-a-dict"]), (None, None))


class TestExtractItems(unittest.TestCase):
    def test_various_response_shapes(self):
        self.assertEqual(
            LingxingWebAPI._extract_items({"code": 0, "data": {"list": [1, 2]}}), [1, 2]
        )
        self.assertEqual(
            LingxingWebAPI._extract_items({"code": 0, "data": {"records": [1]}}), [1]
        )
        self.assertEqual(
            LingxingWebAPI._extract_items({"code": 0, "data": [1, 2, 3]}), [1, 2, 3]
        )
        self.assertEqual(LingxingWebAPI._extract_items([1, 2]), [1, 2])
        self.assertEqual(LingxingWebAPI._extract_items({"code": 0, "data": {}}), [])


class TestSessionHeaders(unittest.TestCase):
    class _FakeContext:
        async def cookies(self, url):
            return [
                {"name": "auth-token", "value": "TOKEN123"},
                {"name": "token", "value": "TOKEN_OLD"},
                {"name": "company_id", "value": "C001"},
                {"name": "uid", "value": "U001"},
                {"name": "env_key", "value": "huizhixin"},
            ]

    class _FakePage:
        def __init__(self):
            self.context = TestSessionHeaders._FakeContext()

    def test_headers_from_session_cookies(self):
        import asyncio
        headers = asyncio.run(LingxingWebAPI(self._FakePage())._session_headers())
        self.assertEqual(headers["auth-token"], "TOKEN123")       # 优先 auth-token
        self.assertEqual(headers["x-ak-company-id"], "C001")
        self.assertEqual(headers["x-ak-uid"], "U001")
        self.assertEqual(headers["x-ak-env-key"], "huizhixin")
        self.assertEqual(headers["x-ak-request-source"], "erp")


if __name__ == "__main__":
    unittest.main(verbosity=2)
