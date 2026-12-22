# -*- coding: utf-8 -*-
"""
文本校验工具模块 — 整合所有 Listing 文本规则
================================================
来源规则文档: 05_Knowledge/
  - forbidden-words/forbidden-words-list.md
  - forbidden-words/two-round-replacement.md
  - title-rules/title-rule-01-standard.md
  - title-rules/title-rule-02-item-name-highlight.md
  - title-rules/title-prohibitions.md
  - title-rules/title-element-order.md
  - bullet-point-rules/standard-bullet-structure.md
  - bullet-point-rules/scqa-bullet-structure.md
  - bullet-point-rules/bullet1-whats-included.md
  - bullet-point-rules/bullet3-size-material.md
  - character-limits/all-character-limits.md
  - search-terms-rules/search-terms-rules.md
  - search-terms-rules/search-terms-byte-limit.md

用法:
  from text_validator import ForbiddenWordsReplacer, TitleValidator, BulletValidator, CharacterLimitChecker, SearchTermsValidator

  # 禁用词替换
  replacer = ForbiddenWordsReplacer()
  clean_text = replacer.scan_and_replace(raw_text)
  remaining = replacer.check_all(clean_text)  # QA gate

  # 标题校验
  tv = TitleValidator()
  errors = tv.validate_standard_title(title)      # 规则1
  errors = tv.validate_split_title(item_name, item_highlight)  # 规则2

  # 五点校验
  bv = BulletValidator()
  errors = bv.validate_standard_bullets(bullets)  # 标准版
  errors = bv.validate_scqa_bullets(bullets)      # SCQA版

  # 字符限制
  clc = CharacterLimitChecker()
  errors = clc.check_all(title=..., bullets=..., search_terms=..., aplus_descriptions=...)

  # Search Terms
  stv = SearchTermsValidator()
  errors = stv.validate(search_terms, core_keywords=[])
"""

import re
from typing import List, Tuple, Dict, Optional

# ============================================================
# 1. 禁用词替换器
# ============================================================

# ---- 五点描述 + A+ 专属替换 ----
BULLET_APLUS_REPLACEMENTS: List[Tuple[str, str]] = [
    # 带上下文的优先（长匹配在前）
    ("perfect for", "great for"),
    ("Perfect for", "Great for"),
    ("perfect", "great"),
    ("Perfect", "Great"),
    ("ideal for", "designed for"),
    ("Ideal for", "Designed for"),
    ("durable", "sturdy"),
    ("Durable", "Sturdy"),
    ("high-quality", "crafted"),
    ("high quality", "crafted"),
    ("premium", "crafted"),
    ("Premium", "Crafted"),
    # 直接删除型
    ("Eco-Friendly", ""),
    ("eco-friendly", ""),
    ("Non-toxic", ""),
    ("non-toxic", ""),
    ("high-density", ""),
    ("UV-resistant", ""),
    ("weather-resistant", ""),
    ("unique", ""),
    ("Unique", ""),
    ("excellent", "great"),
    ("Excellent", "Great"),
    ("guaranteed", "comes with"),
    ("guarantee", "comes with"),
    ("100%", "fully"),
    ("100 percent", "fully"),
    ("best", "top"),
    ("#1", ""),
    ("Top-rated", "highly rated"),
    ("top-rated", "highly rated"),
    ("well-made", "crafted"),
    ("high-grade", "crafted"),
    ("superior to", "better than"),  # 比较性的也保留但弱化
]

# ---- 品牌/IP 侵权词（直接标记，不替换） ----
INFRINGEMENT_WORDS: List[str] = [
    "Disney", "Marvel", "Pokémon", "Pokemon", "Harry Potter",
    "Barbie", "Lego", "Mermaid", "Unicorn", "Grinch",
    "Elf on the Shelf", "Montessori",
]

# ---- 医疗健康禁用词（直接标记） ----
MEDICAL_WORDS: List[str] = [
    "Cure", "Heal", "Medical", "Medicine", "Therapeutic", "Pain relief",
    "cure", "heal", "medical", "medicine", "therapeutic", "pain relief",
]


