"""Example tasks the worker can run: `autokit worker --import autokit.tasks`."""

from __future__ import annotations

from typing import Any

from autokit.config import load_settings
from autokit.queue import task


@task("books_report")
async def books_report(payload: dict[str, Any]) -> None:
    import argparse

    from autokit.cli import run_books

    args = argparse.Namespace(pages=payload.get("pages"), out=payload.get("out", "reports"))
    await run_books(load_settings(), args)
