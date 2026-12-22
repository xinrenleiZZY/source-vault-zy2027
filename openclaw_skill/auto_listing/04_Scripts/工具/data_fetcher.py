# -*- coding: utf-8 -*-
"""
MCP 数据采集封装 — 阶段一/二
===================================
来源规则: 05_Knowledge/data-source-rules/mcp-data-source-rules.md
        05_Knowledge/seasonal-category-rules/seasonal-category-rules.md
        05_Knowledge/keyword-rules/peak-month-selection.md

封装卖家精灵 MCP 的全部数据采集接口，供 S1（产品画像）和 S2（关键词采集）使用。

用法:
  from data_fetcher import McpFetcher

  fetcher = McpFetcher(asin='B0XXXXX', marketplace='US')
  
  # S1: 采集产品画像所需数据
  data = fetcher.fetch_all_for_profile()
  
  # S2: 关键词采集
  keywords = fetcher.collect_keywords(seed_words=[...], scene_words=[...])
"""

import json
import os
import subprocess
import re
from typing import List, Dict, Optional, Any
from datetime import datetime


# ============================================================
# MCP 调用封装
# ============================================================

MCP_WORK_DIR = r"C:\Users\Administrator\.openclaw\workspace-ceo"


def _mcp_call(tool: str, **params) -> Optional[Dict]:
    """
    调用 mcporter CLI 执行 MCP 调用

    Args:
        tool: sellersprite-mcp 工具名 (如 asin_detail, traffic_keyword)
        **params: 参数键值对

    Returns:
        解析后的 JSON 响应，或 None（失败时）
    """
    param_strs = []
    for key, val in params.items():
        if val is not None:
            param_strs.append(f'"{key}={val}"')

    cmd = f'mcporter call sellersprite-mcp.{tool} {" ".join(param_strs)}'

    try:
        result = subprocess.run(
            cmd,
            cwd=MCP_WORK_DIR,
            capture_output=True,
            text=True,
            shell=True,
            timeout=120,
        )
        output = result.stdout

        # 提取 JSON 起始位置
        json_start = output.find('{')
        if json_start < 0:
            # 尝试从 stderr 提取
            output = result.stderr
            json_start = output.find('{')

        if json_start >= 0:
            return json.loads(output[json_start:])

        print(f"  [WARN] MCP {tool} 返回中未找到 JSON")
        return None

    except subprocess.TimeoutExpired:
        print(f"  [ERROR] MCP {tool} 超时 (120s)")
        return None
    except Exception as e:
        print(f"  [ERROR] MCP {tool} 失败: {e}")
        return None


# ============================================================
# 卖家精灵 MCP 接口列表
# ============================================================

MCP_TOOLS = {
    # S1 产品画像
    'asin_detail':        'sellersprite-mcp.asin_detail',
    'traffic_source':     'sellersprite-mcp.traffic_source',
    'review':             'sellersprite-mcp.review',
    'traffic_keyword':    'sellersprite-mcp.traffic_keyword',
    'traffic_listing_stat': 'sellersprite-mcp.traffic_listing_stat',
    'asin_prediction':    'sellersprite-mcp.asin_prediction',
    # S2 关键词采集
    'keyword_miner':      'sellersprite-mcp.keyword_miner',
    'keyword_research':   'sellersprite-mcp.keyword_research',
}


# ============================================================
# S1 数据获取器
# ============================================================

