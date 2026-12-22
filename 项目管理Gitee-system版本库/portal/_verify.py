# -*- coding: utf-8 -*-
"""整体验证脚本：语法 / 端口 / 结构 / compose"""
import ast, glob, sys, os, re, json, shutil, subprocess

# 始终以脚本所在目录为项目根，避免误校验其他历史副本。
ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

def rel(p):
    return os.path.relpath(p, ROOT).replace("\\", "/")

# ---------- 1. Python 语法 ----------
py_files = sorted(set([rel(f) for f in glob.glob("portal-api/**/*.py", recursive=True)]))
py_failed = []
for f in py_files:
    try:
        with open(f, "r", encoding="utf-8") as fh:
            ast.parse(fh.read(), filename=f)
    except SyntaxError as e:
        py_failed.append(f"{f}: {e.msg} line {e.lineno}")

print("=" * 70)
print(f"[1/5] Python 语法检查：{'PASS' if not py_failed else 'FAIL'} ({len(py_files)-len(py_failed)}/{len(py_files)})")
for f in py_failed:
    print("  FAIL", f)

# ---------- 2. TS/TSX/JSON 结构 ----------
ts_files = []
for pat in [
    "portal-web/src/**/*.ts",
    "portal-web/src/**/*.tsx",
    "portal-web/*.json",
    "portal-web/*.ts",
    "portal-web/*.js",
]:
    ts_files.extend(glob.glob(pat, recursive=True))
ts_files = sorted(set([rel(f) for f in ts_files]))


def check_ts_syntax(path):
    text = open(path, "r", encoding="utf-8").read()
    stack = []
    pair = {"}": "{", "]": "[", ")": "("}
    opens = set(pair.values())
    closes = set(pair.keys())
    in_str = None
    escape = False
    in_line_comment = False
    in_block_comment = False
    in_template = False
    for i, ch in enumerate(text):
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            continue
        if in_block_comment:
            if ch == "*" and i + 1 < len(text) and text[i + 1] == "/":
                in_block_comment = False
            continue
        if escape:
            escape = False
            continue
        if in_str or in_template:
            if ch == "\\":
                escape = True
                continue
            end_ch = in_template and ch == "`" or (in_str and ch == in_str)
            if end_ch:
                in_str = None
                in_template = False
            continue
        if ch == "/" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == "/":
                in_line_comment = True
                continue
            if nxt == "*":
                in_block_comment = True
                continue
        if ch in ('"', "'"):
            in_str = ch
            continue
        if ch == "`":
            in_template = True
            continue
        if ch in opens:
            stack.append(ch)
            continue
        if ch in closes:
            if not stack or stack[-1] != pair[ch]:
                return f"bracket imbalance at pos {i}: got {ch!r}, stack top {stack[-1] if stack else '(empty)'}"
            stack.pop()
    if stack:
        return f"unclosed brackets: {stack}"
    return None


ts_failed = []
for f in ts_files:
    if f.endswith(".json"):
        try:
            json.load(open(f, "r", encoding="utf-8"))
        except Exception as e:
            ts_failed.append(f"{f}: JSON error - {e}")

