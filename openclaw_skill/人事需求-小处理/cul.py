import pandas as pd
import re
from openpyxl import load_workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill

def parse_hardware_info(hardware_str):
    """从主机信息文本中提取处理器、主板、内存、核显、独显、显示器、磁盘（支持多个）"""
    if not isinstance(hardware_str, str):
        return {key: '' for key in ['cpu', 'motherboard', 'memory', 'igpu', 'dgpu', 'monitor', 'disks']}
    
    # 初始化返回数据
    data = {
        'cpu': '',
        'motherboard': '',
        'memory': '',
        'igpu': '',  # 核显
        'dgpu': '',  # 独显
        'monitor': '',
        'disks': []  # 磁盘列表，支持多个
    }
    
    # 按行分割
    lines = hardware_str.strip().split('\n')
    
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        
        # 匹配中文冒号或英文冒号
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
            # 当前行没有冒号，可能是上一行的续行
            i += 1
            continue
        
        # 如果值部分为空，可能是多行值（如磁盘）
        if not value and i + 1 < len(lines):
            # 收集后续行直到遇到下一个带冒号的行
            multi_line_values = []
            j = i + 1
            while j < len(lines):
                next_line = lines[j].strip()
                # 检查是否包含冒号（表示新的字段开始）
                if '：' in next_line or ':' in next_line:
                    break
                if next_line:
                    multi_line_values.append(next_line)
                j += 1
            
            if multi_line_values:
                value = '\n'.join(multi_line_values)
            i = j - 1
        
        # 根据关键词提取对应字段
        if '处理器' in key:
            data['cpu'] = value
        elif '主板' in key:
            data['motherboard'] = value
        elif '内存' in key:
            data['memory'] = value
        elif '显卡' in key:
            # 区分核显和独显
            gpu_value = value
            # 判断是否为核显（Intel HD/UHD/Iris 或 AMD Radeon Graphics 等集成显卡）
            igpu_keywords = ['Intel HD', 'Intel UHD', 'Intel Iris', 'AMD Radeon Graphics', 'Integrated', '核显', '集成显卡']
            dgpu_keywords = ['NVIDIA', 'GeForce', 'AMD Radeon RX', 'RTX', 'GTX', '独显', '独立显卡']
            
            is_igpu = any(keyword in gpu_value for keyword in igpu_keywords)
            is_dgpu = any(keyword in gpu_value for keyword in dgpu_keywords)
            
            # 也检查显卡名称中的常见核显标识
            if 'Intel' in gpu_value and ('HD' in gpu_value or 'UHD' in gpu_value or 'Iris' in gpu_value):
                is_igpu = True
            # 如果有多个显卡（用换行或逗号分隔）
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
                    # 无法判断时默认放到独显
                    data['dgpu'] = gpu_value
            
            print(f"    提取到显卡 - 核显: {data['igpu'][:50] if data['igpu'] else '无'}, 独显: {data['dgpu'][:50] if data['dgpu'] else '无'}")
        elif '显示器' in key:
            data['monitor'] = value
        elif '磁盘' in key:
            # 磁盘可能有多个，按换行分割
            disk_lines = value.split('\n')
            disk_lines = [d.strip() for d in disk_lines if d.strip()]
            data['disks'] = disk_lines
        
        i += 1
    
    return data

def parse_name_and_title(name_title_str):
    """从 '职位-姓名' 或 '职位+姓名' 格式中解析职务和姓名"""
    if not isinstance(name_title_str, str):
        return '', ''
    
    # 支持 - 或 + 分隔符
    if '-' in name_title_str:
        parts = name_title_str.split('-', 1)
    elif '+' in name_title_str:
        parts = name_title_str.split('+', 1)
    else:
        return '', name_title_str
    
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    return '', name_title_str

