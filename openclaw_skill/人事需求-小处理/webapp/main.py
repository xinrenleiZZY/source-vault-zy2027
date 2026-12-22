import os
import shutil
import time
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request
import uvicorn

from cul_core import merge_department_sheets_to_summary, update_summary_from_update_sheet

app = FastAPI(title="汇挚鑫-人事部管理系统", version="1.0.0")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
OUTPUT_DIR = os.path.join(DATA_DIR, "outputs")
TEMPLATE_FILE_DIR = os.path.join(BASE_DIR, "template_file")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(TEMPLATE_FILE_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


@app.get("/")
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/api/process")
async def process_file(
    file: UploadFile = File(...),
    mode: str = Form("merge"),
    update_sheet: str = Form("主机详情更新表"),
):
    if not file.filename.endswith('.xlsx'):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "仅支持 .xlsx 文件"}
        )

    timestamp = str(int(time.time()))
    safe_name = f"{timestamp}_{file.filename}"
    upload_path = os.path.join(UPLOAD_DIR, safe_name)

    with open(upload_path, "wb") as f:
        content = await file.read()
        f.write(content)

    output_name = f"processed_{timestamp}_{file.filename}"
    output_path = os.path.join(OUTPUT_DIR, output_name)

    shutil.copy2(upload_path, output_path)

    try:
        if mode == "merge":
            result = merge_department_sheets_to_summary(output_path)
        elif mode == "update":
            result = update_summary_from_update_sheet(output_path, update_sheet_name=update_sheet)
        else:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": f"未知模式: {mode}"}
            )

        if result.get("success"):
            result["download_url"] = f"/api/download/{os.path.basename(output_path)}"
        else:
            if os.path.exists(output_path):
                os.remove(output_path)

        return result

    except Exception as e:
        if os.path.exists(output_path):
            os.remove(output_path)
        return JSONResponse(
            status_code=500,
            content={"success": False, "message": f"处理失败: {str(e)}"}
        )


@app.get("/api/download/{filename}")
async def download_file(filename: str):
    file_path = os.path.join(OUTPUT_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="文件不存在或已过期")
    return FileResponse(
        file_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.get("/api/download-template")
async def download_template():
    template_path = os.path.join(TEMPLATE_FILE_DIR, "公司电脑主机详情模板.xlsx")
    if not os.path.exists(template_path):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "示例部门"
        headers = ["序号", "部门", "职位+姓名", "主机信息", "备注"]
        ws.append(headers)
        example_data = [
            [1, "技术部", "工程师-张三", "处理器：Intel i7\n主板：B760\n内存：16GB\n显卡：NVIDIA RTX 3060\n显示器：24寸\n磁盘：512GB SSD", "测试数据"],
            [2, "人事部", "主管-李四", "处理器：Intel i5\n主板：B660\n内存：32GB\n显卡：Intel UHD 730\n显示器：27寸\n磁盘：1TB SSD\n磁盘：2TB HDD", ""],
        ]
        for row_data in example_data:
            ws.append(row_data)
        ws.column_dimensions['A'].width = 8
        ws.column_dimensions['B'].width = 12
        ws.column_dimensions['C'].width = 18
        ws.column_dimensions['D'].width = 50
        ws.column_dimensions['E'].width = 15
        wb.save(template_path)

    return FileResponse(
        template_path,
        filename="公司电脑主机详情模板.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "汇挚鑫-人事部管理系统"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
