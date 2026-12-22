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

# Model Card — tujia-llm v0.10

## Overview

`tujia-llm-8b-v0.10` is the current release of a Tujia language generation model, released as a
LoRA adapter. The release remains a **research preview**: it establishes availability and
substantially improves retrieval and tone-preserving output over v0.6, not authoritative
translation quality. The base model is **`Qwen/Qwen3-8B` (base version)**; training and
inference use its MLX conversion, `mlx-community/Qwen3-8B-bf16`. The base is not an instruct
model, so all instruction-following behaviour comes from this adapter's SFT.

The release corresponds to the 2,500-step checkpoint of the internal v0.10 training stage. It
covers Chinese↔Tujia word lookup and sentence translation, plus Tujia→English. v0.10 adds
verified sentence pairs, four-point language-survey material, and point-labelled dictionary
entries. All IPA is normalised through **TujiaNLP 0.7.1** (`normalize_ipa`): aspiration
`h → ʰ`, glyph variants and tone superscripts are unified, while each variety's original tone
values are preserved — tone values are **not** merged across dialects.

**This is a research preview intended to establish availability, not translation quality.**

## Training

| Item | Value |
|---|---|
| Base | Qwen/Qwen3-8B (base, bf16; MLX: mlx-community/Qwen3-8B-bf16) |
| Fine-tuning | LoRA, rank 16, 16 layers, scale 32, dropout 0.05 |
| Steps | cumulative 101,500: 35,000 (v0.1) + 12,000 (v0.2) + 12,000 (v0.4) + 10,000 (v0.6) + 10,000 (v0.7) + 10,000 (v0.8) + 10,000 (v0.9) + 2,500 (v0.10, this release) |
| Batch size / sequence length | 4 / 512 |
| Learning rate | 2e-5 → 1e-5 early stages; 5e-6 from v0.7 onward |
| Training samples (v0.10 recipe) | 335,978 rows; 218,945 unique prompt–answer pairs; valid 3,082 |
| Tone audit | 0 missing-tone rows across 335,978 train / 3,082 valid |

Data composition for the v0.10 stage (all internal; not distributed with the weights):

- v0.9 base rows after removing legacy county-level dialect prompts (30,143 rows) — 273,982
- 333 unique verified sentence pairs, both directions, ×4 upsampling
- 6,063 unique language-survey word entries and 315 sentences across four survey points
  (保靖 / 龙山 / 碗米坡 / 泸溪潭溪), original tone values kept, point label added to the prompt
  (×2 upsampling)
- 8,443 unique source-point dictionary entries rebuilt from the merged lexicon
  (保靖 / 龙山 / 永顺 / 来凤 / 泸溪潭溪 / 仙仁), ×2 upsampling
- 6 new verified entries from 《常用土家语》 that were not already in the base

Task mix after merging:

| Type | Rows |
|---|---|
| Chinese word → Tujia (`lookup_zh`) | 62,419 |
| Chinese → Tujia sentence (`translate_zh`) | 87,713 |
| Tujia → Chinese sentence (`translate_tj`) | 82,843 |
| Tujia → English sentence (`translate_en`) | 30,500 |
| Tujia word → Chinese (`lookup_tj`) | 70,908 |
| Other | 1,595 |

Training text carries **Ye pinyin (ASCII)**; IPA is emitted as an output field so the tokenizer
does not split phonetic symbols. Gold evaluation sets are excluded by `w_fold` and text hash;
the final leak check is empty. Unverified material (7 pending Laifeng song lines, 193 unverified
sentences, sources without IPA) is excluded from training.

## Evaluation

Gold sets are frozen (`eval/manifest.json`, seed 42) and excluded from training by text hash.
All numbers below are measured under the **unified TujiaNLP tone-preserving normalisation**
(`normalize_ipa(..., tone_style="ascii", keep_tone=True)`), applied to both prediction and gold.
They are not directly comparable to numbers from earlier releases, which were computed before
tone preservation was enforced.

| Metric | v0.6 (unified) | v0.8 | v0.9 | **v0.10 (this release)** |
|---|---|---|---|---|
| Lexicon 500, first-candidate exact | 6.8% | 16.2% | 17.6% | **19.2%** |
| Lexicon 500, edit similarity | 0.5052 | 0.6161 | 0.6237 | **0.6381** |
| Lexicon 500, similarity ≥0.8 | 14.8% | 32.0% | 34.4% | **36.6%** |
| Single-entry 250, exact | 2.8% | 2.0% | 3.2% | **3.2%** |
| Single-entry 250, similarity | 0.4391 | 0.4508 | 0.4464 | **0.4691** |
| Single-entry 250, similarity ≥0.8 | 9.2% | 10.4% | 8.0% | **13.6%** |
| Sentences 100, IPA similarity | 0.3577 | 0.4767 | 0.4703 | **0.4938** |

