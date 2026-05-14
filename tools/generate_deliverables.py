# -*- coding: utf-8 -*-
"""Build SVG deliverables from source-data/love-map-master.tsv — run: python tools/generate_deliverables.py"""
from __future__ import annotations

import csv
import json
import re
import sys
import unicodedata
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SRC_TSV = ROOT / "source-data" / "love-map-master.tsv"
COLORS = ROOT / "design-system" / "colors.json"
DIMS = ROOT / "design-system" / "dimensions.json"
FONT_STACK = ROOT / "design-system" / "font-stack.json"
INDEX_HTML = ROOT / "deliverables" / "03-digital-zoom-hebrew-anchor" / "index.html"
OUT_POSTER = ROOT / "deliverables" / "01-poster-b1-print" / "poster-b1-master.svg"
OUT_CARD_P1 = ROOT / "deliverables" / "02-postcard-a4-landscape-print" / "postcard-a4-landscape-p1.svg"
OUT_CARD_P2 = ROOT / "deliverables" / "02-postcard-a4-landscape-print" / "postcard-a4-landscape-p2.svg"
OUT_DIGITAL_P1 = ROOT / "deliverables" / "03-digital-zoom-hebrew-anchor" / "love-map-digital-p1.svg"
OUT_DIGITAL_P2 = ROOT / "deliverables" / "03-digital-zoom-hebrew-anchor" / "love-map-digital-p2.svg"
OUT_DIGITAL_PORTRAIT = ROOT / "deliverables" / "03-digital-zoom-hebrew-anchor" / "love-map-digital-portrait.svg"
OUT_CARD_PORTRAIT = ROOT / "deliverables" / "02-postcard-a4-landscape-print" / "postcard-a4-portrait.svg"
OUT_DOCS_PORTRAIT = ROOT / "docs" / "love-map-digital-portrait.svg"


def load_json(p: Path) -> dict:
    with p.open(encoding="utf-8") as f:
        return json.load(f)


_font_stack_cache: list[str] | None = None


def _get_font_stack_families() -> list[str]:
    """Ordered Noto families from design-system/font-stack.json (same order as Google Fonts link)."""
    global _font_stack_cache
    if _font_stack_cache is None:
        _font_stack_cache = list(load_json(FONT_STACK)["googleFamilies"])
    return _font_stack_cache


def _lm_font_family_css() -> str:
    """CSS font-family value: Noto stack + system fallbacks (approx. matches loaded Google Fonts)."""
    return ", ".join(f"'{f}'" for f in _get_font_stack_families()) + (
        ", 'Segoe UI Symbol', 'Segoe UI', Arial, sans-serif"
    )


def _lm_google_fonts_href() -> str:
    fams = _get_font_stack_families()
    q = "&".join("family=" + f.replace(" ", "+") for f in fams)
    return f"https://fonts.googleapis.com/css2?{q}&display=swap"


def _lm_google_font_css_import() -> str:
    """Load the same families when an SVG is opened alone in a browser (Inkscape ignores network)."""
    return f"@import url(\"{_lm_google_fonts_href()}\");\n"


def patch_index_google_fonts() -> None:
    """Inject preconnect + stylesheet into digital index (idempotent via HTML markers)."""
    if not INDEX_HTML.is_file():
        return
    html = INDEX_HTML.read_text(encoding="utf-8")
    href = _lm_google_fonts_href()
    block = (
        '  <link rel="preconnect" href="https://fonts.googleapis.com"/>\n'
        '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin/>\n'
        f'  <link href="{href}" rel="stylesheet"/>'
    )
    start = "<!-- LM-GOOGLE-FONTS-AUTO -->"
    end = "<!-- /LM-GOOGLE-FONTS-AUTO -->"
    if start in html and end in html:
        a = html.index(start) + len(start)
        b = html.index(end)
        html = html[:a] + "\n" + block + "\n  " + html[b:]
    else:
        html = html.replace("<head>", "<head>\n" + start + "\n" + block + "\n  " + end + "\n", 1)
    INDEX_HTML.write_text(html, encoding="utf-8")


