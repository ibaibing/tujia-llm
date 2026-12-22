# Evaluation — tujia-llm v0.10

Date: 2026-12-22. Frozen sets: `tujia-multimodal-corpus/eval/` (seed 42).
Release checkpoint: `tujia-lora-ipa-qwen3-8b-v010-2k5` (v0.9 + 2,500 continued steps).

## Evaluation sets

| File | Items | Description |
|---|---|---|
| `llm_gold_lexicon_500.jsonl` | 500 | Multi-source entries, stratified by source |
| `llm_gold_single_250.jsonl` | 250 | Single-sense entries across Longshan, Baojing, Luxi, etc. |
| `llm_gold_sentences_100.jsonl` | 100 | Sentence pairs with Ye-pinyin gold |
| `llm_gold_sentences_100_ipa.jsonl` | 100 | Same sentences with tone-bearing IPA gold; 92 are long narrative sentences |

All gold items are excluded from training by `w_fold` and text hash.

## Normalization

Evaluation is done under one convention via TujiaNLP 0.7.1:

```python
normalize_ipa(text, tone_style="ascii", keep_tone=True)
```

Applied to both prediction and gold; whitespace is removed and `ȵ/ɲ → n` before character
similarity. Tone values are kept, so a missing or wrong tone is a mismatch. Numbers from before
this change (2026-12-19) are not directly comparable.

## Main results

| Metric | v0.6 (unified) | v0.7 | v0.8 | v0.9 | **v0.10-2.5k** |
|---|---|---|---|---|---|
| Lexicon 500, exact | 6.8% | 7.6% | 16.2% | 17.6% | **19.2%** |
| Lexicon 500, edit similarity | 0.5052 | 0.5210 | 0.6161 | 0.6237 | **0.6381** |
| Lexicon 500, similarity ≥0.8 | 14.8% | 16.8% | 32.0% | 34.4% | **36.6%** |
| Single-entry 250, exact | 2.8% | 2.8% | 2.0% | 3.2% | **3.2%** |
| Single-entry 250, similarity | 0.4391 | 0.4591 | 0.4508 | 0.4464 | **0.4691** |
| Single-entry 250, similarity ≥0.8 | 9.2% | 12.4% | 10.4% | 8.0% | **13.6%** |
| Sentences 100, Ye-pinyin similarity | 0.1752 | 0.1683 | 0.1951 | 0.1862 | **0.1953** |
| Sentences 100, IPA similarity | 0.3577 | 0.4264 | 0.4767 | 0.4703 | **0.4938** |

Sentence similarity is a character-sequence similarity ratio (tone kept), not an accuracy
figure. Whole-sentence decoding uses a 320-token cap, matching the longest gold sentence.

## v0.10 checkpoint selection

v0.10 was trained for 10,000 steps from v0.9; the 2,500-step checkpoint was released.

| Metric | 2,500 | 5,000 | 7,500 | 10,000 |
|---|---:|---:|---:|---:|
| Lexicon 500, exact | 19.2% | **21.4%** | 17.6% | 18.8% |
| Lexicon 500, similarity | **0.6381** | 0.6332 | 0.6263 | 0.6377 |
| Lexicon 500, ≥0.8 | 36.6% | **36.8%** | 33.4% | 35.2% |
| Single-entry 250, similarity | **0.4691** | 0.4631 | 0.4501 | 0.4579 |
| Sentences 100, IPA similarity | **0.4938** | 0.4780 | 0.4665 | 0.4595 |

The 5,000-step checkpoint has slightly higher lexicon exact (21.4%), but lower overall
similarity and sentence score; 2,500 is the best balanced checkpoint.

## Real-use set

100 hand-written prompts covering four tasks (20 lookup-zh, 10 lookup-tj, 20 translate-zh,
10 translate-tj). Similarity uses the same TujiaNLP normalization; "contains" checks whether
the gold form appears in the output.

| Task | v0.10-2.5k |
|---|---|
| Chinese word → Tujia (`lookup_zh`, similarity) | 0.4252 |
| Tujia word → Chinese (`lookup_tj`, similarity / contains) | 0.2167 / 0.10 |
| Chinese → Tujia sentence (`translate_zh`, similarity) | 0.4936 |
| Tujia → Chinese sentence (`translate_tj`, similarity) | 0.1500 |

## Not released: v1.x from-scratch line

After v0.10, a deduplicated from-base line (v1.0, 120k steps) and weak-item reweighted
continuations (v1.1–v1.3, up to 180k steps) were evaluated. The best checkpoints reached:

| Checkpoint | Lexicon500 sim | Sentences100 IPA | lookup_zh | translate_zh |
|---|---:|---:|---:|---:|
| v0.10-2.5k (released) | **0.6381** | **0.4938** | 0.4252 | 0.4936 |
| v1.2-150k | 0.5853 | 0.4048 | 0.4338 | 0.4707 |
| v1.2-155k | 0.5742 | 0.4011 | 0.4468 | 0.5032 |
| v1.3-180k | 0.5705 | 0.4237 | **0.4736** | 0.4593 |

The v1 line improved long-sentence and some lookup slices but never surpassed v0.10-2.5k
overall, so v0.10 remains the release.

## Reproduction

```bash
python3 scripts/eval_lora.py \
  --model Qwen3-8B-bf16 \
  --adapter adapters/tujia-lora-ipa-qwen3-8b-v010-2k5 \
  --out logs/eval_v010_2k5_gold.json

python3 scripts/eval_lora.py \
  --model Qwen3-8B-bf16 \
  --adapter adapters/tujia-lora-ipa-qwen3-8b-v010-2k5 \
  --sent-only \
  --sent-file llm_gold_sentences_100_ipa.jsonl \
  --out logs/eval_v010_2k5_sent_ipa.json
```
