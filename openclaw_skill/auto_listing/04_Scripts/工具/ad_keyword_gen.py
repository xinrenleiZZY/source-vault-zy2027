# -*- coding: utf-8 -*-
"""
广告关键词生成器 — 阶段六
=========================================
来源规则: 05_Knowledge/ad-keyword-rules/
  - ad-keyword-table-fields.md   (10列字段定义)
  - ad-keyword-sorting.md        (第一排序:优先级, 第二排序:总分)
  - ad-keyword-color-rules.md    (角色颜色映射)
  - bidding-rules.md             (竞价倍数/匹配类型/优先级)
替代: stage6_ad_keywords.py

用法:
  from ad_keyword_gen import AdKeywordGenerator

  gen = AdKeywordGenerator(
      product_name='七彩扇花套装',
      operator='柳娟',
      asin='B01FS7W9MQ',
      category_avg_bid=0.85,
  )
  result = gen.generate(layered_data, scored_data, profile_data)
  # result = {'xlsx_bytes': ..., 'rows': [...], 'stats': {...}}
"""

import json
import io
from typing import List, Dict, Optional, Any


# ============================================================
# 规则表
# ============================================================

# 竞价倍数 × 类目均价
BID_MULTIPLIER = {
    '核心词': 1.2,
    '场景词': 1.0,
    '流量词': 0.8,
    '测试词': 0.5,
}

# 匹配类型
MATCH_TYPE_MAP = {
    '核心词': '精准',
    '场景词': '词组',
    '流量词': '广泛',
    '测试词': '广泛',
}

# 基础优先级
PRIORITY_MAP = {
    '核心词': 'High',
    '场景词': 'Medium',
    '流量词': 'Medium',
    '测试词': 'Low',
}

# 颜色映射（Excel 填充颜色十六进制）
COLOR_MAP = {
    '核心词': 'E2EFDA',   # 绿
    '场景词': 'DAEEF3',   # 蓝
    '流量词': 'FDE9D9',   # 橙
    '测试词': 'F2F2F2',   # 灰
}


