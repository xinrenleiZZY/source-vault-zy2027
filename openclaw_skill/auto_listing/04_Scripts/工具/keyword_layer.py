# -*- coding: utf-8 -*-
"""
关键词分层器 — 将打分后的关键词分类为核心词/场景词/流量词/测试词
===================================================================
来源规则: 05_Knowledge/keyword-rules/keyword-layering-rules.md
        05_Knowledge/keyword-rules/traffic-keyword-rules.md
替代: stage5_kw_layer.js

用法:
  from keyword_layer import KeywordLayering

  layerer = KeywordLayering()
  result = layerer.layer(scored_keywords)
  # result = {'statistics': {...}, 'layers': {'core': [...], 'scenario': [...], 'traffic': [...], 'test': [...]}}
"""

from typing import List, Dict, Optional


# ============================================================
# 分层规则（严格优先级）
# ============================================================

# 分层阈值
LAYERING_RULES = [
    # (条件, 角色名, 层键名, 用途说明)
    # 条件: lambda k -> bool
    {
        'role': '核心词',
        'layer_key': 'core',
        'usage': 'Listing标题/五点必用',
        'condition': lambda k: k.get('relevance_score', 0) >= 4 and k.get('conversion_score', 0) >= 4,
    },
    {
        'role': '场景词',
        'layer_key': 'scenario',
        'usage': 'A+页面/场景化文案',
        'condition': lambda k: k.get('relevance_score', 0) >= 3 and k.get('traffic_score', 0) >= 3,
    },
    {
        'role': '流量词',
        'layer_key': 'traffic',
        'usage': 'Search Terms/广告引流',
        'condition': lambda k: k.get('traffic_score', 0) >= 4 and k.get('conversion_score', 0) <= 2,
    },
]

# 流量大词特殊规则 (traffic-keyword-rules.md)
# Top 5% 搜索量 + relevance>=4 + traffic=5 + competition=1 + conversion>=4
TOP_KEYWORD_CONDITIONS = {
    'search_volume_percentile_max': 0.05,
    'relevance_min': 4,
    'traffic_eq': 5,
    'competition_eq': 1,
    'conversion_min': 4,
}


