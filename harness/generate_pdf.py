"""Generate a compact, STRhub Design System aligned PDF reproducibility report.

Usage (called by verify.yml after report.py):
    python harness/generate_pdf.py --manifest work/proposal/manifest.yml

Reads:
    reports/<slug>.json   (written by harness/report.py)
    datasets/index.json   (optional — enriches dataset provenance)

Writes:
    reports/<slug>.pdf
"""
from __future__ import annotations
import argparse
import atexit
import base64
import datetime as dt
import json
import os
import pathlib
import re
import sys
import tempfile
import textwrap

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import assisted_remediation  # noqa: E402
import datasets as datasets_lib  # noqa: E402
import diagnose_log  # noqa: E402
from execution_contract import strict_runs as _strict_runs
from _pdf_logo import LOGO_B64  # noqa: E402
from command_record import presentation as command_presentation  # noqa: E402
from certificate_text import (  # noqa: E402
    conclusion_items_for, plain_conclusion_items_for, install_meaning,
    headline, execution_finding_established, stage_states, limitations_for, step1_says,
    AS_IS_HEADING, NOT_DOCUMENTED, display_name, has_undetermined_input_gap,
    has_pre_fix_false_scope_gap, is_capillary_fsa_report, is_cli_mapping_pause,
    is_non_shell_library_call,
    PURPOSE, EXEC_SCOPE, NOT_EVALUATED, SCOPE_STATEMENT, SCOPE_NOT, DISCLAIMER, OUT_OF_SCOPE, LIMITATIONS,
)

import yaml
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    Flowable, HRFlowable, Image as RLImage, KeepTogether, PageBreak,
    Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from reportlab.pdfgen import canvas as pdfcanvas

# ── STRhub Design System Palette ──────────────────────────────────────────────
TEAL                = colors.HexColor("#00909c")
TEAL_LIGHT          = colors.HexColor("#F0FDFA")
TEAL_MID            = colors.HexColor("#99F6E4")
INK                 = colors.HexColor("#0F172A")
INK_BODY            = colors.HexColor("#334155")
GRAY                = colors.HexColor("#64748B")
GRAY_LIGHT          = colors.HexColor("#F8FAFC")
BORDER              = colors.HexColor("#E2E8F0")
WHITE               = colors.white
RED_SOFT            = colors.HexColor("#B91C1C")

SUCCESS_HEX         = "#15803D"
SUCCESS_BG          = colors.HexColor("#DCFCE7")
SUCCESS_CARD_BG     = colors.HexColor("#F0FDF4")
SUCCESS_BORDER      = colors.HexColor("#BBF7D0")

WARNING_HEX         = "#B45309"
WARNING_BG          = colors.HexColor("#FEF3C7")
WARNING_CARD_BG     = colors.HexColor("#FFFBEB")
WARNING_BORDER      = colors.HexColor("#FDE68A")

DESTRUCTIVE_HEX     = "#B91C1C"
DESTRUCTIVE_BG      = colors.HexColor("#FEE2E2")
DESTRUCTIVE_CARD_BG = colors.HexColor("#FEF2F2")
DESTRUCTIVE_BORDER  = colors.HexColor("#FECACA")

INFO_HEX            = "#0369A1"
INFO_BG             = colors.HexColor("#E0F2FE")
INFO_CARD_BG        = colors.HexColor("#F0F9FF")
INFO_BORDER         = colors.HexColor("#BAE6FD")

NEUTRAL_HEX         = "#475569"
NEUTRAL_PILL_BG     = colors.HexColor("#F1F5F9")
NEUTRAL_BORDER      = colors.HexColor("#CBD5E1")

W, H = A4
ML = 18 * mm
MR = 18 * mm
MT = 19.5 * mm
MB = 15 * mm
CW = W - ML - MR
LOGO_TEXT_GAP       = 4 * mm
LOGO_TEXT_GAP_INNER = 2.5 * mm


def _logo_temp_path() -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp.write(base64.b64decode(LOGO_B64))
    tmp.close()
    atexit.register(os.unlink, tmp.name)
    return tmp.name


_LOGO_PATH = _logo_temp_path()

# ── Gate ladder (display order) ───────────────────────────────────────────────
GATE_DISPLAY = [
    ("available", "Available",        "Pinned public source code is reachable"),
    ("installs",  "Installs",         "Environment builds cleanly in Ubuntu 22.04"),
    ("runs",      "Runs",             "Executes end-to-end without runtime error"),
    ("io",        "Expected IO",      "Writes a non-empty file in declared format"),
    ("content",   "Plausible Output", "Output structure matches recognizable STR loci"),
]

LEVEL_LABEL = {
    "none":      "Not run",
    "available": "Available",
    "installs":  "Installs",
    "runs":      "Runs",
    "io":        "Runs + Expected IO",
    "content":   "Runs + Plausible output",
}

REPORTS_BASE = os.environ.get(
    "VERIFIED_REPORTS_BASE",
    "https://raw.githubusercontent.com/Tfronta/strhub-verified-next/gh-pages",
).rstrip("/")

PANEL_MAP = {
    "illumina-bam-hg38":        "Autosomal STR",
    "illumina-bam-hg38-y":      "Y-STR",
    "ont-bam-hg38":             "Autosomal STR (ONT)",
    "pacbio-hifi-bam-hg38":     "Autosomal STR (PacBio HiFi)",
    "illumina-bam-hg38-med":    "Medical STR",
    "ont-bam-hg38-med":         "Medical STR (ONT)",
    "pacbio-hifi-bam-hg38-med": "Medical STR (PacBio HiFi)",
    "illumina-str-fastq":       "STR / SNP panel",
}

RECORD_NOTE = (
    "Verified automatically, in a clean environment, on the tool's public "
    "source at the pinned commit. This certificate records what happened; it "
    "is not an endorsement by the tool's author."
)


# ── Style helpers ─────────────────────────────────────────────────────────────
def S(name, **kw):
    base = dict(
        fontName="Helvetica",
        fontSize=9,
        leading=12.8,
        textColor=INK_BODY,
        spaceAfter=0,
        spaceBefore=0,
    )
    base.update(kw)
    return ParagraphStyle(name, **base)


ST = {
    "report_title":   S("rt", fontSize=11, fontName="Helvetica-Bold", textColor=INK, leading=14, spaceAfter=4),
    "tool_name":      S("tn", fontSize=18.5, fontName="Helvetica-Bold", textColor=INK, leading=22, spaceAfter=1),
    "tool_sub":       S("ts", fontSize=9.5, textColor=GRAY, leading=13),
    "meta_label":     S("ml", fontSize=8.5, fontName="Helvetica-Bold", textColor=GRAY, leading=12),
    "tbl_header":     S("th", fontSize=7.8, textColor=GRAY, fontName="Helvetica-Bold", leading=10.5),
    "tbl_cell":       S("tc", fontSize=8.8, textColor=INK, leading=12.4),
    "gate_name":      S("gn", fontSize=8.8, textColor=INK, fontName="Helvetica-Bold", leading=12),
    "gate_desc":      S("gd", fontSize=8.5, textColor=INK_BODY, leading=12),
    "locus_name":     S("ln", fontSize=8.5, textColor=INK, fontName="Helvetica-Bold", leading=12),
    "body":           S("bd", fontSize=8.8, textColor=INK_BODY, leading=12.8),
    "body_sm":        S("bds", fontSize=8.3, textColor=INK_BODY, leading=11.8),
    "muted_sm":       S("ms", fontSize=8.1, textColor=GRAY, leading=11.5),
    "card_title":     S("ct", fontSize=9.5, fontName="Helvetica-Bold", textColor=INK, leading=13),
    "eyebrow":        S("eb", fontSize=7.5, fontName="Helvetica-Bold", textColor=GRAY, leading=10),
    "appendix_title": S("at", fontSize=10, fontName="Helvetica-Bold", textColor=INK, leading=14, spaceAfter=3),
    "mono":           S("mo", fontSize=7.8, fontName="Courier", textColor=INK, leading=11.2),
}


def HR(color=BORDER, thickness=0.5, spaceB=3, spaceA=5):
    return HRFlowable(width="100%", thickness=thickness, color=color, spaceAfter=spaceA, spaceBefore=spaceB)


def vspace(h_mm):
    return Spacer(1, h_mm * mm)


def esc(text) -> str:
    """Escape text for ReportLab Paragraph mini-markup."""
    return str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


_BACKTICK_RE = re.compile(r"`([^`\n]+)`")


def fmt_inline(text, code_size: float = 8.0) -> str:
    """Escape plain/Markdown text and format inline backticks in Courier monospace."""
    raw = esc(text)
    raw = re.sub(r"\n{2,}", "<br/>", raw)
    raw = raw.replace("\n", " ")
    return _BACKTICK_RE.sub(
        rf'<font name="Courier" size="{code_size}" color="#0F172A">\1</font>',
        raw,
    )


def link(url, text=None, color="#00909c"):
    label = text or url
    return f'<a href="{esc(url)}" color="{color}">{label}</a>'


def section_num(num, title, *, first: bool = False):
    return Paragraph(
        f'<font name="Helvetica-Bold" color="#00909c">{num}.</font>  '
        f'<font name="Helvetica-Bold" color="#0F172A">{esc(title)}</font>',
        S(
            f"sn_{num}",
            fontSize=11,
            textColor=INK,
            leading=15,
            spaceBefore=5 if first else 15,
            spaceAfter=6.5,
            keepWithNext=1,
        ),
    )


def section_title(title):
    return Paragraph(
        f'<font name="Helvetica-Bold">{esc(title)}</font>',
        S("st", fontSize=10, textColor=TEAL, leading=14, spaceAfter=5, spaceBefore=10, keepWithNext=1),
    )


def keep_section(title_el, *content_els):
    return KeepTogether([title_el, *content_els])


def kv_table(rows, col1=40 * mm):
    tdata = [[Paragraph(k, ST["meta_label"]), v if isinstance(v, Flowable) else Paragraph(v, ST["tbl_cell"])] for k, v in rows]
    tbl = Table(tdata, colWidths=[col1, CW - col1])
    tbl.setStyle(TableStyle([
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",   (0, 0), (-1, -1), 0),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
        ("TOPPADDING",    (0, 0), (-1, -1), 4.0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.0),
        ("LINEBELOW",     (0, 0), (-1, -2), 0.35, BORDER),
    ]))
    return tbl


def boxed(content_list, bg=None, border_color=BORDER, pad=8.5, left_pad=11, radius: float = 6.0):
    bg = bg or GRAY_LIGHT
    tbl = Table([[content_list]], colWidths=[CW])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",     (0, 0), (-1, -1), bg),
        ("BOX",            (0, 0), (-1, -1), 0.65, border_color),
        ("ROUNDEDCORNERS", [radius, radius, radius, radius]),
        ("TOPPADDING",     (0, 0), (-1, -1), pad),
        ("BOTTOMPADDING",  (0, 0), (-1, -1), pad),
        ("LEFTPADDING",    (0, 0), (-1, -1), left_pad),
        ("RIGHTPADDING",   (0, 0), (-1, -1), left_pad),
    ]))
    return tbl


class PillBadge(Flowable):
    """True stadium-rounded pill badge (`rx = height / 2`) matching Web UI pills."""

    def __init__(
        self,
        text: str,
        bg,
        fg,
        *,
        border=None,
        font_size: float = 7.6,
        pad_x: float = 9.0,
        pad_y: float = 3.2,
        align: str = "CENTER",
    ):
        super().__init__()
        self.text = str(text)
        self.bg = bg
        self.fg = fg
        self.border = border
        self.font_name = "Helvetica-Bold"
        self.font_size = font_size
        tw = stringWidth(self.text, self.font_name, self.font_size)
        self.pill_w = tw + pad_x * 2.0
        self.pill_h = font_size + pad_y * 2.0
        self.width = self.pill_w
        self.height = self.pill_h
        self.hAlign = align.upper()

    def draw(self):
        c = self.canv
        c.saveState()
        r = self.pill_h / 2.0
        c.setFillColor(self.bg)
        if self.border is not None:
            c.setStrokeColor(self.border)
            c.setLineWidth(0.6)
            c.roundRect(0, 0, self.pill_w, self.pill_h, r, stroke=1, fill=1)
        else:
            c.roundRect(0, 0, self.pill_w, self.pill_h, r, stroke=0, fill=1)
        c.setFillColor(self.fg)
        c.setFont(self.font_name, self.font_size)
        ty = (self.pill_h - self.font_size * 0.72) / 2.0
        c.drawCentredString(self.pill_w / 2.0, ty, self.text)
        c.restoreState()


def status_pill(label: str, tone: str = "grey", align: str = "LEFT") -> PillBadge:
    palette = {
        "green": (colors.HexColor(SUCCESS_HEX), SUCCESS_BG, SUCCESS_BORDER),
        "amber": (colors.HexColor(WARNING_HEX), WARNING_BG, WARNING_BORDER),
        "red":   (colors.HexColor(DESTRUCTIVE_HEX), DESTRUCTIVE_BG, DESTRUCTIVE_BORDER),
        "info":  (colors.HexColor(INFO_HEX), INFO_BG, INFO_BORDER),
        "grey":  (colors.HexColor(NEUTRAL_HEX), NEUTRAL_PILL_BG, NEUTRAL_BORDER),
    }
    fg, bg, bd = palette.get(tone, palette["grey"])
    return PillBadge(label, bg, fg, border=bd, font_size=8.2, pad_x=10.0, pad_y=3.6, align=align)


def pass_badge(state="pass") -> PillBadge:
    if state in ("pass", "adj_pass") or state is True:
        return PillBadge(
            "Pass",
            SUCCESS_BG,
            colors.HexColor(SUCCESS_HEX),
            border=SUCCESS_BORDER,
            font_size=7.4,
            pad_x=8.5,
            pad_y=2.8,
        )
    if state == "blocked":
        return PillBadge(
            "Blocked",
            NEUTRAL_PILL_BG,
            colors.HexColor("#475569"),
            border=NEUTRAL_BORDER,
            font_size=7.4,
            pad_x=8.5,
            pad_y=2.8,
        )
    if state in ("fail", "stopped"):
        return PillBadge(
            "Failed",
            DESTRUCTIVE_BG,
            colors.HexColor(DESTRUCTIVE_HEX),
            border=DESTRUCTIVE_BORDER,
            font_size=7.4,
            pad_x=8.5,
            pad_y=2.8,
        )
    return PillBadge(
        "Skipped",
        NEUTRAL_PILL_BG,
        colors.HexColor("#475569"),
        border=None,
        font_size=7.4,
        pad_x=8.5,
        pad_y=2.8,
    )


def _wrap_long_mono_line(cleaned: str, width: int) -> list[str]:
    """Wrap a single monospace line cleanly: keep CLI flags paired with their
    values, indent shell continuations, and split overlong file paths at `/`
    rather than mid-filename."""
    if len(cleaned) <= width:
        return [cleaned]
    is_cmd = cleaned.startswith("$ ") or (
        cleaned.startswith("    ") and not cleaned.lstrip().startswith("#")
    )
    lead_spaces = len(cleaned) - len(cleaned.lstrip(" "))
    cont_indent = "    " if is_cmd else (" " * min(lead_spaces, 12))
    next_width = max(16, width - len(cont_indent))
    out: list[str] = []
    rem = cleaned
    cur_indent = ""
    while rem:
        avail = max(16, width - len(cur_indent))
        if len(rem) <= avail:
            out.append(cur_indent + rem)
            break
        window = rem[: avail + 1]
        min_ws = 2 if (not out and rem.startswith("$ ")) else (lead_spaces + 1 if not out else 1)
        ws_cut = window.rfind(" ")
        if ws_cut >= min_ws:
            head = rem[:ws_cut].rstrip(" ")
            tail = rem[ws_cut:].lstrip(" ")
            # Keep a trailing short CLI flag (`-b`, `--out`) paired with its value on the next line.
            if is_cmd:
                m_dangling = re.match(r"^(.+\S)\s+(-[A-Za-z0-9][\w-]*)$", head)
                if m_dangling and len(m_dangling.group(1).lstrip(" $")) >= 3:
                    head = m_dangling.group(1).rstrip(" ")
                    tail = f"{m_dangling.group(2)} {tail}".strip()
            # If `head` is only a standalone flag and `tail` is an overlong token that still
            # would not fit on the next line, prefer splitting the path after `/` instead.
            head_core = head.lstrip(" ")
            only_flag = is_cmd and (" " not in head_core) and head_core.startswith("-")
            if not (only_flag and len(tail) > next_width):
                out.append(cur_indent + head)
                rem = tail
                cur_indent = cont_indent
                continue
        slash_cut = rem[:avail].rfind("/")
        if slash_cut >= min_ws:
            out.append(cur_indent + rem[: slash_cut + 1])
            rem = rem[slash_cut + 1 :]
            cur_indent = cont_indent
            continue
        out.append(cur_indent + rem[:avail])
        rem = rem[avail:]
        cur_indent = cont_indent
    return out


