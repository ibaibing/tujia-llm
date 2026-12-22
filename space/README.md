---
title: 土家语大模型 · CPU 演示
sdk: gradio
sdk_version: 6.29.1
app_file: app.py
---

# 土家语大模型 · CPU 演示

`tujia-llm-8b-v0.10` 的 GGUF 版本，在 ModelScope 免费 CPU 容器（2 vCPU / 8 GB）里运行。

- 权重：`TujiaNLP/tujia-llm-8b-v0.10-gguf` 的 `Q4_K_M`（4.7 GB），首次启动自动下载
- 上下文 1024，最多生成 160 token，解码约 1 token/s
- 想换回上一版：把环境变量 `TUJIA_LLM_REPO`/`TUJIA_LLM_FILE` 指到
  `TujiaNLP/tujia-llm-8b-v0.6-gguf` 与 `tujia-llm-8b-v0.6-Q4_K_M.gguf` 即可
- 想要可用速度需要 GPU；本空间定位是「能跑、能看」的技术演示
- 结果未经人工校对，请勿直接用于出版或教学

本地运行：

```bash
pip install -r requirements.txt
TUJIA_LLM_DIR=/path/to/gguf python app.py
```

环境变量：`TUJIA_LLM_REPO`、`TUJIA_LLM_FILE`、`TUJIA_LLM_DIR`、`TUJIA_LLM_CTX`、
`TUJIA_LLM_THREADS`、`TUJIA_LLM_MAX_TOKENS`。
