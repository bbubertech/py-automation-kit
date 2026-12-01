"""One-page PDF summary for people who will not open a spreadsheet."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from autokit.scrape.books import Book


def write_books_pdf(
    books: list[Book], path: str | Path, *, title: str = "Catalogue report"
) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    prices = [float(b.price) for b in books]

    story = [
        Paragraph(title, styles["Title"]),
        Paragraph(datetime.now(UTC).strftime("Generated %Y-%m-%d %H:%M UTC"), styles["Normal"]),
        Spacer(1, 0.5 * cm),
        _table(
            [
                ["Books", str(len(books))],
                ["In stock", str(sum(b.in_stock for b in books))],
                ["Average price", f"{mean(prices):.2f}" if prices else "-"],
            ],
            header=False,
        ),
        Spacer(1, 0.6 * cm),
        Paragraph("Most expensive", styles["Heading2"]),
        _table(
            [["Title", "Price", "Rating"]]
            + [
                [b.title[:60], f"{b.currency}{b.price}", "★" * b.rating]
                for b in sorted(books, key=lambda b: b.price, reverse=True)[:10]
            ],
            header=True,
        ),
    ]

    SimpleDocTemplate(str(target), pagesize=A4, title=title).build(story)
    return target


def _table(rows: list[list[str]], *, header: bool) -> Table:
    table = Table(rows, hAlign="LEFT")
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D2D9")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    if header:
        style += [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A4D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ]
    table.setStyle(TableStyle(style))
    return table