def _wrap_mono_text(raw_text: str, width: int = 92, max_lines: int | None = None) -> str:
    """Wrap monospace blocks cleanly so long flags or paths never clip horizontally."""
    norm = str(raw_text or "").replace("\r\n", "\n").replace("\r", "\n").expandtabs(4)
    wrapped: list[str] = []
    blank_run = 0
    for line in norm.split("\n"):
        cleaned = line.rstrip()
        if not cleaned:
            blank_run += 1
            if blank_run <= 1 and wrapped:
                wrapped.append("")
            continue
        blank_run = 0
        if len(cleaned) <= width:
            wrapped.append(cleaned)
        else:
            wrapped.extend(_wrap_long_mono_line(cleaned, width))
    while wrapped and not wrapped[-1]:
        wrapped.pop()
    if max_lines is not None and len(wrapped) > max_lines:
        omitted = len(wrapped) - max_lines
        wrapped = [f"... ({omitted} earlier lines omitted; full transcript in CI log) ..."] + wrapped[-max_lines:]
    return "\n".join(wrapped)


def code_box(raw_text: str, *, dark: bool = False, max_lines: int | None = None) -> Table:
    formatted = _wrap_mono_text(raw_text, width=92 if not dark else 94, max_lines=max_lines)
    style = S(
        "cb_dark" if dark else "cb_light",
        fontName="Courier",
        fontSize=7.6 if dark else 7.8,
        leading=10.6 if dark else 11.0,
        textColor=colors.HexColor("#E2E8F0") if dark else INK,
    )
    tbl = Table([[Preformatted(formatted or "# (not recorded)", style)]], colWidths=[CW])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",     (0, 0), (-1, -1), colors.HexColor("#0F172A") if dark else GRAY_LIGHT),
        ("BOX",            (0, 0), (-1, -1), 0.6, colors.HexColor("#334155") if dark else BORDER),
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
        ("TOPPADDING",     (0, 0), (-1, -1), 7.5),
        ("BOTTOMPADDING",  (0, 0), (-1, -1), 7.5),
        ("LEFTPADDING",    (0, 0), (-1, -1), 10),
        ("RIGHTPADDING",   (0, 0), (-1, -1), 10),
    ]))
    return tbl


def logo_image(height):
    from PIL import Image as PILImage
    w, h = PILImage.open(_LOGO_PATH).size
    width = height * w / h
    return RLImage(_LOGO_PATH, width=width, height=height)


