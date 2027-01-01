"""Turns the files of one supplier reply into text, and scans into pictures for the AI to copy out."""
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from typing import NamedTuple

import pypdfium2
from openpyxl import load_workbook
from PIL import Image, ImageOps

from src.source_check import MAX_CHARACTERS, MAX_MB, MAX_PAGES, InputError

KINDS = ["docx", "pdf", "xlsx", "png", "jpg", "jpeg", "webp", "txt", "csv"]
MAX_PICTURES, MAX_UNPACKED = 10, 50 * 1024 * 1024


class Files(NamedTuple):
    parts: list         # one per page or file, in order: text, or a picture as PNG
    how: str

    @property
    def pictures(self):
        return [p for p in self.parts if isinstance(p, bytes)]


def read_files(files):
    """`files` is a list of (name, bytes). Raises InputError with a message for the buyer."""
    parts, hows = [], []
    for name, data in files:
        kind = name.lower().rsplit(".", 1)[-1]
        size = len(data) / 1024 / 1024
        if kind == "xls":
            raise InputError(f"{name} is an old Excel file. Save it as .xlsx and add it again.")
        if kind not in KINDS:
            raise InputError(f"{name} is not a Word, PDF, Excel, image or text file.")
        if size > MAX_MB:
            raise InputError(f"{name} is {size:.1f} MB. The limit is {MAX_MB} MB.")
        reader, how = {"docx": (_word, "Text and tables from Word"), "xlsx": (_excel, "Cells, with merged cells filled in"), "pdf": (_pdf, "Text from the PDF"),
                       "txt": (_text, "Text, read directly"), "csv": (_text, "Text, read directly")}.get(kind, (_picture, ""))
        try:
            found = reader(data)
        except InputError as error:
            raise InputError(f"{name}: {error}") from None
        except Exception:  # each library raises its own errors for a damaged or locked file
            raise InputError(f"{name} could not be opened. Paste its text instead.") from None
        if not any(p if isinstance(p, bytes) else p.strip() for p in found):
            raise InputError(f"No text found in {name}. Paste its text instead.")
        parts += found
        hows.append("Picture, copied out by AI" if any(isinstance(p, bytes) for p in found) else how)
    result = Files(parts, hows[0] if len(hows) == 1 else "Both files, as one reply" if len(hows) == 2 else f"All {len(hows)} files, as one reply")
    if len(result.pictures) > MAX_PICTURES:
        raise InputError(f"This reply has {len(result.pictures)} scanned pages. The limit is {MAX_PICTURES}.")
    if sum(len(p) for p in parts if isinstance(p, str)) > MAX_CHARACTERS:
        raise InputError(f"This reply is too long to read. The limit is {MAX_CHARACTERS:,} characters.")
    return result


def join(files, copied):
    """The whole reply as text. `copied` holds the text of each picture."""
    copied = iter(copied)
    return "\n\n".join((next(copied) if isinstance(p, bytes) else p).strip() for p in files.parts)


def _text(data):
    try:
        return [data.decode("utf-8-sig")]
    except UnicodeDecodeError:
        return [data.decode("cp1252")]


def _open_zip(data):
    archive = zipfile.ZipFile(io.BytesIO(data))
    if sum(f.file_size for f in archive.infolist()) > MAX_UNPACKED:
        raise InputError("too large when unpacked. Paste its text instead.")
    return archive


def _word(data):
    """Paragraphs, and tables as rows. Tracked insertions count, tracked deletions do not."""
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def paragraph(p):
        return "".join(t.text or "" if t.tag == w + "t" else " " for t in p.iter() if t.tag in (w + "t", w + "tab", w + "br"))

    def lines(node):
        for child in node:
            if child.tag == w + "p":
                yield paragraph(child)
            elif child.tag == w + "tbl":
                for row in child.iter(w + "tr"):
                    yield " | ".join(" ".join(paragraph(p) for p in cell.iter(w + "p")) for cell in row.iter(w + "tc"))
            else:
                yield from lines(child)

    archive = _open_zip(data)
    names = ["word/document.xml"] + sorted(n for n in archive.namelist() if re.fullmatch(r"word/(header|footer)\d*\.xml", n))
    return ["\n".join(line for n in names for line in lines(ET.fromstring(archive.read(n))))]


def _cell(cell):
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, datetime):
        return f"{value:%d %b %Y}"
    if isinstance(value, float):
        if "," in cell.number_format:
            return f"{value:,.2f}".removesuffix(".00")
        return f"{value * 100:g}%" if "%" in cell.number_format else f"{round(value, 4):.4f}".rstrip("0").rstrip(".")
    if isinstance(value, int) and "," in cell.number_format:
        return f"{value:,}"         # as the supplier sees it
    return str(value)


def _excel(data):
    _open_zip(data)
    out = []
    for sheet in load_workbook(io.BytesIO(data), data_only=True).worksheets:
        if sheet.sheet_state != "visible":
            continue
        merged = {(r, c): area for area in sheet.merged_cells.ranges for r, c in ((r, c) for r in range(area.min_row, area.max_row + 1) for c in range(area.min_col, area.max_col + 1))}
        for row in sheet.iter_rows():
            values = []
            for cell in row:
                area = merged.get((cell.row, cell.column))
                if area and cell.column > area.min_col:
                    continue        # one merged value once per row, also when it spans many columns
                values.append(_cell(sheet.cell(area.min_row, area.min_col) if area else cell))
            if any(values):
                out.append(" | ".join(values).rstrip(" |"))
    return ["\n".join(out)]


def _pdf(data):
    document = pypdfium2.PdfDocument(data)
    if len(document) > MAX_PAGES:
        raise InputError(f"it has {len(document)} pages, the limit is {MAX_PAGES}.")
    parts = []
    for page in document:
        text = page.get_textpage().get_text_bounded().replace("\r\n", "\n")
        parts.append(text if text.strip() else _png(page.render(scale=2).to_pil()))
    return parts


def _picture(data):
    return [_png(ImageOps.exif_transpose(Image.open(io.BytesIO(data))))]


def _png(image):
    image = image.convert("RGB")
    image.thumbnail((2000, 2000))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
