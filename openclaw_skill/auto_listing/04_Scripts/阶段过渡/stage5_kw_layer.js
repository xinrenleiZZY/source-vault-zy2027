/**
 * 关键词分层与角色定义Agent - 核心脚本
 * 
 * 用法: node layer_keywords.js <ASIN> [scored_file]
 * 示例: node layer_keywords.js B01FS7W9MQ
 * 
 * 自动读取: scored_keywords_{ASIN}.json
 * 输出: layered_keywords_{ASIN}.json
 */

const fs = require('fs');

const asin = process.argv[2] || 'B01FS7W9MQ';
const scoredFile = process.argv[3] || `scored_keywords_${asin}.json`;
const outputFile = `layered_keywords_${asin}.json`;

if (!fs.existsSync(scoredFile)) {
  console.error(`错误: 找不到文件 ${scoredFile}`);
  console.error(`请先运行关键词打分Agent生成该文件`);
  process.exit(1);
}

const scoredData = JSON.parse(fs.readFileSync(scoredFile, 'utf8'));
const keywords = scoredData.scored_keywords || [];

console.log(`ASIN: ${asin}`);
console.log(`总关键词数: ${keywords.length}\n`);

// ===== 分层规则 =====
const layers = { core: [], scenario: [], traffic: [], test: [] };

for (const k of keywords) {
  const r = k.relevance_score;
  const t = k.traffic_score;
  const v = k.conversion_score;
  
  let role = '测试词';

  // 1. 核心词: R>=4 AND V>=4
  if (r >= 4 && v >= 4) {
    role = '核心词';
  }
  // 2. 场景词: R>=3 AND T>=3
  else if (r >= 3 && t >= 3) {
    role = '场景词';
  }
  // 3. 流量词: T>=4 AND V<=2
  else if (t >= 4 && v <= 2) {
    role = '流量词';
  }
  // 4. 测试词: 其余

  const entry = {
    keyword: k.keyword,
    assigned_role: role,
    source_tags: k.source_tags || ['ASIN反查'],
    relevance_score: k.relevance_score,
    traffic_score: k.traffic_score,
    competition_score: k.competition_score,
    conversion_score: k.conversion_score,
    total_score: (k.relevance_score || 0) + (k.traffic_score || 0) + (k.competition_score || 0) + (k.conversion_score || 0)
  };

  const layerKey = { '核心词': 'core', '场景词': 'scenario', '流量词': 'traffic', '测试词': 'test' }[role];
  layers[layerKey].push(entry);
}

// 各池按总分排序
for (const key of ['core', 'scenario', 'traffic', 'test']) {
  layers[key].sort((a, b) => b.total_score - a.total_score);
}

// 统计
const totalLayered = layers.core.length + layers.scenario.length + layers.traffic.length + layers.test.length;
const stats = {
  total_keywords: keywords.length,
  core: { count: layers.core.length, pct: parseFloat((layers.core.length / totalLayered * 100).toFixed(1)), usage: 'Listing标题/五点必用' },
  scenario: { count: layers.scenario.length, pct: parseFloat((layers.scenario.length / totalLayered * 100).toFixed(1)), usage: 'A+页面/场景化文案' },
  traffic: { count: layers.traffic.length, pct: parseFloat((layers.traffic.length / totalLayered * 100).toFixed(1)), usage: 'Search Terms/广告引流' },
  test: { count: layers.test.length, pct: parseFloat((layers.test.length / totalLayered * 100).toFixed(1)), usage: '广告小预算测试' }
};

console.log('分层统计:');
console.log(`  核心词: ${stats.core.count} (${stats.core.pct}%)`);
console.log(`  场景词: ${stats.scenario.count} (${stats.scenario.pct}%)`);
console.log(`  流量词: ${stats.traffic.count} (${stats.traffic.pct}%)`);
console.log(`  测试词: ${stats.test.count} (${stats.test.pct}%)`);
console.log(`  总计: ${totalLayered}`);

console.log('\n核心词 Top 5:');
layers.core.slice(0, 5).forEach((k, i) => console.log(`  ${i+1}. ${k.keyword} (R:${k.relevance_score} T:${k.traffic_score} C:${k.competition_score} V:${k.conversion_score})`));

console.log('\n场景词 Top 5:');
layers.scenario.slice(0, 5).forEach((k, i) => console.log(`  ${i+1}. ${k.keyword} (R:${k.relevance_score} T:${k.traffic_score} C:${k.competition_score} V:${k.conversion_score})`));

console.log('\n流量词:');
layers.traffic.slice(0, 5).forEach((k, i) => console.log(`  ${i+1}. ${k.keyword} (R:${k.relevance_score} T:${k.traffic_score} C:${k.competition_score} V:${k.conversion_score})`));

// 保存
const output = {
  statistics: stats,
  layered_keywords: [
    ...layers.core.slice(0, 50),
    ...layers.scenario.slice(0, 50),
    ...layers.traffic.slice(0, 50),
    ...layers.test.slice(0, 50)
  ],
  layers: layers
};

fs.writeFileSync(outputFile, JSON.stringify(output, null, 2), 'utf8');
console.log(`\n文件已保存: ${outputFile}`);
