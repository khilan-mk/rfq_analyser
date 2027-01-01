"""One Excel file with the same sheets as the screen. Values only: change them in the tool, not here."""
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.compare import detailed, most_line, price_ranges, reply_status, show_day

INR = "[>=10000000]##\\,##\\,##\\,##0;[>=100000]##\\,##\\,##0;##,##0"
RED, AMBER, GREEN = ("FEE2E2", "991B1B"), ("FEF3C7", "92400E"), ("DCFCE7", "166534")
COLOURS = {"Yes": GREEN, "Qualified": GREEN, "No": RED, "Not qualified": RED, "Fail": RED, "Confirm": AMBER, "Warning": AMBER}
TINTS = {"bad": ("FEF2F2", "991B1B"), "good": ("F0FDF4", "166534")}
LINE = Border(bottom=Side(style="thin", color="D1D5DB"))


def _put(sheet, row, column, value, bold=False, head=False, needs=False):
    cell = sheet.cell(row, column, value)
    if isinstance(value, str):
        cell.data_type = "s"        # a supplier's text that starts with = must never become a formula
    number = isinstance(value, (int, float))
    cell.font = Font(name="Arial", size=10, bold=bold or head or needs, color="FFFFFF" if head else None)
    cell.alignment = Alignment(vertical="center" if head else "top", wrap_text=True, horizontal="right" if number else "left")
    if number:
        cell.number_format = INR
    if isinstance(value, date):
        cell.number_format = "d mmm yyyy"
    if head:
        cell.fill = PatternFill("solid", fgColor="1F2937")
    elif needs:
        cell.fill = PatternFill("solid", fgColor="E5E7EB")
    elif colour := COLOURS.get(value) if isinstance(value, str) else None:
        cell.fill, cell.font = PatternFill("solid", fgColor=colour[0]), Font(name="Arial", size=10, bold=True, color=colour[1])
    if not head:
        cell.border = LINE
    return cell


def _title(sheet, text, line):
    sheet["A1"], sheet["A2"] = text, line
    for cell, font in ((sheet["A1"], Font(name="Arial", size=15, bold=True)), (sheet["A2"], Font(name="Arial", size=10, color="4B5563"))):
        cell.font, cell.data_type = font, "s"
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation, sheet.page_setup.fitToHeight, sheet.sheet_properties.pageSetUpPr.fitToPage = "landscape", 0, True


def _widths(sheet, widths):
    for n, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(n)].width = width


def workbook(rfq, replies, result, today=None):
    return save(build(rfq, replies, result, today))


def build(rfq, replies, result, today=None, page=None, issues=None):
    """All sheets, or only one page. `issues` is the list as filtered on the screen."""
    book = Workbook()
    book.remove(book.active)
    makers = {"Summary": lambda sheet: _summary(sheet, rfq, result, today or date.today()), "Detailed": lambda sheet: _detailed(sheet, rfq, result),
              "Issues": lambda sheet: _issues(sheet, rfq, result, result.issues if issues is None else issues), "Replies": lambda sheet: _replies(sheet, rfq, replies, result)}
    for name in [page] if page else makers:
        makers[name](book.create_sheet(name))
    return book


