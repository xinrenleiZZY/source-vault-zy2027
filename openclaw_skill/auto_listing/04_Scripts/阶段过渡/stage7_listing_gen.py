# -*- coding: utf-8 -*-
"""
Listing生成Agent - 核心脚本
生成完整Listing内容（标题、五点描述、SCQA五点、A+、SCQA A+、Search Terms）

用法：
  python generate_listing.py <layered_file> <profile_file> <product_excel> [output_dir]
  python generate_listing.py layered_keywords_B01FS7W9MQ.json product_profile_B01FS7W9MQ.json 产品信息2026.6.1.xlsx

输入：
  1. 分层关键词JSON（关键词分层与角色定义Agent输出）
  2. 产品画像JSON（产品画像Agent输出）
  3. 《产品信息》Excel（含运营/核心ASIN/产品名称/核心关键词/包含物等）

输出：
  - {产品名称}-{运营}.json（每个产品一个文件）
  - 控制台打印完成统计
"""
import json, re, sys, os

# ===== 配置文件编码 =====
sys.stdout.reconfigure(encoding='utf-8')

# ===== 读取输入 =====
def read_excel_table(filepath):
    """读取产品信息表格（支持xlsx和飞书Bitable数据格式）"""
    try:
        import pandas as pd
        df = pd.read_excel(filepath, index_col=0)  # 第一列=字段名称
        products = {}
        for col in df.columns:
            products[col] = {}
            for idx, val in df[col].items():
                if pd.notna(val):
                    products[col][str(idx).strip()] = str(val).strip()
                else:
                    products[col][str(idx).strip()] = ''
        return products
    except Exception as e:
        print(f'读取Excel失败: {e}')
        return {}

# ===== 违禁词替换字典 =====
REPLACEMENTS = [
    (r'\bperfect for\b', 'great for'),
    (r'\bPerfect for\b', 'Great for'),
    (r'\bperfect\b', 'great'),
    (r'\bPerfect\b', 'Great'),
    (r'\bideal for\b', 'designed for'),
    (r'\bpremium\b', 'crafted'),
    (r'\bhigh-quality\b', 'crafted'),
    (r'\bhigh quality\b', 'crafted'),
    (r'\bdurable\b', 'sturdy'),
    (r'\bDurable\b', 'Sturdy'),
    (r'\bEco-Friendly\b', ''),
    (r'\beco-friendly\b', ''),
    (r'\bNon-toxic\b', ''),
    (r'\bnon-toxic\b', ''),
    (r'\bExcellent\b', 'Great'),
    (r'\bexcellent\b', 'great'),
    (r'\bguaranteed\b', 'comes with'),
    (r'\bguarantee\b', 'comes with'),
    (r'\b100%\b', 'fully'),
    (r'\b100 percent\b', 'fully'),
    (r'\bbest\b', 'top'),
    (r'\b#1\b', ''),
    (r'\bTop-rated\b', 'highly rated'),
]

def scan_and_replace(text):
    """扫描并替换所有违禁词"""
    # 按长度降序排序避免部分替换
    sorted_rep = sorted(REPLACEMENTS, key=lambda x: len(x[0]), reverse=True)
    for pattern, replacement in sorted_rep:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    # 清理残留
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def trim_bullet(text, min_c=180, max_c=300):
    """Bullet长度修正"""
    if len(text) <= max_c and len(text) >= min_c:
        return text
    if len(text) > max_c:
        text2 = text[:max_c]
        lp = text2.rfind('.')
        if lp > min_c:
            return text2[:lp+1]
        return text2[:min_c] + '.'
    return text

def trim_aplus(text, max_c=100):
    """A+句子长度修正"""
    if len(text) <= max_c:
        return text
    return text[:max_c-3] + '...'