def read_lines(tsv: Path) -> list[dict]:
    with tsv.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def esc_text(s: str) -> str:
    return escape(s, {'"': '&quot;', "'": '&apos;'})


_ROW_PREFIX = re.compile(r"^שורה\s+[^│]+│\s*")


def cells_only(content: str) -> str:
    """Remove catalog row label (שורה … │); keep only love words separated by │."""
    s = _ROW_PREFIX.sub("", content.strip()).strip()
    # Drop inline glosses like "(שפת הסימנים)" — not part of the utterance.
    s = re.sub(r"\s*\([^)]*\)", "", s)
    s = re.sub(r"  +", " ", s)
    return s.strip()


def _pipe_cells(s: str) -> list[str]:
    return [c.strip() for c in s.split("│") if c.strip()]


def _aligned_column(row: dict, col: str, n_cells: int) -> list[str]:
    raw = (row.get(col) or "").strip()
    if not raw:
        return [""] * n_cells
    parts = [c.strip() for c in raw.split("│")]
    if len(parts) < n_cells:
        parts.extend([""] * (n_cells - len(parts)))
    return parts[:n_cells]


def _aligned_labels(row: dict, n_cells: int) -> list[str]:
    return _aligned_column(row, "labels_he", n_cells)


def _row_width_em_units(s: str) -> float:
    """
    Rough width of a row in em at font-size 1 (for mixed ancient/modern scripts).
    Codepoint count alone is wrong: hieroglyphs/CJK/math symbols need ~1 em each.
    """
    total = 0.0
    for ch in s:
        if ch in " \t":
            total += 0.28
            continue
        if ch == "│":
            total += 0.42
            continue
        o = ord(ch)
        cat = unicodedata.category(ch)
        if cat[0] == "M":  # combining marks — stack on previous, little advance
            total += 0.22
            continue
        # Emoji / pictographs (approximate ~1 em in UI fonts)
        if (0x1F000 <= o <= 0x1FAFF) or (0x2600 <= o <= 0x27BF) or cat == "So":
            total += 1.0
            continue
        eaw = unicodedata.east_asian_width(ch)
        if eaw in ("W", "F"):
            total += 1.05
            continue
        if eaw == "A":
            total += 0.88
            continue
        # Large symbols / pictographic blocks (often ~1 em in Noto)
        if (
            (0x13000 <= o <= 0x1342F)  # Egyptian Hieroglyphs
            or (0x14400 <= o <= 0x1467F)  # Anatolian Hieroglyphs
            or (0x12000 <= o <= 0x123FF)  # Cuneiform
            or (0x12400 <= o <= 0x1247F)  # Cuneiform Numbers
            or (0x10900 <= o <= 0x1091F)  # Phoenician
            or (0x10800 <= o <= 0x1083F)  # Cypriot Syllabary
            or (0x10300 <= o <= 0x1037F)  # Old Italic / Gothic / Old Permic
            or (0x10600 <= o <= 0x1077F)  # Linear A
            or (0x10860 <= o <= 0x1087F)  # Palmyrene
            or (0x10880 <= o <= 0x108AF)  # Nabataean
            or (0x108E0 <= o <= 0x108FF)  # Hatran
            or (0x10920 <= o <= 0x1093F)  # Lydian
            or (0x10980 <= o <= 0x1099F)  # Meroitic Hieroglyphs
            or (0x10A00 <= o <= 0x10A5F)  # Kharosthi
            or (0x10A60 <= o <= 0x10A7F)  # Old South Arabian
            or (0x10AC0 <= o <= 0x10AFF)  # Manichaean
            or (0x10B00 <= o <= 0x10B3F)  # Avestan
            or (0x10B40 <= o <= 0x10B5F)  # Inscriptional Parthian
            or (0x10B60 <= o <= 0x10B7F)  # Inscriptional Pahlavi
            or (0x10C00 <= o <= 0x10C48)  # Old Turkic
            or (0x10FE0 <= o <= 0x10FFF)  # Elymaic
            or (0x11000 <= o <= 0x1107F)  # Brahmi
            or (0x15500 <= o <= 0x159FF)  # Mayan Hieroglyphs
            or (0x10400 <= o <= 0x1044F)  # Deseret
        ):
            total += 1.05
            continue
        if 0x13A0 <= o <= 0x13FF:  # Cherokee
            total += 0.92
            continue
        if 0x1D400 <= o <= 0x1D7FF:  # mathematical alphanumeric symbols
            total += 0.72
            continue
        if cat[0] in ("L", "N"):
            if o <= 0x024F or (0x0400 <= o <= 0x052F):  # Latin / Cyrillic ext
                total += 0.52
            elif 0x0590 <= o <= 0x06FF:  # Hebrew / Arabic / Syriac
                total += 0.55
            elif 0x10A0 <= o <= 0x10FF:  # Georgian
                total += 0.55
            else:
                total += 0.62
            continue
        if cat[0] == "P":
            total += 0.38
            continue
        if 0x2000 <= o <= 0x206F:  # general punctuation
            total += 0.35
            continue
        total += 0.88
    return max(total, 1.0)


