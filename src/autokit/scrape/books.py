"""Crawl the catalogue of books.toscrape.com, a sandbox made for scraping practice."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from autokit.http import PoliteClient

log = logging.getLogger(__name__)

BASE_URL = "https://books.toscrape.com/catalogue/"
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


@dataclass(frozen=True, slots=True)
class Book:
    url: str
    title: str
    price: Decimal
    currency: str
    rating: int
    in_stock: bool


@dataclass(frozen=True, slots=True)
class ListingPage:
    books: list[Book]
    page: int
    page_count: int


def parse_listing(html: str, page_url: str) -> ListingPage:
    soup = BeautifulSoup(html, "html.parser")
    books = [_parse_book(pod, page_url) for pod in soup.select("article.product_pod")]

    current = soup.select_one("ul.pager li.current")
    match = re.search(r"Page (\d+) of (\d+)", current.get_text()) if current else None
    page, count = (int(match[1]), int(match[2])) if match else (1, 1)

    return ListingPage(books=books, page=page, page_count=count)


def _parse_book(pod: Tag, page_url: str) -> Book:
    link = pod.select_one("h3 a")
    price = pod.select_one(".price_color")
    rating = pod.select_one("p.star-rating")
    stock = pod.select_one(".availability")
    if link is None or price is None:
        raise ValueError("product card without a title link or price")

    price_text = price.get_text(strip=True)
    amount = re.sub(r"[^\d.]", "", price_text)
    currency = price_text.replace(amount, "").strip() or "£"
    rating_class = (
        next((c for c in (rating.get("class") or []) if c in RATINGS), None) if rating else None
    )

    return Book(
        url=urljoin(page_url, str(link["href"])),
        title=str(link.get("title") or link.get_text(strip=True)),
        price=Decimal(amount),
        currency=currency,
        rating=RATINGS.get(str(rating_class), 0),
        in_stock=bool(stock and "in stock" in stock.get_text().lower()),
    )


async def crawl_catalogue(
    http: PoliteClient,
    *,
    base_url: str = BASE_URL,
    max_pages: int | None = None,
    concurrency: int = 4,
) -> list[Book]:
    """Read page 1 to learn the page count, then fetch the rest concurrently."""
    first = await _fetch_page(http, base_url, 1)
    last = first.page_count if max_pages is None else min(first.page_count, max_pages)
    log.info("catalogue has %d pages, reading %d", first.page_count, last)

    semaphore = asyncio.Semaphore(concurrency)

    async def fetch(n: int) -> ListingPage:
        async with semaphore:
            return await _fetch_page(http, base_url, n)

    rest = await asyncio.gather(*(fetch(n) for n in range(2, last + 1)))

    seen: dict[str, Book] = {}
    for listing in (first, *rest):
        for book in listing.books:
            seen.setdefault(book.url, book)
    return list(seen.values())


async def _fetch_page(http: PoliteClient, base_url: str, number: int) -> ListingPage:
    url = urljoin(base_url, f"page-{number}.html")
    response = await http.get(url)
    response.raise_for_status()
    return parse_listing(response.text, url)
