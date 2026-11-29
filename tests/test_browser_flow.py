import threading
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from autokit.browser import Click, Download, Extract, Flow, FlowError, FlowRunner, Goto, WaitFor
from autokit.flows.quotes import login_and_collect

SITE = Path(__file__).parent / "fixtures" / "site"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture(scope="module")
def site() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(SITE)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def fixture_login_flow(site: str) -> Flow:
    flow = login_and_collect("demo", "demo", base_url=site)
    flow.steps[0] = Goto(f"{site}/login.html")
    return flow


async def test_login_flow_collects_data_and_saves_the_session(site: str, tmp_path: Path) -> None:
    state = tmp_path / "state.json"
    runner = FlowRunner(storage_state=state, artifacts_dir=tmp_path)

    result = await runner.run(fixture_login_flow(site))

    assert result.data["quotes"] == ["First quote", "Second quote"]
    assert result.data["authors"] == ["Ada", "Alan"]
    assert state.exists()


async def test_downloads_are_saved(site: str, tmp_path: Path) -> None:
    flow = Flow(
        "export",
        [Goto(f"{site}/quotes.html"), Download("#export", directory=str(tmp_path / "dl"))],
    )

    result = await FlowRunner(artifacts_dir=tmp_path).run(flow)

    assert result.downloads[0].read_text().startswith("author,quote")


async def test_a_failing_step_raises_with_a_screenshot(site: str, tmp_path: Path) -> None:
    flow = Flow(
        "broken",
        [Goto(f"{site}/quotes.html"), WaitFor("#does-not-exist"), Extract("x", ".text")],
    )

    with pytest.raises(FlowError) as info:
        await FlowRunner(timeout_ms=500, artifacts_dir=tmp_path).run(flow)

    assert info.value.index == 1
    assert info.value.screenshot is not None and info.value.screenshot.exists()


def test_secrets_are_masked_in_step_descriptions() -> None:
    flow = login_and_collect("demo", "hunter2")

    assert "hunter2" not in str(FlowError("f", 2, flow.steps[2], RuntimeError("x"), None))
    assert isinstance(flow.steps[3], Click)
