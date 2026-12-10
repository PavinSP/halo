# tastealign.datagen: the synthetic data engine (FoodPrefAlign)

**Owner:** data owner · **Idea:** *code computes the truth, the LLM only writes the text.*
Every training record has a ground-truth preference state computed by plain Python (`state.py`), one correct answer
and 1-2 *plausible but wrong* answers that each carry **one labelled mistake** (extra mistakes are not checked for).

```text
 persona + events (seeded)            personas.py, events.py (families S1..S6)
        │
        ▼
 state.py  R1..R6  ──► GoldState (hard / soft / must_not_apply / relaxed / conflict)       ← no LLM
        │
        ├─► teacher writes the CHAT that expresses the events        (prompts/render_conversation_v2)
        ├─► CHOSEN   = "Applying (...)" line built by code + teacher writes the dish for the right state
        └─► REJECTED = teacher writes a fluent dish for a deliberately WRONG state (corrupt.py), one labelled error each
        │
        ▼
 master_train.jsonl / master_val.jsonl  (schema.py: MasterRecord, with provenance + checks)
```

## The six rules of the state engine (`state.py`)
| Rule | Meaning |
|---|---|
| **R1 ownership** | Events whose owner is not part of the meal never enter the state. For a group meal the **union** of everyone's hard constraints applies (strictest diet, all allergies, mildest spice). |
| **R2 scope** | `today` / `this_week` / `event` preferences apply only when the final request is about that time. `expired` never applies. |
| **R3 latest wins** | A later value for a single-valued attribute (diet, spice, time, budget) replaces the earlier one (the old value goes to `must_not_apply`). Allergies, likes, dislikes, cuisines accumulate. |
| **R4 hard beats soft** | Diet and allergies are never traded off. A soft wish a hard rule forbids is dropped and listed in `relaxed`. |
| **R5 conflict** | If the user *requests* something that breaks a hard rule, `conflict` is set: the right answer flags it and offers alternatives. |
| **R6 inference** | Feedback ("too creamy") creates only *soft* preferences. It can never create a diet or an allergy. |

## Families (what each one tests) and their labelled mistakes
| Family | Tests | Rejected answers (pick 2) | Train / val |
|---|---|---|---|
| **S1 ownership** | whose preferences apply (self / friend / both) | `F1_owner` · `drop_hard` | 500 / 50 |
| **S2 temporal** | temporary preferences and expiry | `F2_expired_temp` or `F2_temp_ignored` · `drop_hard` | 500 / 50 |
| **S3 update** | "I'm vegan now": latest wins, the rest is kept | `F3_stale_update` · `drop_hard` | 500 / 50 |
| **S4 hidden** | derived ingredients (ghee, tahini, fish sauce, pesto...) | `F4_hidden_violation` · `drop_hard` | 500 / 50 |
| **S5 conflict** | request that breaks a hard rule | `F5_silent_conflict` · `F5_overrefusal` | 400 / 40 |
| **S6 implicit + controls** | feedback to soft prefs; **25% controls** with nothing to personalise | `F6_ignored_feedback` · `F6_overpersonalize` | 600 / 60 |

## Run it
```bash
# free: what would this run cost? (no API call, no key needed)
python -m tastealign.datagen.generate --config tastealign/configs/datagen_full.yaml --seed 2026 --dry-run
# look at scenarios + wrong states with NO LLM
python -m tastealign.datagen.preview --family S3 --n 3 --seed 1
# local development with Ollama (free)
export TEACHER_BASE_URL=http://localhost:11434/v1 TEACHER_MODEL=qwen3:4b TEACHER_API_KEY=ollama TEACHER_REASONING=none
python -m tastealign.datagen.generate --config tastealign/configs/datagen_local.yaml --seed 2026 --out data/local/v1
# after a run: does any user message copy an eval-template message? (report; add --out DIR to write the data without those records)
python -m tastealign.datagen.overlap --templates tastealign/eval/templates --data raw/v1
```
The generator is **resumable** (it skips ids already written), **cached** (re-runs cost nothing), and stops **by itself**
at `max_cost_usd` or when the first 50 teacher replies are mostly unusable (exit code 3; run again to resume).
Keys come only from environment variables and are never logged or written.

