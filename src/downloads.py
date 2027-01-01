"""One page, or all of them, as Excel, CSV or PDF. CSV and PDF are read from the Excel sheets, so the numbers are always the same."""
import csv
import io
from datetime import date
from pathlib import Path

from fpdf import FPDF, FontFace

from src import excel
from src.compare import STATUS, cheapest_line, inr, most_line, place, price_ranges, show_day, spots

FONTS = Path(__file__).resolve().parent.parent / "assets"
TYPES = {"pdf": "PDF", "csv": "CSV", "xlsx": "Excel"}
HEAD = {"Summary": 4, "Detailed": 5, "Issues": 3, "Replies": 3}     # the row with the headings
ACROSS = 6      # suppliers side by side on one PDF page


def make(kind, rfq, replies, result, page=None, issues=None, today=None):
    book = excel.build(rfq, replies, result, today, page, issues)
    if kind == "xlsx":
        return excel.save(book)
    return _csv(book[page]) if kind == "csv" else _pdf(book, rfq, price_ranges(rfq, result))


def _rows(sheet):
    """From the headings down. The two heading rows of Detailed become one."""
    head = HEAD[sheet.title]
    rows = [list(r) for r in sheet.iter_rows(min_row=head)]
    return rows, [f"{group}: {cell.value}" if group else cell.value for group, cell in zip((c.value for c in sheet[head - 1]), rows[0])] if sheet.title == "Detailed" else [c.value for c in rows[0]]


# ---------- CSV ----------

def _csv(sheet):
    def value(v):
        if isinstance(v, date):
            return f"{v:%Y-%m-%d}"
        # a supplier's text that starts like a formula must stay text when the file is opened in Excel
        return "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else "" if v is None else str(v)

    rows, head = _rows(sheet)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([value(h) for h in head])
    writer.writerows([value(c.value) for c in row] for row in rows[1:])
    return out.getvalue().encode("utf-8-sig")


# ---------- PDF ----------

class _Paper(FPDF):
    label = ""

    def footer(self):
        self.set_y(-10)
        self.set_font("sans", size=8)
        self.set_text_color(107, 114, 128)
        self.cell(0, 5, self.label)
        self.set_x(self.l_margin)
        self.cell(0, 5, f"Page {self.page_no()} of {{nb}}", align="R")


def _shown(cell):
    v = cell.value
    return "" if v is None else show_day(v) if isinstance(v, date) else inr(round(v) if abs(v) >= 1000 else v) if isinstance(v, (int, float)) else str(v)


def _look(cell):
    colour = lambda c: tuple(int(c.rgb[-6:][n:n + 2], 16) for n in (0, 2, 4)) if c is not None and isinstance(c.rgb, str) else None
    return FontFace(emphasis="BOLD" if cell.font.b else "", color=colour(cell.font.color) or (0, 0, 0), fill_color=colour(cell.fill.fgColor) if cell.fill.fill_type else (255, 255, 255))


def _pdf(book, rfq, ranges):
    # ponytail: the font has Latin, Greek and Cyrillic letters. Others, such as Hindi, print as boxes: add a font when suppliers use them
    pdf = _Paper("landscape", "mm", "A4")
    pdf.label = f"{rfq.number}. Made with Quote Desk"
    pdf.add_font("sans", "", FONTS / "QuoteDeskSans-Regular.ttf")
    pdf.add_font("sans", "B", FONTS / "QuoteDeskSans-Bold.ttf")
    pdf.set_margins(12, 12)
    pdf.set_auto_page_break(True, 14)
    for sheet in book:
        pdf.add_page()
        _heading(pdf, sheet["A1"].value, 15)
        pdf.set_font("sans", size=9)
        pdf.set_text_color(75, 85, 99)
        pdf.multi_cell(0, 5, sheet["A2"].value, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
        (_sideways if sheet.title == "Detailed" else _blocks)(pdf, sheet)
        if sheet.title == "Summary":
            _chart(pdf, ranges)
    return bytes(pdf.output())


def _heading(pdf, text, size):
    pdf.set_font("sans", "B", size)
    pdf.set_text_color(0, 0, 0)
    pdf.multi_cell(0, size * 0.5, text, new_x="LMARGIN", new_y="NEXT")


def _table(pdf, rows, widths, right=()):
    """Rows of (text, look). The first row is repeated on every page."""
    pdf.set_font("sans", size=8)
    pdf.set_text_color(0, 0, 0)
    pdf.set_draw_color(209, 213, 219)
    pdf.set_fill_color(255, 255, 255)       # cells without a colour take the last one used, such as a chart dot
    with pdf.table(col_widths=widths, line_height=4, padding=1.2, borders_layout="HORIZONTAL_LINES", text_align=tuple("RIGHT" if n in right else "LEFT" for n in range(len(widths))),
                   headings_style=FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=(31, 41, 55))) as table:
        for row in rows:
            line = table.row()
            for text, look in row:
                line.cell(_fit(text), style=look)


def _fit(text):
    """A cell must fit on one page."""
    return text if len(text) <= 900 else text[:900].rstrip() + "\u2026 (the rest is in Excel)"


