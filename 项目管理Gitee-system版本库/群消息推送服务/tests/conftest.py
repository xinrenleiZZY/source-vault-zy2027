"""测试公共装置（TS-2 隔离：临时库 + 临时日志目录，不连生产库、不依赖外网）。

环境变量必须在导入 `app.config` 之前设置，因为配置在导入期构造单例。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Iterator, List

_TMP = Path(tempfile.mkdtemp(prefix="spa_tests_"))

os.environ.update(
    {
        "ALERT_DB_PATH": str(_TMP / "test.db"),
        "ALERT_LOG_PATH": str(_TMP / "test.log"),
        "FEISHU_AT_MAP_FILE": str(_TMP / "at_map.json"),
        "FEISHU_APP_ID": "cli_test_app",
        "FEISHU_APP_SECRET": "test-secret",
        "FEISHU_WEBHOOK_URL": "",
        "FEISHU_DEFAULT_CHAT_ID": "oc_default",
        "FEISHU_GROUPS": "oc_broadcast_a,oc_broadcast_b",
        "FEISHU_AT_MAP": (
            '{"运营B班-何紫欣":"on_he","运营A班-赵玉筠":"on_zhao",'
            '"运营B班-李玉怡":"on_liyuyi","运营A班-李柳娟":"on_liliujuan",'
            '"运营B班-吴君怡":"on_wu","运营B班-李永琪":"on_liyongqi",'
            '"运营A班-许心月":"on_xu"}'
        ),
        "API_TOKEN": "",
        "SEND_CHANNEL": "auto",
        "CORS_ALLOW_ORIGINS": "",
        "LOG_PAYLOAD": "false",
        "SEVERITY_WARN_PCT": "0.5",
        "SEVERITY_HIGH_PCT": "1.0",
    }
)

import pytest  # noqa: E402  (必须在设置环境变量之后导入)
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    import main

    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture()
def sample_rows() -> List[List[str]]:
    return [
        ["店铺A", "运营A", "Shipment placement issues", "1.28%", "APR 6.83%", "6 Outstanding defects", "$110.40 in fees"],
        ["店铺A", "运营A", "Misrouted shipment defects", "0.24%", "APR 25.00%", "2 Outstanding defects", "$32.38 in fees"],
        ["店铺B", "运营B", "On-time arrival", "7.26%", "APR 23.57%", " All defects resolved", "$0.00 in fees"],
    ]
