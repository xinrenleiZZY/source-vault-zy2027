# -*- coding: utf-8 -*-
import io

from openpyxl import load_workbook

from server.report import build_month_xlsx
from server.store import Store


def test_report_contains_missing_and_extra_tables(tmp_path):
    db = tmp_path / "hcc.db"

    store = Store(str(db))
    payload = {
        "机器指纹": "FP-REPORT",
        "计算机名": "PC-REPORT",
        "姓名": "台账外人员",
        "部门": "IT部",
        "职务": "测试",
        "入职时间": "2024-03-15",
        "采集时间": "2026-11-05 09:30:00",
        "操作系统": "Windows 11 专业版",
        "数据状态": "正常",
    }
    registered = store.register_machine(payload, "token")
    assert registered["status"] == "ok"
    store.push_snapshot(payload)

    content = build_month_xlsx(store, "2026-11")
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    assert "未采集清单" in workbook.sheetnames
    assert "台账外人员" in workbook.sheetnames

    missing = list(workbook["未采集清单"].values)
    extra = list(workbook["台账外人员"].values)
    assert missing[0][:5] == ("序号", "部门", "姓名", "设备", "备注")
    assert len(missing) == 2
    assert missing[1][3] == "本月无未采集人员"
    assert extra[0][:7] == (
        "序号", "采集时间", "姓名", "部门", "职务", "计算机名", "备注"
    )
    assert len(extra) == 2
    assert extra[1][6] == "台账与采集人员完全一致"