def _emit_centered_row(
    xc: float,
    y_mid: float,
    line: str,
    fs_row: float,
    row_idx: int,
    *,
    row: dict,
) -> str:
    """
    One SVG <text> per cell + separators, wrapped in <g class="lm-row"> so the
    digital viewer can re-position cells with real getBBox() widths (avoids Unicode
    bidi/glyph-width estimation errors). Initial x/y are a conservative fallback for
    static viewers (Inkscape/Illustrator).
    """
    cells = _pipe_cells(line)
    block = row["block"]
    row_key = row["idx"]
    labels = _aligned_labels(row, len(cells))
    glosses = _aligned_column(row, "gloss_he", len(cells))
    inner: list[str] = []
    if len(cells) <= 1:
        inner.append(
            f'<text xml:space="preserve" x="{xc:.3f}" y="{y_mid:.3f}" class="row" '
            f'direction="ltr" text-anchor="middle">{esc_text(line)}</text>'
        )
    else:
        sep_u = 0.85
        units = [_row_width_em_units(c) for c in cells]
        nsep = len(cells) - 1
        total_u = sum(units) + sep_u * nsep
        half = (total_u * fs_row) / 2.0
        x = xc - half
        for i, cell in enumerate(cells):
            u = units[i]
            cx = x + (u * fs_row) / 2.0
            fid = f"{block}-{row_key}-{i}"
            gloss_i = glosses[i].strip()
            # No <title> here: browser shows it as a second tooltip; #lang-pop has the full hint.
            gloss_attr = f' data-gloss-he="{esc_text(glosses[i])}"' if gloss_i else ""
            inner.append(
                f'<text xml:space="preserve" x="{cx:.3f}" y="{y_mid:.3f}" '
                f'class="row lm-word" data-focus-id="{fid}" '
                f'data-label-he="{esc_text(labels[i])}"{gloss_attr} '
                f'direction="ltr" text-anchor="middle">{esc_text(cell)}</text>'
            )
            x += u * fs_row
            if i < nsep:
                sx = x + (sep_u * fs_row) / 2.0
                inner.append(
                    f'<text xml:space="preserve" x="{sx:.3f}" y="{y_mid:.3f}" class="row sep" '
                    f'direction="ltr" text-anchor="middle">{esc_text("│")}</text>'
                )
                x += sep_u * fs_row
    body = "\n      ".join(inner)
    return (
        f'<g class="lm-row" data-row="{row_idx}" data-block="{block}" data-idx="{row_key}" '
        f'font-size="{fs_row:.3f}">\n      '
        f"{body}\n    </g>"
    )


def _row_split_width_em(line: str) -> float:
    """Width budget for the multi-<text> row layout (cells + separators)."""
    raw = [c.strip() for c in line.split("│")]
    cells = [c for c in raw if c]
    if len(cells) <= 1:
        return _row_width_em_units(line)
    sep_u = 0.70
    units = [_row_width_em_units(c) for c in cells]
    return float(sum(units) + sep_u * (len(cells) - 1))