def _write_and_format_summary(excel_path, summary_df, summary_sheet_name='总表', sort_by_serial=True):
    """将内部格式的DataFrame展开磁盘列、排序、写入总表并美化格式"""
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
        'serial_num': '序号',
        'name': '姓名',
        'department': '部门',
        'title': '职务',
        'os': '操作系统',
        'cpu': '处理器',
        'motherboard': '主板',
        'memory': '内存',
        'igpu': '核显',
        'dgpu': '独显',
        'monitor': '显示器',
        'remark': '备注'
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
            col_letter = chr(ord('M') + i)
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
    """
    读取Excel中除总表外的所有工作表，合并数据到总表
    """
    # 读取所有工作表
    xl = pd.ExcelFile(excel_path)
    sheet_names = xl.sheet_names
    
    # 过滤掉总表和"备用机"工作表
    # sheets_to_merge = [name for name in sheet_names if name != summary_sheet_name 
    # and name != '备用机' and name != '格式规范' and name != '汇总' and name != '采购部' and name != '没有人用的主机'
    # and name != '仓库部' and name != 'Jit运营部' and name != 'IT信息技术部门' and name != '空的主机'
    # and name != '人事部' and name != '开发部' and name != '运营部' and name != 'temu运营部']
    sheets_to_merge = [name for name in sheet_names if name != summary_sheet_name and name != '格式规范' and name != '汇总']
    if not sheets_to_merge:
        print("没有找到除总表外的其他工作表")
        return
    
    all_rows = []
    
    for dept_name in sheets_to_merge:
        print(f"\n正在处理部门: {dept_name}")
        
        # 跳过第1行，使用第2行作为列名，从第3行开始读取数据
        df = pd.read_excel(excel_path, sheet_name=dept_name, header=0, skiprows=1)
        
        # 跳过空表
        if df.empty:
            print(f"  工作表 {dept_name} 无数据，跳过")
            continue
        
        # 检查列名并取前5列
        if len(df.columns) >= 5:
            df = df.iloc[:, :5]
            df.columns = ['serial_num', 'department', 'name_title', 'hardware_info', 'remark']
        else:
            print(f"  工作表 {dept_name} 列数不足5列，跳过")
            continue
        
        # 逐行处理
        for idx, row in df.iterrows():
            serial_num = row['serial_num']
            department = row['department'] if not pd.isna(row['department']) else ''
            name_title = row['name_title']
            hardware_info = row['hardware_info']
            remark = row['remark'] if not pd.isna(row['remark']) else ''
            
            # 跳过空行或主机信息为空的行
            if pd.isna(serial_num) or pd.isna(name_title):
                continue
            if pd.isna(hardware_info) or str(hardware_info).strip() == '':
                continue
            
            # 解析职务和姓名
            title, name = parse_name_and_title(str(name_title))
            
            # 解析硬件信息
            hardware = parse_hardware_info(str(hardware_info))
            
            all_rows.append({
                'serial_num': serial_num,
                'name': name,
                'department': department,
                'title': title,
                'os': 'win11/win10 X64',
                'cpu': hardware['cpu'],
                'motherboard': hardware['motherboard'],
                'memory': hardware['memory'],
                'igpu': hardware['igpu'],   # 核显
                'dgpu': hardware['dgpu'],   # 独显
                'monitor': hardware['monitor'],
                'disks': hardware['disks'],  # 磁盘列表
                'remark': remark
            })
    
    if not all_rows:
        print("没有提取到任何有效数据")
        return
    
    # 创建总表DataFrame
    summary_df = pd.DataFrame(all_rows)
    
    # 展开磁盘列、排序、写入
    _write_and_format_summary(excel_path, summary_df, summary_sheet_name=summary_sheet_name)
    
    print(f"合并完成！共处理 {len(sheets_to_merge)} 个部门，生成 {len(all_rows)} 条记录")
    print(f"总表已更新: {excel_path} -> 工作表 '{summary_sheet_name}'")
    print(f"最大磁盘数量: {summary_df['disks'].apply(len).max() if len(summary_df) > 0 else 0}")


_CHINESE_TO_ENGLISH = {
    '序号': 'serial_num', '姓名': 'name', '部门': 'department', '职务': 'title',
    '操作系统': 'os', '处理器': 'cpu', '主板': 'motherboard', '内存': 'memory',
    '核显': 'igpu', '独显': 'dgpu', '显示器': 'monitor', '备注': 'remark',
}