class ForbiddenWordsReplacer:
    """禁用词替换器 — 对应 two-round-replacement.md + forbidden-words-list.md"""

    def __init__(self, custom_replacements: Optional[List[Tuple[str, str]]] = None):
        """
        Args:
            custom_replacements: 额外的替换规则 [(pattern, replacement), ...]
        """
        self.replacements = list(BULLET_APLUS_REPLACEMENTS)
        if custom_replacements:
            self.replacements.extend(custom_replacements)
        # 按长度降序排序，避免短词先替换导致长词失效
        self.replacements.sort(key=lambda x: len(x[0]), reverse=True)

    def scan_and_replace(self, text: str) -> str:
        """扫描并替换所有禁用词（两轮替换机制）"""
        for pattern, replacement in self.replacements:
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        # 清理多余空格和末尾残留
        text = re.sub(r'\s{2,}', ' ', text)
        text = re.sub(r'\s+,', ',', text)
        text = text.strip()
        return text

    def check_all(self, text: str) -> List[str]:
        """
        QA Gate — 检查文本中是否还有禁用词残留
        Returns: 残留禁用词列表（空列表 = 通过）
        """
        remaining = []
        for pattern, replacement in self.replacements:
            if replacement == "":
                # 直接删除型 — 检查是否还有该词
                matches = re.findall(pattern, text, flags=re.IGNORECASE)
                remaining.extend(matches)
        return list(set(r.strip().lower() for r in remaining if r.strip()))

    def check_infringement(self, text: str) -> List[str]:
        """检查品牌/IP/医疗侵权词"""
        found = []
        for word in INFRINGEMENT_WORDS + MEDICAL_WORDS:
            if re.search(r'\b' + re.escape(word) + r'\b', text, re.IGNORECASE):
                found.append(word)
        return found


# ============================================================
# 2. 标题校验器
# ============================================================

# 禁止符号
FORBIDDEN_SYMBOLS = re.compile(r'[&!$?_{}^¬¦]')

# 介词列表（标题中必须小写）
PREPOSITIONS = {'for', 'of', 'in', 'with', 'and', 'the', 'a', 'an'}

# 尺寸模式（检测标题中是否有尺寸信息）
SIZE_PATTERNS = [
    re.compile(r'\d+["\']'),           # 10", 8'
    re.compile(r'\d+\s*inch'),          # 10 inch
    re.compile(r'\d+\s*cm'),            # 30 cm
    re.compile(r'\d+\s*inches'),        # 10 inches
    re.compile(r'\d+\.?\d*\s*["\']'),   # 10.5"
    re.compile(r'\b\d+x\d+\b'),         # 10x8
    re.compile(r'\d+\s*ft'),            # 3 ft
    re.compile(r'\d+\s*feet'),          # 3 feet
    re.compile(r'\d+\s*mm'),            # 100 mm
    re.compile(r'\d+\s*meter'),         # 1 meter
]


