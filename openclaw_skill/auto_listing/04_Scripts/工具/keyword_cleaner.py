# -*- coding: utf-8 -*-
"""
关键词清洗器 — 数据归一化 + 去重 + 无关关键词剔除
=======================================================
来源规则: 05_Knowledge/keyword-rules/
  - keyword-cleaning-rules.md
  - irrelevant-keyword-filter.md
  - keyword-pool-merge-rules.md

替代: stage3_kw_clean.js

用法:
  from keyword_cleaner import KeywordCleaner

  cleaner = KeywordCleaner(product_profile={...})
  result = cleaner.clean(raw_keywords)  # 全流程清洗
  # result = {'statistics': {...}, 'clean_keyword_pool': [...], ...}
"""

import re
import json
from typing import List, Dict, Optional, Any


# ============================================================
# 默认无关关键词模式（可根据产品画像动态调整）
# ============================================================

DEFAULT_IRRELEVANT_PATTERNS: List[re.Pattern] = [
    # 品类不相关
    re.compile(r'^necklace$|^jewelry$|^bracelet$|^earring$|^ring$', re.IGNORECASE),
    re.compile(r'^fake plants$', re.IGNORECASE),
    re.compile(r'^table runner$|^placemat$', re.IGNORECASE),
    # 服饰不相关
    re.compile(r'shirt|dress|clothing|apparel|t.?shirt|hoodie|sweatshirt', re.IGNORECASE),
    # 地区不相关
    re.compile(r'^amazon mexico$|^amazon\.com\.mx$', re.IGNORECASE),
    re.compile(r'^5 de mayo$|^conco de mayo$|^deko$|^mexican blanket$', re.IGNORECASE),
    re.compile(r'^mexican dress for women$|^mexican fiesta attire$|^mexican attire for women$|^cinco de mayo dress plus size$', re.IGNORECASE),
    re.compile(r'^dia del nino$|^dia del nino decorations$', re.IGNORECASE),
    re.compile(r'^mexican candy$|^mexican food$|^mexican snack$', re.IGNORECASE),
    # 家居不相关
    re.compile(r'^wall art$|^throw pillow', re.IGNORECASE),
    re.compile(r'furniture|sofa|couch|chair', re.IGNORECASE),
    # 宠物不相关
    re.compile(r'dog food|cat food|pet food|dog bed|cat bed', re.IGNORECASE),
    # 食物不相关
    re.compile(r'recipe|cookbook|cooking|baking|ingredient', re.IGNORECASE),
    # 其他不相关
    re.compile(r'tire\b|^laptop$|^phone case$', re.IGNORECASE),
]

# ============================================================
# 保留条件关键词（满足任一条即保留）
# 对应 irrelevant-keyword-filter.md 的 7 项保留条件
# ============================================================

# 类目关键词
CATEGORY_INDICATORS = [
    'decoration', 'decor', 'decorations', 'party', 'supplies', 'banner',
    'lantern', 'hanging', 'backdrop', 'centerpiece', 'garland', 'balloon',
    'honeycomb', 'pom', 'pompom', 'swirl', 'spiral', 'fan', 'flag',
    'bunting', 'pennant', 'streamer', 'confetti', 'tablecloth',
]

# 节日/主题关键词
THEME_INDICATORS = [
    'halloween', 'christmas', 'easter', 'thanksgiving', 'valentine',
    'birthday', 'wedding', 'shower', 'graduation', 'anniversary',
    'baby', 'bridal', 'fiesta', 'cinco de mayo', 'mexican',
    'patriotic', 'july', 'st patrick', 'hanukkah', 'new year',
    'lunar', 'spring', 'summer', 'fall', 'winter', 'autumn',
    'carnival', 'luau', 'circus', 'princess', 'pride',
]

# 功能关键词
FUNCTION_INDICATORS = [
    'set', 'kit', 'pack', 'piece', 'bundle', 'pcs', 'pk',
    'supplies', 'supply', 'accessories', 'props',
]


