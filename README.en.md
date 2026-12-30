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
  - **Rhythm & punctuation:** burstiness CV, `MATTR` lexical diversity, forced triads, formulaic mini-conclusions, anti-staccato detection (disabled in `chat`), repeated sentence openers, overlong clause-stacked sentences, and zero-tolerance em-dash (`—` U+2014) ban.
  - **Optional `--neural`, `--curvature` & `--binoculars`:** local classifiers for RU (`bert`, `mini-frida`, `modernbert`; optional `ruatd`) and EN RAID-trained models (`modernbert-raid`, `e5-raid`; optional `desklib`, `radar`, `fakespot`, `rasbt`), plus zero-shot Fast-DetectGPT curvature, Lastde (ICLR 2025) cosine MDE, Binoculars (ICML 2024), and black-box curvature (`Qwen/Qwen2.5-0.5B` + `0.5B-Instruct`).
- **CLI automation & safe DOCX patching:** `--json` (with `para_findings`, `fact_lock_diff`, `strict_failed`) and `--strict` on both scanners and `check_docx_preservation.py`; zero-dep [`scripts/docx_patch.py`](scripts/docx_patch.py) (`extract`/`apply`) protecting formulas, footnotes, hyperlinks, fields, bookmarks, tables, SDTs, and `xmlns:*` (`mc:Ignorable`).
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

Optional dependencies (only required if you pass `--neural`, `--curvature`, or `--binoculars`):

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

# Optional local neural + Fast-DetectGPT/Lastde/Binoculars audit (add --allow-download on first run)
python scripts/audit_style_en.py --input paper.tex --compare paper_v2.tex --neural --binoculars --json --strict --allow-download

# Safe zero-dependency DOCX extract/apply patcher (skips math, footnotes, links, tables, SDTs; preserves xmlns:*)
python scripts/docx_patch.py extract --input paper.docx --out paras.json
python scripts/docx_patch.py apply --input paper.docx --patch patch.json --out paper_v2.docx

# Verify DOCX / LaTeX integrity (add --no-gost for IEEE/ACM/Nature templates; --strict fails on warnings)
python scripts/check_docx_preservation.py --before paper.docx --after paper_v2.docx --no-gost --strict
python scripts/check_latex_preservation.py --before paper.tex --after paper_edited.tex --no-gost
```

Sample output (EN):

```text
==================== BEFORE -> AFTER (en_before.txt -> en_after.txt) ====================
  Cleanliness (0-100):        35 -> 100 (+65)
  AI signals/patterns:        26 -> 0
  Em-dashes — (U+2014):       4 -> 0
  Burstiness CV:              0.27 -> 0.24
  Fact Lock (citations, years, decimals, %, sci, N=, refs, author-year, units, URLs, code, quotes, qualifiers):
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

## Optional `--neural` Classifiers & `--curvature` (Fast-DetectGPT)

Requires `pip install -r requirements-neural.txt` (`transformers>=5.0` for ModernBERT `TokenizersBackend`).

| Language | Mode / Key | Hugging Face Model | HF License | Notes |
| --- | --- | --- | --- | --- |
| **RU** | `--neural`: `bert` *(default)* | `toiletsandpaper/russian-ai-text-detector-bert` | MIT | Fast modern RU LLM detector (`LLMTrace`) |
| **RU** | `--neural`: `mini-frida` *(default)* | `toiletsandpaper/russian-ai-text-detector-mini-frida` | MIT | Compact `aiw-ru` classifier (`LLMTrace`) |
| **RU** | `--neural`: `modernbert` *(default)* | `toiletsandpaper/russian-ai-text-detector-modernbert` | Apache-2.0 | `RuModernBERT-small`, long context (up to 2048 tok in script), low FP |
| **RU** | `--neural`: `ruatd` *(optional)* | `orzhan/ruroberta-ruatd-binary` | unspecified | Legacy RuATD model (opt-in via `--models ruatd`) |
| **EN** | `--neural`: `modernbert-raid` *(default)* | `GeorgeDrayson/modernbert-ai-detection-raid-mage` | Apache-2.0 | `ModernBERT` 8k trained on **RAID + MAGE** (low FP on academic EN) |
| **EN** | `--neural`: `e5-raid` *(default)* | `MayZhou/e5-small-lora-ai-generated-detector` | MIT | Lightweight `e5-small` (127 MB) trained on **RAID**, fast on CPU |
| **EN** | `--neural`: `desklib` *(optional)* | `desklib/ai-text-detector-academic-v1.01` | MIT | Academic `DeBERTa-v3-large` (768-tok window, opt-in via `--models modernbert-raid,desklib`) |
| **EN** | `--neural`: `radar` *(optional)* | `TrustSafeAI/RADAR-Vicuna-7B` | unspecified | Adversarial `RoBERTa-large` trained against paraphrasers (`--models radar`) |
| **EN** | `--neural`: `fakespot`, `rasbt` *(optional)* | `fakespot-ai/...`, `rasbt/ai-text-detector-modernbert` | Apache-2.0 | Additional opt-in classifiers via `--models` |
| **RU + EN** | `--curvature` *(zero-shot)* | `Qwen/Qwen2.5-0.5B` *(default)* | Apache-2.0 | **Fast-DetectGPT + Lastde (ICLR 2025)**: curvature, perplexity & cosine MDE |
| **RU + EN** | `--binoculars` *(zero-shot)* | `Qwen/Qwen2.5-0.5B` + `0.5B-Instruct` | Apache-2.0 | **Binoculars (ICML 2024)** `PPL(Instruct)/H(P_Base,P_Instruct)` + black-box Fast-DetectGPT |

> **Licenses:** This repository's MIT license covers its code, prompts, and documentation only. No model weights are bundled; optional models downloaded via `--allow-download` are governed by their own Hugging Face licenses (all default models are MIT / Apache-2.0).

> **Note:** On very short excerpts (<100 words), English neural detectors still over-flag; on full paragraphs/sections (150+ words), `modernbert-raid` keeps false positives low. Pair `--neural` with `--curvature` (`curv ↓`, `PPL ↑` in `--compare`) and always treat scores as diagnostics, never as a target or guarantee.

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
