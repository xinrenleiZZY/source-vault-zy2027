/**
 * 关键词打分Agent - 四维评分核心脚本
 * 
 * 用法: node score_keywords.js <ASIN> [clean_pool_file] [profile_file]
 * 示例: node score_keywords.js B01FS7W9MQ
 * 
 * 自动读取: clean_pool_full_{ASIN}.json + product_profile_{ASIN}.json
 * 输出: scored_keywords_{ASIN}.json
 */

const fs = require('fs');

const asin = process.argv[2] || 'B01FS7W9MQ';
const poolFile = process.argv[3] || `clean_pool_full_${asin}.json`;
const profileFile = process.argv[4] || `product_profile_${asin}.json`;
const outputFile = `scored_keywords_${asin}.json`;

// 读取输入
if (!fs.existsSync(poolFile)) {
  console.error(`错误: 找不到文件 ${poolFile}`);
  process.exit(1);
}
if (!fs.existsSync(profileFile)) {
  console.warn(`警告: 找不到产品画像文件 ${profileFile}，相关性评分将使用默认规则`);
}

const cleanPool = JSON.parse(fs.readFileSync(poolFile, 'utf8'));
let profile = null;
try { profile = JSON.parse(fs.readFileSync(profileFile, 'utf8')); } catch(e) {}
const keywords = cleanPool.clean_keyword_pool || cleanPool.clean_keyword_pool || [];

console.log(`ASIN: ${asin}`);
console.log(`Clean Pool关键词数: ${keywords.length}\n`);

// ===== 产品画像参考数据 =====
function getProfileData() {
  if (!profile) {
    // 默认最小规则（从关键词数据推断）
    return {
      categories: ['party', 'decoration', 'decor', 'supplies', 'celebration'],
      core_functions: ['set', 'kit', 'pack', 'piece'],
      target_users: ['birthday', 'wedding', 'shower'],
      use_cases: ['celebration', 'event'],
      culture_keywords: []
    };
  }

  const pos = profile.product_positioning || {};
  const scenes = profile.use_scenarios || {};
  const insights = profile.search_insights || {};

  return {
    categories: (pos.product_type || '').toLowerCase().split(/[\s,<>]+/).filter(Boolean),
    core_functions: ['set', 'kit', 'pack', 'piece', 'bundle'],
    target_users: (pos.target_users || []).map(u => u.toLowerCase()),
    use_cases: (scenes.core_scenarios || []).map(s => s.name.toLowerCase()).concat(scenes.extension_opportunities || []).flat(),
    culture_keywords: ['fiesta', 'cinco de mayo', 'mexican', 'papel picado', 'loteria', 'hispanic', 'taco', 'tequila', 'margarita'],
    category_extracted: extractCategories(),
  };
}

function extractCategories() {
  const pos = profile?.product_positioning || {};
  const type = (pos.product_type || '').toLowerCase();
  const users = (pos.target_users || []).map(u => u.toLowerCase());
  const scenes = profile?.use_scenarios?.core_scenarios || [];
  
  // 从类目路径中提取关键词
  const terms = type.split(/[\s,<>]+/).filter(Boolean);
  return [...new Set([...terms, ...users.flatMap(u => u.split(/\s+/))])];
}

// ===== 相关性评分 =====
function scoreRelevance(keyword, pd) {
  const kw = keyword.toLowerCase();
  const words = kw.split(/\s+/);
  
  const typeMatch = pd.categories.some(c => c.length > 2 && kw.includes(c));
  const funcMatch = pd.core_functions.some(f => kw.includes(f));
  const userMatch = pd.target_users.some(u => {
    const parts = u.split(/\s+/);
    return parts.some(p => p.length > 2 && kw.includes(p));
  });
  const sceneMatch = pd.use_cases.some(s => s.length > 2 && kw.includes(s));
  const cultureMatch = pd.culture_keywords.some(c => kw.includes(c));

  let matchCount = [typeMatch, funcMatch, userMatch, sceneMatch].filter(Boolean).length;
  if (cultureMatch) matchCount += 1;

  if (matchCount >= 4) return 5;
  if (matchCount >= 3) return 4;
  if (matchCount >= 2) return 3;
  if (matchCount >= 1) return 2;
  return 1;
}