def save(book):
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _summary(sheet, rfq, result, today):
    count = len(rfq.items)
    _title(sheet, f"Quote evaluation: {rfq.number}", f"{rfq.name}. {result.line} RFQ config revision {rfq.revision}, {show_day(today)}.")
    for n, text in enumerate(["Reply", "Supplier", "Status", "Rank or open points", "Matching items", "Qualified items", "Total before GST", "Reason", "Comment"], 1):
        _put(sheet, 4, n, text, head=True)
    _widths(sheet, [9, 28, 15, 22, 11, 14, 18, 60, 36])
    row = 5
    for s in result.suppliers:
        values = [s.code, s.name, s.status, s.note, f"{s.matching} of {count}", f"{s.qualified} of {count}", s.total, " ".join(t for t in (s.reason + ".", f"Total for {s.total_note}." if s.total_note else "") if t), s.reply.comment]
        for n, value in enumerate(values, 1):
            _put(sheet, row, n, value, bold=n == 2)
        row += 1
    row += 1
    sheet.cell(row, 1, "Price range per item").font = Font(name="Arial", size=12, bold=True)
    for n, text in ((2, "Item"), (3, "Lowest price"), (4, "Lowest from"), (6, "Highest price"), (7, "Highest from"), (8, "Most suppliers")):
        _put(sheet, row + 1, n, text, head=True)
    of = lambda p: p.supplier + {"Yes": "", "No": " (not qualified)"}.get(p.status, " (to confirm)")
    for row, r in enumerate(price_ranges(rfq, result), row + 2):
        ends = (r.points[0].price, of(r.points[0]), None, r.points[-1].price, of(r.points[-1])) if r.points else (None,) * 5
        for n, value in zip((2, 3, 4, 6, 7, 8), (r.item.name, *ends[:2], *ends[3:], most_line(r))):
            _put(sheet, row, n, value, bold=n == 2)
    sheet.freeze_panes = "C5"


def _detailed(sheet, rfq, result):
    columns, needs, rows, marks = detailed(rfq, result)
    _title(sheet, "Detailed: one row per reply", "Prices are for one item, before GST, delivered to site. The grey row is what the RFQ needs. Red: does not match, or still to confirm. Green: lowest price.")
    for n, (group, text) in enumerate(columns, 1):
        _put(sheet, 4, n, group, head=True)
        _put(sheet, 5, n, text, head=True)
    for r, values in enumerate([needs, *rows], 6):
        for n, value in enumerate(values, 1):
            if isinstance(value, list):     # the summary, one coloured line per point
                value = CellRichText(*[TextBlock(InlineFont(rFont="Arial", sz=10, color=TINTS[tone][1]), text + "\n" * (k < len(value))) for k, (text, tone) in enumerate(value, 1)])
            cell = _put(sheet, r, n, value, bold=n == 1, needs=r == 6)
            if r > 6 and (tone := marks[r - 7].get(n - 1)):
                cell.fill = PatternFill("solid", fgColor=TINTS[tone][0])
    wide = {"Offered": 26, "Price as quoted": 22, "Status": 46, "Freight": 22, "Payment": 18, "Supplier": 14, "Summary": 46}
    _widths(sheet, [wide.get(text, 14) for _, text in columns])
    sheet.freeze_panes = "B7"


def _replies(sheet, rfq, replies, result):
    _title(sheet, f"Replies: {rfq.number}", f"{rfq.name}. {result.line}")
    for n, text in enumerate(["Reply", "Supplier", "Files", "How it is read", "Status"], 1):
        _put(sheet, 3, n, text, head=True)
    found = {s.reply.id: s for s in result.suppliers}
    for row, r in enumerate(replies, 4):
        s = found.get(r.id)
        for n, value in enumerate([f"R-{r.number:02}", s.name if s else f"Reply {r.number}", ", ".join(r.files), r.how, reply_status(r, s)[0]], 1):
            _put(sheet, row, n, value, bold=n == 2)
    _widths(sheet, [9, 30, 46, 34, 30])
    sheet.freeze_panes = "A4"


def _issues(sheet, rfq, result, issues):
    names = {i.id: i.name for i in rfq.items}
    _title(sheet, "Issues: everything to check", f"{rfq.number}. {len(issues)} of {len(result.issues)} issues. The supplier\u2019s words are copied from the reply.")
    for n, text in enumerate(["Supplier", "Item", "Level", "What is wrong", "Supplier\u2019s words", "Resolved"], 1):
        _put(sheet, 3, n, text, head=True)
    for r, i in enumerate(issues, 4):
        for n, value in enumerate([i.supplier, names.get(i.item, "All items"), i.found, i.text, i.words, "Yes" if i.resolved else "No"], 1):
            cell = _put(sheet, r, n, value, bold=n == 1)
        if not i.resolved:      # "No" is red in the Detailed sheet, where it means not qualified
            cell.fill, cell.font = PatternFill(), Font(name="Arial", size=10)
    _widths(sheet, [16, 28, 12, 60, 50, 12])
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:F{3 + len(issues)}"
