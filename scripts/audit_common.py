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

GENRES = ("article", "thesis", "report", "email", "chat")

STOP_HEADINGS = {
    "литература",
    "список литературы",
    "список использованных источников",
    "список использованной литературы",
    "библиографический список",
    "references",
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
    r"(?:\\(?:leq|geq|gg|ll|approx|cdot|alpha|beta|gamma|sigma|Delta|frac|sum|int)\b|\$[A-Za-z0-9\\])"
)
MIXED_SCRIPT_WORD_RE = re.compile(
    r"\b(?=[A-Za-zА-Яа-яЁё]*[А-Яа-яЁё])(?=[A-Za-zА-Яа-яЁё]*[A-Za-z])[A-Za-zА-Яа-яЁё]{3,}\b"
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
    r"\b(\d+(?:[.,]\d+)?)\s*"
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
    ("асимптотически устойчив*", re.compile(r"\bасимптотически\s+устойчив\w*", re.I)),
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
    ("at most", re.compile(r"\b(?:at\s+most|no\s+more\s+than)\b", re.I)),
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
    ("asymptotically stable", re.compile(r"\basymptotically\s+stable\b", re.I)),
    ("only", re.compile(r"\bonly\b", re.I)),
    ("unique", re.compile(r"\bunique\b", re.I)),
    ("first", re.compile(r"\bfirst\b", re.I)),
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


def is_section_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 130:
        return False
    if s.endswith(".") and not re.match(r"^\d+(\.\d+)*\.\s+\S", s):
        return False
    low = s.lower()
    if low in {
        "введение", "заключение", "выводы", "аннотация",
        "abstract", "introduction", "conclusion", "conclusions",
        "methods", "results", "discussion", "related work",
    } or low in STOP_HEADINGS:
        return True
    if re.match(r"^(?:глава\s+\d+|chapter\s+\d+|section\s+\d+|\d+(?:\.\d+){0,2}\.?)\s+[А-ЯЁA-Z]", s, re.I):
        return True
    if s.startswith("#"):
        return True
    return False


def _clean_tex_inline(s: str) -> str:
    s = re.sub(r"\\label\s*\{[^{}]*\}", "", s)
    s = re.sub(r"\\(?:url|texttt|verb\*?)\s*\{[^{}]*\}", " ", s)
    s = re.sub(r"\\verb\*?(.)(?:(?!\1).)*\1", " ", s)
    s = re.sub(r"\\href\s*\{[^{}]*\}\s*\{([^{}]*)\}", r"\1", s)
    s = re.sub(
        r"\\(?:cite|citet|citep|ref|eqref|footnote|textbf|textit|emph)\*?(?:\[[^\]]*\])?\{([^}]*)\}",
        r"\1",
        s,
    )
    s = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", s)
    s = s.replace("{", "").replace("}", "").replace("~", " ")
    return re.sub(r"\s+", " ", s).strip()


def _split_tex_paras(chunk: str) -> list[str]:
    return [cleaned for block in re.split(r"\n\s*\n", chunk) if len(cleaned := _clean_tex_inline(block)) >= 35]


def strip_tex_comments_and_code(raw: str) -> str:
    """Strip code/math environments, inline verbatim/code, and unescaped % comments from TeX."""
    text = raw
    for env in ("verbatim", "verbatim*", "lstlisting", "minted"):
        text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", " ", text, flags=re.S)
    text = re.sub(r"\\verb\*?(.)(?:(?!\1).)*\1", " ", text)
    text = re.sub(r"(?<!\\)(?:\\\\)*%.*", lambda m: m.group(0)[: m.group(0).find("%")], text)
    m_doc = re.search(r"\\begin\{document\}(.*)\\end\{document\}", text, re.S)
    if m_doc:
        text = m_doc.group(1)
    for env in (
        "thebibliography",
        "equation", "equation*", "align", "align*", "gather", "gather*",
        "multline", "multline*", "eqnarray", "eqnarray*", "cases", "split",
        "tabular", "tabular*", "tabularx", "longtable", "table", "figure",
    ):
        text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", " ", text, flags=re.S)
    text = re.sub(r"\\(?:url|texttt)\s*\{[^{}]*\}", " ", text)
    text = re.sub(r"\\href\s*\{[^{}]*\}\s*\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\\[.*?\\\]|\$\$.*?\$\$", " [eq] ", text, flags=re.S)
    text = re.sub(r"\\\(.*?\\\)", " x ", text, flags=re.S)
    text = re.sub(r"(?<!\\)\$[^$]+\$", " x ", text)
    return text


def strip_tex_for_prose(raw: str, default_title: str = "Main text") -> list[Section]:
    text = strip_tex_comments_and_code(raw)

    sections: list[Section] = [Section(default_title)]
    parts = re.split(r"\\(?:chapter|section|subsection|subsubsection)\*?\{([^}]*)\}", text)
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


def extract_docx_sections(
    path: Path,
    include_all: bool = False,
    default_title: str = "Основной текст",
    min_para_len: int = 35,
) -> tuple[list[Section], str]:
    with zipfile.ZipFile(path) as z:
        tree = ET.fromstring(z.read("word/document.xml"))
    body = tree.find(f"{W_NS}body")
    if body is None:
        return [], ""

    raw_paras: list[str] = []
    for el in body:
        if el.tag != f"{W_NS}p":
            continue
        txt = "".join(t.text for t in el.iter() if t.tag in (f"{W_NS}t", f"{M_NS}t") and t.text).strip()
        if txt:
            raw_paras.append(txt)

    full_raw = "\n".join(raw_paras)
    sections: list[Section] = []
    cur = Section(default_title)
    started = include_all

    for p in raw_paras:
        low = p.strip().lower().rstrip(".")
        if not include_all and low in STOP_HEADINGS:
            break
        if not started:
            if low.startswith(("введение", "abstract", "introduction")) or re.match(r"^1[\.\s]+\S", p) or len(p) > 220:
                started = True
            else:
                continue
        if is_section_heading(p):
            if cur.paragraphs:
                sections.append(cur)
            cur = Section(p.strip().lstrip("#").strip())
        elif re.match(r"^(?:рисунок|рис\.|таблица|figure|fig\.|table)\s+\d+", low):
            continue
        elif len(p) >= min_para_len:
            cur.paragraphs.append(p)
    if cur.paragraphs:
        sections.append(cur)
    return sections, full_raw


def extract_plain_sections(
    path: Path,
    include_all: bool = False,
    default_title: str = "Основной текст",
    min_para_len: int = 35,
) -> tuple[list[Section], str]:
    raw = path.read_text(encoding="utf-8")
    sections: list[Section] = []
    cur = Section(default_title)
    for block in re.split(r"\n\s*\n", raw):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        first_low = lines[0].lstrip("#").strip().lower().rstrip(".")
        if not include_all and first_low in STOP_HEADINGS:
            break
        if is_section_heading(lines[0]):
            if cur.paragraphs:
                sections.append(cur)
            cur = Section(lines[0].lstrip("#").strip())
            body_lines = lines[1:]
        else:
            body_lines = lines
        for ln in body_lines:
            if ln.startswith("|") or re.match(r"^(?:рисунок|рис\.|таблица|figure|fig\.|table)\s+\d+", ln.lower()):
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
        raw = path.read_text(encoding="utf-8")
        return strip_tex_for_prose(raw, default_title=default_title), raw, "tex"
    secs, raw = extract_plain_sections(path, include_all=include_all, default_title=default_title, min_para_len=min_para_len)
    return secs, raw, "plain"


def split_sentences(text: str, min_words: int = 3) -> list[str]:
    t = re.sub(
        r"\b(т\.?\s*е|т\.?\s*д|т\.?\s*п|т\.?\s*к|др|см|рис|табл|гл|разд|п\.?\s*п|п\.?\s*н|гг|г|стр|с|"
        r"e\.g|i\.e|et al|fig|eq|ref|sec|vs|dr|prof|mr|ms|no)\.",
        lambda m: m.group(0).replace(".", "<DOT>"),
        text,
        flags=re.I,
    )
    t = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", t)
    sents = [s.replace("<DOT>", ".").strip() for s in re.split(r"[.!?]+(?:\s+|$)", t) if s.strip()]
    return [s for s in sents if len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", s)) >= min_words]


def sent_word_counts(text: str, min_words: int = 3) -> list[int]:
    return [len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", s)) for s in split_sentences(text, min_words=min_words)]


def count_staccato_runs(text: str) -> int:
    """Count chains of 3+ consecutive ultra-short (1-3 word) sentences — common over-humanized tell."""
    sents = split_sentences(text, min_words=1)
    lens = [len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", s)) for s in sents]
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
        # Avoid double-counting 'не более'/'не менее' inside 'более'/'менее', and avoid
        # false positives when removing the AI cliché 'не только ..., но и ...' or 'впервые в мире'.
        _subtract("более", len(re.findall(r"\bне\s+более\s+(?:чем\s+)?(?:\d|[a-zA-Zα-ωΑ-Ω])", text, re.I)))
        _subtract("менее", len(re.findall(r"\bне\s+менее\s+(?:чем\s+)?(?:\d|[a-zA-Zα-ωΑ-Ω])", text, re.I)))
        _subtract("только/лишь", len(re.findall(r"\bне\s+только\b", text, re.I)))
        _subtract("впервые", len(re.findall(r"\bвпервые\s+в\s+мире\b", text, re.I)))
    else:
        # Avoid double-counting negations and avoid false positives when removing AI clichés
        # like 'not only ... but also' or 'for the first time'.
        _subtract("less than", len(re.findall(r"\b(?:not|no)\s+less\s+than\b", text, re.I)))
        _subtract("only", len(re.findall(r"\bnot\s+only\b", text, re.I)))
        _subtract("first", len(re.findall(r"\bfor\s+the\s+first\s+time\b", text, re.I)))
    return out


def extract_tex_citations(raw: str) -> set[str]:
    """Extract citation keys from TeX citation macros outside comments and verbatim blocks."""
    text = raw
    for env in ("verbatim", "verbatim*", "lstlisting", "minted"):
        text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}", " ", text, flags=re.S)
    text = re.sub(r"\\verb\*?(.)(?:(?!\1).)*\1", " ", text)
    text = re.sub(r"(?<!\\)(?:\\\\)*%.*", lambda m: m.group(0)[: m.group(0).find("%")], text)
    keys: set[str] = set()
    for m in TEX_CITE_RE.finditer(text):
        for part in m.group(1).split(","):
            key = part.strip()
            if key:
                keys.add(key)
    return keys


def extract_facts(text: str, lang: str = "ru", raw_tex: str = "") -> dict:
    """Extended Fact Lock extractor: citations (incl. TeX keys), years, decimals, percents, units, URLs, code, quotes, qualifiers."""
    citations: set[str] = set()
    for grp in re.findall(r"\[(\d+(?:\s*[-–—,]\s*\d+)*)\]", text):
        for part in re.split(r"\s*,\s*", grp):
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
    decimals = {m.replace(",", ".") for m in re.findall(r"\b\d+[.,]\d+\b", text)}
    percents = {re.sub(r"\s+", "", m.replace(",", ".")) for m in re.findall(r"\b\d+(?:[.,]\d+)?\s*%", text)}
    units = {f"{val.replace(',', '.')} {u}" for val, u in UNITS_RE.findall(text)}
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


def make_chunks(paras: list[str], target_chars: int = 1100) -> list[str]:
    chunks, buf, cur = [], [], 0
    for p in paras:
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
        print("  Fact Lock (сохранность ссылок, годов, десятичных и %):")
        core_labels = [
            ("citations", "Ссылки [...]"),
            ("years", "Годы"),
            ("percents", "Проценты"),
            ("decimals", "Десятичные"),
        ]
        extra_labels = [
            ("units", "Величины с ед."),
            ("urls", "URL"),
            ("code", "Код `...`"),
            ("quotes", "Цитаты"),
        ]
    else:
        print("  Fact Lock (citations, years, decimals, %, units, URLs, code, quotes, qualifiers):")
        core_labels = [
            ("citations", "Citations [...]"),
            ("years", "Years"),
            ("percents", "Percents"),
            ("decimals", "Decimals"),
        ]
        extra_labels = [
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


def run_neural_audit(
    sections: list[Section],
    model_specs: list[tuple[str, str, str | None]],
    model_keys: list[str],
    s_hu: str,
    s_ai: str,
    local_only: bool = True,
) -> dict:
    """Optional local HuggingFace sequence-classification audit (CPU or GPU)."""
    import sys

    try:
        import torch
        import transformers
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        print(f"Cannot import torch/transformers for --neural: {exc}", file=sys.stderr)
        return {}

    all_paras = [p for sec in sections for p in sec.paragraphs]

    def resolve_model_window(mdl) -> tuple[int, int]:
        max_pos = getattr(mdl.config, "max_position_embeddings", 512) or 512
        try:
            max_pos_int = int(max_pos)
        except (TypeError, ValueError):
            max_pos_int = 512
        # Use extended context on ModernBERT/long-context models (capped at 2048 tokens for CPU speed).
        if max_pos_int >= 2048:
            return 2048, 4500
        return min(max_pos_int, 512), 1100

    def score_text(tok, mdl, ai_idx: int, text: str, max_len: int, chunk_chars: int) -> float:
        sub_chunks = [text] if len(text) <= int(chunk_chars * 1.2) else make_chunks(text.splitlines(), target_chars=chunk_chars)
        probs, weights = [], []
        for ch in sub_chunks:
            if len(ch.strip()) < 30:
                continue
            inp = tok(ch, return_tensors="pt", truncation=True, max_length=max_len)
            with torch.no_grad():
                p_ai = torch.softmax(mdl(**inp).logits, dim=-1)[0, ai_idx].item()
            probs.append(p_ai)
            weights.append(len(ch))
        if not probs:
            return 0.0
        return sum(p * w for p, w in zip(probs, weights)) / sum(weights)

    def calibrate_ai_idx(tok, mdl, max_len: int) -> int:
        inferred = infer_ai_label_index(getattr(mdl.config, "id2label", None))
        if inferred is not None:
            return inferred
        with torch.no_grad():
            p_ai = torch.softmax(mdl(**tok(s_ai, return_tensors="pt", truncation=True, max_length=max_len)).logits, dim=-1)[0]
            p_hu = torch.softmax(mdl(**tok(s_hu, return_tensors="pt", truncation=True, max_length=max_len)).logits, dim=-1)[0]
        return 1 if (p_ai[1] - p_hu[1]) >= (p_ai[0] - p_hu[0]) else 0

    selected = [m for m in model_specs if m[0] in model_keys]
    results: dict = {"models": {}, "para_scores": {i: {} for i in range(len(all_paras))}}

    for key, mid, tid in selected:
        try:
            tok = AutoTokenizer.from_pretrained(tid or mid, local_files_only=local_only)
            mdl = AutoModelForSequenceClassification.from_pretrained(mid, local_files_only=local_only)
        except Exception as exc:
            hint = ""
            if "modernbert" in (key + mid).lower():
                hint = f" (ModernBERT requires transformers>=5.0 for TokenizersBackend; installed: {getattr(transformers, '__version__', '?')})"
            print(f"[SKIP {key}] Failed to load {mid} (local_only={local_only}){hint}: {exc}", file=sys.stderr)
            continue
        mdl.eval()
        max_len, chunk_chars = resolve_model_window(mdl)
        chunks = make_chunks(all_paras, target_chars=chunk_chars)
        total_chars = sum(len(c) for c in chunks) or 1
        ai_idx = calibrate_ai_idx(tok, mdl, max_len)
        c_scores = [score_text(tok, mdl, ai_idx, ch, max_len, chunk_chars) for ch in chunks]
        avg_p = sum(sc * len(ch) for ch, sc in zip(chunks, c_scores)) / total_chars
        flagged_chars = sum(len(ch) for ch, sc in zip(chunks, c_scores) if sc >= 0.5)
        pct_flagged = 100.0 * flagged_chars / total_chars
        sec_scores = [
            (sec.title, score_text(tok, mdl, ai_idx, "\n".join(sec.paragraphs), max_len, chunk_chars), len("\n".join(sec.paragraphs)))
            for sec in sections
        ]
        for i, p in enumerate(all_paras):
            results["para_scores"][i][key] = score_text(tok, mdl, ai_idx, p, max_len, chunk_chars)
        results["models"][key] = {
            "model_id": mid,
            "max_len": max_len,
            "mean_p": avg_p,
            "pct_flagged": pct_flagged,
            "flagged_chunks": sum(sc >= 0.5 for sc in c_scores),
            "total_chunks": len(c_scores),
            "sections": sec_scores,
        }
    return results


def strip_invisible_for_lm(text: str) -> str:
    """Remove zero-width/invisible markers before LM tokenization so they do not inflate perplexity."""
    for ch in INVISIBLE_CHARS:
        if ch in text:
            text = text.replace(ch, "")
    return text


def run_fast_detect_audit(
    sections: list[Section],
    model_id: str = "Qwen/Qwen2.5-0.5B",
    local_only: bool = True,
) -> dict:
    """Zero-shot Fast-DetectGPT conditional probability curvature & perplexity audit (CPU or GPU).

    Computes curvature d(x, p) = (log p(x) - E[log p]) / sqrt(Var[log p]) in a single forward pass
    per chunk (Bao et al., ICLR 2024). Higher curvature and lower perplexity indicate more
    LLM-like predictable sampling; compare BEFORE -> AFTER for a classifier-independent signal.
    """
    import sys

    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        print(f"Cannot import torch/transformers for --curvature: {exc}", file=sys.stderr)
        return {}

    try:
        tok = AutoTokenizer.from_pretrained(model_id, local_files_only=local_only)
        try:
            mdl = AutoModelForCausalLM.from_pretrained(model_id, local_files_only=local_only, dtype=torch.float32)
        except TypeError:
            mdl = AutoModelForCausalLM.from_pretrained(model_id, local_files_only=local_only, torch_dtype=torch.float32)
    except Exception as exc:
        print(f"[SKIP curvature] Failed to load {model_id} (local_only={local_only}): {exc}", file=sys.stderr)
        return {}
    mdl.eval()

    def score_span(text: str) -> tuple[float, float, int]:
        clean = strip_invisible_for_lm(text).strip()
        if len(clean) < 40:
            return 0.0, 0.0, 0
        sub_chunks = [clean] if len(clean) <= 1800 else make_chunks(clean.splitlines(), target_chars=1500)
        curvs, ppls, weights = [], [], []
        for ch in sub_chunks:
            if len(ch.strip()) < 40:
                continue
            inp = tok(ch, return_tensors="pt", truncation=True, max_length=512)
            input_ids = inp["input_ids"]
            n_tok = int(input_ids.shape[1]) - 1
            if n_tok < 8:
                continue
            with torch.no_grad():
                logits = mdl(input_ids).logits[:, :-1, :].float()
                labels = input_ids[:, 1:].unsqueeze(-1)
                log_probs = torch.log_softmax(logits, dim=-1)
                probs = torch.exp(log_probs)
                token_ll = log_probs.gather(-1, labels).squeeze(-1)
                mean_ll = (probs * log_probs).sum(dim=-1)
                var_ll = (probs * (log_probs ** 2)).sum(dim=-1) - mean_ll ** 2
                var_sum = var_ll.sum().clamp_min(1e-8)
                curv = ((token_ll.sum() - mean_ll.sum()) / torch.sqrt(var_sum)).item()
                ppl = math.exp(min(20.0, -token_ll.mean().item()))
            curvs.append(curv)
            ppls.append(ppl)
            weights.append(n_tok)
        if not weights:
            return 0.0, 0.0, 0
        tot = sum(weights)
        avg_c = sum(c * w for c, w in zip(curvs, weights)) / tot
        avg_p = sum(p * w for p, w in zip(ppls, weights)) / tot
        return avg_c, avg_p, tot

    all_text = "\n".join(p for sec in sections for p in sec.paragraphs)
    doc_curv, doc_ppl, doc_toks = score_span(all_text)
    if doc_toks == 0:
        return {}
    sec_scores = []
    for sec in sections:
        sc, sp, st = score_span("\n".join(sec.paragraphs))
        if st > 0:
            sec_scores.append((sec.title, sc, sp, st))
    return {
        "model_id": model_id,
        "curvature": doc_curv,
        "perplexity": doc_ppl,
        "tokens": doc_toks,
        "sections": sec_scores,
    }