function getRelevanceReason(keyword, score, pd) {
  const kw = keyword.toLowerCase();
  const parts = [];
  if (pd.categories.some(c => c.length > 2 && kw.includes(c))) parts.push('类目');
  if (pd.core_functions.some(f => kw.includes(f))) parts.push('功能');
  if (pd.target_users.some(u => u.split(/\s+/).some(p => p.length > 2 && kw.includes(p)))) parts.push('人群');
  if (pd.use_cases.some(s => s.length > 2 && kw.includes(s))) parts.push('场景');
  if (pd.culture_keywords.some(c => kw.includes(c))) parts.push('文化');
  return `${score}分:${parts.slice(0,3).join('+')}`.substring(0, 10);
}

// ===== 流量性评分（分位数） =====
const volumes = keywords.map(k => k.search_volume || 0).sort((a, b) => b - a);

function getPercentile(volume) {
  if (volumes.length === 0) return 1;
  return volumes.filter(v => v > volume).length / volumes.length;
}

function scoreTraffic(volume) {
  if (!volume || volume === 0) return 1;
  const pct = getPercentile(volume);
  if (pct <= 0.05) return 5;
  if (pct <= 0.20) return 4;
  if (pct <= 0.50) return 3;
  if (pct <= 0.80) return 2;
  return 1;
}

function getTrafficReason(volume, score) {
  if (!volume || volume === 0) return `1分:无量`;
  const pct = getPercentile(volume);
  const pctStr = (pct * 100).toFixed(1);
  return `${score}分:${pctStr}%`.substring(0, 10);
}

// ===== 竞争度评分（反向） =====
const compMap = { 'low': 0.15, 'medium': 0.5, 'high': 0.85, 'unknown': 0.5 };

function scoreCompetition(comp) {
  const val = compMap[comp] || 0.5;
  if (val <= 0.2) return 5;
  if (val <= 0.4) return 4;
  if (val <= 0.6) return 3;
  if (val <= 0.8) return 2;
  return 1;
}

function getCompReason(comp) {
  const val = compMap[comp] || 0.5;
  const score = scoreCompetition(comp);
  if (score === 5) return '5分:低竞争';
  if (score === 4) return '4分:中低竞';
  if (score === 3) return '3分:中竞争';
  if (score === 2) return '2分:中高竞';
  return '1分:高竞争';
}

// ===== 转化性评分 =====
const purchaseWords = ['buy', 'best', 'top rated', 'favorite', 'popular'];
const sceneWords = ['decoration', 'decor', 'decorations', 'birthday', 'party', 'shower', 'wedding', 'luau', 'carnival', 'pool'];
const problemWords = ['set', 'kit', 'pack', 'piece', 'bundle', '35', 'multi', 'assorted', 'variety', 'pcs'];
const exploreWords = ['idea', 'ideas', 'inspiration', 'trending', 'new', 'trend', 'popular'];
const compareWords = ['vs', 'or', 'alternative', 'better'];

function scoreConversion(keyword) {
  const kw = keyword.toLowerCase();
  const hasPurchase = purchaseWords.some(w => kw.includes(w));
  const hasScene = sceneWords.some(w => kw.includes(w));
  const hasProblem = problemWords.some(w => kw.includes(w));
  const hasExplore = exploreWords.some(w => kw.includes(w));
  const hasCompare = compareWords.some(w => kw.includes(w));

  if (hasScene && (hasPurchase || hasProblem)) return 5;
  if (hasScene) return 4;
  if (hasProblem) return 3;
  if (hasCompare || hasExplore) return 2;
  if (kw.split(/\s+/).length <= 1 && !scoringSceneWords.some(w => kw === w)) return 1;
  return 2;
}

const scoringSceneWords = ['party', 'decor', 'decoration', 'decorations', 'supplies', 'banner', 'fiesta'];

// ===== 执行评分 =====
console.log('=== 执行四维评分 ===\n');
const pd = getProfileData();
let scoredList = [];

