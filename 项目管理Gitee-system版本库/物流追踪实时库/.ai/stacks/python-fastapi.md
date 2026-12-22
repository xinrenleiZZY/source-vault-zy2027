# 技术栈映射：Python + FastAPI

> 派生文件。约束来自 `.ai/AI-CODING-RULES.md`，本文件只做手段替换。
> 适用：Python 3.11+ / FastAPI ≥0.115 / Starlette / Uvicorn，同步或异步路由均可。

---

## 1. 工具映射

| 母版要求 | 母版举例 | 本栈等价物 | 必须满足的不变量 |
| --- | --- | --- | --- |
| 可安装包 | `pyproject.toml` + `pip install -e .` | 同（hatchling / uv） | 干净环境一条命令装好；运行时可读 `__version__` |
| Lint | ruff | 同 | 进 CI，失败阻断合并 |
| 严格类型 | `mypy --strict` | 同（或 pyright strict） | 新增代码不增加错误数 |
| 数据校验 | Pydantic v2 | 同 | **外部输入与外部响应都要校验**，不只入参 |
| 配置 | pydantic-settings + `SecretStr` | 同 | 唯一来源；业务代码不读 `os.environ` |
| 测试 | pytest | pytest + `httpx.AsyncClient` / Starlette `TestClient` | 不连生产库；外部接口用 respx 或录制回放 |
| 超时 + 重试 | tenacity + httpx | `tenacity` + `httpx.Timeout(connect/read/write/pool)` | 只在 `clients` 层；4xx 不重试 |
| 迁移 | Alembic | 同 | `versions/` 有 baseline，`alembic heads` 唯一 |
| 依赖锁定 | uv.lock / poetry.lock | 同 | 来源 HTTPS；私库锁 commit hash |
| CI | lint → 类型 → 测试 → 覆盖率 → 构建 | GitHub Actions / GitLab CI / Gitee Go | 失败阻断 **+ 分支保护** |

---

## 2. 本栈特有风险

1. **同步 `def` 路由与 `async def` 路由的阻塞问题**
   - 同步 `def` 路由跑在 anyio 线程池里（默认 40 线程）——**并发上限就是线程池大小**，必须显式设置并记录在运行手册；
   - `async def` 路由里**绝不允许**调用阻塞 I/O（`sqlite3`、`urllib`、`time.sleep`）——会阻塞整个事件循环；
   - 两种可以并存，但必须有明确规则（默认同步，只有纯异步依赖才用异步），不允许随手混写。
2. **`--workers` 与进程内状态**
   - 凡是用到进程内锁（`threading.Lock`）、内存缓存、内存队列的地方，`--workers > 1` 立刻失效；
   - 二选一：固定 `workers=1` 并写入运行手册，或改用文件锁 / 数据库锁。
3. **启动时跑迁移 = 多副本并发迁移**
   - 多副本部署时每个副本都会在 lifespan 里跑一次迁移，导致 head 冲突；
   - 迁移 **MUST** 由独立 job / 一次性容器执行；应用启动只**校验**版本，不匹配就拒绝启动。
4. **CORS**：`allow_origins=["*"]` 与 `allow_credentials=True` **禁止同时使用**；生产按白名单配置。
5. **鉴权**：JWT 密钥 **MUST** 来自配置且**无默认值**（缺失即启动失败）；过期时间 **MUST** 显式设置。
6. **健康检查**：区分 liveness（进程活着）与 readiness（依赖可用）；响应 **MUST NOT** 暴露版本、内网路径、连接串。
7. **默认 422 会回显请求体**：含密码/token 的接口 **MUST** 定制异常处理，避免把敏感输入写回客户端与日志（对应母版 CR-6 第 5 条）。
8. **`Depends` 与组合根一致**：依赖注入里拿到的应该是 services；具体客户端只在组合根装配（对应母版 §3.3）。

---

## 3. 落地片段

```python
TIMEOUT = httpx.Timeout(connect=5.0, read=15.0, write=10.0, pool=5.0)


@retry(
    reraise=True,
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=0.5, max=8),
    retry=retry_if_exception_type((httpx.ConnectTimeout, httpx.ReadTimeout, Retryable5xx)),
    before_sleep=before_sleep_log(logger, logging.WARNING),
)
async def _get(client: httpx.AsyncClient, url: str) -> dict[str, object]:
    resp = await client.get(url, timeout=TIMEOUT)
    if resp.status_code >= 500:
        raise Retryable5xx(resp.status_code)
    if resp.status_code >= 400:
        raise UpstreamRejected(resp.status_code)   # 4xx 不重试
    return resp.json()
```

---

## 4. 需要调整的母版条款

| 母版条款 | 本栈如何满足 |
| --- | --- |
| 「I/O 场景 SHOULD 用 async/await」 | 本栈按**依赖**选：阻塞栈（sqlite3 / urllib）用同步路由 + 线程池，纯异步栈用 `async def`。两者都**必须**避免阻塞事件循环；同步栈的代价是并发受线程池限制，必须显式设上限并记录 |
| 「src-layout 包化」 | 可保留现有目录结构。但 **`pyproject.toml` + `pip install -e .` 必须补齐**——「可安装」与「目录形状」是两件事，前者是能力 1，不能拿后者当借口跳过 |
