# tujia-llm

LoRA weights and evaluation for Tujia language generation. Current release: **v0.6** (research preview); first public release was v0.2. v0.1 was internal only.

> **Status: research preview.** Suitable for draft lookup and short-sentence translation, not for
> authoritative output. **v0.6** is the recommended build: 9.0% exact word-lookup and 0.527 edit
> similarity on the frozen lexicon-500 set, sentence similarity 0.45. It ships as an MLX adapter
> (Apple Silicon) and as a GGUF build (Windows / Linux / Intel Macs); the CPU demo runs the GGUF.
> See [evaluation](docs/eval-v0.2.md) for details.

## Model

| Item | Value |
|---|---|
| Base model | `Qwen/Qwen3-8B` (base, not instruct); MLX conversion `mlx-community/Qwen3-8B-bf16` |
| Method | LoRA, rank 16, 16 layers, scale 32, dropout 0.05 |
| Weight size | 74 MB (`adapters.safetensors`) |
| Training steps | v0.2: 35,000 + 12,000 continued; v0.6: v0.4 + 10,000 continued |
| Target variety | Northern Tujia, Longshan standard |
| License | Research use only; see [NOTICE](NOTICE) |

## Download

| Channel | Location |
|---|---|
| ModelScope (MLX, v0.6) | [TujiaNLP/tujia-llm-8b-v0.6](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.6) |
| Hugging Face (MLX, v0.6) | [TujiaNLP/tujia-llm-8b-v0.6](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.6) |
| Hugging Face (GGUF, v0.6) | [TujiaNLP/tujia-llm-8b-v0.6-gguf](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.6-gguf) |
| ModelScope (GGUF, v0.6) | [TujiaNLP/tujia-llm-8b-v0.6-gguf](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.6-gguf) |
| ModelScope (MLX, v0.2) | [TujiaNLP/tujia-llm-8b-v0.2](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.2) |
| ModelScope (GGUF, v0.2) | [TujiaNLP/tujia-llm-8b-v0.2-gguf](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.2-gguf) |
| Hugging Face (v0.2) | [MLX adapter](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.2) · [GGUF shards](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.2-gguf) |
| GitHub Releases | `github.com/ibaibing/tujia-llm/releases` → `tujia-llm-8b-v0.6.tar.gz`, `tujia-llm-8b-v0.2.tar.gz` |
| PyPI | `pip install tujia-llm` (Apple Silicon) |

## Install

**Requirements:** macOS 13+, Apple Silicon, Python 3.10+.

| Memory | Flag | Download | Notes |
|---|---|---|---|
| 32 GB+ | default (`bf16`) | ~15 GB | Reference quality |
| 16 GB | `--precision 4bit` | ~4.5 GB | Runs, but output degrades visibly (repetition, tone errors) |

```bash
pip install tujia-llm                                # 0.6.0 from PyPI
pip install dist/tujia_llm-0.6.0-py3-none-any.whl    # offline / local wheel
```

The wheel contains code only. Weights (74 MB) and the base model are downloaded on first run.

## CLI

```bash
tujia-llm info                                  # backend, precision, memory
tujia-llm lookup 酒
tujia-llm translate "大家都过好日子。"
tujia-llm translate "大家都过好日子，土家人们都相好。" --split
tujia-llm translate "zɤ³⁵" --to zh
tujia-llm translate "zɤ³⁵" --to en
```

Options: `--adapter` (local directory or HF repo id), `--precision auto|bf16|4bit`,
`--max-tokens`, `--json`.

```bash
tujia-llm lookup 酒 --adapter /path/to/adapter-dir --json
```

### Dictionary-backed lookup (`--lexicon`)

The adapter has no refusal mechanism, so words outside its vocabulary come back as invented
syllables. Point the CLI at a merged-lexicon JSONL (records with `g`, `w_orth`, `syl`,
`pos`, `variety`) to answer lookups from the dictionary instead — no model load, no sampling:

```bash
tujia-llm lookup 酒 --lexicon ~/dict/lexicon.merged.jsonl
tujia-llm lookup 巧克力 --lexicon ~/dict/lexicon.merged.jsonl   # 词典未收录 → 拒绝生成
tujia-llm lookup 巧克力 --lexicon ~/dict/lexicon.merged.jsonl --allow-generate
```

Or set `TUJIA_LEXICON` once. With a lexicon loaded:

- an exact dictionary hit returns `"source": "lexicon"` with ranked entries (canonical and
  multi-source forms first); the summary line shows the top three, `entries` carries up to eight;
- a miss is refused (`"source": "refusal"`); close entries are returned as `suggestions`;
- after a Tujia translation, `"verify"` reports syllables that cannot be segmented from the
  dictionary's syllable inventory (`"unknown_ratio"`), which is a coarse screen, not a
  correctness check.

On the frozen gold sets the dictionary alone answers 48.0% top-1 / 63.8% within eight
candidates (lexicon 500) and 42.4% top-1 / 54.8% (single-entry 250), against 8.8% and 2.0%
first-candidate exact for the v0.4 adapter. Query normalisation handles `砍/割`-style
multi-sense glosses, `词性` prefixes, and parenthetical variants such as `擦黑（黄昏）`.

