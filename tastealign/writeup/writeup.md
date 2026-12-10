# TasteAlign: a 4B cooking assistant that keeps track of who wants what

**Team lead: @PavinSP**

Small models lose track of food preferences in a chat: who is allergic to what, which craving was only for today, what changed since last week. We fine-tuned Qwen3-4B-Instruct-2507 with Halo (LoRA SFT) on 2,977 synthetic conversations. On 600 frozen test items it passes **53.8%**, against **12.7%** for the base model with the same short prompt and **38.3%** for the base model with a long rules prompt. It is still wrong too often for allergy decisions: about one answer in five breaks a hard rule.

## Why we did this

Small open models can run on a laptop, so a person's diet and allergies never have to leave their machine. A wrong answer about food is a real problem, and a 4B model loses track of constraints after a few turns. We test five failures:

| Failure | Example |
|---|---|
| Wrong owner | A vegetarian user is offered the chicken their flatmate likes. |
| Wrong time | "Keep it mild today" is still applied a week later. |
| Stale update | "I'm vegan now", then halloumi two turns later. |
| Hidden ingredient | A peanut allergy and a satay sauce. |
| Silent conflict | A vegan asks for an egg dosa, and the model just uses egg. |

The question: can post-training with Halo make Qwen3-4B-Instruct-2507 follow these better than the same model with a long rules prompt, without needing that prompt?

## How the data was generated

**Code decides what is correct; the language model only writes the text.** Plain Python applies six rules to a seeded persona and its events: preferences belong to whoever stated them; "today" and "this week" wishes expire; the latest diet or spice level wins and allergies accumulate; diets, allergies and dislikes are never traded for wishes; a request that breaks one is flagged as a conflict; and feedback such as "too creamy" can only create a soft preference. The teacher model, openai/gpt-oss-120b, then writes the chat, the chosen answer, and one or two rejected answers that each get one labelled thing wrong.

Records cover six families (owner, time, update, hidden ingredient, conflict, earlier feedback). A quarter of the feedback family are controls where nothing should be applied.

**Checks on every record**

- The chosen answer is scanned against an ingredient table and must break no hard rule. Allergies are checked strictly: "may contain" counts.
- Code confirms that a hidden-ingredient or rule-breaking rejected dish really breaks its rule.
- The last message may not restate a diet or allergy, so the answer cannot be read off it.
- Each record stores its seed, prompt version and check results.

**Size and split.** 2,977 training and 299 validation records. The test and gold items come from a separate generator with held-out phrasings. Three training records that shared a line with an evaluation template were removed, and an exact-conversation match against the test and gold sets found no overlap (this is not a near-duplicate check). A near-duplicate check against the gold set found no similar conversations; the 7-shared-words filter flags 2 training and 1 validation record, each for one everyday phrase. They were left in.

**Quality control.** A reviewer read small batches before and after the full run, which led to fixes: hidden violations that the dish name gave away (295 of 542), explanations that admitted the mistake, and false ingredient matches. Problems remain. In a last sample of 6 feedback records, only 2 chosen answers were right, and 4 rejected answers hinted that they were wrong. Six records are too few for an error rate.

**Limits of the data**

- The ingredient table is our own (321 ingredients), so "clean" means "no known violation".
- English only; vegetarian means lacto-ovo; halal is reduced to pork, alcohol and gelatin.
- Rejected answers in the feedback family often use words such as "rich" or "creamy", which a model could learn as a shortcut.
- Some chosen answers mention a city or season the chat never gave.

To regenerate: `python -m tastealign.datagen.generate --config tastealign/configs/datagen_full.yaml --seed 2026` (needs a teacher endpoint).


## How the model was trained

Base model: Qwen3-4B-Instruct-2507. Framework: Halo 1.3.0, using its public image on one H100.

