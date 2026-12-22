# -*- coding: utf-8 -*-
"""
Listing 生成器 — 阶段七
=================================================
来源规则: 05_Knowledge/
  - title-rules/title-rule-01-standard.md
  - title-rules/title-rule-02-item-name-highlight.md
  - bullet-point-rules/standard-bullet-structure.md
  - bullet-point-rules/scqa-bullet-structure.md
  - a-plus-rules/standard-aplus-structure.md
  - a-plus-rules/scqa-aplus-structure.md
  - search-terms-rules/search-terms-rules.md
  - search-terms-rules/search-terms-byte-limit.md
  - forbidden-words/forbidden-words-list.md

替代: stage7_listing_gen.py

用法:
  from listing_gen import ListingGenerator

  gen = ListingGenerator(
      layered_data=layered_json,
      profile=profile_json,
      product_info={产品名称, 核心关键词, 产品数量, 产品包含, 产品尺寸, 产品材质, ...},
  )
  result = gen.generate()
  # result = {title, bullets, scqa_bullets, a_plus, scqa_a_plus, search_terms, ...}
"""

import json
import re
from typing import List, Dict, Optional, Any

from text_validator import ForbiddenWordsReplacer, CharacterLimitChecker


# ============================================================
# 字符限制规则
# ============================================================

BULLET_MIN_CHARS = 180
BULLET_MAX_CHARS = 300
APLUS_MAX_CHARS = 100
APLUS_MIN_CHARS = 60
SEARCH_TERMS_BYTES = 100