class AdKeywordGenerator:
    """
    广告关键词生成器

    S6 阶段: 从分层/打分/画像数据生成广告关键词 Excel
    """

    def __init__(self,
                 product_name: str,
                 operator: str,
                 asin: str,
                 category_avg_bid: Optional[float] = None):
        """
        Args:
            product_name: 产品名称
            operator: 运营姓名
            asin: ASIN
            category_avg_bid: 类目均价竞价，None=自动从画像提取
        """
        self.product_name = product_name
        self.operator = operator
        self.asin = asin
        self.category_avg_bid = category_avg_bid or 0.85

    # ==========================================================
    # 从产品画像提取类目均价
    # ==========================================================

    @staticmethod
    def extract_avg_bid(profile: Optional[Dict] = None) -> float:
        """从产品画像中提取类目均价"""
        if not profile:
            return 0.85  # Home & Kitchen 默认值

        # 尝试从 high_intent_keywords 的 CPC 估算
        cpc_data = profile.get('search_insights', {}).get('high_intent_keywords', [])
        if isinstance(cpc_data, list):
            cpc_values = []
            for item in cpc_data:
                if isinstance(item, dict):
                    cpc = item.get('bid', 0) or item.get('cpc', 0)
                    if cpc > 0:
                        cpc_values.append(cpc)

            if cpc_values:
                return round(sum(cpc_values) / len(cpc_values), 2)

        # 尝试从 raw_data 中找
        raw = profile.get('_raw_data_ref', [])
        # 不再进一步尝试
        return 0.85

    # ==========================================================
    # 核心生成逻辑
    # ==========================================================

    def generate(self,
                 layered_data: Dict,
                 scored_data: Optional[Dict] = None,
                 profile: Optional[Dict] = None) -> Dict:
        """
        生成广告关键词数据

        Args:
            layered_data: 阶段五的分层数据 {layers: {core: [...], scenario: [...], traffic: [...], test: [...]}, ...}
            scored_data: 阶段四的打分数据 {scored_keywords: [...]}（可选，用于补充评分字段）
            profile: 产品画像（可选，用于提取竞价）

        Returns:
            {
                'rows': [{'keyword': str, 'match_type': str, 'bid': float, ...}, ...],
                'stats': {核心词: N, 场景词: N, ...},
                'filename': str,
            }
        """
        # 提取类目均价
        if profile:
            self.category_avg_bid = self.extract_avg_bid(profile)

        # 构建评分索引
        scored_map = {}
        if scored_data:
            for k in scored_data.get('scored_keywords', []):
                scored_map[k['keyword']] = k

        # 从分层数据提取
        all_layers = {
            '核心词': layered_data.get('layers', {}).get('core', []),
            '场景词': layered_data.get('layers', {}).get('scenario', []),
            '流量词': layered_data.get('layers', {}).get('traffic', []),
            '测试词': layered_data.get('layers', {}).get('test', []),
        }

        rows = []

        for role, keywords in all_layers.items():
            bid_mult = BID_MULTIPLIER.get(role, 1.0)
            match_type = MATCH_TYPE_MAP.get(role, '广泛')
            priority = PRIORITY_MAP.get(role, 'Low')

            for kw in keywords:
                keyword = kw['keyword']
                scored = scored_map.get(keyword, {})

                search_vol = kw.get('search_volume', scored.get('search_volume', 0))
                competition = kw.get('competition', scored.get('competition', 'N/A'))
                conversion = kw.get('conversion_score', scored.get('conversion_score', 3))
                source_tags = ', '.join(kw.get('source_tags', ['ASIN反查']))
                total_score = kw.get('total_score', scored.get('total_score', 0))

                # 建议竞价
                bid = round(self.category_avg_bid * bid_mult, 2)

                # 优先级微调
                final_priority = priority
                if role == '场景词' and total_score >= 15:
                    final_priority = 'High'
                elif role == '流量词' and total_score >= 12:
                    final_priority = 'High'

                rows.append({
                    'keyword': keyword,
                    'match_type': match_type,
                    'bid': bid,
                    'bid_formula': f'${self.category_avg_bid}(类目均价) x {bid_mult}({role}系数) = ${bid}',
                    'priority': final_priority,
                    'role': role,
                    'search_volume': search_vol,
                    'competition': str(competition),
                    'conversion': conversion,
                    'source_tags': source_tags,
                    'total_score': total_score,
                })

        # 排序：High→Medium→Low > 总分降序
        order = {'High': 0, 'Medium': 1, 'Low': 2}
        rows.sort(key=lambda r: (order.get(r['priority'], 9), -r['total_score']))

        # 统计
        stats = {}
        for role in ['核心词', '场景词', '流量词', '测试词']:
            count = sum(1 for r in rows if r['role'] == role)
            stats[role] = count

        filename = f'广告关键词-{self.asin}-{self.product_name}-{self.operator}.xlsx'

        return {
            'rows': rows,
            'stats': stats,
            'filename': filename,
            'total': len(rows),
            'category_avg_bid': self.category_avg_bid,
            'bid_range': f'${min(r["bid"] for r in rows):.2f} ~ ${max(r["bid"] for r in rows):.2f}',
        }

    # ==========================================================
    # Excel 输出
    # ==========================================================

    def to_xlsx(self, data: Dict, output_path: Optional[str] = None) -> bytes:
        """
        将广告关键词数据写入 Excel

        Args:
            data: generate() 返回的数据
            output_path: 输出路径，None=只返回 bytes

        Returns:
            Excel 文件的 bytes
        """
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        except ImportError:
            raise ImportError("需要 openpyxl: pip install openpyxl")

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
            bottom=Side(style='thin'),
        )

        # 10列表头
        headers = ['关键词', '匹配类型', '建议竞价($)', '竞价依据', '优先级',
                   '分层角色', '月搜索量', '竞争度', '转化性', '来源标签']
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            cell.border = thin_border

        # 数据样式
        data_font = Font(name='微软雅黑', size=10)
        data_align = Alignment(vertical='center', wrap_text=True)

        role_fills = {}
        for role, hex_color in COLOR_MAP.items():
            role_fills[role] = PatternFill(
                start_color=hex_color, end_color=hex_color, fill_type='solid'
            )

        for i, row in enumerate(data['rows'], 2):
            role_fill = role_fills.get(row['role'], PatternFill())

            values = [
                row['keyword'],
                row['match_type'],
                row['bid'],
                row['bid_formula'],
                row['priority'],
                row['role'],
                row['search_volume'] if row['search_volume'] > 0 else '',
                row['competition'],
                row['conversion'],
                row['source_tags'],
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

        if output_path:
            wb.save(output_path)
            print(f"  [S6] Excel 已保存: {output_path}")

        # 返回 bytes
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf.getvalue()


# ============================================================
# 命令行自测入口
# ============================================================

if __name__ == '__main__':
    print("=" * 60)
    print("ad_keyword_gen.py — 自测试")
    print("=" * 60)

    # 模拟分层数据
    layered = {
        'layers': {
            'core': [
                {'keyword': 'party decorations', 'total_score': 16, 'search_volume': 5000,
                 'relevance_score': 5, 'traffic_score': 5, 'competition_score': 1, 'conversion_score': 5,
                 'source_tags': ['ASIN反查']},
                {'keyword': 'birthday banner set', 'total_score': 16, 'search_volume': 3200,
                 'relevance_score': 5, 'traffic_score': 4, 'competition_score': 3, 'conversion_score': 4,
                 'source_tags': ['ASIN反查']},
            ],
            'scenario': [
                {'keyword': 'baby shower decorations', 'total_score': 14, 'search_volume': 1800,
                 'relevance_score': 3, 'traffic_score': 4, 'competition_score': 3, 'conversion_score': 4,
                 'source_tags': ['ASIN反查']},
                {'keyword': 'graduation decorations 2025', 'total_score': 12, 'search_volume': 2200,
                 'relevance_score': 3, 'traffic_score': 3, 'competition_score': 3, 'conversion_score': 3,
                 'source_tags': ['种子扩展']},
            ],
            'traffic': [
                {'keyword': 'craft kit', 'total_score': 9, 'search_volume': 9000,
                 'relevance_score': 1, 'traffic_score': 5, 'competition_score': 1, 'conversion_score': 2,
                 'source_tags': ['ASIN反查']},
            ],
            'test': [
                {'keyword': 'party favors for kids', 'total_score': 11, 'search_volume': 1600,
                 'relevance_score': 2, 'traffic_score': 3, 'competition_score': 3, 'conversion_score': 3,
                 'source_tags': ['ASIN反查']},
            ],
        },
        'statistics': {'core': {'count': 2}, 'scenario': {'count': 2}, 'traffic': {'count': 1}, 'test': {'count': 1}},
    }

    gen = AdKeywordGenerator(
        product_name='七彩扇花套装',
        operator='柳娟',
        asin='B01FS7W9MQ',
        category_avg_bid=0.85,
    )

    result = gen.generate(layered)
    print(f"\n[生成结果]")
    print(f"  文件名: {result['filename']}")
    print(f"  总行数: {result['total']}")
    print(f"  类目均价: ${result['category_avg_bid']}")
    print(f"  竞价范围: {result['bid_range']}")
    print(f"  统计: {result['stats']}")

    print(f"\n[关键词明细]")
    for i, row in enumerate(result['rows']):
        print(f"  {i+1}. [{row['role']}][{row['priority']}] {row['keyword']}")
        print(f"     匹配={row['match_type']} 竞价=${row['bid']} 搜索量={row['search_volume']} 总分={row['total_score']}")

    # 测试 Excel 输出
    print(f"\n[Excel 输出]")
    try:
        import openpyxl
        bytes_data = gen.to_xlsx(result)
        print(f"  [OK] Excel 生成成功 ({len(bytes_data)} bytes)")
    except ImportError:
        print(f"  ! openpyxl 未安装，跳过 Excel 测试")

    print("\n" + "=" * 60)
    print("自测试完成")
    print("=" * 60)
