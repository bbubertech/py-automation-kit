"""Worker heartbeats in Redis and a health check built on them."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import time
from typing import Any

from autokit.queue.redis_queue import RedisQueue


class Heartbeat:
    """Writes a key with a TTL every few seconds while the worker is alive.

    If the process dies or hangs, the key expires and the health check notices.
    """

    def __init__(self, queue: RedisQueue, *, every: float = 10, ttl: float = 30) -> None:
        self.queue = queue
        self.every = every
        self.ttl = ttl
        self.worker_id = f"{socket.gethostname()}:{os.getpid()}"
        self.key = f"autokit:{queue.name}:heartbeat:{self.worker_id}"

    async def beat(self, **stats: Any) -> None:
        payload = json.dumps({"at": time.time(), **stats})
        await self.queue.redis.set(self.key, payload, ex=int(self.ttl))

    async def run(self, stop: asyncio.Event, stats: Any = None) -> None:
        while not stop.is_set():
            extra = stats() if callable(stats) else {}
            await self.beat(**extra)
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.every)
            except TimeoutError:
                continue
        await self.queue.redis.delete(self.key)


async def health_report(queue: RedisQueue, *, max_dead: int = 0) -> dict[str, Any]:
    """Live workers, queue sizes and whether things look healthy."""
    workers = {}
    async for key in queue.redis.scan_iter(match=f"autokit:{queue.name}:heartbeat:*"):
        raw = await queue.redis.get(key)
        if raw:
            name = (key.decode() if isinstance(key, bytes) else key).rsplit(":heartbeat:", 1)[1]
            workers[name] = json.loads(raw)

    sizes = await queue.sizes()
    problems = []
    if not workers:
        problems.append("no live workers")
    if sizes["dead"] > max_dead:
        problems.append(f"{sizes['dead']} jobs in the dead list")

    return {"healthy": not problems, "problems": problems, "workers": workers, "queue": sizes}
