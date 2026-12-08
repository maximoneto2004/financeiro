"""Draw a report as a PDF with fpdf2 (pure Python, works offline on any OS).

Pages are phone-shaped (narrow and tall) because reports are read on WhatsApp."""

from __future__ import annotations

from fpdf import FPDF

from app.reports.blocks import (
    Bars,
    Block,
    Columns,
    Donut,
    Grid,
    Metrics,
    Note,
    Progress,
    Score,
    Section,
    Table,
)

PAGE = (128.0, 228.0)  # mm, about the proportion of a phone screen
MARGIN = 9.0

INK = (24, 24, 27)
MUTED = (113, 113, 122)
RULE = (228, 228, 231)
TONES = {
    "neutral": (37, 125, 224),
    "good": (4, 120, 87),
    "bad": (225, 29, 72),
    "accent": (124, 58, 237),
    "warning": (217, 119, 6),
}
REPLACEMENTS = {
    "\u203a": ">",
    "→": "->",
    "—": "-",
    "\u2013": "-",
    "…": "...",
    "≈": "~",
    "\u201c": '"',
    "\u201d": '"',
    "\u2018": "'",
    "\u2019": "'",
    "•": "-",
    "≥": ">=",
    "≤": "<=",
}


def clean(text: str) -> str:
    """The core PDF fonts cover Latin-1 (all Portuguese letters); map or drop anything else."""
    for src, dst in REPLACEMENTS.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", "ignore").decode("latin-1")


class ReportPDF(FPDF):
    def __init__(self, app_name: str, title: str, subtitle: str) -> None:
        super().__init__(format=PAGE)
        self.app_name, self.report_title, self.subtitle = app_name, title, subtitle
        self.set_auto_page_break(auto=True, margin=14)
        self.set_margins(MARGIN, MARGIN, MARGIN)

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, clean(f"{self.report_title} · {self.subtitle}"))
        self.ln(8)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, clean(f"{self.app_name} · gerado no seu computador"), align="L")
        self.cell(0, 6, f"{self.page_no()}/{{nb}}", align="R")