class TitleValidator:
    """标题校验器 — 对应 title-rule-01, title-rule-02, title-prohibitions, title-element-order"""

    # ---- 公共检查方法 ----

    @staticmethod
    def check_forbidden_symbols(title: str) -> List[str]:
        """检查禁止符号"""
        found = FORBIDDEN_SYMBOLS.findall(title)
        return list(set(found))

    @staticmethod
    def check_duplicate_words(title: str) -> List[str]:
        """检查重复单词（标题中同一单词只能出现1次）"""
        words = re.findall(r'\b[a-zA-Z]+\b', title.lower())
        seen = set()
        duplicates = []
        for w in words:
            if w in seen:
                duplicates.append(w)
            seen.add(w)
        return duplicates

    @staticmethod
    def check_preposition_case(title: str) -> List[str]:
        """检查介词是否小写"""
        errors = []
        words_in_title = title.split()
        for word in words_in_title:
            # 去除尾部标点
            clean_word = word.strip(',.')
            if clean_word.lower() in PREPOSITIONS and clean_word != clean_word.lower():
                errors.append(clean_word)
        return errors

    @staticmethod
    def check_size_info(title: str) -> List[str]:
        """检查标题中是否有尺寸信息"""
        found = []
        for pattern in SIZE_PATTERNS:
            matches = pattern.findall(title)
            found.extend(matches)
        return found

    @staticmethod
    def check_quantity_position(title: str) -> Optional[str]:
        """检查产品数量是否在最前面（如 35 Pcs）"""
        quantity_pattern = re.compile(r'^(\d+)\s*(Pcs|PCS|pcs|Pieces|pieces|Pack|pack)\b')
        if not quantity_pattern.match(title.strip()):
            return "标题必须以 [数字] Pcs/Pieces 开头"
        return None

    @staticmethod
    def check_all_caps(title: str) -> List[str]:
        """检查是否全部首字母大写（介词除外）"""
        errors = []
        words_in_title = title.split()
        for word in words_in_title:
            clean_word = word.strip(',.')
            if clean_word.lower() in PREPOSITIONS:
                continue
            if clean_word and clean_word[0].isalpha() and not clean_word[0].isupper():
                errors.append(clean_word)
        return errors

    @staticmethod
    def check_colon_separator(title: str) -> Optional[str]:
        """检查是否用冒号分隔主副标题"""
        if ':' not in title:
            return "标准版标题必须使用冒号(:)分隔主标题和副标题"
        return None

    # ---- 规则1：标准版标题校验 ----

    def validate_standard_title(self, title: str) -> List[str]:
        """
        校验标准版标题（规则1）
        Returns: 错误列表（空列表 = 通过）
        """
        errors = []

        # 字符限制 200
        if len(title) > 200:
            errors.append(f"标准版标题超过200字符限制（当前{len(title)}）")

        # 禁止符号
        sym = self.check_forbidden_symbols(title)
        if sym:
            errors.append(f"包含禁止符号: {', '.join(sym)}")

        # 冒号分隔
        colon_err = self.check_colon_separator(title)
        if colon_err:
            errors.append(colon_err)

        # 重复单词
        dup = self.check_duplicate_words(title)
        if dup:
            errors.append(f"重复单词: {', '.join(dup)}")

        # 介词大写
        precap = self.check_preposition_case(title)
        if precap:
            errors.append(f"介词必须小写: {', '.join(precap)}")

        # 尺寸信息
        size = self.check_size_info(title)
        if size:
            errors.append(f"标题不应包含尺寸信息: {', '.join(size)}")

        # 产品数量在开头
        quant_err = self.check_quantity_position(title)
        if quant_err:
            errors.append(quant_err)

        return errors

    # ---- 规则2：分体版标题校验 ----

    @staticmethod
    def validate_item_name(item_name: str) -> List[str]:
        """
        校验 Item Name（规则2）
        Item Name 规则:
          - ≤75 字符
          - 流量大词+核心关键词融合成5个单词（数量不计入）
          - 全部首字母大写
          - 介词小写
        """
        errors = []

        # 字符限制 75
        if len(item_name) > 75:
            errors.append(f"Item Name 超过75字符限制（当前{len(item_name)}）")

        # 禁止符号
        sym = TitleValidator.check_forbidden_symbols(item_name)
        if sym:
            errors.append(f"Item Name 包含禁止符号: {', '.join(sym)}")

        # 介词大写
        precap = TitleValidator.check_preposition_case(item_name)
        if precap:
            errors.append(f"Item Name 介词必须小写: {', '.join(precap)}")

        # 重复单词
        dup = TitleValidator.check_duplicate_words(item_name)
        if dup:
            errors.append(f"Item Name 重复单词: {', '.join(dup)}")

        # 尺寸信息
        size = TitleValidator.check_size_info(item_name)
        if size:
            errors.append(f"Item Name 不应包含尺寸信息: {', '.join(size)}")

        # 产品数量在开头
        quant_err = TitleValidator.check_quantity_position(item_name)
        if quant_err:
            errors.append(f"Item Name {quant_err}")

        return errors

    @staticmethod
    def validate_item_highlight(item_highlight: str) -> List[str]:
        """
        校验 Item Highlight（规则2）
        Item Highlight 规则:
          - ≤125 字符
          - 逗号分隔的短语（不是完整句子）
          - 全部首字母大写
          - 介词小写
        """
        errors = []

        # 字符限制 125
        if len(item_highlight) > 125:
            errors.append(f"Item Highlight 超过125字符限制（当前{len(item_highlight)}）")

        # 禁止符号
        sym = TitleValidator.check_forbidden_symbols(item_highlight)
        if sym:
            errors.append(f"Item Highlight 包含禁止符号: {', '.join(sym)}")

        # 介词大写
        precap = TitleValidator.check_preposition_case(item_highlight)
        if precap:
            errors.append(f"Item Highlight 介词必须小写: {', '.join(precap)}")

        # 重复单词
        dup = TitleValidator.check_duplicate_words(item_highlight)
        if dup:
            errors.append(f"Item Highlight 重复单词: {', '.join(dup)}")

        # 必须是逗号分隔格式
        if ',' not in item_highlight:
            errors.append("Item Highlight 必须是逗号分隔的短语格式")

        return errors

    def validate_split_title(self, item_name: str, item_highlight: str) -> List[str]:
        """校验完整的分体版标题（规则2）"""
        errors = []
        errors.extend(self.validate_item_name(item_name))
        errors.extend(self.validate_item_highlight(item_highlight))
        return errors


