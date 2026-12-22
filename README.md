# tujia-llm

LoRA weights and evaluation for Tujia language generation. Current release: **v0.10** (research preview); first public release was v0.2. v0.1 was internal only.

> **Status: research preview.** Suitable for draft lookup and short-sentence translation, not for
> authoritative output. **v0.10** is the recommended build: 19.2% exact word-lookup and 0.6381 edit
> similarity on the frozen lexicon-500 set, sentence IPA similarity 0.4938. It ships as an MLX
> adapter (Apple Silicon) and as a GGUF build (Windows / Linux / Intel Macs); the CPU demo runs
> the GGUF. See [evaluation](docs/eval-v0.10.md) for details.

## Model

| Item | Value |
|---|---|
| Base model | `Qwen/Qwen3-8B` (base, not instruct); MLX conversion `mlx-community/Qwen3-8B-bf16` |
| Method | LoRA, rank 16, 16 layers, scale 32, dropout 0.05 |
| Weight size | 74 MB (`adapters.safetensors`) |
| Training steps | v0.2: 35,000 + 12,000 continued; v0.6: v0.4 + 10,000; v0.10: v0.9 + 2,500 (cumulative 101,500) |
| Normalization | TujiaNLP 0.7.1 (`normalize_ipa`), tone-preserving; input/output canonicalised by the CLI |
| Target variety | Northern Tujia with point-labelled data (保靖 / 龙山 / 永顺 / 来凤 / 碗米坡 / 泸溪潭溪 / 仙仁) |
| License | Research use only; see [NOTICE](NOTICE) |

## Download