def _layout_love_map_block(
    upper: list[dict],
    lower: list[dict],
    screen: dict,
    mm_w: float,
    mm_h: float,
    *,
    m_top: float,
    m_side: float,
    m_bottom_reserve: float,
    layout_slack: float,
    ankh_band_units: float,
    fs_foot: float,
    fs_row_cap: float,
    fs_ankh_sym_cap: float,
    fs_ankh_sym_floor: float,
    line_height_factor: float,
    width_fill: float,
    footer: str,
    anchor_from_bottom: float,
    mode: str = "full",
    row_pitch_mult: float = 1.0,
    foot_opacity: float = 0.78,
    width_estimate_stretch: float = 1.0,
    row_vertical_fill: float = 1.52,
    micro_credit: str = "",
    micro_credit_font_mm: float = 0.5,
) -> tuple[str, float, float]:
    """
    Build inner SVG. mode: full | a4_upper | a4_lower | a4_portrait.
    """
    if mode not in ("full", "a4_upper", "a4_lower", "a4_portrait"):
        raise ValueError(f"unknown mode: {mode!r}")
    if row_pitch_mult < 1.0:
        raise ValueError("row_pitch_mult must be >= 1")
    if width_estimate_stretch < 1.0:
        raise ValueError("width_estimate_stretch must be >= 1")
    rpm = row_pitch_mult
    xc = mm_w / 2.0
    y_content_end = mm_h - m_bottom_reserve
    usable = max(1.0, y_content_end - m_top)
    n_u, n_l = len(upper), len(lower)
    if mode in ("full", "a4_portrait"):
        denom = n_u * rpm + ankh_band_units + n_l * rpm + layout_slack
    elif mode == "a4_upper":
        denom = n_u * rpm + ankh_band_units + layout_slack
    else:
        denom = n_l * rpm + layout_slack
    step = usable / denom

    fs_row = min(fs_row_cap, step / line_height_factor)
    rows_lines = [cells_only(r["content"]) for r in upper + lower]
    max_w_units = max((_row_split_width_em(ln) for ln in rows_lines), default=20.0)
    inner_w = max(1.0, mm_w - 2.0 * m_side)
    fs_from_width = (inner_w * width_fill) / max(max_w_units * width_estimate_stretch, 1.0)
    fs_row = min(fs_row, fs_from_width)

    row_pitch = step * rpm
    fs_row = min(fs_row, row_pitch / row_vertical_fill)

    fs_ankh_sym = max(fs_ankh_sym_floor, min(fs_ankh_sym_cap, fs_row * 2.15))

    ff = _lm_font_family_css()
    style_bits: list[str] = [
        f".row {{ font-family: {ff}; "
        f"fill: {screen['text']}; dominant-baseline: middle; unicode-bidi: isolate; }}"
        f".row.sep {{ opacity: 0.72; }}"
        f".bronze {{ fill: {screen['bronze']}; }}"
    ]
    if mode == "full":
        style_bits.append(
            f".foot {{ font-size: {fs_foot:.3f}; fill: {screen['text']}; opacity: {foot_opacity}; "
            f"font-family: {ff}; }}"
        )
        style_bits.append(
            f".sign-poster-hebrew {{ fill: {screen['text']}; "
            f"font-family: {ff}; }}"
        )
    if micro_credit.strip():
        style_bits.append(
            f".microcred {{ font-size: {micro_credit_font_mm:.3f}; fill: {screen['text']}; opacity: 0.38; "
            f"font-family: {ff}; }}"
        )
    parts: list[str] = []
    parts.append(f'<rect width="{mm_w}" height="{mm_h}" fill="{screen["background"]}"/>')
    parts.append(
        '<style type="text/css"><![CDATA[' + _lm_google_font_css_import() + "".join(style_bits) + "]]></style>"
    )
    parts.append(
        f'<g id="lm-meta" data-mode="{mode}" data-top="{m_top:.2f}" '
        f'data-side="{m_side:.2f}" data-bot-reserve="{m_bottom_reserve:.2f}" '
        f'data-fs="{fs_row:.3f}" '
        f'data-w="{mm_w:.2f}" data-h="{mm_h:.2f}" style="display:none"></g>'
    )
    y_cursor = m_top + layout_slack * step * 0.5
    row_idx = 0

    if mode in ("full", "a4_upper", "a4_portrait"):
        for r in upper:
            line = cells_only(r["content"])
            y_mid = y_cursor + row_pitch * 0.5
            parts.append(_emit_centered_row(xc, y_mid, line, fs_row, row_idx, row=r))
            row_idx += 1
            y_cursor += row_pitch
        ankh_y = y_cursor + (ankh_band_units * step) / 2.0
        parts.append(
            f'<text id="lm-ankh" x="{xc:.3f}" y="{ankh_y:.3f}" text-anchor="middle" class="bronze" '
            f'font-size="{fs_ankh_sym:.3f}" direction="ltr" '
            f'font-family="{ff}" '
            f'dominant-baseline="middle">&#x132F9;</text>'
        )
        y_cursor += ankh_band_units * step

    if mode == "a4_lower":
        y_cursor = m_top + layout_slack * step * 0.5
        for r in lower:
            line = cells_only(r["content"])
            y_mid = y_cursor + row_pitch * 0.5
            parts.append(_emit_centered_row(xc, y_mid, line, fs_row, row_idx, row=r))
            row_idx += 1
            y_cursor += row_pitch
    elif mode in ("full", "a4_portrait"):
        for r in lower:
            line = cells_only(r["content"])
            y_mid = y_cursor + row_pitch * 0.5
            parts.append(_emit_centered_row(xc, y_mid, line, fs_row, row_idx, row=r))
            row_idx += 1
            y_cursor += row_pitch

    if mode == "full":
        fs_sig = min(max(fs_row * 3.5, 22.0), 52.0)
        cap_fs = max(2.0, min(fs_foot * 0.72, 2.85))
        sign_y = y_cursor + row_pitch * 0.2 + fs_sig * 0.48
        cap_y = sign_y + fs_sig * 0.38
        footer_y = y_content_end - fs_foot * 1.08
        if cap_y + cap_fs * 1.1 > footer_y - fs_foot * 0.55:
            sign_y = footer_y - fs_foot * 0.5 - cap_fs * 1.05 - fs_sig * 0.35
            cap_y = sign_y + fs_sig * 0.38
        parts.append(
            f'<text id="lm-sign-poster" xml:space="preserve" x="{xc:.3f}" y="{sign_y:.3f}" '
            f'text-anchor="middle" class="sign-poster-hebrew" font-size="{fs_sig:.3f}" '
            f'direction="rtl" dominant-baseline="middle">{esc_text("וְאָהַבְתָּ")}</text>'
        )
        parts.append(
            f'<text xml:space="preserve" x="{xc:.3f}" y="{cap_y:.3f}" class="foot" '
            f'direction="rtl" text-anchor="middle" font-size="{cap_fs:.3f}" opacity="0.66">'
            f"{esc_text('שס״י — גלוס עברי למקרא (לא אימוג׳י ולא טקסט לטיני)')}</text>"
        )
        parts.append(
            f'<text xml:space="preserve" x="{xc:.3f}" y="{footer_y:.3f}" class="foot" '
            f'direction="ltr" text-anchor="middle">{esc_text(footer)}</text>'
        )
    elif mode == "a4_lower":
        if micro_credit.strip():
            mx = mm_w - m_side
            my = mm_h - anchor_from_bottom - 4.0
            parts.append(
                f'<text xml:space="preserve" x="{mx:.3f}" y="{my:.3f}" class="microcred" '
                f'direction="ltr" text-anchor="end">{esc_text(micro_credit)}</text>'
            )
    elif mode == "a4_portrait":
        if micro_credit.strip():
            mx = mm_w - m_side
            my = mm_h - anchor_from_bottom - 3.6
            parts.append(
                f'<text xml:space="preserve" x="{mx:.3f}" y="{my:.3f}" class="microcred" '
                f'direction="ltr" text-anchor="end">{esc_text(micro_credit)}</text>'
            )

    return "\n    ".join(parts), xc, fs_row


