from datetime import date, timedelta

print('=== A班 周六状态 (从 桓荣 Dec排班表) ===')
a_rest_sats = {5:'休', 12:'上', 19:'休', 26:'上'}
for d_str in ['2026-12-05','2026-12-12','2026-12-19','2026-12-26']:
    d = date.fromisoformat(d_str)
    rest = a_rest_sats[d.day]
    label = '大周(双休/上5天)' if rest == '休' else '小周(单休/上6天)'
    print(f'  {d_str}({d.strftime("%A")}) A班周六={rest} -> A班属于"{label}"')

print()
print('=== B班 周六状态 ===')
for d_str in ['2026-12-05','2026-12-12','2026-12-19','2026-12-26']:
    d = date.fromisoformat(d_str)
    rest = '上' if a_rest_sats[d.day] == '休' else '休'
    label = '大周(双休/上5天)' if rest == '休' else '小周(单休/上6天)'
    print(f'  {d_str}({d.strftime("%A")}) B班周六={rest} -> B班属于"{label}"')

print()
print('!!! 关键发现: A班 和 B班 的大小周相位正好反相 (相差 1 周)')
print('    这意味着: 办公室组并不是"全体一起大小周循环"')
print('    而是 A/B 两班 交替大小周, 保证每周六总有一班上班 (覆盖运营)')
print()
print('=== 仓库基层 (森旭达 9人) ===')
print('  每周: 周一~周六 上班, 周日 休息')
print('  → 固定周日单休, 与大小周无关')
print()
print('=== 仓库管理 (梁光华A/黄淑娟B) ===')
print('  梁光华(A班): 跟随 A班大小周')
print('  黄淑娟(B班): 跟随 B班大小周')
print('  → 仓库管理组 各自主人公 与办公室一致')
print()

# 反推锚点
anchor = date(2026,12,7)  # 周一
print(f'=== 锚点反推 (anchor Monday={anchor}) ===')
print(f'  A班锚点周(12/07-12/13): 周六12/12 = 上班(小周) → A班 phase=1')
print(f'  B班锚点周(12/07-12/13): 周六12/12 = 休息(大周) → B班 phase=0')
for w in range(6):
    mon = anchor + timedelta(7*w)
    sat = mon + timedelta(5)
    a_big = (w % 2 == 1)  # A班 奇数周=大周
    b_big = (w % 2 == 0)  # B班 偶数周=大周
    print(f'  {mon} 周: A班={"大周" if a_big else "小周"}, B班={"大周" if b_big else "小周"}, 周六={sat}')

print()
print('=== 5个公司实体 ===')
print('  广州桓荣科技有限公司   32人 (含 HR/IT/开发/运营/采购/财务)')
print('  广州久昇电子商务科技   19人 (运营/美工/财务/人事)')
print('  广州旭聿贸易有限公司   15人 (TEMU/JIT/仓库)')
print('  广州久辉国际贸易       13人 (采购/义乌仓库/财务)')
print('  广州森旭达供应链       11人 (仓库部)')
print()
print('=== 6种班次日历 ===')
print('  A班 / B班 / 仓库班次 / temu班次 / 特殊班次(JIT/财务值班) / IT部A班')
print('  → 所有班次时段: 08:45~18:00, 午休 12:00~13:30')
print('  → 班次差异全在 星期几上/休, 不在时间上')
print()
print('=== 新字段 ===')
print('  xlsx 11.27 新增: 公司(5个) / 公司-部门 / 考勤实际班次(5种)')
print('  班次类型 sheet: A班/B班/temu班次 → 办公室/大小周')
print('                仓库班次 → 仓库基层/单休')
print('                特殊班次 → 特殊组/自定义')
