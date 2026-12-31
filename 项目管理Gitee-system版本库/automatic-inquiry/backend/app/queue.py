"""按浏览器账户分道的队列。

每个账户/浏览器通道各有一条单 worker 串行队列。通道内永远并发 1，
通道之间可并行；总并发度由启用账户数决定，而不是任意增加线程数。
"""

import asyncio
import json
import time
import traceback
import uuid
from contextlib import asynccontextmanager
from typing import Any, Awaitable, Callable

from . import accounts, store
from .bridge import bridge_account

Handler = Callable[[dict], Awaitable[Any]]

_HANDLERS: dict[str, Handler] = {}


def handler(job_type: str):
    """注册作业处理器。"""

    def deco(fn: Handler) -> Handler:
        _HANDLERS[job_type] = fn
        return fn

    return deco


def known_types() -> list[str]:
    return sorted(_HANDLERS)


class JobQueue:
    def __init__(self) -> None:
        # account_id -> PriorityQueue[(priority, seq, job_id)]
        self._queues: dict[str, asyncio.PriorityQueue[tuple[int, int, str]]] = {}
        self._workers: dict[str, asyncio.Task] = {}
        self._worker_ids: dict[str, str] = {}
        self._currents: dict[str, dict] = {}
        self._seq = 0
        self._running = False
        self._paused = False
        self._safety_hold = False
        self._safety_lock = asyncio.Lock()
        self._processed = 0
        self._failed = 0
        self._started_at: float | None = None

    # ------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self._running and any(not task.done() for task in self._workers.values())

    async def start(self) -> None:
        if self.running:
            return
        self._running = True
        self._started_at = time.time()
        for account in accounts.list_accounts():
            self._ensure_lane(account.id)
        store.add_log(
            "info", "queue",
            f"多通道队列已启动：{', '.join(accounts.ACCOUNTS)}",
        )

    async def stop(self) -> None:
        self._running = False
        tasks = list(self._workers.values())
        self._workers.clear()
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        store.add_log("info", "queue", "多通道队列已停止")

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def _ensure_lane(self, account_id: str) -> None:
        account = accounts.get_account(account_id)
        if account.id not in self._queues:
            self._queues[account.id] = asyncio.PriorityQueue()
        if self._running:
            task = self._workers.get(account.id)
            if task is None or task.done():
                self._worker_ids[account.id] = (
                    f"{account.id}:{uuid.uuid4().hex[:10]}"
                )
                self._workers[account.id] = asyncio.create_task(
                    self._loop(account.id)
                )

    @asynccontextmanager
    async def safety_guard(self):
        """所有浏览器通道都停下来后，给知识库发布等全局操作一个安全点。"""
        async with self._safety_lock:
            self._safety_hold = True
            try:
                while any(self._currents.values()) or any(
                    store.queued_job_count(account_id)
                    for account_id in self._queues
                ):
                    await asyncio.sleep(0.2)
                yield
            finally:
                self._safety_hold = False

    def idle_in_safety_guard(self) -> bool:
        """必须在 safety_guard 内调用。"""
        return not any(self._currents.values()) and not any(
            store.queued_job_count(account_id)
            for account_id in self._queues
        )

    # ------------------------------------------------------------------
    def _resolve_account(self, job_type: str, payload: dict) -> str:
        explicit = str(payload.get("_accountId") or "").strip()
        if explicit:
            return accounts.get_account(explicit).id

        campaign_id = int(payload.get("id") or payload.get("campaign_id") or 0)
        if job_type == "flow.step" and payload.get("step_id"):
            step = store.get_flow_step(str(payload["step_id"])) or {}
            campaign_id = int(step.get("campaign_id") or campaign_id)
        if campaign_id:
            return store.get_campaign_account(campaign_id)
        return accounts.default_account_id()

    async def submit(
        self,
        job_type: str,
        payload: dict | None = None,
        created_by: str = "",
        priority: int = 10,
        account_id: str = "",
    ) -> dict:
        if job_type not in _HANDLERS:
            raise ValueError(f"未知作业类型：{job_type}（可用：{', '.join(known_types())}）")
        if not self.running:
            await self.start()
        data = dict(payload or {})
        resolved_account = self._resolve_account(
            job_type, {**data, **({"_accountId": account_id} if account_id else {})}
        )
        data["_accountId"] = resolved_account
        self._ensure_lane(resolved_account)
        job = store.create_job(
            job_type,
            data,
            created_by,
            priority=priority,
            account_id=resolved_account,
        )
        return job

    def progress(self, job_id: str, text: str, step: int | None = None) -> None:
        cur = store.get_job(job_id) or {}
        prog = cur.get("progress") or {}
        if not isinstance(prog, dict):
            prog = {}
        prog["text"] = text
        if step is not None:
            prog["step"] = step
        else:
            prog["step"] = int(prog.get("step") or 0) + 1
        prog["at"] = int(time.time() * 1000)
        store.update_job(job_id, progress=prog)

    @asynccontextmanager
    async def _identity_lease(self, account_id: str, job_id: str):
        account = accounts.get_account(account_id)
        identity_key = account.identity_key or account.id
        owner = f"{job_id}:{uuid.uuid4().hex[:12]}"
        while self._running:
            if store.acquire_identity_lease(identity_key, account.id, owner, 180):
                break
            await asyncio.sleep(0.5)
        else:
            raise asyncio.CancelledError

        async def renew() -> None:
            while True:
                await asyncio.sleep(30)
                if not store.renew_identity_lease(identity_key, owner, 180):
                    return

        renew_task = asyncio.create_task(renew())
        try:
            yield
        finally:
            renew_task.cancel()
            try:
                await renew_task
            except asyncio.CancelledError:
                pass
            store.release_identity_lease(identity_key, owner)

    # ------------------------------------------------------------------
    async def _loop(self, account_id: str) -> None:
        worker_id = self._worker_ids.get(
            account_id, f"{account_id}:{uuid.uuid4().hex[:10]}"
        )
        while self._running:
            if self._paused or self._safety_hold:
                await asyncio.sleep(0.2)
                continue
            job = await asyncio.to_thread(
                store.claim_next_job, account_id, worker_id, 180
            )
            if not job:
                await asyncio.sleep(0.5)
                continue
            while (self._paused or self._safety_hold) and self._running:
                await asyncio.sleep(0.2)
            if not self._running:
                return
            await self._run_one(str(job["id"]), account_id)

    async def _run_one(self, job_id: str, account_id: str) -> None:
        job = store.get_job(job_id)
        if not job:
            return
        if job.get("status") == "canceled":
            store.add_log(
                "info", "queue",
                f"作业 {job_id}（{job.get('type')}）已被取消，跳过执行",
            )
            return
        fn = _HANDLERS.get(job.get("type") or "")
        now = int(time.time() * 1000)
        self._currents[account_id] = {
            "id": job_id,
            "type": job.get("type"),
            "account_id": account_id,
            "started_at": now,
        }
        store.update_job(
            job_id, status="running", started_at=now,
            progress={"step": 0, "text": f"{account_id} 开始执行", "at": now},
        )
        jlog = f"job:{job_id}"
        store.add_log(
            "info", jlog,
            f"[{account_id}] 开始执行 {job.get('type')}｜参数 "
            f"{json.dumps(job.get('payload') or {}, ensure_ascii=False)[:400]}",
        )
        claim_owner = str(job.get("claimed_by") or self._worker_ids.get(account_id) or "")

        async def renew_claim() -> None:
            while True:
                await asyncio.sleep(30)
                if not store.renew_job_claim(job_id, claim_owner, 180):
                    return

        claim_task = asyncio.create_task(renew_claim())
        try:
            if fn is None:
                raise ValueError(f"没有注册处理器：{job.get('type')}")
            payload = dict(job.get("payload") or {})
            payload.setdefault("_jobId", job_id)
            payload.setdefault("_accountId", account_id)
            async with self._identity_lease(account_id, job_id):
                async with bridge_account(account_id):
                    result = await fn(payload)
            if job.get("type") == "flow.step":
                step_id = str(payload.get("step_id") or "")
                if step_id:
                    store.update_flow_step(step_id, result=result)
            finished = int(time.time() * 1000)
            if (store.get_job(job_id) or {}).get("status") == "canceled":
                store.update_job(
                    job_id, status="canceled", result=result,
                    finished_at=finished,
                    progress={"text": "已停止", "at": finished},
                )
                store.add_log(
                    "warn", jlog,
                    f"已按用户要求停止｜用时 {int((finished - now) / 1000)}s",
                )
            else:
                store.update_job(
                    job_id, status="done", result=result,
                    finished_at=finished,
                    progress={"text": "已完成", "at": finished},
                )
                store.add_log(
                    "info", jlog,
                    f"完成｜用时 {int((finished - now) / 1000)}s｜结果 "
                    f"{json.dumps(result, ensure_ascii=False, default=str)[:600]}",
                )
            self._processed += 1
        except asyncio.CancelledError:
            store.update_job(
                job_id, status="canceled", error="队列被停止",
                finished_at=int(time.time() * 1000),
            )
            raise
        except Exception as exc:  # noqa: BLE001
            self._failed += 1
            detail = str(exc) or exc.__class__.__name__
            if job.get("type") == "send.text":
                try:
                    from . import message_center_service

                    raw_payload = dict(job.get("payload") or {})
                    raw_payload.setdefault("_accountId", account_id)
                    if raw_payload.get("_messageCenterMessageId"):
                        await message_center_service.fail_manual_send(
                            raw_payload, detail,
                        )
                except Exception:
                    pass
            if job.get("type") == "flow.step":
                step_id = str((job.get("payload") or {}).get("step_id") or "")
                if step_id:
                    store.update_flow_step(step_id, result={"error": detail})
            store.update_job(
                job_id, status="failed", error=detail,
                finished_at=int(time.time() * 1000),
                progress={"text": "失败：" + detail[:200],
                          "at": int(time.time() * 1000)},
            )
            store.add_log("error", jlog, f"失败：{detail}")
            store.add_log(
                "error", "queue",
                f"[{account_id}] 作业 {job_id}（{job.get('type')}）失败：{detail}",
            )
            store.add_log("error", "queue", traceback.format_exc()[-1500:])
            try:
                from .alerts import notify_job_failure
                failed_job = {
                    **(job or {}),
                    "status": "failed",
                    "error": detail,
                    "started_at": (job or {}).get("started_at") or now,
                    "finished_at": int(time.time() * 1000),
                }
                asyncio.create_task(notify_job_failure(job_id, failed_job))
            except Exception:
                pass
        finally:
            self._currents.pop(account_id, None)
            claim_task.cancel()
            try:
                await claim_task
            except asyncio.CancelledError:
                pass
            store.release_job_claim(job_id, claim_owner)

    # ------------------------------------------------------------------
    def status(self) -> dict:
        lanes = {
            account_id: {
                "running": (
                    self._running
                    and account_id in self._workers
                    and not self._workers[account_id].done()
                ),
                "depth": store.queued_job_count(account_id),
                "current": self._currents.get(account_id),
            }
            for account_id, q in self._queues.items()
        }
        first_current = next(
            (item for item in self._currents.values() if item), None
        )
        return {
            "running": self.running,
            "paused": self._paused,
            "depth": sum(
                store.queued_job_count(account_id)
                for account_id in self._queues
            ),
            "current": first_current,
            "currents": list(self._currents.values()),
            "lanes": lanes,
            "concurrency": sum(1 for item in self._currents.values() if item),
            "processed": self._processed,
            "failed": self._failed,
            "uptime_sec": int(time.time() - self._started_at) if self._started_at else 0,
            "queued_in_db": store.count_jobs("queued"),
        }


queue = JobQueue()
