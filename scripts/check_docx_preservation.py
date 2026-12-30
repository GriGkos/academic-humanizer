#!/usr/bin/env python3
"""Conservative preservation, Fact Lock & hygiene checker for edited academic .docx files.

Verifies OMML equations (m:oMath — structural XML + text), footnote references, drawings,
tables, table numbers, bracket citations [1]..[N], two-sided Fact Lock (lost & added
years/percentages), and flags DOCX hygiene issues (invisible chars incl. U+202F/bidi/
ChatGPT U+E200..U+E204, mixed Cyrillic/Latin homoglyphs, U+2011, double spaces,
python-docx metadata, stray LaTeX commands, and GOST B&W formatting unless --no-gost).
Zero third-party dependencies.
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_common import (  # noqa: E402
    LATEX_LEAK_RE,
    M_NS,
    W_NS,
    find_homoglyphs,
    find_invisible,
    iter_docx_without_fallback,
)

COLORED_TBL_STYLE_RE = re.compile(
    r"(?:accent|color|shading|medium|dark|light(?:grid|list|shading)|gridtable[2-7]|listtable[2-7]|plaintable[1-5])",
    re.IGNORECASE,
)
NEUTRAL_FILLS = {"", "auto", "none", "ffffff"}
NEUTRAL_COLORS = {"", "auto", "none", "000000"}
NEUTRAL_THEME_COLORS = {"", "text1", "dark1"}
HEADING_STYLE_RE = re.compile(r"(?:heading|title|subtitle|заголовок)", re.IGNORECASE)


def extract_math_text(el: ET.Element) -> str:
    return "".join(t.text for t in el.iter(f"{M_NS}t") if t.text).strip()


def normalize_math_xml(el: ET.Element) -> str:
    """Canonical structural XML signature for m:oMath (ignores whitespace and Word rsid* attrs)."""
    parts: list[str] = []

    def _walk(node: ET.Element) -> None:
        tag = node.tag.split("}", 1)[-1]
        attrs = sorted(
            (k.split("}", 1)[-1], v)
            for k, v in node.attrib.items()
            if not k.split("}", 1)[-1].startswith("rsid")
        )
        attr_str = "".join(f" {k}={v!r}" for k, v in attrs)
        parts.append(f"<{tag}{attr_str}>")
        if node.text and node.text.strip():
            parts.append(node.text.strip())
        for child in node:
            _walk(child)
        parts.append(f"</{tag}>")

    _walk(el)
    return "".join(parts)


def find_colored_tables(tables: list[ET.Element]) -> list[str]:
    """Flag DOCX tables with colored/shaded cells, Accent styles, colored borders, or colored/white text."""
    issues: list[str] = []
    border_tags = {
        f"{W_NS}top", f"{W_NS}bottom", f"{W_NS}left", f"{W_NS}right",
        f"{W_NS}insideH", f"{W_NS}insideV", f"{W_NS}tl2br", f"{W_NS}tr2bl",
    }
    for idx, tbl in enumerate(tables, start=1):
        reasons: list[str] = []

        tbl_pr = tbl.find(f"{W_NS}tblPr")
        if tbl_pr is not None:
            st = tbl_pr.find(f"{W_NS}tblStyle")
            if st is not None:
                val = (st.get(f"{W_NS}val") or "").strip()
                if val and COLORED_TBL_STYLE_RE.search(val):
                    reasons.append(f"стиль '{val}'")

        fills: set[str] = set()
        for shd in tbl.iter(f"{W_NS}shd"):
            fill = (shd.get(f"{W_NS}fill") or "").strip().lower()
            theme_fill = (shd.get(f"{W_NS}themeFill") or "").strip()
            shd_val = (shd.get(f"{W_NS}val") or "").strip().lower()
            if fill and fill not in NEUTRAL_FILLS:
                fills.add(f"#{fill.upper()}")
            elif theme_fill and theme_fill.lower() not in ("background1", "light1"):
                fills.add(f"themeFill:{theme_fill}")
            elif shd_val and shd_val not in ("clear", "nil", "none"):
                fills.add(f"pattern:{shd_val}")
        if fills:
            reasons.append(f"заливка ячеек ({', '.join(sorted(fills)[:4])})")

        border_colors: set[str] = set()
        for b_container_tag in (f"{W_NS}tblBorders", f"{W_NS}tcBorders"):
            for bc in tbl.iter(b_container_tag):
                for edge in bc:
                    if edge.tag not in border_tags:
                        continue
                    edge_val = (edge.get(f"{W_NS}val") or "").strip().lower()
                    if edge_val in ("nil", "none"):
                        continue
                    col = (edge.get(f"{W_NS}color") or "").strip().lower()
                    tcol = (edge.get(f"{W_NS}themeColor") or "").strip().lower()
                    if col and col not in NEUTRAL_COLORS:
                        # Allow achromatic gray table borders (e.g. #D9D9D9, #B8B8B8, #666666) while flagging chromatic/white ones.
                        if re.fullmatch(r"[0-9a-f]{6}", col):
                            r, g, b = int(col[0:2], 16), int(col[2:4], 16), int(col[4:6], 16)
                            if (max(r, g, b) - min(r, g, b)) >= 24 or min(r, g, b) >= 245:
                                border_colors.add(f"#{col.upper()}")
                        else:
                            border_colors.add(f"#{col.upper()}")
                    elif tcol and tcol not in NEUTRAL_THEME_COLORS:
                        border_colors.add(f"theme:{tcol}")
        if border_colors:
            reasons.append(f"цветные границы ({', '.join(sorted(border_colors)[:4])})")

        font_colors: set[str] = set()
        for col_el in tbl.iter(f"{W_NS}color"):
            lbl = _is_non_black_text_color(
                col_el.get(f"{W_NS}val") or "",
                col_el.get(f"{W_NS}themeColor") or "",
            )
            if lbl:
                font_colors.add(lbl)
        if font_colors:
            reasons.append(f"цветной/белый шрифт ({', '.join(sorted(font_colors)[:4])})")

        if reasons:
            issues.append(f"таблица #{idx}: " + "; ".join(reasons))
    return issues


def _is_non_black_text_color(val: str, theme_col: str) -> str | None:
    """Return descriptive label if a text color is chromatic (e.g. blue Heading) or too light/white."""
    v = val.strip().lower()
    tc = theme_col.strip().lower()
    if v and v not in NEUTRAL_COLORS:
        if re.fullmatch(r"[0-9a-f]{6}", v):
            r, g, b = int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)
            if (max(r, g, b) - min(r, g, b)) >= 24 or min(r, g, b) >= 180:
                return f"#{v.upper()}"
        else:
            return f"#{v.upper()}"
    if tc and tc not in NEUTRAL_THEME_COLORS:
        return f"theme:{tc}"
    return None


def find_colored_headings_and_callouts(
    body: ET.Element,
    styles_tree: ET.Element | None,
) -> dict[str, list[str]]:
    """Flag blue/colored headings (direct or via Word Heading styles), colored prose text, and shaded callout boxes."""
    border_tags = {
        f"{W_NS}top", f"{W_NS}bottom", f"{W_NS}left", f"{W_NS}right", f"{W_NS}between", f"{W_NS}bar",
    }

    # Map styleId -> (display_name, style_color_label) for styles defined in word/styles.xml
    style_colors: dict[str, tuple[str, str]] = {}
    if styles_tree is not None:
        for st in styles_tree.findall(f"{W_NS}style"):
            sid = (st.get(f"{W_NS}styleId") or "").strip()
            if not sid:
                continue
            name_el = st.find(f"{W_NS}name")
            sname = (name_el.get(f"{W_NS}val") if name_el is not None else "") or sid
            rpr = st.find(f"{W_NS}rPr")
            if rpr is not None:
                col_el = rpr.find(f"{W_NS}color")
                if col_el is not None:
                    lbl = _is_non_black_text_color(
                        col_el.get(f"{W_NS}val") or "",
                        col_el.get(f"{W_NS}themeColor") or "",
                    )
                    if lbl:
                        style_colors[sid] = (sname, lbl)

    # Collect paragraphs that are NOT inside w:tbl (tables are audited separately)
    table_paras = {id(p) for tbl in body.iter(f"{W_NS}tbl") for p in tbl.iter(f"{W_NS}p")}

    colored_headings: set[str] = set()
    colored_prose_colors: set[str] = set()
    callout_boxes = 0

    for p in body.iter(f"{W_NS}p"):
        if id(p) in table_paras:
            continue

        ppr = p.find(f"{W_NS}pPr")
        p_style_id = ""
        is_heading = False
        if ppr is not None:
            ps = ppr.find(f"{W_NS}pStyle")
            if ps is not None:
                p_style_id = (ps.get(f"{W_NS}val") or "").strip()
                if HEADING_STYLE_RE.search(p_style_id):
                    is_heading = True
                elif p_style_id in style_colors and HEADING_STYLE_RE.search(style_colors[p_style_id][0]):
                    is_heading = True

            # Check paragraph-level shading or colored border (AI callout box)
            shd = ppr.find(f"{W_NS}shd")
            has_callout = False
            if shd is not None:
                fill = (shd.get(f"{W_NS}fill") or "").strip().lower()
                tfill = (shd.get(f"{W_NS}themeFill") or "").strip().lower()
                sval = (shd.get(f"{W_NS}val") or "").strip().lower()
                if (fill and fill not in NEUTRAL_FILLS) or (tfill and tfill not in ("background1", "light1")) or (sval and sval not in ("clear", "nil", "none")):
                    has_callout = True
            pbdr = ppr.find(f"{W_NS}pBdr")
            if pbdr is not None:
                for edge in pbdr:
                    if edge.tag not in border_tags:
                        continue
                    eval_ = (edge.get(f"{W_NS}val") or "").strip().lower()
                    if eval_ in ("nil", "none"):
                        continue
                    lbl = _is_non_black_text_color(
                        edge.get(f"{W_NS}color") or "",
                        edge.get(f"{W_NS}themeColor") or "",
                    )
                    if lbl:
                        has_callout = True
            if has_callout:
                callout_boxes += 1

        # Inspect direct runs (skipping w:hyperlink children so URLs in references are ignored)
        direct_runs = [child for child in p if child.tag == f"{W_NS}r"]
        text_runs = [r for r in direct_runs if "".join(t.text or "" for t in r.findall(f"{W_NS}t")).strip()]
        all_runs_explicitly_black = bool(text_runs)

        for r in text_runs:
            rpr = r.find(f"{W_NS}rPr")
            col_el = rpr.find(f"{W_NS}color") if rpr is not None else None
            if col_el is None:
                all_runs_explicitly_black = False
                continue
            val = (col_el.get(f"{W_NS}val") or "").strip().lower()
            tcol = (col_el.get(f"{W_NS}themeColor") or "").strip().lower()
            lbl = _is_non_black_text_color(val, tcol)
            if lbl:
                all_runs_explicitly_black = False
                if is_heading:
                    colored_headings.add(f"{p_style_id or 'Heading'} ({lbl})")
                else:
                    colored_prose_colors.add(lbl)
            elif val not in ("000000", "auto") and tcol not in ("text1", "dark1"):
                all_runs_explicitly_black = False

        # Inherited colored Heading style from word/styles.xml when runs weren't explicitly overridden to black
        if p_style_id in style_colors and text_runs and not all_runs_explicitly_black:
            sname, slbl = style_colors[p_style_id]
            if is_heading or HEADING_STYLE_RE.search(sname):
                colored_headings.add(f"стиль '{p_style_id}' ({slbl})")
            else:
                colored_prose_colors.add(f"стиль '{p_style_id}' ({slbl})")

    return {
        "colored_headings": sorted(colored_headings),
        "colored_prose": sorted(colored_prose_colors),
        "callout_boxes": [str(callout_boxes)] if callout_boxes else [],
    }


def extract_docx_state(path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        doc_tree = ET.fromstring(z.read("word/document.xml"))
        fn_tree = ET.fromstring(z.read("word/footnotes.xml")) if "word/footnotes.xml" in names else None
        en_tree = ET.fromstring(z.read("word/endnotes.xml")) if "word/endnotes.xml" in names else None
        styles_tree = ET.fromstring(z.read("word/styles.xml")) if "word/styles.xml" in names else None
        core_xml = z.read("docProps/core.xml").decode("utf-8", errors="replace") if "docProps/core.xml" in names else ""

    body = doc_tree.find(f"{W_NS}body")
    assert body is not None, f"Missing w:body in {path}"

    maths_nodes = [n for n in iter_docx_without_fallback(body) if n.tag == f"{M_NS}oMath"]
    for extra_tree in (fn_tree, en_tree):
        if extra_tree is not None:
            maths_nodes.extend(n for n in iter_docx_without_fallback(extra_tree) if n.tag == f"{M_NS}oMath")
    maths_txt = [extract_math_text(om) for om in maths_nodes]
    maths_xml = [normalize_math_xml(om) for om in maths_nodes]

    fn_refs = [
        ref.get(f"{W_NS}id")
        for ref in iter_docx_without_fallback(body)
        if ref.tag == f"{W_NS}footnoteReference" and ref.get(f"{W_NS}id") not in ("-1", "0", None)
    ]
    fn_defs = []
    if fn_tree is not None:
        for fn in fn_tree.findall(f"{W_NS}footnote"):
            fid = fn.get(f"{W_NS}id")
            if fid not in ("-1", "0", None):
                fn_defs.append(fid)

    en_refs = [
        ref.get(f"{W_NS}id")
        for ref in iter_docx_without_fallback(body)
        if ref.tag == f"{W_NS}endnoteReference" and ref.get(f"{W_NS}id") not in ("-1", "0", None)
    ]
    en_defs = []
    if en_tree is not None:
        for en in en_tree.findall(f"{W_NS}endnote"):
            eid = en.get(f"{W_NS}id")
            if eid not in ("-1", "0", None):
                en_defs.append(eid)

    drawings = [n for n in iter_docx_without_fallback(body) if n.tag == f"{W_NS}drawing"]
    tables = list(body.iter(f"{W_NS}tbl"))
    table_numbers: list[list[str]] = []
    for tbl in tables:
        txt = " ".join(t.text for t in tbl.iter(f"{W_NS}t") if t.text)
        table_numbers.append(re.findall(r"\d+(?:[.,]\d+)?", txt))

    def _para_text_no_nested_p(p_el: ET.Element, include_math: bool) -> str:
        parts: list[str] = []

        def _walk(node: ET.Element, is_root: bool = False) -> None:
            if not is_root and node.tag == f"{W_NS}p":
                # Nested w:p inside w:txbxContent is emitted on its own pass — avoid double counting!
                return
            if node.tag == "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent":
                choice = node.find("{http://schemas.openxmlformats.org/markup-compatibility/2006}Choice")
                if choice is not None:
                    _walk(choice)
                    return
            if node.tag in (f"{M_NS}oMath", f"{M_NS}oMathPara"):
                if include_math:
                    for t in node.iter(f"{M_NS}t"):
                        if t.text:
                            parts.append(t.text)
                else:
                    parts.append(" ")
                return
            if node.tag == f"{W_NS}t":
                if node.text:
                    parts.append(node.text)
                return
            if node.tag == f"{W_NS}tab":
                parts.append("\t")
                return
            if node.tag in (f"{W_NS}br", f"{W_NS}cr"):
                parts.append("\n")
                return
            for ch in node:
                _walk(ch)

        _walk(p_el, is_root=True)
        return "".join(parts)

    plain_paras = []
    prose_paras = []
    for p in iter_docx_without_fallback(body):
        if p.tag == f"{W_NS}p":
            t = _para_text_no_nested_p(p, include_math=True)
            if t.strip():
                plain_paras.append(t)
                prose_paras.append(_para_text_no_nested_p(p, include_math=False))
    full_text = "\n".join(plain_paras)

    cited_nums: set[int] = set()
    for grp in re.findall(r"\[(\d+(?:\s*[-–—,]\s*\d+)*)\]", full_text):
        for part in re.split(r"\s*,\s*", grp):
            m_rng = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
            if m_rng:
                a, b = int(m_rng.group(1)), int(m_rng.group(2))
                if 0 < b - a <= 50:
                    cited_nums.update(range(a, b + 1))
                elif b > a:
                    cited_nums.update((a, b))
            elif part.isdigit():
                cited_nums.add(int(part))

    years = set(re.findall(r"\b(?:19\d{2}|20\d{2})\b", full_text))
    decimals = set()
    for m in re.findall(r"(?<![A-Za-z0-9_])[-+−]?\d+[.,]\d+\b", full_text):
        norm = m.replace("−", "-")
        if "," in norm and re.fullmatch(r"[-+]?\d{1,3}(?:,\d{3})+", norm):
            continue
        decimals.add(norm.replace(",", "."))
    percents = {re.sub(r"\s+", "", m.replace(",", ".").replace("−", "-")) for m in re.findall(r"(?<![A-Za-z0-9_])[-+−]?\d+(?:[.,]\d+)?\s*%", full_text)}
    track_changes = len(list(body.iter(f"{W_NS}ins"))) + len(list(body.iter(f"{W_NS}del")))

    prose_only = "\n".join(prose_paras)
    inv_found = find_invisible(full_text)
    homoglyphs = find_homoglyphs(prose_only)

    slop_fmt = find_colored_headings_and_callouts(body, styles_tree)

    hygiene = {
        "invisible": inv_found,
        "homoglyphs": homoglyphs,
        "em_dashes": prose_only.count("\u2014"),
        "double_spaces": len(re.findall(r" {2,}", full_text)),
        "python_docx_meta": "python-docx" in core_xml.lower(),
        "track_changes": track_changes,
        "latex_leaks": LATEX_LEAK_RE.findall(full_text),
        "colored_tables": find_colored_tables(tables),
        "colored_headings": slop_fmt["colored_headings"],
        "colored_prose": slop_fmt["colored_prose"],
        "callout_boxes": int(slop_fmt["callout_boxes"][0]) if slop_fmt["callout_boxes"] else 0,
    }

    media_files = sorted(n for n in names if n.startswith("word/media/"))
    word_count = len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", full_text))

    return {
        "maths_txt": maths_txt,
        "maths_xml": maths_xml,
        "fn_refs": fn_refs,
        "fn_defs": fn_defs,
        "en_refs": en_refs,
        "en_defs": en_defs,
        "drawings_count": len(drawings),
        "media_files": media_files,
        "tables_count": len(tables),
        "table_numbers": table_numbers,
        "cited_nums": sorted(cited_nums),
        "years": years,
        "decimals": decimals,
        "percents": percents,
        "word_count": word_count,
        "hygiene": hygiene,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument(
        "--no-gost",
        action="store_true",
        help="Отключить предупреждения про цветные таблицы/заголовки/врезки (для шаблонов IEEE/ACM/Nature)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Возвращать exit 1 также при предупреждениях Fact Lock или гигиены ([WARN])",
    )
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        st_b = extract_docx_state(args.before)
        st_a = extract_docx_state(args.after)
    except Exception as exc:
        print(f"Ошибка чтения DOCX: {exc}", file=sys.stderr)
        return 2

    errors: list[str] = []
    warnings: list[str] = []

    print(f"Сравнение DOCX: {args.before.name} -> {args.after.name}")
    delta_w = st_a["word_count"] - st_b["word_count"]
    pct_w = (100.0 * delta_w / st_b["word_count"]) if st_b["word_count"] else 0.0
    print(f"  Слов: {st_b['word_count']} -> {st_a['word_count']} ({delta_w:+d}, {pct_w:+.1f}%)")

    if st_b["maths_xml"] == st_a["maths_xml"]:
        print(f"  [OK] Формулы m:oMath: сохранены все {len(st_a['maths_xml'])} шт. (текст + структура XML).")
    else:
        errors.append(f"Изменились формулы m:oMath: было {len(st_b['maths_xml'])}, стало {len(st_a['maths_xml'])}")
        src_b = st_b["maths_txt"] if st_b["maths_txt"] != st_a["maths_txt"] else st_b["maths_xml"]
        src_a = st_a["maths_txt"] if st_b["maths_txt"] != st_a["maths_txt"] else st_a["maths_xml"]
        diff = list(difflib.unified_diff(src_b, src_a, fromfile="before_math", tofile="after_math", lineterm=""))
        print("  [DIFF] Отличия в формулах m:oMath:")
        for ln in diff[:60]:
            print("   ", ln)

    if st_b["fn_refs"] == st_a["fn_refs"] and st_b["fn_defs"] == st_a["fn_defs"]:
        print(f"  [OK] Сноски: сохранены все {len(st_a['fn_refs'])} ссылок / {len(st_a['fn_defs'])} определений.")
    else:
        errors.append(f"Изменились сноски: refs {st_b['fn_refs']} -> {st_a['fn_refs']}, defs {st_b['fn_defs']} -> {st_a['fn_defs']}")

    if st_b["en_refs"] == st_a["en_refs"] and st_b["en_defs"] == st_a["en_defs"]:
        if st_a["en_refs"] or st_a["en_defs"]:
            print(f"  [OK] Концевые сноски: сохранены все {len(st_a['en_refs'])} ссылок / {len(st_a['en_defs'])} определений.")
    else:
        errors.append(f"Изменились концевые сноски: refs {st_b['en_refs']} -> {st_a['en_refs']}, defs {st_b['en_defs']} -> {st_a['en_defs']}")

    if st_b["drawings_count"] == st_a["drawings_count"]:
        print(f"  [OK] Рисунки (w:drawing): {st_a['drawings_count']} шт. (media: {len(st_a['media_files'])})")
    else:
        errors.append(f"Изменилось число рисунков: {st_b['drawings_count']} -> {st_a['drawings_count']}")

    if st_b["tables_count"] == st_a["tables_count"]:
        if st_b["table_numbers"] == st_a["table_numbers"]:
            print(f"  [OK] Таблицы: {st_a['tables_count']} шт., все числовые значения совпадают.")
        else:
            warnings.append("Число таблиц прежнее, но изменились числа внутри таблиц — проверь вручную.")
    else:
        errors.append(f"Изменилось число таблиц: {st_b['tables_count']} -> {st_a['tables_count']}")

    if st_b["cited_nums"] == st_a["cited_nums"]:
        print(f"  [OK] Библиографические ссылки [...]: {len(st_a['cited_nums'])} уникальных номеров сохранены.")
    else:
        missing = sorted(set(st_b["cited_nums"]) - set(st_a["cited_nums"]))
        added = sorted(set(st_a["cited_nums"]) - set(st_b["cited_nums"]))
        warnings.append(f"Изменился набор ссылок [...]: пропали={missing}, добавлены={added}")

    lost_years = sorted(st_b["years"] - st_a["years"])
    added_years = sorted(st_a["years"] - st_b["years"])
    lost_decs = sorted(st_b["decimals"] - st_a["decimals"])
    added_decs = sorted(st_a["decimals"] - st_b["decimals"])
    lost_pcts = sorted(st_b["percents"] - st_a["percents"])
    added_pcts = sorted(st_a["percents"] - st_b["percents"])
    if not lost_years and not lost_pcts and not added_years and not added_pcts and not lost_decs and not added_decs:
        print(f"  [OK] Fact Lock: все годы ({len(st_b['years'])}), десятичные ({len(st_b['decimals'])}) и проценты ({len(st_b['percents'])}) сохранены.")
    else:
        if lost_years:
            warnings.append(f"Fact Lock — пропали годы: {lost_years}")
        if added_years:
            warnings.append(f"Fact Lock — добавлены годы (проверь на отсебятину): {added_years}")
        if lost_decs:
            warnings.append(f"Fact Lock — пропали десятичные: {lost_decs[:10]}")
        if added_decs:
            warnings.append(f"Fact Lock — добавлены десятичные (проверь на отсебятину): {added_decs[:10]}")
        if lost_pcts:
            warnings.append(f"Fact Lock — пропали проценты: {lost_pcts}")
        if added_pcts:
            warnings.append(f"Fact Lock — добавлены проценты (проверь на отсебятину): {added_pcts}")

    hyg = st_a["hygiene"]
    if hyg["track_changes"]:
        warnings.append(f"В документе остались непринятые исправления Track Changes (w:ins/w:del): {hyg['track_changes']} шт.")
    if hyg["invisible"]:
        warnings.append(f"Найдены невидимые/спецсимволы: {hyg['invisible']}")
    if hyg["homoglyphs"]:
        warnings.append(f"Смешанные кириллица+латиница (гомоглифы!): {hyg['homoglyphs'][:10]}")
    if hyg["em_dashes"]:
        warnings.append(f"Найдены длинные тире — (U+2014): {hyg['em_dashes']} шт. (замени на запятую/двоеточие/точку или короткое тире – U+2013).")
    if hyg["double_spaces"]:
        warnings.append(f"Найдены двойные пробелы: {hyg['double_spaces']} шт.")
    if hyg["python_docx_meta"]:
        warnings.append("В docProps/core.xml остался маркер 'python-docx' — очисти метаданные.")
    if hyg["latex_leaks"]:
        warnings.append(f"Похоже на утечку LaTeX в текст DOCX: {hyg['latex_leaks'][:8]}")
    if not args.no_gost:
        if hyg["colored_tables"]:
            warnings.append(
                "Обнаружены цветные таблицы (нарушение запрета на цветные таблицы — оставь чёрно-белое оформление по ГОСТ): "
                + " | ".join(hyg["colored_tables"])
            )
        if hyg["colored_headings"]:
            warnings.append(
                "Обнаружены синие/цветные заголовки (по ГОСТ заголовки строго чёрные Times New Roman): "
                + ", ".join(hyg["colored_headings"][:6])
            )
        if hyg["colored_prose"]:
            warnings.append(
                "Обнаружен цветной шрифт в основном тексте (вне гиперссылок; по ГОСТ текст чёрный): "
                + ", ".join(hyg["colored_prose"][:6])
            )
        if hyg["callout_boxes"]:
            warnings.append(
                f"Обнаружены цветные абзацные врезки/рамки (callout-блоки): {hyg['callout_boxes']} шт. (убери «слопное» оформление, оставь строгий текст по ГОСТ)."
            )

    for w in warnings:
        print(f"  [WARN] {w}")
    for e in errors:
        print(f"  [ERR]  {e}")

    if not errors and not warnings:
        print("ИТОГ: все охраняемые элементы и Fact Lock сохранены, замечаний по гигиене нет.")
    elif not errors:
        print("ИТОГ: охраняемые элементы сохранены, но есть предупреждения (см. [WARN]).")
        if args.strict:
            return 1
    else:
        print("ИТОГ: обнаружены расхождения в охраняемых элементах (см. [ERR]).")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