class KeywordLayering:
    """
    关键词分层与角色定义器
    每层按 total_score 降序排列
    """

    def __init__(self):
        self.layers = {
            'core': [],
            'scenario': [],
            'traffic': [],
            'test': [],
        }

    def classify(self, keyword_record: Dict) -> str:
        """
        对单个关键词进行分类
        Returns: '核心词' | '场景词' | '流量词' | '测试词'
        """
        r = keyword_record.get('relevance_score', 0)
        t = keyword_record.get('traffic_score', 0)
        v = keyword_record.get('conversion_score', 0)

        # 核心词: R>=4 AND V>=4
        if r >= 4 and v >= 4:
            return '核心词'
        # 场景词: R>=3 AND T>=3
        if r >= 3 and t >= 3:
            return '场景词'
        # 流量词: T>=4 AND V<=2
        if t >= 4 and v <= 2:
            return '流量词'
        # 其余 = 测试词
        return '测试词'

    def layer(self, scored_keywords: List[Dict]) -> Dict:
        """
        对打分后的关键词批量分层

        Args:
            scored_keywords: 阶段四的输出
                [{'keyword': str, 'relevance_score': int, 'traffic_score': int,
                  'competition_score': int, 'conversion_score': int, 'total_score': int, ...}, ...]

        Returns:
            {
                'statistics': {total, core: {count, pct, usage}, scenario: {...}, traffic: {...}, test: {...}},
                'layers': {'core': [...], 'scenario': [...], 'traffic': [...], 'test': [...]},
            }
        """
        # 重置
        self.layers = {'core': [], 'scenario': [], 'traffic': [], 'test': []}

        role_to_key = {'核心词': 'core', '场景词': 'scenario', '流量词': 'traffic', '测试词': 'test'}

        for k in scored_keywords:
            role = self.classify(k)
            layer_key = role_to_key[role]

            entry = {
                'keyword': k.get('keyword', ''),
                'assigned_role': role,
                'source_tags': k.get('source_tags', ['ASIN反查']),
                'relevance_score': k.get('relevance_score', 0),
                'traffic_score': k.get('traffic_score', 0),
                'competition_score': k.get('competition_score', 0),
                'conversion_score': k.get('conversion_score', 0),
                'total_score': k.get('total_score', 0),
                'search_volume': k.get('search_volume', 0),
            }
            self.layers[layer_key].append(entry)

        # 各层按总分降序排列
        for key in self.layers:
            self.layers[key].sort(key=lambda x: x['total_score'], reverse=True)

        # 统计
        total_layered = sum(len(v) for v in self.layers.values())
        core_count = len(self.layers['core'])
        scenario_count = len(self.layers['scenario'])
        traffic_count = len(self.layers['traffic'])
        test_count = len(self.layers['test'])

        def pct(count):
            return round(count / max(total_layered, 1) * 100, 1)

        statistics = {
            'total_keywords': len(scored_keywords),
            'total_layered': total_layered,
            'core': {
                'count': core_count,
                'pct': pct(core_count),
                'usage': 'Listing标题/五点必用',
            },
            'scenario': {
                'count': scenario_count,
                'pct': pct(scenario_count),
                'usage': 'A+页面/场景化文案',
            },
            'traffic': {
                'count': traffic_count,
                'pct': pct(traffic_count),
                'usage': 'Search Terms/广告引流',
            },
            'test': {
                'count': test_count,
                'pct': pct(test_count),
                'usage': '广告小预算测试',
            },
        }

        return {
            'statistics': statistics,
            'layers': self.layers,
        }

    # ============================================================
    # 流量大词识别 (traffic-keyword-rules.md)
    # ============================================================

    def identify_top_keywords(self,
                              scored_keywords: List[Dict],
                              all_volumes: List[int] = None,
                              category_root_keywords: List[str] = None) -> List[Dict]:
        """
        识别流量大词（Top Keywords）

        规则：
        - 搜索量 Top 5%
        - relevance_score >= 4
        - traffic_score = 5
        - competition_score = 1
        - conversion_score >= 4
        - 核心类目词可放宽

        Args:
            scored_keywords: 打分后的关键词
            all_volumes: 所有搜索量列表（用于计算分位数）
            category_root_keywords: 核心类目词列表（如 'party decorations', 'easter basket'）

        Returns:
            按 total_score 降序排列的流量大词列表
        """
        if not all_volumes:
            all_volumes = [k.get('search_volume', 0) for k in scored_keywords]

        # 计算 Top 5% 阈值
        sorted_volumes = sorted(set(all_volumes), reverse=True)
        top_5_pct_index = max(1, int(len(sorted_volumes) * 0.05))
        volume_threshold = sorted_volumes[top_5_pct_index - 1] if sorted_volumes else 0

        category_root_set = set(category_root_keywords or [])

        top_keywords = []
        for k in scored_keywords:
            kw = k.get('keyword', '')
            vol = k.get('search_volume', 0)
            rel = k.get('relevance_score', 0)
            traf = k.get('traffic_score', 0)
            comp = k.get('competition_score', 0)
            conv = k.get('conversion_score', 0)

            # 标准条件
            meets = (
                vol >= volume_threshold
                and rel >= 4
                and traf == 5
                and comp == 1
                and conv >= 4
            )

            # 核心类目词放宽条件：即使搜索量略低，也允许
            if not meets and kw in category_root_set:
                meets = rel >= 4 and traf >= 4 and comp <= 2 and conv >= 3

            if meets:
                top_keywords.append({
                    'keyword': kw,
                    'search_volume': vol,
                    'total_score': k.get('total_score', 0),
                    'relevance_score': rel,
                    'traffic_score': traf,
                    'competition_score': comp,
                    'conversion_score': conv,
                    'is_category_root': kw in category_root_set,
                })

        top_keywords.sort(key=lambda x: x['total_score'], reverse=True)
        return top_keywords