for (const k of keywords) {
  const kw = k.keyword;
  const vol = k.search_volume || 0;
  const comp = k.competition || 'unknown';
  
  const relScore = scoreRelevance(kw, pd);
  const trafScore = scoreTraffic(vol);
  const compScore = scoreCompetition(comp);
  const convScore = scoreConversion(kw);

  scoredList.push({
    keyword: kw,
    search_volume: vol,
    competition: comp,
    source_tags: k.source_tags || ['ASIN反查'],
    relevance_score: relScore,
    relevance_reason: getRelevanceReason(kw, relScore, pd),
    traffic_score: trafScore,
    traffic_reason: getTrafficReason(vol, trafScore),
    competition_score: compScore,
    competition_reason: getCompReason(comp),
    conversion_score: convScore,
    conversion_reason: getConvReasonDerived(kw, convScore),
    total_score: relScore + trafScore + compScore + convScore
  });
}

function getConvReasonDerived(kw, score) {
  if (score === 5) return '5分:高购买';
  if (score === 4) return '4分:场景转化';
  if (score === 3) return '3分:功能搜索';
  if (score === 2) return '2分:泛搜探索';
  return '1分:低意图';
}

// 排序
scoredList.sort((a, b) => b.total_score - a.total_score);

// 统计
const dist = { relevance: {}, traffic: {}, competition: {}, conversion: {} };
for (const s of scoredList) {
  dist.relevance[s.relevance_score] = (dist.relevance[s.relevance_score] || 0) + 1;
  dist.traffic[s.traffic_score] = (dist.traffic[s.traffic_score] || 0) + 1;
  dist.competition[s.competition_score] = (dist.competition[s.competition_score] || 0) + 1;
  dist.conversion[s.conversion_score] = (dist.conversion[s.conversion_score] || 0) + 1;
}

const avg = {
  relevance: scoredList.reduce((s, k) => s + k.relevance_score, 0) / scoredList.length,
  traffic: scoredList.reduce((s, k) => s + k.traffic_score, 0) / scoredList.length,
  competition: scoredList.reduce((s, k) => s + k.competition_score, 0) / scoredList.length,
  conversion: scoredList.reduce((s, k) => s + k.conversion_score, 0) / scoredList.length
};

// 输出统计
console.log(`评分分布:`);
console.log(`  相关性: {1:${dist.relevance[1]||0}, 2:${dist.relevance[2]||0}, 3:${dist.relevance[3]||0}, 4:${dist.relevance[4]||0}, 5:${dist.relevance[5]||0}}`);
console.log(`  流量性: {1:${dist.traffic[1]||0}, 2:${dist.traffic[2]||0}, 3:${dist.traffic[3]||0}, 4:${dist.traffic[4]||0}, 5:${dist.traffic[5]||0}}`);
console.log(`  竞争度: {1:${dist.competition[1]||0}, 2:${dist.competition[2]||0}, 3:${dist.competition[3]||0}, 4:${dist.competition[4]||0}, 5:${dist.competition[5]||0}}`);
console.log(`  转化性: {1:${dist.conversion[1]||0}, 2:${dist.conversion[2]||0}, 3:${dist.conversion[3]||0}, 4:${dist.conversion[4]||0}, 5:${dist.conversion[5]||0}}`);
console.log(`\n平均分: 相关=${avg.relevance.toFixed(1)} 流量=${avg.traffic.toFixed(1)} 竞争=${avg.competition.toFixed(1)} 转化=${avg.conversion.toFixed(1)}`);

console.log(`\nTop 5: `);
scoredList.slice(0, 5).forEach((k, i) => console.log(`  ${i+1}. ${k.keyword} (总分:${k.total_score})`));

console.log(`\nBottom 5: `);
scoredList.slice(-5).reverse().forEach((k, i) => console.log(`  ${i+1}. ${k.keyword} (总分:${k.total_score})`));

// 保存
const output = {
  statistics: {
    total_keywords: scoredList.length,
    avg_relevance: parseFloat(avg.relevance.toFixed(2)),
    avg_traffic: parseFloat(avg.traffic.toFixed(2)),
    avg_competition: parseFloat(avg.competition.toFixed(2)),
    avg_conversion: parseFloat(avg.conversion.toFixed(2)),
    avg_total: parseFloat((avg.relevance + avg.traffic + avg.competition + avg.conversion).toFixed(2)),
    distribution: dist
  },
  top_keywords: scoredList.slice(0, 50),
  scored_keywords: scoredList
};

fs.writeFileSync(outputFile, JSON.stringify(output, null, 2), 'utf8');
console.log(`\n文件已保存: ${outputFile}`);
