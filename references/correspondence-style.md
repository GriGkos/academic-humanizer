# Correspondence Style: Emails & Chats (RU + EN)

Compact guide for non-paper communication: emails to advisors, reviewers, departments, and colleagues (`--genre email`), plus messenger/chat replies (`--genre chat`). Synthesized from `ilyautov/humanizer-ru` (MIT), `blader/humanizer` v4 §26 (MIT), and `conorbronsdon/avoid-ai-writing` (MIT). **Load only for emails and chats.**

---

## 1. Business & Academic Email (`--genre email`)

### What to fix
- **Put the decision or request first.** Do not re-explain background the recipient already wrote or knows (`blader/humanizer` §26). Keep only the one fact or link that could change their decision.
- **Action clarity check (`humanizer-ru`):** verify the recipient can tell at a glance **what is requested**, **under what conditions**, and **by when**.
- **Strip filler openers & closers:**
  - RU: *«Надеюсь, это письмо застанет вас в добром здравии»*, *«Пишу вам, чтобы сообщить»*, *«Буду рад ответить на любые вопросы»*, *«С нетерпением жду вашего ответа»*.
  - EN: *"I hope this email finds you well"*, *"I am writing to inform you"*, *"Please do not hesitate to reach out"*, *"At your earliest convenience"*.
- **Cut bureaucracy & chatbot residue:** no passive run-arounds (*«прилагаемый файл был направлен»* -> *«прикрепляю файл»*), no *«не просто X, а Y»*, no bold-labeled bullet walls where 2 short lines work, no `—` (`U+2014`).
- **Keep dates, deadlines, amounts, links, and names locked (Fact Lock).**

### What to preserve
- Standard politeness, greeting, and sign-off (*«Здравствуйте»*, *«С уважением»*, *«в связи с этим»* in formal RU email; *"Hi"*, *"Best"*, *"let me know"* in EN email).
- Appropriate formal register (do not turn a letter to a dean or journal editor into chat slang).

### Quick Example (RU)
- *Before:* «Здравствуйте! Надеюсь, у вас всё хорошо. Пишу вам, чтобы напомнить о том, что в рамках подготовки ВКР нам важно согласовать главу 2. Буду рад ответить на любые вопросы и с нетерпением жду вашего ответа!»
- *After:* «Здравствуйте! Посмотрите, пожалуйста, вторую главу ВКР до пятницы, 24 мая: нужно подтвердить формулировку теоремы 2.1 перед вёрсткой. Файл прикрепил.»

### Quick Example (EN)
- *Before:* "I hope this email finds you well! I am writing to follow up on the paper revision. As you know, the reviewer raised a concern about Table 2, and we ran new ablations across three seeds. Overall, I'd recommend keeping the current split. Please do not hesitate to let me know if you have any questions."
- *After:* "I recommend keeping the current split in Table 2: the three-seed ablations match the reported numbers within 0.2 points. Let me know by Thursday if you want me to submit the revision as is."

---

## 2. Chat & Messenger Replies (`--genre chat`)

- **Respect the natural register.** Lowercase starts, abbreviations (`lmk`, `плз`, `ок`), short fragments, and genuine emotion/tone are normal in chat, not AI tells. Do **not** polish them into stiff prose.
- **Act only on clear AI leakage:**
  1. Chatbot wrappers (*«Конечно! Вот вариант…»*, *"Great question!"*, *"I hope this helps!"*).
  2. Negative parallelisms (*«не просто X, а Y»*, *"not X but Y"*), filler intensifiers, and corporate jargon.
  3. Over-explaining context the other person already knows (move the answer to line 1).
  4. Long em-dashes `—` (`U+2014`) and invisible Unicode garbage.
- **No rhythm penalty:** burstiness CV and *staccato* checks are intentionally disabled in `--genre chat`.
- **Single-tell restraint:** if a casual message has no chatbot wrapper and at most one minor phrasing quirk, leave it unchanged.