class KeywordCleaner:
    """
    关键词清洗器
    五步流程：归一化 → 去重 → 无关剔除 → 来源合并 → 字段检查
    """

    def __init__(self,
                 product_profile: Optional[Dict] = None,
                 custom_irrelevant_patterns: Optional[List[re.Pattern]] = None,
                 min_search_volume: int = 0):
        """
        Args:
            product_profile: 产品画像数据（用于动态调整保留条件）
            custom_irrelevant_patterns: 自定义无关关键词正则列表
            min_search_volume: 最小搜索量阈值（默认只保留有搜索量的词）
        """
        self.product_profile = product_profile or {}
        self.min_search_volume = min_search_volume

        if custom_irrelevant_patterns:
            self.irrelevant_patterns = custom_irrelevant_patterns
        else:
            self.irrelevant_patterns = list(DEFAULT_IRRELEVANT_PATTERNS)

        # 从产品画像动态提取保留词
        self._build_retention_indicators()

    def _build_retention_indicators(self):
        """从产品画像中提取保留词"""
        self.category_indicators = list(CATEGORY_INDICATORS)
        self.theme_indicators = list(THEME_INDICATORS)
        self.function_indicators = list(FUNCTION_INDICATORS)

        if self.product_profile:
            pos = self.product_profile.get('product_positioning', {})
            product_type = (pos.get('product_type', '') or '').lower()
            if product_type:
                self.category_indicators.extend(
                    [w for w in product_type.split() if len(w) > 2]
                )

            target_users = pos.get('target_users', [])
            for u in target_users:
                self.theme_indicators.extend(
                    [w.lower() for w in u.split() if len(w) > 2]
                )

    # ============================================================
    # Step 1: 数据归一化
    # ============================================================

    @staticmethod
    def normalize(keyword: str) -> str:
        """归一化单个关键词"""
        if not keyword:
            return ''
        # 全小写
        kw = keyword.lower().strip()
        # 连接符替换为空格
        kw = re.sub(r'[-–—]', ' ', kw)
        # 合并重复空格
        kw = re.sub(r'\s{2,}', ' ', kw)
        # 去除末尾标点
        kw = re.sub(r'[,，.。!！?？;；:："\']+$', '', kw)
        # 再次去前后空格
        kw = kw.strip()
        return kw

    # ============================================================
    # Step 2: 语义去重
    # ============================================================

    @staticmethod
    def deduplicate(keywords: List[Dict]) -> List[Dict]:
        """
        按 keyword 去重，保留搜索量最高的，来源合并
        """
        seen: Dict[str, Dict] = {}
        for k in keywords:
            kw = k.get('keyword', '')
            if not kw:
                continue
            vol = k.get('search_volume', 0)

            if kw in seen:
                exist = seen[kw]
                # 来源合并
                existing_sources = set(exist.get('source_tags', []))
                new_sources = set(k.get('source_tags', ['ASIN反查']))
                exist['source_tags'] = list(existing_sources | new_sources)
                # 取更高搜索量
                if vol > exist.get('search_volume', 0):
                    exist['search_volume'] = vol
            else:
                seen[kw] = {
                    'keyword': kw,
                    'search_volume': vol,
                    'competition': k.get('competition', 'unknown'),
                    'source_tags': k.get('source_tags', ['ASIN反查']),
                }

        # 按搜索量降序排列
        result = sorted(seen.values(), key=lambda x: x.get('search_volume', 0), reverse=True)
        return result

    # ============================================================
    # Step 3: 无关关键词剔除（保留优先策略）
    # ============================================================

    def _check_retention(self, keyword: str) -> bool:
        """
        检查是否有 7 项保留条件中的任一项满足
        Returns: True = 保留
        """
        kw_lower = keyword.lower()

        # 1. 类目相关
        if any(ind in kw_lower for ind in self.category_indicators if len(ind) > 2):
            return True

        # 2. 功能相关
        if any(ind in kw_lower for ind in self.function_indicators):
            return True

        # 3. 用户相关 (通过主题词间接判断)
        # 4. 场景相关
        # 5. 主题相关 (节日/主题)
        if any(ind in kw_lower for ind in self.theme_indicators if len(ind) > 2):
            return True

        # 6. 产品形态相似 (通过类目+功能复合判断)
        # 7. 购买意图相关
        purchase_words = ['buy', 'best', 'set', 'kit', 'pack', 'piece', 'bundle']
        if any(pw in kw_lower.split() for pw in purchase_words):
            return True

        return False

    def filter_irrelevant(self, keywords: List[Dict]) -> tuple:
        """
        剔除无关关键词（保留优先）
        Returns: (保留列表, 删除日志列表)
        """
        clean_pool = []
        cleaning_log = []

        for k in keywords:
            kw = k.get('keyword', '')
            # 先检查保留条件
            if self._check_retention(kw):
                clean_pool.append({
                    **k,
                    'original_keyword': kw,
                    'missing_fields': [],
                    'cleaning_actions': ['lowercase', 'normalize_format'],
                    'status': 'kept',
                })
                continue

            # 再检查无关模式
            removed = False
            for pattern in self.irrelevant_patterns:
                if pattern.search(kw):
                    cleaning_log.append({
                        'keyword': kw,
                        'action': 'removed',
                        'reason': 'irrelevant_category_or_function',
                    })
                    removed = True
                    break

            if removed:
                continue

            # 7 项都不满足 + 无关模式也不匹配 → 仍保留（宁保留勿误删）
            clean_pool.append({
                **k,
                'original_keyword': kw,
                'missing_fields': [],
                'cleaning_actions': ['lowercase', 'normalize_format'],
                'status': 'kept',
            })

        return clean_pool, cleaning_log

    # ============================================================
    # 主流程
    # ============================================================

    def clean(self,
              raw_keywords: List[Dict],
              top_n: Optional[int] = None) -> Dict:
        """
        执行完整清洗流程

        Args:
            raw_keywords: 原始关键词列表
                [{'keyword': str, 'search_volume': int, 'competition': str, 'source_tags': [str]}, ...]
            top_n: 最终保留前 N 个关键词（None = 全部保留，建议 50-150）

        Returns:
            {
                'statistics': {
                    'raw_keyword_count': int,
                    'searches_gt_0': int,
                    'cleaned_keyword_count': int,
                    'removed_keyword_count': int,
                    'duplicate_merged_count': int,
                },
                'cleaning_log': [...],
                'clean_keyword_pool': [...],
            }
        """
        # Step 1: 归一化
        raw_count = len(raw_keywords)

        normalized = []
        for k in raw_keywords:
            kw = k.get('keyword', '') if isinstance(k, dict) else str(k)
            norm_kw = self.normalize(kw)
            if not norm_kw:
                continue

            vol = k.get('search_volume', 0) if isinstance(k, dict) else 0
            # 过滤无搜索量
            if vol < self.min_search_volume:
                continue

            normalized.append({
                'keyword': norm_kw,
                'search_volume': vol,
                'competition': k.get('competition', 'unknown') if isinstance(k, dict) else 'unknown',
                'source_tags': k.get('source_tags', ['ASIN反查']) if isinstance(k, dict) else ['ASIN反查'],
            })

        searches_gt_0 = len(normalized)

        # Step 2: 去重 + 来源合并
        deduped = self.deduplicate(normalized)
        dedup_count = len(deduped)
        duplicate_merged = searches_gt_0 - dedup_count

        # Step 3: 无关剔除
        clean_pool, cleaning_log = self.filter_irrelevant(deduped)
        removed_count = len(cleaning_log)

        # Step 4: 来源合并（已在 dedup 中完成）
        # Step 5: 字段完整性检查（已标记）

        # 截取 top_n
        if top_n and top_n < len(clean_pool):
            clean_pool = clean_pool[:top_n]

        statistics = {
            'raw_keyword_count': raw_count,
            'searches_gt_0': searches_gt_0,
            'deduped_count': dedup_count,
            'cleaned_keyword_count': len(clean_pool),
            'removed_keyword_count': removed_count,
            'duplicate_merged_count': duplicate_merged,
            'retention_rate': f'{len(clean_pool) / max(dedup_count, 1) * 100:.1f}%',
        }

        return {
            'statistics': statistics,
            'cleaning_log': cleaning_log,
            'clean_keyword_pool': clean_pool,
        }

    # ============================================================
    # 关键词池合并（多来源）
    # ============================================================

    def merge_pools(self, pools: List[List[Dict]]) -> Dict:
        """
        合并多个来源的关键词池
        对应 keyword-pool-merge-rules.md

        Args:
            pools: 多个关键词池 [[{keyword, search_volume, source_tags}, ...], ...]
        Returns: 合并后的清洗结果
        """
        # 展平
        all_keywords = []
        for pool in pools:
            all_keywords.extend(pool)

        # 全流程清洗
        return self.clean(all_keywords)


