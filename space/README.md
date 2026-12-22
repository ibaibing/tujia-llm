---
title: 土家语大模型 · CPU 演示
sdk: gradio
sdk_version: 6.29.1
app_file: app.py
---

# 土家语大模型 · CPU 演示

`tujia-llm-8b-v0.10` 的 GGUF 版本，在 ModelScope 免费 CPU 容器（2 vCPU / 8 GB）里运行。

- 权重：`TujiaNLP/tujia-llm-8b-v0.10-gguf` 的 `Q4_K_M`（4.7 GB），首次启动自动下载
- 上下文 1024，短问答最多生成 160 token，解码约 1 token/s
- 勾选「长文分段翻译」后，可按标点切成小段逐段翻译并保留原标点/换行：
  「中文 → 土家语」每段 ≤45 字；「土家语 → 汉语」每段 ≤120 字符（优先在空格/声调边界切开，不切断音节）
  每段最多 192 token，上限 3000 字，CPU 上整篇需要较长时间
- 若输入是「如下这段话什么意思“……”？」这类提问，会先提取引号内正文，并据「什么意思/翻译成汉语」
  或「翻译成土家语/怎么说」自动切换翻译方向；正文内部的短引号不会被误提取
- 想换回上一版：把环境变量 `TUJIA_LLM_REPO`/`TUJIA_LLM_FILE` 指到
  `TujiaNLP/tujia-llm-8b-v0.6-gguf` 与 `tujia-llm-8b-v0.6-Q4_K_M.gguf` 即可
- 想要可用速度需要 GPU；本空间定位是「能跑、能看」的技术演示
- 页面顶部有醒目的使用限制提示：研究预览版、长句/抽象句/低频词容易译错或编造、空间不接入词典、
  长文分段不提升准确率也不保留跨句上下文
- 长文为逐段独立翻译，结果未经人工校对，请勿直接用于出版或教学

本地运行：

```bash
pip install -r requirements.txt
TUJIA_LLM_DIR=/path/to/gguf python app.py
```

环境变量：`TUJIA_LLM_REPO`、`TUJIA_LLM_FILE`、`TUJIA_LLM_DIR`、`TUJIA_LLM_CTX`、
`TUJIA_LLM_THREADS`、`TUJIA_LLM_MAX_TOKENS`、`TUJIA_LLM_CHUNK_CHARS`（默认 45）、
`TUJIA_LLM_TJ_CHUNK_CHARS`（默认 120）、`TUJIA_LLM_LONG_MAX_TOKENS`（默认 192）、
`TUJIA_LLM_LONG_MAX_CHARS`（默认 3000）。
