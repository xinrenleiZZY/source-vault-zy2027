"""验证生成的 ProductOnboardingTemplate 内容（读取 Enroll your products 数据行）"""

import sys

import openpyxl


def main() -> int:
    path = sys.argv[1]
    wb = openpyxl.load_workbook(path, keep_vba=True)
    ws = wb["Enroll your products"]
    print("表头(第7行):", [ws.cell(7, c).value for c in range(1, 6)])
    for r in range(8, 12):
        vals = [ws.cell(r, c).value for c in range(1, 16)]
        if not any(vals):
            break
        print(f"行{r}:", {
            "Brand": vals[0], "Title": vals[1], "SKU": vals[2],
            "GTIN": vals[3], "ASIN": vals[4], "Country": vals[5],
            "LabelType": vals[8], "Identifier": vals[9], "BrandLogo": vals[11],
        })
    print("模板元数据(P1):", str(ws.cell(1, 16).value)[:60])
    wb.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
