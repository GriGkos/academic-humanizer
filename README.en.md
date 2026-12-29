# academic-humanizer-ru

**[Русский](README.md) | [English](README.en.md) | [llms.txt](llms.txt)**

[![CI](https://github.com/GriGkos/academic-humanizer-ru/actions/workflows/ci.yml/badge.svg)](https://github.com/GriGkos/academic-humanizer-ru/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](scripts/audit_style_ru.py)
[![Zero Dependencies Core](https://img.shields.io/badge/Core-Zero%20Dependencies-2ea44f)](scripts/audit_style_ru.py)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-7c3aed)](SKILL.md)

**`academic-humanizer-ru`** is an open-source Agent Skill and zero-dependency Python 3.10+ toolkit for auditing and humanizing:
- **Russian and English academic, mathematical, and technical writing** (`article`, `thesis`, `report`) in **Word (`.docx` with OMML `m:oMath` equations)**, **LaTeX (`.tex`)**, **Markdown**, and plain text;
- **Emails and chat replies** (`email`, `chat`) in both Russian and English (advisors, reviewers, departments, colleagues).

It strips AI clichés, bureaucratese, calques, and filler while **strictly preserving formulas, quantifiers, hedges, proofs, citations, tables, and numbers (Fact Lock)** without fabricating missing details.

---

## Key Capabilities

- **Lean lazy-loading router ([`SKILL.md`](SKILL.md)):** loads only the single reference file matching language, genre, and format (`russian-academic-style.md`, `english-academic-style.md`, or `correspondence-style.md`).
- **Dual offline scanners (`scripts/audit_style_ru.py` & `scripts/audit_style_en.py`)** built on shared stdlib core [`scripts/audit_common.py`](scripts/audit_common.py):
  - **Extended Fact Lock (`--compare`):** flags both *lost* and *added* citations, years, percents, decimals, quantities with units, URLs, inline code, quotes, and changed math/certainty qualifiers (RU + EN).
  - **Hygiene:** detects `ZWSP`/`SHY`/`U+2011`, `U+202F` (NNBSP), bidi controls, ChatGPT invisible citation markers (`U+E200..U+E204`), mixed Cyrillic/Latin homoglyphs, and stray LaTeX leaks.
  - **Rhythm:** burstiness CV, anti-staccato detection (disabled in `chat`), repeated sentence openers, overlong clause-stacked sentences, and zero-tolerance em-dash (`—` U+2014) ban.
  - Optional `--neural` local AI-text classifiers: RU (`bert`, `mini-frida`, `modernbert`; optional `ruatd`) and EN (`modernbert`, `fakespot`).
- **DOCX & LaTeX preservation:** [`check_docx_preservation.py`](scripts/check_docx_preservation.py) and [`check_latex_preservation.py`](scripts/check_latex_preservation.py) guard OMML equations, footnotes, drawings, tables, citations, brace/env balance, and strict black-and-white GOST styling.
- **Strict Editing Contract:** `no-op` idempotence, max 2 editing passes, `REWORDABLE` vs `HOLLOW` triage, `Never inject these`, no fabricated BibTeX, no PDF-to-Doc conversion, cold-read Pass 2, severity triage (`CRITICAL → MAJOR → MINOR → SUGGESTION`), and honest `Verification` block.

---

## Installation

```bash
npx skills add GriGkos/academic-humanizer-ru
```

Optional dependencies (only required for `--neural`):

```bash
pip install -r requirements-neural.txt
```

---

## Quick Start (Offline CLI)

```bash
# Russian bundled example (see examples/README.md for context note)
python scripts/audit_style_ru.py --input examples/before.txt --compare examples/after.txt --genre article

# English bundled example (strict 1:1 Fact Lock, U+202F, U+E200, homoglyph)
python scripts/audit_style_en.py --input examples/en_before.txt --compare examples/en_after.txt --genre article

# Genre profiles: article | thesis | report | email | chat
python scripts/audit_style_en.py --input email.txt --genre email

# Verify DOCX / LaTeX integrity
python scripts/check_docx_preservation.py --before paper.docx --after paper_v2.docx
python scripts/check_latex_preservation.py --before paper.tex --after paper_edited.tex
```

---

## Credits & Ethics (MIT)

Synthesizes patterns and contracts from MIT-licensed projects and community guides:
- [blader/humanizer](https://github.com/blader/humanizer)
- [ilyautov/humanizer-ru](https://github.com/ilyautov/humanizer-ru)
- [smixs/humanizer-ru](https://github.com/smixs/humanizer-ru)
- [AIScientists-Dev/academic-humanizer](https://github.com/AIScientists-Dev/academic-humanizer)
- [conorbronsdon/avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing)
- [isatimur/de-slop](https://github.com/isatimur/de-slop)
- [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing)

Designed for clarity and authentic scholarly writing, never for fabricating scientific results, citations, or BibTeX entries.