# ============================================================
# 3. 五点描述校验器
# ============================================================

BULLET_MIN_CHARS = 180
BULLET_MAX_CHARS = 300
SUBTITLE_MAX_WORDS = 5


class BulletValidator:
    """五点描述校验器 — 对应 standard-bullet-structure.md, scqa-bullet-structure.md, bullet1, bullet3"""

    # ---- 公共检查 ----

    @staticmethod
    def check_bullet_length(bullet: str) -> Optional[str]:
        """检查单条五点长度（180-300字符）"""
        length = len(bullet)
        if length < BULLET_MIN_CHARS:
            return f"五点过短（{length}/{BULLET_MIN_CHARS}字符）"
        if length > BULLET_MAX_CHARS:
            return f"五点过长（{length}/{BULLET_MAX_CHARS}字符）"
        return None

    @staticmethod
    def check_subtitle(bullet: str, max_words: int = SUBTITLE_MAX_WORDS) -> Optional[str]:
        """检查小标题（冒号前 ≤5词）"""
        if ':' not in bullet:
            return "缺少小标题（冒号分隔）"
        subtitle = bullet.split(':')[0].strip()
        word_count = len(subtitle.split())
        if word_count > max_words:
            return f"小标题超过{max_words}个单词（当前{word_count}）: '{subtitle}'"
        return None

    @staticmethod
    def check_size_in_bullet1(bullet: str) -> Optional[str]:
        """检查 Bullet 1 是否写了尺寸信息"""
        for pattern in SIZE_PATTERNS:
            if pattern.search(bullet):
                return f"Bullet 1 不应包含尺寸信息（发现: {pattern.search(bullet).group()})"
        # 也检查材质词
        material_words = ['felt', 'paper', 'plastic', 'wooden', 'metal', 'fabric',
                          'cotton', 'polyester', 'silk', 'velvet', 'linen']
        for mw in material_words:
            if re.search(r'\b' + re.escape(mw) + r'\b', bullet, re.IGNORECASE):
                return f"Bullet 1 不应包含材质词: '{mw}'"
        return None

    @staticmethod
    def check_size_in_bullet3(bullet: str) -> List[str]:
        """检查 Bullet 3 是否包含尺寸、材质、质量说明"""
        errors = []
        # 必须有尺寸信息
        has_size = any(p.search(bullet) for p in SIZE_PATTERNS)
        if not has_size:
            errors.append("Bullet 3 必须包含产品尺寸信息")

        # 必须有材质
        material_words = ['felt', 'paper', 'plastic', 'wooden', 'metal', 'fabric',
                          'cotton', 'polyester', 'silk', 'velvet', 'linen',
                          'material', 'made of', 'crafted from']
        has_material = any(re.search(r'\b' + re.escape(mw) + r'\b', bullet, re.IGNORECASE)
                           for mw in material_words)
        if not has_material:
            errors.append("Bullet 3 必须包含产品材质信息")

        return errors

    # ---- 标准版五点校验 ----

    def validate_standard_bullets(self, bullets: List[str]) -> List[str]:
        """
        校验标准版五点描述
        Args:
            bullets: 5 条五点描述的列表
        Returns: 错误列表
        """
        errors = []

        if len(bullets) != 5:
            errors.append(f"标准版需要5条五点描述（当前{len(bullets)}条）")
            return errors

        # 每条检查
        for i, bullet in enumerate(bullets):
            idx = i + 1

            # 长度
            len_err = self.check_bullet_length(bullet)
            if len_err:
                errors.append(f"Bullet {idx}: {len_err}")

            # 小标题
            sub_err = self.check_subtitle(bullet)
            if sub_err:
                errors.append(f"Bullet {idx}: {sub_err}")

            # Bullet 1 特殊：禁止尺寸
            if idx == 1:
                size_err = self.check_size_in_bullet1(bullet)
                if size_err:
                    errors.append(size_err)

            # Bullet 3 特殊：必须尺寸+材质
            if idx == 3:
                size_mat_errs = self.check_size_in_bullet3(bullet)
                for e in size_mat_errs:
                    errors.append(f"Bullet 3: {e}")

        return errors

    # ---- SCQA 版五点校验 ----

    def validate_scqa_bullets(self, bullets: List[str]) -> List[str]:
        """
        校验 SCQA 版五点描述
        S→C→Q→A 结构必须在整组中体现
        """
        errors = []

        if len(bullets) != 5:
            errors.append(f"SCQA版需要5条五点描述（当前{len(bullets)}条）")
            return errors

        # 每条检查
        for i, bullet in enumerate(bullets):
            idx = i + 1

            # 长度
            len_err = self.check_bullet_length(bullet)
            if len_err:
                errors.append(f"SCQA Bullet {idx}: {len_err}")

            # 小标题
            sub_err = self.check_subtitle(bullet)
            if sub_err:
                errors.append(f"SCQA Bullet {idx}: {sub_err}")

        return errors