def render(app_name: str, title: str, subtitle: str, sections: list[Section]) -> bytes:
    pdf = ReportPDF(app_name, title, subtitle)
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.set_font("helvetica", "B", 20)
    pdf.set_text_color(*INK)
    pdf.cell(0, 10, clean(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 11)
    pdf.set_text_color(*MUTED)
    pdf.cell(0, 6, clean(subtitle), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    if not sections:
        _note(pdf, Note("Nada para mostrar neste período."))
    for section in sections:
        _section(pdf, section)
    return bytes(pdf.output())


def _section(pdf: ReportPDF, section: Section) -> None:
    if pdf.get_y() > pdf.h - 60:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_draw_color(*RULE)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)
    pdf.set_font("helvetica", "B", 13)
    pdf.set_text_color(*INK)
    pdf.cell(0, 8, clean(section.title), new_x="LMARGIN", new_y="NEXT")
    for block in section.blocks:
        _block(pdf, block)
        pdf.ln(2)


def _block(pdf: ReportPDF, block: Block) -> None:
    if isinstance(block, Metrics):
        _metrics(pdf, block)
    elif isinstance(block, Bars):
        _bars(pdf, block)
    elif isinstance(block, Table):
        _table(pdf, block)
    elif isinstance(block, Progress):
        _progress(pdf, block)
    elif isinstance(block, Columns):
        _columns(pdf, block)
    elif isinstance(block, Donut):
        _donut(pdf, block)
    elif isinstance(block, Grid):
        _grid(pdf, block)
    elif isinstance(block, Score):
        _score(pdf, block)
    else:
        _note(pdf, block)


def _metrics(pdf: ReportPDF, block: Metrics) -> None:
    per_row = 2
    width = (pdf.w - pdf.l_margin - pdf.r_margin) / per_row
    for start in range(0, len(block.items), per_row):
        row = block.items[start : start + per_row]
        if pdf.get_y() > pdf.h - 40:
            pdf.add_page()
        y = pdf.get_y()
        for i, metric in enumerate(row):
            x = pdf.l_margin + i * width
            pdf.set_xy(x, y)
            pdf.set_font("helvetica", "", 8)
            pdf.set_text_color(*MUTED)
            pdf.cell(width - 4, 5, clean(metric.label))
            pdf.set_xy(x, y + 5)
            pdf.set_font("helvetica", "B", 13)
            color = INK if metric.tone == "neutral" else TONES.get(metric.tone, INK)
            pdf.set_text_color(*color)
            pdf.cell(width - 4, 7, clean(metric.value))
            if metric.hint:
                pdf.set_xy(x, y + 12)
                pdf.set_font("helvetica", "", 7.5)
                pdf.set_text_color(*MUTED)
                pdf.cell(width - 4, 4, clean(metric.hint))
        pdf.set_xy(pdf.l_margin, y + 18)


def _bars(pdf: ReportPDF, block: Bars) -> None:
    if not block.items:
        return
    content = pdf.w - pdf.l_margin - pdf.r_margin
    label_w, text_w = content * 0.36, 28.0
    track = pdf.w - pdf.l_margin - pdf.r_margin - label_w - text_w - 4
    top = max(max(b.value, b.marker or 0) for b in block.items) or 1
    for bar in block.items:
        if pdf.get_y() > pdf.h - 20:
            pdf.add_page()
        y = pdf.get_y()
        pdf.set_font("helvetica", "", 9)
        pdf.set_text_color(*INK)
        pdf.set_xy(pdf.l_margin, y)
        pdf.cell(label_w, 6, _fit(pdf, clean(bar.label), label_w - 1.5))
        x0 = pdf.l_margin + label_w
        pdf.set_fill_color(244, 244, 245)
        pdf.rect(x0, y + 1.5, track, 3, style="F")
        width = max(track * bar.value / top, 0.6) if bar.value > 0 else 0
        if width:
            pdf.set_fill_color(*TONES.get(bar.tone, TONES["neutral"]))
            pdf.rect(x0, y + 1.5, width, 3, style="F")
        if bar.marker:
            mx = x0 + track * bar.marker / top
            pdf.set_draw_color(*INK)
            pdf.line(mx, y + 0.5, mx, y + 5.5)
        pdf.set_xy(x0 + track + 4, y)
        pdf.set_text_color(*MUTED)
        pdf.cell(text_w, 6, clean(bar.text), align="R")
        pdf.set_xy(pdf.l_margin, y + 6.5)


def _fit(pdf: ReportPDF, text: str, width: float) -> str:
    """Cut text to the real printed width of the current font, ending with '...'."""
    if pdf.get_string_width(text) <= width:
        return text
    while text and pdf.get_string_width(text + "...") > width:
        text = text[:-1]
    return text.rstrip() + "..."


def _table(pdf: ReportPDF, block: Table) -> None:
    if not block.rows:
        return
    total = pdf.w - pdf.l_margin - pdf.r_margin
    n = len(block.columns)
    # Each column gets the width of its longest value (capped); the longest text column
    # takes the rest.
    wide = max(range(n), key=lambda i: max(len(r[i]) for r in block.rows))
    widths = []
    for i in range(n):
        pdf.set_font("helvetica", "B", 8)
        need = pdf.get_string_width(clean(block.columns[i]))
        pdf.set_font("helvetica", "", 9)
        need = max([need] + [pdf.get_string_width(clean(r[i])) for r in block.rows])
        widths.append(min(need + 3, 26.0))
    widths[wide] = max(total - sum(w for i, w in enumerate(widths) if i != wide), 20.0)
    align = (block.align or "L" * n).ljust(n, "L")

    def header() -> None:
        pdf.set_font("helvetica", "B", 8)
        pdf.set_text_color(*MUTED)
        for i, col in enumerate(block.columns):
            pdf.cell(widths[i], 6, clean(col), align=align[i])
        pdf.ln(6)
        pdf.set_font("helvetica", "", 9)
        pdf.set_text_color(*INK)

    if pdf.get_y() > pdf.h - 40:  # not even the header and two rows fit: start on a new page
        pdf.add_page()
    header()
    for row in block.rows:
        if pdf.get_y() > pdf.h - 20:
            pdf.add_page()
            header()  # repeat the column names on the new page
        for i, value in enumerate(row):
            text = _fit(pdf, clean(value), widths[i] - 1.5)
            pdf.cell(widths[i], 5.5, text, align=align[i])
        pdf.ln(5.5)
        pdf.set_draw_color(*RULE)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())


