"""Watch part of a page and alert when it changes (a price, a stock label, a slot list)."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from bs4 import BeautifulSoup

from autokit.http import PoliteClient
from autokit.monitor.alerts import Alerter

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Change:
    url: str
    before: str | None
    after: str


class ChangeMonitor:
    def __init__(
        self,
        http: PoliteClient,
        alerter: Alerter,
        *,
        state_file: str | Path = "data/watch-state.json",
    ) -> None:
        self.http = http
        self.alerter = alerter
        self.state_file = Path(state_file)

    async def check(self, url: str, selector: str) -> Change | None:
        """Fetch the page once. Returns the change if the watched text differs from last time."""
        response = await self.http.get(url)
        response.raise_for_status()
        node = BeautifulSoup(response.text, "html.parser").select_one(selector)
        text = " ".join(node.get_text(" ").split()) if node else ""

        state = self._load()
        key = f"{url}#{selector}"
        previous = state.get(key)
        digest = hashlib.sha256(text.encode()).hexdigest()

        state[key] = {"hash": digest, "text": text, "checked_at": datetime.now(UTC).isoformat()}
        self._save(state)

        if previous is None:
            log.info("started watching %s (%s)", url, selector)
            return None
        if previous["hash"] == digest:
            return None

        change = Change(url=url, before=previous.get("text"), after=text)
        await self.alerter.send(
            f"Change detected on {url}",
            f"Before: {change.before}\nAfter: {change.after}",
        )
        return change

    def _load(self) -> dict[str, dict[str, str]]:
        if not self.state_file.exists():
            return {}
        data: dict[str, dict[str, str]] = json.loads(self.state_file.read_text())
        return data

    def _save(self, state: dict[str, dict[str, str]]) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False))
        tmp.replace(self.state_file)
