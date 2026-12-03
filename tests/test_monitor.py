import asyncio
import json
import logging
from pathlib import Path

import httpx
import respx
from fakeredis import FakeAsyncRedis

from autokit.http import PoliteClient
from autokit.logging import JsonFormatter
from autokit.monitor import ChangeMonitor, Heartbeat, WebhookAlerter, health_report
from autokit.queue import RedisQueue


class Recorder:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, subject: str, body: str) -> None:
        self.sent.append((subject, body))


async def no_sleep(_: float) -> None:
    return None


@respx.mock
async def test_change_monitor_alerts_only_when_the_watched_part_changes(tmp_path: Path) -> None:
    respx.get("https://shop.test/robots.txt").respond(404)
    respx.get("https://shop.test/item").mock(
        side_effect=[
            httpx.Response(200, text="<p class='price'>£10</p><p>ad 1</p>"),
            httpx.Response(200, text="<p class='price'>£10</p><p>ad 2</p>"),
            httpx.Response(200, text="<p class='price'>£8</p>"),
        ]
    )
    alerts = Recorder()

    async with PoliteClient(user_agent="t", requests_per_second=1000, sleep=no_sleep) as http:
        monitor = ChangeMonitor(http, alerts, state_file=tmp_path / "state.json")
        assert await monitor.check("https://shop.test/item", ".price") is None
        assert await monitor.check("https://shop.test/item", ".price") is None
        change = await monitor.check("https://shop.test/item", ".price")

    assert change is not None and (change.before, change.after) == ("£10", "£8")
    assert len(alerts.sent) == 1


@respx.mock
async def test_webhook_alerter_posts_a_chat_message() -> None:
    route = respx.post("https://chat.test/hook").respond(200)

    await WebhookAlerter("https://chat.test/hook").send("Price dropped", "£10 -> £8")

    assert json.loads(route.calls.last.request.content) == {"text": "*Price dropped*\n£10 -> £8"}


async def test_health_reports_live_workers_and_dead_jobs() -> None:
    queue = RedisQueue(FakeAsyncRedis(), "health")

    report = await health_report(queue)
    assert report["healthy"] is False
    assert "no live workers" in report["problems"]

    beat = Heartbeat(queue)
    await beat.beat(processed=3)
    report = await health_report(queue)
    assert report["healthy"] is True
    assert report["workers"][beat.worker_id]["processed"] == 3

    await queue.redis.rpush(queue.dead_key, "{}")
    assert (await health_report(queue))["healthy"] is False


async def test_heartbeat_key_is_removed_on_shutdown() -> None:
    queue = RedisQueue(FakeAsyncRedis(), "hb")
    stop = asyncio.Event()
    beat = Heartbeat(queue, every=0.01)

    runner = asyncio.create_task(beat.run(stop))
    await asyncio.sleep(0.03)
    assert await queue.redis.exists(beat.key)

    stop.set()
    await runner
    assert not await queue.redis.exists(beat.key)


def test_json_log_lines() -> None:
    record = logging.LogRecord(
        "autokit.test", logging.INFO, __file__, 1, "hello %s", ("world",), None
    )

    line = json.loads(JsonFormatter().format(record))

    assert line["message"] == "hello world"
    assert line["level"] == "info"