def build_svg_poster(rows: list[dict], screen: dict, mm_w: float, mm_h: float) -> str:
    upper = sorted([r for r in rows if r["block"] == "upper"], key=lambda r: r["idx"])
    lower = sorted([r for r in rows if r["block"] == "lower"], key=lambda r: r["idx"])
    footer = "יאיר שור · CC BY 4.0"
    inner, _xc, _fs = _layout_love_map_block(
        upper,
        lower,
        screen,
        mm_w,
        mm_h,
        m_top=50.0,
        m_side=42.0,
        m_bottom_reserve=58.0,
        layout_slack=0.42,
        ankh_band_units=1.38,
        fs_foot=2.0,
        fs_row_cap=8.2,
        fs_ankh_sym_cap=36.0,
        fs_ankh_sym_floor=18.0,
        line_height_factor=1.28,
        width_fill=0.9,
        footer=footer,
        anchor_from_bottom=36.0,
        mode="full",
        row_pitch_mult=1.0,
        foot_opacity=0.78,
        width_estimate_stretch=1.0,
        row_vertical_fill=1.72,
        micro_credit="",
        micro_credit_font_mm=0.5,
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{mm_w}mm" height="{mm_h}mm" viewBox="0 0 {mm_w} {mm_h}" '
        f'lang="he" direction="ltr">\n  {inner}\n</svg>\n'
    )