# ── Headers & Footers ─────────────────────────────────────────────────────────
def build_header_cover():
    title_leading = 19
    url_leading = 10
    header_line_gap = 1.5
    text_block_h = title_leading + header_line_gap + url_leading

    title = Paragraph(
        '<font name="Helvetica-Bold" size="17" color="#0F172A">STRhub</font>'
        '<font name="Helvetica" size="17" color="#00909c"> Verified</font>',
        S("ht", leading=title_leading, spaceAfter=0),
    )
    url = Paragraph(
        '<a href="https://strhub.app" color="#00909c">strhub.app</a>  ·  '
        '<a href="https://strhub.app/verified" color="#00909c">strhub.app/verified</a>  ·  '
        '<font color="#64748B">Reproducibility Evaluation Report</font>',
        S("hu", fontSize=8, textColor=GRAY, leading=url_leading, spaceBefore=header_line_gap),
    )

    logo_img = logo_image(text_block_h)
    logo_w = logo_img.drawWidth
    text_w = CW - logo_w
    right = Table([[title], [url]], colWidths=[text_w - LOGO_TEXT_GAP])
    right.setStyle(TableStyle([
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",   (0, 0), (-1, -1), 0),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
        ("TOPPADDING",    (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    outer = Table([[logo_img, right]], colWidths=[logo_w, text_w])
    outer.setStyle(TableStyle([
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",   (0, 0), (0, -1),  0),
        ("LEFTPADDING",   (1, 0), (1, -1),  LOGO_TEXT_GAP),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
        ("TOPPADDING",    (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return outer


def build_header_inner(cfg):
    logo_h = 22
    logo_img = logo_image(logo_h)
    logo_w = logo_img.drawWidth
    title = Paragraph(
        '<font name="Helvetica-Bold" size="10.5" color="#0F172A">STRhub</font>'
        '<font name="Helvetica" size="10.5" color="#00909c"> Verified</font>',
        S("iht", leading=13),
    )
    short_sha = (cfg.get("commit") or "")[:7]
    sha_part = f" ({short_sha})" if short_sha else ""
    sub = Paragraph(
        f"{esc(cfg['tool_name'])}{esc(sha_part)}  ·  Reproducibility Evaluation Report  ·  {esc(cfg['ver_date'])}",
        S("ihs", fontSize=7.8, textColor=GRAY, leading=10.5),
    )
    text_w = CW - logo_w
    right = Table([[title], [sub]], colWidths=[text_w - LOGO_TEXT_GAP_INNER])
    right.setStyle(TableStyle([
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",   (0, 0), (-1, -1), 0),
        ("TOPPADDING",    (0, 0), (-1, -1), 0.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5),
    ]))
    outer = Table([[logo_img, right]], colWidths=[logo_w, text_w])
    outer.setStyle(TableStyle([
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",   (0, 0), (0, -1),  0),
        ("LEFTPADDING",   (1, 0), (1, -1),  LOGO_TEXT_GAP_INNER),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
        ("TOPPADDING",    (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return outer


def _draw_footer(cnv, page_count, cfg):
    cnv.saveState()
    page_num = cnv.getPageNumber()

    # Continuation running header on pages >= 2 (automated PDF passes tool_name; manual_record renders its own flowable header)
    if page_num >= 2 and cfg.get("tool_name"):
        hy = H - 11.5 * mm
        cnv.setFont("Helvetica-Bold", 8.8)
        cnv.setFillColor(INK)
        brand_w = cnv.stringWidth("STRhub", "Helvetica-Bold", 8.8)
        cnv.drawString(ML, hy, "STRhub")
        cnv.setFont("Helvetica", 8.8)
        cnv.setFillColor(TEAL)
        cnv.drawString(ML + brand_w, hy, " Verified")

        short_sha = (cfg.get("commit") or "")[:7]
        sha_part = f" ({short_sha})" if short_sha else ""
        right_hdr = f"{cfg['tool_name']}{sha_part}  ·  Reproducibility Evaluation Report  ·  {cfg['ver_date']}"
        cnv.setFont("Helvetica", 7.6)
        cnv.setFillColor(GRAY)
        cnv.drawRightString(W - MR, hy, right_hdr)

        cnv.setStrokeColor(TEAL)
        cnv.setLineWidth(0.8)
        cnv.line(ML, hy - 2.4 * mm, W - MR, hy - 2.4 * mm)

    fy = MB - 7 * mm
    cnv.setStrokeColor(BORDER)
    cnv.setLineWidth(0.5)
    cnv.line(ML, fy + 6 * mm, W - MR, fy + 6 * mm)

    if "is_trial" in cfg:
        mode_tag = "Private test run (unpublished)" if cfg.get("is_trial") else "Published record"
        left_text = f"STRhub Verified · strhub.app · {cfg['tool_display']} · {cfg['ver_date']} · {mode_tag}"
    else:
        left_text = f"STRhub Verified · strhub.app · {cfg['tool_display']} · {cfg['ver_date']}"
    cnv.setFont("Helvetica", 7.3)
    cnv.setFillColor(GRAY)
    cnv.drawString(ML, fy + 2 * mm, left_text)

    page_text = f"Page {page_num} of {page_count}"
    cnv.setFont("Helvetica-Bold", 7.8)
    cnv.setFillColor(TEAL)
    cnv.drawRightString(W - MR, fy + 2 * mm, page_text)
    cnv.restoreState()


def _make_canvas_class(cfg):
    class NumberedCanvas(pdfcanvas.Canvas):
        def __init__(self, *args, **kwargs):
            pdfcanvas.Canvas.__init__(self, *args, **kwargs)
            self._saved_page_states = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                _draw_footer(self, total, cfg)
                pdfcanvas.Canvas.showPage(self)
            pdfcanvas.Canvas.save(self)

    return NumberedCanvas


# ── Unified 3-Stage Classification & Constructive Diagnosis ───────────────────


def _is_scope_boundary(cfg: dict) -> bool:
    if is_non_shell_library_call(cfg) or is_capillary_fsa_report(cfg):
        return True
    if has_undetermined_input_gap(cfg) or has_pre_fix_false_scope_gap(cfg):
        return False
    gates = cfg.get("gates") or {}
    verdict = cfg.get("verdict") or {}
    code = verdict.get("code")
    step1 = cfg.get("step1") or {}
    assisted = cfg.get("assisted_run") or {}
    skip_code = str(assisted.get("skip_reason_code") or "")
    strict_runs = _strict_runs(verdict, gates)
    if step1.get("code") == "cannot_tell" and skip_code not in (
        "unsupported_input_type",
        "non_cli_library",
        "hardware_or_license",
        "runner_resource_boundary",
    ):
        return False
    if skip_code in ("unsupported_input_type", "non_cli_library", "runner_resource_boundary"):
        return True
    if step1.get("code") == "ours" or code == "out_of_scope":
        return True
    if verdict.get("basis") in ("strhub_infra", "scope", "strhub"):
        return True
    if (
        not strict_runs
        and not assisted.get("passed")
        and not assisted.get("attempted")
        and code != "fails"
        and cfg.get("execution_finding_established") is False
        and step1.get("code") != "cannot_tell"
        and not skip_code
    ):
        return True
    return False


def compute_unified_badge(cfg: dict) -> tuple[str, str]:
    """Primary outcome badge matching `unifiedReportBadge` in strhub-web."""
    gates = cfg.get("gates") or {}
    verdict = cfg.get("verdict") or {}
    code = verdict.get("code")
    assisted = cfg.get("assisted_run") or {}
    has_errs = bool(diagnose_log.summarize(cfg.get("diagnostics") or {}))
    strict_runs = _strict_runs(verdict, gates)

    if strict_runs:
        return (
            ("Runs as documented (errors reported)", "amber")
            if has_errs
            else ("Runs as documented", "green")
        )
    if assisted.get("passed") is True:
        return ("Runs with standard adjustments", "amber")
    if assisted.get("attempted") or code == "fails":
        eff_gates = (assisted.get("gates") or {}) if assisted.get("attempted") else gates
        if eff_gates.get("runs") and not eff_gates.get("io"):
            return ("No valid output", "red")
        return (
            ("Stopped while running", "red")
            if eff_gates.get("installs")
            else ("Stopped during setup", "red")
        )
    if is_cli_mapping_pause(cfg):
        return ("Automated CLI mapping paused", "grey")
    if _is_scope_boundary(cfg):
        return ("Outside automated scope", "grey")
    return ("Could not start (missing steps)", "red")


def describe_stage_outcomes(cfg: dict) -> list[dict]:
    """Status of Stages 1, 2, and 3 on this commit, matching Cover in strhub-web."""
    gates = cfg.get("gates") or {}
    verdict = cfg.get("verdict") or {}
    code = verdict.get("code")
    step1 = cfg.get("step1") or {}
    assisted = cfg.get("assisted_run") or {}
    strict_runs = _strict_runs(verdict, gates)

    # Stage 1
    if strict_runs:
        s1_status = "Runs end-to-end and produces valid output"
        s1_color, s1_tone = SUCCESS_HEX, "green"
    elif _is_scope_boundary(cfg):
        s1_status = "Could not start · Outside standard automated runner"
        s1_color, s1_tone = NEUTRAL_HEX, "grey"
    elif code == "undetermined" or step1.get("code") == "cannot_tell":
        s1_status = (
            "Installed · Could not start execution (incomplete command)"
            if gates.get("installs")
            else "Could not start · Missing copyable steps in documentation"
        )
        s1_color, s1_tone = "#1E293B", "neutral"
    elif gates.get("runs") and not gates.get("io"):
        s1_status, s1_color, s1_tone = "Ran · No valid output file", DESTRUCTIVE_HEX, "neutral"
    elif gates.get("installs") and not gates.get("runs"):
        s1_status, s1_color, s1_tone = "Installed · Stopped with an error while running", DESTRUCTIVE_HEX, "neutral"
    else:
        s1_status, s1_color, s1_tone = "Stopped during installation", DESTRUCTIVE_HEX, "neutral"

    # Stage 2
    n_adj = len(assisted.get("adjustments") or []) or 1
    a_gates = assisted.get("gates") or {}
    if strict_runs and not assisted:
        s2_status, s2_color, s2_tone = "Not needed · Passed directly in Stage 1", "#64748B", "neutral"
    elif assisted.get("exploration_retained_stage1") or (strict_runs and not assisted.get("passed")):
        s2_status, s2_color, s2_tone = "Explored alternate STR panel(s) · Stage 1 result retained", "#64748B", "neutral"
    elif not assisted.get("attempted"):
        s2_status, s2_color, s2_tone = "Could not start · Requires manual setup", "#1E293B", "neutral"
    elif assisted.get("passed"):
        s2_status = f"Runs end-to-end and produces valid output ({n_adj} adjustment(s))"
        s2_color, s2_tone = WARNING_HEX, "amber"
    elif a_gates.get("runs"):
        s2_status = f"Ran · No valid output file ({n_adj} adjustment(s) tried)"
        s2_color, s2_tone = DESTRUCTIVE_HEX, "neutral"
    elif a_gates.get("installs"):
        s2_status = f"Installed · Stopped while running ({n_adj} adjustment(s) tried)"
        s2_color, s2_tone = DESTRUCTIVE_HEX, "neutral"
    else:
        s2_status = f"Stopped during installation ({n_adj} adjustment(s) tried)"
        s2_color, s2_tone = DESTRUCTIVE_HEX, "neutral"

    # Stage 3
    if strict_runs or assisted.get("passed"):
        s3_status = "Not needed · Already verified automatically"
    else:
        s3_status = "Not performed yet · Available on request at strhub.app"

    return [
        {
            "title": "1. Strictly as documented",
            "badge": "Automated",
            "how": "Follows only literal commands in documentation, using the declared baseline environment and recording input path substitutions.",
            "status": s1_status,
            "status_color": s1_color,
            "card_tone": s1_tone,
        },
        {
            "title": "2. With standard setup additions",
            "badge": "Automated",
            "how": "STRhub applies no source patches; adds missing build packages, root manifests, output folders, or CLI sample paths.",
            "status": s2_status,
            "status_color": s2_color,
            "card_tone": s2_tone,
        },
        {
            "title": "3. STRhub manual verification",
            "badge": "Manual · STRhub",
            "how": "A specialist prepares a tailored environment recipe or minimal fix when both automated stages stop.",
            "status": s3_status,
            "status_color": "#64748B",
            "card_tone": "dashed",
        },
    ]


def _strip_container_prefix(path_str: str) -> str:
    clean = str(path_str or "").strip().strip("'\"`,;:!")
    return re.sub(r"^/(?:opt/tool|app)/", "", clean)


def _extract_backticked_tokens(raw: str | None, limit: int = 4) -> list[str]:
    if not raw:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for m in re.finditer(r"`([^`]+)`", raw):
        val = m.group(1).strip()
        if val and val not in seen:
            seen.add(val)
            out.append(f"`{val}`")
            if len(out) >= limit:
                break
    return out


def _detect_evaluated_manifest(evidence: list | None) -> str | None:
    if not evidence:
        return None
    pat = re.compile(
        r"(?:^|/)(install\.sh|environment\.ya?ml|env\.ya?ml|pyproject\.toml|setup\.py|Makefile|CMakeLists\.txt|Cargo\.toml)$",
        re.I,
    )
    for ev in evidence:
        p = str((ev or {}).get("path") or "").strip()
        if p and pat.search(p):
            return p
    return None


def _reviewer_log_findings(
    install_passed: bool,
    vc: dict | None,
    adjustments: list[dict],
    build_log: str,
    run_log: str,
) -> list[tuple[str, str, str]]:
    """Tool-agnostic log root-cause extractor mirroring reviewer-diagnostic.ts."""
    findings: list[tuple[str, str, str]] = []
    run_cmd = str((vc or {}).get("run") or "")
    install_cmds = list((vc or {}).get("install") or [])

    if not install_passed:
        manifest_file = "environment.yml"
        for cmd in install_cmds:
            m = re.search(r"(?:--file[= ]|-f\s+|-r\s+)([^\s'\"]+)", str(cmd))
            if m:
                manifest_file = _strip_container_prefix(m.group(1))
                break
        if any(re.search(r"\bbash\s+install\.sh\b", str(c)) for c in install_cmds):
            manifest_file = "install.sh"

        is_conda_conflict = bool(
            re.search(
                r"UnsatisfiableError|LibMambaUnsatisfiableError|Could not solve for environment specs|conflicts with any installable versions",
                build_log,
                re.I,
            )
        )
        if is_conda_conflict:
            pkgs: list[str] = []
            for m in re.finditer(r"[├└]─\s+([A-Za-z0-9_.-]+)\s+(?:==|>=|<=|=|\[|\d)", build_log):
                pkg = m.group(1)
                if pkg and pkg != "python" and pkg not in pkgs:
                    pkgs.append(pkg)
                    if len(pkgs) >= 3:
                        break
            pkg_note = f" (involving `{ '`, `'.join(pkgs) }`)" if pkgs else ""
            findings.append((
                "conda_pin_conflict",
                f"Strict legacy version pins inside `{manifest_file}`{pkg_note} conflict on current Conda channels.",
                f"Relax exact version pins (`==` or `=`) on secondary packages inside `{manifest_file}` so Conda can resolve compatible current builds.",
            ))

        m_bto = re.search(r"STRhub: the build was stopped at the time limit of (\d+) minutes", build_log, re.I)
        if m_bto:
            mins = m_bto.group(1)
            findings.append((
                "build_timeout",
                f"Environment build exceeded the {mins}-minute automated runner time limit before completing.",
                "If setup uses a large or strictly pinned Conda manifest, trim unused packages or specify a lightweight dependency set (or `mamba`) so clean environments resolve within standard CI limits.",
            ))

        m_pip = re.search(r"No matching distribution found for\s+([^\s\n]+)", build_log, re.I)
        if not is_conda_conflict and (re.search(r"Requires-Python", build_log, re.I) or m_pip):
            pkg = f" (`{_strip_container_prefix(m_pip.group(1))}`)" if m_pip else ""
            findings.append((
                "pip_version_conflict",
                f"Observed a compatibility mismatch between the active Python version and requested packages{pkg}.",
                "Declare the required Python version explicitly in `README.md` (for example by creating a Conda or virtual environment with a compatible Python version) before installing dependencies.",
            ))

        m_hdr = re.search(r"fatal error:\s*([^\s:]+\.h(?:pp)?):\s*No such file", build_log, re.I)
        m_lnk = re.search(r"cannot find (-l[A-Za-z0-9_+-]+)", build_log, re.I)
        missing_native = (m_hdr and m_hdr.group(1)) or (m_lnk and m_lnk.group(1))
        if missing_native:
            findings.append((
                "native_missing_dep",
                f"Native compilation stopped because `{missing_native}` was absent.",
                f"Document or install the system `-dev` library providing `{missing_native}` prior to compilation.",
            ))

        # Delegate download / VCS clone detection to diagnose_log (single source of truth).
        log_diags = diagnose_log.diagnose(build_log)
        dl_diag = next((d for d in log_diags if d.get("id") in ("build_download_failed", "vcs_clone_failed")), None)
        if dl_diag or diagnose_log.has_download_failure(build_log):
            ex_list = (dl_diag or {}).get("examples") or []
            raw_t = str(ex_list[0]).strip() if ex_list else ""
            short_t = raw_t if re.match(r"^(?:https?|ssh|git|ftp)://", raw_t, re.I) else (raw_t.split("/")[-1] if raw_t else "")
            t_note = f" (`{short_t}`)" if short_t else ""
            if dl_diag and dl_diag.get("id") == "vcs_clone_failed":
                findings.append((
                    "broken_build_archive_url",
                    f"Installation could not clone a version-control dependency{t_note}; the remote URL may have moved or become private.",
                    "Confirm the remote dependency URL remains public, or pin a released package version from a standard package index.",
                ))
            else:
                findings.append((
                    "broken_build_archive_url",
                    f"Compilation failed while downloading or extracting an external archive{t_note}, typically due to a retired upstream URL.",
                    "Update the third-party download URL in build files (`CMakeLists.txt`, `ExternalProject`, or build scripts) to an active mirror, or link a system library.",
                ))

        if len(findings) < 2 and re.search(
            r"(?:cannot find required auxiliary files:\s*[^\n]+|cannot run /bin/sh [^\n]*config\.(?:sub|guess))",
            build_log,
            re.I,
        ):
            findings.append((
                "autotools_aux_missing",
                "Autotools configuration stopped because helper scripts (`config.sub` / `config.guess`) were absent before `./configure`.",
                "Run `autoreconf -i` (or `automake --add-missing`) prior to `./configure` in the documented build sequence.",
            ))

        return findings[:2]

    # Runtime phase (install_passed is True)
    cfg_files: list[str] = []
    log_cfg_re = re.compile(
        r"(?:/opt/tool/|/app/|\b)((?:config|pipelines|conf|etc)/[A-Za-z0-9_./-]+\.(?:groovy|config|cfg|ini|txt|ya?ml|json|toml))\b"
    )
    for src in (build_log, run_log, run_cmd):
        for m in log_cfg_re.finditer(src):
            cf = _strip_container_prefix(m.group(1))
            if cf and cf not in cfg_files:
                cfg_files.append(cf)
    tok_cfg_re = re.compile(
        r"(?:^|\s)([A-Za-z0-9_./-]*(?:config|conf)[A-Za-z0-9_./-]*\.(?:txt|groovy|cfg|ini|ya?ml|json|toml))(?=\s|$)",
        re.I,
    )
    for m in tok_cfg_re.finditer(run_cmd):
        cf = _strip_container_prefix(m.group(1))
        if cf and cf not in cfg_files:
            cfg_files.append(cf)
    cfg_files = cfg_files[:3]
    cfg_list = ", ".join(f"`{c}`" for c in cfg_files)

    m_ph = re.search(r"(path/to/[A-Za-z0-9_./-]+)", run_log, re.I)
    if m_ph:
        ph = _strip_container_prefix(m_ph.group(1))
        where_cfg = f" inside {cfg_list}" if cfg_list else " in an internal configuration file"
        findings.append((
            "unconfigured_placeholder_in_config",
            f"Execution stopped{where_cfg} on an unedited placeholder path (`{ph}`).",
            f"Point `{ph}` in {cfg_list or 'the configuration file'} to real local files (or commit a minimal quickstart config).",
        ))

    helpers: list[str] = []
    for m in re.finditer(r"WARNING:\s*([A-Za-z0-9_.-]+)\s+could not be found", build_log, re.I):
        if m.group(1) not in helpers:
            helpers.append(m.group(1))
    for m in re.finditer(r"exit status\s*=\s*127\s*:\s*\n*\s*([^\s\n]+)", run_log, re.I):
        base = m.group(1).split("/")[-1]
        if base and base not in helpers:
            helpers.append(base)
    for m in re.finditer(r"(?:line \d+:\s*|:\s*)([A-Za-z0-9_.-]+):\s*command not found", run_log, re.I):
        if m.group(1) not in helpers:
            helpers.append(m.group(1))
    helpers = helpers[:4]
    if helpers:
        h_list = ", ".join(f"`{h}`" for h in helpers)
        findings.append((
            "missing_helper_binary",
            f"Base environment built cleanly, yet runtime helper executable(s) ({h_list}) were absent on `PATH`.",
            f"Include {h_list} in the environment manifest (for example via Bioconda) and confirm availability on `$PATH`.",
        ))

    if len(findings) < 2 and re.search(r"\[exit\s+127\]", run_log):
        m_slash = re.search(
            r"(?:/bin/(?:ba)?sh|(?:\b|^)(?:ba)?sh):\s*(?:line \d+:\s*|\d+:\s*)?([^\s:'\"`]+/[^\s:'\"`]+):\s*No such file or directory",
            run_log,
            re.I,
        )
        if m_slash:
            invoked = _strip_container_prefix(m_slash.group(1))
            exe_base = invoked.split("/")[-1] or invoked
            findings.append((
                "missing_invoked_executable",
                f"Base environment built cleanly, yet `{invoked}` did not exist at that path (`exit 127`) — either the step compiling `{exe_base}` is undocumented or the example uses a relative path outside the checkout root.",
                f"Document in `README.md` the step that compiles or installs `{exe_base}` into the environment, and invoke `{exe_base}` from the checkout root or `$PATH`.",
            ))

    cannot_open_re = re.compile(
        r"(?:cannot|can'?t|could\s*n[o']t|failed to|unable to)\s+open\s+(?:(?:input|output)\s+)?(?:file\s+)?['\"`]?([^\s'\"`:]+)['\"`]?(?:\s+for\s+(?:reading|writing)\b|\s*:\s*No such file)",
        re.I,
    )
    if len(findings) < 2:
        for line in run_log.splitlines():
            m_open = cannot_open_re.search(line)
            if m_open:
                unopened = _strip_container_prefix(m_open.group(1))
                findings.append((
                    "cannot_open_file",
                    f"Execution started and stopped because `{unopened}` could not be opened.",
                    f"Ensure `{unopened}` exists at the relative path cited by the example command, or ship a small sample file for quickstart verification.",
                ))
                break

    if len(findings) < 2:
        m_dir = re.search(
            r"(?:Output directory|Input directory|Directory|File|InputConfig\s*=)\s*['\"`]?([^\s'\"`!\n]+)['\"`]?\s+does not exist",
            run_log,
            re.I,
        ) or re.search(r"No such file or directory:\s*['\"`]?([^\s'\"`\n]+)", run_log, re.I)
        if m_dir and not m_dir.group(1).startswith("/etc/"):
            clean_p = _strip_container_prefix(m_dir.group(1))
            findings.append((
                "missing_runtime_path",
                f"Execution started and stopped because path `{clean_p}` was absent in a clean checkout.",
                f"Pre-create required directories (`mkdir -p`) or update relative paths{f' in {cfg_list}' if cfg_list else ''} in the quickstart guide.",
            ))

    has_custom_cfg = any(a.get("rule_id") == "custom_config_diagnostic_run" for a in adjustments)
    cli_or_cfg_validation_re = re.compile(
        r"(?:^|\n)\s*usage:\s"
        r"|\bunrecognized arguments?\b"
        r"|\binvalid (?:option|argument|parameter|config|choice)\b"
        r"|\bmissing required\b"
        r"|\berror:\s*(?:the following arguments?|argument\s+-)"
        r"|\b(?:working|current|same)\s+directory\b"
        r"|\b(?:ConfigError|ValidationError|ArgumentError)\b",
        re.I,
    )
    crash_or_signal_re = re.compile(
        r"\b(?:segmentation fault|sigsegv|sigabrt|sigbus|bus error|illegal instruction|core dumped|aborted)\b"
        r"|\[exit 13\d\]",
        re.I,
    )
    if (
        not findings
        and (has_custom_cfg or cfg_files)
        and cli_or_cfg_validation_re.search(run_log)
        and not crash_or_signal_re.search(run_log)
    ):
        m_launch = re.match(r"^(?:(?:bash|sh|python3?|perl)\s+)?(\.?/?[A-Za-z0-9_./-]+\.(?:sh|py|pl))\b", run_cmd.strip())
        script_lbl = f"`{m_launch.group(1)}`" if m_launch else "the wrapper script"
        findings.append((
            "wrapper_or_config_validation",
            f"Dependencies installed cleanly, and {script_lbl} exited after printing a CLI argument, working-directory, or configuration validation message{f' ({cfg_list})' if cfg_list else ''}.",
            f"Check {script_lbl} `-h` for required flags and populate local file paths{f' in {cfg_list}' if cfg_list else ''} before running.",
        ))

    return findings[:2]


def build_constructive_feedback(cfg: dict) -> dict:
    """Evidence-based constructive diagnosis mirroring strhub-web/lib/verified/constructive-feedback.ts."""
    gates = cfg.get("gates") or {}
    verdict = cfg.get("verdict") or {}
    code = verdict.get("code")
    assisted = cfg.get("assisted_run") or {}
    step1 = cfg.get("step1") or {}
    strict_runs = _strict_runs(verdict, gates)
    a_passed = assisted.get("passed") is True
    a_attempted = assisted.get("attempted") is True
    skip_code = str(assisted.get("skip_reason_code") or "")
    has_warnings = bool(diagnose_log.summarize(cfg.get("diagnostics") or {}))
    recs = [
        str((r.get("text") if isinstance(r, dict) else r) or "").strip()
        for r in (cfg.get("recommendations") or [])
    ]
    recs = [r for r in recs if r]

    items: list[dict] = []

    def push_unique(item_id: str, observed: str, suggestion: str) -> None:
        if any(x["id"] == item_id for x in items):
            return
        if any(x["suggestion"].strip().lower() == suggestion.strip().lower() for x in items):
            return
        items.append({"id": item_id, "observed": observed, "suggestion": suggestion})

    # 1. Clean Stage 1 pass
    if strict_runs:
        for idx, rec in enumerate(recs):
            push_unique(
                f"rec_{idx}",
                "Optional reproducibility enhancement (documented execution already passed):",
                rec,
            )
        return {
            "tone": "positive",
            "eyebrow": "CLEAN-ENVIRONMENT REPRODUCIBILITY CONFIRMED",
            "headline": (
                "Public documentation reproduces end-to-end (with non-fatal log warnings)"
                if has_warnings
                else "Public documentation is ready for clean-environment reproduction"
            ),
            "lead": (
                "An independent user following only the public instructions at this commit can install and run the software end-to-end; non-fatal console warnings were recorded."
                if has_warnings
                else "An independent user following only the public instructions at this commit can install and run the software end-to-end without guesswork."
            ),
            "items": items,
            "honest_note": "",
        }

    # 2. Automated scope boundary
    non_cli_lib = is_non_shell_library_call(cfg)
    capillary_fsa = is_capillary_fsa_report(cfg)
    if _is_scope_boundary(cfg) and (non_cli_lib or capillary_fsa or skip_code != "no_run_command"):
        if non_cli_lib:
            scope_detail = "Interactive library or R function package without a standalone command-line executable (outside the MPS/NGS CLI scope)."
        elif capillary_fsa:
            scope_detail = "STRhub Verified evaluates Linux command-line tools for MPS/NGS sequencing reads (FASTQ, BAM, CRAM), whereas capillary electrophoresis signal files (.fsa/.hid) fall outside the automated scope."
        else:
            scope_detail = (
                str(assisted.get("skip_reason") or "").strip()
                or str(verdict.get("reason") or "").strip()
                or "Automated testing stopped at an input modality or hardware boundary of the standardized runner."
            )
        return {
            "tone": "scope",
            "eyebrow": "AUTOMATED SCOPE BOUNDARY · NO REPOSITORY CHANGES SUGGESTED",
            "headline": "Outside automated single-sample BAM/FASTQ scope",
            "lead": f"{scope_detail} No documentation gap or software defect was identified, so STRhub suggests zero changes.",
            "items": [],
            "honest_note": "",
        }

    # 3. Stage 2 passed with standard adjustments
    if a_passed:
        for adj in (assisted.get("adjustments") or []):
            push_unique(
                f"adj_{adj.get('rule_id', '')}",
                str(adj.get("what_failed_strict") or ""),
                str(adj.get("author_fix") or ""),
            )
        for idx, rec in enumerate(recs):
            push_unique(
                f"rec_{idx}",
                "Optional reproducibility enhancement:",
                rec,
            )
        return {
            "tone": "constructive",
            "eyebrow": "COLLABORATIVE FEEDBACK BASED ON OBSERVED EVIDENCE",
            "headline": "Small documentation additions that let users run it without adjustments",
            "lead": "Execution succeeded end-to-end with no source patches applied by STRhub. Adding the concrete details below lets new users reproduce it directly in Stage 1:",
            "items": items,
            "honest_note": "",
        }

    # 4. Container build or run executed and stopped
    if a_attempted or code == "fails":
        adjs = list(assisted.get("adjustments") or [])
        for adj in adjs:
            if adj.get("rule_id") == "custom_config_diagnostic_run":
                continue
            push_unique(
                f"adj_{adj.get('rule_id', '')}",
                str(adj.get("what_failed_strict") or ""),
                str(adj.get("author_fix") or ""),
            )

        if a_attempted:
            inst_ok = bool((assisted.get("gates") or {}).get("installs"))
            vc = assisted.get("verified_commands") or {}
        else:
            inst_ok = bool(gates.get("installs"))
            vc = {"run": cfg.get("clean_raw_cmd") or ""}

        rev_findings = _reviewer_log_findings(
            inst_ok,
            vc,
            adjs,
            cfg.get("build_log_text") or "",
            cfg.get("run_log_text") or "",
        )
        for fid, where, try_next in rev_findings:
            push_unique(f"rev_{fid}", where, try_next)

        all_diags: list[tuple[str, dict]] = []
        if a_attempted:
            if isinstance(assisted.get("diagnostics"), dict):
                for leg_name, lst in assisted["diagnostics"].items():
                    if isinstance(lst, list):
                        ph = "build" if leg_name == "build" or not inst_ok else "runtime"
                        all_diags.extend((ph, d) for d in lst if isinstance(d, dict))
        else:
            inst_det = cfg.get("install_detail") or {}
            if isinstance(inst_det.get("diagnostics"), list):
                all_diags.extend(("build", d) for d in inst_det["diagnostics"] if isinstance(d, dict))
            if isinstance(cfg.get("diagnostics"), dict):
                for leg_name, lst in cfg["diagnostics"].items():
                    if isinstance(lst, list):
                        ph = "build" if leg_name == "build" or not inst_ok else "runtime"
                        all_diags.extend((ph, d) for d in lst if isinstance(d, dict))

        for phase, d in all_diags:
            did = d.get("id")
            exs = d.get("examples") or []
            ex0 = str(exs[0]).strip() if exs else ""
            if did == "build_download_failed" and not any(x["id"] == "rev_broken_build_archive_url" for x in items):
                t_lbl = f" (`{ex0.split('/')[-1] or ex0}`)" if ex0 else ""
                push_unique(
                    "diag_build_download_failed",
                    f"Compilation stopped while downloading or unpacking an external dependency archive{t_lbl}.",
                    "Update the external download URL in build scripts to an active release mirror, or allow linking a system-installed library.",
                )
            elif did == "build_timeout" and not any(x["id"] == "rev_build_timeout" for x in items):
                mins = ex0 or "20"
                push_unique(
                    "diag_build_timeout",
                    f"Environment build exceeded the {mins}-minute automated runner time limit before completing.",
                    "If setup uses a large or strictly pinned Conda manifest, trim unused packages or specify a lightweight dependency set (or `mamba`) so clean environments resolve within standard CI limits.",
                )
            elif did == "run_timeout":
                mins = ex0 or "20"
                push_unique(
                    "diag_run_timeout",
                    f"Execution exceeded the {mins}-minute automated runner time limit before finishing.",
                    "Document expected runtime or include a small target-region quickstart example in `README.md` for fast installation checks.",
                )
            elif did == "conda_unsatisfiable" and not any(x["id"] == "rev_conda_pin_conflict" for x in items):
                push_unique(
                    "diag_conda_unsatisfiable",
                    "Environment resolution stopped because Conda dependency constraints conflict on current Linux x86_64 channels (`UnsatisfiableError`).",
                    "Relax strict legacy version pins (`==` or `=`) on secondary packages in the Conda manifest.",
                )
            elif did in ("pip_unresolvable", "python_version_mismatch") and not any(
                x["id"] == "rev_pip_version_conflict" for x in items
            ):
                pkg_lbl = f" (`{ex0}`)" if ex0 else ""
                push_unique(
                    "diag_pip_unresolvable",
                    f"Observed a compatibility mismatch between the active Python version and requested packages{pkg_lbl}.",
                    "Declare the required Python version explicitly in `README.md` (for example by creating a Conda or virtual environment with a compatible Python version) before installing dependencies.",
                )
            elif did in ("missing_module", "import_error") and ex0:
                if phase == "build":
                    push_unique(
                        f"diag_{did}_build",
                        f"Package installation failed while importing Python module `{ex0}` during the build step.",
                        f"Declare `{ex0}` as a build prerequisite (for example under `[build-system] requires` in `pyproject.toml` or as a pre-install step in `README.md`) before running `pip install`.",
                    )
                else:
                    push_unique(
                        f"diag_{did}",
                        f"Execution stopped because Python module `{ex0}` was missing or failed to import in the active environment.",
                        f"Include `{ex0}` (with compatible version constraints) in the environment manifest or installation steps in `README.md`.",
                    )
            elif did == "autotools_aux_missing" and not any(x["id"] == "rev_autotools_aux_missing" for x in items):
                push_unique(
                    "diag_autotools_aux",
                    "Native configuration stopped because autotools helper scripts (`config.sub` / `config.guess`) were missing before `./configure`.",
                    "Run `autoreconf -i` (or `automake --add-missing`) before `./configure` in the build steps.",
                )
            elif did in ("missing_header", "cmake_package_missing") and not any(x["id"] == "rev_native_missing_dep" for x in items):
                dep_lbl = f" (`{ex0}`)" if ex0 else ""
                push_unique(
                    f"diag_{did}",
                    f"Compilation stopped because a required system development header or CMake component{dep_lbl} was absent in clean Ubuntu 22.04.",
                    "List required system `-dev` packages (such as `python3-dev` or `zlib1g-dev`) explicitly in `README.md`.",
                )
            elif did == "bad_option":
                fl = f" (`--{ex0.lstrip('-')}`)" if ex0 else ""
                push_unique(
                    "diag_bad_option",
                    f"Execution rejected a command-line option{fl} present in the cited invocation.",
                    "Update the example invocation in `README.md` so its flags match the options accepted at this commit.",
                )
            elif did == "cmd_not_found" and ex0 and not any(
                x["id"] in ("rev_missing_helper_binary", "rev_missing_invoked_executable") for x in items
            ):
                if phase == "build":
                    sug_build_cmd = (
                        f"Ensure `{ex0}` exists in the repository checkout (for example by initializing Git submodules with `git clone --recursive` or generating it with `autoreconf -i` before running the build)."
                        if "/" in ex0
                        else f"Declare the system or environment package providing `{ex0}` in the `README.md` installation steps before running the build."
                    )
                    push_unique(
                        "diag_cmd_not_found_build",
                        f"Compilation or installation stopped because command or script `{ex0}` was not found during the build.",
                        sug_build_cmd,
                    )
                else:
                    push_unique(
                        "diag_cmd_not_found",
                        f"After setup completed, required executable `{ex0}` was absent from `PATH` at runtime.",
                        f"Declare the package or build step installing `{ex0}` in `README.md`, or add its directory to `PATH`.",
                    )

        has_log_cause = any(x["id"].startswith(("rev_", "diag_")) for x in items)
        return {
            "tone": "constructive",
            "eyebrow": "COLLABORATIVE FEEDBACK BASED ON OBSERVED EVIDENCE",
            "headline": "What stopped execution and constructive suggestions from the log",
            "lead": "Every observation below comes directly from the clean-container build and runtime transcripts at this commit (no source patches applied by STRhub):",
            "items": items,
            "honest_note": (
                ""
                if has_log_cause
                else "The console transcript recorded where execution stopped without exposing a single dependency pin, missing header, or config path that STRhub can isolate with certainty. Rather than guessing a fix, STRhub includes the recorded terminal excerpt below and offers Stage 3 manual verification."
            ),
        }

    # 5. Pre-execution documentation / placeholder / platform pause
    blocker_codes = {str((b or {}).get("code") or "") for b in (verdict.get("blockers") or [])}
    gap_items = {str((g or {}).get("item") or "") for g in (verdict.get("readme_gaps") or [])}
    missing_s1 = set(step1.get("missing") or [])

    proc_rev = cfg.get("procedure_review") or {}
    if not gates.get("installs") and (
        "install_not_copyable" in blocker_codes
        or skip_code == "no_standard_installer"
        or "install" in missing_s1
        or (
            proc_rev.get("install_ready") is False
            and ((proc_rev.get("installation") or {}).get("gap") == "commit")
        )
    ):
        v_reason = str(verdict.get("reason") or "").strip()
        inst_reason = str(((proc_rev.get("installation") or {}).get("reason")) or v_reason).strip()
        obs_inst = (
            v_reason
            if (v_reason and re.search(r"\bline \d+\b", v_reason, re.I))
            else "The automated profile did not admit a complete installation procedure from the inspected documentation."
        )
        if re.search(r"installs from a remote Git URL or ref", inst_reason, re.I):
            sug_inst = (
                "Install directly from the cloned repository checkout (for example `python3 -m venv .venv && "
                "source .venv/bin/activate && pip install .`) rather than a remote `git+https://...` URL so every "
                "run builds the exact audited commit."
            )
        elif re.search(r"installation step is outside this profile", inst_reason, re.I):
            sug_inst = (
                "Write the installation block as literal, self-contained commands from the repository root "
                "(declaring required system compilers or packages via `apt-get install`, without unexpanded shell "
                "variables like `$VAR`), or ship a root build manifest (`environment.yml`, `pyproject.toml`, "
                "`Makefile`, or `CMakeLists.txt`)."
            )
        else:
            sug_inst = (
                "Add a fenced `bash` code block under `## Installation` in `README.md` listing the exact commands "
                "to build or install from a clean checkout (`conda`, `pip`, `make`, `cmake`, or `cargo`)."
            )
        push_unique(
            "doc_missing_install",
            obs_inst,
            sug_inst,
        )

    if skip_code == "no_run_command" or "no_command" in blocker_codes or "command" in gap_items:
        push_unique(
            "doc_missing_command",
            (
                "Installation succeeded cleanly, and automated testing paused because no single-command CLI invocation appeared in fenced documentation blocks."
                if gates.get("installs")
                else "The automated profile did not establish a complete command-line invocation from the inspected documentation."
            ),
            "Add a fenced one-line example command in `README.md` showing a sample input and output file (for graphical apps or multi-step pipelines, no standalone CLI block is expected).",
        )

    ev_prop_fb = (((proc_rev.get("evidence") or {}).get("proposal") or {}) if isinstance(proc_rev, dict) else {})
    it_prop_fb = (ev_prop_fb.get("input_type") or {}) if isinstance(ev_prop_fb, dict) else {}
    it_sigs_fb = (it_prop_fb.get("signals") or {}) if isinstance(it_prop_fb, dict) else {}
    reads_format_known = bool(
        it_prop_fb.get("how") in ("read", "command")
        or it_sigs_fb.get("bam")
        or it_sigs_fb.get("fastq")
    )

    if skip_code == "platform_undeclared" or ("input" in gap_items and reads_format_known and not cfg.get("input_type")):
        push_unique(
            "doc_platform_undeclared",
            "The documentation references sequencing reads without stating which sequencing platform (`Illumina`, `Oxford Nanopore`, or `PacBio HiFi`) applies.",
            "State the expected sequencing platform explicitly in `README.md` beside the usage example so users and automated checks select matching reads.",
        )
    elif (
        skip_code == "input_undetermined"
        or "input_undetermined" in blocker_codes
        or "input" in gap_items
        or has_undetermined_input_gap(cfg)
    ):
        push_unique(
            "doc_input_undetermined",
            "STRhub could not identify a declared command-line input file format (such as BAM or FASTQ) in the evaluated documentation.",
            "State the expected input file format explicitly in `README.md` alongside a copyable CLI example (for interactive R/Python packages or graphical tools, no standalone BAM/FASTQ CLI block is expected).",
        )

    if skip_code == "unresolved_placeholders":
        ph_tokens = _extract_backticked_tokens(assisted.get("skip_reason"))
        ph_str = ", ".join(ph_tokens)
        push_unique(
            "doc_unresolved_placeholders",
            (
                f"The cited invocation retains parameter placeholders ({ph_str}) requiring user-supplied configuration or catalog files not chosen automatically."
                if ph_str
                else "The cited invocation retains unresolved placeholder arguments that cannot be filled in without guessing."
            ),
            (
                f"Commit a small default file for {ph_str} and reference its relative path in the `README.md` quickstart example, or document the exact command to obtain it."
                if ph_str
                else "Commit a small default configuration or catalog file and reference its relative path in the `README.md` quickstart example."
            ),
        )

    if skip_code == "assembly_mismatch":
        push_unique(
            "doc_assembly_mismatch",
            "The cited example targets another reference assembly (such as `GRCh37`/`hg19`), while `GRCh38`/`hg38` compatibility is unstated.",
            "State supported reference builds explicitly in `README.md` and, if `GRCh38`/`hg38` is supported, include an `hg38` example command.",
        )

    if skip_code == "multi_sample_reduction_unproven":
        push_unique(
            "doc_multi_sample_unproven",
            "The documented invocation passes multiple input samples, while the documentation does not state whether a single sample is valid.",
            "Include a single-sample invocation example in `README.md` or state explicitly in the option reference that one or more input files (`1+`) are accepted.",
        )

    if skip_code == "custom_input_layout":
        push_unique(
            "doc_custom_input_layout",
            "The cited invocation expects an input directory or custom configuration layout rather than a single sample path on the command line.",
            "Include a self-contained single-sample quickstart example (or commit a minimal example directory/config template) so users can verify installation in one step.",
        )

    if skip_code == "dockerignore_present":
        push_unique(
            "doc_dockerignore",
            "A `.dockerignore` file excludes paths needed during a clean container build.",
            "Ensure `.dockerignore` retains source files, manifests, and quickstart configs needed when building from the checkout root.",
        )

    v_reason_raw = str(verdict.get("reason") or "").strip()
    if not items and v_reason_raw and "neither the repository nor strhub holds" in v_reason_raw.lower():
        push_unique(
            "doc_external_aux_file",
            v_reason_raw,
            "Commit a small demo version of the required auxiliary file for the quickstart example, or document the exact command to download it before running.",
        )

    return {
        "tone": "constructive",
        "eyebrow": "COLLABORATIVE FEEDBACK BASED ON OBSERVED EVIDENCE",
        "headline": "Observed documentation gaps and constructive suggestions",
        "lead": "Automated verification paused before running an analysis rather than inventing missing commands or parameters. Below is what stopped it and how to make clean-checkout reproduction direct:",
        "items": items,
        "honest_note": (
            "Automated evaluation paused without isolating a single copyable adjustment to suggest with certainty; Stage 3 manual verification is available on request."
            if not items
            else ""
        ),
    }


def _build_tool_scope_line(cfg: dict) -> str:
    """Evidence-grounded read-length (short vs long reads) and STR evaluation
    panel (Forensic vs Medical STR) subtitle for the Cover. Never guesses or
    emits a generic placeholder when no input/panel evidence was detected."""
    proc_rev = cfg.get("procedure_review") or {}
    ev_prop = ((proc_rev.get("evidence") or {}).get("proposal") or {}) if isinstance(proc_rev, dict) else {}
    it_prop = (ev_prop.get("input_type") or {}) if isinstance(ev_prop, dict) else {}
    assisted = cfg.get("assisted_run") or {}
    ds = cfg.get("dataset") or {}
    eff_type = str(
        (assisted.get("dataset_used") if (assisted.get("passed") or assisted.get("attempted")) else None)
        or cfg.get("input_type")
        or ""
    ).strip()

    plat_names = {
        "illumina": "Illumina",
        "ont": "ONT",
        "pacbio": "PacBio HiFi",
    }
    unsup = it_prop.get("unsupported") if isinstance(it_prop.get("unsupported"), dict) else {}
    unsup_kinds = list(unsup.get("kinds") or [])

    modality = str(it_prop.get("modality") or ds.get("read_modality") or "").strip().lower()
    if not modality:
        if any(tok in eff_type for tok in ("ont", "pacbio")):
            modality = "long"
        elif "illumina" in eff_type:
            modality = "short"

    sup_plats = [
        plat_names.get(str((p or {}).get("platform") or "").lower(), "")
        for p in (it_prop.get("supported_platforms") or [])
        if isinstance(p, dict) and (p or {}).get("basis") != "modality"
    ]
    sup_plats = list(dict.fromkeys(p for p in sup_plats if p))
    if not sup_plats and it_prop.get("platform_basis") != "modality":
        if "ont" in eff_type or unsup.get("platform") == "ont":
            sup_plats = ["ONT"]
        elif "pacbio" in eff_type or unsup.get("platform") == "pacbio":
            sup_plats = ["PacBio HiFi"]
        elif "illumina" in eff_type or unsup.get("platform") == "illumina":
            sup_plats = ["Illumina"]

    read_part = ""
    if "signal" in unsup_kinds:
        plat_tag = f"{'/'.join(sup_plats)} · " if sup_plats else ""
        read_part = f"Long-read sequencing ({plat_tag}raw FAST5/POD5 signal)"
    elif modality == "long":
        read_part = f"Long-read sequencing ({' / '.join(sup_plats)})" if sup_plats else "Long-read sequencing"
    elif modality == "short":
        read_part = f"Short-read sequencing ({' / '.join(sup_plats)})" if sup_plats else "Short-read sequencing"
    elif sup_plats:
        read_part = f"{' / '.join(sup_plats)} sequencing"

    panel_match = (it_prop.get("panel_match") or {}) if isinstance(it_prop.get("panel_match"), dict) else {}
    slice_ov = ((it_prop.get("slice_overlaps") or {}).get("overlaps") or {}) if isinstance(it_prop.get("slice_overlaps"), dict) else {}
    med_ov = sum(int(v or 0) for k, v in slice_ov.items() if datasets_lib.panel_of(str(k)) == "medical")
    for_ov = sum(int(v or 0) for k, v in slice_ov.items() if datasets_lib.panel_of(str(k)) != "medical")

    ds_plat = "ONT" if "ont" in eff_type else ("PacBio HiFi" if "pacbio" in eff_type else ("Illumina" if "illumina" in eff_type else ""))
    plat_suffix = f" ({ds_plat})" if ds_plat and ds_plat not in read_part else ""

    eff_panel_kind = datasets_lib.panel_of(eff_type) if eff_type else None
    panel_part = ""
    if eff_panel_kind == "medical" or panel_match.get("panel") == "medical":
        if panel_match.get("panel") == "medical" or (med_ov >= 3 and for_ov == 0):
            panel_part = f"Medical STR catalog (51 disease-expansion loci){plat_suffix}"
        else:
            panel_part = f"Evaluated on Medical STR panel (51 loci){plat_suffix}"
    elif eff_type == "illumina-bam-hg38-y":
        panel_part = f"Forensic Y-STR panel (14 loci){plat_suffix}"
    elif eff_type == "illumina-str-fastq":
        panel_part = f"Forensic STR / Identity SNP panel{plat_suffix}"
    elif eff_type in ("illumina-bam-hg38", "ont-bam-hg38", "pacbio-hifi-bam-hg38"):
        if for_ov >= 3 and med_ov == 0:
            panel_part = f"Forensic Autosomal STR catalog (CODIS){plat_suffix}"
        else:
            panel_part = f"Evaluated on Forensic Autosomal STR slice (CODIS){plat_suffix}"
    elif "cohort" in unsup_kinds:
        panel_part = "Multi-sample cohort workflow"
    elif "vcf" in unsup_kinds:
        panel_part = "Downstream VCF variant workflow"
    elif "maf" in unsup_kinds:
        panel_part = "Multiple-alignment (MAF) workflow"

    if is_non_shell_library_call(cfg) and not panel_part:
        panel_part = "Interactive R / function library (no standalone CLI)"
    elif is_capillary_fsa_report(cfg) and not read_part:
        read_part = "Capillary electrophoresis (.fsa/.hid)"

    return "  ·  ".join(p for p in (read_part, panel_part) if p)


def _web_report_info(cfg: dict) -> tuple[str, str]:
    """Return `(url, status_note)` for the interactive Web report matching this PDF."""
    if cfg.get("permalink"):
        return (str(cfg["permalink"]), "Published interactive report, full terminal logs, and JSON record")
    did = str(cfg.get("dispatch_id") or "").strip()
    if did:
        return (
            f"https://strhub.app/verified/trial/{did}",
            "Private 30-day interactive web report with full terminal logs",
        )
    return ("https://strhub.app/verified", "Unpublished test run · interactive portal")


# ── Page 1: Cover (Institutional Title + Metadata + 3-Stage Process + Summary) ─
def build_cover(cfg):
    els = []
    els.append(build_header_cover())
    els.append(HR(TEAL, thickness=1.5, spaceB=6, spaceA=10))

    # Institutional Document Title + Tool Identity (clean open header matching reference cover)
    els.append(Paragraph(
        "Technical Reproducibility Validation Report",
        S("rt_main", fontSize=12.2, fontName="Helvetica-Bold", textColor=colors.HexColor("#334155"), leading=15.5, spaceAfter=6),
    ))
    els.append(Paragraph(
        esc(cfg["tool_name"]),
        S("tn_main", fontSize=20.5, fontName="Helvetica-Bold", textColor=INK, leading=24, spaceAfter=2),
    ))
    if cfg.get("tool_version"):
        els.append(Paragraph(
            f"Version {esc(cfg['tool_version'])}",
            S("tv_main", fontSize=9.8, textColor=GRAY, leading=13, spaceAfter=1),
        ))
    scope_line = _build_tool_scope_line(cfg)
    if scope_line:
        els.append(Paragraph(
            esc(scope_line),
            S("ts_scope", fontSize=9.3, textColor=colors.HexColor("#475569"), leading=13),
        ))

    els.append(HR(BORDER, thickness=0.5, spaceB=6, spaceA=2.5))

    badge_label, badge_tone = cfg.get("unified_badge") or compute_unified_badge(cfg)
    result_pill = status_pill(badge_label, badge_tone, align="LEFT")

    assisted = cfg.get("assisted_run") or {}
    verdict_obj = cfg.get("verdict") or {}
    ran_on_bundled_example = (
        (verdict_obj.get("basis") == "example" and verdict_obj.get("code") == "runs")
        or (assisted.get("execution_basis") == "example" and assisted.get("passed"))
    )
    ds_name = (
        (cfg.get("dataset") or {}).get("name")
        or ("Repository bundled example data" if ran_on_bundled_example else "")
    )
    env_data_str = esc(cfg.get("container_os", "ubuntu-22.04"))
    if ds_name:
        short_ds = (ds_name[:66] + "…") if len(ds_name) > 67 else ds_name
        env_data_str += f"  ·  {esc(short_ds)}"

    mode_desc = (
        "Automated 3-stage evaluation (Stages 1 and 2 evaluated · no source patches applied by STRhub)"
        if (assisted.get("attempted") or assisted.get("evaluated"))
        else "Automated evaluation (Stage 1 executed literally from public documentation)"
    )
    ver_when = (cfg["ver_date"] + (f"  ({cfg['ver_time']})" if cfg.get("ver_time") else "")).strip()
    commit_full = cfg.get("commit") or "—"
    commit_cell = (
        f'<font name="Courier" size="8.2">{link(cfg["commit_url"], esc(commit_full))}</font>'
        if cfg.get("commit_url") and commit_full != "—"
        else f'<font name="Courier" size="8.2">{esc(commit_full)}</font>'
    )
    repo_cell = link(cfg["repo_url"], esc(cfg["repo_url"])) if cfg.get("repo_url") else "—"

    web_url, _ = _web_report_info(cfg)
    record_parts: list[str] = [link(web_url, esc(web_url))]
    if not cfg.get("permalink"):
        record_parts.append("private 30-day trial" if cfg.get("dispatch_id") else "unpublished test run")
    if cfg.get("ci_run"):
        record_parts.append(link(cfg["ci_run"], "GitHub Actions CI logs"))
    record_cell = "  ·  ".join(record_parts)

    meta_rows = [
        ("Verification date",    esc(ver_when)),
        ("Repository",           repo_cell),
        ("Repository commit",    commit_cell),
        ("Result",               result_pill),
        ("Environment and data", env_data_str),
        ("Evaluation mode",      esc(mode_desc)),
        ("Full web report",      record_cell),
    ]
    meta_tbl = Table(
        [
            [
                Paragraph(k, ST["meta_label"]),
                v if isinstance(v, Flowable) else Paragraph(v, ST["tbl_cell"]),
            ]
            for k, v in meta_rows
        ],
        colWidths=[38 * mm, CW - 38 * mm],
    )
    meta_tbl.setStyle(TableStyle([
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",   (0, 0), (-1, -1), 0),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
        ("TOPPADDING",    (0, 0), (-1, -1), 3.4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4),
        ("LINEBELOW",     (0, 0), (-1, -2), 0.35, BORDER),
    ]))
    els.append(meta_tbl)
    els.append(HR(BORDER, thickness=0.5, spaceB=2.5, spaceA=8))

    # ── How STRhub Evaluates This Commit (3-Stage Process) ────────────────────
    els.append(Paragraph(
        '<font name="Helvetica-Bold" size="10.4" color="#0F172A">How STRhub evaluates this commit (3-stage process)</font>',
        S("p3h", leading=14, spaceAfter=2.5),
    ))
    els.append(Paragraph(
        "Stage 1 attempts documented commands in the declared baseline environment. "
        "If it stops, Stage 2 runs automatically adding standard build dependencies, root manifests, output folders, "
        "or CLI sample paths without applying source patches. When both stop, Stage 3 offers manual review by the STRhub team.",
        ST["body_sm"],
    ))
    els.append(vspace(2.8))

    stages_3 = describe_stage_outcomes(cfg)
    gap = 3.0 * mm
    card_w = (CW - 2 * gap) / 3.0

    def _stage_card_cell(st_info: dict) -> Table:
        ctone = st_info["card_tone"]
        if ctone == "green":
            c_bg, c_bd = SUCCESS_CARD_BG, SUCCESS_BORDER
        elif ctone == "amber":
            c_bg, c_bd = WARNING_CARD_BG, WARNING_BORDER
        elif ctone == "dashed":
            c_bg, c_bd = GRAY_LIGHT, NEUTRAL_BORDER
        else:
            c_bg, c_bd = WHITE, BORDER

        stage_pill = PillBadge(
            st_info["badge"],
            NEUTRAL_PILL_BG,
            colors.HexColor("#475569"),
            border=BORDER,
            font_size=6.8,
            pad_x=6.5,
            pad_y=2.0,
            align="LEFT",
        )
        inner = [
            Paragraph(
                f'<font name="Helvetica-Bold" size="8.8" color="#0F172A">{esc(st_info["title"])}</font>',
                S("sct", leading=11.5, spaceAfter=2.5),
            ),
            stage_pill,
            vspace(1.8),
            Paragraph(esc(st_info["how"]), S("sch", fontSize=7.9, textColor=GRAY, leading=10.8, spaceAfter=3.5)),
            HR(BORDER, thickness=0.4, spaceB=1, spaceA=3),
            Paragraph(
                f'<font name="Helvetica-Bold" size="8.2" color="{st_info["status_color"]}">{esc(st_info["status"])}</font>',
                S("scs", leading=11),
            ),
        ]
        card = Table([[inner]], colWidths=[card_w])
        card.setStyle(TableStyle([
            ("BACKGROUND",     (0, 0), (-1, -1), c_bg),
            ("BOX",            (0, 0), (-1, -1), 0.65, c_bd),
            ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ("VALIGN",         (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING",     (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING",  (0, 0), (-1, -1), 7),
            ("LEFTPADDING",    (0, 0), (-1, -1), 8.5),
            ("RIGHTPADDING",   (0, 0), (-1, -1), 8.5),
        ]))
        return card

    cards_row = Table(
        [[_stage_card_cell(stages_3[0]), "", _stage_card_cell(stages_3[1]), "", _stage_card_cell(stages_3[2])]],
        colWidths=[card_w, gap, card_w, gap, card_w],
    )
    cards_row.setStyle(TableStyle([
        ("VALIGN",        (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING",   (0, 0), (-1, -1), 0),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
        ("TOPPADDING",    (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    els.append(cards_row)
    els.append(vspace(2.4))

    # Non-forcing principle callout strip (matching Web Cover)
    no_force_p = Paragraph(
        '<font name="Helvetica-Bold" color="#0F172A">Why STRhub never forces execution:</font> '
        "For security and scientific reproducibility, automated runs follow documented instructions step by step "
        "and never guess missing parameters or patch code silently. Stopping here does not mean the software is faulty: "
        'in many cases, a small <font name="Courier" size="8">README</font> addition is enough to verify automatically. '
        f'Requirements: {link("https://strhub.app/verified/requirements", "strhub.app/verified/requirements")}.',
        ST["body_sm"],
    )
    els.append(boxed([no_force_p], bg=GRAY_LIGHT, border_color=BORDER, pad=6.5, left_pad=10))
    els.append(vspace(3.8))

    # ── Summary in Plain Language (matching Web HumanConclusionCard) ──────────
    els.append(Paragraph(
        '<font name="Helvetica-Bold" size="10.4" color="#0F172A">Summary at a glance</font>',
        S("pgl", leading=14, spaceAfter=3),
    ))
    plain_items = plain_conclusion_items_for(cfg)
    plain_pars = []
    for idx, (q_title, q_body) in enumerate(plain_items):
        plain_pars.append(Paragraph(
            f'<font color="#00909c">◆</font>  <font name="Helvetica-Bold" color="#0F172A">{esc(q_title)}</font>  '
            f'{fmt_inline(q_body, code_size=7.9)}',
            S(f"pl_{idx}", fontSize=8.4, textColor=INK_BODY, leading=11.8, spaceAfter=2.5 if idx < len(plain_items) - 1 else 0),
        ))
    els.append(boxed(plain_pars, bg=TEAL_LIGHT, border_color=TEAL_MID, pad=7.5, left_pad=10))
    return els


# ── Pages 2+: Constructive Diagnosis, Stage Details, Output & Scope ───────────
def _render_constructive_section(cfg: dict) -> list:
    fb = cfg.get("constructive") or build_constructive_feedback(cfg)
    tone = fb["tone"]
    if tone == "positive":
        c_fg, c_bg, c_bd = SUCCESS_HEX, SUCCESS_CARD_BG, SUCCESS_BORDER
    elif tone == "scope":
        c_fg, c_bg, c_bd = NEUTRAL_HEX, GRAY_LIGHT, NEUTRAL_BORDER
    else:
        c_fg, c_bg, c_bd = INFO_HEX, INFO_CARD_BG, INFO_BORDER

    card_els = [
        Paragraph(f'<font name="Helvetica-Bold" size="7.4" color="{c_fg}">{esc(fb["eyebrow"])}</font>', S("feb", leading=10, spaceAfter=1.5)),
        Paragraph(f'<font name="Helvetica-Bold" size="9.8" color="#0F172A">{esc(fb["headline"])}</font>', S("fhl", leading=13, spaceAfter=2)),
        Paragraph(fmt_inline(fb["lead"]), ST["body_sm"]),
    ]

    for idx, item in enumerate(fb.get("items") or []):
        card_els.append(vspace(2))
        sub_pars = [
            Paragraph(
                f'<font name="Helvetica-Bold" color="#0F172A">Observed cause:</font> {fmt_inline(item["observed"])}',
                S(f"fob_{idx}", fontSize=8.4, textColor=INK_BODY, leading=12, spaceAfter=2),
            ),
            Paragraph(
                f'<font name="Helvetica-Bold" color="{c_fg}">Constructive suggestion:</font> {fmt_inline(item["suggestion"])}',
                S(f"fsg_{idx}", fontSize=8.4, textColor=INK, leading=12),
            ),
        ]
        sub_box = Table([[sub_pars]], colWidths=[CW - 22])
        sub_box.setStyle(TableStyle([
            ("BACKGROUND",     (0, 0), (-1, -1), WHITE),
            ("BOX",            (0, 0), (-1, -1), 0.5, BORDER),
            ("ROUNDEDCORNERS", [5, 5, 5, 5]),
            ("TOPPADDING",     (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING",  (0, 0), (-1, -1), 6),
            ("LEFTPADDING",    (0, 0), (-1, -1), 8.5),
            ("RIGHTPADDING",   (0, 0), (-1, -1), 8.5),
        ]))
        card_els.append(sub_box)

    if fb.get("honest_note"):
        card_els.append(vspace(2))
        note_box = Table(
            [[Paragraph(fmt_inline(fb["honest_note"]), ST["body_sm"])]],
            colWidths=[CW - 22],
        )
        note_box.setStyle(TableStyle([
            ("BACKGROUND",     (0, 0), (-1, -1), WHITE),
            ("BOX",            (0, 0), (-1, -1), 0.5, BORDER),
            ("ROUNDEDCORNERS", [5, 5, 5, 5]),
            ("TOPPADDING",     (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING",  (0, 0), (-1, -1), 6),
            ("LEFTPADDING",    (0, 0), (-1, -1), 8.5),
            ("RIGHTPADDING",   (0, 0), (-1, -1), 8.5),
        ]))
        card_els.append(note_box)

    return [
        section_num("1", "Constructive Diagnosis and Suggested Improvements", first=True),
        boxed(card_els, bg=c_bg, border_color=c_bd, pad=7.5, left_pad=11),
    ]


def _gate_cell_states_stage1(
    gates_dict: dict,
    exec_established: bool | None,
    verdict_code: str | None = None,
    verdict_basis: str | None = None,
) -> list[str]:
    if verdict_basis == "example" and verdict_code == "runs":
        return ["pass", "pass", "pass", "pass", "na"]
    states: list[str] = []
    stopped_found = False
    is_pre_exec = exec_established is False or verdict_code in ("undetermined", "out_of_scope")
    for key, _, _ in GATE_DISPLAY:
        ok = bool(gates_dict.get(key, False))
        if ok:
            states.append("pass")
        elif not stopped_found:
            stopped_found = True
            states.append("blocked" if is_pre_exec else "stopped")
        else:
            states.append("na")
    return states


def _gate_cell_states_stage2(assisted: dict, strict_installs: bool = False) -> list[str]:
    if not assisted.get("attempted"):
        g = assisted.get("gates") or {}
        avail = "pass" if g.get("available") else "na"
        if strict_installs:
            return [avail, "pass", "blocked", "na", "na"]
        return [avail, "blocked", "na", "na", "na"]
    g = assisted.get("gates") or {}
    states: list[str] = []
    stopped_found = False
    for key, _, _ in GATE_DISPLAY:
        if key == "content" and assisted.get("execution_basis") == "example" and assisted.get("passed"):
            states.append("na")
            continue
        ok = bool(g.get(key, False))
        if ok:
            states.append("adj_pass" if assisted.get("passed") else "pass")
        elif not stopped_found:
            stopped_found = True
            states.append("stopped")
        else:
            states.append("na")
    return states


def build_body(cfg):
    els = []

    # §1 Constructive Diagnosis & Suggested Improvements
    els.extend(_render_constructive_section(cfg))

    # §2 Verification Gates & Run-Specific Stage Details
    els.append(section_num("2", "Verification Gates and Stage Execution Details"))

    gates_dict = dict(cfg.get("gates") or {})
    assisted = cfg.get("assisted_run") or {}
    verdict = cfg.get("verdict") or {}
    has_stage2 = bool(assisted.get("attempted") or assisted.get("evaluated"))
    s1_states = _gate_cell_states_stage1(
        gates_dict,
        cfg.get("execution_finding_established", True),
        verdict.get("code"),
        verdict.get("basis"),
    )
    s2_states = _gate_cell_states_stage2(assisted, bool(gates_dict.get("installs"))) if has_stage2 else []

    if has_stage2:
        g_rows = [[
            Paragraph("GATE", ST["tbl_header"]),
            Paragraph("WHAT STRHUB VERIFIES", ST["tbl_header"]),
            Paragraph("STAGE 1 (LITERAL)", S("gh1", parent=ST["tbl_header"], alignment=TA_CENTER)),
            Paragraph("STAGE 2 (ADJUSTED)", S("gh2", parent=ST["tbl_header"], alignment=TA_CENTER)),
        ]]
        for idx, (_, g_name, g_desc) in enumerate(GATE_DISPLAY):
            g_rows.append([
                Paragraph(g_name, ST["gate_name"]),
                Paragraph(g_desc, ST["gate_desc"]),
                pass_badge(s1_states[idx]),
                pass_badge(s2_states[idx]),
            ])
        col_ws = [32 * mm, CW - 32 * mm - 30 * mm - 31 * mm, 30 * mm, 31 * mm]
    else:
        g_rows = [[
            Paragraph("GATE", ST["tbl_header"]),
            Paragraph("WHAT STRHUB VERIFIES", ST["tbl_header"]),
            Paragraph("STAGE 1 (LITERAL)", S("gh1", parent=ST["tbl_header"], alignment=TA_CENTER)),
        ]]
        for idx, (_, g_name, g_desc) in enumerate(GATE_DISPLAY):
            g_rows.append([
                Paragraph(g_name, ST["gate_name"]),
                Paragraph(g_desc, ST["gate_desc"]),
                pass_badge(s1_states[idx]),
            ])
        col_ws = [36 * mm, CW - 36 * mm - 28 * mm, 28 * mm]

    gt = Table(g_rows, colWidths=col_ws)
    gt_style = [
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
        ("VALIGN",         (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND",     (0, 0), (-1, 0),  GRAY_LIGHT),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, GRAY_LIGHT]),
        ("LINEBELOW",      (0, 0), (-1, 0),  0.6, BORDER),
        ("LINEBELOW",      (0, 1), (-1, -2), 0.35, BORDER),
        ("BOX",            (0, 0), (-1, -1), 0.65, BORDER),
        ("LEFTPADDING",    (0, 0), (-1, -1), 9),
        ("RIGHTPADDING",   (0, 0), (-1, -1), 9),
        ("TOPPADDING",     (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING",  (0, 0), (-1, -1), 4.5),
        ("ALIGN",          (2, 0), (-1, -1), "CENTER"),
    ]
    gt.setStyle(TableStyle(gt_style))
    els.append(gt)
    els.append(vspace(3.0))

    # Stage 1 Summary Card
    step1 = dict(cfg.get("step1") or {})
    if (
        gates_dict.get("installs")
        and step1.get("code") == "cannot_tell"
        and "Nothing was executed." in str(step1.get("body") or "")
    ):
        prev_missing = list(step1.get("missing") or [])
        prev_missing_text = list(step1.get("missing_text") or [])
        step1 = step1_says({
            "gates": gates_dict,
            "verdict": verdict,
            "procedure_review": cfg.get("procedure_review") or {},
        })
        if not step1.get("missing") and prev_missing:
            step1["missing"] = prev_missing
        if not step1.get("missing_text") and prev_missing_text:
            step1["missing_text"] = prev_missing_text
    s1_parts = [
        Paragraph(
            '<font name="Helvetica-Bold" size="9" color="#0F172A">Stage 1 · Strictly as documented</font>',
            S("s1t", leading=12, spaceAfter=1.5),
        )
    ]
    undetermined_input = has_undetermined_input_gap(cfg)
    non_cli_lib_body = is_non_shell_library_call(cfg)
    capillary_fsa_body = is_capillary_fsa_report(cfg)
    if (non_cli_lib_body or capillary_fsa_body) and step1.get("code") == "cannot_tell":
        scope_body = (
            "Interactive library or R function package without a standalone command-line executable. The limitation is ours. Nothing here is a finding about the tool."
            if non_cli_lib_body
            else "Capillary electrophoresis signal files (.fsa/.hid) fall outside the MPS/NGS command-line evaluation scope. The limitation is ours. Nothing here is a finding about the tool."
        )
        step1 = {
            **step1,
            "code": "ours",
            "headline": "STRhub could not attempt the documented run.",
            "body": scope_body,
            "missing": [],
            "missing_text": [],
        }
    elif (undetermined_input or has_pre_fix_false_scope_gap(cfg)) and step1.get("code") == "ours":
        s1_parts.append(Paragraph(
            '<font name="Helvetica-Bold" color="#1E293B">As documented, a third party cannot tell how to run it.</font>  '
            "STRhub could not identify a declared command-line input format or copyable CLI procedure at this commit, "
            "so execution stopped prior to container staging. Stopping here does not indicate a fault in the software.",
            ST["body_sm"],
        ))
        step1 = {**step1, "headline": ""}
    if step1.get("headline"):
        s1_parts.append(Paragraph(
            f'<font name="Helvetica-Bold" color="#1E293B">{esc(step1["headline"])}</font>  '
            f'{fmt_inline(step1.get("body", ""))}',
            ST["body_sm"],
        ))
    elif not ((undetermined_input or has_pre_fix_false_scope_gap(cfg)) and (cfg.get("step1") or {}).get("code") == "ours") and verdict.get("reason"):
        s1_parts.append(Paragraph(fmt_inline(verdict["reason"]), ST["body_sm"]))

    _pdf_block_labels = {
        "install": "copyable installation commands",
        "command": "a concrete single-command example",
        "input": "declared input files reachable in a clean checkout",
        "output": "an explicit output file or format declaration",
    }
    missing_items = [
        _pdf_block_labels.get(str(k), str(k))
        for k in (step1.get("missing") or [])
        if k
    ] or [str(m) for m in (step1.get("missing_text") or []) if m]
    if missing_items:
        missing_joined = "; ".join(esc(m) for m in missing_items)
        req_url = "https://strhub.app/verified/requirements"
        s1_parts.append(vspace(1.2))
        s1_parts.append(Paragraph(
            f'<font name="Helvetica-Bold" color="#64748B">Needed for unamended Stage 1 execution:</font> '
            f'<font color="#0F172A">{missing_joined}</font> '
            f'<font color="#64748B">(see {link(req_url, "strhub.app/verified/requirements")}).</font>',
            ST["body_sm"],
        ))

    # Stage 1 command when present and non-placeholder
    clean_s1_cmd = (cfg.get("clean_raw_cmd") or "").strip()
    if clean_s1_cmd and not clean_s1_cmd.startswith("true") and not non_cli_lib_body:
        command_heading, command_lead = cfg.get("command_presentation") or command_presentation(None)
        s1_parts.append(vspace(1.8))
        s1_parts.append(Paragraph(
            f'<font name="Helvetica-Bold" color="#0F172A">{esc(command_heading)}:</font> '
            f'<font color="#64748B">{esc(command_lead)}</font>',
            ST["muted_sm"],
        ))
        s1_parts.append(vspace(1))
        cmd_inner = Table(
            [[Preformatted(_wrap_mono_text("\n".join(cfg.get("cmd_lines_body") or [f"$ {clean_s1_cmd}"]), width=88), ST["mono"])]],
            colWidths=[CW - 22],
        )
        cmd_inner.setStyle(TableStyle([
            ("ROUNDEDCORNERS", [5, 5, 5, 5]),
            ("BACKGROUND",     (0, 0), (-1, -1), WHITE),
            ("BOX",            (0, 0), (-1, -1), 0.5, BORDER),
            ("TOPPADDING",     (0, 0), (-1, -1), 5.5),
            ("BOTTOMPADDING",  (0, 0), (-1, -1), 5.5),
            ("LEFTPADDING",    (0, 0), (-1, -1), 8.5),
            ("RIGHTPADDING",   (0, 0), (-1, -1), 8.5),
        ]))
        s1_parts.append(cmd_inner)

    els.append(boxed(s1_parts, bg=GRAY_LIGHT, border_color=BORDER, pad=6.0, left_pad=10))

    # Non-fatal errors/warnings reported during Stage 1 run
    errs = diagnose_log.summarize(cfg.get("diagnostics") or {})
    if errs:
        els.append(vspace(2))
        err_items = [
            f"{esc(e['title'])} ({e['count']}x)"
            for e in errs[:4]
        ]
        els.append(boxed([
            Paragraph(
                f'<font name="Helvetica-Bold" color="{WARNING_HEX}">Console warnings/errors reported during run:</font> '
                + "  ·  ".join(err_items),
                ST["body_sm"],
            )
        ], bg=WARNING_CARD_BG, border_color=WARNING_BORDER, pad=6, left_pad=10))

    # Stage 2 Run-Specific Details Card (when evaluated or attempted)
    if has_stage2:
        els.append(vspace(2.5))
        adjs = list(assisted.get("adjustments") or [])
        if assisted.get("attempted"):
            a_passed = assisted.get("passed") is True
            a_gates = assisted.get("gates") or {}
            a_trace_run = (assisted.get("execution_trace") or {}).get("run") or {}
            run_actually_executed = (
                bool(a_trace_run.get("executed"))
                if "executed" in a_trace_run
                else bool(a_gates.get("installs"))
            )
            if a_passed:
                s2_title = f"Stage 2 · Runs with standard adjustments ({len(adjs)} adjustment(s), no source patches applied by STRhub)"
                s2_bg, s2_bd, s2_col = WARNING_CARD_BG, WARNING_BORDER, WARNING_HEX
            elif assisted.get("exploration_retained_stage1"):
                n_alt = len(assisted.get("panel_fallback_attempts") or []) or 1
                s2_title = f"Stage 2 · Explored {n_alt} alternate STR panel(s); no additional loci matched (Stage 1 result retained)"
                s2_bg, s2_bd, s2_col = GRAY_LIGHT, BORDER, "#475569"
            elif a_gates.get("runs"):
                s2_title = f"Stage 2 · Executed with {len(adjs)} adjustment(s): ran without valid output (no source patches applied by STRhub)"
                s2_bg, s2_bd, s2_col = GRAY_LIGHT, BORDER, DESTRUCTIVE_HEX
            elif a_gates.get("installs"):
                s2_title = f"Stage 2 · Executed with {len(adjs)} adjustment(s): installed, then stopped while running (no source patches applied by STRhub)"
                s2_bg, s2_bd, s2_col = GRAY_LIGHT, BORDER, DESTRUCTIVE_HEX
            else:
                s2_title = f"Stage 2 · Executed with {len(adjs)} adjustment(s) and stopped during installation (no source patches applied by STRhub)"
                s2_bg, s2_bd, s2_col = GRAY_LIGHT, BORDER, DESTRUCTIVE_HEX

            s2_els: list = [
                Paragraph(
                    f'<font name="Helvetica-Bold" size="9" color="{s2_col}">{esc(s2_title)}</font>',
                    S("s2h", leading=12, spaceAfter=2.5),
                )
            ]

            if adjs:
                s2_els.append(Paragraph(
                    '<font name="Helvetica-Bold" color="#0F172A">What Stage 2 specifically applied in this container:</font>',
                    ST["muted_sm"],
                ))
                s2_els.append(vspace(1))
                for idx_a, adj in enumerate(adjs):
                    applied_txt = fmt_inline(adj.get("adjustment_applied", "—"), code_size=7.7)
                    s2_els.append(Paragraph(
                        f'<font color="{s2_col}"><b>{idx_a + 1}.</b></font>  {applied_txt}',
                        S(f"s2a_{idx_a}", fontSize=8.3, textColor=INK_BODY, leading=11.8, leftIndent=8, firstLineIndent=-8, spaceAfter=1.2),
                    ))

            vc = assisted.get("verified_commands") or {}
            cmd_seq: list[str] = []
            if vc.get("extra_apt"):
                cmd_seq.append(f"apt-get update && apt-get install -y {' '.join(vc['extra_apt'])}")
            for ic in (vc.get("install") or []):
                cmd_seq.append(str(ic))
            if run_actually_executed:
                for md in (vc.get("mkdir_dirs") or []):
                    cmd_seq.append(f"mkdir -p {md}")
                if vc.get("run"):
                    unwrapped_s2, _ = assisted_remediation.unwrap_example(str(vc["run"]))
                    cmd_seq.append(re.sub(r"\s+", " ", unwrapped_s2).strip())

            if cmd_seq:
                s2_els.append(vspace(2))
                if a_passed:
                    lbl = "Verified Stage 2 commands (reproducible from clean checkout):"
                elif run_actually_executed:
                    lbl = "Commands executed in Stage 2 container:"
                else:
                    lbl = "Build commands executed in Stage 2 container (run command not reached):"
                s2_els.append(Paragraph(f'<font name="Helvetica-Bold" color="#0F172A">{lbl}</font>', ST["muted_sm"]))
                s2_els.append(vspace(1))
                s2_cmd_tbl = Table(
                    [[Preformatted(_wrap_mono_text("\n".join(f"$ {c}" for c in cmd_seq), width=88), ST["mono"])]],
                    colWidths=[CW - 22],
                )
                s2_cmd_tbl.setStyle(TableStyle([
                    ("ROUNDEDCORNERS", [5, 5, 5, 5]),
                    ("BACKGROUND",     (0, 0), (-1, -1), WHITE),
                    ("BOX",            (0, 0), (-1, -1), 0.5, BORDER),
                    ("TOPPADDING",     (0, 0), (-1, -1), 5.5),
                    ("BOTTOMPADDING",  (0, 0), (-1, -1), 5.5),
                    ("LEFTPADDING",    (0, 0), (-1, -1), 8.5),
                    ("RIGHTPADDING",   (0, 0), (-1, -1), 8.5),
                ]))
                s2_els.append(s2_cmd_tbl)

            els.append(boxed(s2_els, bg=s2_bg, border_color=s2_bd, pad=6.0, left_pad=10))
        else:
            # Stage 2 evaluated, paused before launching container
            detected_manifest = _detect_evaluated_manifest(cfg.get("evidence"))
            if gates_dict.get("installs"):
                env_chk = "Stage 1 already installed the environment cleanly."
            elif detected_manifest:
                env_chk = f"Inspected the file tree and detected `{detected_manifest}` as a candidate build manifest."
            elif assisted.get("skip_reason_code") == "no_standard_installer":
                env_chk = "Scanned root files for standard build manifests (`environment.yml`, `pyproject.toml`, `setup.py`, `Makefile`, `CMakeLists.txt`, `install.sh`) and found none at this commit."
            else:
                env_chk = "Inspected repository files and documented installation blocks at this commit."

            if non_cli_lib_body:
                skip_txt = (
                    "Automated Run 2 was not attempted because an interactive library or R function package "
                    "without a standalone command-line executable falls outside the MPS/NGS CLI automated scope."
                )
            elif capillary_fsa_body:
                skip_txt = (
                    "Automated Run 2 was not attempted because capillary electrophoresis signal files (.fsa/.hid) "
                    "fall outside the MPS/NGS sequencing-read automated scope."
                )
            elif undetermined_input and assisted.get("skip_reason_code") == "unsupported_input_type":
                skip_txt = (
                    "Automated Run 2 was evaluated, and STRhub could not identify a declared sequencing "
                    "input format (such as BAM or FASTQ) or a runnable CLI example in the evaluated "
                    "documentation, so automatic staging stopped without guessing."
                )
            else:
                skip_txt = str(assisted.get("skip_reason") or "No deterministic documentation-only adjustment applied without inventing parameters.").strip()
            s2_eval_els = [
                Paragraph(
                    '<font name="Helvetica-Bold" size="9" color="#0F172A">Stage 2 · What automated evaluation specifically checked in this run</font>',
                    S("s2et", leading=12, spaceAfter=2),
                ),
                Paragraph(
                    f'<font name="Helvetica-Bold" color="#0F172A">1. Build check:</font> {fmt_inline(env_chk)}',
                    S("s2e1", fontSize=8.3, textColor=INK_BODY, leading=11.8, spaceAfter=1.5),
                ),
                Paragraph(
                    f'<font name="Helvetica-Bold" color="#0F172A">2. Command and input check:</font> {fmt_inline(skip_txt)}',
                    S("s2e2", fontSize=8.3, textColor=INK_BODY, leading=11.8, spaceAfter=1.5),
                ),
                Paragraph(
                    '<font name="Helvetica-Bold" color="#0F172A">3. Action taken:</font> '
                    "0 adjustments applied and no container launched in Stage 2, because STRhub never invents missing parameters or edits source files.",
                    S("s2e3", fontSize=8.3, textColor=INK_BODY, leading=11.8),
                ),
            ]
            els.append(boxed(s2_eval_els, bg=GRAY_LIGHT, border_color=BORDER, pad=6.0, left_pad=10))

    # Recorded Terminal Error Excerpt (when Stage 2 or Stage 1 stopped with an execution/build failure)
    strict_runs = _strict_runs(verdict, gates_dict)
    term_excerpt = (cfg.get("active_terminal_excerpt") or cfg.get("failure_excerpt") or "").strip()
    if term_excerpt and not strict_runs and not assisted.get("passed"):
        els.append(vspace(2.5))
        which_stage = "Stage 2" if assisted.get("attempted") else "Stage 1"
        els.append(Paragraph(
            f'<font name="Helvetica-Bold" size="8.6" color="#0F172A">Recorded console excerpt where {which_stage} stopped:</font>',
            S("thdr", leading=11.5, spaceAfter=1.5, keepWithNext=1),
        ))
        els.append(code_box(term_excerpt, dark=True, max_lines=12))

    # §3 Output Evidence & Verification Data
    els.append(section_num("3", "Output Plausibility Evidence and Verification Data"))

    use_s2_prov = bool(cfg.get("use_stage2_provenance"))
    if use_s2_prov:
        eff_stats = cfg.get("effective_stats") or {}
        eff_io_detail = cfg.get("effective_io_detail") or {}
        eff_cd_detail = cfg.get("effective_content_detail") or {}
    else:
        eff_stats = cfg.get("effective_stats") if "effective_stats" in cfg else (cfg.get("stats") or {})
        eff_io_detail = cfg.get("effective_io_detail") if "effective_io_detail" in cfg else (cfg.get("io_detail") or {})
        eff_cd_detail = cfg.get("effective_content_detail") if "effective_content_detail" in cfg else (cfg.get("content_detail") or {})
    io_outputs = eff_io_detail.get("outputs") or []
    io0 = io_outputs[0] if io_outputs and isinstance(io_outputs[0], dict) else {}
    io_files = io0.get("files") or []
    io_file0 = io_files[0] if io_files and isinstance(io_files[0], dict) else {}
    cd_outputs = eff_cd_detail.get("outputs") or []
    cd0 = cd_outputs[0] if cd_outputs and isinstance(cd_outputs[0], dict) else {}

    has_output_evidence = bool(eff_stats or io0.get("passed"))
    if not has_output_evidence:
        els.append(boxed(
            [Paragraph("<i>No output files were generated because execution stopped before completion.</i>", ST["body_sm"])],
            pad=6,
            left_pad=10,
        ))
    else:
        called_loci = eff_stats.get("str_loci") or eff_stats.get("loci") or []
        if len(called_loci) > 28:
            loci_str = " · ".join(called_loci[:28]) + f"  (+{len(called_loci) - 28} more in JSON record)"
        else:
            loci_str = " · ".join(called_loci) if called_loci else "—"
        fmt_val = eff_stats.get("format") or io0.get("format") or cfg.get("declared_format", "—")
        vcf_ver = io_file0.get("version")
        fmt_display = f"VCF {vcf_ver}" if (vcf_ver and str(fmt_val).upper() == "VCF") else str(fmt_val).upper()
        stage_origin = (
            "Stage 2 · with standard adjustments"
            if (use_s2_prov or (assisted.get("passed") and not strict_runs))
            else "Stage 1 · strictly as documented"
        )

        total_rows = eff_stats.get("rows", io0.get("records", 0))
        called_rec = io0.get("called_records")
        uncalled_rec = io0.get("uncalled_rows")
        malformed_rows = eff_stats.get("malformed_rows")
        if isinstance(called_rec, int) and isinstance(uncalled_rec, int):
            rec_display = f"{total_rows} total ({called_rec} called, {uncalled_rec} uncalled"
            if isinstance(malformed_rows, int):
                rec_display += f", {malformed_rows} malformed"
            rec_display += ")"
        else:
            rec_display = str(total_rows)

        io_checks = io0.get("checks") or {}
        cd_checks = cd0.get("checks") or {}
        check_labels: list[str] = []
        if io_checks.get("exists"):
            check_labels.append("file exists")
        if io_checks.get("non_empty"):
            check_labels.append("non-empty")
        for ck, ok in io_checks.items():
            if ok and ck.startswith("parses_as_"):
                check_labels.append(f"parses as {ck.removeprefix('parses_as_').upper()}")
        if io_checks.get("has_called_genotypes") or cd_checks.get("genotypes_called"):
            check_labels.append("called genotypes present")
        if cd_checks.get("given_loci_recognised"):
            check_labels.append("panel loci recognised")

        out_file = eff_stats.get("output_file") or io0.get("resolved") or cfg.get("declared_output", "—")
        ev_rows = [
            ("Verified output file", f'<font name="Courier" size="8">{esc(out_file)}</font>  ({esc(stage_origin)})'),
            ("Format and records",   f"{esc(fmt_display)}  ·  {esc(rec_display)} record(s)"),
            ("Distinct STR loci",    str(eff_stats.get("distinct_str_loci", len(called_loci)))),
        ]
        regions_given = eff_stats.get("regions_given")
        regions_hit = eff_stats.get("regions_hit")
        if isinstance(regions_given, int) and regions_given > 0 and isinstance(regions_hit, int):
            ev_rows[2] = (
                "Distinct STR loci",
                f"{eff_stats.get('distinct_str_loci', len(called_loci))} in output ({regions_hit}/{regions_given} target panel regions hit)",
            )
        if check_labels:
            ev_rows.append(("Structural checks", esc(" · ".join(check_labels))))
        if called_loci:
            loci_spans = [
                f'<font name="Courier" size="7.8">{esc(loc)}</font>'
                for loc in called_loci[:28]
            ]
            loci_markup = "  ·  ".join(loci_spans)
            if len(called_loci) > 28:
                loci_markup += esc(f"  (+{len(called_loci) - 28} more in JSON record)")
            ev_rows.append(("Detected STR loci", loci_markup))

        evt = Table(
            [[Paragraph(k, ST["meta_label"]), Paragraph(v, ST["body_sm"])] for k, v in ev_rows],
            colWidths=[38 * mm, CW - 38 * mm],
        )
        evt.setStyle(TableStyle([
            ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ("VALIGN",         (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [WHITE, GRAY_LIGHT]),
            ("LINEBELOW",      (0, 0), (-1, -2), 0.35, BORDER),
            ("BOX",            (0, 0), (-1, -1), 0.6, BORDER),
            ("LEFTPADDING",    (0, 0), (-1, -1), 9),
            ("RIGHTPADDING",   (0, 0), (-1, -1), 9),
            ("TOPPADDING",     (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING",  (0, 0), (-1, -1), 4.5),
        ]))
        els.append(evt)

    els.append(vspace(3.0))

    # Reference Dataset Provenance (compact) — preserves registered claims.py string `d4faa91634f1`
    ds = cfg.get("dataset") or {}
    td = cfg.get("repo_test_data") or {}
    s1_ran_on_ds = bool(gates_dict.get("runs") and verdict.get("basis") != "example")
    s2_ran_on_ds = bool(
        assisted.get("attempted")
        and (assisted.get("gates") or {}).get("runs")
        and assisted.get("execution_basis") != "example"
    )
    any_ran_on_dataset = s2_ran_on_ds if use_s2_prov else (s1_ran_on_ds or s2_ran_on_ds)
    has_ds = bool(ds.get("name"))
    ran_bundled_ex = (
        (verdict.get("basis") == "example" and verdict.get("code") == "runs")
        or (assisted.get("execution_basis") == "example" and assisted.get("passed"))
    )
    if ran_bundled_ex and not has_ds:
        intro = (
            "STRhub verified execution using the repository's own bundled example data because no public "
            "single-sample BAM/FASTQ reference dataset is registered for this input modality. Output file "
            "creation was verified; standardized STRhub reference panel locus matching does not apply."
        )
    else:
        if any_ran_on_dataset and has_ds:
            ref_phrase = "STRhub ran the verification using the public reference dataset listed below."
        elif has_ds:
            ref_phrase = "STRhub selected the public reference dataset listed below, which was not processed because execution stopped earlier."
        else:
            ref_phrase = "No public reference dataset was staged because automated evaluation paused prior to container staging."

        if not td.get("known"):
            intro = ref_phrase
        elif td.get("present"):
            intro = f"Bundled example files detected in checkout ({td.get('count', 0)} file(s)), unused in this standardized run. {ref_phrase}"
        else:
            intro = (
                f"This tool ships no demo or test data of its own. {ref_phrase} "
                "Including a small test input and expected output in the repository lets "
                "independent users reproduce a run without external datasets."
            )

    if has_ds:
        src = ds.get("source", "")
        src_display = (src[:58] + "…") if len(src) > 59 else src
        panel_loci = cfg.get("panel_loci") or []
        if panel_loci:
            preview_loci = ", ".join(panel_loci[:12]) + (f", … +{len(panel_loci) - 12} more" if len(panel_loci) > 12 else "")
            loci_val = f"{len(panel_loci)} loci ({preview_loci})"
            if not any_ran_on_dataset:
                loci_val = f"{len(panel_loci)} loci in selected panel (not executed)"
        else:
            loci_val = "—"
        tech = ds.get("chemistry") or ds.get("sequencer") or ""
        ds_title = ds.get("name", cfg.get("input_type") or "—")
        if cfg.get("input_type") and ds.get("name"):
            ds_title = f"{ds['name']} ({cfg['input_type']})"
        ds_rows = [
            ("Reference dataset",   esc(ds_title)),
            ("Genome and platform", esc("  ·  ".join(x for x in (ds.get("reference") or "—", tech) if x))),
            ("Source and license",  (link(src, esc(src_display)) if src else "—") + f"  ·  {esc(ds.get('license', '—'))}"),
            ("Target panel",        esc(loci_val)),
        ]
        dst = Table(
            [[Paragraph(k, ST["meta_label"]), Paragraph(v, ST["body_sm"])] for k, v in ds_rows],
            colWidths=[38 * mm, CW - 38 * mm],
        )
        dst.setStyle(TableStyle([
            ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ("VALIGN",         (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [WHITE, GRAY_LIGHT]),
            ("LINEBELOW",      (0, 0), (-1, -2), 0.35, BORDER),
            ("BOX",            (0, 0), (-1, -1), 0.6, BORDER),
            ("LEFTPADDING",    (0, 0), (-1, -1), 9),
            ("RIGHTPADDING",   (0, 0), (-1, -1), 9),
            ("TOPPADDING",     (0, 0), (-1, -1), 4.0),
            ("BOTTOMPADDING",  (0, 0), (-1, -1), 4.0),
        ]))
        els.append(KeepTogether([
            Paragraph(esc(intro), ST["body_sm"]),
            vspace(2.2),
            dst,
        ]))
    else:
        els.append(Paragraph(esc(intro), ST["body_sm"]))

    # §4 Repository Configuration Notes (when present)
    next_sec = 4
    cav = cfg.get("caveats") or {}
    needed = cfg.get("needed_beyond_repo") or []
    known = cfg.get("author_known_issues") or []
    if needed or cav.get("items") or known:
        els.append(section_num(str(next_sec), "Repository Configuration Notes"))
        next_sec += 1
        notes_els: list = []
        if needed:
            notes_els.append(Paragraph('<font name="Helvetica-Bold" color="#0F172A">Inputs supplied beyond checkout:</font>', ST["body_sm"]))
            for item in needed[:4]:
                notes_els.append(Paragraph(f'<font color="#94A3B8">–</font>  {fmt_inline(item)}', S("nb", fontSize=8.2, textColor=INK_BODY, leading=11.6, leftIndent=8)))
        if cav.get("items"):
            if notes_els:
                notes_els.append(vspace(1.5))
            # Preserves registered claims.py string `dc6dbb4a5df8` verbatim:
            notes_els.append(Paragraph(
                "Recorded automatically from the tool's public files when this run was "
                "configured. Not verified by execution, and not part of the gates "
                "above. Useful for what to check by hand.",
                ST["muted_sm"],
            ))
            for item in cav["items"][:4]:
                notes_els.append(Paragraph(f'<font color="#94A3B8">–</font>  {fmt_inline(item)}', S("cv", fontSize=8.2, textColor=INK_BODY, leading=11.6, leftIndent=8)))
        if known:
            if notes_els:
                notes_els.append(vspace(1.5))
            k0 = known[0]
            raw_k = re.sub(r"\s+", " ", str(k0.get("text") or "")).strip()
            short_k = (raw_k[:220] + "…") if len(raw_k) > 221 else raw_k
            raw_heading = str(k0.get("heading") or "").strip()
            cite_subject = (
                "README"
                if not raw_heading or re.fullmatch(r"(?:known\s+)?limitations?", raw_heading, re.I)
                else raw_heading
            )
            line_ref = k0.get("line")
            cite_loc = f"{esc(cite_subject)}, line {esc(str(line_ref))}" if line_ref else esc(cite_subject)
            notes_els.append(Paragraph(
                f'<font name="Helvetica-Bold" color="#0F172A">Author-noted limitation ({cite_loc}):</font> '
                f'{fmt_inline(short_k)}',
                ST["body_sm"],
            ))
        els.append(boxed(notes_els, bg=GRAY_LIGHT, border_color=BORDER, pad=7.0, left_pad=11))

    # §5 Dedicated Scope, Methodological Limitations, and Full Web Report Access
    cert = cfg.get("certificate") or {}
    lim_items = cert.get("limitations") or limitations_for(
        cfg.get("dataset"),
        input_type=cfg.get("input_type"),
        executed=any_ran_on_dataset,
    )
    scope_not_emph = esc(SCOPE_NOT).replace(
        "This is not an analytical validation.",
        '<font name="Helvetica-Bold" color="#0F172A">This is not an analytical validation.</font>',
        1,
    )
    scope_els: list = [
        Paragraph(
            '<font name="Helvetica-Bold" size="9" color="#0F172A">Analytical scope and non-validation notice</font>',
            S("sc_h1", leading=12.5, spaceAfter=2),
        ),
        Paragraph(
            f"{esc(SCOPE_STATEMENT)} {scope_not_emph}",
            S("sc_b1", fontSize=8.5, textColor=INK_BODY, leading=12.2),
        ),
        HR(BORDER, thickness=0.4, spaceB=4.5, spaceA=4.5),
        Paragraph(
            '<font name="Helvetica-Bold" size="9" color="#0F172A">Methodological limitations and evaluated boundaries</font>',
            S("sc_h2", leading=12.5, spaceAfter=2.5),
        ),
    ]
    for idx_l, lim in enumerate(lim_items):
        scope_els.append(Paragraph(
            f'<font color="#00909c">◆</font>  {esc(lim)}',
            S(
                f"lim_{idx_l}",
                fontSize=8.4,
                textColor=INK_BODY,
                leading=12.0,
                leftIndent=8,
                spaceAfter=1.4 if idx_l < len(lim_items) - 1 else 0,
            ),
        ))
    scope_els.extend([
        HR(BORDER, thickness=0.4, spaceB=4.5, spaceA=4.0),
        Paragraph(f"{esc(DISCLAIMER)} {esc(RECORD_NOTE)}", ST["muted_sm"]),
    ])

    web_url_end, web_note_end = _web_report_info(cfg)
    ci_clause = (
        f' and the raw CI workflow execution logs at {link(cfg["ci_run"], "GitHub Actions")}'
        if cfg.get("ci_run")
        else ""
    )
    web_box_els = [
        Paragraph(
            '<font name="Helvetica-Bold" size="8.8" color="#0F172A">Complete interactive web report, full terminal transcripts, and container recipes</font>',
            S("wb_h", leading=12.2, spaceAfter=1.8),
        ),
        Paragraph(
            f"This PDF is a compact summary. Inspect the full interactive report, complete build and runtime "
            f"terminal transcripts, generated Dockerfiles, and downloadable JSON evidence online at "
            f'{link(web_url_end, esc(web_url_end))} ({esc(web_note_end.lower())}){ci_clause}.',
            S("wb_b", fontSize=8.4, textColor=INK_BODY, leading=12.0),
        ),
    ]

    els.append(KeepTogether([
        section_num(str(next_sec), "Scope, Methodological Limitations, and Non-Validation Statement"),
        boxed(scope_els, bg=WHITE, border_color=NEUTRAL_BORDER, pad=8.5, left_pad=11),
        vspace(2.8),
        boxed(web_box_els, bg=TEAL_LIGHT, border_color=TEAL_MID, pad=7.5, left_pad=11),
    ]))
    return els


# ── Optional Appendix (kept exported for standalone callers) ──────────────────
def build_appendix(cfg):
    loci_data = cfg.get("loci_with_depth", [])
    if not loci_data:
        return []

    PER_PAGE = 40
    total_loci = len(loci_data)
    MAX = max((d for _, d in loci_data), default=1) or 1

    col_gap = 6 * mm
    col_w   = (CW - col_gap) / 2
    locus_w = 26 * mm
    depth_w = 14 * mm
    bar_w   = col_w - locus_w - depth_w - 4 * mm

    def _loci_table(subset):
        header = [
            Paragraph("LOCUS", ST["tbl_header"]),
            Paragraph("", ST["tbl_header"]),
            Paragraph("READS", S("hdr_r", parent=ST["tbl_header"], alignment=TA_RIGHT)),
        ]
        tdata = [header]
        for locus, depth in subset:
            pct = max(0.0, min(1.0, depth / MAX)) if MAX > 0 else 0.0
            d = Drawing(bar_w, 8)
            d.add(Rect(0, 1.5, bar_w, 5, rx=2.5, ry=2.5, fillColor=colors.HexColor("#e2e8f0"), strokeColor=None))
            if depth > 0:
                fill_w = max(3.0, bar_w * pct)
                d.add(Rect(0, 1.5, fill_w, 5, rx=2.5, ry=2.5, fillColor=colors.HexColor(SUCCESS_HEX), strokeColor=None))
            dep_style = (
                S("ds_r", fontName="Helvetica", fontSize=8, textColor=INK, alignment=TA_RIGHT, leading=10)
                if depth > 0
                else S("ze_r", fontName="Helvetica", fontSize=8, textColor=RED_SOFT, alignment=TA_RIGHT, leading=10)
            )
            dep_str = f"{depth:,}" if depth > 0 else "0"
            tdata.append([
                Paragraph(esc(locus), S("ln", fontName="Helvetica-Bold", fontSize=8, textColor=INK, leading=10)),
                d,
                Paragraph(dep_str, dep_style),
            ])
        tbl = Table(tdata, colWidths=[locus_w, bar_w, depth_w])
        tbl.setStyle(TableStyle([
            ("VALIGN",         (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING",    (0, 0), (-1, -1), 2),
            ("RIGHTPADDING",   (0, 0), (-1, -1), 2),
            ("TOPPADDING",     (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING",  (0, 0), (-1, -1), 3),
            ("BACKGROUND",     (0, 0), (-1, 0),  GRAY_LIGHT),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, GRAY_LIGHT]),
            ("LINEBELOW",      (0, 0), (-1, 0),  0.8, BORDER),
            ("LINEBELOW",      (0, 1), (-1, -2), 0.3, BORDER),
            ("BOX",            (0, 0), (-1, -1), 0.5, BORDER),
        ]))
        return tbl

    els = []
    pages = [loci_data[i:i + PER_PAGE] for i in range(0, len(loci_data), PER_PAGE)]
    for page_idx, page_loci in enumerate(pages):
        if page_idx > 0:
            els.append(PageBreak())
        els.append(build_header_inner(cfg))
        els.append(HR(TEAL, thickness=1.1, spaceB=3, spaceA=6))
        els.append(Paragraph(f"Appendix: Read Depth per Locus ({total_loci} loci)", ST["appendix_title"]))
        half = (len(page_loci) + 1) // 2
        left_tbl = _loci_table(page_loci[:half])
        right_tbl = _loci_table(page_loci[half:]) if page_loci[half:] else Spacer(col_w, 1)
        outer = Table([[left_tbl, right_tbl]], colWidths=[col_w, col_w], hAlign="LEFT")
        outer.setStyle(TableStyle([
            ("VALIGN",       (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING",  (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (0, -1),  col_gap),
            ("RIGHTPADDING", (1, 0), (1, -1),  0),
        ]))
        els.append(outer)
    return els


# ── Config & Log Loader ───────────────────────────────────────────────────────
_CHAIN_OPS = {"&&", "||", "|", ";"}
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _format_cmd(raw_cmd: str) -> list[str]:
    """Lay the command out one flag per line, with its value beside it."""
    parts = raw_cmd.split()
    if not parts:
        return ["# (none recorded)"]

    groups: list[list[str]] = [[parts[0]]]
    for tok in parts[1:]:
        current = groups[-1]
        if not current:
            current.append(tok)
        elif tok in _CHAIN_OPS:
            current.append(tok)
            groups.append([])
        elif tok.startswith("-"):
            groups.append([tok])
        elif current[0].startswith("-") and len(current) >= 2:
            groups.append([tok])
        else:
            current.append(tok)
    groups = [g for g in groups if g]

    lines = []
    for i, group in enumerate(groups):
        text = " ".join(group)
        text = f"$ {text}" if i == 0 else f"    {text}"
        if i != len(groups) - 1 and group[-1] not in _CHAIN_OPS:
            text += " \\"
        lines.append(text)
    return lines


def _read_optional_file(fname: str, search_dirs: list[pathlib.Path], tail_chars: int = 32000) -> str:
    if not fname:
        return ""
    for d in search_dirs:
        p = d / fname
        if p.is_file():
            try:
                return p.read_text(errors="replace")[-tail_chars:]
            except Exception:
                return ""
    return ""


def _clean_terminal_excerpt(raw_terminal: str, invoked_cmd: str = "", max_lines: int = 12) -> str:
    """Strip host `timeout ... docker run/build` wrappers and BuildKit Dockerfile echo blocks."""
    if not raw_terminal:
        return ""
    raw_lines = _ANSI_RE.sub("", raw_terminal).splitlines()
    cleaned_lines: list[str] = []
    in_dockerfile_echo = False
    dockerfile_rulers = 0
    for raw_ln in raw_lines:
        ln = raw_ln.rstrip()
        stripped = ln.strip()
        if not stripped:
            continue
        if re.match(r"^\$\s*(?:timeout\b.*?\bdocker\s+(?:run|build)\b|docker\s+(?:run|build)\b)", stripped):
            continue
        if re.match(r"^[A-Za-z0-9_.-]*Dockerfile:\d+$", stripped):
            in_dockerfile_echo = True
            dockerfile_rulers = 0
            continue
        if in_dockerfile_echo:
            if re.match(r"^-{10,}$", stripped):
                dockerfile_rulers += 1
                if dockerfile_rulers >= 2:
                    in_dockerfile_echo = False
                continue
            continue
        if re.match(r"^-{5,}$", stripped):
            continue
        cleaned_lines.append(ln)
    if not cleaned_lines:
        return ""
    tail = cleaned_lines[-max_lines:]
    if invoked_cmd and not tail[0].lstrip().startswith("$"):
        one_line_cmd = re.sub(r"\s+", " ", invoked_cmd).strip()
        tail = [f"$ {one_line_cmd}"] + tail
    return "\n".join(tail)


def load_config(
    manifest_path: str,
    datasets_path: str | None = None,
    publishable: bool | None = None,
    dispatch_id: str | None = None,
) -> dict:
    mpath = pathlib.Path(manifest_path)
    m = yaml.safe_load(mpath.read_text())

    slug = m.get("report", {}).get("slug")
    if not slug:
        slug = re.sub(r"[^a-z0-9]+", "-", m["tool"]["name"].lower()).strip("-")

    candidates = [
        pathlib.Path("reports") / f"{slug}.json",
        mpath.parent / f"{slug}.json",
        mpath.parent / "reports" / f"{slug}.json",
        pathlib.Path(__file__).resolve().parent.parent / "reports" / f"{slug}.json",
    ]
    report: dict = {}
    report_dir = pathlib.Path("reports")
    for rp in candidates:
        if rp.exists():
            report = json.loads(rp.read_text())
            report_dir = rp.parent
            break

    from execution_contract import presentation_errors
    errors = presentation_errors(report)
    if errors:
        raise ValueError("Inconsistent execution evidence: " + "; ".join(errors))

    search_dirs = [
        report_dir,
        pathlib.Path("reports"),
        mpath.parent,
        mpath.parent / "reports",
        pathlib.Path("."),
    ]

    generated = report.get("generated", "")
    gen_date = generated[:10] if generated else dt.date.today().isoformat()
    ver_time = (generated[11:19] + " UTC") if len(generated) > 19 else ""

    tool_name = display_name(m)
    tool_version = m["tool"]["version"]
    tool_display = f"{tool_name} {tool_version}"

    repo_url = (m.get("source") or {}).get("repo") or (report.get("source") or {}).get("repo", "")
    commit = (report.get("source") or {}).get("ref_resolved") or (m.get("source") or {}).get("ref", "")
    commit_url = f"{repo_url}/commit/{commit}" if repo_url and commit else repo_url

    gates_raw = report.get("gates", {})
    gates = {key: gates_raw.get(key, False) for key, _, _ in GATE_DISPLAY}
    level = report.get("level", "none")

    # Run command — unwrap internal capture wrapper (`touch /tmp/.strhub_mark ... find . -xdev`)
    recorded_run = report.get("run") or {}
    raw_cmd = (
        recorded_run.get("effective_cmd")
        or recorded_run.get("cmd")
        or m.get("run", {}).get("cmd")
        or m.get("run", {}).get("command")
        or ""
    )
    unwrapped_cmd, unwrapped_cwd = assisted_remediation.unwrap_example(str(raw_cmd))
    clean_raw_cmd = re.sub(r"\s+", " ", unwrapped_cmd).strip()
    if unwrapped_cwd and unwrapped_cwd != ".":
        clean_raw_cmd = f"cd {unwrapped_cwd} && {clean_raw_cmd}"
    env_note = f"# Environment: {(m.get('environment', {}).get('os') or ['ubuntu-22.04'])[0]}  ·  {tool_display}  ·  commit {commit[:7]}"
    cmd_lines_body = _format_cmd(clean_raw_cmd)
    cmd_lines = [env_note, ""] + cmd_lines_body

    # Dataset & Stage Provenance (dataset, output stats, and stage origin travel together)
    assisted = report.get("assisted_run") or {}
    strict_runs_cfg = _strict_runs(report.get("verdict"), gates)
    use_stage2_provenance = bool(
        (not strict_runs_cfg and assisted.get("attempted") and not assisted.get("exploration_retained_stage1"))
        or (
            strict_runs_cfg
            and not gates.get("content")
            and assisted.get("passed")
            and assisted.get("panel_fallback")
        )
    )
    stage1_example_basis = (report.get("verdict") or {}).get("basis") == "example"
    if (use_stage2_provenance and assisted.get("execution_basis") == "example") or (
        not use_stage2_provenance and stage1_example_basis
    ):
        input_type = ""
    elif use_stage2_provenance and assisted.get("dataset_used"):
        input_type = str(assisted.get("dataset_used"))
    else:
        input_type = (
            m.get("inputs", {}).get("type")
            or report.get("procedure_review", {}).get("input_type")
            or (report.get("dataset") or {}).get("type")
            or (assisted.get("dataset_used") or "")
        )
    ds_file = pathlib.Path(datasets_path) if datasets_path else pathlib.Path("datasets/index.json")
    if not ds_file.exists():
        fallback_ds = pathlib.Path(__file__).resolve().parent.parent / "datasets" / "index.json"
        if fallback_ds.exists():
            ds_file = fallback_ds
    dataset: dict = {}
    if ds_file.exists() and input_type:
        ds_index = json.loads(ds_file.read_text())
        dataset = ds_index.get("datasets", {}).get(input_type, {})
    if (
        not dataset
        and report.get("dataset")
        and not (use_stage2_provenance and assisted.get("execution_basis") == "example")
        and not (not use_stage2_provenance and stage1_example_basis)
        and (not use_stage2_provenance or not input_type or (report.get("dataset") or {}).get("type") in (None, "", input_type))
    ):
        dataset = report["dataset"]

    panel_loci: list[str] = []
    panel_rel = dataset.get("supported_loci")
    if panel_rel:
        for base_dir in (ds_file.resolve().parent.parent, pathlib.Path(__file__).resolve().parent.parent):
            cand = base_dir / panel_rel
            if cand.is_file():
                seen_pl: set[str] = set()
                for ln in cand.read_text(errors="replace").splitlines():
                    s = ln.strip()
                    if not s or s.startswith("#"):
                        continue
                    cols = s.split("\t") if "\t" in s else s.split()
                    if len(cols) >= 4 and cols[3] not in seen_pl:
                        seen_pl.add(cols[3])
                        panel_loci.append(cols[3])
                break

    # Load Stage 2 or Stage 1 build/run transcripts for constructive diagnosis & error excerpt
    logs_map = report.get("logs") or {}
    terms_map = report.get("terminals") or {}
    a_logs = assisted.get("logs") or {}
    a_terms = assisted.get("terminals") or {}

    if assisted.get("attempted"):
        build_log_text = _read_optional_file(
            a_logs.get("build") or logs_map.get("assisted-build") or a_terms.get("build") or terms_map.get("assisted-build") or "",
            search_dirs,
        )
        run_log_text = _read_optional_file(
            a_terms.get("external") or terms_map.get("assisted-external") or a_logs.get("external") or logs_map.get("assisted-external") or "",
            search_dirs,
        )
        a_inst_ok = bool((assisted.get("gates") or {}).get("installs"))
        active_term_raw = run_log_text if a_inst_ok else build_log_text
        a_vc = assisted.get("verified_commands") or {}
        invoked_for_term = ""
        if a_inst_ok and a_vc.get("run"):
            u_s2, _ = assisted_remediation.unwrap_example(str(a_vc["run"]))
            mkdirs = [f"mkdir -p {d}" for d in (a_vc.get("mkdir_dirs") or [])]
            invoked_for_term = " && ".join(mkdirs + [re.sub(r"\s+", " ", u_s2).strip()])
        elif not a_inst_ok and a_vc.get("install"):
            invoked_for_term = " && ".join(str(x) for x in a_vc["install"])
        active_terminal_excerpt = _clean_terminal_excerpt(active_term_raw, invoked_for_term, max_lines=12)
    else:
        build_log_text = _read_optional_file(
            logs_map.get("build") or terms_map.get("build") or "",
            search_dirs,
        )
        run_log_text = _read_optional_file(
            terms_map.get("external")
            or terms_map.get("example")
            or terms_map.get("own")
            or logs_map.get("external")
            or logs_map.get("example")
            or logs_map.get("own")
            or "",
            search_dirs,
        )
        s1_inst_ok = bool(gates.get("installs"))
        active_term_raw = run_log_text if s1_inst_ok else build_log_text
        active_terminal_excerpt = _clean_terminal_excerpt(
            active_term_raw,
            clean_raw_cmd if s1_inst_ok else "",
            max_lines=12,
        )

    failure_excerpt = report.get("failure_excerpt", "")
    if failure_excerpt:
        failure_excerpt = _clean_terminal_excerpt(failure_excerpt, max_lines=12)
    elif active_terminal_excerpt:
        failure_excerpt = active_terminal_excerpt

    declared_out = (m.get("outputs") or [{}])[0]
    declared_output = declared_out.get("path", "—")
    declared_format = (declared_out.get("format") or "—").upper()

    # Stage 1 stats (kept in `stats` for certificate_text compatibility)
    stats: dict = {}
    outputs = (report.get("content_detail") or {}).get("outputs") or []
    if outputs and isinstance(outputs[0], dict) and outputs[0].get("stats"):
        raw_stats = outputs[0].get("stats", {})
        stats = {
            **raw_stats,
            "output_file": outputs[0].get("resolved", declared_output),
            "format": declared_format,
        }

    # Effective output stats — strictly isolated to the stage that owns provenance (no cross-stage mixing)
    if use_stage2_provenance:
        effective_stats: dict = {}
        a_cd = assisted.get("content_detail") or {}
        a_io = assisted.get("io_detail") or {}
        a_outs = a_cd.get("outputs") or []
        a_io_outs = a_io.get("outputs") or []
        a_fmt = ((a_io_outs[0].get("format") if a_io_outs and isinstance(a_io_outs[0], dict) else "") or declared_format).upper()
        if a_outs and isinstance(a_outs[0], dict) and a_outs[0].get("stats"):
            effective_stats = {
                **a_outs[0]["stats"],
                "output_file": a_outs[0].get("resolved", declared_output),
                "format": a_fmt,
            }
        effective_io_detail = a_io
        effective_content_detail = a_cd
    else:
        effective_stats = dict(stats)
        effective_io_detail = report.get("io_detail") or {}
        effective_content_detail = report.get("content_detail") or {}

    loci_with_depth = [(l, d) for l, d in effective_stats.get("top_loci_by_depth", [])]

    _published = publishable if publishable is not None else report.get("mode") != "trial"

    cfg = {
        "slug":                          slug,
        "tool_name":                     tool_name,
        "tool_version":                  tool_version,
        "tool_display":                  tool_display,
        "gen_date":                      gen_date,
        "ver_date":                      gen_date,
        "ver_time":                      ver_time,
        "repo_url":                      repo_url,
        "commit":                        commit,
        "commit_url":                    commit_url,
        "permalink":                     f"https://strhub.app/verified/{slug}" if _published else "",
        "dispatch_id":                   (dispatch_id or "").strip(),
        "ci_run":                        report.get("ci_run", ""),
        "gates":                         gates,
        "level":                         level,
        "clean_raw_cmd":                 clean_raw_cmd,
        "cmd_lines_body":                cmd_lines_body,
        "cmd_lines":                     cmd_lines,
        "command_presentation":          command_presentation(recorded_run),
        "container_os":                  (m.get("environment", {}).get("os") or ["ubuntu-22.04"])[0],
        "input_type":                    input_type,
        "use_stage2_provenance":         use_stage2_provenance,
        "panel":                         PANEL_MAP.get(input_type, dataset.get("panel_label") or input_type or "STR"),
        "stats":                         stats,
        "effective_stats":               effective_stats,
        "io_detail":                     report.get("io_detail") or {},
        "content_detail":                report.get("content_detail") or {},
        "effective_io_detail":           effective_io_detail,
        "effective_content_detail":      effective_content_detail,
        "declared_output":               declared_output,
        "declared_format":               declared_format,
        "loci_with_depth":               loci_with_depth,
        "loci_list":                     effective_stats.get("str_loci", []),
        "panel_loci":                    panel_loci,
        "dataset":                       dataset,
        "datasets":                      report.get("datasets") or [],
        "install_detail":                report.get("install_detail") or {},
        "verdict":                       report.get("verdict") or {},
        "procedure_review":              report.get("procedure_review") or {},
        "input_contract":                report.get("input_contract") or {},
        "execution_finding_established": execution_finding_established(report),
        "step1":                         report.get("step1") or {},
        "assisted_run":                  assisted,
        "evidence":                      report.get("evidence") or [],
        "recommendations":               report.get("recommendations") or [],
        "repo_test_data":                report.get("repo_test_data") or {},
        "author_known_issues":           report.get("author_known_issues") or [],
        "is_trial":                      not _published,
        "submitted_by":                  (report.get("submission") or {}).get("by") or "",
        "diagnostics":                   report.get("diagnostics") or {},
        "caveats":                       report.get("caveats") or {},
        "needed_beyond_repo":            report.get("needed_beyond_repo") or [],
        "headline":                      headline(report)[0] if report else "",
        "certificate":                   report.get("certificate") or {},
        "log_filename":                  logs_map.get("external", ""),
        "build_log_text":                build_log_text,
        "run_log_text":                  run_log_text,
        "active_terminal_excerpt":       active_terminal_excerpt,
        "failure_excerpt":               failure_excerpt,
    }
    cfg["unified_badge"] = compute_unified_badge(cfg)
    cfg["constructive"] = build_constructive_feedback(cfg)
    return cfg


# ── Entry point ───────────────────────────────────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(
        description="Generate a STRhub Verified PDF from a completed CI run.",
    )
    ap.add_argument("--manifest", required=True, help="Path to the run's manifest.yml")
    ap.add_argument("--datasets", help="Path to datasets/index.json (auto-detected if omitted)")
    ap.add_argument("--out", help="Output PDF path (default: reports/<slug>.pdf)")
    ap.add_argument(
        "--publishable",
        choices=["true", "false"],
        default=None,
        help="whether the deploy gate will publish this result; sets the permalink and the not-published mark",
    )
    ap.add_argument(
        "--dispatch-id",
        default=None,
        help="Optional dispatch identifier passed by the verify workflow",
    )
    args = ap.parse_args()

    publishable = None if args.publishable is None else args.publishable == "true"
    cfg = load_config(args.manifest, args.datasets, publishable, dispatch_id=args.dispatch_id)

    out_path = args.out or f"reports/{cfg['slug']}.pdf"
    pathlib.Path(out_path).parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        out_path,
        pagesize=A4,
        leftMargin=ML,
        rightMargin=MR,
        topMargin=MT,
        bottomMargin=MB + 3 * mm,
        title=f"STRhub Verified — {cfg['tool_display']}",
        author="STRhub · strhub.app",
        subject="Technical Reproducibility Validation Report",
    )
    story: list = []
    story += build_cover(cfg)
    story.append(PageBreak())
    story += build_body(cfg)

    doc.build(story, canvasmaker=_make_canvas_class(cfg))
    print(f"✓ {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
