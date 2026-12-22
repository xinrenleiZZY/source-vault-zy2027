# 四维评分规则

## 评分维度

| 维度 | 评分 | 依据 |
|:----|:----:|:-----|
| 相关性 | 1-5 | 类目词+功能词+用户词+场景词匹配数 |
| 流量性 | 1-5 | Search Volume百分位（池内分位数动态计算） |
| 竞争度 | 1-5 | Competition字段反向：low=5, medium=3, high=1 |
| 转化性 | 1-5 | 购买意图（购买词/场景词/探索词权重计算） |

## 判断逻辑参考

### 转化性评分参考
```javascript
purchaseWords = ['buy', 'best', 'set', 'kit', 'pack', 'piece', 'bundle']
sceneWords = ['decoration', 'decor', 'birthday', 'party', 'shower', 'wedding']
exploreWords = ['idea', 'inspiration', 'trending', 'popular']

5 = hasScene + (hasPurchase or hasProblem)
4 = hasScene + useCase
3 = hasScene alone
2 = hasCompare or hasExplore
1 = singleton generic word
```

## 来源

关键词打分Agent/SKILL.md
