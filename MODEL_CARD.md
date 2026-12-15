---
license: other
license_name: research-preview
license_link: https://github.com/ibaibing/tujia-llm/blob/main/NOTICE
base_model: Qwen/Qwen3-8B
library_name: mlx
pipeline_tag: text-generation
language:
  - zh
  - en
tags:
  - tujia
  - low-resource
  - lora
  - mlx
---

# Model Card — tujia-llm v0.6

## Overview

`tujia-llm-8b-v0.6` is the current release of a Tujia language generation model, released as a
LoRA adapter. The release is a **research preview**: it establishes availability, not translation
quality. The base model is **`Qwen/Qwen3-8B` (base version)**; training
and inference use its MLX conversion, `mlx-community/Qwen3-8B-bf16`. The base is not an
instruct model, so all instruction-following behaviour comes from this adapter's SFT.

The model covers Chinese↔Tujia (Northern dialect, Longshan standard) word lookup and
short-sentence translation, plus Tujia→English. v0.6 is the v0.4 recipe continued for 10,000
steps with variety-conditioned prompts at 11% of the data; it has the best exact word-lookup of
the released checkpoints (9.0% against v0.2's 5.8%). v0.2 remains the GGUF build and the CPU demo.

**This is a research preview intended to establish availability, not translation quality.**

## Training

| Item | Value |
|---|---|
| Base | Qwen/Qwen3-8B (base, bf16; MLX: mlx-community/Qwen3-8B-bf16) |
| Fine-tuning | LoRA, rank 16, 16 layers, scale 32, dropout 0.05 |
| Steps | 35,000 (v0.1) + 12,000 (v0.2) + 12,000 (v0.4) + 10,000 (v0.6, this release) |
| Batch size / sequence length | 4 / 512 (continued stages) |
| Learning rate | 2e-5, then 1e-5 |
| Final validation loss | 0.918 (v0.2); 0.829 (v0.6 continued stage) |
| Training samples | 236,316 instruction samples |

Data composition (all internal; not distributed with the weights):

| Type | Rows |
|---|---|
| Dictionary and entry tasks | ~128,000 |
| Dictionary examples and collocations | ~25,000 |
| Chinese–Tujia parallel pairs | ~64,000 (both directions) |
| Sentence-segmentation samples | 3,769 |
| Collocation-weighted samples | 10,221 |

Training text carries **Ye pinyin (ASCII)**; IPA is emitted as an output field so the
tokenizer does not split phonetic symbols.

## Evaluation

Gold sets are frozen (`eval/manifest.json`, seed 42) and excluded from training by
text hash.

| Metric | Base | v0.2 | v0.4 | v0.5 | v0.6 |
|---|---|---|---|---|---|
| Lexicon 500, first-candidate exact | 0% | 5.8% | 8.8% | 6.0% | **9.0%** |
| Lexicon 500, edit similarity | 0.020* | 0.511 | **0.542** | 0.515 | 0.527 |
| Lexicon 500, similarity ≥0.8 | — | 14.0% | **18.4%** | 15.4% | 16.8% |
| Single-entry 250, exact | 0% | 2.4% | 2.0% | 2.4% | 2.8% |
| Single-entry 250, similarity | 0.024* | 0.449 | 0.420 | 0.441 | 0.449 |
| Single-entry 250, dialect-prompted | — | — | 0.432 | **0.461** | 0.459 |
| Sentences 100, similarity (split decoding) | 0.082 | 0.4511 | 0.4528 | **0.4675** | 0.4486 |
| Song lyrics, 12 lines, similarity | — | 0.5159 | 0.5200 | **0.5622** | 0.5363 |

\* Base model evaluated on the first 100 items only. The lyrics row was re-measured for all four
adapters with one command in 2026-12 (`--split-sent`, `llm_holdout_songs.jsonl`); it replaces the
0.583 in the v0.2 report, which came from an earlier qualitative run.

Dialect breakdown on the single-entry set (dialect-prompted): v0.5 — Baojing 0.495, Luxi 0.349;
v0.6 — Baojing 0.483, Luxi 0.256 (n=17, high variance). Luxi remains the weakest variety in every
release.

For reference, the v0.2 adapter without any hint scored Longshan (123 items) 0.481, Baojing (60)
0.428, Luxi (17) 0.284. The model always emits Longshan forms, so non-Longshan items measure
variety mismatch rather than translation error.

## Intended use

**Suitable for**

- Assisted annotation and candidate generation in linguistic research
- Translation drafts in prototypes
- Cross-checking during lexicography (human confirmation required)

**Not suitable for**

- Publication, educational materials, or official documents without review
- Medical, legal, or public-safety contexts
- Folk songs, ritual language, poetry, and other low-resource registers
- Southern Tujia (Luxi) or non-standard varieties such as Baojing

## Known limitations

1. **Exact lookup is only 9.0%.** The model often emits multiple candidates
   (e.g. `zɤ⁵³；zɤ⁵⁵`) and tone values (53/55) vary. Counting any candidate within edit
   similarity 0.8 as a hit raises accuracy to 16.8%.
2. **Sentence similarity is 0.45.** Long sentences lose their second half;
   35% of samples showed repetition degeneration before split decoding, 7% after.
3. **Uneven vocabulary coverage.** High-frequency and monosyllabic words are reliable;
   low-frequency concrete nouns (斗笠 "bamboo hat", 蓑衣 "straw rain cape") are invented.
4. **No refusal mechanism.** Out-of-vocabulary words produce syllables that are not in any lexicon.
5. **Loanword bias.** Kinship terms default to Chinese loanwords (`a²¹ko⁵⁵` for 阿哥)
   rather than folk-song forms (`lo⁵⁵pa⁵⁵tiɛ⁵⁵` for 倮巴爹).
6. **Limited variety support.** v0.6 accepts a dialect hint in the prompt (`（保靖话）` etc.) and
   raises Baojing similarity from 0.442 to 0.483, but Luxi stays at 0.256 and there is no automatic
   variety detection. Without a hint the output is Longshan standard.

## Data and licensing

- All training corpora are `license=internal-only` and are **not distributed** here.
- Weights are research-use only under [NOTICE](NOTICE); the base model retains its
  original license (Apache-2.0) and attribution requirements.
- Speaker consent (`voice_consent`) has not been confirmed per source. Any commercial
  use or redistribution requires a full rights review.
- This repository contains no dictionary data; retrieval must be supplied by the user.

## Ethics and community

Tujia is an endangered language. Model output may contain incorrect phonetic
transcriptions. If used in teaching or community material, outputs should be reviewed by
native speakers or linguists. Consultation with Tujia communities is recommended before
publishing derivatives.

## Version history

Release numbers match internal training versions.

| Version | Steps | Notes |
|---|---|---|
| v0.1 | 35,000 | Internal only |
| v0.2 | 35,000 + 12,000 continued | First public release; still the GGUF build and the CPU demo |
| v0.3 | 25,000, dialect-filtered, from base | Negative result; all metrics below v0.2, not released |
| v0.4 | +12,000 continued | Dictionary examples & song lyrics added; best edit similarity (0.542) |
| v0.5 | +12,000 continued | Variety-conditioned prompts at 27% of data; best sentence (0.4675), lyric (0.5622) and Baojing (0.495) scores, lookup regressed to 6.0% |
| v0.6 | +10,000 continued | **This release.** Variety-conditioned prompts at 11% of data; best exact lookup (9.0%) and dialect-prompted coverage (0.459) |

A 2,000-step "northern replay" stage after v0.6's main run was evaluated and discarded: it reduced
exact lookup from 9.0% to 6.8% and did not restore other metrics. The v0.6 adapter is the checkpoint
before that stage.

Experiments v0.3–v0.6 start from the v0.2 adapter rather than the base model. Side-by-side
inspection of the same 20 queries shows v0.4–v0.6 are nearly indistinguishable to a human reader;
their metric gaps correspond to 1–3 gold items. The differences that a reader can notice are
concrete errors — pinyin leaking into IPA (`cuo⁵³`), non-standard tone values (`kʰu⁵⁴`), lost
aspiration (`ku⁵⁵tsa⁵⁵`), and repeated phrases — not the similarity score itself.
