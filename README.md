# py-automation-kit

Building blocks I reach for when writing automation jobs in Python: a Redis job queue
with retries, an async HTTP client that behaves well towards the sites it talks to,
browser flows on Playwright, and exports to Excel and PDF.

Examples only target sites made for scraping practice, such as
[books.toscrape.com](https://books.toscrape.com) and
[quotes.toscrape.com](https://quotes.toscrape.com).

## Architecture

```mermaid
flowchart LR
    CLI[autokit CLI] -->|enqueue| Q[(Redis queue)]
    Q -->|LMOVE| W[Worker]
    W -->|heartbeat| Q
    W --> T{Task}
    T --> H[PoliteClient<br/>robots, rate limit, retries]
    T --> B[FlowRunner<br/>Playwright]
    H --> S[(SQLite)]
    S --> R[Excel and PDF reports]
    M[ChangeMonitor] --> H
    M -->|on change| A[Webhook or e-mail alert]
    HC[autokit health] -->|reads heartbeats| Q
```

## Stack

- Python 3.12, asyncio
- httpx, Redis, Playwright, BeautifulSoup
- openpyxl and ReportLab for reports
- pytest, ruff and mypy (strict) on GitHub Actions

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Settings come from `AUTOKIT_*` environment variables (`AUTOKIT_REDIS_URL`,
`AUTOKIT_RPS`, `AUTOKIT_LOG_LEVEL`, ...). See `src/autokit/config.py`.

## Job queue

```python
from autokit.queue import RedisQueue, task

@task("send_report")
async def send_report(payload: dict) -> None:
    ...

await RedisQueue(redis).enqueue("send_report", {"week": 48}, max_attempts=5)
```

```bash
autokit worker --import myproject.tasks
```

Jobs move from `ready` to `processing` with an atomic `LMOVE`, so a crashed worker never
loses one: the worker puts jobs whose visibility deadline passed back on the queue.
Failures retry with exponential backoff and full jitter; after the last attempt the job
goes to a dead list with its error. `SIGTERM` lets the current job finish first.

## HTTP client

```python
from autokit.http import PoliteClient

async with PoliteClient(user_agent="my-bot/1.0 (+contact)", requests_per_second=2) as http:
    response = await http.get("https://books.toscrape.com/")
```

- checks `robots.txt` once per site and raises `Disallowed` for blocked paths
- spaces requests per host, with a separate lock per host
- retries 429, 5xx and network errors, using `Retry-After` when the server sends it
- keeps cookies for the session; `save_cookies` / `load_cookies` reuse a login later
- optional `ProxyPool` rotates proxies and rests the ones that fail

## Browser flows

Flows are lists of plain steps, so they read like a checklist and are easy to test:

```python
from autokit.browser import Click, Extract, Fill, Flow, FlowRunner, Goto, WaitFor

flow = Flow("quotes-login", [
    Goto("https://quotes.toscrape.com/login"),
    Fill("#username", "demo"),
    Fill("#password", "demo", secret=True),
    Click("input[type=submit]"),
    WaitFor("a[href='/logout']"),
    Extract("quotes", ".quote .text", many=True),
])
result = await FlowRunner(storage_state=".auth/quotes.json").run(flow)
```

The runner saves the browser session after a successful run and reuses it next time,
masks secret values in logs, and saves a full-page screenshot when a step fails.

```bash
autokit quotes --headed
```

## Scraping pipeline and reports

```bash
autokit books --pages 5 --out reports
```

1. Reads page 1 of the books.toscrape.com catalogue to learn the page count, then
   fetches the other pages concurrently (bounded by a semaphore and the rate limiter).
2. Parses each product card into a typed `Book` (price as `Decimal`, rating 1 to 5).
3. Upserts into SQLite keyed by URL, so running it again updates rows instead of
   duplicating them and keeps `first_seen` / `last_seen`.
4. Writes `books.xlsx` (header styling, frozen header row, filters, summary sheet) and a
   one-page `books.pdf` summary.

## Monitoring

- Each worker writes a heartbeat key with a 30 second TTL. `autokit health` lists live
  workers and queue sizes and exits with 1 when no worker is alive or jobs pile up in the
  dead list, so it works as a Docker health check or a cron alert.
- `autokit watch --url ... --selector ... --every 900 --webhook https://...` watches one
  part of a page (a price, a stock label) and posts to a chat webhook when it changes.
  `SmtpAlerter` sends e-mail instead.
- `AUTOKIT_LOG_FORMAT=json` prints one JSON object per log line.

## Docker

```bash
docker compose up -d --build
docker compose run --rm worker books --pages 3
docker compose run --rm worker health
```

The image installs Chromium with Playwright, so browser flows run inside it too.

## Roadmap

- [x] Project setup, CI
- [x] Redis job queue and worker with retries
- [x] Async HTTP client with rate limiting and retries
- [x] Browser flows on Playwright
- [x] Scraping pipeline and Excel/PDF reports
- [x] Monitoring, alerts and Docker
