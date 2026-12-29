#!/usr/bin/env python3
"""Style, AI-pattern, hygiene & Fact Lock auditor for Russian texts (.docx, .tex, .md, .txt).

Supports academic genres (article, thesis, report) and correspondence (email, chat).
Runs two complementary passes:
  1. Fast zero-dependency deterministic audit (0-100 cleanliness score):
     - Russian AI patterns (content inflation, EN->RU calques, copula avoidance,
       trailing participial summaries, bureaucracy, verbal-noun & genitive chains,
       negative parallelisms, outline paragraphs, chatbot artifacts, vague attributions,
       over-claiming, empty intensifiers, email clichés);
     - Math-aware punctuation & rhythm metrics (zero-tolerance em-dash U+2014, textual
       en-dash density, non-math parentheses density, burstiness CV, staccato runs,
       repeated paragraph/sentence openers, overlong clause-stacked sentences);
     - Antiplagiat hygiene (invisible chars incl. U+202F, bidi & ChatGPT U+E200..U+E204,
       mixed Cyrillic/Latin homoglyphs, U+2011, double spaces, stray LaTeX leaks);
     - Extended Fact Lock diff (lost AND added citations/years/decimals/%/units/URLs/code/
       quotes, plus math & certainty qualifiers) when --compare is used.
  2. Optional --neural pass using locally cached Russian classifiers (bert, mini-frida, modernbert; optional ruatd).
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_common import (  # noqa: E402
    GENRES,
    LATEX_LEAK_RE,
    Section,
    count_long_sentences,
    count_repeated_sent_openers,
    count_staccato_runs,
    extract_facts,
    find_homoglyphs,
    find_invisible,
    load_document,
    print_fact_lock_diff,
    run_fast_detect_audit,
    run_neural_audit as _run_neural_audit,
    sent_word_counts,
    strip_tex_comments_and_code,
)

# (category, regex, weight)
AI_PATTERNS: list[tuple[str, re.Pattern[str], float]] = [
    ("вводная-пустышка", re.compile(
        r"\b(?:важно отметить|следует подчеркнуть|стоит отметить|необходимо отметить|следует отметить|нельзя не отметить|несомненно,?\s+что)\b", re.I
    ), 1.5),
    ("штамп-вывод", re.compile(
        r"\b(?:таким образом,?\s+можно сделать вывод|подводя итог(?:и)?|провед[её]нн\w+\s+(?:исследование|рассмотрение|анализ)\s+позволяет\s+(?:сделать|подвести)|дальнейшие исследования откроют новые горизонты)\b", re.I
    ), 2.2),
    ("псевдозначимость", re.compile(
        r"\b(?:в современном мире|на сегодняшний день|в современных условиях|имеет первостепенное значение|играет (?:ключевую|важнейшую|решающую) роль|фундаментальное значение|мощный инструмент|уникальн\w+\s+(?:возможност\w+|методологическ\w+)|исключительно актуальн\w+|ключевая веха)\b", re.I
    ), 2.0),
    ("англ-калька", re.compile(
        r"\b(?:глубоко погрузиться|ландшафт исследований|цифров\w+\s+ландшафт|проливает свет на|служит свидетельством|навигаци\w+\s+по\s+сложност|бесшовн\w+\s+интеграци|критически важно|выходит далеко за рамки|невозможно переоценить|переоценить сложно|привносит ясность|в конечном сч[её]те|в конце концов)\b", re.I
    ), 1.8),
    ("избегание-связки", re.compile(
        r"\b(?:выступает в качестве|служит инструментом|является одним из основных инструментов|представляет собой\s+(?:мощный|уникальный|ключевой|важный|методологическ\w+)|служит наглядной иллюстрацией|имеет место быть)\b", re.I
    ), 1.5),
    ("канцелярит", re.compile(
        r"\b(?:в рамках данного|в контексте данного|в целях повышения|осуществляется\s+(?:проведение|выполнение|анализ|оценка|расч[её]т)|производится\s+(?:осуществление|выполнение|проведение)|в соответствии с вышеизложенным)\b", re.I
    ), 1.5),
    ("дееприч-хвост", re.compile(
        r",\s+(?:тем самым\s+)?(?:подч[её]ркивая|обеспечивая|демонстрируя|отражая|свидетельствуя|создавая|формируя)\s+(?:важность|значимость|более глубокое|общую эффективность|комплексн\w+)[^.!?]{0,70}[.!?]", re.I
    ), 1.8),
    ("параллелизм", re.compile(
        r"\b(?:не только\b[^.!?;]{3,90}\bно и|не просто\b[^.!?;]{3,70}\bа\b|не столько\b[^.!?;]{3,70}\bсколько)\b", re.I
    ), 1.0),
    ("контраст-разрыв", re.compile(
        r"\bэто\s+не\s+[^.!?]{2,55}[.!?]\s+это\s+", re.I
    ), 1.4),
    ("абзац-оглавление", re.compile(
        r"(?:в\s+первой\s+главе|в\s+первом\s+разделе).{10,260}(?:во\s+второй\s+главе|во\s+втором\s+разделе)", re.I | re.S
    ), 2.5),
    ("артефакт-чатбота", re.compile(
        r"\b(?:ниже представлен\w*|давайте рассмотрим|надеюсь,?\s+это поможет|конечно!\s*вот|вот вариант|отличный вопрос|простыми словами|иными словами,?\s+проще говоря|грубо говоря)\b", re.I
    ), 1.6),
    ("расплывчатая-атрибуция", re.compile(
        r"\b(?:ряд исследователей отмечает|многие авторы указывают|эксперты сходятся во мнении)\b(?![^.!?]{0,60}\[\d)", re.I
    ), 1.4),
    ("пустой-усилитель", re.compile(
        r"\b(?:всесторонн\w+\s+эксперимент\w*|исчерпывающ\w+\s+анализ\w*|широк\w+\s+спектр\w+|многочисленн\w+\s+исследовани\w*)\b", re.I
    ), 1.2),
    ("избыточная-новизна", re.compile(
        r"\b(?:впервые\s+в\s+мире|насколько\s+нам\s+известно)\b", re.I
    ), 1.2),
    ("цитатный-свал", re.compile(
        r"\[\d+(?:\s*,\s*\d+){3,}\]"
    ), 0.8),
]

EMAIL_PATTERNS: list[tuple[str, re.Pattern[str], float]] = [
    ("штамп-письма", re.compile(
        r"\b(?:надеюсь,?\s+(?:это\s+письмо\s+застанет|у\s+вас\s+вс[её]\s+хорошо)|пишу\s+вам,?\s+чтобы|буду\s+рад\s+ответить\s+на\s+любые\s+вопросы|не\s+стесняйтесь\s+обращаться|с\s+нетерпением\s+жду\s+(?:вашего\s+)?ответа)\b", re.I
    ), 1.5),
]

VERBAL_NOUN_CHAIN = re.compile(
    r"(?:\b[а-яё]{5,}(?:ени[еяюям]|ани[еяюям]|ост[ьией]|аци[ияю]|изаци[ияю])\b[\s,]+){3,}",
    re.I,
)
GENITIVE_CHAIN = re.compile(
    r"(?:\b[а-яё]{5,}(?:ия|ости|ения|ания|овки|ики|оров|аров|ов|ей|ых|их)\b\s+){4,}",
    re.I,
)
DANNYI_RE = re.compile(r"\bданн(?:ый|ая|ое|ые|ого|ой|ому|ым|ых|ыми)\b", re.I)

GENRE_WEIGHTS = {
    "article": {"cliche": 1.15, "dash_limit": 4.5, "paren_limit": 3.0, "cv_target": 0.35, "staccato": True, "em_w": 2.5},
    "thesis": {"cliche": 1.00, "dash_limit": 5.5, "paren_limit": 3.8, "cv_target": 0.33, "staccato": True, "em_w": 2.5},
    "report": {"cliche": 0.90, "dash_limit": 5.5, "paren_limit": 4.0, "cv_target": 0.30, "staccato": True, "em_w": 2.5},
    "email": {"cliche": 1.10, "dash_limit": 2.5, "paren_limit": 3.0, "cv_target": 0.25, "staccato": False, "em_w": 3.0},
    "chat": {"cliche": 1.00, "dash_limit": 2.5, "paren_limit": 4.0, "cv_target": 0.00, "staccato": False, "em_w": 2.0},
}

DEFAULT_NEURAL_MODELS = [
    ("bert", "toiletsandpaper/russian-ai-text-detector-bert", None),
    ("mini-frida", "toiletsandpaper/russian-ai-text-detector-mini-frida", None),
    ("modernbert", "toiletsandpaper/russian-ai-text-detector-modernbert", None),
    ("ruatd", "orzhan/ruroberta-ruatd-binary", "ai-forever/ruRoberta-large"),
]


def count_math_aware_punctuation(paragraphs: list[str], total_chars: int) -> tuple[int, float, float]:
    """Return exact count of forbidden em-dashes (U+2014), plus textual en-dashes and non-math prose parentheses per 1000 chars."""
    em_dashes = 0
    en_dashes = 0
    prose_parens = 0
    for p in paragraphs:
        em_dashes += p.count("\u2014")
        if not p.lstrip().lower().startswith("где "):
            en_dashes += len(re.findall(r"(?<=\s)\u2013(?=\s)", p))
        for inner in re.findall(r"\(([^()]{3,140})\)", p):
            if re.match(r"^(?:рис\.|рисунок|табл\.|таблица|см\.|разд\.|гл\.|п\.|формул|\d)", inner.strip(), re.I):
                continue
            rus_words = re.findall(r"[А-Яа-яЁё]{3,}", inner)
            if len(rus_words) >= 3:
                prose_parens += 1
    k = max(total_chars / 1000.0, 0.5)
    return em_dashes, en_dashes / k, prose_parens / k


def analyze_heuristics(sections: list[Section], raw_text: str, fmt: str, genre: str) -> dict:
    gw = GENRE_WEIGHTS[genre]
    active_patterns = AI_PATTERNS + (EMAIL_PATTERNS if genre == "email" else [])
    all_paras = [(sec.title, p) for sec in sections for p in sec.paragraphs]
    plain_paras = [p for _, p in all_paras]
    all_text = "\n".join(plain_paras)
    total_chars = len(all_text)
    total_words = len(re.findall(r"[А-Яа-яЁёA-Za-z0-9]+", all_text))
    k_words = max(total_words / 1000.0, 0.3)

    all_lens = sent_word_counts(all_text)
    mean_len = statistics.mean(all_lens) if all_lens else 0.0
    std_len = statistics.pstdev(all_lens) if len(all_lens) > 1 else 0.0
    cv_len = (std_len / mean_len) if mean_len > 0 else 0.0

    para_findings = []
    cliche_totals: dict[str, int] = {}
    weighted_cliche_sum = 0.0
    staccato_total = 0
    rep_sent_openers_total = 0
    long_sents_total = 0

    for idx, (sec_title, p) in enumerate(all_paras, 1):
        score = 0.0
        reasons: list[str] = []
        for cname, pat, weight in active_patterns:
            hits = pat.findall(p)
            if hits:
                score += weight * len(hits)
                weighted_cliche_sum += weight * len(hits)
                cliche_totals[cname] = cliche_totals.get(cname, 0) + len(hits)
                reasons.append(f"{cname} ({len(hits)})")
        vn_hits = VERBAL_NOUN_CHAIN.findall(p)
        if vn_hits:
            score += 1.0 * len(vn_hits)
            weighted_cliche_sum += 0.9 * len(vn_hits)
            cliche_totals["отглагольная-цепочка"] = cliche_totals.get("отглагольная-цепочка", 0) + len(vn_hits)
            reasons.append(f"отглагольная-цепочка ({len(vn_hits)})")
        gc_hits = GENITIVE_CHAIN.findall(p)
        if gc_hits:
            score += 0.9 * len(gc_hits)
            weighted_cliche_sum += 0.8 * len(gc_hits)
            cliche_totals["родительная-цепочка"] = cliche_totals.get("родительная-цепочка", 0) + len(gc_hits)
            reasons.append(f"родительная-цепочка ({len(gc_hits)})")
        em_hits = p.count("\u2014")
        if em_hits:
            score += 1.2 * em_hits
            cliche_totals["длинное-тире(—)"] = cliche_totals.get("длинное-тире(—)", 0) + em_hits
            reasons.append(f"длинное-тире(—) ({em_hits})")
        if gw["staccato"]:
            st_hits = count_staccato_runs(p)
            if st_hits:
                staccato_total += st_hits
                score += 1.5 * st_hits
                cliche_totals["рваный-ритм"] = cliche_totals.get("рваный-ритм", 0) + st_hits
                reasons.append(f"рваный-ритм ({st_hits})")
        if gw["cv_target"] > 0:
            ro_hits = count_repeated_sent_openers(p)
            if ro_hits:
                rep_sent_openers_total += ro_hits
                score += 0.8 * ro_hits
                cliche_totals["повт-зачины-предл"] = cliche_totals.get("повт-зачины-предл", 0) + ro_hits
                reasons.append(f"повт-зачины-предл ({ro_hits})")
        if genre in ("article", "thesis", "report"):
            ls_hits = count_long_sentences(p, threshold=38)
            if ls_hits:
                long_sents_total += ls_hits
                score += 0.4 * ls_hits
                reasons.append(f"длинное-предл>38сл ({ls_hits})")
        plens = sent_word_counts(p)
        if gw["cv_target"] > 0 and len(plens) >= 4:
            pmean = statistics.mean(plens)
            pcv = (statistics.pstdev(plens) / pmean) if pmean else 0.0
            if pcv < 0.22 and pmean >= 13:
                score += 1.2
                reasons.append(f"ровный ритм (CV={pcv:.2f}, ср.={pmean:.0f} сл.)")
        if score > 0:
            para_findings.append((score, idx, sec_title, reasons, p[:115]))

    danny_count = len(DANNYI_RE.findall(all_text))
    danny_per_kw = danny_count / k_words
    if danny_per_kw > 4.5:
        cliche_totals["избыточный-данный"] = danny_count

    em_dash_count, dash_per_kc, paren_per_kc = count_math_aware_punctuation(plain_paras, total_chars)
    if fmt == "tex":
        em_dash_count += len(re.findall(r"(?<!-)---(?!-)", strip_tex_comments_and_code(raw_text)))
    bold_leads = sum(1 for p in plain_paras if re.match(r"^(?:[-–•*]|\d+\.)\s+\*\*[^*]{2,45}\*\*\s*[:—–-]", p))

    sec_reports = []
    for sec in sections:
        stxt = "\n".join(sec.paragraphs)
        slens = sent_word_counts(stxt)
        smean = statistics.mean(slens) if slens else 0.0
        scv = (statistics.pstdev(slens) / smean) if len(slens) > 1 and smean else 0.0
        openers = [re.split(r"\s+", p.strip())[0].lower().rstrip(",.:;") for p in sec.paragraphs if p.strip()]
        rep_openers = sum(1 for a, b in zip(openers, openers[1:]) if a == b and len(a) > 2)
        sec_cliches = sum(len(pat.findall(stxt)) for _, pat, _ in active_patterns)
        sec_reports.append(
            dict(
                title=sec.title,
                chars=len(stxt),
                sents=len(slens),
                mean_w=smean,
                cv=scv,
                cliches=sec_cliches,
                rep_openers=rep_openers,
            )
        )

    inv_found = find_invisible(raw_text)
    homoglyphs = find_homoglyphs(all_text)
    double_spaces = len(re.findall(r" {2,}", all_text))
    latex_leaks = len(LATEX_LEAK_RE.findall(all_text)) if fmt != "tex" else 0

    hygiene = {
        "invisible": inv_found,
        "homoglyphs": homoglyphs,
        "double_spaces": double_spaces,
        "latex_leaks": latex_leaks,
    }

    pen_cliche = min(48.0, (weighted_cliche_sum / k_words) * 4.2 * gw["cliche"])
    pen_danny = min(6.0, max(0.0, danny_per_kw - 4.5) * 1.2)
    pen_em_dash = min(14.0, em_dash_count * gw["em_w"])
    pen_dash = min(8.0, max(0.0, dash_per_kc - gw["dash_limit"]) * 2.0)
    pen_paren = min(7.0, max(0.0, paren_per_kc - gw["paren_limit"]) * 2.2)
    pen_cv = min(14.0, max(0.0, gw["cv_target"] - cv_len) * 65.0) if (gw["cv_target"] > 0 and len(all_lens) >= 8) else 0.0
    pen_staccato = min(10.0, staccato_total * 4.0)
    pen_bold = min(6.0, max(0, bold_leads - 2) * 1.5)
    pen_hyg = min(15.0, (len(homoglyphs) * 4.0) + (sum(inv_found.values()) * 1.5) + (latex_leaks * 3.0) + min(3.0, double_spaces * 0.5))

    cleanliness = max(
        0,
        min(
            100,
            round(100.0 - (pen_cliche + pen_danny + pen_em_dash + pen_dash + pen_paren + pen_cv + pen_staccato + pen_bold + pen_hyg)),
        ),
    )

    return {
        "genre": genre,
        "cleanliness": cleanliness,
        "penalties": {
            "штампы/кальки": round(pen_cliche + pen_danny, 1),
            "дл.тире(—)/скобки/списки": round(pen_em_dash + pen_dash + pen_paren + pen_bold, 1),
            "ритм(CV/staccato)": round(pen_cv + pen_staccato, 1),
            "гигиена/гомоглифы": round(pen_hyg, 1),
        },
        "sections_count": len(sections),
        "paras_count": len(all_paras),
        "total_chars": total_chars,
        "total_words": total_words,
        "sent_count": len(all_lens),
        "mean_sent_words": mean_len,
        "burstiness_cv": cv_len,
        "em_dash_count": em_dash_count,
        "dash_per_kc": dash_per_kc,
        "paren_per_kc": paren_per_kc,
        "danny_per_kw": danny_per_kw,
        "long_sents": long_sents_total,
        "rep_sent_openers": rep_sent_openers_total,
        "staccato_runs": staccato_total,
        "cliche_totals": cliche_totals,
        "sec_reports": sec_reports,
        "para_findings": sorted(para_findings, reverse=True),
        "hygiene": hygiene,
        "facts": extract_facts(all_text, lang="ru", raw_tex=raw_text if fmt == "tex" else ""),
    }


def run_neural_audit(sections: list[Section], model_keys: list[str], local_only: bool = True) -> dict:
    return _run_neural_audit(
        sections,
        DEFAULT_NEURAL_MODELS,
        model_keys,
        s_hu="Вчера с ребятами гоняли на дачу, шашлыки подгорели, но все равно посидели душевно.",
        s_ai="В современном мире искусственный интеллект играет ключевую роль в оптимизации производственных процессов. Таким образом, внедрение данных технологий позволяет существенно повысить эффективность.",
        local_only=local_only,
    )


def cleanliness_label(score: int) -> str:
    if score >= 88:
        return "отлично"
    if score >= 75:
        return "хорошо"
    if score >= 58:
        return "есть штампы/ровность"
    return "сильный ИИ-след / канцелярит"


def print_report(path: Path, sections: list[Section], heur: dict, neural: dict | None, curvature: dict | None, top_k: int) -> None:
    print(f"\n==================== АУДИТ СТИЛЯ: {path.name} (genre={heur['genre']}) ====================")
    pens = ", ".join(f"{k}=-{v}" for k, v in heur["penalties"].items() if v > 0) or "штрафов нет"
    print(f"Оценка чистоты: {heur['cleanliness']}/100 [{cleanliness_label(heur['cleanliness'])}] ({pens})")
    print(
        f"Объём: {heur['sections_count']} разд., {heur['paras_count']} абз., "
        f"{heur['sent_count']} предл., {heur['total_words']} слов ({heur['total_chars']} симв.)"
    )
    print(
        f"Ритм и пунктуация: ср. длина={heur['mean_sent_words']:.1f} сл., burstiness CV={heur['burstiness_cv']:.2f} | "
        f"дл.тире(—)={heur['em_dash_count']} | кор.тире(–)={heur['dash_per_kc']:.1f}/1k | "
        f"скобки={heur['paren_per_kc']:.1f}/1k | «данный»={heur['danny_per_kw']:.1f}/1k сл."
    )
    if heur["long_sents"] or heur["staccato_runs"] or heur["rep_sent_openers"]:
        print(
            f"Доп. ритм: предл.>38сл={heur['long_sents']} | рваные цепочки(staccato)={heur['staccato_runs']} | "
            f"повт.зачины предл.={heur['rep_sent_openers']}"
        )
    hyg = heur["hygiene"]
    inv_str = ", ".join(f"{k}={v}" for k, v in hyg["invisible"].items()) if hyg["invisible"] else "0"
    hom_str = f"{len(hyg['homoglyphs'])} ({', '.join(hyg['homoglyphs'][:6])})" if hyg["homoglyphs"] else "0"
    print(
        f"Гигиена: невидимые={inv_str} | гомоглифы={hom_str} | "
        f"двойные пробелы={hyg['double_spaces']} | утечки LaTeX={hyg['latex_leaks']}"
    )
    if heur["cliche_totals"]:
        items = ", ".join(f"{k}={v}" for k, v in sorted(heur["cliche_totals"].items(), key=lambda kv: -kv[1]))
        print(f"Найденные сигналы: {items}")
    else:
        print("Найденные сигналы: явные штампы, кальки и цепочки не найдены.")
    if heur["cleanliness"] == 100:
        print("Примечание: 100/100 означает отсутствие срабатываний эвристик, а не цель или гарантию доказательности.")

    print("\n--- По разделам ---")
    for sr in heur["sec_reports"]:
        flag = "!" if (sr["cliches"] >= 2 or (sr["sents"] >= 6 and sr["cv"] < 0.28 and heur["genre"] != "chat") or sr["rep_openers"] >= 2) else " "
        print(
            f" {flag} {sr['title'][:58]:58s} | сл./предл={sr['mean_w']:4.1f} CV={sr['cv']:.2f} "
            f"| сигналы={sr['cliches']:2d} | повт.зачины={sr['rep_openers']}"
        )

    if heur["para_findings"]:
        print(f"\n--- Топ-{min(top_k, len(heur['para_findings']))} абзацев по эвристикам ---")
        for score, idx, sec_title, reasons, snip in heur["para_findings"][:top_k]:
            print(f"  P[{idx:02d}] score={score:.1f} [{sec_title[:32]}] ({'; '.join(reasons)})")
            print(f"        {snip}...")

    if neural and neural.get("models"):
        print("\n--- Локальные нейроклассификаторы (диагностика естественности) ---")
        for key, info in neural["models"].items():
            print(
                f"  [{key:10s}] mean P(AI)={info['mean_p']:.3f} | "
                f"чанки>=0.5: {info['pct_flagged']:.1f}% ({info['flagged_chunks']}/{info['total_chunks']})"
            )
        print("\n--- Разделы с P(AI) >= 0.40 хотя бы на одной модели ---")
        keys = list(neural["models"].keys())
        any_hot = False
        for i in range(len(sections)):
            vals = {k: neural["models"][k]["sections"][i][1] for k in keys}
            if max(vals.values()) >= 0.40:
                any_hot = True
                v_str = ", ".join(f"{k}={vals[k]:.3f}" for k in keys)
                print(f"  ### {sections[i].title[:56]:56s} | {v_str}")
        if not any_hot:
            print("  Нет разделов с P(AI) >= 0.40 — все разделы в спокойной зоне.")

        all_paras = [p for sec in sections for p in sec.paragraphs]
        rank_keys = [k for k in ("bert", "mini-frida", "modernbert") if k in keys] or keys
        ranked = []
        for idx, p in enumerate(all_paras):
            if len(p) < 100:
                continue
            sc_map = neural["para_scores"][idx]
            avg = sum(sc_map[k] for k in rank_keys) / len(rank_keys)
            ranked.append((avg, idx + 1, sc_map, p[:115]))
        print(f"\n--- Топ-{min(top_k, len(ranked))} «горячих» абзацев по классификаторам ---")
        for avg, idx, sc_map, snip in sorted(ranked, reverse=True)[:top_k]:
            v_str = ", ".join(f"{k}={sc_map[k]:.3f}" for k in keys)
            print(f"  P[{idx:02d}] avg={avg:.3f} ({v_str}) | {snip}...")

    if curvature:
        print(f"\n--- Fast-DetectGPT zero-shot статистика ({curvature['model_id']}, {curvature['tokens']} ток.) ---")
        print(
            f"  Кривизна (curvature)={curvature['curvature']:+.2f} | Перплексия (PPL)={curvature['perplexity']:.1f} "
            "(ниже кривизна и выше PPL -> живее текст)"
        )
        for stitle, sc, sp, _ in curvature["sections"]:
            print(f"    {stitle[:56]:56s} | curv={sc:+.2f} | PPL={sp:.1f}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Путь к .docx, .tex, .md или .txt")
    parser.add_argument("--compare", type=Path, default=None, help="Второй файл для сравнения ДО -> ПОСЛЕ + Fact Lock")
    parser.add_argument("--genre", choices=GENRES, default="article", help="Жанровый профиль строгости (article|thesis|report|email|chat)")
    parser.add_argument("--neural", action="store_true", help="Запустить локальные русскоязычные нейроклассификаторы")
    parser.add_argument("--models", default="bert,mini-frida,modernbert", help="Модели через запятую (bert,mini-frida,modernbert,ruatd)")
    parser.add_argument("--curvature", action="store_true", help="Запустить zero-shot Fast-DetectGPT (кривизна + перплексия)")
    parser.add_argument("--curvature-model", default="Qwen/Qwen2.5-0.5B", help="Базовая CausalLM для --curvature")
    parser.add_argument("--allow-download", action="store_true", help="Разрешить скачивание моделей из HuggingFace")
    parser.add_argument("--all", action="store_true", help="Не обрезать титульник и список литературы")
    parser.add_argument("--top", type=int, default=8, help="Сколько проблемных абзацев выводить")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    model_keys = [k.strip() for k in args.models.split(",") if k.strip()]
    files = [args.input] + ([args.compare] if args.compare else [])
    summaries = []
    min_len = 10 if args.genre in ("email", "chat") else 35
    include_all = args.all or args.genre in ("email", "chat")

    for fpath in files:
        if not fpath.exists():
            print(f"Файл не найден: {fpath}", file=sys.stderr)
            return 2
        sections, raw, fmt = load_document(fpath, include_all=include_all, default_title="Основной текст", min_para_len=min_len)
        heur = analyze_heuristics(sections, raw, fmt, args.genre)
        neural = run_neural_audit(sections, model_keys, local_only=not args.allow_download) if args.neural else None
        curvature = (
            run_fast_detect_audit(sections, model_id=args.curvature_model, local_only=not args.allow_download)
            if args.curvature
            else None
        )
        print_report(fpath, sections, heur, neural, curvature, args.top)
        summaries.append((fpath.name, heur, neural, curvature))

    if len(summaries) == 2:
        (n1, h1, ne1, cu1), (n2, h2, ne2, cu2) = summaries
        print(f"\n==================== СРАВНЕНИЕ ДО -> ПОСЛЕ ({n1} -> {n2}) ====================")
        print(f"  Оценка чистоты (0-100):     {h1['cleanliness']} -> {h2['cleanliness']} ({h2['cleanliness'] - h1['cleanliness']:+d})")
        c1 = sum(h1["cliche_totals"].values())
        c2 = sum(h2["cliche_totals"].values())
        print(f"  Штампы/кальки/цепочки:      {c1} -> {c2}")
        print(f"  Длинные тире — (U+2014):    {h1['em_dash_count']} -> {h2['em_dash_count']}")
        print(f"  Burstiness CV:              {h1['burstiness_cv']:.2f} -> {h2['burstiness_cv']:.2f}")
        print_fact_lock_diff(h1["facts"], h2["facts"], lang="ru")
        if ne1 and ne2 and ne1.get("models") and ne2.get("models"):
            for k in ne1["models"]:
                if k in ne2["models"]:
                    m1, m2 = ne1["models"][k], ne2["models"][k]
                    print(
                        f"  [{k:10s}] mean P(AI): {m1['mean_p']:.3f} -> {m2['mean_p']:.3f} | "
                        f"чанки>=0.5: {m1['pct_flagged']:.1f}% -> {m2['pct_flagged']:.1f}%"
                    )
        if cu1 and cu2:
            print(
                f"  [Fast-Detect] кривизна: {cu1['curvature']:+.2f} -> {cu2['curvature']:+.2f} | "
                f"PPL: {cu1['perplexity']:.1f} -> {cu2['perplexity']:.1f}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
