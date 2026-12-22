import sqlite3
import json

con = sqlite3.connect(r"C:/Users/Administrator/.codex/sqlite/codex-dev.db")
con.row_factory = sqlite3.Row

print("=== AUTOMATIONS ===")
rows = con.execute("select * from automations order by created_at").fetchall()
for r in rows:
    print(json.dumps(dict(r), ensure_ascii=False, indent=2))

print("=== AUTOMATION RUNS (last 20) ===")
rows = con.execute("select * from automation_runs order by created_at desc limit 20").fetchall()
for r in rows:
    print(json.dumps(dict(r), ensure_ascii=False, indent=2))
