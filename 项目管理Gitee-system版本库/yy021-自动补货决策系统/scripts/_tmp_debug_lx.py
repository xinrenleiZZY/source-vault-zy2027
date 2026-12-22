# -*- coding: utf-8 -*-
"""临时调试：查看领星 MCP query_fba_valid_list 实际返回"""
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import mcp_client as mc


def main():
    r = mc.mcp_call("lingxing", "query_fba_valid_list", {"length": 5, "offset": 0})
    print(f"type={type(r)}")
    if isinstance(r, str):
        print(r[:600])
    else:
        print(json.dumps(r, ensure_ascii=False, default=str)[:1200])


main()
