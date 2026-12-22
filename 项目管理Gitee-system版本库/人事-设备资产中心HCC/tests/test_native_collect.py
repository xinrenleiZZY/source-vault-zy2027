# -*- coding: utf-8 -*-
import os

import pytest

from collector import native_collect


@pytest.mark.skipif(os.name != "nt", reason="Windows CIM only")
def test_native_collect_has_core_fields():
    rec, meta = native_collect.collect()
    assert rec["schema"] == 2
    assert rec["计算机名"]
    assert rec["处理器"]
    assert rec["主板"]
    assert rec["内存"]
    assert rec["机器指纹"]
    assert rec["采集源"].startswith("Windows CIM")
    assert rec["数据状态"] in ("正常", "异常")
    assert meta["seconds"] > 0
