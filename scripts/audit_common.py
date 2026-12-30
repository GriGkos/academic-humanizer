#!/usr/bin/env python3
"""Shared zero-dependency utilities for academic-humanizer RU/EN style & Fact Lock auditors.

Provides document loaders (.docx XML, .tex, .md, .txt), math-aware sentence splitting,
extended Fact Lock extraction (citations, years, decimals, percents, units, URLs,
inline code, quotes, and math/certainty qualifiers), invisible-character & homoglyph
hygiene checks, rhythm/staccato/opener metrics, and unified reporting helpers.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
MC_NS = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"

GENRES = ("article", "thesis", "report", "email", "chat")

STOP_HEADINGS = {
    "литература",
    "список литературы",
    "список источников",
    "список использованных источников",
    "список использованной литературы",
    "библиографический список",
    "references",
    "list of references",
    "references cited",
    "works cited",
    "bibliography",
    "информация об авторах",
    "information about the authors",
    "контрольные вопросы по материалам реферата",
}

# Invisible / deceptive Unicode traces (includes ZWSP/SHY/U+2011, o3/GPT-5 U+202F,
# bidi controls/isolates, Mongolian vowel separator, and ChatGPT U+E200..U+E204).
INVISIBLE_CHARS: dict[str, str] = {
    "\u200b": "ZWSP(U+200B)",
    "\u200c": "ZWNJ(U+200C)",
    "\u200d": "ZWJ(U+200D)",
    "\u200e": "LRM(U+200E)",
    "\u200f": "RLM(U+200F)",
    "\u061c": "ALM(U+061C)",
    "\u180e": "MVS(U+180E)",
    "\ufeff": "BOM(U+FEFF)",
    "\u00ad": "SHY(U+00AD)",
    "\u2060": "WJ(U+2060)",
    "\u2011": "NBHYPHEN(U+2011)",
    "\u202f": "NNBSP(U+202F)",
    "\u202a": "LRE(U+202A)",
    "\u202b": "RLE(U+202B)",
    "\u202c": "PDF(U+202C)",
    "\u202d": "LRO(U+202D)",
    "\u202e": "RLO(U+202E)",
    "\u2066": "LRI(U+2066)",
    "\u2067": "RLI(U+2067)",
    "\u2068": "FSI(U+2068)",
    "\u2069": "PDI(U+2069)",
    "\ue200": "GPT_CITE(U+E200)",
    "\ue201": "GPT_CITE(U+E201)",
    "\ue202": "GPT_CITE(U+E202)",
    "\ue203": "GPT_CITE(U+E203)",
    "\ue204": "GPT_CITE(U+E204)",
}

LATEX_LEAK_RE = re.compile(
    r"(?:\\(?:leq|geq|gg|ll|approx|cdot|alpha|beta|gamma|sigma|Delta|frac|sum|int)\b"
    r"|\$\$|\$\\[A-Za-z]+"
    r"|\$[A-Za-z][^$\n]{0,40}(?<![\s([{/:,\"])\$(?![A-Za-z0-9_{])"
    r"|\$[0-9]+(?:\^|_)[^$\n]{1,40}(?<![\s([{/:,\"])\$(?![A-Za-z0-9_{]))"
)
MIXED_SCRIPT_WORD_RE = re.compile(
    r"\b(?=[A-Za-zА-Яа-яЁё]*[А-Яа-яЁё])(?=[A-Za-zА-Яа-яЁё]*[A-Za-z])[A-Za-zА-Яа-яЁё]{2,}\b"
)
# Only genuine mixed-script technical identifiers of length >= 3 belong here.
ALLOWED_MIXED: set[str] = set()

URL_RE = re.compile(
    r"https?://(?:[^\s)>\]»\"']|\([^\s()]*\))+",
    re.I,
)
TEX_CITE_RE = re.compile(
    r"\\(?:cite|citet|citep|autocite|parencite|textcite|citealp|citealt)\*?(?:\s*\[[^\]]*\])*\s*\{([^}]+)\}"
)
INLINE_CODE_RE = re.compile(r"`([^`\n]{1,120})`")
QUOTE_RU_RE = re.compile(r"«([^«»\n]{20,400})»")
QUOTE_EN_RE = re.compile(r'"([^"\n]{20,400})"|“([^”\n]{20,400})”')

UNITS_RE = re.compile(
    r"(?<![A-Za-z0-9_])([-+−]?\d+(?:[.,]\d+)?)\s*"
    r"("
    # Compound units with slash (e.g. м/с, км/ч, m/s, km/h, кДж/кг, мг/л)
    r"(?:м|см|мм|км|кг|г|мг|л|мл|Дж|кДж|МДж|Вт|кВт|МВт|Па|кПа|МПа|моль|ммоль)/(?:с|мин|ч|сут|м|м2|м3|м²|м³|кг|г|л|мл)|"
    r"(?:m|cm|mm|km|kg|g|mg|L|mL|J|kJ|W|kW|MW|Pa|kPa|MPa|mol)/(?:s|min|h|d|m|m2|m3|m²|m³|kg|g|L|mL)|"
    # Unambiguous multi-character / symbolic units (avoid bare single letters like 'с', 'А', 'A', 'm')
    r"п\.п\.|МПа|кПа|Па|мкм|нм|мм|см|км|мг|кг|ГГц|МГц|кГц|Гц|мВ|мА|кВт|МВт|Вт|°C|"
    r"мкс|мс|нс|мин|дБ|Дж|кДж|МДж|ГБ|МБ|КБ|ТБ|мД|МД|сут|об/мин|"
    r"MPa|kPa|Pa|mm|cm|km|nm|um|μm|µm|mg|kg|GHz|MHz|kHz|Hz|mV|mA|kW|MW|mW|ms|us|μs|µs|ns|min|dB|TB|GB|MB|KB|eV|mol|px|mD|rpm"
    r")(?![A-Za-zА-Яа-яЁё/])"
)

# Mathematical, statistical, and epistemic qualifiers (count-checked in Fact Lock).
RU_QUALIFIERS: list[tuple[str, re.Pattern[str]]] = [
    ("может/могут", re.compile(r"\b(?:может|могут|могло|могли|могла|сможет|смогут)\b", re.I)),
    ("возможно", re.compile(r"\bвозможно\b", re.I)),
    ("примерно/около", re.compile(r"\b(?:примерно|приблизительно|около)\b", re.I)),
    ("не более", re.compile(r"\bне\s+более\b", re.I)),
    ("не менее", re.compile(r"\bне\s+менее\b", re.I)),
    ("менее", re.compile(r"\bменее\s+(?:чем\s+)?(?:\d|[a-zA-Zα-ωΑ-Ω])", re.I)),
    ("более", re.compile(r"\bболее\s+(?:чем\s+)?(?:\d|[a-zA-Zα-ωΑ-Ω])", re.I)),
    ("неотрицательн*", re.compile(r"\bнеотрицательн\w*", re.I)),
    ("положительн*", re.compile(r"\bположительн\w*", re.I)),
    ("строго", re.compile(r"\bстрого\b", re.I)),
    ("локально", re.compile(r"\bлокальн\w*", re.I)),
    ("глобально", re.compile(r"\bглобальн\w*", re.I)),
    ("почти наверняка/всюду", re.compile(r"\bпочти\s+(?:наверняка|всюду)\b", re.I)),
    ("по вероятности/распределению", re.compile(r"\bпо\s+(?:вероятности|распределению)\b", re.I)),
    ("достаточно мал*", re.compile(r"\bдостаточно\s+мал\w*", re.I)),
    ("в общем положении", re.compile(r"\bв\s+общем\s+положении\b", re.I)),
    ("необходимое и достаточное", re.compile(r"\bнеобходим\w*\s+и\s+достаточн\w*", re.I)),
    ("необходим*", re.compile(r"\bнеобходим\w*\s+услови\w*", re.I)),
    ("достаточн*", re.compile(r"\bдостаточн\w*\s+услови\w*", re.I)),
    ("асимптотически устойчив*", re.compile(r"\bасимптотически\s+устойчив\w*", re.I)),
    ("устойчив*", re.compile(r"(?<!асимптотически\s)\bустойчив\w*", re.I)),
    ("равномерн*", re.compile(r"\bравномерн\w*", re.I)),
    ("существует", re.compile(r"\bсуществу(?:ет|ют)\b", re.I)),
    ("для любого/всех", re.compile(r"\bдля\s+(?:любого|любой|любых|всех)\b", re.I)),
    ("в среднем квадратическом", re.compile(r"\bв\s+среднем\s+квадратическом\b", re.I)),
    ("единственн*", re.compile(r"\bединственн\w*", re.I)),
    ("только/лишь", re.compile(r"\b(?:только|лишь)\b", re.I)),
    ("впервые", re.compile(r"\bвпервые\b", re.I)),
    ("значим*", re.compile(r"\b(?:статистически\s+)?значим(?:ый|ая|ое|ые|ого|ой|ому|ым|ых|ыми|о)\b", re.I)),
    ("доказ*", re.compile(r"\bдоказ(?:ывает|ывают|ываем|ал[аи]?|ано|ательство)\b", re.I)),
]

EN_QUALIFIERS: list[tuple[str, re.Pattern[str]]] = [
    ("may/might/could", re.compile(r"\b(?:may|might|could)\b", re.I)),
    ("suggests", re.compile(r"\bsuggest(?:s|ed|ing)?\b", re.I)),
    ("consistent with", re.compile(r"\bconsistent\s+with\b", re.I)),
    ("appears to", re.compile(r"\bappear(?:s|ed)?\s+to\b", re.I)),
    ("hypothesize", re.compile(r"\bhypothesiz(?:e|es|ed)\b", re.I)),
    ("likely", re.compile(r"\blikely\b", re.I)),
    ("unlikely", re.compile(r"\bunlikely\b", re.I)),
    ("approximately/about", re.compile(r"\b(?:approximately|roughly|about)\b", re.I)),
    ("at most", re.compile(r"\b(?:at\s+most|no\s+more\s+than|not\s+more\s+than)\b", re.I)),
    ("at least", re.compile(r"\b(?:at\s+least|not\s+less\s+than|no\s+less\s+than)\b", re.I)),
    ("less than", re.compile(r"\bless\s+than\b", re.I)),
    ("greater than", re.compile(r"\bgreater\s+than\b", re.I)),
    ("fewer than", re.compile(r"\bfewer\s+than\b", re.I)),
    ("nonnegative", re.compile(r"\bnon-?negative\b", re.I)),
    ("positive", re.compile(r"\bpositive\b", re.I)),
    ("strictly", re.compile(r"\bstrictly\b", re.I)),
    ("locally", re.compile(r"\blocally\b", re.I)),
    ("globally", re.compile(r"\bglobally\b", re.I)),
    ("almost surely/everywhere", re.compile(r"\balmost\s+(?:surely|everywhere)\b", re.I)),
    ("in probability/distribution", re.compile(r"\bin\s+(?:probability|distribution)\b", re.I)),
    ("sufficiently small", re.compile(r"\bsufficiently\s+small\b", re.I)),
    ("arbitrarily small", re.compile(r"\barbitrarily\s+small\b", re.I)),
    ("generic", re.compile(r"\bgeneric(?:ally)?\b", re.I)),
    ("if and only if", re.compile(r"\bif\s+and\s+only\s+if\b|\biff\b", re.I)),
    ("necessary and sufficient", re.compile(r"\bnecessary\s+and\s+sufficient\b", re.I)),
    ("necessary condition", re.compile(r"\bnecessary\s+condition\b", re.I)),
    ("sufficient condition", re.compile(r"\bsufficient\s+condition\b", re.I)),
    ("asymptotically stable", re.compile(r"\basymptotically\s+stable\b", re.I)),
    ("stable", re.compile(r"(?<!asymptotically\s)\bstable\b", re.I)),
    ("uniformly", re.compile(r"\buniform(?:ly)?\b", re.I)),
    ("there exists", re.compile(r"\bthere\s+exist(?:s)?\b", re.I)),
    ("for all", re.compile(r"\bfor\s+all\b", re.I)),
    ("mean square / L^2", re.compile(r"\b(?:mean[\s-]+square|in\s+\$?L\^2\$?)\b", re.I)),
    ("only", re.compile(r"\bonly\b", re.I)),
    ("unique", re.compile(r"\bunique\b", re.I)),
    ("significant", re.compile(r"\bsignificant(?:ly)?\b", re.I)),
    ("prove", re.compile(r"\bprove(?:s|d|n)?\b", re.I)),
    ("guarantee", re.compile(r"\bguarantee(?:s|d)?\b", re.I)),
    ("establish", re.compile(r"\bestablish(?:es|ed)?\b", re.I)),
    ("unless", re.compile(r"\bunless\b", re.I)),
]


@dataclass
class Section:
    title: str
    paragraphs: list[str] = field(default_factory=list)


_HEADING_KEYWORDS = {
    "введение", "заключение", "выводы", "аннотация",
    "данные", "методы", "материалы и методы", "методология",
    "результаты", "обсуждение", "результаты и обсуждение",
    "эксперименты", "ограничения", "приложение", "благодарности",
    "abstract", "introduction", "conclusion", "conclusions",
    "data", "methods", "materials and methods", "methodology",
    "results", "discussion", "results and discussion",
    "experiments", "limitations", "related work", "appendix", "acknowledgments", "acknowledgements",
}


def is_section_heading(line: str) -> bool:
    s = line.strip()
    for ch in INVISIBLE_CHARS:
        if ch in s:
            s = s.replace(ch, "")
    s = s.strip()
    if not s or len(s) > 130:
        return False
    if re.match(r"^#{1,6}\s+\S", s):
        return True
    if s.endswith("."):
        return False
    low = s.lower()
    if low in _HEADING_KEYWORDS or low in STOP_HEADINGS:
        return True
    if re.match(r"^(?:(?i:глава|chapter|section)\s+\d{1,2}(?:\.\d{1,2}){0,2}[.:]?|\d{1,2}(?:\.\d{1,2}){0,2}\.?)\s+[А-ЯЁA-Z]", s):
        return True
    return False


def _clean_tex_inline(s: str) -> str:
    s = re.sub(r"\\label\s*\{[^{}]*\}", "", s)
    s = re.sub(r"\\(?:url|texttt|verb\*?)\s*\{[^{}]*\}", " ", s)
    s = re.sub(r"\\verb\*?(.)(?:(?!\1).)*\1", " ", s)
    s = re.sub(
        r"\\(?:cite|citet|citep|autocite|parencite|textcite|citealp|citealt|footcite|fullcite|"
        r"ref|eqref|pageref|autoref|cref|Cref)\*?(?:\s*\[[^\]]*\])*\s*\{[^}]*\}",
        " ",
        s,
    )
    s = re.sub(r"\\href\s*\{[^{}]*\}\s*\{([^{}]*)\}", r"\1", s)
    s = re.sub(
        r"\\(?:footnote|textbf|textit|emph)\*?(?:\[[^\]]*\])?\{([^}]*)\}",
        r"\1",
        s,
    )
    s = re.sub(r"(?<!\\)(?:\\\\)*\\%", lambda m: m.group(0)[:-2] + "%", s)
    s = re.sub(r"(?<!\\)(?:\\\\)*\\\$", lambda m: m.group(0)[:-2] + "$", s)
    s = re.sub(r"\\[,;:!]", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", s)
    s = s.replace("{", "").replace("}", "").replace("~", " ")
    return re.sub(r"\s+", " ", s).strip()


def _split_tex_paras(chunk: str) -> list[str]:
    return [cleaned for block in re.split(r"\n\s*\n", chunk) if len(cleaned := _clean_tex_inline(block)) >= 35]


_TEX_INLINE_VERB = re.compile(r"\\verb\*?(.)(?:(?!\1).)*\1")
_TEX_BEGIN_CODE_OR_COMMENT = re.compile(r"\\begin\{(verbatim\*?|lstlisting|minted|comment)\}")


def _mask_tex_span(m: re.Match[str]) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in m.group(0))


def _blank_trailing_tex_comment(segment: str) -> str:
    """Blank unescaped % comment in segment (outside \\verb) keeping exact length."""
    masked = _TEX_INLINE_VERB.sub(_mask_tex_span, segment)
    m_c = re.search(r"(?<!\\)(?:\\\\)*%", masked)
    if not m_c:
        return segment
    c_idx = m_c.end() - 1
    return segment[:c_idx] + " " * (len(segment) - c_idx)


def blank_tex_comments_and_code_envs(text: str) -> str:
    """Line-aware TeX scanner: strips % comments (incl. trailing % after \\end{comment}/\\end{verbatim}),
    ignores % inside real code envs & \\verb, skips % \\begin{verbatim}, and blanks comment envs."""
    out_lines: list[str] = []
    in_env: str | None = None
    for ln in text.splitlines(keepends=True):
        nl = "\n" if ln.endswith("\n") else ""
        body = ln[:-1] if nl else ln
        if in_env is not None:
            end_tok = f"\\end{{{in_env}}}"
            pos = body.find(end_tok)
            if pos != -1:
                after_idx = pos + len(end_tok)
                cleaned_rest = _blank_trailing_tex_comment(body[after_idx:])
                prefix = (" " * after_idx) if in_env == "comment" else body[:after_idx]
                out_lines.append(prefix + cleaned_rest + nl)
                in_env = None
            else:
                out_lines.append((" " * len(body) + nl) if in_env == "comment" else ln)
            continue

        masked = _TEX_INLINE_VERB.sub(_mask_tex_span, body)
        m_c = re.search(r"(?<!\\)(?:\\\\)*%", masked)
        c_idx = (m_c.end() - 1) if m_c else len(body)
        m_b = _TEX_BEGIN_CODE_OR_COMMENT.search(masked, 0, c_idx)
        if m_b:
            env_name = m_b.group(1)
            end_tok = f"\\end{{{env_name}}}"
            end_pos = body.find(end_tok, m_b.end())
            if end_pos != -1:
                after_idx = end_pos + len(end_tok)
                cleaned_rest = _blank_trailing_tex_comment(body[after_idx:])
                if env_name == "comment":
                    out_lines.append(body[: m_b.start()] + " " * (after_idx - m_b.start()) + cleaned_rest + nl)
                else:
                    out_lines.append(body[:after_idx] + cleaned_rest + nl)
            else:
                in_env = env_name
                if env_name == "comment":
                    out_lines.append(body[: m_b.start()] + " " * (len(body) - m_b.start()) + nl)
                else:
                    out_lines.append(ln)
            continue

        if m_c:
            out_lines.append(body[:c_idx] + " " * (len(body) - c_idx) + nl)
        else:
            out_lines.append(ln)
    return "".join(out_lines)


def strip_tex_comments_and_code(raw: str) -> str:
    """Strip code/math environments, inline verbatim/code, and unescaped % comments from TeX."""
    text = blank_tex_comments_and_code_envs(raw)
    for env in ("verbatim", "verbatim*", "lstlisting", "minted"):
        text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", " ", text, flags=re.S)
    text = _TEX_INLINE_VERB.sub(" ", text)
    m_doc = re.search(r"\\begin\{document\}(.*)\\end\{document\}", text, re.S)
    if m_doc:
        text = m_doc.group(1)
    for env in (
        "thebibliography",
        "equation", "equation*", "align", "align*", "gather", "gather*",
        "multline", "multline*", "eqnarray", "eqnarray*", "alignat", "alignat*",
        "flalign", "flalign*", "cases", "split", "tikzpicture",
        "tabular", "tabular*", "tabularx", "longtable", "table", "table*",
        "figure", "figure*", "algorithm", "algorithm*",
    ):
        text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", " ", text, flags=re.S)
    text = re.sub(r"\\(?:url|texttt)\s*\{[^{}]*\}", " ", text)
    text = re.sub(r"\\href\s*\{[^{}]*\}\s*\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\\[.*?\\\]|\$\$.*?\$\$", " [eq] ", text, flags=re.S)
    text = re.sub(r"\\\(.*?\\\)", " x ", text, flags=re.S)
    text = re.sub(r"(?<!\\)(?:\\\\)*\$[^$]+\$", " x ", text)
    return text


def strip_tex_for_prose(raw: str, default_title: str = "Main text") -> list[Section]:
    text = strip_tex_comments_and_code(raw)

    sections: list[Section] = [Section(default_title)]
    parts = re.split(r"\\(?:chapter|section|subsection|subsubsection)\*?(?:\[[^\]]*\])?\{((?:[^{}]|\{[^{}]*\})*)\}", text)
    if len(parts) > 1:
        sections = []
        if parts[0].strip():
            sections.append(Section(default_title, _split_tex_paras(parts[0])))
        for i in range(1, len(parts), 2):
            title = _clean_tex_inline(parts[i])
            if title.lower() in STOP_HEADINGS:
                break
            paras = _split_tex_paras(parts[i + 1])
            if paras:
                sections.append(Section(title, paras))
    else:
        sections[0].paragraphs = _split_tex_paras(text)
    return [s for s in sections if s.paragraphs]


def _append_piece_clean(
    parts: list[str],
    piece: str,
    need_space: bool,
    skipped_math: bool,
    no_space_after: str = "",
) -> tuple[bool, bool]:
    """Append text piece respecting pending OMML spacing without creating synthetic double spaces."""
    if not piece:
        return need_space, skipped_math
    if skipped_math and parts and parts[-1] and parts[-1][-1].isspace() and piece.startswith(" "):
        piece = piece[1:]
        skipped_math = False
    if piece:
        if (
            need_space
            and parts
            and parts[-1]
            and not parts[-1][-1].isspace()
            and (not no_space_after or parts[-1][-1] not in no_space_after)
            and not piece[0].isspace()
            and piece[0] not in ",.;:!?)]}»”"
        ):
            parts.append(" ")
        parts.append(piece)
        need_space = False
        skipped_math = False
    return need_space, skipped_math


def _extract_omml_text(omml_node: ET.Element) -> str:
    """Collect text inside a single m:oMath node into an isolated buffer, trimming only ASCII edge spaces."""
    m_parts: list[str] = []
    m_need_space = False

    def _walk_m(node: ET.Element) -> None:
        nonlocal m_need_space
        if node.tag in (f"{M_NS}sub", f"{M_NS}sup", f"{M_NS}num", f"{M_NS}den"):
            m_need_space = True
            for ch in node:
                _walk_m(ch)
            m_need_space = True
            return
        if node.tag in (f"{M_NS}t", f"{W_NS}t"):
            if node.text:
                m_need_space, _ = _append_piece_clean(m_parts, node.text, m_need_space, False)
            return
        for ch in node:
            _walk_m(ch)

    for ch in omml_node:
        _walk_m(ch)
    return "".join(m_parts).strip(" ")


def extract_docx_element_text(el: ET.Element, strip: bool = True, include_math: bool = True) -> str:
    """Extract text from a DOCX XML element, skipping mc:Fallback when mc:Choice exists,
    skipping nested w:p/w:drawing/w:pict textboxes, separating OMML spans via an isolated buffer
    without creating synthetic double spaces or gluing words, and keeping tabs/breaks."""
    parts: list[str] = []
    need_space = False
    skipped_math = False

    def _walk(node: ET.Element, is_root: bool = False) -> None:
        nonlocal need_space, skipped_math
        if not is_root and node.tag in (f"{W_NS}p", f"{W_NS}drawing", f"{W_NS}pict", f"{W_NS}txbxContent"):
            return
        if node.tag == f"{MC_NS}AlternateContent":
            choice = node.find(f"{MC_NS}Choice")
            if choice is not None:
                _walk(choice)
                return
        if node.tag == f"{M_NS}oMath":
            if include_math:
                m_txt = _extract_omml_text(node)
                if not m_txt:
                    need_space = True
                    skipped_math = True
                else:
                    _, _ = _append_piece_clean(parts, m_txt, True, False, no_space_after="([{«“")
                    need_space = True
                    skipped_math = False
            else:
                need_space = True
                skipped_math = True
            return
        if node.tag in (f"{W_NS}t", f"{M_NS}t"):
            if node.text:
                need_space, skipped_math = _append_piece_clean(parts, node.text, need_space, skipped_math)
            return
        if node.tag == f"{W_NS}tab":
            parts.append("\t")
            need_space = False
            skipped_math = False
            return
        if node.tag in (f"{W_NS}br", f"{W_NS}cr"):
            parts.append("\n")
            need_space = False
            skipped_math = False
            return
        for ch in node:
            _walk(ch)

    _walk(el, is_root=True)
    txt = "".join(parts)
    return txt.strip() if strip else txt


def iter_docx_without_fallback(root: ET.Element):
    """Iterate XML descendants skipping mc:Fallback branches inside mc:AlternateContent when mc:Choice exists."""
    yield root
    if root.tag == f"{MC_NS}AlternateContent":
        choice = root.find(f"{MC_NS}Choice")
        if choice is not None:
            yield from iter_docx_without_fallback(choice)
            return
    for ch in root:
        yield from iter_docx_without_fallback(ch)


def _strip_heading_num(s: str) -> str:
    return re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", s.strip().lower().rstrip("."))


def _iter_docx_paragraphs(container: ET.Element):
    """Yield top-level w:p elements, descending into w:sdt content controls (e.g. Zotero/Abstract)."""
    for el in container:
        if el.tag == f"{W_NS}p":
            yield el
        elif el.tag == f"{W_NS}sdt":
            sdt_content = el.find(f"{W_NS}sdtContent")
            if sdt_content is not None:
                yield from _iter_docx_paragraphs(sdt_content)


def _load_docx_style_map(styles_tree: ET.Element | None) -> dict[str, tuple[str, int | None]]:
    """Map w:styleId -> (resolved lowercase name, resolved outlineLvl 0..9 or None) via w:basedOn."""
    if styles_tree is None:
        return {}
    raw: dict[str, tuple[str, int | None, str]] = {}
    for st in styles_tree.findall(f"{W_NS}style"):
        sid = (st.get(f"{W_NS}styleId") or "").strip()
        if not sid:
            continue
        name_el = st.find(f"{W_NS}name")
        sname = ((name_el.get(f"{W_NS}val") if name_el is not None else "") or sid).strip().lower()
        ol: int | None = None
        ppr = st.find(f"{W_NS}pPr")
        if ppr is not None:
            ol_el = ppr.find(f"{W_NS}outlineLvl")
            if ol_el is not None:
                try:
                    ol = int(ol_el.get(f"{W_NS}val") or "")
                except ValueError:
                    ol = None
        bo_el = st.find(f"{W_NS}basedOn")
        bo = (bo_el.get(f"{W_NS}val") or "").strip() if bo_el is not None else ""
        raw[sid] = (sname, ol, bo)

    resolved: dict[str, tuple[str, int | None]] = {}
    for sid, (sname, ol, bo) in raw.items():
        cur_ol = ol
        seen = {sid}
        cur_bo = bo
        while cur_ol is None and cur_bo and cur_bo in raw and cur_bo not in seen:
            seen.add(cur_bo)
            _, cur_ol, cur_bo = raw[cur_bo]
        resolved[sid] = (sname, cur_ol)
    return resolved


_DOCX_EXCLUDED_HEADING_NAME_RE = re.compile(r"(?:title|subtitle|название|\btoc\d*\b|table\s*of\s*contents|оглавление)")
_DOCX_HEADING_NAME_RE = re.compile(r"(?:^heading\s*\d|^заголовок|\bподзаголовок\b)")
_CAPTION_LINE_RE = re.compile(
    r"^(?:рисунок|рис\.?|таблица|табл\.?|figure|fig\.?|table|tab\.?)"
    r"\s*(?:[A-Za-zА-Яа-яЁё]\.?\s*)?\d+(?:\.\d+)*[a-zа-яё]?"
    r"(?:\s*:|\s+[—–\-](?=\s|$)|\s*\.(?!\d)|\s*$)",
    re.I,
)
_AUTHOR_META_RE = re.compile(r"(?:@\S+\.\S+|\borcid\b|\+\d[\d\s\-()]{6,}|https?://orcid\.org)", re.I)


def _docx_para_style_info(
    p_el: ET.Element,
    style_map: dict[str, tuple[str, int | None]],
) -> tuple[str, int | None]:
    ppr = p_el.find(f"{W_NS}pPr")
    if ppr is None:
        return "", None
    pst = ppr.find(f"{W_NS}pStyle")
    sid = (pst.get(f"{W_NS}val") or "").strip() if pst is not None else ""
    sname, ol = style_map.get(sid, (sid.lower(), None))
    ol_el = ppr.find(f"{W_NS}outlineLvl")
    if ol_el is not None:
        try:
            ol = int(ol_el.get(f"{W_NS}val") or "")
        except ValueError:
            pass
    return sname, ol


def _is_toc_paragraph(p_el: ET.Element, txt: str, style_name: str = "") -> bool:
    ppr = p_el.find(f"{W_NS}pPr")
    if ppr is not None:
        pst = ppr.find(f"{W_NS}pStyle")
        if pst is not None:
            val = (pst.get(f"{W_NS}val") or "").lower()
            if val.startswith("toc") or val == "tableofcontents":
                return True
    if style_name and (style_name.startswith("toc") or "table of contents" in style_name or "оглавление" in style_name):
        return True
    if "\t" in txt and re.search(r"\t\d{1,4}$", txt.strip()):
        return True
    return False


def _is_docx_heading(txt: str, style_name: str, outline_lvl: int | None) -> bool:
    if len(txt) > 130:
        return False
    if style_name and _DOCX_EXCLUDED_HEADING_NAME_RE.search(style_name):
        return False
    # In OOXML, outlineLvl 0..8 are heading levels; 9 means body text!
    if outline_lvl is not None and 0 <= outline_lvl <= 8:
        return not txt.endswith(".")
    if style_name and _DOCX_HEADING_NAME_RE.search(style_name):
        return not txt.endswith(".")
    return is_section_heading(txt)


def _is_author_header(txt: str, style_name: str) -> bool:
    if style_name and any(k in style_name for k in ("аффилиац", "affiliation", "автор", "author", "title", "subtitle", "название")):
        return True
    if style_name.strip() == "подзаголовок":
        return True
    if _AUTHOR_META_RE.search(txt):
        return True
    return False


def extract_docx_sections(
    path: Path,
    include_all: bool = False,
    default_title: str = "Основной текст",
    min_para_len: int = 35,
) -> tuple[list[Section], str]:
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        tree = ET.fromstring(z.read("word/document.xml"))
        styles_tree = ET.fromstring(z.read("word/styles.xml")) if "word/styles.xml" in names else None
    body = tree.find(f"{W_NS}body")
    if body is None:
        return [], ""

    style_map = _load_docx_style_map(styles_tree)
    para_items: list[tuple[str, bool, str, int | None]] = []
    for el in _iter_docx_paragraphs(body):
        txt = extract_docx_element_text(el, strip=True)
        if txt:
            sname, ol = _docx_para_style_info(el, style_map)
            para_items.append((txt, _is_toc_paragraph(el, txt, sname), sname, ol))

    full_raw = "\n".join(t for t, _, _, _ in para_items)

    def _collect(skip_frontmatter: bool, respect_filters: bool) -> list[Section]:
        secs: list[Section] = []
        cur = Section(default_title)
        started = not skip_frontmatter
        for p, is_toc, sname, ol in para_items:
            if respect_filters and is_toc:
                continue
            low = p.strip().lower().rstrip(".")
            low_nonum = _strip_heading_num(low)
            if respect_filters and started and (low in STOP_HEADINGS or low_nonum in STOP_HEADINGS):
                break
            if not started:
                if _is_author_header(p, sname):
                    continue
                if (
                    low.startswith(("введение", "аннотация", "abstract", "introduction"))
                    or _is_docx_heading(p, sname, ol)
                    or len(p) > 220
                ):
                    started = True
                else:
                    continue
            if _is_docx_heading(p, sname, ol):
                if cur.paragraphs:
                    secs.append(cur)
                cur = Section(p.strip().lstrip("#").strip())
            elif _CAPTION_LINE_RE.match(low):
                continue
            elif len(p) >= min_para_len:
                cur.paragraphs.append(p)
        if cur.paragraphs:
            secs.append(cur)
        return secs

    sections = _collect(skip_frontmatter=not include_all, respect_filters=not include_all)
    if not sections and not include_all and para_items:
        # Fallback: drop frontmatter skipping so short DOCX without academic markers is audited,
        # while still honoring TOC filtering and STOP_HEADINGS.
        sections = _collect(skip_frontmatter=False, respect_filters=True)
        if not sections:
            sections = _collect(skip_frontmatter=False, respect_filters=False)
    return sections, full_raw


def _strip_markdown_fences(raw: str) -> str:
    """Remove fenced code blocks (```...``` or ~~~...~~~) so code examples are not audited as prose."""
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    for ln in raw.splitlines():
        st = ln.lstrip()
        if not fence_char:
            m = re.match(r"^(`{3,}|~{3,})", st)
            if m:
                fence_char = m.group(1)[0]
                fence_len = len(m.group(1))
                out.append("")
                continue
            out.append(ln)
        else:
            if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$", st):
                fence_char = ""
                fence_len = 0
            out.append("")
    return "\n".join(out)


def extract_plain_sections(
    path: Path,
    include_all: bool = False,
    default_title: str = "Основной текст",
    min_para_len: int = 35,
) -> tuple[list[Section], str]:
    raw = path.read_text(encoding="utf-8-sig")
    prose_raw = _strip_markdown_fences(raw) if path.suffix.lower() in (".md", ".markdown") else raw
    sections: list[Section] = []
    cur = Section(default_title)
    for block in re.split(r"\n\s*\n", prose_raw):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        first_low = lines[0].lstrip("#").strip().lower().rstrip(".")
        if not include_all and (first_low in STOP_HEADINGS or _strip_heading_num(first_low) in STOP_HEADINGS):
            break
        if is_section_heading(lines[0]):
            if cur.paragraphs:
                sections.append(cur)
            cur = Section(lines[0].lstrip("#").strip())
            body_lines = lines[1:]
        else:
            body_lines = lines
        for ln in body_lines:
            if ln.startswith("|") or _CAPTION_LINE_RE.match(ln.lower()):
                continue
            if len(ln) >= min_para_len:
                cur.paragraphs.append(ln)
    if cur.paragraphs:
        sections.append(cur)
    return sections, raw


def load_document(
    path: Path,
    include_all: bool = False,
    default_title: str = "Основной текст",
    min_para_len: int = 35,
) -> tuple[list[Section], str, str]:
    ext = path.suffix.lower()
    if ext == ".docx":
        secs, raw = extract_docx_sections(path, include_all=include_all, default_title=default_title, min_para_len=min_para_len)
        return secs, raw, "docx"
    if ext == ".tex":
        raw = path.read_text(encoding="utf-8-sig")
        return strip_tex_for_prose(raw, default_title=default_title), raw, "tex"
    secs, raw = extract_plain_sections(path, include_all=include_all, default_title=default_title, min_para_len=min_para_len)
    return secs, raw, "plain"


UNICODE_WORD_RE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?|\d+(?:[.,]\d+)?", re.UNICODE)


def split_sentences(text: str, min_words: int = 3) -> list[str]:
    t = re.sub(
        r"\b(т\.?\s*е|т\.?\s*д|т\.?\s*п|т\.?\s*к|др|см|рис|табл|гл|разд|п\.?\s*п|п\.?\s*н|гг|г|стр|с|напр|пр|"
        r"e\.g|i\.e|et al|fig|eq|ref|sec|thm|lem|prop|cor|def|cond|vs|dr|prof|mr|ms|no)\.",
        lambda m: m.group(0).replace(".", "<DOT>"),
        text,
        flags=re.I,
    )
    # Protect initials like "А. И. Петрова", "J. R. Smith", "Петров А. И. показал", and "А.И. показал".
    t = re.sub(r"\b([A-ZА-ЯЁ])\.\s+(?=[A-ZА-ЯЁ]\.)", r"\1<DOT> ", t)
    t = re.sub(r"\b([A-ZА-ЯЁ])\.\s+(?=[A-ZА-ЯЁa-zа-яё])", r"\1<DOT> ", t)
    t = re.sub(r"\b([A-ZА-ЯЁ])\.([A-ZА-ЯЁ])\.", r"\1<DOT>\2<DOT>", t)
    t = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", t)
    sents = [s.replace("<DOT>", ".").strip() for s in re.split(r'[.!?]+["»”)\]]*(?:\s+|$)', t) if s.strip()]
    return [s for s in sents if len(UNICODE_WORD_RE.findall(s)) >= min_words]


def sent_word_counts(text: str, min_words: int = 3) -> list[int]:
    return [len(UNICODE_WORD_RE.findall(s)) for s in split_sentences(text, min_words=min_words)]


def count_staccato_runs(text: str) -> int:
    """Count chains of 3+ consecutive ultra-short (1-3 word) sentences — common over-humanized tell."""
    sents = split_sentences(text, min_words=1)
    lens = [len(UNICODE_WORD_RE.findall(s)) for s in sents]
    runs = 0
    cur = 0
    for n in lens:
        if 1 <= n <= 3:
            cur += 1
            if cur == 3:
                runs += 1
        else:
            cur = 0
    return runs


def count_repeated_sent_openers(text: str) -> int:
    """Count occurrences of 3+ consecutive sentences starting with the same 3+ char word."""
    sents = split_sentences(text, min_words=3)
    openers = [re.split(r"\s+", s.strip())[0].lower().strip(",.:;\"'«»()[]") for s in sents if s.strip()]
    hits = 0
    cur = 1
    for a, b in zip(openers, openers[1:]):
        if a == b and len(a) >= 3:
            cur += 1
            if cur == 3:
                hits += 1
        else:
            cur = 1
    return hits


def count_long_sentences(text: str, threshold: int = 38) -> int:
    return sum(1 for n in sent_word_counts(text) if n > threshold)


def compute_mattr(text: str, window: int = 50) -> float:
    """Moving-Average Type-Token Ratio (length-invariant lexical diversity, 0..1)."""
    words = [w.lower() for w in UNICODE_WORD_RE.findall(text) if any(ch.isalpha() for ch in w)]
    if not words:
        return 0.0
    if len(words) <= window:
        return len(set(words)) / len(words)
    total = 0.0
    n_win = len(words) - window + 1
    for i in range(n_win):
        total += len(set(words[i : i + window])) / window
    return total / n_win


def count_forced_triads(text: str, lang: str = "ru") -> int:
    """Count 'A, B и C' / 'A, B, and C' three-item parallel enumerations (diagnostic signal)."""
    if lang == "ru":
        pat = re.compile(r"\b[а-яё]{4,},\s+[а-яё]{4,}\s+и\s+[а-яё]{4,}\b", re.I)
    else:
        pat = re.compile(r"\b[a-z]{4,},\s+[a-z]{4,},?\s+and\s+[a-z]{4,}\b", re.I)
    return len(pat.findall(text))


def count_mini_conclusions(paragraphs: list[str], lang: str = "ru") -> int:
    """Count paragraphs whose final sentence opens with a formulaic mini-conclusion cue."""
    if lang == "ru":
        cue = re.compile(r"^(?:таким образом|в итоге|в конечном сч[её]те|это (?:показывает|подтверждает|подч[её]ркивает))\b", re.I)
    else:
        cue = re.compile(r"^(?:overall|ultimately|in conclusion|this (?:shows|demonstrates|highlights|underscores))\b", re.I)
    hits = 0
    for p in paragraphs:
        sents = split_sentences(p, min_words=2)
        if len(sents) >= 2 and cue.search(sents[-1].strip()):
            hits += 1
    return hits


def extract_qualifiers(text: str, lang: str = "ru") -> dict[str, int]:
    rules = RU_QUALIFIERS if lang == "ru" else EN_QUALIFIERS
    out: dict[str, int] = {}
    for label, pat in rules:
        cnt = len(pat.findall(text))
        if cnt:
            out[label] = cnt

    def _subtract(key: str, delta: int) -> None:
        if key in out and delta > 0:
            rem = out[key] - delta
            if rem > 0:
                out[key] = rem
            else:
                del out[key]

    if lang == "ru":
        _subtract("более", len(re.findall(r"\bне\s+более\s+(?:чем\s+)?(?:\d|[a-zA-Zα-ωΑ-Ω])", text, re.I)))
        _subtract("менее", len(re.findall(r"\bне\s+менее\s+(?:чем\s+)?(?:\d|[a-zA-Zα-ωΑ-Ω])", text, re.I)))
        _subtract("только/лишь", len(re.findall(r"\bне\s+только\b", text, re.I)))
        _subtract("впервые", len(re.findall(r"\bвпервые\s+в\s+мире\b", text, re.I)))
        n_and_s = len(re.findall(r"\bнеобходим\w*\s+и\s+достаточн\w*", text, re.I))
        _subtract("достаточн*", n_and_s)
        _subtract("необходим*", n_and_s)
    else:
        _subtract("less than", len(re.findall(r"\b(?:not|no)\s+less\s+than\b", text, re.I)))
        _subtract("greater than", len(re.findall(r"\b(?:not|no)\s+greater\s+than\b", text, re.I)))
        _subtract("only", len(re.findall(r"\bnot\s+only\b", text, re.I)))
        _subtract("only", len(re.findall(r"\bif\s+and\s+only\s+if\b", text, re.I)))
        n_and_s = len(re.findall(r"\bnecessary\s+and\s+sufficient\b", text, re.I))
        _subtract("sufficient condition", n_and_s)
        _subtract("necessary condition", n_and_s)
    return out


def extract_tex_citations(raw: str) -> set[str]:
    """Extract citation keys from TeX citation macros outside comments and verbatim blocks."""
    text = blank_tex_comments_and_code_envs(raw)
    for env in ("verbatim", "verbatim*", "lstlisting", "minted"):
        text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", " ", text, flags=re.S)
    text = _TEX_INLINE_VERB.sub(" ", text)
    keys: set[str] = set()
    for m in TEX_CITE_RE.finditer(text):
        for part in m.group(1).split(","):
            key = part.strip()
            if key:
                keys.add(key)
    return keys


SIGNED_DECIMAL_RE = re.compile(r"(?<![A-Za-z0-9_])[-+−]?\d+[.,]\d+\b")
SCI_NOTATION_RE = re.compile(r"(?<![A-Za-z0-9_])[-+−]?\d+(?:[.,]\d+)?[eE][+-]?\d+\b")
SIGNED_PERCENT_RE = re.compile(r"(?<![A-Za-z0-9_])[-+−]?\d+(?:[.,]\d+)?\s*%")
SAMPLE_SIZE_RE = re.compile(r"\b[Nn]\s*=\s*\d+(?:[.,]\d{3})*(?:[.,]\d+)?\b")
CROSS_REF_RE = re.compile(
    r"\b(?:таблиц[аеуыой]?|табл\.?|рисун(?:ок|ка|ке|ком|ку)|рис\.?|формул[аеуыой]?|"
    r"раздел[аеуом]?|разд\.?|глав[аеуыой]?|теорем[аеуыой]?|лемм[аеуыой]?|"
    r"tables?|tab\.?|figures?|fig\.?|equations?|eq\.?|sections?|sec\.?|theorems?|thm\.?|lemmas?|lem\.?)"
    r"\s*\(?\s*\d+(?:\.\d+)*\s*\)?",
    re.I,
)
_SURNAME = r"[A-ZА-ЯЁÀ-ÖØ-Þ][A-Za-zА-Яа-яЁёÀ-ÖØ-öø-ÿ'\-]+"
_AUTHOR_EXPR = (
    rf"{_SURNAME}(?:\s+et\s+al\.|\s+и\s+др\.|\s*(?:&|and|и)\s+{_SURNAME})?"
)
AUTHOR_YEAR_RE = re.compile(
    rf"(?:\([^()]{{0,120}}(?:19\d{{2}}|20\d{{2}})[a-z]?[^()]{{0,40}}\)|\b{_AUTHOR_EXPR}\s+\((?:19\d{{2}}|20\d{{2}})[a-z]?\))"
)
_INNER_AUTHOR_YEAR_RE = re.compile(
    rf"({_AUTHOR_EXPR}),?\s*((?:19\d{{2}}|20\d{{2}})[a-z]?)"
)


_CROSS_REF_CANON: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^(?:таблиц|табл|tables?|tab)", re.I), "table"),
    (re.compile(r"^(?:рисун|рис|figures?|fig)", re.I), "fig"),
    (re.compile(r"^(?:формул|equations?|eq)", re.I), "eq"),
    (re.compile(r"^(?:раздел|разд|sections?|sec)", re.I), "sec"),
    (re.compile(r"^(?:глав|chapters?|ch)", re.I), "ch"),
    (re.compile(r"^(?:теорем|theorems?|thm)", re.I), "thm"),
    (re.compile(r"^(?:лемм|lemmas?|lem)", re.I), "lem"),
)
_NON_AUTHOR_WORDS = {
    "москва", "санкт-петербург", "петербург", "россия", "рф", "ссср", "сша", "европа", "китай",
    "лондон", "берлин", "париж", "токио", "пекин", "новосибирск", "казань", "екатеринбург",
    "moscow", "london", "paris", "berlin", "tokyo", "beijing", "boston", "chicago", "stanford",
    "russia", "china", "europe", "usa", "uk", "germany", "france", "japan", "india", "canada",
    "данные", "таблица", "рисунок", "версия", "издание", "отчёт", "отчет", "обзор", "глава", "раздел",
    "data", "table", "figure", "version", "release", "edition", "report", "review", "chapter", "section",
    "январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
    "spring", "summer", "autumn", "fall", "winter", "весна", "лето", "осень", "зима",
}


def _canonicalize_cross_ref(raw_ref: str) -> str:
    cleaned = re.sub(r"\s+", " ", raw_ref.strip().lower()).replace("(", "").replace(")", "").strip()
    m_num = re.search(r"(\d+(?:\.\d+)*)$", cleaned)
    if not m_num:
        return cleaned
    num = m_num.group(1)
    for pat, label in _CROSS_REF_CANON:
        if pat.match(cleaned):
            return f"{label} {num}"
    return cleaned


def _canonicalize_author_year(auth: str, yr: str) -> str | None:
    a_clean = re.sub(r"\s+", " ", auth.strip()).rstrip(",.")
    first_tok = re.split(r"[\s,]+", a_clean)[0].lower()
    if first_tok in _NON_AUTHOR_WORDS:
        return None
    return f"{a_clean.lower()}, {yr.lower()}"


def extract_facts(text: str, lang: str = "ru", raw_tex: str = "") -> dict:
    """Extended Fact Lock extractor: citations (incl. TeX keys & author-year), years, signed decimals, sci-notation, signed percents, N=, cross-refs, units, URLs, code, quotes, qualifiers."""
    citations: set[str] = set()
    for grp in re.findall(r"\[(\d+(?:\s*(?:[-–—,;]|\s+с\.\s*\d+)\s*\d*)*)\]", text):
        for part in re.split(r"\s*[,;]\s*", grp):
            part = re.sub(r"\s*(?:с|p|pp)\.\s*\d+(?:\s*[-–—]\s*\d+)?", "", part, flags=re.I).strip()
            m_rng = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
            if m_rng:
                a, b = int(m_rng.group(1)), int(m_rng.group(2))
                if 0 < b - a <= 50:
                    citations.update(str(k) for k in range(a, b + 1))
                elif b > a:
                    citations.update((str(a), str(b)))
            elif part.isdigit():
                citations.add(part)
    if raw_tex:
        citations.update(extract_tex_citations(raw_tex))

    years = set(re.findall(r"\b(?:19\d{2}|20\d{2})\b", text))
    # Avoid treating thousands separators like 1,200 as decimal 1.200 (keep 1,200 out of decimals).
    decimals = set()
    for m in SIGNED_DECIMAL_RE.findall(text):
        norm = m.replace("−", "-")
        if "," in norm and re.fullmatch(r"[-+]?\d{1,3}(?:,\d{3})+", norm):
            continue
        decimals.add(norm.replace(",", "."))
    percents = {re.sub(r"\s+", "", m.replace(",", ".").replace("−", "-")) for m in SIGNED_PERCENT_RE.findall(text)}
    sci_nums = {m.replace(",", ".").replace("−", "-").lower() for m in SCI_NOTATION_RE.findall(text)}
    sample_sizes = {re.sub(r"\s+", "", m).lower() for m in SAMPLE_SIZE_RE.findall(text)}
    cross_refs = {_canonicalize_cross_ref(m) for m in CROSS_REF_RE.findall(text)}
    author_years: set[str] = set()
    for m_ay in AUTHOR_YEAR_RE.finditer(text):
        chunk = m_ay.group(0)
        if chunk.startswith("("):
            for auth, yr in _INNER_AUTHOR_YEAR_RE.findall(chunk):
                canon = _canonicalize_author_year(auth, yr)
                if canon:
                    author_years.add(canon)
        else:
            m_nar = re.match(r"^(.*?)\s*\(((?:19\d{2}|20\d{2})[a-z]?)\)$", chunk.strip())
            if m_nar:
                canon = _canonicalize_author_year(m_nar.group(1), m_nar.group(2))
                if canon:
                    author_years.add(canon)
    units = {f"{val.replace(',', '.').replace('−', '-')} {u}" for val, u in UNITS_RE.findall(text)}
    urls = {u.rstrip(".,;:") for u in URL_RE.findall(text)}
    code = set(INLINE_CODE_RE.findall(text))
    if lang == "ru":
        quotes = {re.sub(r"\s+", " ", q.strip()) for q in QUOTE_RU_RE.findall(text) if len(q.split()) >= 5}
    else:
        quotes = {
            re.sub(r"\s+", " ", (m.group(1) or m.group(2)).strip())
            for m in QUOTE_EN_RE.finditer(text)
            if len((m.group(1) or m.group(2)).split()) >= 5
        }

    return {
        "citations": citations,
        "years": years,
        "decimals": decimals,
        "percents": percents,
        "sci_nums": sci_nums,
        "sample_sizes": sample_sizes,
        "cross_refs": cross_refs,
        "author_years": author_years,
        "units": units,
        "urls": urls,
        "code": code,
        "quotes": quotes,
        "qualifiers": extract_qualifiers(text, lang=lang),
    }


def find_invisible(raw_text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for ch, label in INVISIBLE_CHARS.items():
        cnt = raw_text.count(ch)
        if cnt > 0:
            out[label] = out.get(label, 0) + cnt
    return out


def find_homoglyphs(text: str) -> list[str]:
    bad = []
    for m in MIXED_SCRIPT_WORD_RE.finditer(text):
        w = m.group(0)
        if w in ALLOWED_MIXED:
            continue
        # Only allow Cyrillic acronyms with a single trailing lowercase Latin subscript (e.g. ВТДk).
        if re.match(r"^[А-ЯЁ]{2,}[a-z]$", w):
            continue
        bad.append(w)
    return sorted(set(bad))


def _split_sentences_preserve_punct(text: str) -> list[str]:
    """Split text on sentence boundaries while keeping exact string length and terminal .!?»”)] intact."""
    protected = re.sub(
        r"\b(т\.?\s*е|т\.?\s*д|т\.?\s*п|т\.?\s*к|др|см|рис|табл|гл|разд|п\.?\s*п|п\.?\s*н|гг|г|стр|с|напр|пр|"
        r"e\.g|i\.e|et al|fig|eq|ref|sec|thm|lem|prop|cor|def|cond|vs|dr|prof|mr|ms|no)\.",
        lambda m: m.group(0).replace(".", "\x00"),
        text,
        flags=re.I,
    )
    protected = re.sub(r"\b([A-ZА-ЯЁ])\.(\s+)(?=[A-ZА-ЯЁ]\.)", "\\1\x00\\2", protected)
    protected = re.sub(r"\b([A-ZА-ЯЁ])\.(\s+)(?=[A-ZА-ЯЁa-zа-яё])", "\\1\x00\\2", protected)
    protected = re.sub(r"\b([A-ZА-ЯЁ])\.([A-ZА-ЯЁ])\.", "\\1\x00\\2\x00", protected)
    protected = re.sub(r"(\d)\.(\d)", "\\1\x00\\2", protected)
    parts: list[str] = []
    start = 0
    for m in re.finditer(r'[.!?]+["»”)\]]*(?:\s+|$)', protected):
        seg = text[start : m.end()].strip()
        if seg:
            parts.append(seg)
        start = m.end()
    if start < len(text):
        tail = text[start:].strip()
        if tail:
            parts.append(tail)
    return parts


def make_chunks(paras: list[str], target_chars: int = 1100) -> list[str]:
    """Pack paragraphs into chunks <= target_chars; split overlong paragraphs preserving sentence punctuation."""
    expanded: list[str] = []
    for p in paras:
        if len(p) <= target_chars:
            expanded.append(p)
        else:
            sents = _split_sentences_preserve_punct(p)
            if len(sents) <= 1:
                for i in range(0, len(p), target_chars):
                    expanded.append(p[i : i + target_chars])
            else:
                buf_s, cur_s = [], 0
                for s in sents:
                    if cur_s + len(s) > target_chars and buf_s:
                        expanded.append(" ".join(buf_s))
                        buf_s, cur_s = [s], len(s)
                    else:
                        buf_s.append(s)
                        cur_s += len(s) + 1
                if buf_s:
                    expanded.append(" ".join(buf_s))

    chunks, buf, cur = [], [], 0
    for p in expanded:
        if cur + len(p) > target_chars and buf:
            chunks.append("\n".join(buf))
            buf = [p]
            cur = len(p)
        else:
            buf.append(p)
            cur += len(p)
    if buf:
        chunks.append("\n".join(buf))
    return chunks


def print_fact_lock_diff(f1: dict, f2: dict, lang: str = "ru") -> None:
    if lang == "ru":
        print("  Fact Lock (ссылки, годы, десятичные, %, экспон., N=, Табл./Рис., автор-год, ед., URL, код, цитаты, оговорки):")
        core_labels = [
            ("citations", "Ссылки [...]"),
            ("years", "Годы"),
            ("percents", "Проценты"),
            ("decimals", "Десятичные"),
        ]
        extra_labels = [
            ("sci_nums", "Экспон. числа"),
            ("sample_sizes", "Выборка (N=...)"),
            ("cross_refs", "Ссылки Табл./Рис."),
            ("author_years", "Ссылки (Автор, год)"),
            ("units", "Величины с ед."),
            ("urls", "URL"),
            ("code", "Код `...`"),
            ("quotes", "Цитаты"),
        ]
    else:
        print("  Fact Lock (citations, years, decimals, %, sci, N=, refs, author-year, units, URLs, code, quotes, qualifiers):")
        core_labels = [
            ("citations", "Citations [...]"),
            ("years", "Years"),
            ("percents", "Percents"),
            ("decimals", "Decimals"),
        ]
        extra_labels = [
            ("sci_nums", "Scientific notation"),
            ("sample_sizes", "Sample sizes (N=)"),
            ("cross_refs", "Table/Fig refs"),
            ("author_years", "Author-year cites"),
            ("units", "Quantities w/ units"),
            ("urls", "URLs"),
            ("code", "Inline code"),
            ("quotes", "Quotes"),
        ]

    ok_core = True
    added_warnings: list[str] = []
    for key, lbl in core_labels:
        lost = sorted(f1[key] - f2[key])
        added = sorted(f2[key] - f1[key])
        if lost:
            ok_core = False
            msg = f"    [WARN] {lbl}: {'пропали' if lang == 'ru' else 'lost'}={lost[:10]}"
            if added:
                msg += f", {'добавлены' if lang == 'ru' else 'added'}={added[:10]}"
            print(msg)
        elif added:
            added_warnings.append(
                f"    [WARN] {lbl}: {'добавлены (проверь на отсебятину)' if lang == 'ru' else 'added (verify source)'}={added[:10]}"
            )

    if ok_core:
        if lang == "ru":
            print(
                f"    [OK] Все ссылки ({len(f1['citations'])}), годы ({len(f1['years'])}), "
                f"% ({len(f1['percents'])}) и десятичные ({len(f1['decimals'])}) сохранены."
            )
        else:
            print(
                f"    [OK] All citations ({len(f1['citations'])}), years ({len(f1['years'])}), "
                f"% ({len(f1['percents'])}), and decimals ({len(f1['decimals'])}) preserved."
            )

    for w in added_warnings:
        print(w)

    for key, lbl in extra_labels:
        s1, s2 = f1.get(key, set()), f2.get(key, set())
        lost = sorted(s1 - s2)
        added = sorted(s2 - s1)
        if lost or added:
            parts = []
            if lost:
                parts.append(f"{'пропали' if lang == 'ru' else 'lost'}={lost[:6]}")
            if added:
                parts.append(f"{'добавлены' if lang == 'ru' else 'added'}={added[:6]}")
            print(f"    [WARN] {lbl}: {', '.join(parts)}")

    q1, q2 = f1.get("qualifiers", {}), f2.get("qualifiers", {})
    changed_q = []
    for k in sorted(set(q1) | set(q2)):
        c1, c2 = q1.get(k, 0), q2.get(k, 0)
        if c1 != c2:
            changed_q.append(f"{k}: {c1}->{c2}")
    if changed_q:
        head = "Оговорки/кванторы изменились" if lang == "ru" else "Math/certainty qualifiers changed"
        print(f"    [WARN] {head}: {', '.join(changed_q[:10])}")


def infer_ai_label_index(id2label: dict | None) -> int | None:
    """Resolve binary AI class index from explicit id2label tokens without negation/substring traps."""
    if not id2label or len(id2label) != 2:
        return None
    norm = {int(k): str(v).lower() for k, v in id2label.items()}
    if all(v.startswith("label_") for v in norm.values()):
        return None
    ai_words = r"(?:ai|fake|chatgpt|machine|bot|generated|llm|synthetic)"
    hu_words = r"(?:human|real|original)"
    ai_hits = []
    human_hits = []
    for idx, lbl in norm.items():
        spaced = re.sub(r"[^a-z]+", " ", lbl).strip()
        scrubbed = re.sub(rf"\b(?:not|non)\s+{ai_words}\b", " ", spaced)
        is_neg_human = bool(re.search(rf"\b(?:not|non)\s+{hu_words}\b", scrubbed))
        scrubbed = re.sub(rf"\b(?:not|non)\s+{hu_words}\b", " ", scrubbed)
        if is_neg_human or re.search(rf"\b{ai_words}\b", scrubbed):
            ai_hits.append(idx)
        elif re.search(rf"\b{hu_words}\b", scrubbed):
            human_hits.append(idx)
    if len(ai_hits) == 1:
        return ai_hits[0]
    if len(human_hits) == 1:
        return 1 - human_hits[0]
    return None


def _select_torch_device(torch):
    if torch.cuda.is_available():
        return torch.device("cuda")
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


_MODEL_CACHE: dict[tuple, object] = {}


def _load_desklib_model(mid: str, local_only: bool, torch):
    """Load DesklibAIDetectionModel (DeBERTa-v3-large + masked mean pooling + Linear(1024,1)) without trust_remote_code."""
    import torch.nn as nn
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file
    from transformers import AutoConfig, AutoModel

    cfg = AutoConfig.from_pretrained(mid, local_files_only=local_only)
    encoder = AutoModel.from_config(cfg)
    head = nn.Linear(int(cfg.hidden_size), 1)
    weights_path = hf_hub_download(repo_id=mid, filename="model.safetensors", local_files_only=local_only)
    sd = load_file(weights_path)
    enc_sd = {k[len("model."):]: v for k, v in sd.items() if k.startswith("model.")}
    encoder.load_state_dict(enc_sd, strict=True)
    head.weight.data.copy_(sd["classifier.weight"])
    head.bias.data.copy_(sd["classifier.bias"])

    class _DesklibWrapper(nn.Module):
        def __init__(self, enc, cls_head, config):
            super().__init__()
            self.encoder = enc
            self.head = cls_head
            self.config = config
            self.config.num_labels = 1

        def forward(self, input_ids, attention_mask=None, token_type_ids=None):
            out = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
            h = out.last_hidden_state
            if attention_mask is not None:
                mask = attention_mask.unsqueeze(-1).expand(h.size()).float()
                pooled = (h * mask).sum(dim=1) / mask.sum(dim=1).clamp_min(1e-9)
            else:
                pooled = h.mean(dim=1)
            logits = self.head(pooled)
            return type("Out", (), {"logits": logits})()

    return _DesklibWrapper(encoder, head, cfg)


def run_neural_audit(
    sections: list[Section],
    model_specs: list[tuple],
    model_keys: list[str],
    s_hu: str,
    s_ai: str,
    local_only: bool = True,
    batch_size: int = 8,
    min_reliable_tokens: int = 100,
) -> dict:
    """Optional local HuggingFace sequence-classification audit (single-pass batched, CPU/GPU/MPS).

    Supports:
      - Standard 2-class softmax classifiers (with safe id2label / probe calibration);
      - 1-logit sigmoid classifiers (num_labels == 1);
      - DesklibAIDetectionModel mean-pooling checkpoints without trust_remote_code;
      - Optional per-model threshold as 4th tuple item in model_specs (default 0.5).
    """
    import sys

    try:
        import torch
        import transformers
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        print(f"Cannot import torch/transformers for --neural: {exc}", file=sys.stderr)
        return {}

    device = _select_torch_device(torch)
    all_paras = [p for sec in sections for p in sec.paragraphs]
    para_sec_idx: list[int] = [si for si, sec in enumerate(sections) for _ in sec.paragraphs]

    def resolve_model_window(mdl, mid: str) -> tuple[int, int]:
        if "desklib/" in mid.lower():
            return 768, 1800
        max_pos = getattr(mdl.config, "max_position_embeddings", 512) or 512
        try:
            max_pos_int = int(max_pos)
        except (TypeError, ValueError):
            max_pos_int = 512
        if max_pos_int >= 2048:
            return 2048, 4500
        return min(max_pos_int, 512), 1100

    def score_texts_batched(tok, mdl, ai_idx: int, num_labels: int, texts: list[str], max_len: int) -> tuple[list[float], list[int]]:
        if not texts:
            return [], []
        probs_out: list[float] = [0.0] * len(texts)
        tok_lens: list[int] = [0] * len(texts)
        cleaned = [strip_invisible_for_lm(t) for t in texts]
        valid = [i for i, t in enumerate(cleaned) if len(t.strip()) >= 30]
        for start in range(0, len(valid), batch_size):
            idxs = valid[start : start + batch_size]
            batch_txt = [cleaned[i] for i in idxs]
            inp = tok(batch_txt, return_tensors="pt", padding=True, truncation=True, max_length=max_len)
            attn = inp.get("attention_mask")
            if attn is not None:
                lengths = attn.sum(dim=1).tolist()
            else:
                lengths = [int(inp["input_ids"].shape[1])] * len(idxs)
            inp_dev = {k: v.to(device) for k, v in inp.items() if k in ("input_ids", "attention_mask", "token_type_ids")}
            with torch.no_grad():
                logits = mdl(**inp_dev).logits.float()
                if num_labels == 1 or logits.shape[-1] == 1:
                    p_ai = torch.sigmoid(logits.squeeze(-1)).cpu().tolist()
                    if isinstance(p_ai, float):
                        p_ai = [p_ai]
                else:
                    p_ai = torch.softmax(logits, dim=-1)[:, ai_idx].cpu().tolist()
            for j, i in enumerate(idxs):
                probs_out[i] = float(p_ai[j])
                tok_lens[i] = int(lengths[j])
        return probs_out, tok_lens

    def calibrate_ai_idx(tok, mdl, max_len: int, num_labels: int) -> int:
        if num_labels == 1:
            return 0
        inferred = infer_ai_label_index(getattr(mdl.config, "id2label", None))
        if inferred is not None:
            return inferred
        p_ai_inp = {k: v.to(device) for k, v in tok(s_ai, return_tensors="pt", truncation=True, max_length=max_len).items() if k in ("input_ids", "attention_mask", "token_type_ids")}
        p_hu_inp = {k: v.to(device) for k, v in tok(s_hu, return_tensors="pt", truncation=True, max_length=max_len).items() if k in ("input_ids", "attention_mask", "token_type_ids")}
        with torch.no_grad():
            p_ai = torch.softmax(mdl(**p_ai_inp).logits.float(), dim=-1)[0]
            p_hu = torch.softmax(mdl(**p_hu_inp).logits.float(), dim=-1)[0]
        return 1 if (p_ai[1] - p_hu[1]) >= (p_ai[0] - p_hu[0]) else 0

    selected = [m for m in model_specs if m[0] in model_keys]
    results: dict = {
        "device": str(device),
        "models": {},
        "para_scores": {i: {} for i in range(len(all_paras))},
        "para_low_conf": {i: {} for i in range(len(all_paras))},
        "para_refined": {i: {} for i in range(len(all_paras))},
    }

    for spec in selected:
        key, mid, tid = spec[0], spec[1], spec[2]
        threshold = float(spec[3]) if len(spec) >= 4 else 0.5
        cache_key = ("cls", mid, tid or mid, str(device), local_only)
        if cache_key in _MODEL_CACHE:
            tok, mdl = _MODEL_CACHE[cache_key]  # type: ignore[misc]
        else:
            try:
                tok = AutoTokenizer.from_pretrained(tid or mid, local_files_only=local_only)
                if "desklib/" in mid.lower():
                    mdl = _load_desklib_model(mid, local_only=local_only, torch=torch)
                else:
                    mdl = AutoModelForSequenceClassification.from_pretrained(mid, local_files_only=local_only)
            except Exception as exc:
                hint = ""
                if "modernbert" in (key + mid).lower():
                    hint = f" (ModernBERT requires transformers>=5.0 for TokenizersBackend; installed: {getattr(transformers, '__version__', '?')})"
                print(f"[SKIP {key}] Failed to load {mid} (local_only={local_only}){hint}: {exc}", file=sys.stderr)
                continue
            mdl.to(device)
            mdl.eval()
            _MODEL_CACHE[cache_key] = (tok, mdl)

        num_labels = int(getattr(mdl.config, "num_labels", 2) or 2)
        max_len, chunk_chars = resolve_model_window(mdl, mid)
        ai_idx = calibrate_ai_idx(tok, mdl, max_len, num_labels)

        # Pack section paragraphs into chunks while recording which paragraph indices live in each chunk.
        sec_chunks: list[str] = []
        chunk_sec_idx: list[int] = []
        chunk_para_ids: list[list[int]] = []
        global_offset = 0
        for si, sec in enumerate(sections):
            buf_t: list[str] = []
            buf_p: list[int] = []
            cur_len = 0
            for local_i, p in enumerate(sec.paragraphs):
                pi = global_offset + local_i
                if len(p) > chunk_chars:
                    if buf_t:
                        sec_chunks.append("\n".join(buf_t))
                        chunk_sec_idx.append(si)
                        chunk_para_ids.append(buf_p)
                        buf_t, buf_p, cur_len = [], [], 0
                    for sub in make_chunks([p], target_chars=chunk_chars):
                        sec_chunks.append(sub)
                        chunk_sec_idx.append(si)
                        chunk_para_ids.append([pi])
                elif cur_len + len(p) > chunk_chars and buf_t:
                    sec_chunks.append("\n".join(buf_t))
                    chunk_sec_idx.append(si)
                    chunk_para_ids.append(buf_p)
                    buf_t, buf_p, cur_len = [p], [pi], len(p)
                else:
                    buf_t.append(p)
                    buf_p.append(pi)
                    cur_len += len(p) + 1
            if buf_t:
                sec_chunks.append("\n".join(buf_t))
                chunk_sec_idx.append(si)
                chunk_para_ids.append(buf_p)
            global_offset += len(sec.paragraphs)

        c_scores, c_toks = score_texts_batched(tok, mdl, ai_idx, num_labels, sec_chunks, max_len)

        s_num = [0.0] * len(sections)
        s_den = [0] * len(sections)
        s_tok = [0] * len(sections)
        doc_num = 0.0
        doc_den = 0
        flagged_chars = 0
        flagged_chunks = 0
        valid_chunks = 0
        hot_para_set: set[int] = set()
        refine_thr = max(0.35, threshold - 0.15)
        for ch, sc, tl, si, p_ids in zip(sec_chunks, c_scores, c_toks, chunk_sec_idx, chunk_para_ids):
            w = len(ch)
            if tl == 0:
                continue
            valid_chunks += 1
            s_num[si] += sc * w
            s_den[si] += w
            s_tok[si] += tl
            doc_num += sc * w
            doc_den += w
            if sc >= threshold:
                flagged_chars += w
                flagged_chunks += 1
            if sc >= refine_thr:
                for pi in p_ids:
                    if len(all_paras[pi].strip()) >= 80:
                        hot_para_set.add(pi)

        sec_scores = [
            (sections[si].title, (s_num[si] / s_den[si]) if s_den[si] else 0.0, s_den[si])
            for si in range(len(sections))
        ]

        # Seed every paragraph with its section score, then refine paragraphs ONLY inside hot chunks.
        for pi in range(len(all_paras)):
            si = para_sec_idx[pi]
            results["para_scores"][pi][key] = sec_scores[si][1]
            results["para_low_conf"][pi][key] = s_tok[si] < min_reliable_tokens
            results["para_refined"][pi][key] = False

        hot_para_indices = sorted(hot_para_set)
        if hot_para_indices:
            hp_texts: list[str] = []
            hp_owner: list[int] = []
            for pi in hot_para_indices:
                p = all_paras[pi]
                pieces = [p] if len(p) <= int(chunk_chars * 1.15) else make_chunks([p], target_chars=chunk_chars)
                for pc in pieces:
                    hp_texts.append(pc)
                    hp_owner.append(pi)
            hp_scores, hp_toks = score_texts_batched(tok, mdl, ai_idx, num_labels, hp_texts, max_len)
            p_num: dict[int, float] = {}
            p_den: dict[int, int] = {}
            p_tok: dict[int, int] = {}
            for pc, sc, tl, pi in zip(hp_texts, hp_scores, hp_toks, hp_owner):
                if tl == 0:
                    continue
                w = len(pc)
                p_num[pi] = p_num.get(pi, 0.0) + sc * w
                p_den[pi] = p_den.get(pi, 0) + w
                p_tok[pi] = p_tok.get(pi, 0) + tl
            for pi in hot_para_indices:
                if p_den.get(pi):
                    results["para_scores"][pi][key] = p_num[pi] / p_den[pi]
                    results["para_low_conf"][pi][key] = p_tok[pi] < min_reliable_tokens
                    results["para_refined"][pi][key] = True

        total_tokens = sum(c_toks)
        results["models"][key] = {
            "model_id": mid,
            "max_len": max_len,
            "num_labels": num_labels,
            "threshold": threshold,
            "mean_p": (doc_num / doc_den) if doc_den else 0.0,
            "pct_flagged": (100.0 * flagged_chars / doc_den) if doc_den else 0.0,
            "flagged_chunks": flagged_chunks,
            "total_chunks": valid_chunks,
            "total_tokens": total_tokens,
            "low_conf": total_tokens < min_reliable_tokens,
            "sections": sec_scores,
        }
    return results


def strip_invisible_for_lm(text: str) -> str:
    """Normalize invisible markers before LM tokenization without gluing words across U+202F/U+2011."""
    text = text.replace("\u202f", " ").replace("\u2011", "-")
    for ch in INVISIBLE_CHARS:
        if ch in text:
            text = text.replace(ch, "")
    return text


def _compute_lastde_mde(
    token_lls: list[float],
    scales: tuple[int, ...] = (1, 2, 3),
    embed_size: int = 3,
    epsilon: int = 10,
) -> float:
    """Lastde (Xu et al., ICLR 2025): mean(log p) / Multi-scale cosine Diversity Entropy (MDE).

    Lower (more negative) values indicate higher entropy / less predictable human-like text.
    """
    n = len(token_lls)
    if n < 12:
        return 0.0
    mean_ll = sum(token_lls) / n
    de_vals: list[float] = []
    for k in scales:
        if n < k * (embed_size + 2):
            continue
        series = [sum(token_lls[i : i + k]) / k for i in range(0, n - k + 1, k)]
        m = embed_size
        if len(series) < m + 2:
            continue
        orbits = [series[i : i + m] for i in range(len(series) - m + 1)]
        cos_sims: list[float] = []
        for a, b in zip(orbits, orbits[1:]):
            na = math.sqrt(sum(x * x for x in a))
            nb = math.sqrt(sum(x * x for x in b))
            if na < 1e-12 or nb < 1e-12:
                continue
            dot = sum(x * y for x, y in zip(a, b))
            cos_sims.append(max(-1.0, min(1.0, dot / (na * nb))))
        if len(cos_sims) < 2:
            continue
        counts = [0] * epsilon
        for cs in cos_sims:
            bi = min(epsilon - 1, max(0, int((cs + 1.0) * 0.5 * epsilon)))
            counts[bi] += 1
        tot = len(cos_sims)
        ent = -sum((c / tot) * math.log((c / tot) + 1e-12) for c in counts if c > 0)
        de_vals.append(ent / math.log(epsilon))
    agg_de = (sum(de_vals) / len(de_vals)) if de_vals else 0.0
    if agg_de < 1e-6:
        return 0.0
    return mean_ll / agg_de


def run_fast_detect_audit(
    sections: list[Section],
    model_id: str = "Qwen/Qwen2.5-0.5B",
    performer_id: str | None = None,
    local_only: bool = True,
    max_window_tokens: int = 1024,
    stride_tokens: int = 960,
) -> dict:
    """Zero-shot Fast-DetectGPT curvature, geometric PPL, Lastde (ICLR 2025), Binoculars & black-box curvature.

    Uses token-based sliding windows (no silent RU truncation) and single-pass section aggregation.
    When performer_id is supplied (e.g. Qwen/Qwen2.5-0.5B-Instruct sharing the observer tokenizer/vocab):
      - Binoculars (Hans et al., ICML 2024): PPL(performer) / H(P_observer, P_performer); lower -> more AI-like.
      - Black-box Fast-DetectGPT: sampling=observer, scoring=performer (0 extra forward passes).
    """
    import sys

    if stride_tokens <= 0 or stride_tokens > max_window_tokens:
        raise ValueError(f"Invalid sliding window: stride_tokens={stride_tokens}, max_window_tokens={max_window_tokens}")

    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        print(f"Cannot import torch/transformers for --curvature: {exc}", file=sys.stderr)
        return {}

    device = _select_torch_device(torch)
    obs_key = ("clm", model_id, str(device), local_only)
    if obs_key in _MODEL_CACHE:
        tok, obs_mdl = _MODEL_CACHE[obs_key]  # type: ignore[misc]
    else:
        try:
            tok = AutoTokenizer.from_pretrained(model_id, local_files_only=local_only)
            try:
                obs_mdl = AutoModelForCausalLM.from_pretrained(model_id, local_files_only=local_only, dtype=torch.float32)
            except TypeError:
                obs_mdl = AutoModelForCausalLM.from_pretrained(model_id, local_files_only=local_only, torch_dtype=torch.float32)
            obs_mdl.to(device).eval()
            _MODEL_CACHE[obs_key] = (tok, obs_mdl)
        except Exception as exc:
            print(f"[SKIP curvature] Failed to load {model_id} (local_only={local_only}): {exc}", file=sys.stderr)
            return {}

    perf_mdl = None
    if performer_id:
        perf_key = ("clm_perf", performer_id, str(device), local_only)
        if perf_key in _MODEL_CACHE:
            perf_mdl = _MODEL_CACHE[perf_key]
        else:
            try:
                try:
                    perf_mdl = AutoModelForCausalLM.from_pretrained(performer_id, local_files_only=local_only, dtype=torch.float32)
                except TypeError:
                    perf_mdl = AutoModelForCausalLM.from_pretrained(performer_id, local_files_only=local_only, torch_dtype=torch.float32)
                perf_mdl.to(device).eval()
                _MODEL_CACHE[perf_key] = perf_mdl
            except Exception as exc:
                print(f"[SKIP binoculars] Failed to load performer {performer_id} (local_only={local_only}): {exc}", file=sys.stderr)
                perf_mdl = None
        if perf_mdl is not None:
            obs_vs = getattr(obs_mdl.config, "vocab_size", None)
            perf_vs = getattr(perf_mdl.config, "vocab_size", None)
            if obs_vs is not None and perf_vs is not None and obs_vs != perf_vs:
                print(
                    f"[SKIP binoculars] Vocab size mismatch: observer={obs_vs} vs performer={perf_vs}",
                    file=sys.stderr,
                )
                perf_mdl = None

    def score_span(text: str) -> tuple[float, float, float, float, float, float, float, list[float], int]:
        """Returns (sum_ll_diff, sum_var, sum_obs_ll, sum_perf_ll, sum_xent, sum_bb_diff, sum_bb_var, all_lls, n_tok)."""
        nonlocal perf_mdl
        clean = strip_invisible_for_lm(text).strip()
        if len(clean) < 40:
            return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, [], 0
        ids_full = tok(clean, return_tensors="pt", add_special_tokens=True)["input_ids"][0]
        total_len = int(ids_full.shape[0])
        if total_len < 9:
            return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, [], 0

        sum_diff = 0.0
        sum_var = 0.0
        sum_ll = 0.0
        sum_perf_ll = 0.0
        sum_xent = 0.0
        sum_bb_diff = 0.0
        sum_bb_var = 0.0
        all_lls: list[float] = []
        tot_tok = 0

        for start in range(0, total_len, stride_tokens):
            end = min(start + max_window_tokens, total_len)
            win = ids_full[start:end].unsqueeze(0).to(device)
            if win.shape[1] < 9:
                break
            # Window 0 predicts ids[1..end-1]; shifted window predicts ids[start+1..end-1].
            keep_from = 0 if start == 0 else max(0, max_window_tokens - stride_tokens - 1)
            with torch.no_grad():
                obs_logits = obs_mdl(win).logits[:, :-1, :].float()
                labels = win[:, 1:].unsqueeze(-1)
                obs_lp = torch.log_softmax(obs_logits, dim=-1)
                obs_p = torch.exp(obs_lp)
                token_ll = obs_lp.gather(-1, labels).squeeze(-1)[0]
                mean_ll = (obs_p * obs_lp).sum(dim=-1)[0]
                var_ll = ((obs_p * (obs_lp ** 2)).sum(dim=-1)[0] - mean_ll ** 2).clamp_min(0.0)

                sl_ll = token_ll[keep_from:]
                sl_mean = mean_ll[keep_from:]
                sl_var = var_ll[keep_from:]
                sum_diff += float((sl_ll - sl_mean).sum().item())
                sum_var += float(sl_var.sum().item())
                sum_ll += float(sl_ll.sum().item())
                all_lls.extend(sl_ll.cpu().tolist())
                tot_tok += int(sl_ll.shape[0])

                if perf_mdl is not None:
                    perf_logits = perf_mdl(win).logits[:, :-1, :].float()
                    if perf_logits.shape[-1] != obs_logits.shape[-1]:
                        print(
                            f"[SKIP binoculars] Vocab size mismatch: observer={obs_logits.shape[-1]} vs performer={perf_logits.shape[-1]}",
                            file=sys.stderr,
                        )
                        perf_mdl = None
                    else:
                        perf_lp = torch.log_softmax(perf_logits, dim=-1)
                        perf_token_ll = perf_lp.gather(-1, labels).squeeze(-1)[0][keep_from:]
                        # Reference Binoculars (ahans30): PPL(performer) / H(P_observer, P_performer)
                        xent = -(obs_p * perf_lp).sum(dim=-1)[0][keep_from:]
                        sum_perf_ll += float(perf_token_ll.sum().item())
                        sum_xent += float(xent.sum().item())
                        # Free black-box Fast-DetectGPT: sampling=observer (obs_p), scoring=performer (perf_lp)
                        bb_mean = (obs_p * perf_lp).sum(dim=-1)[0][keep_from:]
                        bb_var = ((obs_p * (perf_lp ** 2)).sum(dim=-1)[0][keep_from:] - bb_mean ** 2).clamp_min(0.0)
                        sum_bb_diff += float((perf_token_ll - bb_mean).sum().item())
                        sum_bb_var += float(bb_var.sum().item())
            if end == total_len:
                break

        return sum_diff, sum_var, sum_ll, sum_perf_ll, sum_xent, sum_bb_diff, sum_bb_var, all_lls, tot_tok

    sec_scores = []
    doc_diff = 0.0
    doc_var = 0.0
    doc_ll = 0.0
    doc_perf_ll = 0.0
    doc_xent = 0.0
    doc_bb_diff = 0.0
    doc_bb_var = 0.0
    doc_tok = 0
    doc_all_lls: list[float] = []

    for sec in sections:
        sd, sv, sl, spl, sx, sbd, sbv, slls, st = score_span("\n".join(sec.paragraphs))
        if st > 0:
            doc_diff += sd
            doc_var += sv
            doc_ll += sl
            doc_perf_ll += spl
            doc_xent += sx
            doc_bb_diff += sbd
            doc_bb_var += sbv
            doc_tok += st
            doc_all_lls.extend(slls)
            sc_curv = sd / math.sqrt(max(sv, 1e-8))
            sc_ppl = math.exp(min(20.0, -sl / st))
            sc_lastde = _compute_lastde_mde(slls)
            sc_bino = ((-spl / st) / max(sx / st, 1e-8)) if (perf_mdl is not None and sx > 0) else None
            sec_scores.append((sec.title, sc_curv, sc_ppl, sc_lastde, sc_bino, st))

    if doc_tok == 0:
        return {}
    doc_curv = doc_diff / math.sqrt(max(doc_var, 1e-8))
    doc_ppl = math.exp(min(20.0, -doc_ll / doc_tok))
    doc_lastde = _compute_lastde_mde(doc_all_lls)
    has_bino = perf_mdl is not None and doc_xent > 0
    doc_bino = ((-doc_perf_ll / doc_tok) / max(doc_xent / doc_tok, 1e-8)) if has_bino else None
    doc_bb_curv = (doc_bb_diff / math.sqrt(max(doc_bb_var, 1e-8))) if has_bino else None
    return {
        "model_id": model_id,
        "performer_id": performer_id if has_bino else None,
        "device": str(device),
        "curvature": doc_curv,
        "bb_curvature": doc_bb_curv,
        "perplexity": doc_ppl,
        "lastde": doc_lastde,
        "binoculars": doc_bino,
        "tokens": doc_tok,
        "low_conf": doc_tok < 100,
        "sections": sec_scores,
    }
