"""SQLite storage for crawled books. Re-running a crawl updates rows instead of duplicating them."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path

from autokit.scrape.books import Book

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    url TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    price TEXT NOT NULL,
    currency TEXT NOT NULL,
    rating INTEGER NOT NULL,
    in_stock INTEGER NOT NULL,
    first_seen TEXT NOT NULL DEFAULT (datetime('now')),
    last_seen TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class BookStore:
    def __init__(self, path: str | Path) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def upsert(self, books: Iterable[Book]) -> int:
        rows = [
            (b.url, b.title, str(b.price), b.currency, b.rating, int(b.in_stock)) for b in books
        ]
        with self.db:
            self.db.executemany(
                """
                INSERT INTO books (url, title, price, currency, rating, in_stock)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    title = excluded.title,
                    price = excluded.price,
                    rating = excluded.rating,
                    in_stock = excluded.in_stock,
                    last_seen = datetime('now')
                """,
                rows,
            )
        return len(rows)

    def all(self) -> list[Book]:
        cursor = self.db.execute(
            "SELECT url, title, price, currency, rating, in_stock FROM books ORDER BY title"
        )
        return [
            Book(url=u, title=t, price=Decimal(p), currency=c, rating=r, in_stock=bool(s))
            for u, t, p, c, r, s in cursor
        ]

    def close(self) -> None:
        self.db.close()