def _progress(pdf: ReportPDF, block: Progress) -> None:
    y = pdf.get_y()
    total = pdf.w - pdf.l_margin - pdf.r_margin
    pdf.set_font("helvetica", "", 9)
    pdf.set_text_color(*INK)
    pdf.cell(total * 0.6, 6, clean(block.label))
    pdf.set_text_color(*MUTED)
    pdf.cell(total * 0.4, 6, clean(block.text), align="R")
    pdf.set_fill_color(244, 244, 245)
    pdf.rect(pdf.l_margin, y + 7, total, 3, style="F")
    tone = "bad" if block.share > 100 else "warning" if block.share >= 80 else "good"
    pdf.set_fill_color(*TONES[tone])
    pdf.rect(pdf.l_margin, y + 7, total * min(block.share, 100) / 100, 3, style="F")
    pdf.set_xy(pdf.l_margin, y + 12)


def _note(pdf: ReportPDF, block: Note) -> None:
    pdf.set_font("helvetica", "", 9)
    indent = 0 if block.tone == "neutral" else 3
    width = pdf.w - pdf.l_margin - pdf.r_margin - indent
    lines = pdf.multi_cell(width, 5, clean(block.text), dry_run=True, output="LINES")
    count = len(lines) if isinstance(lines, list) else 1
    if pdf.get_y() + 5 * count > pdf.h - pdf.b_margin:
        pdf.add_page()  # keep a note (and its colored bar) on one page
    if block.tone == "neutral":
        pdf.set_text_color(*MUTED)
        pdf.multi_cell(0, 5, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
        return
    color = TONES.get(block.tone, MUTED)
    y = pdf.get_y()
    pdf.set_x(pdf.l_margin + 3)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 5, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_fill_color(*color)
    pdf.rect(pdf.l_margin, y + 0.6, 1.2, max(pdf.get_y() - y - 1.2, 3.5), style="F")


def _hex(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _columns(pdf: ReportPDF, block: Columns) -> None:
    if not block.items:
        return
    height, label_h, value_h = 32.0, 5.0, 4.0
    if pdf.get_y() > pdf.h - (height + label_h + value_h + 18):
        pdf.add_page()
    top_y = pdf.get_y() + value_h
    base_y = top_y + height
    width = pdf.w - pdf.l_margin - pdf.r_margin
    slot = width / len(block.items)
    bar_w = min(slot * 0.62, 12.0)
    top = max([c.value for c in block.items] + [block.reference or 0]) or 1
    pdf.set_draw_color(*RULE)
    pdf.line(pdf.l_margin, base_y, pdf.l_margin + width, base_y)
    for i, col in enumerate(block.items):
        x = pdf.l_margin + i * slot + (slot - bar_w) / 2
        h = height * max(col.value, 0) / top
        if h > 0:
            pdf.set_fill_color(*TONES.get(col.tone, TONES["neutral"]))
            pdf.rect(x, base_y - max(h, 0.6), bar_w, max(h, 0.6), style="F")
        if col.text:
            pdf.set_font("helvetica", "", 6.5)
            pdf.set_text_color(*MUTED)
            pdf.set_xy(pdf.l_margin + i * slot, base_y - h - value_h)
            pdf.cell(slot, value_h, clean(col.text), align="C")
        pdf.set_font("helvetica", "", 7.5)
        pdf.set_text_color(*INK)
        pdf.set_xy(pdf.l_margin + i * slot, base_y + 0.8)
        pdf.cell(slot, label_h - 0.8, clean(col.label), align="C")
    if block.reference:
        ry = base_y - height * block.reference / top
        pdf.set_draw_color(*MUTED)
        pdf.set_dash_pattern(dash=1, gap=1)
        pdf.line(pdf.l_margin, ry, pdf.l_margin + width, ry)
        if block.reference_label:  # legend under the chart, never over the bars
            ly = base_y + label_h + 2.5
            pdf.line(pdf.l_margin, ly, pdf.l_margin + 6, ly)
            pdf.set_font("helvetica", "", 7)
            pdf.set_text_color(*MUTED)
            pdf.set_xy(pdf.l_margin + 7.5, ly - 1.8)
            pdf.cell(width - 8, 3.6, clean(block.reference_label))
            label_h += 4.5
        pdf.set_dash_pattern()
    pdf.set_xy(pdf.l_margin, base_y + label_h + 1)


def _donut(pdf: ReportPDF, block: Donut) -> None:
    total = sum(s.value for s in block.slices if s.value > 0)
    if not total:
        return
    size = 38.0
    rows_h = 5.5 * len(block.slices)
    if pdf.get_y() > pdf.h - (max(size, rows_h) + 18):
        pdf.add_page()
    x, y = pdf.l_margin, pdf.get_y() + 1
    angle = 90.0
    for s in block.slices:
        if s.value <= 0:
            continue
        sweep = 360.0 * s.value / total
        pdf.set_fill_color(*_hex(s.color))
        pdf.set_draw_color(255, 255, 255)
        pdf.set_line_width(0.5)
        if sweep >= 359.9:
            pdf.ellipse(x, y, size, size, style="F")
        else:
            pdf.solid_arc(x, y, size, angle - sweep, angle, style="FD")
        angle -= sweep
    pdf.set_line_width(0.2)
    hole = size * 0.58
    pdf.set_fill_color(255, 255, 255)
    pdf.ellipse(x + (size - hole) / 2, y + (size - hole) / 2, hole, hole, style="F")
    pdf.set_text_color(*INK)
    pdf.set_font("helvetica", "B", 8.5)
    pdf.set_xy(x, y + size / 2 - 3.5)
    pdf.cell(size, 4, _fit(pdf, clean(block.center), hole - 1), align="C")
    if block.center_hint:
        pdf.set_font("helvetica", "", 6.5)
        pdf.set_text_color(*MUTED)
        pdf.set_xy(x, y + size / 2 + 0.5)
        pdf.cell(size, 3.5, clean(block.center_hint), align="C")
    lx = x + size + 5
    lw = pdf.w - pdf.r_margin - lx
    ly = y + max(0.0, (size - rows_h) / 2)
    for s in block.slices:
        if s.value <= 0:
            continue
        pdf.set_fill_color(*_hex(s.color))
        pdf.rect(lx, ly + 1.4, 2.6, 2.6, style="F")
        share = f"{round(100 * s.value / total)}%"
        pdf.set_font("helvetica", "", 8)
        pdf.set_text_color(*INK)
        pdf.set_xy(lx + 4, ly)
        pdf.cell(lw - 4 - 30, 5.5, _fit(pdf, clean(s.label), lw - 4 - 31))
        pdf.set_text_color(*MUTED)
        pdf.cell(20, 5.5, clean(s.text), align="R")
        pdf.cell(10, 5.5, share, align="R")
        ly += 5.5
    pdf.set_xy(pdf.l_margin, y + max(size, rows_h) + 2)


GRID_FILL = {
    "done": (4, 120, 87),
    "partial": (110, 231, 183),
    "miss": (254, 205, 211),
    "off": (244, 244, 245),
    "none": (255, 255, 255),
}


def _grid(pdf: ReportPDF, block: Grid) -> None:
    if not block.rows:
        return
    label_w, text_w = 34.0, 16.0
    cells = len(block.columns)
    avail = pdf.w - pdf.l_margin - pdf.r_margin - label_w - text_w
    cell = min(avail / max(cells, 1), 8.0)
    if pdf.get_y() > pdf.h - (8 + 7 * min(len(block.rows), 4) + 14):
        pdf.add_page()
    pdf.set_font("helvetica", "", 7)
    pdf.set_text_color(*MUTED)
    y = pdf.get_y()
    for i, col in enumerate(block.columns):
        pdf.set_xy(pdf.l_margin + label_w + i * cell, y)
        pdf.cell(cell, 4, clean(col), align="C")
    pdf.set_xy(pdf.l_margin, y + 5)
    for row in block.rows:
        if pdf.get_y() > pdf.h - 18:
            pdf.add_page()
        y = pdf.get_y()
        pdf.set_font("helvetica", "", 8.5)
        pdf.set_text_color(*INK)
        pdf.set_xy(pdf.l_margin, y)
        pdf.cell(label_w, cell - 1, _fit(pdf, clean(row.label), label_w - 2))
        for i, state in enumerate(row.cells):
            pdf.set_fill_color(*GRID_FILL.get(state, GRID_FILL["none"]))
            pdf.set_draw_color(*RULE)
            pdf.rect(pdf.l_margin + label_w + i * cell + 0.6, y + 0.3, cell - 1.2, cell - 1.8, "DF")
        pdf.set_font("helvetica", "", 7.5)
        pdf.set_text_color(*MUTED)
        pdf.set_xy(pdf.l_margin + label_w + cells * cell, y)
        pdf.cell(text_w, cell - 1, clean(row.text), align="R")
        pdf.set_xy(pdf.l_margin, y + cell)


def _score(pdf: ReportPDF, block: Score) -> None:
    tone = "good" if block.value >= 70 else "warning" if block.value >= 45 else "bad"
    y = pdf.get_y()
    pdf.set_font("helvetica", "B", 30)
    pdf.set_text_color(*TONES[tone])
    pdf.set_xy(pdf.l_margin, y)
    number_w = pdf.get_string_width(str(block.value)) + 1
    pdf.cell(number_w, 13, str(block.value))
    pdf.set_font("helvetica", "", 9)
    pdf.set_text_color(*MUTED)
    pdf.set_xy(pdf.l_margin + number_w, y + 5.5)
    pdf.cell(10, 6, "/100")
    if block.previous is not None:
        diff = block.value - block.previous
        pdf.set_xy(pdf.l_margin + 36, y + 1.5)
        pdf.set_font("helvetica", "B", 9)
        pdf.set_text_color(*TONES["good" if diff >= 0 else "bad"])
        pdf.cell(0, 5, clean(f"{'+' if diff >= 0 else ''}{diff} pontos"))
        pdf.set_xy(pdf.l_margin + 36, y + 6.5)
        pdf.set_font("helvetica", "", 8)
        pdf.set_text_color(*MUTED)
        pdf.cell(0, 5, clean(f"antes: {block.previous}"))
    pdf.set_xy(pdf.l_margin, y + 15)
    pdf.set_font("helvetica", "", 9.5)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 5, clean(block.summary), align="L", new_x="LMARGIN", new_y="NEXT")
    if block.parts:
        pdf.ln(1)
        total = pdf.w - pdf.l_margin - pdf.r_margin
        label_w = total * 0.36
        track = total - label_w - 12
        for area, value in block.parts:
            yy = pdf.get_y()
            pdf.set_font("helvetica", "", 8.5)
            pdf.set_text_color(*INK)
            pdf.set_xy(pdf.l_margin, yy)
            pdf.cell(label_w, 5, clean(area))
            pdf.set_fill_color(244, 244, 245)
            pdf.rect(pdf.l_margin + label_w, yy + 1.5, track, 2.4, style="F")
            part_tone = "good" if value >= 70 else "warning" if value >= 45 else "bad"
            pdf.set_fill_color(*TONES[part_tone])
            pdf.rect(pdf.l_margin + label_w, yy + 1.5, track * value / 100, 2.4, style="F")
            pdf.set_text_color(*MUTED)
            pdf.set_xy(pdf.l_margin + label_w + track, yy)
            pdf.cell(12, 5, str(value), align="R")
            pdf.set_xy(pdf.l_margin, yy + 5.5)
