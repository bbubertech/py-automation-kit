"""Excel report with a data sheet people can filter and a summary sheet."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from statistics import mean

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from autokit.scrape.books import Book

HEADER_FILL = PatternFill("solid", fgColor="1F3A4D")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def write_books_xlsx(books: list[Book], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    sheet = wb.active
    assert sheet is not None
    sheet.title = "Books"

    headers = ["Title", "Price", "Currency", "Rating", "In stock", "URL"]
    sheet.append(headers)
    for book in books:
        sheet.append(
            [
                book.title,
                float(book.price),
                book.currency,
                book.rating,
                "yes" if book.in_stock else "no",
                book.url,
            ]
        )

    for cell in sheet[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center")
    for cell in sheet["B"][1:]:
        cell.number_format = "0.00"

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for index, width in enumerate([60, 10, 10, 8, 10, 70], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width

    summary = wb.create_sheet("Summary")
    prices = [float(b.price) for b in books]
    summary.append(["Books", len(books)])
    summary.append(["In stock", sum(b.in_stock for b in books)])
    summary.append(["Average price", round(mean(prices), 2) if prices else 0])
    summary.append(["Highest price", max(prices, default=0)])
    summary.append([])
    summary.append(["Rating", "Books"])
    ratings = Counter(b.rating for b in books)
    for stars in range(5, 0, -1):
        summary.append([f"{stars} stars", ratings.get(stars, 0)])
    for row in (1, 2, 3, 4, 6):
        summary.cell(row=row, column=1).font = Font(bold=True)
    summary.column_dimensions["A"].width = 18

    wb.save(target)
    return target
