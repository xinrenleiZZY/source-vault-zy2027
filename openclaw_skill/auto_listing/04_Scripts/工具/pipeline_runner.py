# -*- coding: utf-8 -*-
"""
流水线编排器 v2 — 完整 S1~S8 一体化编排
=================================================
来源规则: 05_Knowledge/process-rules/
  - main-session-only-full-pipeline.md
  - stage-self-check-rules.md

整合全部模块:
  - data_fetcher.py    → McpFetcher (S1/S2 数据采集)
  - keyword_cleaner.py → KeywordCleaner (S3 关键词清洗)
  - keyword_scorer.py  → KeywordScorer (S4 关键词打分)
  - keyword_layer.py   → KeywordLayering (S5 关键词分层)
  - ad_keyword_gen.py  → AdKeywordGenerator (S6 广告关键词)
  - listing_gen.py     → ListingGenerator (S7 Listing生成)
  - report_gen.py      → ReportGenerator (S8 交付报告)
  - text_validator.py  → ListingGate (QA Gate)

用法:
  # 全自动流水线
  python pipeline_runner.py B0F7LLV8B7 B0DP2FLFKM

  # 指定产品和路径
  python pipeline_runner.py B0F7LLV8B7 --base-dir E:/ZY2026/auto_listing

  # 跳过某些阶段
  python pipeline_runner.py B0F7LLV8B7 --skip 1 2

  # 作为模块调用
  from pipeline_runner import PipelineRunner
  runner = PipelineRunner(asins=['B0F7LLV8B7'])
  results = runner.run_all()
"""

import os
import sys
import json
import time
import argparse
from typing import List, Dict, Optional, Any
from datetime import datetime

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_fetcher import McpFetcher, build_product_profile
from keyword_cleaner import KeywordCleaner
from keyword_scorer import KeywordScorer
from keyword_layer import KeywordLayering
from ad_keyword_gen import AdKeywordGenerator
from listing_gen import ListingGenerator
from report_gen import ReportGenerator
from text_validator import (
    ForbiddenWordsReplacer,
    TitleValidator,
    BulletValidator,
    CharacterLimitChecker,
    SearchTermsValidator,
    ListingGate,
)


# ============================================================
# 路径管理
# ============================================================

class ProjectPaths:
    """项目路径管理"""

    def __init__(self, base_dir: str = None):
        if base_dir is None:
            self.base_dir = os.path.dirname(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__))))
        else:
            self.base_dir = base_dir

        self.processing_dir = os.path.join(self.base_dir, '02_Processing')
        self.output_dir = os.path.join(self.base_dir, '06_Output')
        self.input_dir = os.path.join(self.base_dir, '01_Input')

    def asin_dir(self, asin: str) -> str:
        path = os.path.join(self.processing_dir, asin)
        os.makedirs(path, exist_ok=True)
        return path

    def output_docx_dir(self) -> str:
        path = os.path.join(self.output_dir, 'docx')
        os.makedirs(path, exist_ok=True)
        return path

    def output_xlsx_dir(self) -> str:
        path = os.path.join(self.output_dir, 'xlsx')
        os.makedirs(path, exist_ok=True)
        return path


# ============================================================
# 流水线编排器
# ============================================================