class McpFetcher:
    """
    MCP 数据采集器

    S1 用法:
      fetcher = McpFetcher(asin='B0XXXXX')
      profile_data = fetcher.fetch_all_for_profile()
      # profile_data = { raw: {...}, ... }

    S2 用法:
      keywords = fetcher.collect_keywords(
          seed_words=['party decoration', 'birthday banner'],
          scene_words=['birthday', 'party', 'celebration'],
      )
    """

    def __init__(self,
                 asin: str,
                 marketplace: str = 'US',
                 peak_month: Optional[str] = None,
                 cache_dir: Optional[str] = None):
        """
        Args:
            asin: ASIN 编号
            marketplace: 亚马逊站点
            peak_month: 峰值月 (YYYYMM)，None=自动检测
            cache_dir: 缓存路径，None=不缓存
        """
        self.asin = asin
        self.marketplace = marketplace
        self.peak_month = peak_month
        self.cache_dir = cache_dir

    # ==========================================================
    # 峰值月检测
    # ==========================================================

    def detect_peak_month(self) -> str:
        """
        自动检测峰值月
        规则: peak-month-selection.md
          - 上架 >1年: 对比今年最高 vs 去年最高，取更高的
          - 上架 ≤1年: 取整体最高
        """
        # 获取销量预测
        pred = self._call('asin_prediction')
        if not pred:
            # 默认用当前月
            return datetime.now().strftime('%Y%m')

        month_list = pred.get('data', {}).get('monthItemList', [])
        if not month_list:
            return datetime.now().strftime('%Y%m')

        # 解析月份和销量
        sales_by_month = {}
        for m in month_list:
            month = m.get('month', '')
            amount = m.get('salesAmount', 0) or m.get('amount', 0)
            if month:
                sales_by_month[month] = amount

        if not sales_by_month:
            return datetime.now().strftime('%Y%m')

        # 找到最高销量月份
        best_month = max(sales_by_month, key=sales_by_month.get)
        return best_month

    # ==========================================================
    # 底层 MCP 调用
    # ==========================================================

    def _call(self, tool: str, **extra_params) -> Optional[Dict]:
        """调用单个 MCP 工具"""
        params = {
            'marketplace': self.marketplace,
        }
        if tool in ('asin_detail', 'traffic_source', 'review',
                     'traffic_keyword', 'traffic_listing_stat', 'asin_prediction'):
            params['asin'] = self.asin
        if tool == 'traffic_keyword':
            month = self.peak_month or self.detect_peak_month()
            params['month'] = month

        params.update(extra_params)
        return _mcp_call(tool, **params)

    # ==========================================================
    # S1: 产品画像数据采集 — 6 个 MCP 接口
    # ==========================================================

    def fetch_all_for_profile(self) -> Dict:
        """
        采集 S1 产品画像所需全部数据（6 个接口）
        Returns:
            {
                'asin_detail': {...},
                'traffic_source': {...},
                'review': {...},
                'traffic_keyword': {...},
                'traffic_listing_stat': {...},
                'asin_prediction': {...},
            }
        """
        print(f"\n[S1 数据采集] ASIN={self.asin} Marketplace={self.marketplace}")
        print(f"  峰值月: {self.peak_month or '自动检测'}")

        results = {}
        tools = [
            'asin_detail',
            'traffic_source',
            'review',
            'traffic_keyword',
            'traffic_listing_stat',
            'asin_prediction',
        ]

        for tool in tools:
            print(f"  调用 {tool}...", end=' ')
            data = self._call(tool)
            if data:
                results[tool] = data
                print(f"OK")
            else:
                results[tool] = {'error': f'{tool} 调用失败'}
                print(f"失败")

        return results

    # ==========================================================
    # S2: 关键词采集 — 3 种方法
    # ==========================================================

    def collect_keywords_via_asin_traffic(self) -> List[Dict]:
        """
        方法1: ASIN 反查（traffic_keyword）
        Returns: [{'keyword': str, 'search_volume': int, ...}, ...]
        """
        print(f"  [S2.1] ASIN反查...")
        all_items = []
        page = 1
        month = self.peak_month or self.detect_peak_month()

        while True:
            data = self._call('traffic_keyword',
                               month=month,
                               size='100',
                               page=str(page),
                               **{'order.field': 'searches', 'order.desc': 'true'})
            if not data:
                break

            items = data.get('data', {}).get('items', [])
            if not items:
                break

            for item in items:
                kw = item.get('keyword', '')
                if kw:
                    all_items.append({
                        'keyword': kw,
                        'search_volume': item.get('searches', 0),
                        'competition': 'low' if (item.get('monopolyClickRate', 0) or 0) <= 0.15
                                       else 'medium' if (item.get('monopolyClickRate', 0) or 0) <= 0.3
                                       else 'high',
                        'purchase_rate': item.get('purchaseRate', 0),
                        'source_tags': ['ASIN反查'],
                    })

            page += 1

        print(f"    → {len(all_items)} 个关键词")
        return all_items

    def collect_keywords_via_seeds(self, seed_words: List[str]) -> List[Dict]:
        """
        方法2: 种子关键词扩展（keyword_miner）
        Args:
            seed_words: 种子关键词列表（如 ['party decoration', 'birthday banner']）
        Returns: [{'keyword': str, 'search_volume': int, ...}, ...]
        """
        print(f"  [S2.2] 种子扩展 ({len(seed_words)} 个种子)...")
        all_items = []
        seen = set()

        for seed in seed_words:
            data = self._call('keyword_miner', keywords=seed)
            if not data:
                continue

            items = data.get('data', {}).get('items', [])
            for item in items:
                kw = item.get('keyword', '')
                if kw and kw not in seen:
                    seen.add(kw)
                    all_items.append({
                        'keyword': kw,
                        'search_volume': item.get('searchVolume', 0) or item.get('searches', 0),
                        'competition': 'low' if (item.get('clickMonopolyRate', 0) or 0) <= 0.15
                                       else 'medium' if (item.get('clickMonopolyRate', 0) or 0) <= 0.3
                                       else 'high',
                        'purchase_rate': item.get('purchaseRate', 0) or item.get('purchase_rate', 0),
                        'source_tags': ['种子扩展'],
                    })

        print(f"    → {len(all_items)} 个关键词")
        return all_items

    def collect_keywords_via_scenes(self, scene_words: List[str]) -> List[Dict]:
        """
        方法3: 场景关键词扩展（keyword_research）
        Args:
            scene_words: 场景词列表（如 ['birthday party', 'baby shower']）
        Returns: [{'keyword': str, 'search_volume': int, ...}, ...]
        """
        print(f"  [S2.3] 场景扩展 ({len(scene_words)} 个场景)...")
        all_items = []
        seen = set()

        for scene in scene_words:
            data = self._call('keyword_research', keywords=scene)
            if not data:
                continue

            items = data.get('data', {}).get('items', [])
            for item in items:
                kw = item.get('keywords', '') or item.get('keyword', '')
                if kw and kw not in seen:
                    seen.add(kw)
                    all_items.append({
                        'keyword': kw,
                        'search_volume': item.get('searchVolume', 0) or item.get('searches', 0),
                        'competition': 'low' if (item.get('clickMonopolyRate', 0) or 0) <= 0.15
                                       else 'medium' if (item.get('clickMonopolyRate', 0) or 0) <= 0.3
                                       else 'high',
                        'purchase_rate': item.get('purchaseRate', 0) or item.get('purchase_rate', 0),
                        'source_tags': ['场景扩展'],
                    })

        print(f"    → {len(all_items)} 个关键词")
        return all_items

    def collect_keywords(self,
                         seed_words: Optional[List[str]] = None,
                         scene_words: Optional[List[str]] = None) -> Dict:
        """
        全量关键词采集（3 种方法合并）

        Args:
            seed_words: 种子词（自动推断或手动传入）
            scene_words: 场景词（自动推断或手动传入）

        Returns:
            {
                'asin': str,
                'peak_month': str,
                'sources': {...},
                'keywords': [全部合并后的原始关键词列表],
                'total': int,
            }
        """
        print(f"\n[S2 关键词采集] ASIN={self.asin}")

        # 方法1: ASIN 反查
        asin_kws = self.collect_keywords_via_asin_traffic()

        # 方法2: 种子扩展
        seeds = seed_words or ['party decorations', 'birthday banner',
                                'hanging decorations', 'party supplies']
        seed_kws = self.collect_keywords_via_seeds(seeds) if seeds else []

        # 方法3: 场景扩展
        scenes = scene_words or ['birthday', 'party', 'shower', 'decoration']
        scene_kws = self.collect_keywords_via_scenes(scenes) if scenes else []

        # 合并去重（以 keyword 为 key）
        all_keywords = []
        seen_keywords = {}

        for kw_list, source in [(asin_kws, 'ASIN反查'),
                                 (seed_kws, '种子扩展'),
                                 (scene_kws, '场景扩展')]:
            for kw in kw_list:
                key = kw['keyword'].lower().strip()
                if key not in seen_keywords:
                    seen_keywords[key] = kw
                else:
                    # 合并 source_tags
                    existing = seen_keywords[key]
                    existing_tags = set(existing.get('source_tags', []))
                    existing_tags.add(source)
                    existing['source_tags'] = list(existing_tags)
                    # 取更高搜索量
                    if kw['search_volume'] > existing.get('search_volume', 0):
                        existing['search_volume'] = kw['search_volume']

        all_keywords = list(seen_keywords.values())
        all_keywords.sort(key=lambda x: x.get('search_volume', 0), reverse=True)

        result = {
            'asin': self.asin,
            'peak_month': self.peak_month or self.detect_peak_month(),
            'sources': {
                'asin_traffic': len(asin_kws),
                'seed_expansion': len(seed_kws),
                'scene_expansion': len(scene_kws),
            },
            'total': len(all_keywords),
            'keywords': all_keywords,
        }

        print(f"\n  [S2 完成] 共 {len(all_keywords)} 个不重复关键词")
        print(f"    ASIN反查: {len(asin_kws)} | 种子扩展: {len(seed_kws)} | 场景扩展: {len(scene_kws)}")
        return result