# ============================================================
# 命令行自测入口
# ============================================================

if __name__ == '__main__':
    print("=" * 60)
    print("keyword_cleaner.py — 自测试")
    print("=" * 60)

    # 构造测试数据
    raw_keywords = [
        {'keyword': 'Party decorations', 'search_volume': 5000, 'competition': 'high', 'source_tags': ['ASIN反查']},
        {'keyword': 'party decorations', 'search_volume': 4800, 'competition': 'high', 'source_tags': ['种子扩展']},
        {'keyword': 'Birthday Banner Set', 'search_volume': 3200, 'competition': 'medium', 'source_tags': ['ASIN反查']},
        {'keyword': 'halloween decor', 'search_volume': 2800, 'competition': 'medium', 'source_tags': ['ASIN反查']},
        {'keyword': 'wall art', 'search_volume': 1500, 'competition': 'low', 'source_tags': ['ASIN反查']},
        {'keyword': 'table runner', 'search_volume': 1200, 'competition': 'low', 'source_tags': ['ASIN反查']},
        {'keyword': 'necklace', 'search_volume': 900, 'competition': 'low', 'source_tags': ['ASIN反查']},
        {'keyword': 'dog food', 'search_volume': 800, 'competition': 'low', 'source_tags': ['ASIN反查']},
        {'keyword': 'kids party supplies', 'search_volume': 4500, 'competition': 'high', 'source_tags': ['ASIN反查']},
        {'keyword': 'graduation decorations 2025', 'search_volume': 2200, 'competition': 'medium', 'source_tags': ['种子扩展']},
    ]

    cleaner = KeywordCleaner()
    result = cleaner.clean(raw_keywords)

    print("\n[统计]")
    for k, v in result['statistics'].items():
        print(f"  {k}: {v}")

    print(f"\n[清洗后关键词池] ({len(result['clean_keyword_pool'])} 个)")
    for k in result['clean_keyword_pool']:
        print(f"  {k['keyword']} | 搜索量: {k['search_volume']} | 来源: {k['source_tags']} | 状态: {k['status']}")

    print(f"\n[删除日志] ({len(result['cleaning_log'])} 个)")
    for log in result['cleaning_log']:
        print(f"  X {log['keyword']} → {log['reason']}")

    print("\n" + "=" * 60)
    print("自测试完成")
    print("=" * 60)