class PipelineRunner:
    """
    自动写listing完整流水线 (S1~S8)

    设计原则:
      - 逐产品、逐阶段串行执行
      - 每阶段完成后执行自检
      - 自检不通过则报错，不进入下一阶段
    """

    def __init__(self,
                 asins: List[str],
                 marketplace: str = 'US',
                 peak_month: Optional[str] = None,
                 base_dir: Optional[str] = None,
                 skip_stages: Optional[List[int]] = None,
                 product_info_map: Optional[Dict[str, Dict]] = None,
                 seed_words: Optional[List[str]] = None,
                 scene_words: Optional[List[str]] = None):
        """
        Args:
            asins: ASIN 列表（逐产品执行）
            marketplace: 亚马逊站点
            peak_month: 峰值月 (YYYYMM)
            base_dir: auto_listing 根目录
            skip_stages: 跳过的阶段编号
            product_info_map: {ASIN: {产品名称, 运营, 核心关键词, ...}} 飞书产品信息
            seed_words: 种子词列表（S2）
            scene_words: 场景词列表（S2）
        """
        self.asins = asins
        self.marketplace = marketplace
        self.peak_month = peak_month
        self.paths = ProjectPaths(base_dir)
        self.skip_stages = skip_stages or []
        self.product_info_map = product_info_map or {}
        self.seed_words = seed_words
        self.scene_words = scene_words

        # 工具实例
        self.gate = ListingGate()

        # 运行日志
        self.run_log: Dict[str, Any] = {
            'started_at': datetime.now().isoformat(),
            'asins': asins,
            'marketplace': marketplace,
            'results': {},
        }

    # ==========================================================
    # 日志
    # ==========================================================

    def _log(self, msg: str, level: str = 'INFO'):
        ts = datetime.now().strftime('%H:%M:%S')
        prefix = {'INFO': ' ', 'WARN': '!', 'ERROR': 'X', 'OK': '√', 'HEADER': '='}.get(level, ' ')
        print(f"[{ts}] {prefix} {msg}")

    # ==========================================================
    # 文件 IO
    # ==========================================================

    def _load_json(self, filepath: str) -> Optional[Any]:
        if not os.path.exists(filepath):
            self._log(f"文件不存在: {filepath}", 'WARN')
            return None
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            self._log(f"加载失败: {filepath} — {e}", 'ERROR')
            return None

    def _save_json(self, filepath: str, data: Any):
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # ==========================================================
    # S1: 产品画像
    # ==========================================================

    def run_stage1(self, asin: str) -> Dict:
        """S1: 数据采集 + 产品画像"""
        self._log(f"S1 数据采集 [{asin}]")
        asin_dir = self.paths.asin_dir(asin)
        product_info = self.product_info_map.get(asin, {})

        # MCP 数据采集
        fetcher = McpFetcher(
            asin=asin,
            marketplace=self.marketplace,
            peak_month=self.peak_month,
        )

        raw_data = fetcher.fetch_all_for_profile()

        # 保存原始数据
        for tool_name, data in raw_data.items():
            raw_path = os.path.join(asin_dir, f'{tool_name}_raw.json')
            self._save_json(raw_path, data)

        # 构建结构化画像
        profile = build_product_profile(asin, raw_data, product_info)

        # 保存画像
        profile_path = os.path.join(asin_dir, 'product_profile.json')
        self._save_json(profile_path, profile)

        self._log(f"S1 完成: 产品画像已生成 ({len(raw_data)} 个数据源)", 'OK')

        return {'status': 'completed', 'sources': list(raw_data.keys()), 'profile': profile}

    # ==========================================================
    # S2: 关键词采集
    # ==========================================================

    def run_stage2(self, asin: str) -> Dict:
        """S2: 3 种方法关键词采集"""
        self._log(f"S2 关键词采集 [{asin}]")
        asin_dir = self.paths.asin_dir(asin)

        # 读取产品画像（获取种子词/场景词）
        profile_path = os.path.join(asin_dir, 'product_profile.json')
        profile = self._load_json(profile_path)
        product_info = self.product_info_map.get(asin, {})

        # 从产品信息推断种子词和场景词
        core_kw = product_info.get('核心关键词', '')
        seed_words = self.seed_words
        if not seed_words:
            if core_kw:
                seed_words = [core_kw, f'{core_kw} set', f'{core_kw} decorations']
            else:
                seed_words = ['party decorations', 'birthday banner', 'party supplies']

        scene_words = self.scene_words
        if not scene_words:
            scene_words = ['birthday', 'party', 'shower', 'decoration', 'celebration']

        # 采集
        fetcher = McpFetcher(
            asin=asin,
            marketplace=self.marketplace,
            peak_month=self.peak_month or profile.get('peak_month'),
        )
        result = fetcher.collect_keywords(
            seed_words=seed_words,
            scene_words=scene_words,
        )

        # 保存
        raw_path = os.path.join(asin_dir, 'keywords_raw.json')
        self._save_json(raw_path, result)

        self._log(f"S2 完成: {result['total']} 个关键词 (ASIN反查:{result['sources']['asin_traffic']}"
                  f" 种子:{result['sources']['seed_expansion']} 场景:{result['sources']['scene_expansion']})", 'OK')

        return {'status': 'completed', 'total': result['total'], 'sources': result['sources']}

    # ==========================================================
    # S3: 关键词清洗
    # ==========================================================

    def run_stage3(self, asin: str) -> Dict:
        """S3: 关键词清洗（归一化→去重→无关剔除）"""
        self._log(f"S3 关键词清洗 [{asin}]")
        asin_dir = self.paths.asin_dir(asin)

        raw_path = os.path.join(asin_dir, 'keywords_raw.json')
        raw_data = self._load_json(raw_path)
        if not raw_data:
            return {'status': 'skipped', 'reason': 'missing keywords_raw.json'}

        keywords = raw_data.get('keywords', raw_data.get('items', []))

        # 归一化字段名: searches → search_volume
        normalized_kws = []
        for k in keywords:
            kw = k.get('keyword', '')
            if not kw:
                continue
            sv = k.get('search_volume', k.get('searches', 0))
            comp = k.get('competition', k.get('competition_label', 'unknown'))
            # 从 monopoly_click_rate 推断竞争度
            if comp == 'unknown' and 'monopoly_click_rate' in k:
                mcr = k.get('monopoly_click_rate', 0) or 0
                comp = 'low' if mcr <= 0.15 else 'medium' if mcr <= 0.3 else 'high'
            st = k.get('source_tags', k.get('sources', ['ASIN反查']))
            normalized_kws.append({
                'keyword': kw,
                'search_volume': sv,
                'competition': comp,
                'source_tags': st,
            })

        if not normalized_kws:
            return {'status': 'skipped', 'reason': 'no keywords found'}

        # 使用归一化后的关键词列表
        keywords = normalized_kws

        profile_path = os.path.join(asin_dir, 'product_profile.json')
        profile = self._load_json(profile_path)

        cleaner = KeywordCleaner(product_profile=profile)
        result = cleaner.clean(keywords, top_n=150)

        clean_path = os.path.join(asin_dir, 'keywords_clean.json')
        self._save_json(clean_path, result)

        stats = result.get('statistics', {})
        self._log(f"S3 完成: {stats.get('deduped_count', 0)}去重 → "
                  f"{stats.get('cleaned_keyword_count', 0)}保留", 'OK')

        return {'status': 'completed', 'statistics': stats}

    # ==========================================================
    # S4: 关键词打分
    # ==========================================================

    def run_stage4(self, asin: str) -> Dict:
        """S4: 四维打分"""
        self._log(f"S4 关键词打分 [{asin}]")
        asin_dir = self.paths.asin_dir(asin)

        clean_path = os.path.join(asin_dir, 'keywords_clean.json')
        clean_data = self._load_json(clean_path)
        if not clean_data:
            return {'status': 'skipped', 'reason': 'missing keywords_clean.json'}

        keyword_pool = clean_data.get('clean_keyword_pool', [])

        profile_path = os.path.join(asin_dir, 'product_profile.json')
        profile = self._load_json(profile_path)

        scorer = KeywordScorer(product_profile=profile)
        result = scorer.score(keyword_pool)

        scored_path = os.path.join(asin_dir, 'keywords_scored.json')
        self._save_json(scored_path, result)

        stats = result.get('statistics', {})
        self._log(f"S4 完成: {stats.get('total_keywords', 0)} 个已打分"
                  f" (均分={stats.get('avg_total', '?')})", 'OK')

        return {'status': 'completed', 'statistics': stats}

    # ==========================================================
    # S5: 关键词分层
    # ==========================================================

    def run_stage5(self, asin: str) -> Dict:
        """S5: 关键词分层"""
        self._log(f"S5 关键词分层 [{asin}]")
        asin_dir = self.paths.asin_dir(asin)

        scored_path = os.path.join(asin_dir, 'keywords_scored.json')
        scored_data = self._load_json(scored_path)
        if not scored_data:
            return {'status': 'skipped', 'reason': 'missing keywords_scored.json'}

        scored_list = scored_data.get('scored_keywords', [])

        layerer = KeywordLayering()
        result = layerer.layer(scored_list)

        # 流量大词识别
        all_volumes = [k.get('search_volume', 0) for k in scored_list]
        top_keywords = layerer.identify_top_keywords(scored_list, all_volumes)
        if top_keywords:
            result['top_keywords'] = top_keywords

        layered_path = os.path.join(asin_dir, 'keywords_layered.json')
        self._save_json(layered_path, result)

        stats = result.get('statistics', {})
        self._log(f"S5 完成: 核心={stats.get('core', {}).get('count', 0)}"
                  f" 场景={stats.get('scenario', {}).get('count', 0)}"
                  f" 流量={stats.get('traffic', {}).get('count', 0)}"
                  f" 测试={stats.get('test', {}).get('count', 0)}", 'OK')

        return {'status': 'completed', 'statistics': stats}

    # ==========================================================
    # S6: 广告关键词
    # ==========================================================

    def run_stage6(self, asin: str) -> Dict:
        """S6: 广告关键词 Excel"""
        self._log(f"S6 广告关键词 [{asin}]")
        asin_dir = self.paths.asin_dir(asin)

        layered = self._load_json(os.path.join(asin_dir, 'keywords_layered.json'))
        scored = self._load_json(os.path.join(asin_dir, 'keywords_scored.json'))
        profile = self._load_json(os.path.join(asin_dir, 'product_profile.json'))

        if not layered:
            return {'status': 'skipped', 'reason': 'missing keywords_layered.json'}

        product_info = self.product_info_map.get(asin, {})
        product_name = product_info.get('产品名称', '产品')
        operator = product_info.get('运营', '')

        gen = AdKeywordGenerator(
            product_name=product_name,
            operator=operator,
            asin=asin,
            category_avg_bid=None,
        )

        data = gen.generate(layered, scored, profile)

        # 保存 xlsx
        output_dir = self.paths.output_xlsx_dir()
        xlsx_path = os.path.join(output_dir, data['filename'])
        gen.to_xlsx(data, xlsx_path)

        # 也保存一份 JSON 供后续引用
        json_path = os.path.join(asin_dir, 'ad_keywords_data.json')
        self._save_json(json_path, data)

        self._log(f"S6 完成: {data['total']} 个关键词 | 竞价 {data['bid_range']}", 'OK')

        return {'status': 'completed', 'stats': data['stats'], 'total': data['total'],
                'file': xlsx_path}

    # ==========================================================
    # S7: Listing 生成
    # ==========================================================

    def run_stage7(self, asin: str) -> Dict:
        """S7: Listing 生成"""
        self._log(f"S7 Listing生成 [{asin}]")
        asin_dir = self.paths.asin_dir(asin)

        layered = self._load_json(os.path.join(asin_dir, 'keywords_layered.json'))
        profile = self._load_json(os.path.join(asin_dir, 'product_profile.json'))

        if not layered:
            return {'status': 'skipped', 'reason': 'missing keywords_layered.json'}

        product_info = self.product_info_map.get(asin, {})

        gen = ListingGenerator(
            layered_data=layered,
            profile=profile,
            product_info=product_info,
        )
        result = gen.generate()

        # 保存
        draft_path = os.path.join(asin_dir, 'listing_draft.json')
        self._save_json(draft_path, result)

        self._log(f"S7 完成: 标题={len(result['title'])}字符"
                  f" 五点={len(result['bullets'])}条"
                  f" SearchTerms={len(result['search_terms'][0].encode('utf-8'))}字节", 'OK')

        return {'status': 'completed', 'listing': result}

    # ==========================================================
    # S8: 交付报告
    # ==========================================================

    def run_stage8(self, asin: str) -> Dict:
        """S8: 交付报告 docx"""
        self._log(f"S8 交付报告 [{asin}]")
        asin_dir = self.paths.asin_dir(asin)

        listing = self._load_json(os.path.join(asin_dir, 'listing_draft.json'))
        if not listing:
            return {'status': 'skipped', 'reason': 'missing listing_draft.json'}

        product_info = self.product_info_map.get(asin, {})
        profile = self._load_json(os.path.join(asin_dir, 'product_profile.json'))
        layered = self._load_json(os.path.join(asin_dir, 'keywords_layered.json'))

        product_name = product_info.get('产品名称', '产品')
        operator = product_info.get('运营', '')

        # QA Gate: 检查禁用词
        replacer = ForbiddenWordsReplacer()
        all_listing_text = listing.get('title', '') + ' '.join(listing.get('bullets', []))
        forbidden_remaining = replacer.check_all(all_listing_text)

        # 关键词统计
        keyword_stats = layered.get('statistics', {}) if layered else {}

        gen = ReportGenerator(
            listing_data=listing,
            product_info=product_info,
            profile=profile,
            keyword_stats=keyword_stats,
            asin=asin,
            product_name=product_name,
            operator=operator,
            forbid_words_check=forbidden_remaining,
        )

        report_data = gen.generate()

        # 生成 docx
        output_path = os.path.join(
            self.paths.output_docx_dir(),
            f'listing交付报告-{asin}-{product_name}-{operator}.docx'
        )
        gen.to_docx(report_data, output_path)

        # 保存 JSON 版本
        json_path = os.path.join(asin_dir, 'delivery_report.json')
        self._save_json(json_path, report_data)

        self._log(f"S8 完成: {output_path}", 'OK')
        if forbidden_remaining:
            self._log(f"  禁用词残留: {len(forbidden_remaining)} 个 — {', '.join(forbidden_remaining)}", 'WARN')

        return {'status': 'completed', 'file': output_path,
                'forbidden_remaining': forbidden_remaining}

    # ==========================================================
    # QA Gate
    # ==========================================================

    def run_qa_gate(self, asin: str) -> Dict:
        """QA Gate — 对 Listing 草稿做规则检查"""
        self._log(f"QA Gate [{asin}]")
        asin_dir = self.paths.asin_dir(asin)

        draft_path = os.path.join(asin_dir, 'listing_draft.json')
        draft = self._load_json(draft_path)
        if not draft:
            return {'status': 'skipped', 'reason': 'missing listing_draft'}

        title = draft.get('title', '')
        bullets = draft.get('bullets', draft.get('bullet_points', []))
        search_terms = draft.get('search_terms', [''])[0] if draft.get('search_terms') else ''

        report = self.gate.check_all(
            title=title,
            bullets=bullets,
            search_terms=search_terms,
            title_rule='standard',
        )

        gate_path = os.path.join(asin_dir, 'qa_gate_report.json')
        self._save_json(gate_path, report)

        if report['passed']:
            self._log(f"QA Gate: 通过 (0 错误)", 'OK')
        else:
            self._log(f"QA Gate: {report['error_count']} 个错误", 'WARN')
            for err in report['errors'][:5]:
                self._log(f"  - {err}", 'WARN')

        return {'status': 'completed' if report['passed'] else 'warnings', 'report': report}

    # ==========================================================
    # 单个 ASIN 完整流水线
    # ==========================================================

    def run_single_asin(self, asin: str) -> Dict:
        """对单个 ASIN 执行 S1~S8"""
        self._log(f"{'=' * 50}", 'HEADER')
        self._log(f"开始处理: {asin}", 'HEADER')
        self._log(f"{'=' * 50}", 'HEADER')

        stages = [
            (1, 'profile', self.run_stage1),
            (2, 'keywords_raw', self.run_stage2),
            (3, 'keywords_clean', self.run_stage3),
            (4, 'keywords_scored', self.run_stage4),
            (5, 'keywords_layered', self.run_stage5),
            (6, 'ad_keywords', self.run_stage6),
            (7, 'listing_draft', self.run_stage7),
            (8, 'delivery_report', self.run_stage8),
        ]

        result = {
            'asin': asin,
            'stages': {},
            'errors': [],
            'started_at': datetime.now().isoformat(),
        }

        for stage_num, stage_name, stage_func in stages:
            if stage_num in self.skip_stages:
                self._log(f"S{stage_num} 已跳过", 'WARN')
                result['stages'][stage_name] = {'status': 'skipped'}
                continue

            try:
                stage_result = stage_func(asin)
                result['stages'][stage_name] = stage_result

                if stage_result.get('status') == 'error':
                    result['errors'].append(f'S{stage_num}: {stage_result.get("reason", "unknown")}')
                    raise Exception(f"S{stage_num} 失败")

            except Exception as e:
                result['errors'].append(f'S{stage_num}: {e}')
                self._log(f"S{stage_num} 异常: {e}", 'ERROR')
                # 逐阶段阻止继续
                break

        # QA Gate
        if 7 not in self.skip_stages and not result['errors']:
            try:
                result['stages']['qa_gate'] = self.run_qa_gate(asin)
            except Exception as e:
                result['errors'].append(f'QA Gate: {e}')

        result['completed_at'] = datetime.now().isoformat()
        return result

    # ==========================================================
    # 全流程
    # ==========================================================

    def run_all(self) -> Dict:
        """对所有 ASIN 逐产品执行 S1~S8"""
        self._log(f"{'=' * 50}", 'HEADER')
        self._log(f"流水线启动: {len(self.asins)} 个 ASIN", 'HEADER')
        self._log(f"  Marketplace: {self.marketplace}")
        self._log(f"  跳过阶段: {self.skip_stages or '无'}")
        self._log(f"{'=' * 50}", 'HEADER')

        for asin in self.asins:
            asin_result = self.run_single_asin(asin)
            self.run_log['results'][asin] = asin_result

        # 保存运行日志
        log_file = f'pipeline_run_{datetime.now().strftime("%Y%m%d%H%M%S")}.json'
        log_path = os.path.join(self.paths.output_dir, log_file)
        self._save_json(log_path, self.run_log)

        self._log(f"{'=' * 50}", 'HEADER')
        self._log(f"流水线完成: {len(self.asins)} 个 ASIN", 'OK')
        self._log(f"运行日志: {log_path}")
        self._print_summary()

        return self.run_log

    def _print_summary(self):
        print("\n" + "=" * 60)
        print("运行摘要")
        print("=" * 60)
        for asin, result in self.run_log['results'].items():
            errors = result.get('errors', [])
            stages = result.get('stages', {})
            status = 'OK' if not errors else f'{len(errors)} Error(s)'
            print(f"\n  ASIN: {asin} [{status}]")
            stage_labels = {
                'profile': 'S1画像', 'keywords_raw': 'S2采集',
                'keywords_clean': 'S3清洗', 'keywords_scored': 'S4打分',
                'keywords_layered': 'S5分层', 'ad_keywords': 'S6广告',
                'listing_draft': 'S7Listing', 'delivery_report': 'S8报告',
                'qa_gate': 'QA Gate',
            }
            for sname, sresult in stages.items():
                s = sresult.get('status', '?')
                flag = {'completed': '√', 'warnings': '!', 'skipped': '-', 'error': 'X'}.get(s, '?')
                label = stage_labels.get(sname, sname)
                print(f"    {flag} {label}: {s}")
            if errors:
                for e in errors:
                    print(f"    X {e}")
        print("=" * 60)


