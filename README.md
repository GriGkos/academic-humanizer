# academic-humanizer

**[Русский](README.md) | [English](README.en.md) | [llms.txt](llms.txt)**

[![CI](https://github.com/GriGkos/academic-humanizer/actions/workflows/ci.yml/badge.svg)](https://github.com/GriGkos/academic-humanizer/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](scripts/audit_style_ru.py)
[![Zero Dependencies Core](https://img.shields.io/badge/Core-Zero%20Dependencies-2ea44f)](scripts/audit_common.py)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex%20%7C%20Cursor-7c3aed)](SKILL.md)

**`academic-humanizer`** – открытый агентский скилл и офлайн-инструментарий (чистый Python 3.10+ stdlib, ноль обязательных зависимостей) для диагностики и естественной редактуры:

- **русских и английских научных, учебных и технических текстов** (`article`, `thesis`, `report`): статей ВАК/РИНЦ, IEEE/ACM, диссертаций, ВКР, курсовых, рефератов и инженерных отчётов в **Word (`.docx` с OMML-формулами)**, **LaTeX (`.tex`)**, **Markdown** и тексте;
- **деловой и рабочей переписки на RU и EN** (`email`, `chat`): писем научруку, рецензентам, кафедре и коллегам, а также коротких ответов в мессенджерах.

Убирает машинный «ИИ-пластик», канцелярит, переводные кальки и шаблонные обороты, **не дописывая факты и не ломая формулы, кванторы, оговорки, таблицы, сноски и ссылки (Fact Lock)**.

---

## Чем отличается от `blader/humanizer` и `ilyautov/humanizer-ru`

| Критерий | `blader/humanizer` | `ilyautov/humanizer-ru` | **`academic-humanizer`** |
| --- | --- | --- | --- |
| Языки и домены | Английская проза / Wikipedia | Общий русский текст, бизнес | **RU + EN научные/технические тексты + письма и чаты (`article`, `thesis`, `report`, `email`, `chat`)** |
| Модульная маршрутизация (`SKILL.md`) | Единый файл | Единый файл | **Ленивая загрузка только нужного справочника + контракт `no-op` / `REWORDABLE` vs `HOLLOW`** |
| Двусторонний Fact Lock | Нет | Базовый | **Ловит пропавшие И добавленные ссылки (вкл. `\cite{}`), годы, `%`, десятичные, единицы, URL, код, цитаты и оговорки** |
| Word `.docx` с OMML и ГОСТ | Нет | Нет | **Безопасная XML-правка + `check_docx_preservation.py` (структурный XML `m:oMath`, сноски, таблицы, чёрно-белый ГОСТ / `--no-gost`)** |
| LaTeX `.tex` | Нет | Нет | **`check_latex_preservation.py` (формулы, `verbatim`/`minted`, `%`-комментарии, баланс `{}` и `\begin/\end`)** |
| Математическая строгость | Нет | Частично | **RU + EN таблицы неэквивалентных пар (`references/math-integrity.md`)** |
| Невидимые следы и гигиена | Нет | Да | **`ZWSP`, `SHY`, `U+2011`, `U+202F`, bidi, `U+E200..U+E204`, гомоглифы, утечки LaTeX, ноль `—` (`U+2014`)** |
| Локальные нейроклассификаторы и zero-shot | Нет | Нет | **Опционально `--neural` (RU `bert`, `mini-frida`, `modernbert`; EN RAID `modernbert-raid`, `e5-raid`, опц. `desklib`/`radar`) + `--curvature` (Fast-DetectGPT, Lastde) + `--binoculars`** |
| Зависимости базовых скриптов | – | `razdel`, `pymorphy3` | **Ноль сторонних зависимостей (чистый Python 3.10+ stdlib)** |

---

## Быстрая установка

### 1. Через `skills` CLI (Antigravity, Claude Code, Codex, Cursor, Gemini CLI)

```bash
npx skills add GriGkos/academic-humanizer
```

### 2. Через `git clone` (вручную)

```bash
# Универсальный путь (Codex / Antigravity workspace .agents/skills/)
git clone https://github.com/GriGkos/academic-humanizer.git ~/.agents/skills/academic-humanizer

# Для Claude Code
git clone https://github.com/GriGkos/academic-humanizer.git ~/.claude/skills/academic-humanizer

# Для Antigravity (глобально)
git clone https://github.com/GriGkos/academic-humanizer.git ~/.gemini/config/skills/academic-humanizer
```

Опциональные зависимости (нужны **только** при запуске с `--neural`, `--curvature` или `--binoculars`):

```bash
pip install -r requirements-neural.txt
```

---

## Быстрый старт (CLI – работает офлайн из коробки)

Попробуйте сразу на встроенных примерах из `examples/`:

```bash
# Русский научный пример (штампы, кальки, длинные тире, гомоглиф, ZWSP, Fact Lock)
python scripts/audit_style_ru.py --input examples/before.txt --compare examples/after.txt --genre article

# Английский научный пример (строгий 1:1 Fact Lock, AI-лексика, U+202F, U+E200, гомоглиф)
python scripts/audit_style_en.py --input examples/en_before.txt --compare examples/en_after.txt --genre article
```

Фрагмент реального вывода (RU):

```text
==================== СРАВНЕНИЕ ДО -> ПОСЛЕ (before.txt -> after.txt) ====================
  Оценка чистоты (0-100):     36 -> 100 (+64)
  Штампы/кальки/цепочки:      20 -> 0
  Длинные тире — (U+2014):    3 -> 0
  Burstiness CV:              0.39 -> 0.33
  Fact Lock (ссылки, годы, десятичные, %, экспон., N=, Табл./Рис., автор-год, ед., URL, код, цитаты, оговорки):
    [OK] Все ссылки (2), годы (1), % (1) и десятичные (1) сохранены.
```

Фрагмент реального вывода (EN):

```text
==================== BEFORE -> AFTER (en_before.txt -> en_after.txt) ====================
  Cleanliness (0-100):        35 -> 100 (+65)
  AI signals/patterns:        26 -> 0
  Em-dashes — (U+2014):       4 -> 0
  Burstiness CV:              0.27 -> 0.24
  Fact Lock (citations, years, decimals, %, sci, N=, refs, author-year, units, URLs, code, quotes, qualifiers):
    [OK] All citations (2), years (1), % (1), and decimals (2) preserved.
```

*(Пояснение по авторскому контексту в `examples/after.txt` см. в [examples/README.md](examples/README.md).)*

### Основные команды

```bash
# Аудит статьи/ВКР/отчёта/письма/чата (article | thesis | report | email | chat)
python scripts/audit_style_ru.py --input paper.docx --genre article
python scripts/audit_style_ru.py --input letter.txt --genre email
python scripts/audit_style_en.py --input reply.txt --genre chat

# Сравнение ДО -> ПОСЛЕ + локальные нейроклассификаторы, Fast-DetectGPT/Lastde и Binoculars (при первом запуске добавь --allow-download)
python scripts/audit_style_ru.py --input paper.docx --compare paper_v2.docx --neural --binoculars --allow-download
python scripts/audit_style_en.py --input paper.tex --compare paper_v2.tex --neural --binoculars --json --strict --allow-download

# Безопасное извлечение и патч простых абзацев .docx (защищает формулы, сноски, ссылки, таблицы, SDT, xmlns:*)
python scripts/docx_patch.py extract --input paper.docx --out paras.json
python scripts/docx_patch.py apply --input paper.docx --patch patch.json --out paper_v2.docx

# Сохранность OMML-формул (структурный XML + текст), сносок, концевых сносок, рисунков, таблиц и ГОСТ-гигиены (.docx)
python scripts/check_docx_preservation.py --before paper.docx --after paper_v2.docx --strict
# Для зарубежных шаблонов (IEEE, ACM, Nature), где допускается цветное оформление:
python scripts/check_docx_preservation.py --before paper.docx --after paper_v2.docx --no-gost

# Сохранность формул, кода, ссылок и баланса скобок в LaTeX (.tex)
python scripts/check_latex_preservation.py --before paper.tex --after paper_edited.tex
```

---

## Как вызывать в AI-агенте

| Режим | Пример запроса |
| --- | --- |
| **`audit`** (диагностика без правки) | `/academic-humanizer проверь article.docx в режиме audit с --neural` |
| **`review`** (разбор + варианты) | `/academic-humanizer оцени chapter2.tex в режиме review, покажи штампы и варианты правок` |
| **`edit`** (точечная редактура) | `/academic-humanizer отредактируй paper.docx в режиме edit, сохрани формулы и сделай paper_edited.docx` |
| **`deep`** (пересборка разделов) | `/academic-humanizer перепиши Введение и Заключение в режиме deep: убери абзац-оглавление и конспектный список` |
| **`email` / `chat`** (переписка) | `/academic-humanizer поправь это письмо научруку (жанр email): суть в первую строку, без канцелярита` |

### Использование в веб-чатах (ChatGPT / Claude / DeepSeek / GigaChat)

Если работаешь без агентского CLI, вставь этот компактный промпт перед текстом:

```text
Отредактируй мой научный текст за 1–2 прохода без выдумывания фактов:
1) Убери ИИ-штампы («в современном мире», «играет ключевую роль», «важно отметить»), канцелярит,
   отглагольные/родительные цепочки, английские кальки («глубоко погрузиться», «ландшафт», «критически важно»),
   избегание связок («выступает в качестве») и деепричастные «хвосты»-обобщения.
   НЕ используй длинные тире — (U+2014) вообще: заменяй их запятой, двоеточием, точкой с запятой
   или двумя предложениями (где тире обязательно по грамматике/ГОСТ, ставь только короткое – U+2013).
2) Холодная самокритика: проверь, что ещё выдаёт ИИ (одинаковая длина предложений, мини-вывод в конце
   каждого абзаца, «абзац-оглавление», конспектное заключение, рубленый staccato-ритм) – исправь.
3) Живой голос + Fact Lock: чередуй короткие тезисы (7–13 слов) и развёрнутые фразы (20–32 слова).
   НЕ добавляй новых фактов и НЕ меняй формулы, кванторы, оговорки («может», «не более», «локально»),
   числа, единицы, годы, проценты и ссылки [N]. Пустые места пометь как [HOLLOW].
   Сначала выдай готовый текст, затем после --- краткий список изменений.
```

---

## Локальные нейроклассификаторы (`--neural`) и Fast-DetectGPT (`--curvature`)

Оба флага опциональны и работают на CPU или GPU после однократного кэширования моделей (`--allow-download`). Для ModernBERT используется расширенное окно до 2048 токенов (требуется `transformers>=5.0` из-за `TokenizersBackend`); на старых версиях `transformers` ModernBERT мягко пропускается, а `bert` и `mini-frida` продолжают работать.

| Язык | Режим / ключ | Модель на Hugging Face | Лицензия HF | Роль |
| --- | --- | --- | --- | --- |
| **RU** | `--neural`: `bert` *(default)* | `toiletsandpaper/russian-ai-text-detector-bert` | MIT | Быстрый детектор современных LLM (`LLMTrace`) |
| **RU** | `--neural`: `mini-frida` *(default)* | `toiletsandpaper/russian-ai-text-detector-mini-frida` | MIT | Компактный детектор линейки `aiw-ru` (`LLMTrace`) |
| **RU** | `--neural`: `modernbert` *(default)* | `toiletsandpaper/russian-ai-text-detector-modernbert` | Apache-2.0 | `RuModernBERT-small`, 8k контекст, низкий FP (лучшая RU-модель для CPU) |
| **RU** | `--neural`: `ruatd` *(опция)* | `orzhan/ruroberta-ruatd-binary` | не указана | Старый бенчмарк RuATD (включается вручную через `--models ruatd`) |
| **EN** | `--neural`: `modernbert-raid` *(default)* | `GeorgeDrayson/modernbert-ai-detection-raid-mage` | Apache-2.0 | `ModernBERT` 8k, обучена на **RAID + MAGE** (низкий FP на научном EN) |
| **EN** | `--neural`: `e5-raid` *(default)* | `MayZhou/e5-small-lora-ai-generated-detector` | MIT | Лёгкий `e5-small` (127 МБ) на **RAID**, быстрый второй голос на CPU |
| **EN** | `--neural`: `desklib` *(опция)* | `desklib/ai-text-detector-academic-v1.01` | MIT | `DeBERTa-v3-large` (академический EN, окно 768 tok; `--models modernbert-raid,desklib`) |
| **EN** | `--neural`: `radar` *(опция)* | `TrustSafeAI/RADAR-Vicuna-7B` | не указана | `RoBERTa-large` (IBM), обучена против перефразировщиков (`--models radar`) |
| **EN** | `--neural`: `fakespot`, `rasbt` *(опция)* | `fakespot-ai/...`, `rasbt/ai-text-detector-modernbert` | Apache-2.0 | Дополнительные модели (включаются вручную через `--models`) |
| **RU + EN** | `--curvature` *(zero-shot)* | `Qwen/Qwen2.5-0.5B` *(по умолчанию)* | Apache-2.0 | **Fast-DetectGPT + Lastde (ICLR 2025)**: кривизна условных вероятностей, перплексия и косинусная MDE |
| **RU + EN** | `--binoculars` *(zero-shot)* | `Qwen/Qwen2.5-0.5B` + `0.5B-Instruct` | Apache-2.0 | **Binoculars (ICML 2024)** `PPL(Instruct)/H(P_Base,P_Instruct)` + бесплатный black-box Fast-DetectGPT |

> **Лицензии:** лицензия MIT этого репозитория распространяется только на код, промпты и документацию. Веса моделей в репозитории не хранятся – при использовании `--allow-download` они скачиваются с Hugging Face на условиях собственных лицензий моделей (все дефолтные модели – MIT / Apache-2.0).

> **Как читать `--curvature` / `--binoculars`:** при сравнении `--compare` падение кривизны (`curv ↓`, `BB-curv ↓`), более отрицательный `Lastde`, рост перплексии (`PPL ↑`) и `Binoculars ↑` независимо от BERT-классификаторов показывают, что текст стал менее «предсказуемо-машинным». Также сканеры считают `MATTR`, forced triads и формульные мини-выводы, поддерживают `--json` и `--strict`.
> **Оговорка по EN `--neural`:** на сверхкоротких фрагментах (<100 слов) англоязычные детекторы всё равно склонны завышать `P(AI)` – на нормальных разделах (150+ слов) `modernbert-raid` даёт низкий FP. Ориентируйся прежде всего на детерминированный аудит, Fact Lock и живую вычитку.

---

## Частые вопросы (FAQ)

**Как убрать ИИ-стиль из статьи ВАК/РИНЦ или ВКР без поломки формул в Word?**
Не перезаписывай `paragraph.text` в `python-docx` – это стирает узлы `m:oMath` и сноски. Правь через XML по регламенту [references/docx-workflow.md](references/docx-workflow.md) и проверяй результат через `scripts/check_docx_preservation.py` (сравнивает структурный XML формул, включая степени, индексы и дроби).

**Как починить ложные срабатывания Антиплагиата на «маскировку текста»?**
Скрипты автоматически находят невидимые символы (`ZWSP U+200B`, `SHY U+00AD`, `U+2011`, `NNBSP U+202F`, bidi-метки и скрытые маркеры цитат ChatGPT `U+E200..U+E204`), смешанные кириллица+латиница гомоглифы внутри слов (вроде `модeль` или `oна`) и служебные метаданные `generated by python-docx`.

**Нужны ли GPU и интернет?**
Нет. Оценка чистоты `0–100`, поиск калек/гомоглифов, двусторонний Fact Lock, проверки `.docx` и `.tex` работают **полностью офлайн на чистом Python 3.10+** за доли секунды. Флаг `--neural` опционален.

**Гарантирует ли скилл прохождение коммерческого Антиплагиата?**
Нет и не должен: цель – качественный, строгий, живой научный и деловой язык без машинного шума. Оценка `0–100` (не самоцель!) и локальные нейроклассификаторы служат диагностикой проблемных абзацев.

---

## Структура репозитория

```text
academic-humanizer/
├── SKILL.md                             # Короткое ядро: ленивый роутер, контракт, режимы, Verification
├── README.md / README.en.md             # Документация (RU / EN)
├── llms.txt                             # Машиночитаемое описание
├── LICENSE                              # MIT
├── requirements-neural.txt              # Опциональные зависимости только для --neural
├── agents/openai.yaml                   # Метаданные для совместимых AI-клиентов
├── examples/
│   ├── README.md                        # Пояснение к RU (с авторским контекстом) и EN (строгий Fact Lock)
│   ├── before.txt / after.txt           # RU научный пример
│   └── en_before.txt / en_after.txt     # EN научный пример
├── references/
│   ├── russian-academic-style.md        # RU академический стиль, ГОСТ, термины, Outline-тест, анти-staccato
│   ├── english-academic-style.md        # EN академический стиль, claim-evidence, структурные паттерны
│   ├── correspondence-style.md          # Письма (email) и чаты (chat) на RU и EN
│   ├── math-integrity.md                # Неприкосновенность математики и кванторов (RU + EN)
│   ├── docx-workflow.md                 # Безопасная XML-правка .docx + Word COM -> PDF
│   └── latex-workflow.md                # Безопасная редактура .tex и сборка
├── scripts/
│   ├── audit_common.py                  # Общее stdlib-ядро: Fact Lock, оговорки, гигиена, ритм, MATTR, --neural, Lastde, Binoculars
│   ├── audit_style_ru.py                # RU-сканер + --neural/--curvature/--binoculars/--json/--strict
│   ├── audit_style_en.py                # EN-сканер + --neural/--curvature/--binoculars/--json/--strict
│   ├── docx_patch.py                    # Безопасный zero-dep extract/apply патчер простых абзацев .docx
│   ├── check_docx_preservation.py       # Контроль OMML (XML), сносок/концевых сносок, таблиц, ГОСТ и --strict .docx
│   └── check_latex_preservation.py      # Контроль формул, кода/\verb, ссылок и баланса скобок .tex
└── tests/
    └── test_scripts.py                  # Автотесты (CI на Python 3.10 и 3.12)
```

---

## Благодарности и источники (MIT)

В основу таксономии паттернов и контракта редактуры легли идеи открытых MIT-проектов и руководств сообщества:
- [blader/humanizer](https://github.com/blader/humanizer)
- [ilyautov/humanizer-ru](https://github.com/ilyautov/humanizer-ru)
- [smixs/humanizer-ru](https://github.com/smixs/humanizer-ru)
- [AIScientists-Dev/academic-humanizer](https://github.com/AIScientists-Dev/academic-humanizer)
- [conorbronsdon/avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing)
- [isatimur/de-slop](https://github.com/isatimur/de-slop)
- [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing)