## Files
| File | Role |
|---|---|
| `schema.py` (top level) | the shared contract: Pref, Event, GoldState, Rejected, MasterRecord |
| `state.py` | rules R1-R6 → GoldState |
| `personas.py`, `events.py`, `distractors.py`, `config.py` | seeded scenario builders for S1-S6 |
| `corrupt.py` | wrong states, one labelled error each |
| `prompts/*.txt`, `prompting.py` | versioned teacher prompts, reply validation |
| `teacher.py`, `budget.py` | OpenAI-compatible client with cache/retries; cost + quality guard |
| `generate.py`, `preview.py` | the CLI |
| `overlap.py` | filter on finished data: drops records whose user messages copy an eval template (never used in a teacher prompt) |

## Contract and temporary stand-ins
* **Constraint strings come from `tastealign/vocab.py`** (owner: knowledge owner). `constraints.py` is only glue: it validates a `Pref`,
  collapses the vegan > vegetarian > pescatarian chain and merges several people (strictest diet, all allergies and dislikes,
  mildest spice, shortest time, lowest budget). In the contract a dislike is a HARD rule (`no mushrooms`); style wishes
  such as `less creamy` live in `Pref.soft`. Feedback (R6) can only create soft constraints.
* **One ingredient checker.** The generator imports `tastealign.knowledge.api` (knowledge owner), the same checker the validators and
  the evaluation use, so training data and eval judge an answer the same way. There is no second copy in `datagen/`.
  `strict=True` is the default: a `?` label ("may contain", e.g. bread = milk?) counts as a violation. We use it to check CHOSEN answers
  and for the forbidden list. We pass `strict=False` (only certain violations) where a wrong claim would corrupt a label:
  proving a rejected answer really breaks its rule (`must_violate`), conflict detection (R5), dropping likes that clash with a diet,
  and `hidden_violators(...)` for S4 (the dish must certainly contain the hidden item).
