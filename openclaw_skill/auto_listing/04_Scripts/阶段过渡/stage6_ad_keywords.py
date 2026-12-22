# -*- coding: utf-8 -*-
"""广告投放关键词Agent - 生成关键词Excel表"""
import json, re, openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

# ===== 读取输入数据 =====
with open('layered_keywords_B01FS7W9MQ.json', 'r', encoding='utf-8') as f:
    layered = json.load(f)

with open('scored_keywords_B01FS7W9MQ.json', 'r', encoding='utf-8') as f:
    scored_raw = json.load(f)

with open('product_profile_B01FS7W9MQ.json', 'r', encoding='utf-8') as f:
    profile = json.load(f)

# ===== 提取产品信息 =====
product_name = '七彩扇花套装'
operator = '柳娟'
asin = 'B01FS7W9MQ'

# ===== 构建关键词数据索引 =====
scored_map = {}  # keyword -> scored data
for k in scored_raw.get('scored_keywords', []):
    scored_map[k['keyword']] = k

# ===== 获取类目均价 =====
# 从产品画像中提取类目建议竞价
category_avg_bid = 0.85  # Home & Kitchen 类目典型均价

# 检查产品画像是否有竞价信息
profile_cpc = profile.get('search_insights', {}).get('high_intent_keywords', [])
if profile_cpc:
    cpc_values = [k.get('cpc', 0) for k in profile_cpc if k.get('cpc', 0) > 0]
    if cpc_values:
        category_avg_bid = round(sum(cpc_values) / len(cpc_values), 2)
        print(f'从产品画像获取CPC均值: ${category_avg_bid}')

print(f'使用类目均价: ${category_avg_bid}')
print(f'产品: {product_name} / 运营: {operator}')

# ===== 竞价规则 =====
BID_MULTIPLIER = {
    '核心词': 1.2,
    '场景词': 1.0,
    '流量词': 0.8,
    '测试词': 0.5
}

# ===== 优先级规则 =====
PRIORITY_MAP = {
    '核心词': 'High',
    '场景词': 'Medium',
    '流量词': 'Medium',
    '测试词': 'Low'
}

# ===== 匹配类型分配 =====
MATCH_TYPE_MAP = {
    '核心词': '精准',
    '场景词': '词组',
    '流量词': '广泛',
    '测试词': '广泛'
}

# ===== 从分层数据提取所有关键词 =====
rows = []
all_layers = {
    '核心词': layered.get('layers', {}).get('core', []),
    '场景词': layered.get('layers', {}).get('scenario', []),
    '流量词': layered.get('layers', {}).get('traffic', []),
    '测试词': layered.get('layers', {}).get('test', [])
}

total_count = 0
for role, keywords in all_layers.items():
    for kw in keywords:
        keyword = kw['keyword']
        scored = scored_map.get(keyword, {})

        search_vol = scored.get('search_volume', 0)
        competition = scored.get('competition', 'N/A')
        conversion = scored.get('conversion_score', 3)
        source_tags = ', '.join(kw.get('source_tags', ['ASIN反查']))
        total_score = kw.get('total_score', scored.get('total_score', 0))

        # 建议竞价
        bid = round(category_avg_bid * BID_MULTIPLIER[role], 2)
        bid_formula = f'${category_avg_bid}(类目均价) x {BID_MULTIPLIER[role]}({role}系数) = ${bid}'

        # 优先级（核心词High，其他按评分微调）
        priority = PRIORITY_MAP[role]
        if role == '场景词' and total_score >= 15:
            priority = 'High'
        elif role == '流量词' and total_score >= 12:
            priority = 'High'

        # 匹配类型
        match_type = MATCH_TYPE_MAP[role]

        rows.append({
            'keyword': keyword,
            'match_type': match_type,
            'bid': bid,
            'bid_formula': bid_formula,
            'priority': priority,
            'role': role,
            'search_volume': search_vol,
            'competition': competition,
            'conversion': conversion,
            'source_tags': source_tags,
            'total_score': total_score
        })
        total_count += 1

print(f'总关键词数: {total_count}')
print(f'  核心词: {len(all_layers["核心词"])}')
print(f'  场景词: {len(all_layers["场景词"])}')
print(f'  流量词: {len(all_layers["流量词"])}')
print(f'  测试词: {len(all_layers["测试词"])}')

# ===== 按优先级排序 =====
order = {'High': 0, 'Medium': 1, 'Low': 2}
rows.sort(key=lambda r: (order.get(r['priority'], 9), -r['total_score']))

# ===== 创建Excel =====
wb = openpyxl.Workbook()
ws = wb.active
ws.title = '广告关键词'

# 表头样式
header_font = Font(name='微软雅黑', bold=True, color='FFFFFF', size=11)
header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
header_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
thin_border = Border(
    left=Side(style='thin'),
    right=Side(style='thin'),
    top=Side(style='thin'),
    bottom=Side(style='thin')
)

# 表头
headers = ['关键词', '匹配类型', '建议竞价($)', '竞价依据', '优先级', '分层角色',
           '月搜索量', '竞争度', '转化性', '来源标签']
for col, h in enumerate(headers, 1):
    cell = ws.cell(row=1, column=col, value=h)
    cell.font = header_font
    cell.fill = header_fill
    cell.alignment = header_align
    cell.border = thin_border

# 数据行样式
data_font = Font(name='微软雅黑', size=10)
data_align = Alignment(vertical='center', wrap_text=True)

# 角色颜色
role_fills = {
    '核心词': PatternFill(start_color='E2EFDA', end_color='E2EFDA', fill_type='solid'),  # 绿
    '场景词': PatternFill(start_color='DAEEF3', end_color='DAEEF3', fill_type='solid'),  # 蓝
    '流量词': PatternFill(start_color='FDE9D9', end_color='FDE9D9', fill_type='solid'),  # 橙
    '测试词': PatternFill(start_color='F2F2F2', end_color='F2F2F2', fill_type='solid'),  # 灰
}

# 写入数据
for i, row in enumerate(rows, 2):
    role_fill = role_fills.get(row['role'], PatternFill())
    
    values = [
        row['keyword'],
        row['match_type'],
        row['bid'],
        row['bid_formula'],
        row['priority'],
        row['role'],
        row['search_volume'] if row['search_volume'] > 0 else '',
        str(row['competition']),
        row['conversion'],
        row['source_tags']
    ]
    
    for col, val in enumerate(values, 1):
        cell = ws.cell(row=i, column=col, value=val)
        cell.font = data_font
        cell.alignment = data_align
        cell.border = thin_border
        cell.fill = role_fill

# 列宽
col_widths = [45, 10, 12, 35, 10, 10, 12, 10, 10, 20]
for i, w in enumerate(col_widths, 1):
    ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

# 冻结首行
ws.freeze_panes = 'A2'

# ===== 保存 =====
filename = f'广告关键词-{asin}-{product_name}-{operator}.xlsx'
wb.save(filename)
print(f'\n文件已保存: {filename}')

# ===== 统计 =====
print(f'\n=== 统计 ===')
for role in ['核心词', '场景词', '流量词', '测试词']:
    role_rows = [r for r in rows if r['role'] == role]
    print(f'{role}: {len(role_rows)}个')

# 竞价范围
bids = [r['bid'] for r in rows]
print(f'\n竞价范围: ${min(bids):.2f} ~ ${max(bids):.2f}')

# 优先级分布
for p in ['High', 'Medium', 'Low']:
    count = len([r for r in rows if r['priority'] == p])
    print(f'{p}优先级: {count}个')

print(f'\n总行数: {len(rows)}')
