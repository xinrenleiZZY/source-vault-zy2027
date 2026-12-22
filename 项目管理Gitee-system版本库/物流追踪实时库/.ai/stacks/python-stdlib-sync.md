# 技术栈映射：Python 标准库同步栈

> 派生文件。约束来自 `.ai/AI-CODING-RULES.md`，本文件只做手段替换。
> 适用：Python 3.12 + `python:3.12-slim` / FastAPI 同步路由 / `urllib` + `http.client` / `sqlite3`(WAL) / `threading` / 单文件 HTML。
> **重要**：零三方库是**选型**，不是豁免。母版要求的性质（超时、重试、原子写、幂等、可追溯）一样都不能少，只是要自己实现。

---

## 1. 工具映射

| 母版要求 | 母版举例 | 本栈等价物 | 必须满足的不变量 |
| --- | --- | --- | --- |
| 可安装包 | `pyproject.toml` | 加最小 `pyproject.toml`（6 行元数据） | 版本可读；依赖显式声明；CI 能装 |
| Lint / 类型 | ruff / mypy | ruff（先只卡新增）；类型标注靠评审 | 至少有 lint 门禁 |
| 数据校验 | Pydantic | 轻量 dataclass / 手工校验 | 外部输入**与外部响应**都要校验，不能裸 dict 直传 |
| 超时 + 重试 | tenacity | 自写重试循环（见 §3） | 只重试可重试异常 + 指数退避 + 上限 + 不吞异常 |
| 迁移 | Alembic | 编号 SQL 迁移 + `PRAGMA user_version` | 有版本号、可回滚、能回答"现在是哪一版" |
| 锁定 | lock 文件 | 即使只有一个 `requirements.txt` 也要固定版本 | 不用浮动版本 |
| 可观测 | run_id + 结构化日志 | `logging`（stdlib）+ `run_id` | 产出与日志都能用 `run_id` 串起来 |
| 原子写 | `os.replace` | 同（stdlib 足够） | 临时文件 → fsync → `os.replace` |
| CI | lint → 测试 | 即使只跑"装依赖 + 跑自测"也要有 | 失败阻断合并 |

---

## 2. 本栈特有风险

1. **`urllib` / `http.client` 不传 timeout = 无限等待**
   `urlopen(url)` 默认 `timeout=None`，对方不响应就永久挂住，线程池会被慢慢吃光。**所有**外部调用必须显式传 `timeout=`。
2. **`uvicorn --workers > 1` 会让 `threading.Lock` 彻底失效**
   `threading.Lock` 只在进程内有效。多 worker = 多进程 = 各持一把锁，互不阻塞，同一任务会被并发执行。必须：固定 `--workers 1`、在运行手册写明"禁止多实例"、或改用文件锁兜底。
3. **`sqlite3` 的线程与并发约束**
   - 默认 `check_same_thread=True`：连接不能跨线程共享，每个线程要自己的连接；
   - 必须设 `PRAGMA busy_timeout = 5000`，否则并发写直接 `SQLITE_BUSY`，表现为"偶发接口不稳定"；
   - WAL 允许并发读，但**写仍然是串行的**；写操作必须放事务里。
4. **手写 SQL 必须 100% 参数化**
   外部输入（店铺 ID、SKU、日期）一律走 `?` 占位符，**禁止** f-string 或字符串拼接进 SQL。
5. **原生 JS 拼 DOM 必须转义**
   外部数据一律用 `textContent`，**禁止** `innerHTML`（XSS）。单文件页面没有框架帮你转义，全靠自己。
6. **SQLite 文件必须在 volume 上**
   容器重建时文件跟着消失等于数据全丢。`docker-compose.yml` 必须有具名 volume 或绑定挂载。
7. **`pyproject.toml` 缺失会一次丢掉三项能力**（可安装 / 依赖锁定 / CI 可判定），而成本只有 6 行。

---

## 3. 落地片段

带超时的重试（tenacity 的等价物，四个不变量齐备）：

```python
def fetch(url: str, *, timeout: float = 10.0, attempts: int = 4) -> bytes:
    last: Exception | None = None
    for i in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:   # 超时必传
                return resp.read()
        except (urllib.error.URLError, TimeoutError, http.client.HTTPException) as exc:
            status = getattr(exc, "code", None)
            if status is not None and 400 <= status < 500:               # 4xx 不重试
                raise ApiError(ErrorCode.UPSTREAM_REJECTED) from exc
            last = exc
            if i == attempts:
                break
            time.sleep(min(0.5 * 2 ** (i - 1), 8) + random.uniform(0, 0.2))
            logger.warning("retry %d/%d %s", i, attempts, url, exc_info=True)
    raise ApiError(ErrorCode.UPSTREAM_FAILED) from last
```

SQLite 初始化（要设的三件事）：

```python
conn = sqlite3.connect(db_path, timeout=5.0)
conn.execute("PRAGMA journal_mode=WAL")
conn.execute("PRAGMA busy_timeout=5000")        # 缺这行会偶发 SQLITE_BUSY
conn.execute("PRAGMA foreign_keys=ON")
```

---

## 4. 需要调整的母版条款

| 母版条款 | 本栈如何满足 |
| --- | --- |
| 「MUST 用 tenacity」 | 母版原文是「tenacity（**或等价**）」。本栈用 §3 的自写循环达成同样的四个不变量，并**必须**有测试证明重试真的发生（含 4xx 不重试） |
| 「跨进程锁」 | 母版只在"多进程/多实例可能同时跑"时触发。本栈单进程模型下 `threading.Lock` 足够，**前提是"单实例、单 worker"写进运行手册并被保证**，否则升级为文件锁 |
| 「async/await」 | 本栈是阻塞栈，**同步路由才是正确选择**（在 async 里调阻塞 sqlite3 才是 bug）。改为「显式设置线程池上限 + 记录并发上限」 |