# ============================================================
# 4. 字符限制检查器
# ============================================================

class CharacterLimitChecker:
    """字符限制检查器 — 对应 all-character-limits.md"""

    LIMITS = {
        'standard_title':     (200, '字符'),  # 标准版标题
        'item_name':          (75,  '字符'),  # 分体版 Item Name
        'item_highlight':     (125, '字符'),  # 分体版 Item Highlight
        'bullet_min':         (180, '字符'),  # 五点最短短
        'bullet_max':         (300, '字符'),  # 五点最长
        'aplus_min':          (60,  '字符'),  # A+ 描述最短
        'aplus_max':          (100, '字符'),  # A+ 描述最长
        'search_terms_bytes': (100, '字节'),  # Search Terms (UTF-8)
    }

    @staticmethod
    def check_search_terms_bytes(search_terms: str) -> Optional[str]:
        """检查 Search Terms 字节限制（≤100字节 UTF-8）"""
        byte_len = len(search_terms.encode('utf-8'))
        if byte_len > 100:
            return f"Search Terms 超过100字节限制（当前{byte_len}字节）"
        return None

    @staticmethod
    def check_search_terms_no_punctuation(search_terms: str) -> Optional[str]:
        """检查 Search Terms 是否包含标点"""
        if re.search(r'[,;:!?.()\[\]{}"\'\-_]', search_terms):
            return "Search Terms 包含标点符号"
        return None

    def check_all(self,
                  title: str = None,
                  item_name: str = None,
                  item_highlight: str = None,
                  bullets: List[str] = None,
                  search_terms: str = None,
                  aplus_descriptions: List[str] = None) -> List[str]:
        """
        一次性检查所有字段的字符限制
        Returns: 错误列表
        """
        errors = []

        if title is not None:
            if len(title) > self.LIMITS['standard_title'][0]:
                errors.append(
                    f"标准版标题: {len(title)}/{self.LIMITS['standard_title'][0]}字符（超限）")

        if item_name is not None:
            if len(item_name) > self.LIMITS['item_name'][0]:
                errors.append(
                    f"Item Name: {len(item_name)}/{self.LIMITS['item_name'][0]}字符（超限）")

        if item_highlight is not None:
            if len(item_highlight) > self.LIMITS['item_highlight'][0]:
                errors.append(
                    f"Item Highlight: {len(item_highlight)}/{self.LIMITS['item_highlight'][0]}字符（超限）")

        if bullets is not None:
            for i, bullet in enumerate(bullets):
                length = len(bullet)
                min_l = self.LIMITS['bullet_min'][0]
                max_l = self.LIMITS['bullet_max'][0]
                if length < min_l:
                    errors.append(f"Bullet {i+1}: {length}/{min_l}字符（过短）")
                if length > max_l:
                    errors.append(f"Bullet {i+1}: {length}/{max_l}字符（超限）")

        if search_terms is not None:
            byte_err = self.check_search_terms_bytes(search_terms)
            if byte_err:
                errors.append(byte_err)
            punct_err = self.check_search_terms_no_punctuation(search_terms)
            if punct_err:
                errors.append(punct_err)

        if aplus_descriptions is not None:
            for i, desc in enumerate(aplus_descriptions):
                length = len(desc)
                min_l = self.LIMITS['aplus_min'][0]
                max_l = self.LIMITS['aplus_max'][0]
                if length < min_l:
                    errors.append(f"A+ 描述 {i+1}: {length}/{min_l}字符（过短）")
                if length > max_l:
                    errors.append(f"A+ 描述 {i+1}: {length}/{max_l}字符（超限）")

        return errors