# ============================================================
# 命令行入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description='Auto Listing Pipeline v2 — 完整 S1~S8 流水线',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python pipeline_runner.py B01FS7W9MQ
  python pipeline_runner.py B01FS7W9MQ --skip 1 2
  python pipeline_runner.py B0F7LLV8B7 --marketplace US
        """,
    )
    parser.add_argument('asins', nargs='+', help='ASIN 列表')
    parser.add_argument('--marketplace', default='US', help='亚马逊站点')
    parser.add_argument('--peak-month', default=None, help='峰值月 YYYYMM')
    parser.add_argument('--base-dir', default=None, help='auto_listing 根目录')
    parser.add_argument('--skip', nargs='*', type=int, default=[], help='跳过的阶段编号')
    parser.add_argument('--product-json', default=None,
                        help='产品信息 JSON 文件路径 {ASIN: {产品名称, 运营, ...}}')

    args = parser.parse_args()

    # 加载产品信息
    product_info_map = {}
    if args.product_json and os.path.exists(args.product_json):
        with open(args.product_json, 'r', encoding='utf-8') as f:
            product_info_map = json.load(f)

    runner = PipelineRunner(
        asins=args.asins,
        marketplace=args.marketplace,
        peak_month=args.peak_month,
        base_dir=args.base_dir,
        skip_stages=args.skip,
        product_info_map=product_info_map,
    )
    runner.run_all()


if __name__ == '__main__':
    main()