Sentence similarity is a character-sequence similarity ratio on IPA with tones kept, not an
accuracy figure. Whole-sentence decoding is used (generation cap 320 tokens, matching the
longest gold sentence).

Supplementary real-use set (100 prompts; 20 lookup-zh, 10 lookup-tj, 20 translate-zh,
10 translate-tj):

| Task | v0.10-2.5k |
|---|---|
| Chinese word → Tujia (`lookup_zh`, similarity) | 0.4252 |
| Tujia word → Chinese (`lookup_tj`, similarity) | 0.2167 |
| Chinese → Tujia sentence (`translate_zh`, similarity) | 0.4936 |
| Tujia → Chinese sentence (`translate_tj`, similarity) | 0.1500 |

Dialect coverage: v0.10 trains and evaluates across several points with original tone values
(for example 保靖, 龙山, 永顺, 来凤, 碗米坡, 泸溪潭溪, 仙仁). Prompts can carry a point label such
as `（保靖话）`; without a label the model follows the dominant Northern forms. Southern Tujia
(Luxi) remains the weakest variety, as in every previous release.

## Intended use

**Suitable for**

- Assisted annotation and candidate generation in linguistic research
- Translation drafts in prototypes
- Cross-checking during lexicography (human confirmation required)

**Not suitable for**

- Publication, educational materials, or official documents without review
- Medical, legal, or public-safety contexts
- Folk songs, ritual language, poetry, and other low-resource registers

## Known limitations

1. **Exact lookup is still below 20%.** The model often emits multiple candidates
   (e.g. `zɤ⁵³；zɤ⁵⁵`); counting any candidate within edit similarity 0.8 as a hit raises the
   lexicon-500 figure to 36.6%.
2. **Sentence similarity is 0.494.** Long narrative sentences still lose their second half or
   repeat; tone values and point-specific variants can drift in long output.
3. **Uneven vocabulary coverage.** High-frequency and monosyllabic words are reliable;
   low-frequency concrete nouns (斗笠 "bamboo hat", 蓑衣 "straw rain cape") are invented.
4. **No refusal mechanism.** Out-of-vocabulary words produce syllables that are not in any
   lexicon; use the CLI's dictionary-backed lookup for refusal.
5. **Loanword bias.** Kinship terms still default to Chinese loanwords in some contexts.
6. **Limited variety coverage.** Point labels help the trained points, but there is no automatic
   variety detection and Southern Tujia (Luxi) remains weak.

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

Release numbers match internal training versions. v0.3, v0.5, v0.7–v0.9 were internal
iterations; only released versions are listed as public downloads.

| Version | Steps | Notes |
|---|---|---|
| v0.1 | 35,000 | Internal only |
| v0.2 | +12,000 continued | First public release |
| v0.3 | 25,000, dialect-filtered, from base | Negative result; not released |
| v0.4 | +12,000 continued | Dictionary examples & song lyrics added |
| v0.5 | +12,000 continued | Variety-conditioned prompts at 27% of data; internal |
| v0.6 | +10,000 continued | Previous public release; variety-conditioned prompts at 11% |
| v0.7 | +10,000 continued | Gold-leak removal and long-sentence data cleanup; internal |
| v0.8 | +10,000 continued | Prompt-target consolidation, long sentences upsampled; internal |
| v0.9 | +10,000 continued | Unified phrase pair and entry additions; internal |
| v0.10 | +2,500 (this release) | Point-labelled language-survey material, original tone values, TujiaNLP-normalised IPA; best lookup and sentence similarity |

A post-v0.10 from-scratch line (v1.0–v1.3, 2026-12-21/22) was trained on deduplicated data
from the base model and with weak-item reweighting, reaching 180,000 steps. It improved
specific long-sentence/lookup slices but did not surpass v0.10-2.5k overall, so it is not
released.

The 2,500-step checkpoint was chosen over the 5,000/7,500/10,000 checkpoints because it has
the best overall balance of lexicon exactness, lexicon similarity and sentence similarity;
the later checkpoints trade some sentence score for slightly higher exact lookup.