# ============================================================
# 5. Search Terms 校验器
# ============================================================

class SearchTermsValidator:
    """Search Terms 校验器 — 对应 search-terms-rules.md, search-terms-byte-limit.md"""

    def __init__(self, core_keywords: List[str] = None):
        """
        Args:
            core_keywords: 核心关键词列表（用于材质词规则判断）
        """
        self.core_keywords = core_keywords or []

    @staticmethod
    def check_byte_limit(search_terms: str) -> Optional[str]:
        """检查 ≤100 字节（UTF-8）"""
        byte_len = len(search_terms.encode('utf-8'))
        if byte_len > 100:
            return f"超过100字节限制（当前{byte_len}字节）"
        return None

    @staticmethod
    def check_no_punctuation(search_terms: str) -> Optional[str]:
        """检查无标点符号"""
        if re.search(r'[,;:!?.()\[\]{}"\'\-_@#$%^&*+=|\\/<>~`]', search_terms):
            return "包含禁止的标点符号"
        return None

    @staticmethod
    def check_duplicate_words(search_terms: str) -> List[str]:
        """检查词根去重（同一单词不能重复）"""
        words = search_terms.lower().split()
        seen = set()
        duplicates = []
        for w in words:
            # 简单词根处理：去掉末尾 s/es/ing/ed
            root = re.sub(r'(s|es|ing|ed)$', '', w)
            if root in seen and len(root) > 2:  # 忽略过短的词根
                duplicates.append(w)
            seen.add(root)
        return duplicates

    def check_material_words(self, search_terms: str) -> List[str]:
        """
        检查材质词规则：
        只有核心关键词中包含的材质词才允许写入 Search Terms
        """
        material_words = ['felt', 'paper', 'plastic', 'wooden', 'metal', 'fabric',
                          'cotton', 'polyester', 'silk', 'velvet', 'linen']
        core_keywords_lower = ' '.join(self.core_keywords).lower()

        violations = []
        for mw in material_words:
            if mw.lower() in search_terms.lower():
                if mw.lower() not in core_keywords_lower:
                    violations.append(f"材质词 '{mw}' 不在核心关键词中，不应写入 Search Terms")
        return violations

    def validate(self, search_terms: str, core_keywords: List[str] = None) -> List[str]:
        """
        校验 Search Terms
        Args:
            search_terms: Search Terms 字符串
            core_keywords: 核心关键词列表
        Returns: 错误列表
        """
        if core_keywords:
            self.core_keywords = core_keywords

        errors = []

        byte_err = self.check_byte_limit(search_terms)
        if byte_err:
            errors.append(byte_err)

        punct_err = self.check_no_punctuation(search_terms)
        if punct_err:
            errors.append(punct_err)

        dup = self.check_duplicate_words(search_terms)
        if dup:
            errors.append(f"词根重复: {', '.join(dup)}")

        mat_errs = self.check_material_words(search_terms)
        errors.extend(mat_errs)

        return errors