# 有 TypeScript 编译器时使用真实语法检查；仅在缺少依赖时回退轻量扫描。
node = shutil.which("node")
tsc_js = os.path.join(ROOT, "portal-web", "node_modules", "typescript", "bin", "tsc")
if node and os.path.isfile(tsc_js):
    result = subprocess.run(
        [node, tsc_js, "--noEmit"],
        cwd=os.path.join(ROOT, "portal-web"),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        details = (result.stdout + result.stderr).strip().splitlines()
        ts_failed.extend(details or ["tsc --noEmit failed"])
else:
    for f in ts_files:
        if not f.endswith(".json"):
            err = check_ts_syntax(f)
            if err:
                ts_failed.append(f"{f}: {err}")

print()
print(f"[2/5] TS/TSX/JSON 结构检查：{'PASS' if not ts_failed else 'FAIL'} ({len(ts_files)-len(ts_failed)}/{len(ts_files)})")
for f in ts_failed:
    print("  FAIL", f)
if not ts_failed:
    for f in ts_files[:6]:
        print("  OK  ", f)
    if len(ts_files) > 6:
        print(f"  ... +{len(ts_files)-6} more")

# ---------- 3. 旧端口 7600-7602 残留 ----------
check_files = []
for pat in [
    "docker-compose.yml",
    ".env.example",
    "portal-api/**/*.py",
    "portal-api/**/*.txt",
    "portal-api/Dockerfile",
    "portal-web/**/*.ts",
    "portal-web/**/*.tsx",
    "portal-web/*.json",
    "portal-web/*.ts",
    "portal-web/*.js",
    "portal-web/Dockerfile",
]:
    check_files.extend(glob.glob(pat, recursive=True))
check_files = sorted(set([rel(f) for f in check_files]))

bad_ports = {}
for f in check_files:
    try:
        text = open(f, "r", encoding="utf-8").read()
    except Exception:
        continue
    hits = re.findall(
        r"PORTAL_(?:WEB|API|DB)_PORT(?::=|=)760[0-2]|portal-db:760[0-2]",
        text,
    )
    if hits:
        bad_ports[f] = sorted(set(hits))

print()
print(f"[3/5] 旧端口(7600-7602)残留：{'PASS - 全部替换为 668x' if not bad_ports else 'FAIL'}")
for f, ports in bad_ports.items():
    print(f"  FAIL {f}: 残留端口 {ports}")

# ---------- 4. 文件结构盘点 ----------
root_files = [
    f for f in os.listdir(".")
    if os.path.isfile(f)
]
n_api = sum(1 for f in glob.glob("portal-api/**/*", recursive=True) if os.path.isfile(f))
n_web = sum(1 for f in glob.glob("portal-web/**/*", recursive=True) if os.path.isfile(f))
total = len(root_files) + n_api + n_web

print()
print(f"[4/5] 文件结构盘点：总 {total} 个文件")
print(f"  · 根目录: {len(root_files)} 个  ({', '.join(sorted(root_files))})")
print(f"  · portal-api: {n_api} 个")
print(f"     ├── requirements.txt / Dockerfile / main.py / test_smoke.py")
print(f"     └── app/  {sum(1 for f in glob.glob('portal-api/app/**/*',recursive=True) if os.path.isfile(f))} 个  (database.py + security.py + models×3 + schemas×4 + routers×5)")
print(f"  · portal-web: {n_web} 个")
print(f"     ├── 配置: package/tsconfig/next/postcss/tailwind/Dockerfile/next-env.d.ts = 7")
print(f"     ├── src/lib: {sum(1 for f in glob.glob('portal-web/src/lib/*.ts'))} 个 (types/auth/api)")
print(f"     ├── src/middleware.ts = 1")
print(f"     ├── src/app:  layout + globals.css + page + 6 routes(/login/dashboard/apps/users/roles/settings) =",
      sum(1 for p in [
          "portal-web/src/app/layout.tsx",
          "portal-web/src/app/page.tsx",
          "portal-web/src/app/globals.css",
      ] + glob.glob("portal-web/src/app/*/page.tsx")),
      )
print(f"     └── src/components: {sum(1 for f in glob.glob('portal-web/src/components/*.tsx'))} 个 (AuthGuard/ThemeToggle/AppCard/NavSidebar)")

# ---------- 5. compose 结构 + 新端口 668x 存在性 ----------
compose_ok = True
try:
    yml = open("docker-compose.yml", "r", encoding="utf-8").read()
    checks = [
        ("services 定义 portal-web", "portal-web:" in yml),
        ("services 定义 portal-api", "portal-api:" in yml),
        ("services 定义 portal-db",  "portal-db:" in yml),
        ("卷 portal_pgdata",          "portal_pgdata:" in yml),
        ("旧库使用 legacy-db profile", 'profiles: ["legacy-db"]' in yml),
        ("默认 web 回源端口 16680",    "PORTAL_WEB_CONTAINER_PORT:-16680" in yml),
        ("默认 api 端口 6681",         "PORTAL_API_PORT:-6681" in yml),
        ("默认 db  端口 6682",         "PORTAL_DB_PORT:-6682" in yml),
        ("前端 build args 传 api 端口",'NEXT_PUBLIC_API_PORT: ${PORTAL_API_PORT:-6681}' in yml),
        ("depends_on redis service_healthy", "condition: service_healthy" in yml),
        ("API DATABASE_URL 使用 DB_HOST", '${DB_HOST:-192.168.40.140}' in yml),
        ("API 不直连旧 portal-db", 'portal-db:5432/portal' not in yml),
    ]
    for desc, ok in checks:
        if not ok:
            print(f"  FAIL docker-compose: {desc}")
            compose_ok = False
except Exception as e:
    print(f"  FAIL 读取 compose: {e}")
    compose_ok = False

# .env.example 668x 检查
env_ok = True
try:
    env = open(".env.example","r",encoding="utf-8").read()
    for key in ["PORTAL_WEB_PORT=6680","PORTAL_API_PORT=6681","PORTAL_DB_PORT=6682",
                "DB_HOST=192.168.40.140","DB_PORT=5432","DB_NAME=portal",
                "DB_USER=portal","DB_PASSWORD","JWT_SECRET"]:
        if key not in env:
            print(f"  FAIL .env.example 缺少: {key}")
            env_ok = False
except Exception as e:
    print(f"  FAIL 读 .env.example: {e}")
    env_ok = False

print()
print(f"[5/5] 部署配置校验：docker-compose={'PASS' if compose_ok else 'FAIL'}, .env.example={'PASS' if env_ok else 'FAIL'}")

overall = not py_failed and not ts_failed and not bad_ports and compose_ok and env_ok
print()
print("=" * 70)
print("OVERALL:", "ALL PASSED" if overall else "HAS FAILURES")
sys.exit(0 if overall else 1)