def build_svg_a4_page1(rows: list[dict], screen: dict, mm_w: float, mm_h: float) -> str:
    upper = sorted([r for r in rows if r["block"] == "upper"], key=lambda r: r["idx"])
    lower = sorted([r for r in rows if r["block"] == "lower"], key=lambda r: r["idx"])
    inner, _xc, _fs = _layout_love_map_block(
        upper,
        lower,
        screen,
        mm_w,
        mm_h,
        m_top=6.0,
        m_side=5.5,
        m_bottom_reserve=11.0,
        layout_slack=0.05,
        ankh_band_units=1.1,
        fs_foot=0.55,
        fs_row_cap=5.15,
        fs_ankh_sym_cap=13.5,
        fs_ankh_sym_floor=8.0,
        line_height_factor=1.78,
        width_fill=0.80,
        footer="",
        anchor_from_bottom=11.0,
        mode="a4_upper",
        row_pitch_mult=1.26,
        foot_opacity=0.78,
        width_estimate_stretch=1.22,
        row_vertical_fill=1.52,
        micro_credit="",
        micro_credit_font_mm=0.5,
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{mm_w}mm" height="{mm_h}mm" viewBox="0 0 {mm_w} {mm_h}" '
        f'lang="he" direction="ltr">\n  {inner}\n</svg>\n'
    )


def build_svg_a4_page2(
    rows: list[dict], screen: dict, mm_w: float, mm_h: float, *, micro_credit: str = ""
) -> str:
    upper = sorted([r for r in rows if r["block"] == "upper"], key=lambda r: r["idx"])
    lower = sorted([r for r in rows if r["block"] == "lower"], key=lambda r: r["idx"])
    inner, _xc, _fs = _layout_love_map_block(
        upper,
        lower,
        screen,
        mm_w,
        mm_h,
        m_top=6.0,
        m_side=5.5,
        m_bottom_reserve=14.5,
        layout_slack=0.05,
        ankh_band_units=1.1,
        fs_foot=0.45,
        fs_row_cap=5.15,
        fs_ankh_sym_cap=13.5,
        fs_ankh_sym_floor=8.0,
        line_height_factor=1.78,
        width_fill=0.80,
        footer="",
        anchor_from_bottom=12.5,
        mode="a4_lower",
        row_pitch_mult=1.26,
        foot_opacity=0.36,
        width_estimate_stretch=1.22,
        row_vertical_fill=1.52,
        micro_credit=micro_credit,
        micro_credit_font_mm=0.48,
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{mm_w}mm" height="{mm_h}mm" viewBox="0 0 {mm_w} {mm_h}" '
        f'lang="he" direction="ltr">\n  {inner}\n</svg>\n'
    )


