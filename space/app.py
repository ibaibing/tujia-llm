#!/usr/bin/env python3
"""土家语大模型演示台 —— Gradio 应用（ModelScope 创空间 / Hugging Face Spaces 通用）。

设计要点
--------
创空间只有 2 vCPU / 8 GB 内存，没有 GPU。8B Q4_K_M 权重 5.03 GB，只能 mmap 加载、
上下文压到 1024，解码速度大约 1 token/s。这不是一个能日常使用的问答服务，
而是一个「土家语 8B 在纯 CPU 上也能跑起来」的技术演示，所以界面把速度和限制写清楚。
"""

from __future__ import annotations

import inspect
import os
import threading
import time
from pathlib import Path

import gradio as gr

REPO = os.environ.get("TUJIA_LLM_REPO", "TujiaNLP/tujia-llm-8b-v0.2-gguf")
GGUF = os.environ.get("TUJIA_LLM_FILE", "tujia-llm-8b-v0.2-Q4_K_M.gguf")
N_CTX = int(os.environ.get("TUJIA_LLM_CTX", "1024"))
N_THREADS = int(os.environ.get("TUJIA_LLM_THREADS", "2"))
MAX_TOKENS = int(os.environ.get("TUJIA_LLM_MAX_TOKENS", "160"))

# The model was trained with an empty, already-closed think block (see the
# repo's Modelfile). Closing it up front keeps Qwen3 from entering think mode,
# which on 2 vCPU would burn the whole token budget on reasoning.
PROMPT = "<|im_start|>user\n{q}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"

_state = {"llm": None, "phase": "idle", "error": None, "t0": 0.0}
_lock = threading.Lock()


def _download() -> str:
    """模型不在容器里，首次启动从 ModelScope 拉（约 5 GB，内网很快）。"""
    local = os.environ.get("TUJIA_LLM_DIR", "")
    if local and (Path(local) / GGUF).is_file():
        return str(Path(local) / GGUF)
    from modelscope.hub.snapshot_download import snapshot_download

    return str(Path(snapshot_download(REPO)) / GGUF)


def ensure_model():
    """Load once; a failed load is remembered so we do not retry forever."""
    with _lock:
        if _state["llm"] is not None:
            return _state["llm"]
        if _state["error"]:
            raise RuntimeError(_state["error"])
        _state["t0"] = time.time()
        try:
            _state["phase"] = "download"
            path = _download()
            _state["phase"] = "load"
            from llama_cpp import Llama

            _state["llm"] = Llama(
                model_path=path,
                n_ctx=N_CTX,
                n_threads=N_THREADS,
                n_batch=64,
                verbose=False,
            )
            _state["phase"] = "ready"
            return _state["llm"]
        except Exception as e:  # noqa: BLE001
            _state["error"] = f"{type(e).__name__}: {e}"
            _state["phase"] = "failed"
            raise RuntimeError(_state["error"]) from e


def _warm():
    """预热放在后台线程：端口先开，用户能看到页面，不至于卡在启动阶段。"""
    try:
        ensure_model()
    except Exception:  # noqa: BLE001
        pass


def _phase_text() -> str:
    waited = int(time.time() - _state["t0"]) if _state["t0"] else 0
    if _state["phase"] == "download":
        return f"正在下载 5 GB 权重……已等待 {waited}s（首次约 2–4 分钟）"
    if _state["phase"] == "load":
        return f"正在加载模型……已等待 {waited}s"
    return f"模型准备中……已等待 {waited}s"


def chat(message, history):
    if not message or not message.strip():
        yield "", "请输入内容。"
        return

    # First click may land while the background warm-up is still running.
    if _state["llm"] is None:
        yield "", _phase_text()
        while _state["llm"] is None and not _state["error"]:
            time.sleep(3)
            yield "", _phase_text()

    if _state["error"]:
        yield "", f"模型加载失败：{_state['error']}"
        return

    llm = _state["llm"]
    out = ""
    started = time.time()
    n = 0
    for chunk in llm.create_completion(
        PROMPT.format(q=message.strip()),
        max_tokens=MAX_TOKENS,
        temperature=0.0,
        stop=["<|im_end|>"],
        stream=True,
    ):
        piece = chunk["choices"][0]["text"]
        if not piece:
            continue
        out += piece
        n += 1
        if n % 8 == 0:
            rate = n / max(time.time() - started, 0.1)
            yield f"{rate:.1f} token/s · 已输出 {n} token", out
        else:
            yield "", out
    rate = n / max(time.time() - started, 0.1)
    yield f"完成：{n} token，{rate:.1f} token/s", out


CSS = """
.gradio-container { max-width: 880px !important; margin: 0 auto !important; }
.note { font-size: 13px; color: #6b6b6b; }
.speed { font-size: 13px; color: #8a5a00; }
"""

INTRO = """
# 土家语大模型 · CPU 演示

土家语使用人口不足十万，公开可用的语言模型长期为零。这里是 **tujia-llm-8b-v0.2**
（基于 Qwen3-8B 继续训练）的量化版本，在免费 CPU 容器里跑：5 GB 权重、2 核、
约 **1 token/s**。

- 问题短一些、答案就不会等太久（默认最多 160 token）
- 首次使用要下载权重并加载，约 2–4 分钟，进度条会显示在下方
- 想要正常速度需要 GPU；这个空间的用途是「能跑、能看」
"""

EXAMPLES = [
    "土家语里的「你好」怎么说？",
    "用三句话介绍土家族。",
    "把「吃饭了吗」翻译成土家语。",
]

_LAUNCH_HAS_CSS = "css" in inspect.signature(gr.Blocks.launch).parameters

with gr.Blocks(title="土家语大模型 · CPU 演示", css=None if _LAUNCH_HAS_CSS else CSS) as demo:
    gr.Markdown(INTRO)
    prompt = gr.Textbox(
        label="提问",
        placeholder="例如：土家语里的「谢谢」怎么说？",
        lines=2,
    )
    btn = gr.Button("生成", variant="primary")
    status = gr.Markdown("", elem_classes="speed")
    answer = gr.Markdown(label="回答")
    with gr.Accordion("示例与说明", open=False):
        gr.Examples(EXAMPLES, inputs=prompt)
        gr.Markdown(
            "<div class='note'>模型：<code>TujiaNLP/tujia-llm-8b-v0.2-gguf</code>，"
            "Q4_K_M 量化，上下文 1024。纯 CPU 推理，结果仅供演示，未经人工校对。</div>"
        )

    btn.click(chat, inputs=[prompt], outputs=[status, answer], api_name=False)
    prompt.submit(chat, inputs=[prompt], outputs=[status, answer], api_name=False)

# Start downloading/loading in the background as soon as the process is up,
# so the page is usable immediately and the first click does not start from zero.
threading.Thread(target=_warm, daemon=True).start()

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1).launch(
        **({"css": CSS} if _LAUNCH_HAS_CSS else {})
    )
