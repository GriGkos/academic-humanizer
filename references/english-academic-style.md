# English Academic Style: AI Tells, Claim-Evidence Discipline & Preservation Rules

Synthesized from `AIScientists-Dev/academic-humanizer` (MIT), `blader/humanizer` v4 (MIT), `conorbronsdon/avoid-ai-writing` (MIT), and `isatimur/de-slop` (MIT) for papers, theses, dissertations, and engineering reports. **Load only for English academic prose.**

---

## Core Voice

Neutral, precise, results-forward academic prose *is* the human voice. Do not inject humor, opinions, slang, casual contractions, or manufactured personality. When an author sample or venue target (IEEE, ACM, NeurIPS/ICLR, Nature) is supplied, match its rhythm, section openings, and hedging placement.

---

## 1. General AI Tells (fix on sight unless inside a quote)

- **Vocabulary clusters:** *delve, underscore, tapestry, testament, landscape (abstract), pivotal, showcase, foster, realm, seamless, intricate, meticulous, bolster, garner, interplay, vibrant, groundbreaking, enduring*. Replace with the plain concrete verb/noun.
- **Not X but Y / negative parallelisms:** *"It is not just a faster solver, it is a paradigm shift."* Also catch split forms (*"This does not mean X. It means Y."*) and clipped negative tails (*"..., no guesswork."*). Keep only when both halves carry distinct factual content or correct a real reader misconception.
- **One-line closers & deep-sounding aphorisms:** *"That distinction matters."*, *"At its core,"*, *"The real question is..."*, *"Ultimately,"* restating the previous sentence. Cut repeats; end on the last concrete fact or next plan stated in the source.
- **Staged run-ups & arguing with no one:** *"Let's dive in"*, *"Here is what you need to know"*, *"It would be tempting to..."*, *"Some might say... but"* when no real alternative or objection is cited.
- **Shallow `-ing` tails:** *"...improving robustness, highlighting the importance of the method."* Delete the tail or replace with the measured effect from the source.
- **Copula avoidance:** *serves as, stands as, functions as, boasts a* -> *is, are, has*.
- **Forced triads & synonym cycling:** do not pad lists to three items; keep technical terms consistent instead of cycling *method -> framework -> paradigm -> approach*.
- **Em-dash (`—` U+2014) ban:** remove `—` entirely (and `---` in LaTeX); recast with commas, colons, parentheses, or split sentences. Use en-dash (`–` U+2013 / `--`) only for numeric ranges (`4–7%`) or equations.
- **Decorative formatting:** avoid bold-labeled vertical lists (`- **Speed:** ...`) when prose works better, Title Case fluff headings, and chatbot residue (*"I hope this helps"*, *"Great question!"*).

---

## 2. Academic AI Tells & Claim-Evidence Discipline

Every claim earns its number, figure, table, or citation, and **no verb is stronger than its evidence**:

1. **Over-claiming verbs:** empirical work *shows*, *improves*, or *provides evidence for*, not *proves*, *establishes*, or *guarantees* universal superiority. Never write *"significantly"* without a statistical test and p-value/CI.
2. **Significance hype:** *paves the way for, of paramount importance, sheds light on, bridges the gap, opens new avenues*. State the specific failure mode, gap, or result instead.
3. **Empty intensifiers:** *extensive/comprehensive/thorough experiments, a wide range of, numerous studies*. Name the actual datasets, baselines, or count from the source (if missing, mark `HOLLOW`).
4. **Novelty padding:** limit *novel* (at most once per section); cut *"to the best of our knowledge"* / *"for the first time"* unless directly substantiated.
5. **Formulaic openers & connective stacking:** cut *"In recent years, X has attracted increasing attention"* and *"With the rapid development of..."*. Do not chain consecutive sentences with *Moreover / Furthermore / Additionally*.
6. **Contribution-list clichés:** each contribution names a measured outcome, not *"a novel method; extensive experiments; strong results"*.
7. **Citation dumping:** replace bare stacks like *"Many methods exist [3, 7, 9, 12, 15]"* by citing the 1–2 closest works and stating how they differ.
8. **Hedging-by-vagueness:** *somewhat, relatively, fairly, to some extent, quite*. Quantify using source data or cut; keep **evidence-tied hedging**!
9. **Clause-stacked sentences (>30–35 words):** split sentences that chain 3+ subordinate clauses (*which, that, while, with*) into one idea per sentence.
10. **Outline-paragraph test (5+ paragraphs):** read the first sentence of each paragraph as a list. If it reads like a tidy mechanical abstract, restructure transitions so each paragraph earns its link.

---

## 3. Preserve These (Do NOT Over-Correct)

- **Evidence-tied hedging:** keep *suggests, is consistent with, appears to, may indicate, we hypothesize* when uncertainty is real. Turning *suggests* into *proves* is an error.
- **Legitimate passive voice:** keep when the actor is irrelevant (*"Samples were normalized to total protein."*).
- **First-person plural *"we"*** is standard scholarly English.
- **Semicolons and occasional genuine triples** are fine.
- **Protected content:** formal definitions, named metrics/methods, equations, units, inline code, URLs, quotes, and citation keys stay verbatim.
- **Zero fabrication:** never invent numbers, datasets, ablations, references, or BibTeX entries. Flag gaps as `HOLLOW` instead.

---

## 4. Cold-Read Check (Pass 2)

1. Is every empirical claim tied to evidence already in the source, at matching verb strength?
2. Did any em-dash (`—`), shallow `-ing` tail, `not X but Y`, or stacked connective survive?
3. Are sentence lengths varied naturally (short 7–13w claims mixed with 20–32w explanations), without fake *staccato* fragments?
4. Do all numbers, units, qualifiers (`at most`, `locally`, `may`, `only`, `unique`), and citations match `audit_style_en.py --compare`?
