# academic-humanizer

**[Русский](README.md) | [English](README.en.md) | [llms.txt](llms.txt)**

[![CI](https://github.com/GriGkos/academic-humanizer/actions/workflows/ci.yml/badge.svg)](https://github.com/GriGkos/academic-humanizer/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](scripts/audit_style_en.py)
[![Zero Dependencies Core](https://img.shields.io/badge/Core-Zero%20Dependencies-2ea44f)](scripts/audit_common.py)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-7c3aed)](SKILL.md)

**`academic-humanizer`** is an open-source Agent Skill and zero-dependency Python 3.10+ toolkit for auditing and naturally editing:

- **Russian and English academic, mathematical, and technical writing** (`article`, `thesis`, `report`) in **Word (`.docx` with OMML `m:oMath` equations)**, **LaTeX (`.tex`)**, **Markdown**, and plain text;
- **Academic and workplace correspondence** (`email`, `chat`) in both Russian and English (advisors, reviewers, departments, colleagues).

It strips AI clichés, bureaucratese, calques, and boilerplate while **strictly preserving formulas, quantifiers, hedges, proofs, citations, tables, and numbers (Fact Lock)** without fabricating missing details.

---

## Why `academic-humanizer`?

- **Lean lazy-loading router ([`SKILL.md`](SKILL.md)):** loads only the single reference matching language, genre, and format (`russian-academic-style.md`, `english-academic-style.md`, or `correspondence-style.md`).
- **Dual offline scanners (`scripts/audit_style_ru.py` & `scripts/audit_style_en.py`)** on a shared zero-dependency core ([`scripts/audit_common.py`](scripts/audit_common.py)):
  - **Two-sided Fact Lock (`--compare`):** flags both *lost* and *added* citations (including LaTeX `\cite{}` keys), years, percents, decimals, quantities with units, URLs, inline code, quotes, and changed math/certainty qualifiers (RU + EN).
  - **Hygiene forensics:** catches `ZWSP`, `SHY`, `U+2011`, `NNBSP (U+202F)`, bidi controls, ChatGPT invisible citation markers (`U+E200..U+E204`), mixed Cyrillic/Latin homoglyphs, and stray LaTeX leaks.
  - **Rhythm & punctuation:** burstiness CV, anti-staccato detection (disabled in `chat`), repeated sentence openers, overlong clause-stacked sentences, and zero-tolerance em-dash (`—` U+2014) ban.
  - **Optional `--neural` local classifiers:** RU (`bert`, `mini-frida`, `modernbert`, optional `ruatd`) and EN (`modernbert`, `fakespot`), using extended context (up to 2048 tokens) on ModernBERT models.
- **DOCX & LaTeX integrity:** [`check_docx_preservation.py`](scripts/check_docx_preservation.py) verifies **structural XML** of `m:oMath` equations (catching `x^2` vs `x_2` or broken fractions), footnotes, drawings, tables, citations, two-sided Fact Lock, and B&W GOST styling (pass `--no-gost` for IEEE/ACM/Nature templates). [`check_latex_preservation.py`](scripts/check_latex_preservation.py) guards math environments, verbatim/code blocks, citations, and brace/environment balance.
- **Strict Editing Contract:** `no-op` idempotence, max 2 editing passes, `REWORDABLE` vs `HOLLOW` triage, `Never inject these`, no fabricated BibTeX, no PDF-to-Word conversion, cold-read review, severity triage (`CRITICAL → MAJOR → MINOR → SUGGESTION`), and honest `Verification` reporting.

---

## Installation

### 1. Via `skills` CLI (Antigravity, Claude Code, Codex, Cursor, Gemini CLI)

```bash
npx skills add GriGkos/academic-humanizer
```

### 2. Via `git clone`

```bash
# Universal path (Codex / Antigravity workspace .agents/skills/)
git clone https://github.com/GriGkos/academic-humanizer.git ~/.agents/skills/academic-humanizer

# Claude Code
git clone https://github.com/GriGkos/academic-humanizer.git ~/.claude/skills/academic-humanizer

# Antigravity (global)
git clone https://github.com/GriGkos/academic-humanizer.git ~/.gemini/config/skills/academic-humanizer
```

Optional dependencies (only required if you pass `--neural`):

```bash
pip install -r requirements-neural.txt
```

---

## Quick Start (Offline CLI)

```bash
# English bundled example (strict 1:1 Fact Lock, AI vocab, em-dash, U+202F, U+E200, homoglyph)
python scripts/audit_style_en.py --input examples/en_before.txt --compare examples/en_after.txt --genre article

# Russian bundled example (see examples/README.md for context note)
python scripts/audit_style_ru.py --input examples/before.txt --compare examples/after.txt --genre article

# Genre profiles: article | thesis | report | email | chat
python scripts/audit_style_en.py --input email.txt --genre email
python scripts/audit_style_ru.py --input chapter1.docx --genre thesis

# Optional local neural audit (add --allow-download on first run)
python scripts/audit_style_ru.py --input paper.docx --compare paper_v2.docx --neural --allow-download

# Verify DOCX / LaTeX integrity (add --no-gost for IEEE/ACM/Nature templates)
python scripts/check_docx_preservation.py --before paper.docx --after paper_v2.docx --no-gost
python scripts/check_latex_preservation.py --before paper.tex --after paper_edited.tex --no-gost
```

Sample output (EN):

```text
==================== BEFORE -> AFTER (en_before.txt -> en_after.txt) ====================
  Cleanliness (0-100):        35 -> 100 (+65)
  AI signals/patterns:        24 -> 0
  Em-dashes — (U+2014):       4 -> 0
  Burstiness CV:              0.27 -> 0.29
  Fact Lock (citations, years, decimals, %, units, URLs, code, quotes, qualifiers):
    [OK] All citations (2), years (1), % (1), and decimals (2) preserved.
```

---

## Agent Modes

| Mode | Example Prompt |
| --- | --- |
| **`audit`** | `/academic-humanizer audit paper.tex in English (genre article)` |
| **`review`** | `/academic-humanizer review section2.docx and suggest 2-3 targeted rewrites` |
| **`edit`** *(default)* | `/academic-humanizer edit draft.docx preserving all OMML formulas and citations` |
| **`deep`** | `/academic-humanizer deep-rewrite Introduction and Conclusion without adding new claims` |
| **`email` / `chat`** | `/academic-humanizer tighten this reviewer response email (genre email)` |

---

## Optional `--neural` Classifiers

Requires `pip install -r requirements-neural.txt` (`transformers>=4.48` for ModernBERT).

| Language | Key (`--models`) | Hugging Face Model | Notes |
| --- | --- | --- | --- |
| **RU** | `bert` *(default)* | `toiletsandpaper/russian-ai-text-detector-bert` | Fast modern RU LLM detector |
| **RU** | `mini-frida` *(default)* | `toiletsandpaper/russian-ai-text-detector-mini-frida` | Compact `aiw-ru` classifier |
| **RU** | `modernbert` *(default)* | `toiletsandpaper/russian-ai-text-detector-modernbert` | `RuModernBERT-small`, long context (up to 2048 tok in script) |
| **RU** | `ruatd` *(optional)* | `orzhan/ruroberta-ruatd-binary` | Legacy RuATD model (opt-in via `--models ruatd`) |
| **EN** | `modernbert` *(default)* | `rasbt/ai-text-detector-modernbert` | `ModernBERT-base` (Apache-2.0) |
| **EN** | `fakespot` *(default)* | `fakespot-ai/roberta-base-ai-text-detection-v1` | RoBERTa EN detector |

> **Note on EN `--neural`:** English neural AI detectors have a high false-positive rate on short (<100 words) or dense academic abstracts. Treat both neural scores and the 0–100 heuristic score as diagnostics, never as a target or guarantee.

---

## Credits & Ethics (MIT)

Synthesizes ideas and patterns from MIT-licensed open-source projects and community guidelines:
- [blader/humanizer](https://github.com/blader/humanizer)
- [ilyautov/humanizer-ru](https://github.com/ilyautov/humanizer-ru)
- [smixs/humanizer-ru](https://github.com/smixs/humanizer-ru)
- [AIScientists-Dev/academic-humanizer](https://github.com/AIScientists-Dev/academic-humanizer)
- [conorbronsdon/avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing)
- [isatimur/de-slop](https://github.com/isatimur/de-slop)
- [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing)

Built for clear, honest scholarly and professional writing – never for fabricating scientific results, citations, or BibTeX entries.