def _blocks(pdf, sheet):
    """Tables under each other, with an empty row between them. A row with one cell is the title of the next table."""
    block = []
    # on paper the price ranges are drawn, not listed
    for row in [*_rows(sheet)[0], []]:
        if any(c.value is not None for c in row) and not (sum(c.value is not None for c in row) == 1 and not block):
            block.append(row)
        elif block:
            used = [n for n in range(len(row or block[0])) if any(r[n].value is not None for r in block)]
            widths = [sheet.column_dimensions[block[0][n].column_letter].width for n in used]
            right = [k for k, n in enumerate(used) if any(isinstance(r[n].value, (int, float)) for r in block)]
            _table(pdf, [[(_shown(r[n]), None if r is block[0] else _look(r[n])) for n in used] for r in block], widths, right)
            block = []
        elif row and row[0].value:
            return


def _sideways(pdf, sheet):
    """The Detailed sheet is too wide for paper, so suppliers are side by side and the headings go down."""
    rows, _ = _rows(sheet)
    groups = [c.value for c in sheet[HEAD["Detailed"] - 1]]
    needs, suppliers = rows[1], rows[2:]
    for start in range(0, len(suppliers), ACROSS):
        if start:
            pdf.add_page()
        shown = [needs, *suppliers[start:start + ACROSS]]
        out = [[("", None), *((_shown(r[0]), None) for r in shown)]]
        for n in range(1, len(rows[0])):
            if groups[n] and groups[n] != groups[n - 1]:
                out.append([(groups[n], FontFace(emphasis="BOLD", fill_color=(229, 231, 235))), *[("", FontFace(fill_color=(229, 231, 235)))] * len(shown)])
            elif n > 1 and groups[n - 1] and not groups[n]:
                out.append([("Terms and result", FontFace(emphasis="BOLD", fill_color=(229, 231, 235))), *[("", FontFace(fill_color=(229, 231, 235)))] * len(shown)])
            out.append([(_shown(rows[0][n]), FontFace(emphasis="BOLD")), *((_shown(r[n]), FontFace() if r is needs else _look(r[n])) for r in shown)])
        _table(pdf, out, [30, *[36] * len(shown)])


def _chart(pdf, ranges):
    """The same price lines as on the Summary page."""
    colours = {"Yes": (22, 101, 52), "No": (153, 27, 27)}
    left, span, tall = pdf.l_margin + 30, pdf.epw - 60, 56
    for n, r in enumerate(ranges):
        if pdf.will_page_break(tall + 14 * (not n)):
            pdf.add_page()
        if not n:
            pdf.ln(5)
            _heading(pdf, "Price range per item", 12)
            pdf.set_font("sans", size=8)
            pdf.set_text_color(75, 85, 99)
            pdf.cell(0, 5, "Each line runs from the lowest price to the highest, for one item before GST. Grey: where most suppliers are. The status is for that item only.", new_x="LMARGIN", new_y="NEXT")
        top = pdf.get_y() + 3
        pdf.set_xy(pdf.l_margin, top)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("sans", "B", 10)
        pdf.cell(0, 5, _short(pdf, r.item.name, pdf.epw), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("sans", size=8)
        notes = [cheapest_line(r)] + [f"Most suppliers: {most_line(r)}."] * bool(r.most) + [f"No price: {', '.join(r.missing)}."] * bool(r.missing)
        pdf.cell(0, 4, _short(pdf, " ".join(notes), pdf.epw))
        y, at = top + 32, lambda x: left + x / 100 * span
        if r.points:
            if r.most:
                low, high = (at(place(r, p)) for p in r.most[:2])
                pdf.set_fill_color(209, 213, 219)
                pdf.rect(low - 2.5, y - 2.5, high - low + 5, 5, "F")
            pdf.set_draw_color(107, 114, 128)
            pdf.set_line_width(0.4)
            pdf.line(left, y, left + span, y)
            pdf.set_text_color(75, 85, 99)
            for x, word in ((pdf.l_margin, "Low"), (left + span + 20, "High")):
                pdf.set_xy(x, y - 2)
                pdf.cell(10, 4, word)
        found = spots(r)
        pdf.set_line_width(0.15)
        for s in found:
            pdf.line(at(s.at), y, at(s.label), y + (-7 if s.above else 7))
        for s in found:
            x, colour = at(s.at), colours.get(s.point.status, (180, 83, 9))
            pdf.set_draw_color(*colour)
            pdf.set_fill_color(*(colour if s.point.status in colours else (255, 255, 255)))
            pdf.set_line_width(0.5)
            if s.point.status == "No":
                pdf.polygon([(x, y - 1.7), (x + 1.7, y), (x, y + 1.7), (x - 1.7, y)], style="DF")
            else:
                pdf.ellipse(x - 1.4, y - 1.4, 2.8, 2.8, "DF")
            line = y + (-19 if s.above else 7.5)
            for text, bold, ink in ((s.point.supplier, "B", (0, 0, 0)), ("\u20b9" + inr(s.point.price), "", (0, 0, 0)), (STATUS.get(s.point.status, "To confirm"), "", colour)):
                pdf.set_font("sans", bold, 8)
                pdf.set_text_color(*ink)
                pdf.set_xy(at(s.label) - 15, line)
                pdf.cell(30, 3.8, _short(pdf, text, 30), align="C")
                line += 3.8
        pdf.set_line_width(0.2)
        pdf.set_xy(pdf.l_margin, top + tall - 3)


def _short(pdf, text, width):
    while text and pdf.get_string_width(text) > width - 2:
        text = text[:-2].rstrip("\u2026") + "\u2026"
    return text