def build_svg_a4_portrait(
    rows: list[dict], screen: dict, mm_w: float, mm_h: float, *, micro_credit: str = ""
) -> str:
    """Single A4 portrait sheet: all upper rows, ankh, all lower rows (narrow width)."""
    upper = sorted([r for r in rows if r["block"] == "upper"], key=lambda r: r["idx"])
    lower = sorted([r for r in rows if r["block"] == "lower"], key=lambda r: r["idx"])
    inner, _xc, _fs = _layout_love_map_block(
        upper,
        lower,
        screen,
        mm_w,
        mm_h,
        m_top=5.0,
        m_side=4.5,
        m_bottom_reserve=9.5,
        layout_slack=0.03,
        ankh_band_units=0.78,
        fs_foot=0.45,
        fs_row_cap=3.72,
        fs_ankh_sym_cap=10.2,
        fs_ankh_sym_floor=6.0,
        line_height_factor=1.9,
        width_fill=0.76,
        footer="",
        anchor_from_bottom=8.2,
        mode="a4_portrait",
        row_pitch_mult=1.0,
        foot_opacity=0.36,
        width_estimate_stretch=1.34,
        row_vertical_fill=1.62,
        micro_credit=micro_credit,
        micro_credit_font_mm=0.44,
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{mm_w}mm" height="{mm_h}mm" viewBox="0 0 {mm_w} {mm_h}" '
        f'lang="he" direction="ltr">\n  {inner}\n</svg>\n'
    )


def main() -> int:
    if not SRC_TSV.is_file():
        print("Missing", SRC_TSV, file=sys.stderr)
        return 1
    colors = load_json(COLORS)
    dims = load_json(DIMS)
    screen = colors["screen"]
    rows = read_lines(SRC_TSV)

    OUT_POSTER.parent.mkdir(parents=True, exist_ok=True)
    OUT_CARD_P1.parent.mkdir(parents=True, exist_ok=True)
    OUT_DIGITAL_P1.parent.mkdir(parents=True, exist_ok=True)

    pw = float(dims["poster_b1_mm"]["width"])
    ph = float(dims["poster_b1_mm"]["height"])
    poster_doc = build_svg_poster(rows, screen, pw, ph)
    OUT_POSTER.write_text(poster_doc, encoding="utf-8")

    aw = float(dims["postcard_a4_landscape_mm"]["width"])
    ah = float(dims["postcard_a4_landscape_mm"]["height"])
    apw = float(dims["postcard_a4_portrait_mm"]["width"])
    aph = float(dims["postcard_a4_portrait_mm"]["height"])
    card_p1 = build_svg_a4_page1(rows, screen, aw, ah)
    card_p2 = build_svg_a4_page2(rows, screen, aw, ah, micro_credit="CC BY · י.ש")
    OUT_CARD_P1.write_text(card_p1, encoding="utf-8")
    OUT_CARD_P2.write_text(card_p2, encoding="utf-8")
    OUT_CARD_PORTRAIT.write_text(
        build_svg_a4_portrait(rows, screen, apw, aph, micro_credit="CC BY · י.ש"),
        encoding="utf-8",
    )
    OUT_DIGITAL_P1.write_text(card_p1, encoding="utf-8")
    OUT_DIGITAL_P2.write_text(build_svg_a4_page2(rows, screen, aw, ah, micro_credit=""), encoding="utf-8")
    portrait_doc = build_svg_a4_portrait(rows, screen, apw, aph, micro_credit="")
    OUT_DIGITAL_PORTRAIT.write_text(portrait_doc, encoding="utf-8")

    if OUT_DOCS_PORTRAIT.parent.is_dir():
        OUT_DOCS_PORTRAIT.write_text(portrait_doc, encoding="utf-8")

    outs = (
        OUT_POSTER,
        OUT_CARD_P1,
        OUT_CARD_P2,
        OUT_CARD_PORTRAIT,
        OUT_DIGITAL_P1,
        OUT_DIGITAL_P2,
        OUT_DIGITAL_PORTRAIT,
        OUT_DOCS_PORTRAIT,
    )
    print("Wrote:", ", ".join(str(p.relative_to(ROOT)) for p in outs))
    patch_index_google_fonts()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
