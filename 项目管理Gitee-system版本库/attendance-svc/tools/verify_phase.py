from datetime import date, timedelta

ANCHOR = date(2026, 12, 7)

def wi(d):
    monday = d - timedelta(days=d.weekday())
    delta = (monday - ANCHOR).days
    return delta // 7

print("=== 周序号推导 (ANCHOR=2026-12-07 周一) ===")
for d in ['2026-11-30','2026-12-05','2026-12-06','2026-12-07',
          '2026-12-12','2026-12-13','2026-12-14','2026-12-19',
          '2026-12-26','2027-01-02','2027-01-09','2027-01-16']:
    x = date.fromisoformat(d)
    print(f"  {d}({x.strftime('%A')}) wi={wi(x)}")

print()
print("=== 求解 phase: is_big_week = (wi + phase) % 2 == 0 ===")
print("Dec实锤: 12/5 A大B小, 12/12 A小B大, 12/19 A大B小, 12/26 A小B大")
print()
print("尝试 phase_A=1, phase_B=0:")
all_ok = True
for d in ['2026-12-05','2026-12-12','2026-12-19','2026-12-26']:
    x = date.fromisoformat(d)
    big_A = (wi(x) + 1) % 2 == 0
    big_B = (wi(x) + 0) % 2 == 0
    exp_big_A = (x.day in [5, 19])
    exp_big_B = (x.day in [12, 26])
    ok_A = "OK" if big_A == exp_big_A else "FAIL"
    ok_B = "OK" if big_B == exp_big_B else "FAIL"
    if ok_A == "FAIL" or ok_B == "FAIL":
        all_ok = False
    print(f"  {d}: A big_week={big_A}(exp={exp_big_A}) {ok_A}, B big_week={big_B}(exp={exp_big_B}) {ok_B}")

print()
if all_ok:
    print("*** ALL MATCH. phase_A=1, phase_B=0 is CORRECT")
else:
    print("SOME FAILED")

print()
print("=== 跨年/2027验证 (延续反相模式) ===")
for d in ['2026-12-28','2027-01-02','2027-01-09','2027-01-16']:
    x = date.fromisoformat(d)
    big_A = (wi(x) + 1) % 2 == 0
    big_B = (wi(x) + 0) % 2 == 0
    print(f"  {d} wi={wi(x)}: A={'大周' if big_A else '小周'}, B={'大周' if big_B else '小周'}")

print()
print("=== 算法伪代码 ===")
print("""
ANCHOR_MONDAY = date(2026, 12, 7)
SHIFT_PHASE = { 'A_SHIFT': 1, 'B_SHIFT': 0 }

def week_index(d):
    monday = d - timedelta(days=d.weekday())
    return (monday - ANCHOR_MONDAY).days // 7

def is_big_week(d, shift_code):
    ph = SHIFT_PHASE.get(shift_code, 0)
    return (week_index(d) + ph) % 2 == 0
    # True  = 大周 (上5天/双休)
    # False = 小周 (上6天/单休)

# 办公室员工每日班次:
# if holiday: REST
# if makeup_workday: base_shift
# if sunday: REST
# if saturday: REST if is_big_week() else base_shift
# else: base_shift
""")
