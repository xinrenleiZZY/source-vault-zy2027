import pandas as pd
import re
import os
from openpyxl import load_workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.utils import get_column_letter

def parse_hardware_info(hardware_str):
    if not isinstance(hardware_str, str):
        return {key: '' for key in ['cpu', 'motherboard', 'memory', 'igpu', 'dgpu', 'monitor', 'disks']}

    data = {
        'cpu': '', 'motherboard': '', 'memory': '',
        'igpu': '', 'dgpu': '', 'monitor': '', 'disks': []
    }

    lines = hardware_str.strip().split('\n')
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        colon_pos = -1
        if '：' in line:
            colon_pos = line.index('：')
            key = line[:colon_pos].strip()
            value = line[colon_pos + 1:].strip() if colon_pos + 1 < len(line) else ''
        elif ':' in line:
            colon_pos = line.index(':')
            key = line[:colon_pos].strip()
            value = line[colon_pos + 1:].strip() if colon_pos + 1 < len(line) else ''
        else:
            i += 1
            continue

        if not value and i + 1 < len(lines):
            multi_line_values = []
            j = i + 1
            while j < len(lines):
                next_line = lines[j].strip()
                if '：' in next_line or ':' in next_line:
                    break
                if next_line:
                    multi_line_values.append(next_line)
                j += 1
            if multi_line_values:
                value = '\n'.join(multi_line_values)
            i = j - 1

        if '处理器' in key:
            data['cpu'] = value
        elif '主板' in key:
            data['motherboard'] = value
        elif '内存' in key:
            data['memory'] = value
        elif '显卡' in key:
            gpu_value = value
            igpu_keywords = ['Intel HD', 'Intel UHD', 'Intel Iris', 'AMD Radeon Graphics', 'Integrated', '核显', '集成显卡']
            dgpu_keywords = ['NVIDIA', 'GeForce', 'AMD Radeon RX', 'RTX', 'GTX', '独显', '独立显卡']
            is_igpu = any(keyword in gpu_value for keyword in igpu_keywords)
            is_dgpu = any(keyword in gpu_value for keyword in dgpu_keywords)
            if 'Intel' in gpu_value and ('HD' in gpu_value or 'UHD' in gpu_value or 'Iris' in gpu_value):
                is_igpu = True
            if '\n' in gpu_value:
                gpu_lines = gpu_value.split('\n')
                for gpu_line in gpu_lines:
                    if any(keyword in gpu_line for keyword in dgpu_keywords):
                        data['dgpu'] = gpu_line.strip()
                    elif any(keyword in gpu_line for keyword in igpu_keywords) or ('Intel' in gpu_line and ('HD' in gpu_line or 'UHD' in gpu_line)):
                        data['igpu'] = gpu_line.strip()
            else:
                if is_dgpu:
                    data['dgpu'] = gpu_value
                elif is_igpu:
                    data['igpu'] = gpu_value
                else:
                    data['dgpu'] = gpu_value
        elif '显示器' in key:
            data['monitor'] = value
        elif '磁盘' in key:
            disk_lines = value.split('\n')
            disk_lines = [d.strip() for d in disk_lines if d.strip()]
            data['disks'] = disk_lines

        i += 1

    return data


def parse_name_and_title(name_title_str):
    if not isinstance(name_title_str, str):
        return '', ''
    if '-' in name_title_str:
        parts = name_title_str.split('-', 1)
    elif '+' in name_title_str:
        parts = name_title_str.split('+', 1)
    else:
        return '', name_title_str
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    return '', name_title_str


_CHINESE_TO_ENGLISH = {
    '序号': 'serial_num', '姓名': 'name', '部门': 'department', '职务': 'title',
    '操作系统': 'os', '处理器': 'cpu', '主板': 'motherboard', '内存': 'memory',
    '核显': 'igpu', '独显': 'dgpu', '显示器': 'monitor', '备注': 'remark',
}


