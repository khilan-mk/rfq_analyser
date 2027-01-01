"""Downloads: every page as PDF, CSV and Excel, all made from the same sheets."""
import csv
import io
import re

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from src import compare, downloads
from tests.reply_answers import TODAY, benchmark_rfq, five
from tests.test_replies import run


@pytest.fixture
def made():
    rfq = benchmark_rfq()
    replies = five(rfq)
    result = run(rfq, replies)
    return lambda kind, page=None, **more: downloads.make(kind, rfq, replies, result, page, today=TODAY, **more)


def rows(data):
    assert data.startswith(b"\xef\xbb\xbf")     # without this mark Excel shows the rupee sign wrongly
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def text(data):
    return " ".join(" ".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages).split())


def test_csv_of_each_page(made):
    summary = rows(made("csv", "Summary"))
    assert summary[0][:3] == ["Reply", "Supplier", "Status"] and "1618000" in summary[1]
    detailed = rows(made("csv", "Detailed"))
    assert "Hydraulic hose assembly: Total before GST" in detailed[0] and detailed[1][0] == "RFQ needs" and "2026-11-12" in detailed[2]
    assert "Delivery 14 days late" in detailed[5][-1]
    assert rows(made("csv", "Issues"))[0][-1] == "Resolved"
    assert rows(made("csv", "Replies"))[1][:2] == ["R-01", "Apex Industrial Supplies"]


def test_csv_text_is_never_a_formula(made):
    rfq = benchmark_rfq()
    replies = five(rfq)
    replies[0].comment = "=HYPERLINK(1)"
    data = downloads.make("csv", rfq, replies, run(rfq, replies), "Summary", today=TODAY)
    assert "'=HYPERLINK(1)" in rows(data)[1]


@pytest.mark.parametrize("page, words", [
    ("Replies", ["Apex Industrial Supplies", "sunrise_scan.pdf", "Compare with the scan"]),
    ("Summary", ["16,18,000", "Price range per item", "3 of 5 between", "Ask if \u20b914,750 includes GST"]),
    ("Detailed", ["Hydraulic hose assembly", "Delivery 14 days late", "RFQ needs", "Meridian", "4,62,000"]),
    ("Issues", ["TQ is not an approved make", "Resolved"])])
def test_pdf_of_each_page(made, page, words):
    found = text(made("pdf", page))
    for word in words:
        assert word in found, word


def test_all_pages_together(made):
    assert load_workbook(io.BytesIO(made("xlsx"))).sheetnames == ["Summary", "Detailed", "Issues", "Replies"]
    assert load_workbook(io.BytesIO(made("xlsx", "Issues"))).sheetnames == ["Issues"]
    found = text(made("pdf"))
    assert "Quote evaluation" in found and "Issues:" in found and "Detailed:" in found


def test_chart_colour_does_not_leak_into_the_next_table(made):
    """The last chart dot is dark green. Cells without a colour must not be filled with it."""
    streams = [page.get_contents().get_data().decode("latin-1") for page in PdfReader(io.BytesIO(made("pdf"))).pages if "RFQ needs" in page.extract_text()]
    assert streams
    for stream in streams:
        colour = ""
        for line in stream.splitlines():
            if found := re.search(r"([\d.]+ [\d.]+ [\d.]+) rg", line):
                colour = found[1]
            if re.search(r" re [fB]", line):
                assert not colour.startswith("0.0863 0.3961"), line


def test_issues_download_is_the_filtered_list(made):
    rfq = benchmark_rfq()
    some = [i for i in run(rfq, five(rfq)).issues if i.supplier == "Bharat"]
    data = made("csv", "Issues", issues=some)
    assert len(rows(data)) == len(some) + 1 and {r[0] for r in rows(data)[1:]} == {"Bharat"}


def test_pdf_with_many_suppliers_and_long_or_foreign_text():
    rfq = benchmark_rfq()
    replies = five(rfq) + five(rfq)
    for n, r in enumerate(replies, 1):
        r.number, r.comment = n, "\u0939\u093f\u0928\u094d\u0926\u0940 " + "long words " * 300
    result = compare.evaluate(rfq, replies, TODAY)
    assert "R-10" in text(downloads.make("pdf", rfq, replies, result, today=TODAY))