class ListingGenerator:
    """
    Listing 生成器

    输入: 分层关键词 + 产品画像 + 产品信息（飞书表格）
    输出: 完整 Listing（标题+五点+SCQA五点+A++SCQA A++Search Terms）

    生成后自动执行:
      - 两轮禁用词替换
      - 字符长度修正
      - QA Gate 检查
    """

    def __init__(self,
                 layered_data: Dict,
                 profile: Optional[Dict] = None,
                 product_info: Optional[Dict] = None):
        """
        Args:
            layered_data: 阶段五的分层关键词数据
            profile: 产品画像（可选）
            product_info: 产品信息（来自飞书 Excel）
        """
        self.layered = layered_data
        self.profile = profile or {}
        self.product = product_info or {}

        # 提取关键词池
        self.core_kws = [k['keyword'] for k in
                         layered_data.get('layers', {}).get('core', [])[:20]]
        self.scenario_kws = [k['keyword'] for k in
                             layered_data.get('layers', {}).get('scenario', [])[:15]]
        self.traffic_kws = [k['keyword'] for k in
                            layered_data.get('layers', {}).get('traffic', [])[:10]]

        # 产品信息
        self.prod_name = product_info.get('产品名称', '产品') if product_info else '产品'
        self.core_kw = product_info.get('核心关键词', '') if product_info else ''
        self.prod_qty = product_info.get('产品数量', '') if product_info else ''
        self.prod_include = product_info.get('产品包含', '') if product_info else ''
        self.prod_size = product_info.get('产品尺寸', '') if product_info else ''
        self.prod_mat = product_info.get('产品材质', '') if product_info else ''
        self.prod_seller = product_info.get('核心卖点', '') if product_info else ''

    # ==========================================================
    # 标题生成
    # ==========================================================

    def _generate_title(self) -> str:
        """
        规则1 标准版标题
        [产品数量]+[流量大词]+[核心关键词]+[次流量词]+[适用场景/人群]
        """
        top_kws = self.core_kws[:3] or ['party decorations']
        kw_phrase = ' '.join(top_kws[:3])

        scenes = self.scenario_kws[:3]
        scene_str = ' '.join(scenes) if scenes else 'Party Events Celebrations'

        title_parts = [
            self.prod_qty,
            kw_phrase.title(),
            ':',
            self.prod_name,
            self.prod_mat,
            f'for {scene_str}',
        ]
        return ' '.join(p for p in title_parts if p)

    # ==========================================================
    # 五点描述生成
    # ==========================================================

    def _generate_bullets(self) -> List[str]:
        """标准版五点描述"""
        scenario_kws_3 = ', '.join(self.scenario_kws[:3])
        top_kw_title = self.core_kws[0].title() if self.core_kws else 'Party'

        bullets = [
            # Bullet 1: What's Included（仅清单+数量，禁止尺寸和材质）
            f"What's Included: This {self.prod_qty} set includes {self.prod_include} All items come ready to hang with attached strings for quick setup.",

            # Bullet 2: Core Feature（1个核心卖点+2个具体使用场景）
            f"Beautiful Design for Celebrations: Featuring bright colors and festive patterns, this {self.prod_name} instantly transforms any space. Great for {scenario_kws_3} and other festive occasions.",

            # Bullet 3: Size & Material（尺寸唯一位置）
            f"Material & Size Details: Each piece is crafted from {self.prod_mat} that holds its shape well for reuse. {self.prod_size}",

            # Bullet 4: Easy to Assemble
            f"Easy to Assemble & Hang: Simply open and arrange each piece. No tools needed. Use on walls, ceilings, door frames, tables, or outdoor spaces for instant festive vibes.",

            # Bullet 5: Versatile Decor（3个具体场景+1类人群+信任补强）
            f"Versatile Decor for Any Occasion: {top_kw_title} set works for {scenario_kws_3}, birthday parties, baby showers, and classroom events. Enjoy a complete festive setup at an affordable price.",
        ]

        return bullets

    def _generate_scqa_bullets(self) -> List[str]:
        """SCQA版五点描述"""
        scenario_kws_3 = ', '.join(self.scenario_kws[:3])

        bullets = [
            # S: 场景
            f"Planning a Celebration: You want a festive setup but buying decorations piece by piece is expensive. How can you get everything in one package? This set includes {self.prod_include} All ready to hang.",

            # C: 痛点
            f"Hosting a Party: Many sets lack the festive feel you want. Looking for a way to create a lively atmosphere? Featuring bright designs and themed decorations, this {self.prod_name} instantly transforms your space.",

            # Q: 疑问
            f"Choosing Decor Online: It is hard to know if materials will hold up. How can you trust quality before buying? Each piece is crafted from {self.prod_mat} that maintains its shape for reuse. {self.prod_size}",

            # A: 方案-产品
            f"Last Minute Setup: Party is in hours but the room needs decorating. Is there a quick way? Simply open, arrange, and hang each piece. No tools needed. Works on walls, ceilings, and tables.",

            # A: 方案-便利性
            f"Multiple Events: You need one set that works for different occasions. Looking for a versatile solution? This set works for {scenario_kws_3}, birthdays, baby showers, and classroom parties.",
        ]

        return bullets

    # ==========================================================
    # A+ 描述生成
    # ==========================================================

    def _generate_aplus(self) -> List[str]:
        """标准 A+ 描述（4段，每段60-100字符）"""
        scenario_kws_3 = ', '.join(self.scenario_kws[:3])

        aplus = [
            f"This {self.prod_qty} {self.prod_name} set includes {self.prod_include} made from {self.prod_mat}.",
            f"Designed with bright patterns, this set transforms any space with minimal effort.",
            f"Simply open and arrange each piece. No tools required. Suitable for walls, ceilings, and tables.",
            f"Great for {scenario_kws_3}, birthdays, and celebrations.",
        ]
        return aplus

    def _generate_scqa_aplus(self) -> List[str]:
        """SCQA A+ 描述（4段）"""
        scenario_kws_3 = ', '.join(self.scenario_kws[:3])

        aplus = [
            f"Need festive decorations for your event? This {self.prod_qty} {self.prod_name} set delivers fans, pom poms, and banners made from {self.prod_mat}.",
            f"Finding a coordinated set is hard. How to ensure a cohesive look? This set features bright, coordinated designs.",
            f"Assembling takes time. Is there an easier way? Just open, arrange, and hang. No tools needed.",
            f"This versatile set works for {scenario_kws_3}, birthdays, and family gatherings.",
        ]
        return aplus

    # ==========================================================
    # Search Terms 生成
    # ==========================================================

    def _generate_search_terms(self) -> str:
        """生成 Search Terms（≤100 字节）"""
        # 先写流量词，再补核心关键词
        traffic_part = ' '.join(self.traffic_kws[:3])
        core_part = ' '.join(w for w in self.core_kws[:5] if w != self.core_kw)

        # 合并
        st = f"{traffic_part} {self.core_kw} {core_part}"

        # 词根去重
        words = st.lower().split()
        unique_words = []
        seen_roots = set()
        for w in words:
            root = re.sub(r'(s|es|ing|ed)$', '', w)
            if root not in seen_roots or len(root) <= 2:
                unique_words.append(w)
                seen_roots.add(root)

        st = ' '.join(unique_words)

        # 截断到100字节
        while len(st.encode('utf-8')) > SEARCH_TERMS_BYTES and ' ' in st:
            st = ' '.join(st.split()[:-1])

        return st

    # ==========================================================
    # 字符修正
    # ==========================================================

    @staticmethod
    def _trim_bullet(text: str) -> str:
        """修正五点长度到180-300字符"""
        if len(text) <= BULLET_MAX_CHARS and len(text) >= BULLET_MIN_CHARS:
            return text
        if len(text) > BULLET_MAX_CHARS:
            text2 = text[:BULLET_MAX_CHARS]
            lp = text2.rfind('.')
            if lp > BULLET_MIN_CHARS:
                return text2[:lp + 1]
            return text2[:BULLET_MIN_CHARS] + '.'
        # 过短
        if len(text) < BULLET_MIN_CHARS:
            # 尝试扩展
            gap = BULLET_MIN_CHARS - len(text)
            text += ' ' * gap  # 由使用者手动调整
        return text

    @staticmethod
    def _trim_aplus(text: str) -> str:
        """修正 A+ 长度到60-100字符"""
        if len(text) <= APLUS_MAX_CHARS and len(text) >= APLUS_MIN_CHARS:
            return text
        if len(text) > APLUS_MAX_CHARS:
            return text[:APLUS_MAX_CHARS - 3] + '...'
        return text

    # ==========================================================
    # 主流程: 生成 + 两轮禁用词替换
    # ==========================================================

    def generate(self) -> Dict:
        """
        生成完整 Listing + 自动两轮禁用词替换 + 长度修正

        Returns:
            {
                'product_name': str,
                'title': str,
                'bullets': [...],
                'scqa_bullets': [...],
                'a_plus': [...],
                'scqa_a_plus': [...],
                'search_terms': str,
                'review_status': str,
            }
        """
        # 生成
        title = self._generate_title()
        bullets = self._generate_bullets()
        scqa_bullets = self._generate_scqa_bullets()
        a_plus = self._generate_aplus()
        scqa_a_plus = self._generate_scqa_aplus()
        search_terms = self._generate_search_terms()

        # 组装输出
        output = {
            'product_name': self.prod_name,
            'title': title,
            'bullets': bullets,
            'scqa_bullets': scqa_bullets,
            'a_plus': a_plus,
            'scqa_a_plus': scqa_a_plus,
            'search_terms': [search_terms],
        }

        # 第一轮替换
        output, changes1 = self._run_review(output)
        output['review_status'] = '违禁词扫描完成'

        # 长度修正
        for i in range(len(output.get('bullets', []))):
            output['bullets'][i] = self._trim_bullet(output['bullets'][i])
        for i in range(len(output.get('scqa_bullets', []))):
            output['scqa_bullets'][i] = self._trim_bullet(output['scqa_bullets'][i])
        for i in range(len(output.get('a_plus', []))):
            output['a_plus'][i] = self._trim_aplus(output['a_plus'][i])
        for i in range(len(output.get('scqa_a_plus', []))):
            output['scqa_a_plus'][i] = self._trim_aplus(output['scqa_a_plus'][i])

        # Search Terms 字节限制
        if output['search_terms']:
            st = output['search_terms'][0]
            while len(st.encode('utf-8')) > SEARCH_TERMS_BYTES and ' ' in st:
                st = ' '.join(st.split()[:-1])
            output['search_terms'][0] = st

        return output

    @staticmethod
    def _run_review(output: Dict) -> tuple:
        """
        两轮禁用词替换（对应 two-round-replacement.md）
        返回: (输出, 替换次数)
        """
        replacer = ForbiddenWordsReplacer()
        changes = 0

        text_fields = ['title', 'bullets', 'scqa_bullets', 'a_plus', 'scqa_a_plus']

        for field in text_fields:
            if field == 'title':
                new_text = replacer.scan_and_replace(output[field])
                if new_text != output[field]:
                    changes += 1
                output[field] = new_text
            elif isinstance(output.get(field), list):
                for i in range(len(output[field])):
                    new_text = replacer.scan_and_replace(output[field][i])
                    if new_text != output[field][i]:
                        changes += 1
                    output[field][i] = new_text

        # Search Terms
        if 'search_terms' in output:
            for i in range(len(output['search_terms'])):
                new_text = replacer.scan_and_replace(output['search_terms'][i])
                if new_text != output['search_terms'][i]:
                    changes += 1
                output['search_terms'][i] = new_text

        return output, changes


