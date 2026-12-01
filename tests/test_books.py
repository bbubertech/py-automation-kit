from decimal import Decimal
from pathlib import Path

import respx
from openpyxl import load_workbook

from autokit.http import PoliteClient
from autokit.reports.excel import write_books_xlsx
from autokit.reports.pdf import write_books_pdf
from autokit.scrape.books import BASE_URL, crawl_catalogue, parse_listing
from autokit.scrape.storage import BookStore

FIXTURES = Path(__file__).parent / "fixtures" / "books"


def page(n: int) -> str:
    return (FIXTURES / f"page-{n}.html").read_text()


async def no_sleep(_: float) -> None:
    return None


def test_listing_page_is_parsed_into_books() -> None:
    listing = parse_listing(page(1), BASE_URL + "page-1.html")

    assert (listing.page, listing.page_count) == (1, 2)
    first = listing.books[0]
    assert first.title == "A Light in the Attic"
    assert first.price == Decimal("51.77")
    assert first.currency == "£"
    assert first.rating == 3
    assert first.in_stock is True
    assert first.url == BASE_URL + "a-light-in-the-attic_1000/index.html"


@respx.mock
async def test_catalogue_crawl_reads_every_page_and_dedupes() -> None:
    respx.get("https://books.toscrape.com/robots.txt").respond(404)
    respx.get(BASE_URL + "page-1.html").respond(200, text=page(1))
    respx.get(BASE_URL + "page-2.html").respond(200, text=page(2))

    async with PoliteClient(user_agent="t", requests_per_second=1000, sleep=no_sleep) as http:
        books = await crawl_catalogue(http)

    assert sorted(b.title for b in books) == [
        "A Light in the Attic",
        "Soumission",
        "Tipping the Velvet",
    ]
    assert next(b for b in books if b.title == "Soumission").in_stock is False


def test_store_upserts_instead_of_duplicating() -> None:
    books = parse_listing(page(1), BASE_URL).books
    store = BookStore(":memory:")

    store.upsert(books)
    store.upsert(books)

    assert len(store.all()) == 2


def test_excel_report_has_data_and_summary(tmp_path: Path) -> None:
    books = parse_listing(page(1), BASE_URL).books

    path = write_books_xlsx(books, tmp_path / "books.xlsx")

    wb = load_workbook(path)
    sheet = wb["Books"]
    assert [c.value for c in sheet[1]][:2] == ["Title", "Price"]
    assert sheet.max_row == 3
    assert sheet.freeze_panes == "A2"
    assert wb["Summary"]["B1"].value == 2


def test_pdf_report_is_written(tmp_path: Path) -> None:
    books = parse_listing(page(1), BASE_URL).books

    path = write_books_pdf(books, tmp_path / "books.pdf")

    assert path.read_bytes().startswith(b"%PDF")
