"""Draw a report as an A4 PDF with fpdf2 (pure Python, works offline on any OS)."""

from __future__ import annotations

from fpdf import FPDF

from app.reports.blocks import Bars, Block, Metrics, Note, Progress, Section, Table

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
        super().__init__(format="A4")
        self.app_name, self.report_title, self.subtitle = app_name, title, subtitle
        self.set_auto_page_break(auto=True, margin=16)
        self.set_margins(16, 16, 16)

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
    else:
        _note(pdf, block)


def _metrics(pdf: ReportPDF, block: Metrics) -> None:
    per_row = 3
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
    label_w, text_w = 52.0, 40.0
    track = pdf.w - pdf.l_margin - pdf.r_margin - label_w - text_w - 4
    top = max(max(b.value, b.marker or 0) for b in block.items) or 1
    for bar in block.items:
        if pdf.get_y() > pdf.h - 20:
            pdf.add_page()
        y = pdf.get_y()
        pdf.set_font("helvetica", "", 9)
        pdf.set_text_color(*INK)
        pdf.set_xy(pdf.l_margin, y)
        pdf.cell(label_w, 6, clean(bar.label)[:34])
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
    # The first text column takes the remaining width.
    narrow = 30.0
    widths = [narrow] * n
    wide = max(range(n), key=lambda i: max(len(r[i]) for r in block.rows))
    widths[wide] = total - narrow * (n - 1)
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
    color = MUTED if block.tone == "neutral" else TONES.get(block.tone, MUTED)
    pdf.set_text_color(*color)
    pdf.multi_cell(0, 5, clean(block.text), new_x="LMARGIN", new_y="NEXT")
