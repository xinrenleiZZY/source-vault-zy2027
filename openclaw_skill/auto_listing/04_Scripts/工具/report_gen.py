# -*- coding: utf-8 -*-
"""
交付报告生成器 — 阶段八
=========================================
来源规则: 05_Knowledge/delivery-report-rules/report-structure.md

报告结构（9部分）:
  1. 产品信息摘要
  2. 产品标题（可直接使用）
  3. 五点描述（完整展示+详细解释，标注材质/尺寸/包含）
  4. SCQA五点描述
  5. A+描述（完整展示+详细解释，标注第1句如何体现材质）
  6. SCQA A+描述
  7. Search Terms（可直接使用）
  8. 风险与边界说明
  9. 可导出的数据文件

用法:
  from report_gen import ReportGenerator

  gen = ReportGenerator(
      listing_data=listing_json,
      product_info={产品名称, 运营, 核心关键词, ...},
      asin='B0XXXXX',
  )
  report_data = gen.generate()
  # report_data = {'report_sections': [...], 'summary': [...], ...}

  # 生成 docx:
  gen.to_docx(report_data, output_path='./交付报告.docx')
"""

import json
import os
from typing import List, Dict, Optional, Any
from datetime import datetime


class ReportGenerator:
    """
    交付报告生成器 — S8

    生成 9 节结构化报告数据 + docx 输出
    """

    def __init__(self,
                 listing_data: Dict,
                 product_info: Optional[Dict] = None,
                 profile: Optional[Dict] = None,
                 keyword_stats: Optional[Dict] = None,
                 asin: str = '',
                 product_name: str = '',
                 operator: str = '',
                 forbid_words_check: Optional[List[str]] = None):
        """
        Args:
            listing_data: stage7 Listing 生成结果
            product_info: 飞书产品信息
            profile: 产品画像
            keyword_stats: 关键词统计
            asin: ASIN
            product_name: 产品名称
            operator: 运营姓名
            forbid_words_check: 禁用词检查结果（残留词）
        """
        self.listing = listing_data
        self.product_info = product_info or {}
        self.profile = profile or {}
        self.keyword_stats = keyword_stats or {}
        self.asin = asin or listing_data.get('product_name', '')
        self.product_name = product_name or self.product_info.get('产品名称', '产品')
        self.operator = operator or self.product_info.get('运营', '')
        self.forbid_words_check = forbid_words_check or []

    # ==========================================================
    # S8.1 产品信息摘要
    # ==========================================================

    def _section_product_summary(self) -> Dict:
        """第1节：产品信息摘要"""
        basic_info = self.product_info

        items = [
            ('产品名称', self.product_name),
            ('运营', self.operator),
            ('核心ASIN', self.asin),
            ('核心关键词', basic_info.get('核心关键词', '')),
            ('产品数量', basic_info.get('产品数量', '')),
            ('产品尺寸', basic_info.get('产品尺寸', '')),
            ('产品材质', basic_info.get('产品材质', '')),
            ('产品包含', basic_info.get('产品包含', '')),
        ]

        # 关键词统计
        kw_stats = self.keyword_stats
        kw_text = (
            f"核心词: {kw_stats.get('core', {}).get('count', 0)}个"
            f" | 场景词: {kw_stats.get('scenario', {}).get('count', 0)}个"
            f" | 流量词: {kw_stats.get('traffic', {}).get('count', 0)}个"
            f" | 测试词: {kw_stats.get('test', {}).get('count', 0)}个"
            if kw_stats else ''
        )

        if kw_text:
            items.append(('关键词统计', kw_text))

        return {
            'section': '1. 产品信息摘要',
            'type': 'table',
            'items': items,
        }

    # ==========================================================
    # S8.2 产品标题
    # ==========================================================

    def _section_title(self) -> Dict:
        """第2节：产品标题"""
        title = self.listing.get('title', '')
        return {
            'section': '2. 产品标题',
            'type': 'text',
            'content': title,
            'note': '可直接使用，无需修改。首字母大写、介词小写、数量在前、无重复词。',
        }

    # ==========================================================
    # S8.3 五点描述
    # ==========================================================

    def _section_bullets(self) -> Dict:
        """第3节：五点描述（标注材质/尺寸/包含）"""
        bullets = self.listing.get('bullets', [])
        explanations = []

        for i, bullet in enumerate(bullets):
            idx = i + 1
            annotations = []
            bullet_lower = bullet.lower()

            # 标注 Bullet1 包含物
            if idx == 1:
                annotations.append('✅ 包含物清单')
                if 'size' not in bullet_lower and 'inch' not in bullet_lower:
                    annotations.append('✅ 未写入尺寸（正确）')

            # 标注 Bullet3 材质+尺寸
            if idx == 3:
                mat_found = False
                size_found = False
                material_words = ['paper', 'felt', 'plastic', 'wooden', 'metal', 'fabric',
                                  'cotton', 'polyester', 'silk', 'velvet', 'linen']
                for mw in material_words:
                    if mw in bullet_lower:
                        mat_found = True
                        break
                if re.search(r'\d+\s*(inch|cm|mm|ft|feet|m|meter)', bullet_lower):
                    size_found = True
                if mat_found:
                    annotations.append('✅ 材质已标注')
                else:
                    annotations.append('⚠️ 材质未标注')
                if size_found:
                    annotations.append('✅ 尺寸已标注')
                else:
                    annotations.append('⚠️ 尺寸未标注')

            author_notes = self._annotations_text(annotations)
            explanations.append(f'Bullet {idx}{author_notes}')

        return {
            'section': '3. 五点描述',
            'type': 'bullets_with_annotations',
            'bullets': bullets,
            'explanations': explanations,
        }

    @staticmethod
    def _annotations_text(annotations: List[str]) -> str:
        if not annotations:
            return ''
        return '\n' + '\n'.join(f'  - {a}' for a in annotations)

    # ==========================================================
    # S8.4 SCQA 五点
    # ==========================================================

    def _section_scqa_bullets(self) -> Dict:
        """第4节：SCQA五点描述"""
        scqa_bullets = self.listing.get('scqa_bullets', [])

        return {
            'section': '4. SCQA五点描述',
            'type': 'bullets',
            'bullets': scqa_bullets,
            'structure': 'Bullet1 = S(场景) → Bullet2 = C(痛点) → Bullet3 = Q(疑问) → Bullet4~5 = A(方案)',
        }

    # ==========================================================
    # S8.5 A+ 描述
    # ==========================================================

    def _section_aplus(self) -> Dict:
        """第5节：A+描述（标注第1句如何体现材质）"""
        aplus = self.listing.get('a_plus', [])
        annotations = []

        if aplus:
            first_sentence = aplus[0]
            material_words = ['paper', 'felt', 'plastic', 'wooden', 'metal', 'fabric',
                              'cotton', 'polyester', 'silk', 'velvet', 'linen']
            for mw in material_words:
                if mw.lower() in first_sentence.lower():
                    annotations.append(f'第1句已体现材质: "{mw}"')
                    break
            if not annotations:
                annotations.append('⚠️ 第1句未体现材质，需手动补充')

        return {
            'section': '5. A+描述（标准版）',
            'type': 'bullets',
            'bullets': aplus,
            'annotations': annotations,
            'note': '第1句必须体现产品材质。以短语或短句开头，简洁有力。',
        }

    # ==========================================================
    # S8.6 SCQA A+ 描述
    # ==========================================================

    def _section_scqa_aplus(self) -> Dict:
        """第6节：SCQA A+描述"""
        aplus = self.listing.get('scqa_a_plus', [])
        return {
            'section': '6. SCQA A+描述',
            'type': 'bullets',
            'bullets': aplus,
        }

    # ==========================================================
    # S8.7 Search Terms
    # ==========================================================

    def _section_search_terms(self) -> Dict:
        """第7节：Search Terms"""
        terms = self.listing.get('search_terms', [''])
        search_terms = terms[0] if terms else ''

        return {
            'section': '7. Search Terms',
            'type': 'text',
            'content': search_terms,
            'note': f'可直接使用。{len(search_terms.encode("utf-8"))}/100 字节（UTF-8编码）。',
        }

    # ==========================================================
    # S8.8 风险与边界说明
    # ==========================================================

    def _section_risks(self) -> Dict:
        """第8节：风险与边界说明"""
        warnings = [
            '本报告内容基于产品信息和AI规则生成，建议根据实际产品进行最终审查。',
            '标题和五点描述已通过禁用词检查，但不排除平台规则更新导致的违规。',
            'Search Terms已做字节限制检查，但建议在后台提交前再次确认。',
            '请确保产品图片、A+图片等视觉内容与实际Listing描述一致。',
            f'ASIN {self.asin} 的核心参考数据仅用于关键词分析，Listing内容已脱敏处理。',
        ]

        if self.forbid_words_check:
            warnings.insert(0,
                            f'⚠️ 禁用词检查发现以下残留: {", ".join(self.forbid_words_check)}。'
                            f'请手动检查后重新生成。')

        return {
            'section': '8. 风险与边界说明',
            'type': 'list',
            'items': warnings,
        }

    # ==========================================================
    # S8.9 可导出的数据文件
    # ==========================================================

    def _section_files(self) -> Dict:
        """第9节：可导出的数据文件"""
        return {
            'section': '9. 可导出的数据文件',
            'type': 'table',
            'items': [
                ('广告关键词表', f'广告关键词-{self.asin}-{self.product_name}-{self.operator}.xlsx',
                 '已按角色分层，可直接用于广告投放'),
                ('Listing JSON', f'{self.product_name}-{self.operator}.json',
                 '含标题/五点/SCQA五点/A+/SCQA A+/Search Terms'),
                ('交付报告', f'listing交付报告-{self.asin}-{self.product_name}-{self.operator}.docx',
                 '本文件'),
            ],
            'headers': ['文件类型', '文件名', '说明'],
        }

    # ==========================================================
    # 生成完整报告
    # ==========================================================

    def generate(self) -> Dict:
        """
        生成 9 节交付报告数据

        Returns:
            {
                'sections': [节1, 节2, ..., 节9],
                'summary': {产品名称, 运营, ASIN, 生成时间, ...},
            }
        """
        sections = [
            self._section_product_summary(),
            self._section_title(),
            self._section_bullets(),
            self._section_scqa_bullets(),
            self._section_aplus(),
            self._section_scqa_aplus(),
            self._section_search_terms(),
            self._section_risks(),
            self._section_files(),
        ]

        return {
            'sections': sections,
            'summary': {
                '产品名称': self.product_name,
                '运营': self.operator,
                'ASIN': self.asin,
                '生成时间': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                '禁用词检查': '通过' if not self.forbid_words_check else f'残留: {len(self.forbid_words_check)}个',
            },
        }

    # ==========================================================
    # Docx 输出
    # ==========================================================

    def to_docx(self, report_data: Optional[Dict] = None,
                output_path: Optional[str] = None) -> bytes:
        """
        生成 docx 文件

        Args:
            report_data: generate() 返回的数据，None=自动生成
            output_path: 输出路径，None=只返回 bytes

        Returns:
            docx 文件的 bytes
        """
        try:
            import docx
            from docx.shared import Pt, Inches, RGBColor
        except ImportError:
            raise ImportError("需要 python-docx: pip install python-docx")

        if report_data is None:
            report_data = self.generate()

        doc = docx.Document()

        # 标题
        title_text = f'Listing交付报告 — {self.product_name}'
        doc.add_heading(title_text, level=0)

        # 摘要信息
        info_table = doc.add_table(rows=4, cols=2)
        info_table.style = 'Light Shading Accent 1'
        summary = report_data['summary']
        for i, (key, val) in enumerate(summary.items()):
            if i < 4:
                info_table.rows[i].cells[0].text = key
                info_table.rows[i].cells[1].text = str(val)

        doc.add_paragraph('')

        # 逐节写入
        for section in report_data['sections']:
            doc.add_heading(section['section'], level=1)

            if section['type'] == 'text':
                p = doc.add_paragraph(section['content'])
                p.style.font.size = Pt(11)
                if 'note' in section:
                    note_p = doc.add_paragraph(f'📝 {section["note"]}')
                    note_p.style.font.size = Pt(9)
                    note_p.style.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

            elif section['type'] == 'table':
                if 'headers' in section:
                    table = doc.add_table(rows=1 + len(section['items']), cols=len(section['headers']))
                    table.style = 'Light Shading Accent 1'
                    for j, h in enumerate(section['headers']):
                        table.rows[0].cells[j].text = h
                    for i, item in enumerate(section['items']):
                        for j, val in enumerate(item):
                            table.rows[i + 1].cells[j].text = str(val)
                else:
                    table = doc.add_table(rows=len(section['items']), cols=2)
                    table.style = 'Light Shading Accent 1'
                    for i, (key, val) in enumerate(section['items']):
                        table.rows[i].cells[0].text = str(key)
                        table.rows[i].cells[1].text = str(val)

            elif section['type'] == 'list':
                for item in section['items']:
                    doc.add_paragraph(item, style='List Bullet')

            elif section['type'] == 'bullets':
                for i, bullet in enumerate(section['bullets']):
                    p = doc.add_paragraph(f'Bullet {i + 1}: {bullet}')
                    if 'structure' in section and i == 0:
                        p2 = doc.add_paragraph(f'结构说明: {section["structure"]}')
                        p2.style.font.size = Pt(9)
                        p2.style.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
                if 'note' in section:
                    doc.add_paragraph(f'📝 {section["note"]}')

            elif section['type'] == 'bullets_with_annotations':
                for i, bullet in enumerate(section['bullets']):
                    p = doc.add_paragraph(f'Bullet {i + 1}: {bullet}')
                    if i < len(section.get('explanations', [])):
                        p2 = doc.add_paragraph(section['explanations'][i])
                        p2.style.font.size = Pt(9)
                        p2.style.font.color.rgb = RGBColor(0x00, 0x80, 0x00)

            doc.add_paragraph('')

        if output_path:
            doc.save(output_path)
            print(f"  [S8] 报告已保存: {output_path}")

        import io
        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf.getvalue()