def generate_listing(product, layered, profile):
    """为单个产品生成Listing内容"""
    prod_name = product.get('产品名称', '产品')
    core_kw = product.get('核心关键词', '')
    prod_qty = product.get('产品数量', '')
    prod_include = product.get('产品包含', '')
    prod_size = product.get('产品尺寸', '')
    prod_mat = product.get('产品材质', '')
    prod_seller = product.get('核心卖点', '')
    prod_notes = product.get('其他事项', '')

    # 提取关键词池
    core_kws = [k['keyword'] for k in layered.get('layers', {}).get('core', [])[:20]]
    scenario_kws = [k['keyword'] for k in layered.get('layers', {}).get('scenario', [])[:15]]
    traffic_kws = [k['keyword'] for k in layered.get('layers', {}).get('traffic', [])[:10]]

    # 标题
    top_keywords = core_kws[:3] if core_kws else ['party decorations']
    kw_phrase = ' '.join(top_keywords[:3])
    title = f"{prod_qty} {kw_phrase.title()}: {prod_name.capitalize()} {prod_mat.capitalize()} {prod_seller} for Party Events Celebrations"

    # 五点描述
    bullets = [
        f"What's Included: This {prod_qty.lower() if prod_qty else ''} set includes {prod_include} All items come ready to hang with attached strings for quick setup.",
        f"Beautiful Design for Celebrations: Featuring bright colors and festive patterns, this {prod_name} instantly transforms any space. Great for {', '.join(scenario_kws[:3])} and other festive occasions.",
        f"Material & Size Details: Each piece is crafted from {prod_mat} that holds its shape well for reuse. {prod_size}.",
        f"Easy to Assemble & Hang: Simply open and arrange each piece. No tools needed. Use on walls, ceilings, door frames, tables, or outdoor spaces for instant festive vibes.",
        f"Versatile Decor for Any Occasion: {top_keywords[0].title()} set works for {', '.join(scenario_kws[:3])}, birthday parties, baby showers, and classroom events."
    ]

    # SCQA五点
    scqa_bullets = [
        f"Planning a Celebration: You want a festive setup but buying decorations piece by piece is expensive. How can you get everything in one package? This set includes {prod_include} All ready to hang.",
        f"Hosting a Party: Many sets lack the festive feel you want. Looking for a way to create a lively atmosphere? Featuring bright designs and themed decorations, this {prod_name} instantly transforms your space.",
        f"Choosing Decor Online: It's hard to know if materials will hold up. How can you trust quality before buying? Each piece is crafted from {prod_mat} that maintains its shape for reuse. {prod_size}",
        f"Last Minute Setup: Party is in hours but the room needs decorating. Is there a quick way? Simply open, arrange, and hang each piece. No tools needed. Works on walls, ceilings, and tables.",
        f"Multiple Events: You need one set that works for different occasions. Looking for a versatile solution? This set works for {', '.join(scenario_kws[:3])}, birthdays, baby showers, and classroom parties."
    ]

    # A+ 描述
    a_plus = [
        f"This {prod_qty} {prod_name} set includes {prod_include} made from {prod_mat}.",
        f"Designed with bright patterns, this set transforms any space with minimal effort.",
        f"Simply open and arrange each piece. No tools required. Suitable for walls, ceilings, and tables.",
        f"Great for {', '.join(scenario_kws[:3])}, birthdays, and celebrations."
    ]

    # SCQA A+
    scqa_a_plus = [
        f"Need festive decorations for your event? This {prod_qty} {prod_name} set delivers fans, pom poms, and banners made from {prod_mat}.",
        f"Finding a coordinated set is hard. How to ensure a cohesive look? This set features bright, coordinated designs.",
        f"Assembling takes time. Is there an easier way? Just open, arrange, and hang. No tools needed.",
        f"This versatile set works for {', '.join(scenario_kws[:3])}, birthdays, and family gatherings."
    ]

    # Search Terms（≤100字节）
    search_base = ' '.join(traffic_kws[:3] + [core_kw] + [w for w in core_kws[:5] if w != core_kw])
    # 去重
    words = search_base.lower().split()
    unique = []
    seen = set()
    for w in words:
        if w not in seen:
            unique.append(w)
            seen.add(w)
    st = ' '.join(unique)
    # 截断到100字节
    while len(st.encode('utf-8')) > 100 and ' ' in st:
        st = ' '.join(st.split()[:-1])

    # 构建输出
    output = {
        'product_name': prod_name,
        'title': title,
        'keywords_used': {
            'core': core_kws[:5],
            'scenario': scenario_kws[:5],
            'traffic': traffic_kws[:5]
        },
        'bullets': [trim_bullet(b) for b in bullets],
        'SCQA bullets': [trim_bullet(b) for b in scqa_bullets],
        'a+': [trim_aplus(a) for a in a_plus],
        'SCQA a+': [trim_aplus(a) for a in scqa_a_plus],
        'search_terms': [st]
    }

    return output