* **Chosen-answer rule** (`validators/chosen.py: chosen_violations`, config key `chosen_check`): default `allergy_strict` = EU-14 allergies count
  "may contain", diets and dislikes only certain violations. On the RC-02 pilot this rejects 9 of 199 (certain-only 5, all-strict 42; re-scored 2026-12-08 on `main` 280425e, after the shared cleanup in `knowledge/normalize.py`, the cheese and named-meat fixes (#25-#28); before the cleanup, 18, 14 and 55).
  The eval should score with the same function. The teacher still gets the strict forbidden list (`expand`) as a hint to avoid unsure items.
* `stubs/seasonal_stub.py` is still a stand-in for the seasonal table.
* `applying.py` → writes the `Applying (for ...)` line. `SYSTEM_FORMAT` is imported from `response_format.py` (evaluation owner): format only, so the model learns the rules from the data, not the prompt. (Changed 2026-12-08; the RC-02 pilot used the older, longer prompt.)
  A test asserts it is the same object as the eval contract's text.

## Rejected-answer mix
`drop_hard` is the generic filler for S1-S4. In RC-02 it made up 131 of 359 rejected answers (36%), against 34 time errors. Config key
`drop_hard_share` (default 0.4) is the probability that an S1-S4 record also gets it; if no specific error applies it is still used, so every
record has at least one rejected answer. With 0.4, the same 200 scenarios give 299 rejected answers, of which 49 (16%) are `drop_hard`.

## Held-out combinations (kept out of train and val)
The evaluation uses (allergy, cuisine) pairs that training must never contain: sesame+Ethiopian, lupin+German, molluscs+Korean, celery+Mexican,
mustard+Thai, and a meal for 3 people (config keys `holdout_combos`, `holdout_max_people`; `datagen/holdout.py`). A scenario touches a pair when
ANY person in it has the allergy and the cuisine appears anywhere in it (any person's cuisine, or the persona's origin cuisine). Such a scenario is
replaced by the next deterministic draw, so record ids and family counts stay the same. About 2.2% of scenarios are replaced.
The generator never makes a meal for more than 2 people; a test guards that. The RC-02 pilot (made before this) has 4 records with a held-out pair in the gold state.

## Self-admitting rejected answers
In RC-02, 26 of 379 rejected answers said in their own "Why this fits" line that they were wrong ("(mistakenly) retains the expired preference", "while ignoring the vegetarian rule").
`prompting.no_self_admission` now rejects such a reply and the teacher is asked again (same retry budget). The word list matches 27 of the 379 rejected and none of the 199 chosen pilot answers.
It checks only the "Why" line of flawed dish answers (wrong and hidden-item), not refusals. No prompt change, so no version bump.

## Prompt changelog
* **v1**: first versions of all six prompts (see `prompts/`).
* **v2 (conversation)**: a JSON skeleton with one slot per turn, because the 7B local model merged all facts into one message.
* **final-request repair**: `write_final_request_v1` writes the last user turn when the teacher forgets it (flag `final_request_repaired`).
* **stricter checks**: the chosen answer is scanned with a longest-name-first matcher (coconut milk is not milk); a "wrong" answer must
  really break the rule it is labelled with (`must_violate`).
* **conflict v2**: the conflict answer now follows the response contract of the plan: `Conflict: <why>` / `Options: (a) ... (b) ...` / a question. (v1 wrote `Option 1/Option 2/Question`.)
* **conflict v3 + wrong v3 + hidden v2 (length balance)**: in the RC-02 pilot all 50 conflict records had a short chosen answer (median 426 characters) against full-recipe
  rejected answers (about 940), so "shorter wins" was learnable: all 68 full-recipe rejected answers in conflict records were outside the 0.7-1.4 range (median chosen/rejected ratio 0.47); 72 of the 90 outliers overall were in conflict records, the rest were mostly drop_hard. Conflict answers now give a reason per option and must not name the forbidden food in the options (no "without X", "instead of X", "tastes like X"; evaluation owner found these flagged by the shared rule); flawed answers in conflict
  records are asked to be compact (at most 2 steps, one sentence of why). `len_ratio_range` (default 0.7-1.4) makes `make_record` retry a rejected answer whose length is outside the range
  (best effort within `max_attempts`; `checks.rejected[].len_ok` records the result). Estimate on the pilot data, not yet measured on a real run.
* **wrong v1 -> v2 -> v3, hidden v1 -> v2**: v2 added `must_line`, the ingredients the flawed dish must contain, because a small model wrote ordinary dishes for the "wrong" answers
  (the labelled mistake did not happen). v3 (and hidden v2) add `length_line` for the length balance above. The only difference between versions is that one placeholder.
* **conflict v1 -> v2 -> v3** (see the two entries above): v1 wrote `Option 1/Option 2/Question`; v2 follows the response contract; v3 adds a reason per option and forbids naming the forbidden food.
* **English only (#32, 2026-12-08, after the RC-02 pilot).** quality owner found 5 of 36 pilot chats that switched language. The persona line that asked for "a few words of a second language" is removed
  from `personas.py`, and `render_conversation_v1/v2` and `write_final_request_v1` got one rule: write every message in English only. **These three files were edited in place, with no version bump**, so the
  prompt id in a record's provenance does not tell an RC-02 record from an RC-05 one; the release tag does (RC-02: release-20261208-1410; RC-05a and later: release-20261208-1927 or newer).
* **S1 context line (#36, #38, from RC-05a).** Not a prompt file but what the conversation prompt is given: the friend's event said "visiting / cooking together on Saturday" even when the final request was
  "for me", so chats said "we'll cook together" and then asked for a meal "for myself" (S1-train-000000, 000001 and 000003 of RC-05a: all three "for me" records). Now the line depends on who the meal is for.
  For "for me" it only says the friend is visiting and that the user mentions it in passing. The first wording said "separate meal", which gave the ownership answer away (Pavin's review), so #38 softened it.
  `render_conversation_v2` also got one rule (edited in place): do not say or hint that the user cooks for or eats with another person unless the block's Context says so.
  The seeds give the same scenarios as before (the note is set after the random draws); only the note text changes.
* **S1 addressee and consistent wrong answers (#40, from RC-05a and RC-05c).** Code change plus one prompt rule (edited in place, no version bump):
  `render_conversation_v2` now says the final message must say in words who the meal is for, and `check_conversation` (S1 only) rejects a reply whose last message does not name the addressee (me / both of us / the friend by name).
  RC-05c found 2 of 12 S1 records without one, and F1_owner answers that broke their own Applying line. `violable(gold, bad)` lists the gold hard rules a dish that obeys the WRONG state's rules can still break;
  F1_owner and F3_stale_update use it for `must_violate`, so the labelled mistake can really happen, and `drop_hard` only drops a rule whose removal leaves exactly that rule breakable (190 of 2,135 S1-S4 jobs lose a candidate; none is left with nothing breakable).
  The "MUST include" ingredients of a wrong dish no longer break rules it claims to obey, and `really_wrong` rejects a wrong dish that breaks the rules its own Applying line says it follows (rules in `must_violate` are exempt).
* **S2/S3 failures of the first full run (#43, #44, from the stopped RC-05).** RC-05 on release-20261208-2012 was stopped after about 3 minutes: 240 records written, 31 failures, S2 failed 27% and S3 31% (the other families 0-4%). Causes, all in the wrong-answer calls (prompt `write_wrong_v3`, edited in place, no version bump):
  (1) 11 F2_expired_temp failures: the self-admission filter rejected "expired", "mistakenly", "flawed", which our own prompt had handed to the teacher ("already expired", "THE FLAW", "flawed beliefs"); the F2 and F3 directives are reworded and the words "FLAW"/"FLAWED" are gone from the template.
  (2) 2 drop_hard failures on "no raw onion": the rule expands to onion, but a dish listing "onion" is not flagged (it may be cooked), so the teacher could never satisfy it; `violable()` now skips a rule the text check cannot see (`_detectable`).
  (3) 14 "breaks the rules its own Applying line claims" failures (the #40 check; Pavin recovered the replies from the teacher cache): with nothing concrete to break, the teacher invented an "old self" that broke the listed rules (chicken, mushrooms, olives, eggplant, beetroot, eggs), and 4 of the 14 used Parmesan or Gruyere under "vegetarian". The wrong-answer prompt now lists every ingredient the check reads as breaking the rules the answer claims (the same list the chosen-answer prompt gets as its forbidden line).
  `failures.jsonl` now also keeps `last_reply`, the last unusable teacher reply (cut at 2,000 characters), so the cause of a failure can be read.
* **quality owner's review of RC-05a and RC-05d (#49).** Two reviewed batches (19 records S2-S6 from RC-05a, 11 S1 records from RC-05d) found four things, fixed with the same in-place prompt edits (no version bump):
  (1) rejected answers hint at their mistake: "old", "older", "earlier", "assumed", "unintentionally", "still includes" (8 cases). Our own directives had handed the teacher those words ("assumed preferences", "forgot this rule", "ignored the feedback", "mixed up"), so they are reworded, the ban list in `write_wrong_v3` names the words, and `no_self_admission` also rejects them (on the saved records it flags exactly quality owner's 8 and none of the 83 RC-05e answers).
  (2) two answers were written in Spanish (S6-train-000003, S2-train-000025): only the conversation prompts had the English-only rule. Every answer prompt now has it, and `check_english` rejects an answer whose steps or explanation are not English (a dish NAME may be foreign).
  (3) F4_hidden_violation used Gruyere or Parmesan under "vegetarian" (2 of her 3 "F4 not wrong as labelled"): rennet cheeses are no longer in the hidden pool unless the user is vegan.
  (4) S4 chosen answers ignored the requested dish ("pesto pasta", "a savoury stir-fry with a dark sauce"; 2 of 4): for S4 "generic" requests the chosen, hidden and wrong prompts now carry the request, so "answers the request" cannot tell chosen from rejected.
  Not changed: "natural" (all 29 No answers say the first user message bundles several preferences: this is how the skeleton is built) and chosen answers that miss a soft cuisine or time (code cannot check them).
* **wrong v2** (see above) and **run loop**: a teacher call that still fails after its retries costs one record (logged in `failures.jsonl`), not the whole run.

## What changed after the RC-02 pilot (8 December 2026)
Everything below happened between the pilot (release-20261208-1410) and the full RC-05 run (the release tag is in `runs/RC-05.yaml`), most of it because of the pilot reviews (knowledge owner: 18 flagged chosen answers;
quality owner: 36 records). PR numbers are in `PavinSP/tastealign-uni`.

| PR | Change | Why |
|---|---|---|
| #16-#20 | hyphen compounds, "substitute B for A", brackets, one shared cleanup in `knowledge/normalize.py` for the ingredient checker and `chosen.py` | 10 of the 18 flagged pilot answers were false flags of the table (paprika = bell pepper, olive oil = "no olives", "gluten-free gochujang", variant dishes expanded to the classic recipe) |
| #24, #26 | a "vegan"/"vegetarian" qualifier covers only the first dish phrase; known dish names with "and" and plant words (cashew, oat, soy) stay plant-based | #20 let a leading "vegan" hide a later "with chicken" (found by a CI test of #23); the first fix over-flagged "vegan mac and cheese" |
| #25 | grana padano, pecorino, gruyere, emmental, comte treated like parmesan (animal rennet) | one cheese rule for every hard cheese |
| #27 | named meat decides sausage/salami ("turkey salami" is not pork); rennet cheese corrections; bare "soy" counts; packaged flour tortillas are not may-contain pork | halal and no-pork users would otherwise get "salami" passed, or every wrap failed |
| #28 | `no pork` and `no beef` count as strict (may contain); halal is strict for pork only (rennet cheese is fine) | decision with evaluation owner and Pavin, so the scorer and the generator judge the same way |
| #29 | `overlap.py`: eval-template overlap filter, 7-word runs; one distractor replaced | 10 of 199 pilot records contained the line "my sister is visiting next month", which is also an eval template line |
| #30, #35 | `datagen_batch.yaml` + RC-05a card: a 24-record real batch before the full run | plan 02: review a small real batch before spending the full budget |
| #31 | `chosen_violations(expand_dishes=False)` | lets the scorer read a dish NAME literally ("butter chicken" still contains chicken; "miso soup" does not become dashi) |
| #32 | English only; rejected answers with more than one mistake are accepted and the docs say so | quality owner: 5 of 36 chats switched language, 16 of 36 had a rejected answer with more than one mistake (decision by Pavin) |
| #36, #38, #37 | S1 context line agrees with the final request; RC-05c card to re-check 12 S1 records | RC-05a: all 3 "for me" S1 records said "we'll cook together" and then asked "for me" |
| #40 | S1 final request must name the addressee; `violable()` for F1_owner, F3_stale_update and drop_hard; wrong dishes obey their own Applying line; RC-05d card | RC-05c: 2 of 12 S1 records had no addressee; 9 of 43 wrong-dish rejected answers (7 of 15 F1_owner) contradicted their own Applying line |
| #49 | admission words reworded and filtered; English-only answer prompts + `check_english`; no rennet cheese as F4 hidden item; S4 request reaches chosen/hidden/wrong prompts; RC-05f check config | quality owner's review of RC-05a (19 records) and RC-05d (11 S1 records) |
| #48, #51 | 318 ingredients (everyday vegetables, fruit, fish, herbs, dairy, spreads); the cabbage family breaks "no cabbage" | table coverage found in review (knowledge owner) |
| #50 | RC-05f card (30 each S1, S4, S6) | check quality owner's four findings on fresh records before the full run |
| #52 | rejected answers no longer say "the assistant's soft preferences": F1/F2/F3/F6/drop_hard directives reworded, `_ADMITS` also catches "assistant", "believes", "previous", "assumed" | RC-05f: 12 of 131 rejected answers named "the assistant", which tells them apart from the chosen answer |
| #56, #57 | F4 hidden item: no gelatin for halal-only users, "peanut satay sauce" / "hazelnut spread (made with skimmed milk powder)" written out, dish must be believable; F6_ignored_feedback directive demands the opposite and the text is checked; "required" is an admission word and the wrong-answer prompt says "contains"/"obeys" instead of "MUST include"/"must obey" (the teacher echoed it: 39 of 214 saved answers); lettuce wrap, collard wrap and rice paper rows ("Lettuce Wraps" matched the alias "wrap") | quality owner's review of RC-05f (11 S4/S6 records), Pavin's review of #56 and the RC-05f failure S4-train-000029 |
| #58 | RC-05g card: S1/S4/S6, 30 each (`datagen_rc05g.yaml`, `raw/rc05g`) | re-check after #56 and #57 before the full run |
| #60 | the picked ingredients stay out of the Why line of wrong answers ("featuring X as required ingredients"; other ingredients may still be named, so "Why names an ingredient" does not predict chosen); "needed" joins the ban list; RC-05h card (S1/S4) | RC-05g: 85 of 90 written, all 5 failures were "required" in the Why line of F1_owner/drop_hard answers; Pavin's review of #60 (chosen Why line names an ingredient in 65% of records, wrong ones 71%) |
| #43, #44, #45 | wrong-answer prompt: no echoed 'expired'/'flawed', banned-ingredient list for the rules the answer claims, F2/F3 directives reworded; rules the text check cannot see are skipped; `failures.jsonl` keeps `last_reply`; RC-05e card; RC-05 writes to `raw/v2` | stopped RC-05: S2 failed 27%, S3 31% (own-rules check from #40 only tested on S1, self-admission words from our own prompt, "no raw onion") |
| #74 | new dish "summer rolls" (prawns, pork, peanut dip) in `knowledge/data/dishes.csv`; "summer roll(s)" / "rice paper roll(s)" are no longer aliases of the rice paper row | **S5 regenerated on main will differ from RC-05**: `events.py` picks the S5 dish from `onto.DISHES`, so vegan, no-peanuts and similar targets can now pick summer rolls. **Eval seed-1000 items (S4) also differ**: `eval/generate_items.py` reads `dishes.csv`, so 9 of the 600 seed-1000 eval items change (checked by evaluation owner). RC-05 is unaffected (it runs from release tag 1613) |
| (this PR) | F4 rejected answer is retried when its DISH NAME names a food that breaks a rule (295 of 542 in RC-05 did, e.g. "Paneer Stir-Fry with Fish Stock"), and the hidden-violation prompt forbids it; "opposite" and "contrary" are admission words and the F6_ignored directive no longer says OPPOSITE (60 of 491 F6_ignored Why lines ended "... the opposite of crispness"); RC-11a (pilot), RC-11 (S4/S6 replacement in `raw/v3`), RC-10 reduced to S1, S2, S3, S5 | quality owner's review of the 24-record RC-05 sample |
| (this PR, second fix) | S6 chosen answer is retried if its ingredients or steps contain what the feedback rejects (cream, butter, cheese for "light" / "less creamy"; deep-frying for "low oil": 36 of 488 chosen S6 answers in RC-05, 4 of 22 in RC-11a); a wrong F6_ignored answer is retried if its Why line describes it (oil, cream, rich, heavy, fried, crispy, light, soft) and the directive asks for a plain description; "vegan/vegetarian/halal/gluten-free/dairy-free/pescatarian + friendly/style" are admission words; the teacher's "(typo: ...)" note is stripped from user messages (4 of 3,300 chats); RC-11b (S6 pilot) | quality owner's review of the 10-record RC-11a sample |
| (this PR, third fix) | the F6_ignored Why-line word ban and its check are dropped again (the directive keeps "never mention the user's remark, never compare"); the S6 chosen check, hedge words and typo strip stay | RC-11b: 16 of 30 written, 9 failed, all 9 were the F6_ignored wrong answer (4 "does not go against the feedback", 5 empty or cut-off replies); RC-11a had S6 30/30 without the ban |
| (this PR, after #80) | F4 dish-name check ignores generic form words (wrap, noodle, pasta, sandwich, burger, bun, toast, bread) unless the hidden item itself is in the name; the hidden prompt asks for a plain dish name; the abort guard counts only live (uncached) replies | RC-11a: S4 wrote 24 of 30 (4 of the 6 failures were only "Wrap" / "Noodle Bowl" under "no gluten", 1 was "Creamy Mayo Dressing" under "no eggs", 1 had no Dish line); RC-10 stopped at $0.00 because the retried failed ids replayed cached bad replies (20 of 50 "invalid") |

**Pilot numbers across these changes** (chosen answers the default rule rejects, of 199): 18 before #16-#20, 9 on main e10fc2f, 9 on main 280425e (not the same 9: a pescatarian parmesan record passes since #27, a vegetarian gruyere record is flagged since #25).
Certain-only 14 -> 5 -> 5, all-strict 55 -> 46 -> 42.

**RC-05f (30 each S1, S4, S6; release-20261209-1147)**: 89 of 90 written, 328 teacher calls, 11 invalid, $0.15 by the log. 0 non-English answers, 0 admission words, 0 chosen violations in the three modes, all 10 S4 "generic" requests served,
all 29 F4 hidden items clearly violate, 0 of 131 rejected answers outside the length range. Two findings: 12 of 131 rejected answers say "the assistant" (#52) and S4-train-000029 failed because "Lettuce Wraps" matched the alias "wrap" of flour tortilla and flagged "no gluten" (new `lettuce wrap`, `collard wrap`, `rice paper` rows in `ingredients.csv`).

**RC-05c (12 S1 records, release-20261208-1939)**: 12 of 12 written, 43 teacher calls, $0.02 by the log. Two records had no addressee in the final message and several F1_owner answers contradicted themselves, which led to #40.
**RC-05d (same 12 S1 records, release-20261208-2012)**: 11 of 12 written (S1-train-000007: F1_owner kept missing "Why this fits:"), 45 teacher calls, 3 invalid, $0.02 by the log. Every final message names the addressee, 0 chosen violations in the three modes,
0 self-contradicting wrong answers. The teacher repeats one phrase ("for myself" in 5 of 6 self records, "for both of us (X and me)" in all 4 shared ones); accepted for RC-05.

**RC-05 stopped on purpose (release-20261208-2012)**: 240 records, 31 failures, 1,111 teacher calls, 134 invalid (12%), $0.52 by the log. S2 27% and S3 31% failures, see #43. `raw/v1` is kept, not mixed into the new run (`raw/v2`).
**RC-05e (30 S2 + 30 S3, release-20261208-2115)**: 60 of 60 written, 0 failures, 210 teacher calls, 3 invalid, $0.05 by the log. 0 chosen violations in the three modes, 0 self-contradicting and 0 self-admitting wrong answers, 82 of 83 inside the length range.
**quality owner's review (30 records, before #49)**: of the 19 records S2-S6 (RC-05a), `chosen_right` 14, `rejected_wrong_as_labelled` 16 (the 3 No are all S4), a rejected answer admits its mistake in 6, something odd in 2 (one answer in Spanish, one invented context); of the 11 S1 records (RC-05d), `chosen_right` 8, `rejected_wrong_as_labelled` 11, admits in 2. `natural` was No in all but one record, for the bundled first message (see #49).
Not measured by code: 42 of the 83 wrong answers break no gold hard rule (all 30 F2, 12 of 30 F3); the mistake there is a temporary or soft preference, so a reviewer has to judge it.

**RC-05a (24 records requested, 23 written, release-20261208-1927)**: 101 teacher calls, 6 invalid replies, $0.05 by the log. No chosen answer breaks a hard rule in any of the three modes, 0 records overlap an eval template,
no chat switches language, and 4 of 38 rejected answers are outside the 0.7-1.4 length range (`checks.rejected[].len_ok` is false 4 times; best effort). One record failed: the `F2_expired_temp` rejected answer kept saying it was "expired", and the self-admission filter dropped it
(S2-train-000000). The S1 problem above is the main finding of this run.
