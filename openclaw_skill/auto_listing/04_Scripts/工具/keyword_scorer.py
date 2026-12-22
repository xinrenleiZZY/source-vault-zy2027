# -*- coding: utf-8 -*-
"""
关键词打分器 — 四维评分（相关性/流量性/竞争度/转化性）
============================================================
来源规则: 05_Knowledge/keyword-rules/four-dimension-scoring.md
替代: stage4_kw_score.js

用法:
  from keyword_scorer import KeywordScorer

  scorer = KeywordScorer(product_profile_json)
  result = scorer.score(clean_keyword_pool)
  # result = {'statistics': {...}, 'scored_keywords': [...], 'top_keywords': [...]}
"""

import json
from typing import List, Dict, Optional, Any


# ============================================================
# 四维评分核心逻辑
# ============================================================

class KeywordScorer:
    """
    关键词四维评分器
    维度: 相关性(1-5) + 流量性(1-5) + 竞争度(1-5) + 转化性(1-5)
    """

    # 购买意图词
    PURCHASE_WORDS = ['buy', 'best', 'top rated', 'favorite', 'popular']

    # 场景词
    SCENE_WORDS = [
        'decoration', 'decor', 'decorations', 'birthday', 'party',
        'shower', 'wedding', 'luau', 'carnival', 'pool', 'halloween',
        'christmas', 'thanksgiving', 'easter', 'valentine', 'graduation',
        'anniversary', 'baby', 'bridal', 'fiesta',
    ]

    # 问题/需求词（含套装/组合词）
    PROBLEM_WORDS = [
        'set', 'kit', 'pack', 'piece', 'bundle', 'multi', 'assorted',
        'variety', 'pcs', 'pk', 'pack of',
    ]

    # 探索词
    EXPLORE_WORDS = ['idea', 'ideas', 'inspiration', 'trending', 'new', 'trend', 'popular']

    # 比较词
    COMPARE_WORDS = ['vs', 'or', 'alternative', 'better']

    # 竞争度映射
    COMPETITION_MAP = {'low': 0.15, 'medium': 0.50, 'high': 0.85, 'unknown': 0.50}

    def __init__(self, product_profile: Optional[Dict] = None):
        """
        Args:
            product_profile: 产品画像 JSON（含 product_positioning, use_scenarios 等）
        """
        self.product_profile = product_profile or {}
        self.profile_data = self._build_profile_data()

    def _build_profile_data(self) -> Dict:
        """从产品画像中提取用于评分的结构化数据"""
        profile = self.product_profile

        if not profile:
            return {
                'categories': ['party', 'decoration', 'decor', 'supplies', 'celebration'],
                'core_functions': ['set', 'kit', 'pack', 'piece'],
                'target_users': ['birthday', 'wedding', 'shower'],
                'use_cases': ['celebration', 'event'],
            }

        pos = profile.get('product_positioning', {})
        scenes = profile.get('use_scenarios', {})

        return {
            'categories': self._split_words(pos.get('product_type', '')),
            'core_functions': ['set', 'kit', 'pack', 'piece', 'bundle'],
            'target_users': [u.lower() for u in pos.get('target_users', [])],
            'use_cases': [s.get('name', '').lower() for s in scenes.get('core_scenarios', [])],
        }

    @staticmethod
    def _split_words(text: str) -> List[str]:
        """将文本拆分为词语列表"""
        if not text:
            return []
        return [w.strip().lower() for w in re.split(r'[\s,<>]+', text) if len(w.strip()) > 2]

    # ============================================================
    # 相关性评分 (1-5)
    # ============================================================

    def score_relevance(self, keyword: str) -> tuple:
        """
        相关性评分：类目词 + 功能词 + 用户词 + 场景词 匹配数
        Returns: (score, reason)
        """
        pd = self.profile_data
        kw = keyword.lower()

        type_match = any(len(c) > 2 and c in kw for c in pd['categories'])
        func_match = any(f in kw for f in pd['core_functions'])
        user_match = any(
            any(len(p) > 2 and p in kw for p in u.split())
            for u in pd['target_users']
        ) if pd['target_users'] else False
        scene_match = any(len(s) > 2 and s in kw for s in pd['use_cases'])

        match_count = sum([type_match, func_match, user_match, scene_match])

        if match_count >= 4:
            return 5, '5分:类目+功能+人群+场景'
        if match_count >= 3:
            return 4, '4分:三类匹配'
        if match_count >= 2:
            return 3, '3分:两类匹配'
        if match_count >= 1:
            return 2, '2分:单类匹配'
        return 1, '1分:无匹配'

    # ============================================================
    # 流量性评分 (1-5) — 基于池内分位数
    # ============================================================

    def _get_percentile(self, volume: int, all_volumes: List[int]) -> float:
        """计算搜索量在池内的分位数（百分比排名）"""
        if not all_volumes or volume <= 0:
            return 1.0
        return sum(1 for v in all_volumes if v > volume) / len(all_volumes)

    @staticmethod
    def score_traffic(percentile: float) -> int:
        """流量性评分"""
        if percentile <= 0.05:
            return 5
        if percentile <= 0.20:
            return 4
        if percentile <= 0.50:
            return 3
        if percentile <= 0.80:
            return 2
        return 1

    # ============================================================
    # 竞争度评分 (1-5) — 反向评分
    # ============================================================

    @staticmethod
    def score_competition(competition_label: str) -> tuple:
        """竞争度反向评分 (low=5, medium=3, high=1)"""
        labels = {
            'low':    (5, '5分:低竞争'),
            'medium': (3, '3分:中竞争'),
            'high':   (1, '1分:高竞争'),
        }
        return labels.get(competition_label.lower(), (3, '3分:未知竞争'))

    # ============================================================
    # 转化性评分 (1-5)
    # ============================================================

    @staticmethod
    def score_conversion(keyword: str) -> tuple:
        """
        转化性评分：购买意图词 + 场景词 + 问题词 组合判断
        Returns: (score, reason)
        """
        kw = keyword.lower()

        has_purchase = any(w in kw for w in KeywordScorer.PURCHASE_WORDS)
        has_scene = any(w in kw for w in KeywordScorer.SCENE_WORDS)
        has_problem = any(w in kw for w in KeywordScorer.PROBLEM_WORDS)
        has_explore = any(w in kw for w in KeywordScorer.EXPLORE_WORDS)
        has_compare = any(w in kw for w in KeywordScorer.COMPARE_WORDS)

        if has_scene and (has_purchase or has_problem):
            return 5, '5分:高购买意图'
        if has_scene:
            return 4, '4分:场景转化'
        if has_problem:
            return 3, '3分:功能搜索'
        if has_compare or has_explore:
            return 2, '2分:泛搜探索'

        # 单类目通用词
        if len(kw.split()) <= 1:
            return 1, '1分:低意图'
        return 2, '2分:泛搜探索'

    # ============================================================
    # 主流程：批量打分
    # ============================================================

    def score(self, keyword_pool: List[Dict]) -> Dict:
        """
        对关键词池批量四维打分

        Args:
            keyword_pool: 清洗后的关键词池
                [{'keyword': str, 'search_volume': int, 'competition': str, 'source_tags': [str]}, ...]

        Returns:
            {
                'statistics': {total_keywords, avg_relevance, avg_traffic, avg_competition, avg_conversion, avg_total, distribution},
                'scored_keywords': [...],
                'top_keywords': [前50],
            }
        """
        # 预计算流量分位数基准
        all_volumes = [k.get('search_volume', 0) for k in keyword_pool]

        scored_list = []

        for k in keyword_pool:
            kw = k.get('keyword', '')
            vol = k.get('search_volume', 0)
            comp = k.get('competition', 'unknown')

            # 四维评分
            rel_score, rel_reason = self.score_relevance(kw)

            percentile = self._get_percentile(vol, all_volumes)
            traf_score = self.score_traffic(percentile)
            pct_str = f'{percentile * 100:.1f}%'
            traf_reason = f'{traf_score}分:{pct_str}' if vol > 0 else '1分:无量'

            comp_score, comp_reason = self.score_competition(comp)

            conv_score, conv_reason = self.score_conversion(kw)

            total = rel_score + traf_score + comp_score + conv_score

            scored_list.append({
                'keyword': kw,
                'search_volume': vol,
                'competition': comp,
                'source_tags': k.get('source_tags', ['ASIN反查']),
                'relevance_score': rel_score,
                'relevance_reason': rel_reason,
                'traffic_score': traf_score,
                'traffic_reason': traf_reason,
                'competition_score': comp_score,
                'competition_reason': comp_reason,
                'conversion_score': conv_score,
                'conversion_reason': conv_reason,
                'total_score': total,
            })

        # 按总分降序
        scored_list.sort(key=lambda x: x['total_score'], reverse=True)

        # 计算统计
        n = max(len(scored_list), 1)
        avg_rel = sum(s['relevance_score'] for s in scored_list) / n
        avg_traf = sum(s['traffic_score'] for s in scored_list) / n
        avg_comp = sum(s['competition_score'] for s in scored_list) / n
        avg_conv = sum(s['conversion_score'] for s in scored_list) / n
        avg_total = sum(s['total_score'] for s in scored_list) / n

        # 分布统计
        def _count_dist(scores, key):
            dist = {}
            for s in scores:
                v = s[key]
                dist[v] = dist.get(v, 0) + 1
            return {str(k): v for k, v in sorted(dist.items())}

        distribution = {
            'relevance': _count_dist(scored_list, 'relevance_score'),
            'traffic': _count_dist(scored_list, 'traffic_score'),
            'competition': _count_dist(scored_list, 'competition_score'),
            'conversion': _count_dist(scored_list, 'conversion_score'),
        }

        return {
            'statistics': {
                'total_keywords': len(scored_list),
                'avg_relevance': round(avg_rel, 2),
                'avg_traffic': round(avg_traf, 2),
                'avg_competition': round(avg_comp, 2),
                'avg_conversion': round(avg_conv, 2),
                'avg_total': round(avg_total, 2),
                'distribution': distribution,
            },
            'top_keywords': scored_list[:50],
            'scored_keywords': scored_list,
        }