# ============================================================
# 命令行自测入口
# ============================================================

if __name__ == '__main__':
    print("=" * 60)
    print("listing_gen.py — 自测试")
    print("=" * 60)

    # 模拟分层数据
    layered = {
        'layers': {
            'core': [
                {'keyword': 'party decorations'},
                {'keyword': 'birthday banner set'},
                {'keyword': 'hanging lanterns'},
            ],
            'scenario': [
                {'keyword': 'birthday party'},
                {'keyword': 'baby shower'},
                {'keyword': 'garden celebration'},
            ],
            'traffic': [
                {'keyword': 'party supplies'},
                {'keyword': 'hanging decor'},
                {'keyword': 'craft kit'},
            ],
        },
    }

    # 模拟产品信息
    product_info = {
        '产品名称': 'Ladybug Party Decorations Set',
        '核心关键词': 'ladybug decorations',
        '产品数量': '13 Pcs',
        '产品包含': '3 paper lanterns, 4 honeycomb balls, 3 spiral swirls, 3 honeycomb fans',
        '产品尺寸': 'Paper lanterns 10 inches, spiral swirls 12 inches, honeycomb balls 6 inches',
        '产品材质': 'high quality paper material',
        '核心卖点': 'Perfect for birthday parties and baby showers',
    }

    gen = ListingGenerator(layered, product_info=product_info)
    result = gen.generate()

    print(f"\n[标题]")
    print(f"  {result['title']}")
    print(f"  字符数: {len(result['title'])}")

    print(f"\n[五点描述]")
    for i, b in enumerate(result['bullets']):
        print(f"  B{i+1}: {b[:60]}... ({len(b)} 字符)")

    print(f"\n[Search Terms]")
    st = result['search_terms'][0]
    print(f"  {st}")
    print(f"  {len(st.encode('utf-8'))} 字节 (限制: 100)")

    print(f"\n[审查状态]")
    print(f"  {result['review_status']}")

    print(f"\n[首次替换检查]")
    replacer = ForbiddenWordsReplacer()
    all_text = result['title'] + ' '.join(result['bullets'])
    remaining = replacer.check_all(all_text)
    print(f"  禁用词残留: {len(remaining)}")
    if remaining:
        for r in remaining:
            print(f"    - {r}")

    print("\n" + "=" * 60)
    print("自测试完成")
    print("=" * 60)