# ============================================================
# 6. 综合校验门（一键检查）
# ============================================================

class ListingGate:
    """
    一键 QA Gate — 对完整 Listing 执行所有文本规则检查
    对应 two-round-replacement.md 中的 QA Gate 概念

    用法:
      gate = ListingGate()
      report = gate.check_all(
          title="...",
          bullets=["...", "...", "...", "...", "..."],
          search_terms="...",
          aplus_descriptions=["...", "...", "...", "..."],
      )
      if report['passed']:
          print("全部通过！")
      else:
          for err in report['errors']:
              print(f"  - {err}")
    """

    def __init__(self):
        self.replacer = ForbiddenWordsReplacer()
        self.title_validator = TitleValidator()
        self.bullet_validator = BulletValidator()
        self.char_checker = CharacterLimitChecker()
        self.stv = SearchTermsValidator()

    def check_all(self,
                  title: str = None,
                  item_name: str = None,
                  item_highlight: str = None,
                  bullets: List[str] = None,
                  search_terms: str = None,
                  aplus_descriptions: List[str] = None,
                  core_keywords: List[str] = None,
                  title_rule: str = 'standard') -> Dict:
        """
        一键检查所有文本规则
        Args:
            title: 标准版标题（rule1）或完整标题
            item_name: 分体版 Item Name（rule2）
            item_highlight: 分体版 Item Highlight（rule2）
            bullets: 五点描述列表
            search_terms: Search Terms
            aplus_descriptions: A+ 描述列表
            core_keywords: 核心关键词
            title_rule: 'standard' 或 'split'
        Returns:
            {'passed': bool, 'errors': [...], 'warnings': [...]}
        """
        errors = []
        warnings = []

        # ---- 禁用词检查 ----
        if title:
            remaining = self.replacer.check_all(title)
            if remaining:
                errors.append(f"[禁用词] 标题残留: {', '.join(remaining)}")
            infringement = self.replacer.check_infringement(title)
            if infringement:
                errors.append(f"[侵权词] 标题: {', '.join(infringement)}")
            # 自动应用替换
            title = self.replacer.scan_and_replace(title)

        if bullets:
            for i, b in enumerate(bullets):
                remaining = self.replacer.check_all(b)
                if remaining:
                    errors.append(f"[禁用词] Bullet {i+1} 残留: {', '.join(remaining)}")
                infringement = self.replacer.check_infringement(b)
                if infringement:
                    errors.append(f"[侵权词] Bullet {i+1}: {', '.join(infringement)}")

        if search_terms:
            infringement = self.replacer.check_infringement(search_terms)
            if infringement:
                errors.append(f"[侵权词] Search Terms: {', '.join(infringement)}")

        # ---- 标题校验 ----
        if title_rule == 'standard' and title:
            title_errs = self.title_validator.validate_standard_title(title)
            for e in title_errs:
                errors.append(f"[标题] {e}")

        if title_rule == 'split' and (item_name or item_highlight):
            if item_name:
                name_errs = self.title_validator.validate_item_name(item_name)
                for e in name_errs:
                    errors.append(f"[Item Name] {e}")
            if item_highlight:
                hl_errs = self.title_validator.validate_item_highlight(item_highlight)
                for e in hl_errs:
                    errors.append(f"[Item Highlight] {e}")

        # ---- 五点校验 ----
        if bullets:
            bullet_errs = self.bullet_validator.validate_standard_bullets(bullets)
            for e in bullet_errs:
                errors.append(f"[五点] {e}")

        # ---- 字符限制 ----
        char_errs = self.char_checker.check_all(
            title=title,
            item_name=item_name,
            item_highlight=item_highlight,
            bullets=bullets,
            search_terms=search_terms,
            aplus_descriptions=aplus_descriptions,
        )
        for e in char_errs:
            errors.append(f"[字符限制] {e}")

        # ---- Search Terms ----
        if search_terms:
            st_errs = self.stv.validate(search_terms, core_keywords)
            for e in st_errs:
                errors.append(f"[Search Terms] {e}")

        return {
            'passed': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'error_count': len(errors),
        }