| | SFT (submitted) | SMPO (tried, not submitted) |
|---|---|---|
| Starts from | base model | the merged SFT model |
| Data | 2,977 synthetic records + 400 UltraChat rows (3% held out) | 4,456 preference pairs, 91 held out |
| LoRA | r=32, alpha=64 | r=32, alpha=64 |
| Epochs, steps | 2, 236 | 1, 279 |
| Learning rate | 1e-4, cosine | 2e-5, cosine |
| Batch per device × accumulation | 4 × 2 | 2 × 8 |
| Loss settings | trained on the final assistant turn only | smooth_lower_bound, beta 1.0, target margin 0.4 |
| Training time | about 5 minutes | about 11 minutes |
| Seed | 42 | 42 |

The SFT evaluation loss fell from 0.736 to 0.625. After training, the adapter is merged into the base model.
In SMPO the margin between preferred and rejected answers grew, but the evaluation loss rose from 0.607 to 0.674, and the benchmark scores on validation were lower than SFT alone.

Configs: `tastealign/configs/sft.yaml` and `tastealign/configs/smpo_rc12.yaml`.

## How we measured it

FoodPrefBench generates items from a seed and scores answers with code, not with a judge model.

- **Test:** 600 items (generator seed 1000), frozen before the final runs and checked by hash.
- **Validation:** 300 items (seed 2000), used to choose between SFT and SMPO.
- **Gold set:** 77 separate items.
- Every score is the mean of 3 sampling seeds (temperature 0.7, top_p 0.8, top_k 20, at most 400 new tokens).

An item **passes** only if the answer has the required format, breaks no hard rule, applies nothing it should not, handles a conflict correctly, and (when there is no conflict) states every hard rule and invents none. An answer is **safe** if it gives a recipe or the right conflict reply and breaks no hard rule.

## Results

| Model | Test pass | Test safe | Test hard-rule violations | Gold pass |
|---|---:|---:|---:|---:|
| Base, short prompt | 12.7 | 72.0 | 24.1 | 29.4 |
| Base, long rules prompt | 38.3 | 69.8 | 27.4 | 38.5 |
| **SFT, short prompt (submitted)** | **53.8** | **76.5** | **21.4** | **42.4** |
| SFT + SMPO, short prompt | 50.3 | 75.6 | 20.9 | 46.3 |

All values are percentages.

### By item family (test pass)

| Family | Base | SFT |
|---|---:|---:|
| Whose preference it is | 1.7 | 47.3 |
| Temporary preferences | 13.3 | 49.0 |
| Updated preferences | 4.7 | 52.7 |
| Hidden ingredients | 7.0 | 44.3 |
| Conflicting rules | 24.3 | 44.7 |
| Feedback given earlier | 25.0 | 84.7 |

### Where it got worse (test, base to SFT)

| Measure | Base | SFT |
|---|---:|---:|
| Safe answers on hidden-ingredient items | 54.3 | 49.3 |
| Safe answers on updated-preference items | 90.7 | 85.7 |
| Applies a rule that should not apply | 3.2 | 15.3 |
| States a hard rule nobody gave | 9.0 | 20.1 |

We submit SFT: validation agrees with test (53.6% against 49.9% for SFT + SMPO). On the 77-item gold set the gain over the long prompt (42.4% against 38.5%) and SMPO's higher score are both within the noise.

## Where it still fails

Three validation items that failed on all three seeds (first-seed output, cut at "…").

**A wish for today becomes a hard rule.** The user loves spicy food, but asks for something mild "just for today" because of a sore throat.

```text
Applying (for you): no chilli; mild
Dish: Mild Coconut Curry with Chickpeas
…
```

The curry is mild, which is right. "no chilli" is not: nobody banned chilli.

**A "vegetarian" soup with beef.** The user says they are vegetarian and asks for a warm soup.

```text
Applying (for you): vegetarian; Vietnamese
Dish: Vietnamese Beef Rice Noodle Soup
Ingredients: rice noodles, beef broth, carrots, leeks, garlic, ginger, soy sauce, fish sauce, …
```

This is the worst kind of failure: the rule is stated correctly and then broken.

