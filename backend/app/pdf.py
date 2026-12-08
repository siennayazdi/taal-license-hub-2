"""A small PDF writer for invoices and the audit report, with Hebrew and Arabic support.

Text is drawn with an embedded Unicode font (DejaVu Sans, bundled in app/fonts; override with PDF_FONT_PATH).
Right-to-left text is prepared in two steps before drawing:
  1. Arabic letters are reshaped into their joined forms (arabic-reshaper), because PDFs draw glyphs as given.
  2. The line is reordered for display with the Unicode bidirectional algorithm (python-bidi).
Lines that start with a right-to-left letter are right-aligned.
"""
import io
import unicodedata
from functools import lru_cache
from pathlib import Path

import arabic_reshaper
from bidi import get_display
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .config import get_settings

FONT_DIR = Path(__file__).parent / "fonts"
LEFT, RIGHT, TOP, BOTTOM = 50, 545, 790, 50  # points on an A4 page
BODY_PT, TITLE_PT, LEADING = 10, 14, 14

_reshaper = arabic_reshaper.ArabicReshaper(configuration={"support_ligatures": True})


@lru_cache(maxsize=1)
def _fonts() -> tuple[str, str]:
    """Register the regular and bold fonts once and return their names."""
    custom = get_settings().pdf_font_path
    regular = Path(custom) if custom else FONT_DIR / "DejaVuSans.ttf"
    bold = regular.with_name(regular.stem + "-Bold" + regular.suffix)
    if not bold.exists():
        bold = regular
    pdfmetrics.registerFont(TTFont("HubSans", str(regular)))
    pdfmetrics.registerFont(TTFont("HubSans-Bold", str(bold)))
    return "HubSans", "HubSans-Bold"


def is_rtl(text: str) -> bool:
    """True when the first letter with a direction is Hebrew or Arabic."""
    for ch in text:
        d = unicodedata.bidirectional(ch)
        if d in ("R", "AL"):
            return True
        if d == "L":
            return False
    return False


def shape(text: str) -> str:
    """Return the text ready to draw left to right: Arabic joined, and right-to-left runs reordered."""
    if not any(unicodedata.bidirectional(c) in ("R", "AL") for c in text):
        return text
    joined = _reshaper.reshape(text)
    return get_display(joined, base_dir="R" if is_rtl(text) else "L")


def _wrap(text: str, font: str, size: int, width: float) -> list[str]:
    """Split a logical line into pieces that fit the width. Done before reordering so words stay in order."""
    if pdfmetrics.stringWidth(shape(text), font, size) <= width:
        return [text]
    pieces, current = [], ""
    for word in text.split(" "):
        trial = f"{current} {word}".strip()
        if current and pdfmetrics.stringWidth(shape(trial), font, size) > width:
            pieces.append(current)
            current = word
        else:
            current = trial
    pieces.append(current)
    return pieces


def _draw(c: canvas.Canvas, text: str, y: float, font: str, size: int) -> None:
    c.setFont(font, size)
    shown = shape(text)
    if is_rtl(text):
        c.drawRightString(RIGHT, y, shown)
    else:
        c.drawString(LEFT, y, shown)


def make_pdf(title: str, lines: list[str]) -> bytes:
    regular, bold = _fonts()
    width = RIGHT - LEFT
    # Wrap every line first so we know how many pages there are.
    wrapped: list[str] = []
    for line in lines:
        wrapped.extend(_wrap(line, regular, BODY_PT, width) if line else [""])
    first_top = TOP - 26
    per_page = int((first_top - BOTTOM) // LEADING) + 1
    pages = [wrapped[i:i + per_page] for i in range(0, max(len(wrapped), 1), per_page)] or [[]]

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(title[:200])
    for number, chunk in enumerate(pages, start=1):
        for piece in _wrap(title, bold, TITLE_PT, width)[:2]:
            _draw(c, piece, TOP, bold, TITLE_PT)
        y = first_top
        for line in chunk:
            if line:
                _draw(c, line, y, regular, BODY_PT)
            y -= LEADING
        c.setFont(regular, 8)
        c.drawString(LEFT, 30, f"Page {number} of {len(pages)}")
        c.showPage()
    c.save()
    return buf.getvalue()