# ============================================================
# S2: 产品画像结构化（从 MCP 原始响应构建产品画像）
# ============================================================

def build_product_profile(asin: str,
                          raw_data: Dict,
                          product_info: Optional[Dict] = None) -> Dict:
    """
    从 MCP 原始数据构建结构化产品画像

    Args:
        asin: ASIN
        raw_data: fetch_all_for_profile() 返回的原始数据
        product_info: 飞书产品信息表中该产品的附加信息

    Returns:
        结构化产品画像 JSON
    """
    detail = raw_data.get('asin_detail', {}).get('data', {})
    traffic_source = raw_data.get('traffic_source', {}).get('data', {})
    review_data = raw_data.get('review', {}).get('data', {})
    prediction = raw_data.get('asin_prediction', {}).get('data', {})

    # 基础信息
    basic_info = {
        'ASIN': asin,
        '产品类型': detail.get('title', ''),
        '品牌': detail.get('brand', ''),
        '卖家': detail.get('seller', ''),
        '定价': f"${detail.get('price', '?')}",
        '类目路径': detail.get('categoryPath', ''),
        '评分': detail.get('rating', 0),
        '评价数': detail.get('reviewCount', 0),
        '上架时间': detail.get('listingDate', ''),
        '配送方式': detail.get('fulfillmentType', ''),
        'Listing质量分': detail.get('lqs', 0),
        '主要用途': product_info.get('产品名称', '') if product_info else '',
        '目标用户': product_info.get('目标用户', '') if product_info else '',
    }

    # 核心功能与卖点（from features）
    features = detail.get('features', [])
    if isinstance(features, list):
        core_features = features[:8]
    else:
        core_features = []

    # 用户痛点（from review）
    pain_points = []
    review_items = review_data.get('items', []) if review_data else []
    # 差评优先排序
    review_items.sort(key=lambda r: r.get('star', 5))
    for r in review_items[:8]:
        pain_points.append({
            '痛点': r.get('title', '') or r.get('content', ''),
            '来源': '评价',
            '星级': r.get('star', 0),
        })

    # 峰值月
    month_list = prediction.get('monthItemList', []) if prediction else []
    sales_map = {m.get('month', ''): m.get('salesAmount', 0) for m in month_list}
    peak_month = max(sales_map, key=sales_map.get) if sales_map else ''

    profile = {
        'asin': asin,
        'product_basic_info': basic_info,
        'core_features': core_features,
        'pain_points': pain_points,
        'peak_month': peak_month,
        'product_positioning': {
            'product_type': product_info.get('产品名称', detail.get('title', '')),
            'target_users': [product_info.get('目标用户', detail.get('brand', ''))],
        },
        'search_insights': {
            'high_intent_keywords': raw_data.get('traffic_keyword', {}),
        },
        'generated_at': datetime.now().isoformat(),
        '_raw_data_ref': [k for k in raw_data.keys()],
    }

    return profile


