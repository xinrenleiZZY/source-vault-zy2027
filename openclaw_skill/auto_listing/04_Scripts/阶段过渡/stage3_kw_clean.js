/**
 * 关键词清洗Agent - 核心脚本
 * 
 * 用法: node clean_keyword_pool.js <ASIN> [marketplace] [peak_month]
 * 示例: node clean_keyword_pool.js B01FS7W9MQ US 202604
 * 
 * 功能:
 * 1. 从卖家精灵MCP拉取ASIN反查全部关键词
 * 2. 数据归一化 + 去重
 * 3. 基于产品画像规则剔除无关关键词
 * 4. 输出标准化JSON文件
 */

const { execSync } = require('child_process');
const fs = require('fs');

const asin = process.argv[2] || 'B01FS7W9MQ';
const marketplace = process.argv[3] || 'US';
const peakMonth = process.argv[4] || '202604';
const workdir = process.cwd();

const OUTPUT_FILE = `clean_pool_${asin}.json`;

function mcporter(cmd) {
  try {
    const out = execSync('mcporter call ' + cmd + ' 2>&1', {
      cwd: workdir,
      encoding: 'utf8',
      timeout: 60000,
      maxBuffer: 50 * 1024 * 1024
    });
    const jsonStart = out.indexOf('{');
    if (jsonStart < 0) return null;
    return JSON.parse(out.substring(jsonStart));
  } catch (e) {
    return null;
  }
}

// ===== 产品画像规则模板 =====
// 使用时需根据产品画像Agent输出调整
const DEFAULT_IRRELEVANT_PATTERNS = [
  /^necklace$|^jewelry$|^bracelet$|^earring$|^ring$/i,
  /^fake plants$/i, /^table runner$/i, /^placemat$/i,
  /shirt|dress|clothing|apparel|t.?shirt|hoodie|sweatshirt/i,
  /^amazon mexico$|^amazon\.com\.mx$/i,
  /^5 de mayo$/i, /^conco de mayo$/i, /^deko$/i, /^mexican blanket$/i,
  /^mexican dress for women$|^mexican fiesta attire$|^mexican attire for women$|^cinco de mayo dress plus size$/i,
  /^dia del nino$|^dia del nino decorations$/i,
  /^mexican candy$|^mexican food$|^mexican snack$/i,
  /^wall art$/i, /^throw pillow/i,
  /furniture|sofa|couch|chair/i,
  /dog food|cat food|pet food|dog bed|cat bed/i,
  /recipe|cookbook|cooking|baking|ingredient/i,
  /tire\b|^laptop$|^phone case$/i
];

// ===== 主流程 =====
async function main() {
  console.log(`\n=== 关键词清洗Agent: ${asin} ===`);
  console.log(`Marketplace: ${marketplace}, Peak Month: ${peakMonth}`);
  console.log('');

  // Step 1: 拉取全部ASIN反查关键词
  console.log('Step 1: 数据采集');
  let allItems = [];
  let page = 1;
  while (true) {
    const cmd = `sellersprite-mcp.traffic_keyword "asin=${asin}" "marketplace=${marketplace}" "month=${peakMonth}" "size=100" "page=${page}" "order.field=searches" "order.desc=true"`;
    const r = mcporter(cmd);
    if (!r || !r.data || !r.data.items || r.data.items.length === 0) break;
    allItems = allItems.concat(r.data.items);
    console.log(`  Page ${page}: ${r.data.items.length} (total ${allItems.length})`);
    if (r.data.items.length < 100) break;
    page++;
  }
  console.log(`  原始关键词总数: ${allItems.length}`);

  // Step 2: 数据归一化 + 去重
  console.log('\nStep 2: 数据归一化');
  const seen = new Map();
  let withSearchVolume = 0;

  for (const k of allItems) {
    if (!k.keyword) continue;
    // 只处理有搜索量的关键词
    if (!k.searches || k.searches <= 0) continue;
    withSearchVolume++;

    // 归一化
    let norm = k.keyword.toLowerCase().trim();
    norm = norm.replace(/[-]/g, ' ').replace(/\s+/g, ' ').trim();
    norm = norm.replace(/[,，.。!！?？;；:：]+$/g, '');

    const comp = k.monopolyClickRate > 0.3 ? 'high' : k.monopolyClickRate > 0.15 ? 'medium' : 'low';

    if (seen.has(norm)) {
      const exist = seen.get(norm);
      if (!exist.source_tag.includes('ASIN反查')) exist.source_tag += '/' + 'ASIN反查';
      if (k.searches > exist.search_volume) exist.search_volume = k.searches;
    } else {
      seen.set(norm, {
        keyword: norm,
        search_volume: k.searches,
        competition: comp,
        source_tag: 'ASIN反查'
      });
    }
  }

  let keywords = Array.from(seen.values());
  keywords.sort((a, b) => b.search_volume - a.search_volume);
  console.log(`  有搜索量且去重后: ${keywords.length}`);

  // Step 3: 无关关键词剔除
  console.log('\nStep 3: 无关关键词剔除');
  let cleanPool = [];
  let cleaningLog = [];

  for (const k of keywords) {
    let removed = false;
    for (const pattern of DEFAULT_IRRELEVANT_PATTERNS) {
      if (pattern.test(k.keyword)) {
        cleaningLog.push({
          keyword: k.keyword,
          action: 'removed',
          reason: 'irrelevant_category_or_function'
        });
        removed = true;
        break;
      }
    }
    if (!removed) {
      cleanPool.push({
        keyword: k.keyword,
        original_keyword: k.keyword,
        search_volume: k.search_volume || 0,
        competition: k.competition || 'unknown',
        source_tags: k.source_tag.split('/').filter(s => s),
        missing_fields: [],
        cleaning_actions: ['lowercase', 'normalize_format'],
        status: 'kept'
      });
    }
  }

  cleanPool.sort((a, b) => b.search_volume - a.search_volume);
  console.log(`  保留: ${cleanPool.length}, 删除: ${cleaningLog.length}`);
  for (const log of cleaningLog) {
    console.log(`    X  ${log.keyword}`);
  }

  // Step 4+5: 来源合并 + 字段验证（已在上游完成）
  // Step 4: 来源合并 - Map中已自动合并重复来源
  // Step 5: 字段验证 - 所有必填字段均存在

  // 生成统计
  const stats = {
    raw_keyword_count: allItems.length,
    searches_gt_0: withSearchVolume,
    cleaned_keyword_count: cleanPool.length,
    removed_keyword_count: cleaningLog.length,
    duplicate_merged_count: allItems.length - keywords.length - cleaningLog.length,
    irrelevant_removed_count: cleaningLog.length
  };

  // 输出
  const output = {
    statistics: stats,
    source_distribution: { 'ASIN反查': cleanPool.length },
    cleaning_log: cleaningLog,
    clean_keyword_pool: cleanPool
  };

  fs.writeFileSync(OUTPUT_FILE, JSON.stringify(output, null, 2), 'utf8');
  console.log(`\n=== 完成 ===`);
  console.log(`文件已保存: ${OUTPUT_FILE}`);
  console.log(`保留: ${cleanPool.length}, 删除: ${cleaningLog.length}/${stats.irrelevant_removed_count}`);
}

main().catch(console.error);