def _parse_update_rows(excel_path, sheet_name='主机详情更新表'):
    """从指定工作表中解析更新数据，返回内部格式的dict列表"""
    if sheet_name not in pd.ExcelFile(excel_path).sheet_names:
        print(f"工作簿中不存在工作表 '{sheet_name}'")
        return []

    df = pd.read_excel(excel_path, sheet_name=sheet_name, header=0)
    if df.empty:
        print(f"工作表 '{sheet_name}' 无数据")
        return []

    if len(df.columns) >= 5:
        df = df.iloc[:, :5]
        df.columns = ['serial_num', 'department', 'name_title', 'hardware_info', 'remark']
    else:
        print(f"工作表 '{sheet_name}' 列数不足5列")
        return []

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
            'serial_num': serial_num,
            'name': name,
            'name_title': str(name_title).strip(),
            'department': department,
            'title': title,
            'os': 'win11/win10 X64',
            'cpu': hardware['cpu'],
            'motherboard': hardware['motherboard'],
            'memory': hardware['memory'],
            'igpu': hardware['igpu'],
            'dgpu': hardware['dgpu'],
            'monitor': hardware['monitor'],
            'disks': hardware['disks'],
            'remark': remark,
            '_hardware_raw': str(hardware_info),
        })
    return rows


def _read_existing_summary(excel_path, summary_sheet_name='总表'):
    """读取已有的总表，转换为内部格式（含disks列表、name_title）"""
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
    df['disks'] = df.apply(lambda r: [str(r[c]).strip() for c in disk_cols if pd.notna(r[c]) and str(r[c]).strip()], axis=1)
    df = df.drop(columns=disk_cols, errors='ignore')

    needed = {'serial_num', 'name', 'department', 'title', 'os', 'cpu', 'motherboard',
              'memory', 'igpu', 'dgpu', 'monitor', 'remark', 'disks'}
    for col in needed:
        if col not in df.columns:
            df[col] = ''

    df['name_title'] = df.apply(lambda r: (str(r['title']) + '-' + str(r['name'])).strip('-'), axis=1)
    return df


def update_summary_from_update_sheet(main_excel_path, update_sheet_name='主机详情更新表', summary_sheet_name='总表'):
    """
    从主文件中的指定工作表读取更新数据，按`职位+姓名`匹配更新总表。
    匹配上的行用更新表数据整行覆盖；未匹配上的行则追加。
    """
    update_rows = _parse_update_rows(main_excel_path, sheet_name=update_sheet_name)
    if not update_rows:
        print(f"工作表 '{update_sheet_name}' 无有效数据，跳过")
        return

    update_df = pd.DataFrame(update_rows)
    update_keys = set(update_df['name_title'].str.strip())

    try:
        existing_df = _read_existing_summary(main_excel_path, summary_sheet_name)
    except Exception:
        print("总表不存在或无法读取，将直接使用更新表数据创建总表")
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
    print(f"\n更新完成！共更新 {updated_count} 条，新增 {added_count} 条")
    print(f"总表已更新: {main_excel_path} -> 工作表 '{summary_sheet_name}'")


if __name__ == '__main__':
    excel_file_path = '公司电脑主机详情2026.04.09更新.xlsx'
    
    print("请选择运行模式：")
    print("  1 - 合并模式（从各部门工作表合并到总表）")
    print("  2 - 更新模式（从'主机详情更新表'工作表按职位+姓名覆盖总表）")
    mode = input("请输入数字 (1 或 2，默认 1): ").strip()
    
    if mode == '2':
        update_sheet = input("请输入更新数据所在的工作表名（默认: 主机详情更新表）: ").strip()
        if not update_sheet:
            update_sheet = '主机详情更新表'
        try:
            update_summary_from_update_sheet(excel_file_path, update_sheet_name=update_sheet)
        except Exception as e:
            print(f"发生错误: {e}")
    else:
        try:
            merge_department_sheets_to_summary(excel_file_path)
        except FileNotFoundError:
            print(f"错误：找不到文件 {excel_file_path}")
            print("请修改脚本中的 excel_file_path 变量为正确的文件路径")
        except Exception as e:
            print(f"发生错误: {e}")