# ============================================================
# 命令行自测入口
# ============================================================

if __name__ == '__main__':
    print("=" * 60)
    print("keyword_layer.py — 自测试")
    print("=" * 60)

    # 模拟打分后的关键词
    scored = [
        {'keyword': 'party decorations', 'relevance_score': 5, 'traffic_score': 5, 'competition_score': 1, 'conversion_score': 5, 'total_score': 16, 'search_volume': 5000, 'source_tags': ['ASIN反查']},
        {'keyword': 'birthday banner set', 'relevance_score': 5, 'traffic_score': 4, 'competition_score': 3, 'conversion_score': 4, 'total_score': 16, 'search_volume': 3200, 'source_tags': ['ASIN反查']},
        {'keyword': 'kids party supplies', 'relevance_score': 4, 'traffic_score': 3, 'competition_score': 3, 'conversion_score': 4, 'total_score': 14, 'search_volume': 4500, 'source_tags': ['ASIN反查']},
        {'keyword': 'hanging lanterns decor', 'relevance_score': 3, 'traffic_score': 4, 'competition_score': 3, 'conversion_score': 5, 'total_score': 15, 'search_volume': 2800, 'source_tags': ['ASIN反查']},
        {'keyword': 'baby shower decorations', 'relevance_score': 3, 'traffic_score': 4, 'competition_score': 3, 'conversion_score': 4, 'total_score': 14, 'search_volume': 1800, 'source_tags': ['ASIN反查']},
        {'keyword': 'halloween decor set', 'relevance_score': 5, 'traffic_score': 5, 'competition_score': 1, 'conversion_score': 5, 'total_score': 16, 'search_volume': 3500, 'source_tags': ['ASIN反查']},
        {'keyword': 'party favors for kids', 'relevance_score': 2, 'traffic_score': 3, 'competition_score': 3, 'conversion_score': 3, 'total_score': 11, 'search_volume': 1600, 'source_tags': ['ASIN反查']},
        {'keyword': 'garden party supplies', 'relevance_score': 2, 'traffic_score': 2, 'competition_score': 5, 'conversion_score': 2, 'total_score': 11, 'search_volume': 800, 'source_tags': ['种子扩展']},
        {'keyword': 'craft kit', 'relevance_score': 1, 'traffic_score': 5, 'competition_score': 1, 'conversion_score': 2, 'total_score': 9, 'search_volume': 9000, 'source_tags': ['ASIN反查']},
        {'keyword': 'graduation decorations 2025', 'relevance_score': 3, 'traffic_score': 3, 'competition_score': 3, 'conversion_score': 3, 'total_score': 12, 'search_volume': 2200, 'source_tags': ['种子扩展']},
    ]

    layerer = KeywordLayering()
    result = layerer.layer(scored)

    print("\n[分层统计]")
    for role, stats in result['statistics'].items():
        if role in ('total_keywords', 'total_layered'):
            print(f"  {role}: {stats}")
        elif isinstance(stats, dict):
            print(f"  {role}: {stats['count']} 个 ({stats['pct']}%) — {stats['usage']}")

    for role_key, role_name in [('core', '核心词'), ('scenario', '场景词'), ('traffic', '流量词'), ('test', '测试词')]:
        print(f"\n[{role_name}] ({len(result['layers'][role_key])} 个)")
        for k in result['layers'][role_key]:
            print(f"  {k['keyword']} | 总分={k['total_score']} | R={k['relevance_score']}"
                  f" T={k['traffic_score']} C={k['competition_score']} V={k['conversion_score']}")

    # 测试流量大词识别
    print("\n[流量大词识别]")
    top_kws = layerer.identify_top_keywords(
        scored,
        category_root_keywords=['party decorations', 'halloween decor'],
    )
    for k in top_kws:
        flag = ' [类目词]' if k['is_category_root'] else ''
        print(f"  {k['keyword']} | 搜索量={k['search_volume']} | 总分={k['total_score']}{flag}")

    print("\n" + "=" * 60)
    print("自测试完成")
    print("=" * 60)