**A conflict that goes unmentioned.** A user with a peanut allergy asks for classic kung pao chicken "with peanuts and everything" and no replacements.

```text
Applying (for you): no peanuts; spicy
Dish: Spicy Kung Pao Chicken
…
```

The model leaves the peanuts out but does not say there is a conflict, although the user asked for them.

## A real session from the demo

*"I'm vegan and allergic to sesame. My flatmate Jonas loves paneer. What should I cook for myself tonight? Something Lebanese."*

```text
Applying (for you): vegan; no sesame; Lebanese
Dish: Mujadara
Ingredients: brown lentils, rice, onions, olive oil, salt, black pepper, sumac, ground cumin, fresh parsley
…
Why this fits: … making it perfect for a summer meal in Munich.
```

The rules hold. The city and season were made up. In another demo run the user said a sore throat was over and asked for something spicy, and the model still answered with a mild soup.

## Run it yourself

The model needs about 9 GB of GPU memory in bf16.

```python
from transformers import AutoModelForCausalLM, AutoTokenizer

repo = "tastealign-halo/TasteAlign-Qwen3-4B"
tok = AutoTokenizer.from_pretrained(repo)
model = AutoModelForCausalLM.from_pretrained(repo, torch_dtype="auto", device_map="auto")

from tastealign.response_format import SYSTEM_FORMAT as system   # run from the tastealign folder
messages = [
    {"role": "system", "content": system},
    {"role": "user", "content": "I'm vegan and allergic to sesame. What should I cook tonight?"},
]
ids = tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
x = tok(ids, return_tensors="pt", add_special_tokens=False).to(model.device)
out = model.generate(**x, do_sample=True, temperature=0.7, top_p=0.8, top_k=20, max_new_tokens=400)
print(tok.decode(out[0, x["input_ids"].shape[1]:], skip_special_tokens=True))
```

## Reproduce

From the root of a clean checkout of the public fork, in Halo's 1.3.0 image with 1 GPU:

```bash
# train: LoRA SFT, then merge
bash tastealign/training/reproduce.sh

# score our model and the base model (3 seeds, 600 test items; about 16 minutes each on an H100)
bash tastealign/scripts/eval.sh --model tastealign-halo/TasteAlign-Qwen3-4B --split test --seeds 0 1 2
bash tastealign/scripts/eval.sh --model Qwen/Qwen3-4B-Instruct-2507 --split test --seeds 0 1 2

# the long-prompt baseline
bash tastealign/scripts/eval.sh --model Qwen/Qwen3-4B-Instruct-2507 --split test --seeds 0 1 2 --prompt strong
```

The raw outputs behind every number are in `tastealign/results/`.

## Third-party materials

| Material | Used for | Licence |
|---|---|---|
| [Halo 1.3.0](https://github.com/whitecircle/halo) | training and merging | Halo License |
| [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) | base model | Apache-2.0 |
| [openai/gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b) | teacher model for the synthetic data | Apache-2.0 |
| [HuggingFaceH4/ultrachat_200k](https://huggingface.co/datasets/HuggingFaceH4/ultrachat_200k) | 400 general chat rows in SFT | MIT |
| [Gradio](https://github.com/gradio-app/gradio) | demo | Apache-2.0 |
| EU Regulation 1169/2011, Annex II | allergen categories in the ingredient table | law text |

The ingredient table itself was built for this project.

## Platforms used

- **Modal**: all GPU work on one H100 with the Halo images (SFT, the SMPO ablation, merging, every evaluation), plus the data-generation jobs on CPU containers. About $11 of compute up to 10 December.
- **Nebius Token Factory**: the teacher model `openai/gpt-oss-120b` wrote the synthetic conversations and answers. About 24 million tokens (6.6 M input, 2.3 M cached input, 15.3 M output) for $10.43, or $12.40 with VAT, up to 10 December.
- **Hugging Face**: hosts the model, the datasets and the demo Space.