def _write_and_format_summary(excel_path, summary_df, summary_sheet_name='总表', sort_by_serial=True):
    max_disk_count = summary_df['disks'].apply(len).max() if len(summary_df) > 0 else 0

    disk_columns = {}
    for i in range(max_disk_count):
        disk_columns[f'disk{i+1}'] = summary_df['disks'].apply(
            lambda disks: disks[i] if i < len(disks) else ''
        )

    for col_name, col_data in disk_columns.items():
        summary_df[col_name] = col_data

    summary_df = summary_df.drop('disks', axis=1)

    if sort_by_serial:
        summary_df['serial_num'] = pd.to_numeric(summary_df['serial_num'], errors='coerce')
        summary_df = summary_df.sort_values('serial_num').reset_index(drop=True)

    column_mapping = {
        'serial_num': '序号', 'name': '姓名', 'department': '部门', 'title': '职务',
        'os': '操作系统', 'cpu': '处理器', 'motherboard': '主板', 'memory': '内存',
        'igpu': '核显', 'dgpu': '独显', 'monitor': '显示器', 'remark': '备注'
    }
    for i in range(max_disk_count):
        column_mapping[f'disk{i+1}'] = f'磁盘{i+1}'

    summary_df = summary_df.rename(columns=column_mapping)

    with pd.ExcelWriter(excel_path, engine='openpyxl', mode='a', if_sheet_exists='replace') as writer:
        if summary_sheet_name in writer.book.sheetnames:
            std = writer.book[summary_sheet_name]
            writer.book.remove(std)
        summary_df.to_excel(writer, sheet_name=summary_sheet_name, index=False)

        worksheet = writer.sheets[summary_sheet_name]

        header_font = Font(name='微软雅黑', size=11, bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell_font = Font(name='微软雅黑', size=10)
        cell_alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
        thin_border = Border(
            left=Side(style='thin', color='000000'),
            right=Side(style='thin', color='000000'),
            top=Side(style='thin', color='000000'),
            bottom=Side(style='thin', color='000000')
        )

        column_widths = {
            'A': 6, 'B': 10, 'C': 15, 'D': 12, 'E': 12,
            'F': 30, 'G': 35, 'H': 25, 'I': 25, 'J': 25, 'K': 30, 'L': 20,
        }
        for i in range(max_disk_count):
            col_letter = get_column_letter(ord('M') - ord('A') + 1 + i)
            column_widths[col_letter] = 30

        for col_letter, width in column_widths.items():
            worksheet.column_dimensions[col_letter].width = width

        for cell in worksheet[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border

        for row in worksheet.iter_rows(min_row=2, max_row=worksheet.max_row):
            for cell in row:
                cell.font = cell_font
                cell.alignment = cell_alignment
                cell.border = thin_border

        worksheet.row_dimensions[1].height = 30
        for row_idx in range(2, worksheet.max_row + 1):
            worksheet.row_dimensions[row_idx].height = 40


def merge_department_sheets_to_summary(excel_path, summary_sheet_name='总表'):
    xl = pd.ExcelFile(excel_path)
    sheet_names = xl.sheet_names

    sheets_to_merge = [name for name in sheet_names
                       if name != summary_sheet_name and name != '格式规范' and name != '汇总']

    if not sheets_to_merge:
        return {"success": False, "message": "没有找到除总表外的其他工作表"}

    all_rows = []
    processed_depts = 0

    for dept_name in sheets_to_merge:
        df = pd.read_excel(excel_path, sheet_name=dept_name, header=0, skiprows=1)

        if df.empty:
            continue

        if len(df.columns) >= 5:
            df = df.iloc[:, :5]
            df.columns = ['serial_num', 'department', 'name_title', 'hardware_info', 'remark']
        else:
            continue

        processed_depts += 1
        for idx, row in df.iterrows():
            serial_num = row['serial_num']
            department = row['department'] if not pd.isna(row['department']) else ''
            name_title = row['name_title']
            hardware_info = row['hardware_info']
            remark = row['remark'] if not pd.isna(row['remark']) else ''

            if pd.isna(serial_num) or pd.isna(name_title):
                continue
            if pd.isna(hardware_info) or str(hardware_info).strip() == '':
                continue

            title, name = parse_name_and_title(str(name_title))
            hardware = parse_hardware_info(str(hardware_info))

            all_rows.append({
                'serial_num': serial_num, 'name': name, 'department': department,
                'title': title, 'os': 'win11/win10 X64',
                'cpu': hardware['cpu'], 'motherboard': hardware['motherboard'],
                'memory': hardware['memory'], 'igpu': hardware['igpu'],
                'dgpu': hardware['dgpu'], 'monitor': hardware['monitor'],
                'disks': hardware['disks'], 'remark': remark
            })

    if not all_rows:
        return {"success": False, "message": "没有提取到任何有效数据"}

    summary_df = pd.DataFrame(all_rows)
    _write_and_format_summary(excel_path, summary_df, summary_sheet_name=summary_sheet_name)

    max_disks = summary_df['disks'].apply(len).max() if len(summary_df) > 0 else 0

    return {
        "success": True,
        "message": f"合并完成！处理了 {processed_depts} 个部门，生成 {len(all_rows)} 条记录",
        "record_count": len(all_rows),
        "dept_count": processed_depts,
        "max_disks": max_disks
    }


def _parse_update_rows(excel_path, sheet_name='主机详情更新表'):
    if sheet_name not in pd.ExcelFile(excel_path).sheet_names:
        return [], f"工作簿中不存在工作表 '{sheet_name}'"

    df = pd.read_excel(excel_path, sheet_name=sheet_name, header=0)
    if df.empty:
        return [], f"工作表 '{sheet_name}' 无数据"

    if len(df.columns) >= 5:
        df = df.iloc[:, :5]
        df.columns = ['serial_num', 'department', 'name_title', 'hardware_info', 'remark']
    else:
        return [], f"工作表 '{sheet_name}' 列数不足5列"

    rows = []
    for _, row in df.iterrows():
        serial_num = row['serial_num']
        department = row['department'] if not pd.isna(row['department']) else ''
        name_title = row['name_title']
        hardware_info = row['hardware_info']
        remark = row['remark'] if not pd.isna(row['remark']) else ''

        if pd.isna(serial_num) or pd.isna(name_title):
            continue
        if pd.isna(hardware_info) or str(hardware_info).strip() == '':
            continue

        title, name = parse_name_and_title(str(name_title))
        hardware = parse_hardware_info(str(hardware_info))

        rows.append({
            'serial_num': serial_num, 'name': name,
            'name_title': str(name_title).strip(),
            'department': department, 'title': title,
            'os': 'win11/win10 X64',
            'cpu': hardware['cpu'], 'motherboard': hardware['motherboard'],
            'memory': hardware['memory'], 'igpu': hardware['igpu'],
            'dgpu': hardware['dgpu'], 'monitor': hardware['monitor'],
            'disks': hardware['disks'], 'remark': remark,
            '_hardware_raw': str(hardware_info),
        })
    return rows, None


def _read_existing_summary(excel_path, summary_sheet_name='总表'):
    df = pd.read_excel(excel_path, sheet_name=summary_sheet_name, header=0)
    if df.empty:
        return pd.DataFrame()

    col_map = {}
    disk_cols = []
    for col in df.columns:
        if col in _CHINESE_TO_ENGLISH:
            col_map[col] = _CHINESE_TO_ENGLISH[col]
        elif str(col).startswith('磁盘'):
            disk_cols.append(col)

    df = df.rename(columns=col_map)
    df['disks'] = df.apply(
        lambda r: [str(r[c]).strip() for c in disk_cols if pd.notna(r[c]) and str(r[c]).strip()],
        axis=1
    )
    df = df.drop(columns=disk_cols, errors='ignore')

    needed = {'serial_num', 'name', 'department', 'title', 'os', 'cpu', 'motherboard',
              'memory', 'igpu', 'dgpu', 'monitor', 'remark', 'disks'}
    for col in needed:
        if col not in df.columns:
            df[col] = ''

    df['name_title'] = df.apply(
        lambda r: (str(r['title']) + '-' + str(r['name'])).strip('-'), axis=1
    )
    return df


def update_summary_from_update_sheet(main_excel_path, update_sheet_name='主机详情更新表', summary_sheet_name='总表'):
    update_rows, error = _parse_update_rows(main_excel_path, sheet_name=update_sheet_name)
    if error:
        return {"success": False, "message": error}
    if not update_rows:
        return {"success": False, "message": f"工作表 '{update_sheet_name}' 无有效数据"}

    update_df = pd.DataFrame(update_rows)
    update_keys = set(update_df['name_title'].str.strip())

    try:
        existing_df = _read_existing_summary(main_excel_path, summary_sheet_name)
    except Exception:
        existing_df = pd.DataFrame()

    if existing_df.empty:
        final_df = update_df.copy()
        updated_count = 0
        added_count = len(final_df)
    else:
        existing_df['_hardware_raw'] = ''
        before = len(existing_df)
        matched_mask = existing_df['name_title'].str.strip().isin(update_keys)
        existing_df = existing_df[~matched_mask]
        removed_count = matched_mask.sum()
        final_df = pd.concat([existing_df, update_df], ignore_index=True)
        updated_count = removed_count
        added_count = len(final_df) - (before - removed_count)

    for drop_col in ['_hardware_raw', 'name_title']:
        if drop_col in final_df.columns:
            final_df = final_df.drop(columns=[drop_col])

    _write_and_format_summary(main_excel_path, final_df, summary_sheet_name=summary_sheet_name)

    return {
        "success": True,
        "message": f"更新完成！更新 {updated_count} 条，新增 {added_count} 条",
        "updated_count": updated_count,
        "added_count": added_count,
        "total_count": len(final_df)
    }