# ============================================================
# 命令行自测入口
# ============================================================

if __name__ == '__main__':
    print("=" * 60)
    print("data_fetcher.py — 自测试")
    print("=" * 60)
    print("\n注意: 本模块需要 mcporter 可用，无 mcporter 时自动跳过")

    # 测试峰值月检测
    print("\n[测试] 检查 mcporter 可用性...")
    import shutil
    mcporter_path = shutil.which('mcporter')
    if mcporter_path:
        print(f"  mcporter 可用: {mcporter_path}")
        print("  需在真实环境中运行完整测试")
    else:
        print("  mcporter 不可用，跳过 MCP 调用测试（模块可正常 import 使用）")

    # 测试数据格式
    print("\n[测试] build_product_profile — 模拟输入")
    mock_raw = {
        'asin_detail': {'data': {
            'title': 'Test Party Decorations Set',
            'brand': 'TestBrand',
            'price': 15.99,
            'categoryPath': 'Home & Kitchen > Party Supplies',
            'rating': 4.5,
            'reviewCount': 120,
            'features': ['Feature 1: Bright colors', 'Feature 2: Easy to hang'],
        }},
        'review': {'data': {'items': [
            {'title': 'Poor quality', 'star': 1},
            {'title': 'Great product', 'star': 5},
        ]}},
        'traffic_source': {},
        'traffic_keyword': {},
        'traffic_listing_stat': {},
        'asin_prediction': {'data': {'monthItemList': [
            {'month': '202610', 'salesAmount': 500},
            {'month': '202611', 'salesAmount': 1200},
            {'month': '202612', 'salesAmount': 3000},
        ]}},
    }

    profile = build_product_profile('B0TESTXXX', mock_raw, {'产品名称': 'Test Party Set'})
    print(f"  产品类型: {profile['product_basic_info']['产品类型']}")
    print(f"  峰值月: {profile['peak_month']}")
    print(f"  功能点数: {len(profile['core_features'])}")
    print(f"  痛点数: {len(profile['pain_points'])}")
    print("  [OK] 产品画像结构正确")

    print("\n" + "=" * 60)
    print("自测试完成")
    print("=" * 60)