| Channel | Location |
|---|---|
| ModelScope (MLX, v0.10) | [TujiaNLP/tujia-llm-8b-v0.10](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.10) |
| Hugging Face (MLX, v0.10) | [TujiaNLP/tujia-llm-8b-v0.10](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.10) |
| Hugging Face (GGUF, v0.10) | [TujiaNLP/tujia-llm-8b-v0.10-gguf](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.10-gguf) |
| ModelScope (GGUF, v0.10) | [TujiaNLP/tujia-llm-8b-v0.10-gguf](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.10-gguf) |
| ModelScope (MLX, v0.6) | [TujiaNLP/tujia-llm-8b-v0.6](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.6) |
| Hugging Face (MLX, v0.6) | [TujiaNLP/tujia-llm-8b-v0.6](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.6) |
| ModelScope (GGUF, v0.6) | [TujiaNLP/tujia-llm-8b-v0.6-gguf](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.6-gguf) |
| ModelScope (MLX, v0.2) | [TujiaNLP/tujia-llm-8b-v0.2](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.2) |
| ModelScope (GGUF, v0.2) | [TujiaNLP/tujia-llm-8b-v0.2-gguf](https://modelscope.cn/models/TujiaNLP/tujia-llm-8b-v0.2-gguf) |
| Hugging Face (v0.2) | [MLX adapter](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.2) · [GGUF shards](https://huggingface.co/TujiaNLP/tujia-llm-8b-v0.2-gguf) |
| GitHub Releases | `github.com/ibaibing/tujia-llm/releases` → `tujia-llm-8b-v0.10.tar.gz`, `tujia-llm-8b-v0.6.tar.gz`, `tujia-llm-8b-v0.2.tar.gz` |
| PyPI | `pip install tujia-llm` (Apple Silicon) |

## Install

**Requirements:** macOS 13+, Apple Silicon, Python 3.10+.

| Memory | Flag | Download | Notes |
|---|---|---|---|
| 32 GB+ | default (`bf16`) | ~15 GB | Reference quality |
| 16 GB | `--precision 4bit` | ~4.5 GB | Runs, but output degrades visibly (repetition, tone errors) |

```bash
pip install tujia-llm                                # 0.10.0 from PyPI
pip install dist/tujia_llm-0.10.0-py3-none-any.whl   # offline / local wheel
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
`--max-tokens`, `--json`. Lookup accepts `--variety` with any trained point label:
龙山 / 保靖 / 永顺 / 来凤 / 碗米坡 / 泸溪潭溪 / 仙仁.

Input and Tujia output pass through TujiaNLP 0.7.1: aspiration `h → ʰ`, glyph variants and tone
superscripts are normalised, and a normalised-input note appears when the input changed. Original
tone values and point-specific forms are preserved, not merged across dialects.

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
candidates (lexicon 500) and 42.4% top-1 / 54.8% (single-entry 250). Query normalisation handles
`砍/割`-style multi-sense glosses, `词性` prefixes, and parenthetical variants such as `擦黑（黄昏）`.

For development, `python scripts/infer.py` offers the same prompts without installation.

## Windows / CPU (GGUF)

The MLX build is Apple Silicon only. For Windows, Linux, and Intel Macs use the GGUF build
with llama.cpp or Ollama — see [docs/windows-gguf.md](docs/windows-gguf.md).

| File | Size | Memory |
|---|---|---|
| `gguf/tujia-llm-8b-v0.10-Q4_K_M.gguf` | 4.7 GB | 16 GB+ |
| `gguf/tujia-llm-8b-v0.10-f16.gguf` | 15 GB | 20 GB+ |

Q4_K_M keeps word lookup close to the bf16 adapter but long sentences drift (tone values and
tails may change). The v0.6 and v0.2 GGUF builds remain downloadable.

```powershell
ollama create tujia -f gguf/Modelfile
ollama run tujia "「酒」用土家语怎么说？"
```

## Capabilities and limits

**Works**

- Chinese word → Tujia form + IPA (reliable for high-frequency words)
- Chinese short sentence → Tujia sentence
- Tujia sentence → Chinese and English
- Point-labelled prompts such as `「酒」用土家语怎么说？（保靖话）`

**Does not work**

- Authoritative translation, publication-grade text, legal or medical use
- Folk songs, ritual language, and other low-resource registers
- Southern Tujia (Luxi) and other varieties without support; point labels help covered points,
  Luxi remains weak
- Out-of-vocabulary words: the adapter itself has no refusal mechanism, so it will invent
  forms; `--lexicon` adds dictionary lookup and refusal outside the model (see above)

## Evaluation summary

All numbers below use the unified TujiaNLP tone-preserving normalisation applied to both
prediction and gold. They are not comparable to figures from earlier releases, which were
computed before tone preservation was enforced.

| Metric | v0.6 (unified) | v0.8 | v0.9 | **v0.10** |
|---|---|---|---|---|
| Lexicon 500, first-candidate exact | 6.8% | 16.2% | 17.6% | **19.2%** |
| Lexicon 500, edit similarity | 0.5052 | 0.6161 | 0.6237 | **0.6381** |
| Lexicon 500, similarity ≥0.8 | 14.8% | 32.0% | 34.4% | **36.6%** |
| Single-entry 250, exact | 2.8% | 2.0% | 3.2% | **3.2%** |
| Single-entry 250, similarity | 0.4391 | 0.4508 | 0.4464 | **0.4691** |
| Single-entry 250, similarity ≥0.8 | 9.2% | 10.4% | 8.0% | **13.6%** |
| Sentences 100, IPA similarity | 0.3577 | 0.4767 | 0.4703 | **0.4938** |

Sentence similarity is a character-sequence similarity ratio on IPA with tones kept, not an
accuracy figure. See [docs/eval-v0.10.md](docs/eval-v0.10.md) for the full breakdown, including
the real-use set and checkpoint comparison.

## Versions

| Version | Data recipe | Status |
|---|---|---|
| v0.2 | 236k samples, Longshan standard | Published |
| v0.3 | Dialect-filtered, retrained from base | Negative result, not released |
| v0.4 | v0.2 + dictionary examples & lyrics | Internal |
| v0.5 | v0.4 + variety-conditioned samples, 27% dialect | Internal |
| v0.6 | v0.4 + variety-conditioned samples, 11% dialect | Published |
| v0.7 | v0.6 + leak cleanup + long-sentence data | Internal |
| v0.8 | Prompt-target consolidation, long-sentence upsampling | Internal |
| v0.9 | Plus unified phrase pairs and verified entries | Internal |
| v0.10 | Plus point-labelled language-survey and dictionary data, original tones, TujiaNLP-normalised | **Published; current recommended build** |

All v0.3–v0.10 adapters are trained from the v0.2 chain as a starting point, not from the base
model. A from-scratch line (v1.0–v1.3, 180k steps) on deduplicated and re-weighted data was
evaluated in 2026-12 but did not surpass v0.10-2.5k overall; see the model card.