For development, `python scripts/infer.py` offers the same prompts without installation.

## Windows / CPU (GGUF)

The MLX build is Apple Silicon only. For Windows, Linux, and Intel Macs use the GGUF build
with llama.cpp or Ollama — see [docs/windows-gguf.md](docs/windows-gguf.md).

| File | Size | Memory |
|---|---|---|
| `gguf/tujia-llm-8b-v0.6-Q4_K_M.gguf` | 4.7 GB | 16 GB+ |
| `gguf/tujia-llm-8b-v0.6-f16.gguf` | 15 GB | 20 GB+ |

Q4_K_M keeps word lookup identical to the bf16 adapter but long sentences drift (tone values
55 → 53, different tail). The v0.2 GGUF build remains downloadable.

```powershell
ollama create tujia -f gguf/Modelfile
ollama run tujia "「酒」用土家语怎么说？"
```

## Capabilities and limits

**Works**

- Chinese word → Tujia form + IPA (reliable for high-frequency words)
- Chinese short sentence → Tujia sentence (stable up to roughly 8 syllables)
- Tujia sentence → English

**Does not work**

- Authoritative translation, publication-grade text, legal or medical use
- Folk songs, ritual language, and other low-resource registers
- Southern Tujia (Luxi) and non-Longshan varieties without an explicit dialect hint; with a hint,
  Baojing reaches only ~0.48 similarity and Luxi stays near 0.26
- Out-of-vocabulary words: the adapter itself has no refusal mechanism, so it will invent
  forms; `--lexicon` adds dictionary lookup and refusal outside the model (see above)

## Evaluation summary

| Metric | Base | v0.2 | v0.4 | v0.5 | v0.6 |
|---|---|---|---|---|---|
| Lexicon 500, first-candidate exact | 0% | 5.8% | 8.8% | 6.0% | **9.0%** |
| Lexicon 500, edit similarity | 0.020* | 0.511 | **0.542** | 0.515 | 0.527 |
| Lexicon 500, similarity ≥0.8 | — | 14.0% | **18.4%** | 15.4% | 16.8% |
| Single-entry 250, similarity | 0.024* | 0.449 | 0.420 | 0.441 | **0.449** |
| Single-entry 250, dialect-prompted | — | — | 0.432 | 0.461 | 0.459 |
| Sentences 100, similarity (split decoding) | 0.082 | 0.4511 | 0.4528 | **0.4675** | 0.4486 |
| Song lyrics, 12 lines, similarity | — | 0.5159 | 0.5200 | **0.5622** | 0.5363 |

\* Base model evaluated on the first 100 items only, so not directly comparable to the full sets.
The lyrics row was re-measured for all four adapters with one command in 2026-12
(`--split-sent`, `llm_holdout_songs.jsonl`); it replaces the 0.583 in the v0.2 report, which came
from an earlier qualitative run.

## Versions

| Version | Data recipe | Status |
|---|---|---|
| v0.2 | 236k samples, Longshan standard | Published (GGUF build and CPU demo use this) |
| v0.3 | Dialect-filtered, retrained from base | Negative result, not released |
| v0.4 | v0.2 + dictionary examples & lyrics (274,940) | Internal |
| v0.5 | v0.4 + variety-conditioned samples, 27% dialect | Internal; best sentence and lyric similarity |
| v0.6 | v0.4 + variety-conditioned samples, 11% dialect | **Published; best exact lookup** |

All v0.3–v0.6 adapters are trained from the v0.2 adapter as a starting point, not from the base model.
The differences between v0.4, v0.5 and v0.6 are small in practice (1–3 items per gold set); the
noticeable gains over v0.2 are in lookup accuracy and in the absence of gross errors such as
pinyin leakage or repeated syllables. See [MODEL_CARD.md](MODEL_CARD.md) for the full comparison.

A 2,000-step "northern replay" stage was run after v0.6 and discarded — it cut exact lookup from
9.0% to 6.8% without restoring anything else. The published `tujia-llm-8b-v0.6` is the checkpoint
before that stage.

Full tables, dialect breakdowns, and failure modes: [docs/eval-v0.2.md](docs/eval-v0.2.md).

## Prompt format

The model was trained on four fixed templates. Keep them unchanged at inference time:

```
「{Chinese word}」用土家语怎么说？
把这句话翻译成土家语：{Chinese sentence}
把这句话翻译成汉语：{Tujia sentence}
把这句话翻译成英语：{Tujia sentence}
```

Output uses mixed Ye pinyin / IPA notation with superscript tone digits, e.g. `zɤ³⁵`.

## Layout

```
scripts/infer.py        inference example
docs/note.md            technical and usage note (Chinese)
docs/eval-v0.2.md       evaluation report
release/                release config and upload script
MODEL_CARD.md           model card
NOTICE                  usage boundaries
```

## Citation

```bibtex
@misc{tujia-llm-v0.1,
  title  = {tujia-llm: LoRA adapter for Tujia language generation (v0.2)},
  author = {ibaibing},
  year   = {2026},
  note   = {Research preview}
}
```
