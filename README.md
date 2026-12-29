# academic-humanizer-ru

**[Русский](README.md) | [English](README.en.md) | [llms.txt](llms.txt)**

[![CI](https://github.com/GriGkos/academic-humanizer-ru/actions/workflows/ci.yml/badge.svg)](https://github.com/GriGkos/academic-humanizer-ru/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](scripts/audit_style_ru.py)
[![Zero Dependencies Core](https://img.shields.io/badge/Core-Zero%20Dependencies-2ea44f)](scripts/audit_style_ru.py)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-7c3aed)](SKILL.md)

**`academic-humanizer-ru`** – открытый агентский скилл и офлайн-инструментарий (чистый Python 3.10+ stdlib, ноль обязательных зависимостей) для диагностики и естественной редактуры:
- **русских** и **английских** научных, учебных и технических текстов (`article`, `thesis`, `report`) в **Word (`.docx` с OMML-формулами)**, **LaTeX (`.tex`)**, **Markdown** и тексте;
- **переписки** на RU и EN (`email`, `chat`): писем научруку, рецензентам, кафедре, коллегам и рабочих чатов.

Убирает машинный стиль, канцелярит, кальки и шаблонные обороты, **не дописывая факты и не ломая формулы, кванторы, оговорки, таблицы, сноски и ссылки (Fact Lock)**.

---

## Что нового в двуязычном обновлении

- **Ленивая модульная структура:** короткое ядро [SKILL.md](SKILL.md) подгружает только нужный справочник (`russian-academic-style.md`, `english-academic-style.md` или `correspondence-style.md`).
- **Английский научный сканер [`scripts/audit_style_en.py`](scripts/audit_style_en.py)** и справочник [`references/english-academic-style.md`](references/english-academic-style.md) (claim–evidence discipline, структурные AI-паттерны, `-ing` хвосты, copula avoidance, em-dash ban, сохранение научного `we`/пассива/хеджей).
- **Переписка (`--genre email | chat`):** [`references/correspondence-style.md`](references/correspondence-style.md) (решение/просьба в первой строке, ясность срока и условий, сохранение вежливости в письмах и живого регистра в чатах).
- **Усиленный Fact Lock ([`scripts/audit_common.py`](scripts/audit_common.py)):** ловит не только *пропавшие*, но и **добавленные** ссылки/годы/`%`/десятичные/единицы/URL/инлайн-код/цитаты, а также изменения **математических и модальных оговорок** (RU и EN).
- **Расширенная гигиена:** помимо `ZWSP`/`SHY`/`U+2011` и гомоглифов отслеживает `U+202F` (NNBSP), bidi-метки/изоляторы и невидимые разделители цитат ChatGPT (`U+E200..U+E204`), плюс анти-*staccato* и повторы начал предложений.
- **Контракт и триаж:** `no-op` / идемпотентность, лимит 2 прохода, `REWORDABLE` против `HOLLOW`, `Never inject these`, запрет выдумывать BibTeX и конвертировать PDF в Word/Doc, Outline-тест, триаж `CRITICAL → MAJOR → MINOR → SUGGESTION`, холодная вычитка (свежий субагент) и компактный блок `Verification`.
- **Сохранены все ГОСТ-проверки:** нулевая терпимость к `—` (`U+2014`), чёрно-белые `.docx`/`.tex` таблицы и заголовки без синих `Heading 1/2`, заливок и `tcolorbox`/callout-блоков.

---

## Быстрая установка

```bash
# Через skills CLI (Antigravity, Claude Code, Codex, Cursor, Gemini CLI)
npx skills add GriGkos/academic-humanizer-ru

# Вручную (например, для Antigravity глобально)
git clone https://github.com/GriGkos/academic-humanizer-ru.git ~/.gemini/config/skills/academic-humanizer-ru
```

Опциональные зависимости только для `--neural` (русские и английские нейроклассификаторы):

```bash
pip install -r requirements-neural.txt
```

---

## Быстрый старт (офлайн CLI)

```bash
# Русский пример (оценка 0-100, кальки, длинные тире, гомоглиф, ZWSP, Fact Lock)
python scripts/audit_style_ru.py --input examples/before.txt --compare examples/after.txt --genre article

# Английский пример (строгий Fact Lock 1:1, AI-лексика, em-dash, U+202F, U+E200, гомоглиф)
python scripts/audit_style_en.py --input examples/en_before.txt --compare examples/en_after.txt --genre article

# Аудит с профилем диплома / письма / чата
python scripts/audit_style_ru.py --input chapter1.docx --genre thesis
python scripts/audit_style_ru.py --input mail.txt --genre email
python scripts/audit_style_en.py --input reply.txt --genre chat

# Проверка сохранности OMML-формул, сносок, рисунков, таблиц и ГОСТ-оформления
python scripts/check_docx_preservation.py --before paper.docx --after paper_v2.docx
python scripts/check_latex_preservation.py --before paper.tex --after paper_edited.tex
```

*(Примечание по `examples/after.txt` см. в [examples/README.md](examples/README.md).)*

---

## Структура репозитория

```text
academic-humanizer-ru/
├── SKILL.md                             # Короткое ядро, режимы, контракт, ленивая маршрутизация
├── README.md / README.en.md             # Документация (RU / EN)
├── llms.txt                             # Машиночитаемое описание
├── LICENSE                              # MIT
├── requirements-neural.txt              # Опциональные зависимости для --neural (RU и EN)
├── agents/openai.yaml                   # Метаданные для совместимых клиентов
├── examples/
│   ├── README.md                        # Пояснение к RU (с авторским контекстом) и EN (строгий Fact Lock)
│   ├── before.txt / after.txt           # RU пример
│   └── en_before.txt / en_after.txt     # EN пример
├── references/
│   ├── russian-academic-style.md        # RU академический стиль, ГОСТ, Outline-тест, анти-staccato
│   ├── english-academic-style.md        # EN академический стиль, claim-evidence, структурные паттерны
│   ├── correspondence-style.md          # Письма (email) и чаты (chat) на RU и EN
│   ├── math-integrity.md                # Неприкосновенность математики и кванторов (RU + EN)
│   ├── docx-workflow.md                 # Безопасная XML-правка .docx + Word COM -> PDF
│   └── latex-workflow.md                # Безопасная редактура .tex и сборка
├── scripts/
│   ├── audit_common.py                  # Общее stdlib-ядро: Fact Lock, оговорки, гигиена, ритм, --neural
│   ├── audit_style_ru.py                # RU-сканер + опциональный --neural (bert, mini-frida, modernbert; ruatd)
│   ├── audit_style_en.py                # EN-сканер + опциональный --neural (modernbert, fakespot)
│   ├── check_docx_preservation.py       # Проверка OMML, сносок, таблиц, заголовков и гигиены .docx
│   └── check_latex_preservation.py      # Проверка формул, кода, ссылок и баланса скобок в .tex
└── tests/
    └── test_scripts.py                  # Автотесты (CI на Python 3.10 и 3.12)
```

## Источники, вдохновение и лицензии (MIT)

Переработанные идеи и правила опираются на открытые проекты под лицензией MIT и общественное руководство:
- [blader/humanizer](https://github.com/blader/humanizer) (структурные AI-паттерны EN, правило §26 для переписки)
- [ilyautov/humanizer-ru](https://github.com/ilyautov/humanizer-ru) (RU-маркеры, Fact Lock, невидимые следы `U+202F`/`U+E200..U+E204`, анти-*staccato*, регистр деловой переписки, заметка о стерильности)
- [smixs/humanizer-ru](https://github.com/smixs/humanizer-ru) (Outline-тест, разделитель чистовик/отчёт)
- [AIScientists-Dev/academic-humanizer](https://github.com/AIScientists-Dev/academic-humanizer) (claim–evidence discipline, сохранение научного голоса EN)
- [conorbronsdon/avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing) (Editing Contract, `Never inject these`, `no-op`, лимит 2 прохода, `Verification`-сводка)
- [isatimur/de-slop](https://github.com/isatimur/de-slop) (`REWORDABLE` против `HOLLOW`, защита оговорок об отсутствии источника)
- [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing)

Оценка 0–100 и локальные нейроклассификаторы служат диагностикой естественности текста, а не гарантией прохождения коммерческих систем антиплагиата.