# ============================================================
# 命令行自测入口
# ============================================================

if __name__ == '__main__':
    import re

    print("=" * 60)
    print("keyword_scorer.py — 自测试")
    print("=" * 60)

    # 模拟产品画像
    profile = {
        'product_positioning': {
            'product_type': 'Party Decorations, Hanging Lanterns',
            'target_users': ['Kids', 'Birthday', 'Baby Shower'],
        },
        'use_scenarios': {
            'core_scenarios': [
                {'name': 'Birthday Party'},
                {'name': 'Baby Shower'},
                {'name': 'Garden Celebration'},
            ],
        },
    }

    # 模拟清洗后的关键词池
    clean_pool = [
        {'keyword': 'party decorations', 'search_volume': 5000, 'competition': 'high', 'source_tags': ['ASIN反查']},
        {'keyword': 'birthday banner set', 'search_volume': 3200, 'competition': 'medium', 'source_tags': ['ASIN反查']},
        {'keyword': 'kids party supplies', 'search_volume': 4500, 'competition': 'high', 'source_tags': ['ASIN反查']},
        {'keyword': 'hanging lanterns decor', 'search_volume': 2800, 'competition': 'medium', 'source_tags': ['ASIN反查']},
        {'keyword': 'baby shower decorations', 'search_volume': 1800, 'competition': 'medium', 'source_tags': ['ASIN反查']},
        {'keyword': 'graduation decorations 2025', 'search_volume': 2200, 'competition': 'medium', 'source_tags': ['种子扩展']},
        {'keyword': 'halloween decor set', 'search_volume': 3500, 'competition': 'high', 'source_tags': ['ASIN反查']},
        {'keyword': 'party favors for kids', 'search_volume': 1600, 'competition': 'medium', 'source_tags': ['ASIN反查']},
        {'keyword': 'garden party supplies', 'search_volume': 800, 'competition': 'low', 'source_tags': ['种子扩展']},
        {'keyword': 'craft kit', 'search_volume': 9000, 'competition': 'high', 'source_tags': ['ASIN反查']},
    ]

    scorer = KeywordScorer(profile)
    result = scorer.score(clean_pool)

    print("\n[统计]")
    for k, v in result['statistics'].items():
        if k != 'distribution':
            print(f"  {k}: {v}")

    print("\n[评分分布]")
    for dim, dist in result['statistics']['distribution'].items():
        print(f"  {dim}: {dist}")

    print(f"\n[Top 10 关键词]")
    for i, k in enumerate(result['scored_keywords'][:10]):
        print(f"  {i+1}. {k['keyword']}")
        print(f"     搜索量={k['search_volume']} | 相关={k['relevance_score']} | 流量={k['traffic_score']} | 竞争={k['competition_score']} | 转化={k['conversion_score']} | 总分={k['total_score']}")
        print(f"     原因: {k['relevance_reason']} | {k['traffic_reason']} | {k['competition_reason']} | {k['conversion_reason']}")

    print("\n" + "=" * 60)
    print("自测试完成")
    print("=" * 60)
