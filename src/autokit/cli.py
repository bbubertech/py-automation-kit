"""Command line entry point."""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
from collections.abc import Sequence

from autokit import __version__
from autokit.config import Settings, load_settings
from autokit.logging import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="autokit", description=__doc__)
    parser.add_argument("--version", action="version", version=f"autokit {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    worker = commands.add_parser("worker", help="run queued jobs")
    worker.add_argument(
        "--import",
        dest="modules",
        action="append",
        default=[],
        help="module that registers tasks with @task (repeatable)",
    )
    worker.add_argument("--queue", help="queue name (default: AUTOKIT_QUEUE)")
    worker.add_argument("--burst", action="store_true", help="exit when the queue is empty")

    quotes = commands.add_parser("quotes", help="log in to quotes.toscrape.com and print quotes")
    quotes.add_argument("--username", default="demo")
    quotes.add_argument("--password", default="demo")
    quotes.add_argument("--headed", action="store_true", help="show the browser window")

    return parser


async def run_quotes(args: argparse.Namespace) -> None:
    from autokit.browser import FlowRunner
    from autokit.flows.quotes import login_and_collect

    runner = FlowRunner(headless=not args.headed, storage_state=".auth/quotes.json")
    result = await runner.run(login_and_collect(args.username, args.password))
    print(json.dumps(result.data, indent=2, ensure_ascii=False))


async def run_worker(settings: Settings, args: argparse.Namespace) -> None:
    from redis.asyncio import Redis

    from autokit.queue import RedisQueue, Worker

    for module in args.modules:
        importlib.import_module(module)

    redis = Redis.from_url(settings.redis_url)
    worker = Worker(RedisQueue(redis, args.queue or settings.queue_name))
    worker.install_signal_handlers()
    try:
        await worker.run(burst=args.burst)
    finally:
        await redis.aclose()


def main(argv: Sequence[str] | None = None) -> int:
    settings = load_settings()
    configure_logging(settings.log_level)

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "worker":
        asyncio.run(run_worker(settings, args))
        return 0

    if args.command == "quotes":
        asyncio.run(run_quotes(args))
        return 0

    parser.print_help()
    return 0
