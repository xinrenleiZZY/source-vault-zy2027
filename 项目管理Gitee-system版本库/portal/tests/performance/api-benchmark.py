"""Run inside portal-api with: docker exec -i portal-api python -."""
from __future__ import annotations

import asyncio
import json
import os
import statistics
import time

import httpx


def percentile(values: list[float], point: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, int((len(ordered) - 1) * point + 0.999999))
    return ordered[index]


async def main() -> None:
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=30) as client:
        login = await client.post(
            "/api/auth/login",
            json={
                "username": os.environ["BOT_PORTAL_USERNAME"],
                "password": os.environ["BOT_PORTAL_PASSWORD"],
            },
        )
        login.raise_for_status()
        token = login.json()["access_token"]

    headers = {"Authorization": f"Bearer {token}"}
    endpoints = [
        "/api/auth/me",
        "/api/apps",
        "/api/users?page=1&page_size=20",
        "/api/analytics/dashboard",
    ]
    results = []
    for endpoint in endpoints:
        for concurrency in (1, 5, 10, 20):
            limits = httpx.Limits(
                max_connections=concurrency,
                max_keepalive_connections=concurrency,
            )
            async with httpx.AsyncClient(
                base_url="http://127.0.0.1:8000",
                timeout=60,
                limits=limits,
            ) as client:
                for _ in range(2):
                    await client.get(endpoint, headers=headers)
                semaphore = asyncio.Semaphore(concurrency)

                async def request() -> tuple[int, float]:
                    async with semaphore:
                        started = time.perf_counter()
                        response = await client.get(endpoint, headers=headers)
                        return response.status_code, (time.perf_counter() - started) * 1000

                started = time.perf_counter()
                samples = await asyncio.gather(*(request() for _ in range(30)))
                elapsed = time.perf_counter() - started
                timings = [sample[1] for sample in samples]
                results.append(
                    {
                        "endpoint": endpoint,
                        "concurrency": concurrency,
                        "rps": round(len(samples) / elapsed, 2),
                        "p50_ms": round(statistics.median(timings), 1),
                        "p95_ms": round(percentile(timings, 0.95), 1),
                        "errors": sum(1 for sample in samples if sample[0] != 200),
                    }
                )
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