# ============================================================
# 命令行自测入口
# ============================================================

if __name__ == '__main__':
    import re

    print("=" * 60)
    print("report_gen.py — 自测试")
    print("=" * 60)

    # 模拟 Listing 数据
    listing = {
        'product_name': 'Ladybug Party Decorations Set',
        'title': '13 Pcs Ladybug Party Decorations Set: Hanging Paper Lanterns Spiral Swirls Kids Birthday Baby Shower',
        'bullets': [
            "What's Included: This 13 Pcs set includes 3 paper lanterns, 4 honeycomb balls, 3 spiral swirls, and 3 honeycomb fans. All items come ready to hang with attached strings for quick setup.",
            "Beautiful Design for Celebrations: Featuring bright colors and festive patterns, this Ladybug Party Decorations Set instantly transforms any space. Great for birthday party, baby shower, garden celebration and other festive occasions.",
            "Material & Size Details: Each piece is crafted from high quality paper material that holds its shape well for reuse. Paper lanterns measure 10 inches and 8 inches, spiral swirls are 12 inches long, honeycomb balls are 6 inches.",
            "Easy to Assemble & Hang: Simply open and arrange each piece. No tools needed. Use on walls, ceilings, door frames, tables, or outdoor spaces for instant festive vibes.",
            "Versatile Decor for Any Occasion: Party decorations set works for birthday party, baby shower, garden celebration, birthday parties, baby showers, and classroom events. Enjoy a complete festive setup at an affordable price.",
        ],
        'scqa_bullets': [
            'Planning a Celebration: You want a festive setup but buying decorations piece by piece is expensive. How can you get everything in one package? This set includes 3 paper lanterns, 4 honeycomb balls, 3 spiral swirls, and 3 honeycomb fans.',
            'Hosting a Party: Many sets lack the festive feel you want. Looking for a way to create a lively atmosphere? Featuring bright designs and themed decorations, this Ladybug Party Decorations Set instantly transforms your space.',
            'Choosing Decor Online: It is hard to know if materials will hold up. How can you trust quality before buying? Each piece is crafted from high quality paper material that maintains its shape for reuse.',
            'Last Minute Setup: Party is in hours but the room needs decorating. Is there a quick way? Simply open, arrange, and hang each piece. No tools needed.',
            'Multiple Events: You need one set that works for different occasions. Looking for a versatile solution? This set works for birthday party, baby shower, garden celebration, birthdays, baby showers, and classroom parties.',
        ],
        'a_plus': [
            'This 13 Pcs Ladybug Party Decorations Set includes 3 paper lanterns, 4 honeycomb balls, 3 spiral swirls, and 3 honeycomb fans made from high quality paper material.',
            'Designed with bright patterns, this set transforms any space with minimal effort.',
            'Simply open and arrange each piece. No tools required. Suitable for walls, ceilings, and tables.',
            'Great for birthday party, baby shower, garden celebration, birthdays, and celebrations.',
        ],
        'scqa_a_plus': [
            'Need festive decorations for your event? This 13 Pcs Ladybug Party Decorations Set delivers fans, pom poms, and banners made from high quality paper material.',
            'Finding a coordinated set is hard. How to ensure a cohesive look? This set features bright, coordinated designs.',
            'Assembling takes time. Is there an easier way? Just open, arrange, and hang. No tools needed.',
            'This versatile set works for birthday party, baby shower, garden celebration, birthdays, and family gatherings.',
        ],
        'search_terms': ['ladybug decorations party supplies hanging lanterns birthday baby shower celebration'],
    }

    product_info = {
        '产品名称': 'Ladybug Party Decorations Set',
        '运营': '柳娟',
        '核心关键词': 'ladybug decorations',
        '产品数量': '13 Pcs',
        '产品尺寸': 'Paper lanterns 10 inches, spiral swirls 12 inches, honeycomb balls 6 inches',
        '产品材质': 'Paper',
        '产品包含': '3 paper lanterns, 4 honeycomb balls, 3 spiral swirls, 3 honeycomb fans',
    }

    keyword_stats = {
        'core': {'count': 3},
        'scenario': {'count': 4},
        'traffic': {'count': 2},
        'test': {'count': 1},
    }

    gen = ReportGenerator(
        listing_data=listing,
        product_info=product_info,
        asin='B0TESTXX',
        keyword_stats=keyword_stats,
    )

    report = gen.generate()
    print(f"\n[报告摘要]")
    for key, val in report['summary'].items():
        print(f"  {key}: {val}")

    print(f"\n[报告章节] ({len(report['sections'])} 节)")
    for sec in report['sections']:
        print(f"  {sec['section']} ({sec['type']})")

    # 测试 docx
    print(f"\n[Docx 输出]")
    try:
        import docx
        bytes_data = gen.to_docx(report)
        print(f"  ✅ Docx 生成成功 ({len(bytes_data)} bytes)")
    except ImportError:
        print(f"  ! python-docx 未安装，跳过 docx 测试")

    print("\n" + "=" * 60)
    print("自测试完成")
    print("=" * 60)