# ============================================================
# 命令行自测入口
# ============================================================

if __name__ == '__main__':
    print("=" * 60)
    print("text_validator.py — 自测试")
    print("=" * 60)

    # 测试1：禁用词替换
    print("\n[测试1] 禁用词替换")
    rp = ForbiddenWordsReplacer()
    test_text = "Perfect for parties, this premium durable high-quality decoration is 100% eco-friendly!"
    result = rp.scan_and_replace(test_text)
    print(f"  原文: {test_text}")
    print(f"  替换: {result}")

    # 测试2：标题校验
    print("\n[测试2] 标准版标题校验")
    tv = TitleValidator()

    # 好标题
    good_title = "13 Pcs Ladybug Party Decorations Set: Hanging Paper Lanterns Spiral Swirls Kids Birthday Baby Shower"
    errs = tv.validate_standard_title(good_title)
    print(f"  好标题: {good_title[:50]}...")
    print(f"  结果: {'通过' if not errs else errs}")

    # 坏标题
    bad_title = "13 Pcs Ladybug Party Decorations Set Hanging Paper Lanterns (10\" & 8\") and 3 Spiral Swirls Perfect for Party"
    errs = tv.validate_standard_title(bad_title)
    print(f"  坏标题: {bad_title[:50]}...")
    for e in errs:
        print(f"    - {e}")

    # 测试3：五点校验
    print("\n[测试3] 五点描述校验")
    bv = BulletValidator()
    bullets = [
        "Complete Party Set: Includes 13 ladybug themed decorations with 3 paper lanterns, 3 spiral swirls, and 7 honeycomb balls for a vibrant party atmosphere that kids will love.",
        "Core Feature: Transform any room into a festive space with these eye-catching ladybug decorations that bring a cheerful and playful vibe to any celebration or gathering.",
        "Size & Material: Paper lanterns measure 10 inches and 8 inches, spiral swirls are 12 inches long, honeycomb balls are 6 inches, all crafted from premium quality paper material.",
        "Easy to Assemble: Each decoration comes with attached strings for quick hanging, simply unfold and hang in minutes without any tools or complicated setup required.",
        "Versatile Decor: Perfect for birthday parties, baby showers, garden celebrations, and classroom decorations, suitable for both indoor and outdoor use with young children.",
    ]
    errs = bv.validate_standard_bullets(bullets)
    if errs:
        for e in errs:
            print(f"    - {e}")
    else:
        print(f"  结果: 通过")

    # 测试4：字符限制
    print("\n[测试4] 字符限制检查")
    clc = CharacterLimitChecker()
    errs = clc.check_all(
        title=good_title,
        bullets=bullets,
        search_terms="ladybug decorations party supplies hanging lanterns kids birthday baby shower garden celebration",
    )
    if errs:
        for e in errs:
            print(f"    - {e}")
    else:
        print(f"  结果: 全部通过")

    # 测试5：Search Terms
    print("\n[测试5] Search Terms 校验")
    stv = SearchTermsValidator()
    terms = "ladybug decorations party supplies hanging lanterns birthday baby shower celebration"
    errs = stv.validate(terms, core_keywords=["ladybug", "party", "decorations"])
    if errs:
        for e in errs:
            print(f"    - {e}")
    else:
        print(f"  结果: 通过")

    # 测试6：综合 Gate
    print("\n[测试6] 综合 QA Gate")
    gate = ListingGate()
    report = gate.check_all(
        title=good_title,
        bullets=bullets,
        search_terms=terms,
        title_rule='standard',
    )
    print(f"  通过: {report['passed']}")
    print(f"  错误数: {report['error_count']}")
    if report['errors']:
        for e in report['errors']:
            print(f"    - {e}")

    print("\n" + "=" * 60)
    print("自测试完成")
    print("=" * 60)
