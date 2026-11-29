"""Small step-based runner for browser flows on Playwright.

A flow is a list of plain steps (go to, fill, click, wait, extract, download).
Keeping flows as data makes them easy to read, log and test, and the runner
takes care of the parts every flow needs: timeouts, saving the login session,
and a screenshot of the page when a step fails.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from playwright.async_api import Browser, BrowserContext, Page, async_playwright
from playwright.async_api import Error as PlaywrightError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Goto:
    url: str


@dataclass(frozen=True, slots=True)
class Fill:
    selector: str
    value: str
    secret: bool = False


@dataclass(frozen=True, slots=True)
class Click:
    selector: str


@dataclass(frozen=True, slots=True)
class WaitFor:
    selector: str
    state: Literal["attached", "detached", "visible", "hidden"] = "visible"


@dataclass(frozen=True, slots=True)
class Extract:
    """Read text (or an attribute) of the first match, or of every match with many=True."""

    name: str
    selector: str
    attribute: str | None = None
    many: bool = False


@dataclass(frozen=True, slots=True)
class Download:
    selector: str
    directory: str = "downloads"


@dataclass(frozen=True, slots=True)
class Screenshot:
    path: str


Step = Goto | Fill | Click | WaitFor | Extract | Download | Screenshot


@dataclass(slots=True)
class Flow:
    name: str
    steps: list[Step]


@dataclass(slots=True)
class FlowResult:
    data: dict[str, Any] = field(default_factory=dict)
    downloads: list[Path] = field(default_factory=list)
    seconds: float = 0.0


class FlowError(Exception):
    def __init__(
        self, flow: str, index: int, step: Step, cause: Exception, screenshot: Path | None
    ):
        self.flow = flow
        self.index = index
        self.step = step
        self.screenshot = screenshot
        where = f" (screenshot: {screenshot})" if screenshot else ""
        super().__init__(f"{flow}: step {index + 1} {describe(step)} failed: {cause}{where}")


def describe(step: Step) -> str:
    if isinstance(step, Fill) and step.secret:
        return f"Fill({step.selector!r}, '***')"
    return repr(step)


class FlowRunner:
    def __init__(
        self,
        *,
        headless: bool = True,
        timeout_ms: int = 15_000,
        storage_state: str | Path | None = None,
        artifacts_dir: str | Path = "reports/flows",
    ) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.storage_state = Path(storage_state) if storage_state else None
        self.artifacts_dir = Path(artifacts_dir)

    async def run(self, flow: Flow) -> FlowResult:
        started = time.perf_counter()
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(**self._launch_options())
            try:
                context = await self._new_context(browser)
                page = await context.new_page()
                page.set_default_timeout(self.timeout_ms)
                result = await self._run_steps(flow, page)
                if self.storage_state:
                    self.storage_state.parent.mkdir(parents=True, exist_ok=True)
                    await context.storage_state(path=str(self.storage_state))
            finally:
                await browser.close()
        result.seconds = time.perf_counter() - started
        log.info("flow %s finished in %.1fs", flow.name, result.seconds)
        return result

    async def _run_steps(self, flow: Flow, page: Page) -> FlowResult:
        result = FlowResult()
        for index, step in enumerate(flow.steps):
            log.debug("%s: step %d %s", flow.name, index + 1, describe(step))
            try:
                await self._run_step(step, page, result)
            except PlaywrightError as exc:
                shot = await self._failure_screenshot(flow, index, page)
                raise FlowError(flow.name, index, step, exc, shot) from exc
        return result

    async def _run_step(self, step: Step, page: Page, result: FlowResult) -> None:
        match step:
            case Goto(url):
                await page.goto(url)
            case Fill(selector, value, _):
                await page.fill(selector, value)
            case Click(selector):
                await page.click(selector)
            case WaitFor(selector, state):
                await page.wait_for_selector(selector, state=state)
            case Extract(name, selector, attribute, many):
                result.data[name] = await self._extract(page, selector, attribute, many)
            case Download(selector, directory):
                async with page.expect_download() as info:
                    await page.click(selector)
                download = await info.value
                target = Path(directory) / download.suggested_filename
                target.parent.mkdir(parents=True, exist_ok=True)
                await download.save_as(target)
                result.downloads.append(target)
            case Screenshot(path):
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                await page.screenshot(path=path, full_page=True)

    @staticmethod
    async def _extract(page: Page, selector: str, attribute: str | None, many: bool) -> Any:
        locator = page.locator(selector)
        if many:
            if attribute:
                return [await item.get_attribute(attribute) for item in await locator.all()]
            return [text.strip() for text in await locator.all_inner_texts()]
        first = locator.first
        if attribute:
            return await first.get_attribute(attribute)
        return (await first.inner_text()).strip()

    async def _new_context(self, browser: Browser) -> BrowserContext:
        if self.storage_state and self.storage_state.exists():
            return await browser.new_context(storage_state=str(self.storage_state))
        return await browser.new_context()

    async def _failure_screenshot(self, flow: Flow, index: int, page: Page) -> Path | None:
        path = self.artifacts_dir / f"{flow.name}-step{index + 1}-{int(time.time())}.png"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            await page.screenshot(path=str(path), full_page=True)
        except PlaywrightError:
            return None
        return path

    def _launch_options(self) -> dict[str, Any]:
        options: dict[str, Any] = {"headless": self.headless}
        # Lets the runner use an installed Chrome instead of Playwright's bundled build.
        if executable := os.environ.get("AUTOKIT_CHROMIUM_PATH"):
            options["executable_path"] = executable
        return options
