#!/usr/bin/env python3
"""Style, AI-pattern, hygiene & Fact Lock auditor for English academic & correspondence texts.

Zero external dependencies (Python 3.10+ stdlib). Mirrors audit_style_ru.py CLI and supports
.docx, .tex, .md, and .txt across genres: article, thesis, report, email, chat.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_common import (  # noqa: E402
    GENRES,
    LATEX_LEAK_RE,
    UNICODE_WORD_RE,
    Section,
    compute_mattr,
    count_forced_triads,
    count_long_sentences,
    count_mini_conclusions,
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
)

# (category, regex, weight)
AI_PATTERNS_EN: list[tuple[str, re.Pattern[str], float]] = [
    ("ai-vocab", re.compile(
        r"\b(?:delve(?:s|d|ing)?|underscore(?:s|d|ing)?|tapestry|testament|pivotal|showcase(?:s|d|ing)?|"
        r"foster(?:s|ed|ing)?|realm|seamless(?:ly)?|intricate|intricacies|meticulous(?:ly)?|"
        r"bolster(?:s|ed|ing)?|garner(?:s|ed|ing)?|interplay|vibrant|groundbreaking|enduring|"
        r"leverage(?:s|d|ing)?|utilize(?:s|d|ing)?|facilitate(?:s|d|ing)?|enhance(?:s|d|ing)?|"
        r"holistic|multifaceted|paradigm|synergy|nuanced|streamline(?:s|d|ing)?|cornerstone|catalyst|ever-evolving|"
        r"(?:evolving|digital|research|broader)\s+landscape)\b", re.I
    ), 1.4),
    ("significance-hype", re.compile(
        r"\b(?:mark(?:s|ed|ing)? a pivotal moment|pav(?:es|ed|ing) the way for|of paramount importance|bridg(?:es|ed|ing) the gap|"
        r"shed(?:s|ding)? light on|open(?:s|ed|ing) new avenues|play(?:s|ed|ing) a (?:crucial|key|pivotal|vital) role|"
        r"has the potential to revolutionize|cannot be overstated|indelible mark|lasting legacy)\b", re.I
    ), 2.0),
    ("shallow-ing", re.compile(
        r"(?:,|—|–)\s+(?:thereby\s+)?(?:"
        r"(?:highlighting|underscoring|emphasizing|reflecting|symbolizing|showcasing|fostering|cultivating)\s+"
        r"|(?:ensuring|contributing to)\s+(?:a\s+|the\s+)?(?:seamless|robust|comprehensive|holistic|broader|deeper|greater|overall|lasting|enduring)\b"
        r")[^.!?]{0,75}[.!?]", re.I
    ), 1.7),
    ("copula-avoidance", re.compile(
        r"\b(?:serves as|stands as|functions as|operates as|boasts a)\b", re.I
    ), 1.3),
    ("formulaic-opener", re.compile(
        r"\b(?:in recent years|with the rapid development of|in today['’]s|despite recent advances|"
        r"it is worth noting that|it should be emphasized that|it is important to note|"
        r"needless to say|as a matter of fact)\b", re.I
    ), 1.6),
    ("negative-parallelism", re.compile(
        r"\b(?:not just\b[^.!?;]{3,80}\bbut|not only\b[^.!?;]{3,80}\bbut also|"
        r"not merely\b[^.!?;]{3,70}\bbut|it['’]s not\b[^.!?]{2,50},\s*it['’]s|"
        r"this does not mean\b[^.!?]{2,60}[.!?]\s+it means)\b", re.I
    ), 1.2),
    ("sayings-deep", re.compile(
        r"\b(?:at its core|what really matters|the real question is|the deeper issue|that distinction matters|"
        r"no guesswork|it would be tempting to|some might say)\b|\b(?:fundamentally|ultimately),", re.I
    ), 1.3),
    ("empty-intensifier", re.compile(
        r"\b(?:extensive|comprehensive|thorough)\s+(?:experiments?|evaluation|analysis|study)|"
        r"a wide range of|numerous studies|a rich array of\b", re.I
    ), 1.2),
    ("novelty-padding", re.compile(
        r"\b(?:to the best of our knowledge|for the first time in)\b", re.I
    ), 1.2),
    ("vague-hedging", re.compile(
        r"\b(?:somewhat|fairly|to some extent|relatively robust|could potentially|might arguably)\b", re.I
    ), 1.0),
    ("vague-attribution", re.compile(
        r"\b(?:experts argue|many researchers (?:note|argue|believe)|observers have cited|industry reports suggest)\b(?![^.!?]{0,60}[\[(])", re.I
    ), 1.5),
    ("connective-stack", re.compile(
        r"(?:^|[.!?]\s+)(?:Moreover|Furthermore|Additionally),\s+[^.!?]{5,180}[.!?]\s+(?:Moreover|Furthermore|Additionally),", re.I
    ), 1.8),
    ("citation-dump", re.compile(
        r"\[\d+(?:\s*,\s*\d+){3,}\]"
    ), 0.8),
    ("chatbot-artifact", re.compile(
        r"\b(?:let['’]s dive in|let['’]s explore|let['’]s break this down|here['’]s what you need to know|"
        r"i hope this helps|would you like me to|the future looks bright|exciting times ahead|without further ado)\b|"
        r"\b(?:great question|certainly|of course)!(?!\w)", re.I
    ), 2.0),
    ("outline-paragraph", re.compile(
        r"(?:in section\s+1|the first section).{10,260}(?:in section\s+2|the second section)", re.I | re.S
    ), 2.2),
]

EMAIL_PATTERNS_EN: list[tuple[str, re.Pattern[str], float]] = [
    ("email-cliche", re.compile(
        r"\b(?:i hope this email finds you well|i am writing to (?:inform|let|follow up|ask|check|confirm|remind)|"
        r"please do not hesitate to|at your earliest convenience|looking forward to hearing from you|"
        r"thanks in advance for your understanding)\b", re.I
    ), 1.5),
]

NOVEL_RE = re.compile(r"\bnovel\b", re.I)

DEFAULT_NEURAL_MODELS_EN = [
    ("modernbert-raid", "GeorgeDrayson/modernbert-ai-detection-raid-mage", None, 0.5),
    ("e5-raid", "MayZhou/e5-small-lora-ai-generated-detector", None, 0.85),
    ("desklib", "desklib/ai-text-detector-academic-v1.01", None, 0.5),
    ("radar", "TrustSafeAI/RADAR-Vicuna-7B", None, 0.5),
    ("fakespot", "fakespot-ai/roberta-base-ai-text-detection-v1", None, 0.5),
    ("rasbt", "rasbt/ai-text-detector-modernbert", None, 0.5),
]

GENRE_WEIGHTS_EN = {
    "article": {"cliche": 1.15, "dash_limit": 3.0, "paren_limit": 3.5, "cv_target": 0.35, "staccato": True, "em_w": 2.5},
    "thesis": {"cliche": 1.00, "dash_limit": 3.5, "paren_limit": 4.0, "cv_target": 0.33, "staccato": True, "em_w": 2.5},
    "report": {"cliche": 0.90, "dash_limit": 3.5, "paren_limit": 4.0, "cv_target": 0.30, "staccato": True, "em_w": 2.5},
    "email": {"cliche": 1.10, "dash_limit": 1.5, "paren_limit": 3.0, "cv_target": 0.25, "staccato": False, "em_w": 3.0},
    "chat": {"cliche": 1.00, "dash_limit": 2.0, "paren_limit": 4.0, "cv_target": 0.00, "staccato": False, "em_w": 2.0},
}


def count_math_aware_punctuation_en(paragraphs: list[str], total_chars: int) -> tuple[int, float, float]:
    em_dashes = 0
    en_dashes = 0
    prose_parens = 0
    for p in paragraphs:
        em_dashes += p.count("\u2014")
        if not p.lstrip().lower().startswith("where "):
            en_dashes += len(re.findall(r"(?<=\s)\u2013(?=\s)", p))
        for inner in re.findall(r"\(([^()]{3,140})\)", p):
            if re.match(r"^(?:fig\.|figure|table|tab\.|sec\.|section|eq\.|cf\.|e\.g\.|i\.e\.|\d)", inner.strip(), re.I):
                continue
            words = re.findall(r"[A-Za-z]{3,}", inner)
            if len(words) >= 4:
                prose_parens += 1
    k = max(total_chars / 1000.0, 0.5)
    return em_dashes, en_dashes / k, prose_parens / k


def analyze_heuristics_en(sections: list[Section], raw_text: str, fmt: str, genre: str) -> dict:
    gw = GENRE_WEIGHTS_EN[genre]
    active_patterns = AI_PATTERNS_EN + (EMAIL_PATTERNS_EN if genre == "email" else [])
    all_paras = [(sec.title, p) for sec in sections for p in sec.paragraphs]
    plain_paras = [p for _, p in all_paras]
    all_text = "\n".join(plain_paras)
    total_chars = len(all_text)
    total_words = len(UNICODE_WORD_RE.findall(all_text))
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
        em_hits = p.count("\u2014") + (len(re.findall(r"(?<!-)---(?!-)", p)) if fmt == "tex" else 0)
        if em_hits:
            score += 1.2 * em_hits
            cliche_totals["em-dash(—)"] = cliche_totals.get("em-dash(—)", 0) + em_hits
            reasons.append(f"em-dash(—) ({em_hits})")
        if gw["staccato"]:
            st_hits = count_staccato_runs(p)
            if st_hits:
                staccato_total += st_hits
                score += 1.5 * st_hits
                cliche_totals["staccato"] = cliche_totals.get("staccato", 0) + st_hits
                reasons.append(f"staccato ({st_hits})")
        if gw["cv_target"] > 0:
            ro_hits = count_repeated_sent_openers(p)
            if ro_hits:
                rep_sent_openers_total += ro_hits
                score += 0.8 * ro_hits
                cliche_totals["repeated-sent-openers"] = cliche_totals.get("repeated-sent-openers", 0) + ro_hits
                reasons.append(f"repeated-sent-openers ({ro_hits})")
        if genre in ("article", "thesis", "report"):
            ls_hits = count_long_sentences(p, threshold=35)
            if ls_hits:
                long_sents_total += ls_hits
                score += 0.4 * ls_hits
                reasons.append(f"long-sent>35w ({ls_hits})")
        plens = sent_word_counts(p)
        if gw["cv_target"] > 0 and len(plens) >= 4:
            pmean = statistics.mean(plens)
            pcv = (statistics.pstdev(plens) / pmean) if pmean else 0.0
            if pcv < 0.22 and pmean >= 13:
                score += 1.2
                reasons.append(f"flat rhythm (CV={pcv:.2f}, avg={pmean:.0f}w)")
        if score > 0:
            para_findings.append((score, idx, sec_title, reasons, p[:115]))

    novel_count = len(NOVEL_RE.findall(all_text))
    novel_per_kw = novel_count / k_words
    if novel_count >= 2 and novel_per_kw > 3.0:
        cliche_totals["excess-novel"] = novel_count

    em_dash_count, dash_per_kc, paren_per_kc = count_math_aware_punctuation_en(plain_paras, total_chars)
    if fmt == "tex":
        em_dash_count += sum(len(re.findall(r"(?<!-)---(?!-)", p)) for p in plain_paras)
    bold_leads = sum(
        1 for p in plain_paras if re.match(r"^(?:[-–•*]|\d+\.)\s+\*\*[^*]{2,45}(?:[:—–-]\*\*|\*\*\s*[:—–-])", p)
    )
    if bold_leads > 2:
        cliche_totals["bold-lead-list"] = bold_leads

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

    inv_found = find_invisible(all_text)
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
    pen_novel = min(6.0, max(0.0, novel_per_kw - 3.0) * 1.2) if novel_count >= 2 else 0.0
    pen_em_dash = min(14.0, em_dash_count * gw["em_w"])
    pen_dash = min(8.0, max(0.0, dash_per_kc - gw["dash_limit"]) * 2.0)
    pen_paren = min(7.0, max(0.0, paren_per_kc - gw["paren_limit"]) * 2.2)
    pen_cv = min(14.0, max(0.0, gw["cv_target"] - cv_len) * 65.0) if (gw["cv_target"] > 0 and len(all_lens) >= 8) else 0.0
    pen_staccato = min(10.0, staccato_total * 4.0)
    pen_bold = min(6.0, max(0, bold_leads - 2) * 1.5)
    pen_hyg = min(15.0, (len(homoglyphs) * 4.0) + (sum(inv_found.values()) * 1.5) + (latex_leaks * 3.0) + min(3.0, double_spaces * 0.5))

    cleanliness = (
        0
        if total_words == 0
        else max(
            0,
            min(
                100,
                round(100.0 - (pen_cliche + pen_novel + pen_em_dash + pen_dash + pen_paren + pen_cv + pen_staccato + pen_bold + pen_hyg)),
            ),
        )
    )

    return {
        "genre": genre,
        "cleanliness": cleanliness,
        "penalties": {
            "ai-patterns": round(pen_cliche + pen_novel, 1),
            "em-dash/parens/bold": round(pen_em_dash + pen_dash + pen_paren + pen_bold, 1),
            "rhythm(CV/staccato)": round(pen_cv + pen_staccato, 1),
            "hygiene/homoglyphs": round(pen_hyg, 1),
        },
        "sections_count": len(sections),
        "paras_count": len(all_paras),
        "total_chars": total_chars,
        "total_words": total_words,
        "sent_count": len(all_lens),
        "mean_sent_words": mean_len,
        "burstiness_cv": cv_len,
        "mattr": compute_mattr(all_text),
        "triads": count_forced_triads(all_text, lang="en"),
        "mini_conclusions": count_mini_conclusions(plain_paras, lang="en"),
        "em_dash_count": em_dash_count,
        "dash_per_kc": dash_per_kc,
        "paren_per_kc": paren_per_kc,
        "novel_per_kw": novel_per_kw,
        "long_sents": long_sents_total,
        "rep_sent_openers": rep_sent_openers_total,
        "staccato_runs": staccato_total,
        "cliche_totals": cliche_totals,
        "sec_reports": sec_reports,
        "para_findings": sorted(para_findings, reverse=True),
        "hygiene": hygiene,
        "facts": extract_facts(all_text, lang="en", raw_tex=raw_text if fmt == "tex" else ""),
    }


def cleanliness_label_en(score: int) -> str:
    if score >= 88:
        return "clean"
    if score >= 75:
        return "good"
    if score >= 58:
        return "noticeable AI tells / flat rhythm"
    return "heavy AI-slop / inflation"


def run_neural_audit_en(sections: list[Section], model_keys: list[str], local_only: bool = True) -> dict:
    return _run_neural_audit(
        sections,
        DEFAULT_NEURAL_MODELS_EN,
        model_keys,
        s_hu="Yesterday I burnt the toast again and dropped my coffee mug on the porch, still made it to the bus though.",
        s_ai="In recent years, artificial intelligence has played a crucial role in optimizing complex workflows. Moreover, the seamless integration of these methodologies underscores their pivotal importance.",
        local_only=local_only,
    )


def print_report_en(path: Path, sections: list[Section], heur: dict, neural: dict | None, curvature: dict | None, top_k: int) -> None:
    print(f"\n==================== STYLE AUDIT (EN): {path.name} (genre={heur['genre']}) ====================")
    pens = ", ".join(f"{k}=-{v}" for k, v in heur["penalties"].items() if v > 0) or "no penalties"
    print(f"Cleanliness score: {heur['cleanliness']}/100 [{cleanliness_label_en(heur['cleanliness'])}] ({pens})")
    print(
        f"Size: {heur['sections_count']} sec, {heur['paras_count']} para, "
        f"{heur['sent_count']} sents, {heur['total_words']} words ({heur['total_chars']} chars)"
    )
    print(
        f"Rhythm & punctuation: avg={heur['mean_sent_words']:.1f}w, burstiness CV={heur['burstiness_cv']:.2f}, MATTR={heur['mattr']:.2f} | "
        f"em-dash(—)={heur['em_dash_count']} | en-dash(–)={heur['dash_per_kc']:.1f}/1k | "
        f"parens={heur['paren_per_kc']:.1f}/1k | 'novel'={heur['novel_per_kw']:.1f}/1k w"
    )
    if heur["long_sents"] or heur["staccato_runs"] or heur["rep_sent_openers"] or heur["triads"] or heur["mini_conclusions"]:
        print(
            f"Extra rhythm: sent>35w={heur['long_sents']} | staccato={heur['staccato_runs']} | "
            f"repeated sent openers={heur['rep_sent_openers']} | triads={heur['triads']} | mini-concl={heur['mini_conclusions']}"
        )
    hyg = heur["hygiene"]
    inv_str = ", ".join(f"{k}={v}" for k, v in hyg["invisible"].items()) if hyg["invisible"] else "0"
    hom_str = f"{len(hyg['homoglyphs'])} ({', '.join(hyg['homoglyphs'][:6])})" if hyg["homoglyphs"] else "0"
    print(
        f"Hygiene: invisible={inv_str} | homoglyphs={hom_str} | "
        f"double_spaces={hyg['double_spaces']} | latex_leaks={hyg['latex_leaks']}"
    )
    if heur["cliche_totals"]:
        items = ", ".join(f"{k}={v}" for k, v in sorted(heur["cliche_totals"].items(), key=lambda kv: -kv[1]))
        print(f"Signals found: {items}")
    else:
        print("Signals found: no obvious AI patterns detected.")
    if heur["total_words"] == 0:
        print("[WARN] No prose extracted (0 words); check input file or pass --all.")
    elif heur["cleanliness"] == 100:
        print("Note: 100/100 means zero heuristic hits, not a target or proof of evidence quality.")

    print("\n--- By sections ---")
    for sr in heur["sec_reports"]:
        flag = "!" if (sr["cliches"] >= 2 or (sr["sents"] >= 6 and sr["cv"] < 0.28 and heur["genre"] != "chat") or sr["rep_openers"] >= 2) else " "
        print(
            f" {flag} {sr['title'][:58]:58s} | w/sent={sr['mean_w']:4.1f} CV={sr['cv']:.2f} "
            f"| signals={sr['cliches']:2d} | rep_openers={sr['rep_openers']}"
        )

    if heur["para_findings"]:
        print(f"\n--- Top-{min(top_k, len(heur['para_findings']))} paragraphs ---")
        for score, idx, sec_title, reasons, snip in heur["para_findings"][:top_k]:
            print(f"  P[{idx:02d}] score={score:.1f} [{sec_title[:32]}] ({'; '.join(reasons)})")
            print(f"        {snip}...")

    if neural and neural.get("models"):
        print("\n--- Local neural classifiers (diagnostic signal, high false-positive rate on academic EN) ---")
        for key, info in neural["models"].items():
            lc_tag = " [low-conf: <100 tok]" if info.get("low_conf") else ""
            print(
                f"  [{key:15s}] mean P(AI)={info['mean_p']:.3f} | "
                f"chunks>={info.get('threshold', 0.5):.2f}: {info['pct_flagged']:.1f}% ({info['flagged_chunks']}/{info['total_chunks']}){lc_tag}"
            )
        keys = list(neural["models"].keys())
        print("\n--- Sections with P(AI) >= 0.40 on at least one model ---")
        any_hot = False
        for i in range(len(sections)):
            vals = {k: neural["models"][k]["sections"][i][1] for k in keys}
            if max(vals.values()) >= 0.40:
                any_hot = True
                v_str = ", ".join(f"{k}={vals[k]:.3f}" for k in keys)
                print(f"  ### {sections[i].title[:56]:56s} | {v_str}")
        if not any_hot:
            print("  No sections with P(AI) >= 0.40.")

        all_paras = [p for sec in sections for p in sec.paragraphs]
        refined_map = neural.get("para_refined", {})
        ranked = []
        for idx, p in enumerate(all_paras):
            if len(p) < 80:
                continue
            ref_m = refined_map.get(idx, {})
            if refined_map and not any(ref_m.get(k) for k in keys):
                continue
            sc_map = neural["para_scores"][idx]
            lc_map = neural.get("para_low_conf", {}).get(idx, {})
            avg = sum(sc_map[k] for k in keys) / len(keys)
            is_lc = any(lc_map.get(k) for k in keys)
            ranked.append((avg, idx + 1, sc_map, is_lc, p[:115]))
        if ranked:
            print(f"\n--- Top-{min(top_k, len(ranked))} hot paragraphs by classifiers ---")
            for avg, idx, sc_map, is_lc, snip in sorted(ranked, reverse=True)[:top_k]:
                v_str = ", ".join(f"{k}={sc_map[k]:.3f}" for k in keys)
                lc_p = " [low-conf]" if is_lc else ""
                print(f"  P[{idx:02d}] avg={avg:.3f} ({v_str}){lc_p} | {snip}...")
        else:
            print("\n--- Hot paragraphs: all chunks are below the hot threshold ---")

    if curvature:
        bino_str = f" | Binoculars={curvature['binoculars']:.3f}" if curvature.get("binoculars") is not None else ""
        bb_str = f" | BB-curv={curvature['bb_curvature']:+.2f}" if curvature.get("bb_curvature") is not None else ""
        lc_curv = " [low-conf: <100 tok]" if curvature.get("low_conf") else ""
        print(f"\n--- Fast-DetectGPT / Lastde zero-shot ({curvature['model_id']}, {curvature['tokens']} tok){lc_curv} ---")
        print(
            f"  Curvature={curvature['curvature']:+.2f}{bb_str} | Perplexity (PPL)={curvature['perplexity']:.1f} | "
            f"Lastde={curvature['lastde']:.3f}{bino_str} (lower curvature/Lastde & higher PPL/Binoculars -> more human-like)"
        )
        for stitle, sc, sp, sl, sb, _ in curvature["sections"]:
            sb_str = f" | bino={sb:.3f}" if sb is not None else ""
            print(f"    {stitle[:52]:52s} | curv={sc:+.2f} | PPL={sp:.1f} | L={sl:.3f}{sb_str}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Path to .docx, .tex, .md, or .txt")
    parser.add_argument("--compare", type=Path, default=None, help="Edited file for BEFORE -> AFTER + Fact Lock diff")
    parser.add_argument("--genre", choices=GENRES, default="article", help="Genre profile (article|thesis|report|email|chat)")
    parser.add_argument("--neural", action="store_true", help="Run optional local English AI-text classifiers")
    parser.add_argument("--models", default="modernbert-raid,e5-raid", help="Comma-separated models (modernbert-raid,e5-raid,desklib,radar,fakespot,rasbt)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output instead of text report")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on Fact Lock changes or hygiene issues")
    parser.add_argument("--curvature", action="store_true", help="Run zero-shot Fast-DetectGPT + Lastde curvature & perplexity check")
    parser.add_argument("--curvature-model", default="Qwen/Qwen2.5-0.5B", help="Base CausalLM for --curvature")
    parser.add_argument("--binoculars", action="store_true", help="Add Base+Instruct Binoculars ratio (Hans et al., ICML 2024)")
    parser.add_argument("--binoculars-performer", default="Qwen/Qwen2.5-0.5B-Instruct", help="Instruct CausalLM for Binoculars")
    parser.add_argument("--allow-download", action="store_true", help="Allow downloading models from HuggingFace")
    parser.add_argument("--all", action="store_true", help="Do not trim title page or references")
    parser.add_argument("--top", type=int, default=8, help="Max flagged paragraphs to print")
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
            print(f"File not found: {fpath}", file=sys.stderr)
            return 2
        sections, raw, fmt = load_document(fpath, include_all=include_all, default_title="Main text", min_para_len=min_len)
        heur = analyze_heuristics_en(sections, raw, fmt, args.genre)
        neural = run_neural_audit_en(sections, model_keys, local_only=not args.allow_download) if args.neural else None
        curvature = (
            run_fast_detect_audit(
                sections,
                model_id=args.curvature_model,
                performer_id=args.binoculars_performer if args.binoculars else None,
                local_only=not args.allow_download,
            )
            if (args.curvature or args.binoculars)
            else None
        )
        if not args.json:
            print_report_en(fpath, sections, heur, neural, curvature, args.top)
        summaries.append((fpath.name, heur, neural, curvature))

    def _compute_fact_diff() -> dict | None:
        if len(summaries) != 2:
            return None
        f1, f2 = summaries[0][1]["facts"], summaries[1][1]["facts"]
        diff_out: dict = {}
        for k in ("citations", "years", "percents", "decimals", "sci_nums", "sample_sizes", "cross_refs", "author_years", "units", "urls", "code", "quotes"):
            lost = sorted(f1.get(k, set()) - f2.get(k, set()))
            added = sorted(f2.get(k, set()) - f1.get(k, set()))
            if lost or added:
                diff_out[k] = {"lost": lost, "added": added}
        q1, q2 = f1.get("qualifiers", {}), f2.get("qualifiers", {})
        q_diff = {k: [q1.get(k, 0), q2.get(k, 0)] for k in sorted(set(q1) | set(q2)) if q1.get(k, 0) != q2.get(k, 0)}
        if q_diff:
            diff_out["qualifiers"] = q_diff
        return diff_out

    fact_diff = _compute_fact_diff()

    def _has_strict_issues() -> bool:
        last_h = summaries[-1][1]
        hyg = last_h["hygiene"]
        if (
            last_h["total_words"] == 0
            or hyg["invisible"]
            or hyg["homoglyphs"]
            or hyg["latex_leaks"] > 0
            or last_h["em_dash_count"] > 0
        ):
            return True
        if fact_diff:
            return True
        return False

    strict_failed = bool(args.strict and _has_strict_issues())

    if args.json:
        def _ser(obj):
            if isinstance(obj, set):
                return sorted(obj)
            raise TypeError(type(obj))
        payload = {
            "files": [
                {
                    "name": n,
                    "metrics": {
                        **{k: v for k, v in h.items() if k != "para_findings"},
                        "para_findings": [
                            {"score": sc, "para_idx": pi, "section": st, "reasons": rsn, "snippet": sn}
                            for sc, pi, st, rsn, sn in h["para_findings"]
                        ],
                    },
                    "neural": ne,
                    "curvature": cu,
                }
                for n, h, ne, cu in summaries
            ],
            "strict_failed": strict_failed,
        }
        if fact_diff is not None:
            payload["fact_lock_diff"] = fact_diff
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=_ser))
        return 1 if strict_failed else 0

    if len(summaries) == 2:
        (n1, h1, ne1, cu1), (n2, h2, ne2, cu2) = summaries
        print(f"\n==================== BEFORE -> AFTER ({n1} -> {n2}) ====================")
        print(f"  Cleanliness (0-100):        {h1['cleanliness']} -> {h2['cleanliness']} ({h2['cleanliness'] - h1['cleanliness']:+d})")
        c1 = sum(h1["cliche_totals"].values())
        c2 = sum(h2["cliche_totals"].values())
        print(f"  AI signals/patterns:        {c1} -> {c2}")
        print(f"  Em-dashes — (U+2014):       {h1['em_dash_count']} -> {h2['em_dash_count']}")
        print(f"  Burstiness CV:              {h1['burstiness_cv']:.2f} -> {h2['burstiness_cv']:.2f}")
        print_fact_lock_diff(h1["facts"], h2["facts"], lang="en")
        if ne1 and ne2 and ne1.get("models") and ne2.get("models"):
            for k in ne1["models"]:
                if k in ne2["models"]:
                    m1, m2 = ne1["models"][k], ne2["models"][k]
                    print(
                        f"  [{k:15s}] mean P(AI): {m1['mean_p']:.3f} -> {m2['mean_p']:.3f} | "
                        f"chunks>={m2.get('threshold', 0.5):.2f}: {m1['pct_flagged']:.1f}% -> {m2['pct_flagged']:.1f}%"
                    )
        if cu1 and cu2:
            bino_cmp = ""
            if cu1.get("binoculars") is not None and cu2.get("binoculars") is not None:
                bino_cmp = f" | bino: {cu1['binoculars']:.3f} -> {cu2['binoculars']:.3f}"
            print(
                f"  [Fast-Detect    ] curvature: {cu1['curvature']:+.2f} -> {cu2['curvature']:+.2f} | "
                f"PPL: {cu1['perplexity']:.1f} -> {cu2['perplexity']:.1f} | Lastde: {cu1['lastde']:.3f} -> {cu2['lastde']:.3f}{bino_cmp}"
            )
    return 1 if strict_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
