"""showOnline 库存字段映射：字段名与领星页面口径保持一致。"""

from scripts.sync_fba_stock_web import extract_stock


def test_extract_stock_maps_all_inventory_fields():
    items = [{
        "asin": "B0TEST0001",
        "msku": "MSKU-1",
        "fnsku": "X004TEST01",
        "afn_fulfillable_quantity": "75",
        "afn_reserved_quantity": "8",
        "reserved_fc_transfers": "3",
        "reserved_fc_processing": "2",
        "reserved_customerorders": "1",
        "afn_inbound_shipped_quantity": "11",
        "afn_unsellable_quantity": "4",
        "afn_inbound_working_quantity": "5",
        "afn_inbound_receiving_quantity": "6",
    }]

    stock = extract_stock(items)["B0TEST0001"]

    assert stock["fba_available"] == 75
    assert stock["fba_reserved"] == 8
    assert stock["fba_fc_transfers"] == 3
    assert stock["fba_fc_processing"] == 2
    assert stock["fba_customerorders"] == 1
    assert stock["fba_inbound_shipped"] == 11
    assert stock["fba_unsellable"] == 4
    assert stock["fba_inbound_working"] == 5
    assert stock["fba_inbound_receiving"] == 6
    assert stock["fnsku"] == "X004TEST01"


def test_extract_stock_keeps_nonzero_columns_when_same_asin_has_multiple_msku():
    items = [
        {
            "asin": "B0TEST0002",
            "msku": "MSKU-A",
            "afn_fulfillable_quantity": 10,
            "afn_inbound_working_quantity": 0,
        },
        {
            "asin": "B0TEST0002",
            "msku": "MSKU-B",
            "afn_fulfillable_quantity": 0,
            "afn_inbound_working_quantity": 7,
        },
    ]

    stock = extract_stock(items)["B0TEST0002"]

    assert stock["fba_available"] == 10
    assert stock["fba_inbound_working"] == 7
