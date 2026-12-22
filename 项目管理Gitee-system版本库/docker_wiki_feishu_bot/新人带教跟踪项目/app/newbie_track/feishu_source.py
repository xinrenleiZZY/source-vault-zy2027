# -*- coding: utf-8 -*-
"""飞书电子表格数据源：名单 / 任务标注 / 日常填报。"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .sources import Row, cell_text
from .timeutil import parse_date

BASE = "https://open.feishu.cn/open-apis"

# tenant_access_token 过期/无效时飞书返回的错误码，命中后必须重新鉴权再重试一次
TOKEN_ERRORS = frozenset({99991661, 99991663, 99991664})


def api(method, path, tk=None, body=None, query=None):
    url = BASE + path
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json; charset=utf-8")
    if tk:
        req.add_header("Authorization", f"Bearer {tk}")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        try:
            return json.loads(raw)
        except ValueError:
            return {"code": exc.code, "msg": raw[:300]}


class FeishuTable:
    """读名单、任务标注、日常填报；标题不存在时给出明确报错。"""

    def __init__(self, app_id: str, cred: str, wiki_token: str):
        self.app_id = app_id
        self.cred = cred
        self.tk = self._auth(app_id, cred)
        self.stoken = self._resolve(wiki_token)
        self.sheets = {s["title"]: s["sheet_id"] for s in self._sheet_list()}
        for need in ("名单", "任务标注", "日常填报"):
            if need not in self.sheets:
                raise RuntimeError(f"表格缺少工作表：{need}；现有 {list(self.sheets)}")

    # ---------- 底层 ----------
    def _auth(self, app_id, cred):
        res = api("POST", "/auth/v3/tenant_access_token/internal",
                  body={"app_id": app_id, "app_secret": cred})
        if res.get("code") != 0:
            raise RuntimeError(f"飞书鉴权失败：{res.get('code')} {res.get('msg')}")
        return res.get("tenant_access_token") or (res.get("data") or {}).get("tenant_access_token")

    def _call(self, method, path, body=None, query=None):
        """带令牌失效重试的调用：命中 TOKEN_ERRORS 就换新令牌重放一次。"""
        res = api(method, path, self.tk, body=body, query=query)
        if res.get("code") in TOKEN_ERRORS:
            self.tk = self._auth(self.app_id, self.cred)
            res = api(method, path, self.tk, body=body, query=query)
        return res

    def _resolve(self, wiki_token):
        res = self._call("GET", "/wiki/v2/spaces/get_node",
                         query={"token": wiki_token, "obj_type": "wiki"})
        node = (res.get("data") or {}).get("node") or {}
        if res.get("code") != 0 or node.get("obj_type") != "sheet":
            raise RuntimeError(f"wiki 解析失败：{res.get('code')} {res.get('msg')}")
        return node["obj_token"]

    def _sheet_list(self):
        res = self._call("GET", f"/sheets/v3/spreadsheets/{self.stoken}/sheets/query")
        return (res.get("data") or {}).get("sheets") or []

    def values(self, title: str, rng: str = "A1:L2000") -> list[list]:
        sid = self.sheets[title]
        path = (f"/sheets/v2/spreadsheets/{self.stoken}/values/"
                + urllib.parse.quote(f"{sid}!{rng}"))
        res = self._call("GET", path, query={"valueRenderOption": "ToString"})
        if res.get("code") != 0:
            raise RuntimeError(f"读 {title} 失败：{res.get('code')} {res.get('msg')}")
        rows = (res.get("data") or {}).get("valueRange", {}).get("values") or []
        while rows and not any(str(c).strip() for c in rows[-1] if c is not None):
            rows.pop()
        return rows

    # ---------- 业务 ----------
    def roster(self) -> list[tuple[str, str]]:
        out = []
        for row in self.values("名单")[1:]:
            name = cell_text(row[0] if row else "").strip()
            if not name:
                continue
            mentor = cell_text(row[1] if len(row) > 1 else "").strip()
            out.append((name, mentor))
        return out

    def rows_on(self, day) -> list[Row]:
        """读填报行。姓名/日期只在首行时（合并填写），续行沿用上一条。"""
        rows = []
        last_name = ""
        last_day = None
        for row in self.values("日常填报")[1:]:
            row = list(row) + [""] * (12 - len(row))
            name = cell_text(row[0]).strip()
            row_day = parse_date(cell_text(row[1]))
            if name:
                last_name, last_day = name, row_day
            else:
                if not any(cell_text(c).strip() for c in row):
                    continue  # 整行空白，跳过
                name, row_day = last_name, row_day or last_day
            if not name:
                continue
            product = cell_text(row[3])
            task_type = cell_text(row[4])
            minutes = cell_text(row[5])
            if not (product or task_type or minutes):
                continue  # 只有链接/备注的续行，不算一条任务
            rows.append(Row(name=name, day=row_day,
                            raw={"category": cell_text(row[2]), "task": task_type}))
        return rows

    def plans_on(self, day) -> dict:
        out: dict[str, int] = {}
        for row in self.values("任务标注")[1:]:
            row = list(row) + [""] * (7 - len(row))
            if parse_date(cell_text(row[0])) != day:
                continue
            name = cell_text(row[1]).strip()
            if not name:
                continue
            raw = cell_text(row[3]).strip()
            try:
                count = int(float(raw))
            except ValueError:
                continue
            out[name] = out.get(name, 0) + count
        return out


class FeishuPlans:
    def __init__(self, table: FeishuTable):
        self.table = table

    def on(self, day) -> dict:
        return self.table.plans_on(day)
