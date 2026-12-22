# -*- coding: utf-8 -*-
"""pytest 全局环境隔离（HCC 3.5）。

测试模块会在 import 时导入 `server.api`。3.5 起 `server.api` 的模块级 app 已改为延迟创建
（`__getattr__`），但为防未来回归 / 工具脚本调用 `create_app()` 的默认路径，这里在所有
测试模块导入前把默认数据目录 `HCC_DATA_DIR` 指向一个临时目录，避免测试触碰生产库。

若运行环境已显式设置 `HCC_DATA_DIR`（例如 CI 指定自己的临时目录），则尊重原值不覆盖。
"""
import os
import tempfile

if not (os.environ.get("HCC_DATA_DIR") or "").strip():
    os.environ["HCC_DATA_DIR"] = tempfile.mkdtemp(prefix="hcc-test-data-")
