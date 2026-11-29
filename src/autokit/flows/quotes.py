"""Example flow: log in to quotes.toscrape.com and read the quotes on the first page.

quotes.toscrape.com is a sandbox built for scraping practice and accepts any login.
"""

from __future__ import annotations

from autokit.browser import Click, Extract, Fill, Flow, Goto, WaitFor

BASE_URL = "https://quotes.toscrape.com"


def login_and_collect(username: str, password: str, base_url: str = BASE_URL) -> Flow:
    return Flow(
        name="quotes-login",
        steps=[
            Goto(f"{base_url}/login"),
            Fill("#username", username),
            Fill("#password", password, secret=True),
            Click("input[type=submit]"),
            WaitFor("a[href='/logout']"),
            Extract("quotes", ".quote .text", many=True),
            Extract("authors", ".quote .author", many=True),
        ],
    )