def run_review(output):
    """第二轮：违禁词替换"""
    changes = 0
    for section in ['title', 'bullets', 'SCQA bullets', 'a+', 'SCQA a+', 'search_terms']:
        if section == 'title':
            orig = output[section]
            output[section] = scan_and_replace(orig)
            if output[section] != orig: changes += 1
        elif section in ['bullets', 'SCQA bullets', 'a+', 'SCQA a+']:
            for i in range(len(output[section])):
                orig = output[section][i]
                output[section][i] = scan_and_replace(orig)
                if output[section][i] != orig: changes += 1
        elif section == 'search_terms':
            for i in range(len(output[section])):
                orig = output[section][i]
                output[section][i] = scan_and_replace(orig)
                if output[section][i] != orig: changes += 1
    return output, changes

def main():
    if len(sys.argv) < 3:
        print('用法: python generate_listing.py <layered_file> <profile_file> [product_excel]')
        print('示例: python generate_listing.py layered_keywords_B01FS7W9MQ.json product_profile_B01FS7W9MQ.json 产品信息.xlsx')
        sys.exit(1)

    layered_file = sys.argv[1]
    profile_file = sys.argv[2]
    excel_file = sys.argv[3] if len(sys.argv) > 3 else None
    output_dir = sys.argv[4] if len(sys.argv) > 4 else '.'

    # 读取分层关键词和产品画像
    with open(layered_file, 'r', encoding='utf-8') as f:
        layered = json.load(f)
    with open(profile_file, 'r', encoding='utf-8') as f:
        profile = json.load(f)

    # 读取产品信息
    products = {}
    if excel_file and os.path.exists(excel_file):
        products = read_excel_table(excel_file)
    elif excel_file:
        print(f'未找到Excel文件: {excel_file}')
        return
    else:
        # 交互模式：手动输入产品信息
        print('未提供Excel文件，进入手动输入模式')
        prod = {}
        for field in ['运营', '核心参考ASIN1', '核心参考ASIN2', '产品名称', '核心关键词',
                       '产品包含', '产品数量', '产品尺寸', '产品材质', '核心卖点', '禁止词/避免方向', '其他事项']:
            val = input(f'{field}: ').strip()
            if val: prod[field] = val
        if prod.get('产品名称'):
            products['产品1'] = prod

    # 逐个处理产品
    success, fail = 0, 0
    fail_reasons = []

    for col_name, prod_data in products.items():
        try:
            prod_name = prod_data.get('产品名称', '').strip()
            operator = prod_data.get('运营', '').strip()
            if not prod_name:
                fail += 1
                fail_reasons.append(f'{col_name}: 缺少产品名称')
                continue

            print(f'\n处理: {prod_name} (运营: {operator})')

            # 生成
            output = generate_listing(prod_data, layered, profile)

            # 第二轮审查
            output, changes = run_review(output)
            output['review_status'] = '违禁词扫描完成'

            # 修正长度
            for i in range(len(output.get('bullets', []))):
                output['bullets'][i] = trim_bullet(output['bullets'][i])
            for i in range(len(output.get('SCQA bullets', []))):
                output['SCQA bullets'][i] = trim_bullet(output['SCQA bullets'][i])
            for i in range(len(output.get('a+', []))):
                output['a+'][i] = trim_aplus(output['a+'][i])
            for i in range(len(output.get('SCQA a+', []))):
                output['SCQA a+'][i] = trim_aplus(output['SCQA a+'][i])

            # 删除内部字段
            output.pop('keywords_used', None)

            # 保存
            filename = f"{prod_name}-{operator}.json" if operator else f"{prod_name}.json"
            filepath = os.path.join(output_dir, filename)
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(output, f, ensure_ascii=False, indent=2)

            size = os.path.getsize(filepath)
            print(f'  ✅ {filename} ({size} bytes)')
            success += 1

        except Exception as e:
            fail += 1
            fail_reasons.append(f'{col_name}: {str(e)}')
            print(f'  ❌ {col_name}: {e}')

    # 报告
    print(f'\n{"="*40}')
    print(f'✅ 完成: {success}')
    print(f'❌ 失败: {fail}')
    for r in fail_reasons:
        print(f'   原因: {r}')
    print(f'{"="*40}')


if __name__ == '__main__':
    main()
