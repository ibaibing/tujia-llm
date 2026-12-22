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
import re
import threading
import time
from pathlib import Path

import gradio as gr

from ipa_kb import IPA_CSS, IPA_HTML, IPA_JS
from demo_nav import NAV_CSS, nav_html
from tujia_nlp.normalize import prepare_input
from lexicon_compare import (
    LEXICON_PATH,
    LEXICON_URL,
    comparison_markdown,
    load_lexicon,
    lookup_query_answer,
    parse_lookup_query,
)

REPO = os.environ.get("TUJIA_LLM_REPO", "TujiaNLP/tujia-llm-8b-v0.10-gguf")
GGUF = os.environ.get("TUJIA_LLM_FILE", "tujia-llm-8b-v0.10-Q4_K_M.gguf")
N_CTX = int(os.environ.get("TUJIA_LLM_CTX", "1024"))
N_THREADS = int(os.environ.get("TUJIA_LLM_THREADS", "2"))
MAX_TOKENS = int(os.environ.get("TUJIA_LLM_MAX_TOKENS", "160"))
LONG_CHUNK_CHARS = int(os.environ.get("TUJIA_LLM_CHUNK_CHARS", "45"))
LONG_TJ_CHUNK_CHARS = int(os.environ.get("TUJIA_LLM_TJ_CHUNK_CHARS", "120"))
LONG_MAX_TOKENS = int(os.environ.get("TUJIA_LLM_LONG_MAX_TOKENS", "192"))
LONG_MAX_CHARS = int(os.environ.get("TUJIA_LLM_LONG_MAX_CHARS", "3000"))

# The model was trained with an empty, already-closed think block (see the
# repo's Modelfile). Closing it up front keeps Qwen3 from entering think mode,
# which on 2 vCPU would burn the whole token budget on reasoning.
PROMPT = "<|im_start|>user\n{q}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"

_state = {
    "llm": None, "phase": "idle", "error": None, "t0": 0.0,
    "lexicon": None, "lexicon_error": None, "lexicon_tried": False,
}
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


def _warm_lexicon():
    """页面启动时在后台动态下载/加载外部词典，词典本身不放进 Space 仓库。"""
    _state["lexicon_tried"] = True
    try:
        _state["lexicon"] = load_lexicon()
    except Exception as e:  # noqa: BLE001
        _state["lexicon_error"] = f"{type(e).__name__}: {e}"


def _lookup_answer_if_any(question: str) -> str | None:
    """短词查词问句附带词典结果；词典未加载/失败或未命中时返回 None，静默忽略。"""
    parsed = parse_lookup_query(question)
    if not parsed:
        return None
    lex = _state.get("lexicon")
    if lex is None:
        return None
    kind, word = parsed
    if kind == "zh":
        return lookup_query_answer(question, lex)
    word = _prepare_question(word)
    return lookup_query_answer(f"「{word}」是什么意思？", lex)


def _lexicon_comparison(text: str, direction: str) -> str:
    """返回与模型输出对照的词典查词表；词典未配置或失败时给出说明。"""
    lex = _state.get("lexicon")
    if lex is None and not _state.get("lexicon_error"):
        deadline = time.time() + 20
        while (not _state.get("lexicon") and not _state.get("lexicon_error")
               and time.time() < deadline):
            time.sleep(1)
        lex = _state.get("lexicon")
    if _state.get("lexicon_error") and lex is None:
        return ("### 词典查词对照\n\n词典加载失败："
                + str(_state["lexicon_error"])[:200])
    if LEXICON_URL:
        source = ("tujia.biz 词典 · Gitee 镜像动态加载"
                  if ("gitee" in LEXICON_URL or "tujia.biz" in LEXICON_URL)
                  else "动态加载")
    else:
        source = "本地词典" if LEXICON_PATH else ""
    if lex is None:
        return comparison_markdown(text, direction, None, source)
    if source:
        source += f" · {len(lex.by_sense)} 义项 / {len(lex.by_form)} 形式"
    return comparison_markdown(text, direction, lex, source)


def _phase_text() -> str:
    waited = int(time.time() - _state["t0"]) if _state["t0"] else 0
    if _state["phase"] == "download":
        return f"正在下载 5 GB 权重……已等待 {waited}s（首次约 2–4 分钟）"
    if _state["phase"] == "load":
        return f"正在加载模型……已等待 {waited}s"
    return f"模型准备中……已等待 {waited}s"


def _prepare_question(question: str) -> str:
    """Normalise IPA/Ye user input with TujiaNLP; Chinese prompts pass through."""
    return prepare_input(question).normalized or question


def _postprocess_answer(text: str) -> str:
    """Canonicalise IPA spans in the answer; Chinese/English is unchanged."""
    return prepare_input(text).normalized or text


def _stream(question: str, max_tokens: int | None = None):
    """逐块产出模型输出；网页对话与 MCP 工具共用这一份解码逻辑。"""
    for chunk in _state["llm"].create_completion(
        PROMPT.format(q=question),
        max_tokens=max_tokens or MAX_TOKENS,
        temperature=0.0,
        stop=["<|im_end|>"],
        stream=True,
    ):
        piece = chunk["choices"][0]["text"]
        if piece:
            yield piece


_CLAUSE_RE = re.compile(r"([^。！？!?；;\n，,、：:]+)([。！？!?；;\n，,、：:]*)")
_CLAUSE_RE_TJ = re.compile(r"([^。！？!?；;\n，,、：:.]+)([。！？!?；;\n，,、：:.]*[ \t]*)")
_TRAIL_PUNCT = "。！？!?；;，,、：:. \n"


def _hard_split_chars(body: str, limit: int) -> list[str]:
    """中文等无分隔符号的超长片段：按字符硬切。"""
    return [body[i:i + limit] for i in range(0, len(body), limit)]


_TONE_CHARS = "⁰¹²³⁴⁵⁶⁷⁸⁹0123456789"


def _hard_split_ipa(body: str, limit: int) -> list[str]:
    """超长土家语 IPA 片段：优先在空格或声调边界切开，避免切断音节。"""
    pieces: list[str] = []
    rest = body.strip()
    while len(rest) > limit:
        window = rest[:limit]
        cut = 0
        sp = window.rfind(" ")
        if sp >= limit * 0.4:
            # 空格后可能紧跟声调？不会，空格就是词/音节边界
            cut = sp
        else:
            for m in re.finditer(r"[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+", window):
                if m.end() >= limit * 0.4:
                    cut = m.end()
            if cut and cut < len(rest) and rest[cut] in _TONE_CHARS:
                # 切点落在声调数字中间：补到完整声调之后再切
                while cut < len(rest) and rest[cut] in _TONE_CHARS:
                    cut += 1
            if not cut:
                cut = limit
        if cut <= 0:
            cut = limit
        piece = rest[:cut].strip()
        if piece:
            pieces.append(piece)
        rest = rest[cut:].strip()
    if rest:
        pieces.append(rest)
    return pieces


def _split_chunks(text: str, max_chars: int, hard_split,
                  clause_re: re.Pattern = _CLAUSE_RE) -> list[tuple[str, str]]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    raw: list[tuple[str, str]] = []
    for body, delim in clause_re.findall(text):
        body = body.strip()
        if not body:
            if delim and raw:
                pb, pd = raw[-1]
                raw[-1] = (pb, pd + delim)
            continue
        if len(body) <= max_chars:
            raw.append((body, delim))
            continue
        pieces = hard_split(body, max_chars)
        for j, piece in enumerate(pieces):
            raw.append((piece, delim if j == len(pieces) - 1 else ""))

    merged: list[tuple[str, str]] = []
    for body, delim in raw:
        if merged:
            pb, pd = merged[-1]
            if "\n" not in pd and len(pb) + len(pd) + len(body) <= max_chars:
                merged[-1] = (pb + pd + body, delim)
                continue
        merged.append((body, delim))
    return merged


def _split_long_text(text: str, max_chars: int | None = None) -> list[tuple[str, str]]:
    """把中文长文切成适合单次翻译的小段，并保留原标点与换行。

    返回 [(待翻译文本, 段后分隔符), ...]，每段文本不超过 max_chars 个字符。
    """
    return _split_chunks(text, max_chars or LONG_CHUNK_CHARS, _hard_split_chars)


def _split_tujia_text(text: str, max_chars: int | None = None) -> list[tuple[str, str]]:
    """把土家语 IPA 长文切成适合单次翻译的小段，避免切断音节/声调。"""
    return _split_chunks(text, max_chars or LONG_TJ_CHUNK_CHARS, _hard_split_ipa,
                         clause_re=_CLAUSE_RE_TJ)


_QUOTE_RE = re.compile(r'“([^”]+)”|「([^」]+)」|『([^』]+)』|"([^"]+)"', re.S)
_WRAPPER_HINTS = ("翻译", "什么意思", "意思", "怎么说", "如下", "这段", "下面", "原文", "内容")


def _extract_content_and_direction(text: str, direction: str) -> tuple[str, str, bool]:
    """从「如下这段话什么意思“...”」这类提问中提取引号内正文，并推断翻译方向。

    返回 (正文, 方向, 是否提取了引号内容)。只有引号内容占主导且引号外是
    指令性文字时才提取，避免把正文内部的引号对话误当成整篇内容。
    """
    raw = text.strip()
    best = None
    for m in _QUOTE_RE.finditer(raw):
        inner = next((g for g in m.groups() if g is not None) or "", "").strip()
        if inner and (best is None or len(inner) > len(best[2])):
            best = (m.start(), m.end(), inner)

    content = raw
    extracted = False
    if best:
        start, end, inner = best
        outside = (raw[:start] + raw[end:]).strip()
        raw_len = len(re.sub(r"\s+", "", raw))
        inner_len = len(re.sub(r"\s+", "", inner))
        whole_quote = not outside
        wrapper_like = any(k in outside for k in _WRAPPER_HINTS)
        if whole_quote or (wrapper_like and inner_len >= 0.25 * max(raw_len, 1)):
            content = inner
            extracted = True

    probe = raw if not extracted else (raw.replace(best[2], "") if best else raw)
    inferred = direction
    looks_tujia = bool(re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]", content))
    if looks_tujia:
        if any(k in probe for k in ("什么意思", "翻译成汉语", "汉语意思")):
            inferred = "土家语 → 汉语"
        elif any(k in probe for k in ("翻译成土家语", "用土家语怎么说")):
            inferred = "中文 → 土家语"
    elif any(k in probe for k in ("翻译成土家语", "用土家语怎么说")):
        inferred = "中文 → 土家语"
    return content, inferred, extracted


def _translate_long_chat(text: str, direction: str = "中文 → 土家语"):
    """长文分段处理生成器：逐段请求模型并实时返回进度与拼接结果。"""
    text = text.strip()
    if not text:
        yield "", "请输入内容。"
        return
    text, direction, extracted = _extract_content_and_direction(text, direction)
    to_zh = direction.startswith("土家语")
    if not text:
        yield "", "请输入内容。"
        return
    if len(text) > LONG_MAX_CHARS:
        yield (
            f"长文过长（{len(text)} 字），请控制在 {LONG_MAX_CHARS} 字以内，或分段多次粘贴。",
            "原始长文超出上限，未开始处理。",
        )
        return

    chunks = _split_tujia_text(text) if to_zh else _split_long_text(text)
    if not chunks:
        yield "", "请输入内容。"
        return
    total = len(chunks)
    chunk_limit = LONG_TJ_CHUNK_CHARS if to_zh else LONG_CHUNK_CHARS
    prefix_note = "已提取引号内正文 · " if extracted else ""
    if total == 1:
        size_note = (f"输入 {len(text)} 字，未超过单段上限 {chunk_limit}，"
                     f"按 1 段整体处理；超过上限会自动分段。")
    else:
        size_note = f"共 {total} 段（每段 ≤{chunk_limit} 字符）。"
    yield (
        f"分段对照（{direction}）：{prefix_note}{size_note}"
        f"CPU 约 1 token/s，整篇可能需要数分钟到更久，请耐心等待…",
        f"准备处理 {total} 段……",
    )

    if _state["llm"] is None:
        while _state["llm"] is None and not _state["error"]:
            yield (f"长文分段对照（{direction}）：共 {total} 段 · {_phase_text()}",
                   f"准备处理 {total} 段……")
            time.sleep(3)
    if _state["error"]:
        yield "", f"模型加载失败：{_state['error']}"
        return

    pieces: list[str] = []
    total_tokens = 0
    started = time.time()
    prefix = "把这句话翻译成汉语：" if to_zh else "把这句话翻译成土家语："
    for idx, (src, delim) in enumerate(chunks, 1):
        src_in = _prepare_question(src)
        prompt = f"{prefix}{src_in}"
        chunk_text = ""
        n = 0
        for piece in _stream(prompt, max_tokens=LONG_MAX_TOKENS):
            chunk_text += piece
            n += 1
            if n % 8 == 0:
                preview = "".join(pieces) + _postprocess_answer(chunk_text)
                yield (
                    f"第 {idx}/{total} 段生成中 · 已完成 {idx - 1} 段 · 本段 {n} token",
                    preview,
                )
        total_tokens += n
        translated = _postprocess_answer(chunk_text).strip().rstrip(_TRAIL_PUNCT)
        if pieces and not delim and not pieces[-1].endswith(("\n", " ")):
            pieces.append(" ")
        pieces.append(translated)
        if delim:
            pieces.append(delim)
        elapsed = max(time.time() - started, 0.1)
        yield (
            f"长文处理进度 {idx}/{total} 段 · {total_tokens / elapsed:.1f} token/s",
            "".join(pieces),
        )

    elapsed = max(time.time() - started, 0.1)
    comparison = _lexicon_comparison(text, direction)
    final_out = "".join(pieces)
    if comparison:
        final_out += "\n\n---\n\n" + comparison + "\n\n" + DICT_FOOTER
    yield (
        f"完成：共 {total} 段，{total_tokens} token，{total_tokens / elapsed:.1f} token/s；"
        "逐段独立生成，结果仅供草稿，请人工校对。下方为词典查词对照。",
        final_out,
    )


def ask(question: str) -> str:
    """向土家语大模型提问，返回模型生成的回答。

    这是一个 8B 模型的 Q4_K_M 量化版，跑在 2 核 CPU 上：速度约 1 token/s，
    单次回答最多 160 token，因此调用可能耗时数十秒；首次调用时模型可能仍在
    下载或加载（约 2–4 分钟），此时返回等待提示。

    Args:
        question: 要提问的内容，中文或土家语均可。

    Returns:
        模型生成的回答文本。
    """
    if not question or not question.strip():
        return "请输入内容。"
    deadline = time.time() + 55
    while _state["llm"] is None and not _state["error"] and time.time() < deadline:
        time.sleep(2)
    if _state["error"]:
        return f"模型加载失败：{_state['error']}"
    if _state["llm"] is None:
        return "模型仍在加载（首次约 2–4 分钟），请稍后重试。"
    q = _prepare_question(question.strip())
    out = "".join(_stream(q)).strip()
    final = _postprocess_answer(out)
    dict_answer = _lookup_answer_if_any(question.strip())
    if dict_answer:
        return final + "\n\n---\n\n" + dict_answer
    return final


_GENERAL_Q = ("介绍", "是什么", "为什么", "讲讲", "说说", "多少", "告诉我", "解释")
_TRANSLATE_HINTS = ("翻译", "什么意思", "怎么说", "译成", "转成")


def chat(message, history, long_mode: bool = False,
         long_direction: str = "中文 → 土家语"):
    if not message or not message.strip():
        yield "", "请输入内容。"
        return

    if long_mode:
        # 普通问答（如示例“用三句话介绍土家族”）不应当被当成待处理长文。
        is_general_q = (
            len(message) < 80
            and any(k in message for k in _GENERAL_Q)
            and not any(k in message for k in _TRANSLATE_HINTS)
        )
        # 短词查词问句（如“土家语里的「蜂蜜」怎么说？”）走普通对话，而不是长文处理。
        is_short_lookup = False
        if len(message) < 80 and any(k in message for k in ("怎么说", "什么意思")):
            m = _QUOTE_RE.search(message)
            if m:
                inner = next((g for g in m.groups() if g is not None) or "", "").strip()
                is_short_lookup = 0 < len(inner) <= 12
        if not is_general_q and not is_short_lookup:
            yield from _translate_long_chat(message, long_direction)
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

    out = ""
    started = time.time()
    n = 0
    q = _prepare_question(message.strip())
    for piece in _stream(q):
        out += piece
        n += 1
        if n % 8 == 0:
            rate = n / max(time.time() - started, 0.1)
            yield f"{rate:.1f} token/s · 已输出 {n} token", out
        else:
            yield "", out
    rate = n / max(time.time() - started, 0.1)
    final = _postprocess_answer(out)
    dict_answer = _lookup_answer_if_any(message.strip())
    if dict_answer:
        final_out = final + "\n\n---\n\n" + dict_answer
        yield f"完成：{n} token，{rate:.1f} token/s；下方附 tujia.biz 词典查词", final_out
    elif final != out:
        yield f"完成：{n} token，{rate:.1f} token/s（已用 TujiaNLP 规范化）", final
    else:
        yield f"完成：{n} token，{rate:.1f} token/s", out


CSS = """
.gradio-container { max-width: 880px !important; margin: 0 auto !important; }
.note { font-size: 13px; color: #6b6b6b; }
.speed { font-size: 13px; color: #8a5a00; }
.warn { font-size: 14px; color: #5f3b00 !important; background: #fff7e6 !important;
        border-left: 3px solid #e6a23c !important; padding: 10px 14px; border-radius: 4px;
        margin: 8px 0; line-height: 1.7; }
.warn, .warn p, .warn li, .warn span, .warn b { color: #5f3b00 !important; }
.warn p { margin: 4px 0; }
.warn ul { margin: 6px 0 0 18px; padding: 0; }
.warn li { margin: 3px 0; }
"""

INTRO = """
# 土家语大模型 · CPU 演示

土家语使用人口不足十万，公开可用的语言模型长期为零。这里是 **tujia-llm-8b-v0.10**
（基于 Qwen3-8B 继续训练）的量化版本，在免费 CPU 容器里跑：4.7 GB 权重、2 核、
约 **1 token/s**。

- 问题短一些、答案就不会等太久（默认最多 160 token）
- 勾选「长文分段对照」后，可按标点切分整段/整篇文章并逐段生成，附词典查词对照；方向可选「中文→土家语」或「土家语→汉语」（CPU 较慢，请控制篇幅，结果需人工校对）
- 首次使用要下载权重并加载，约 2–4 分钟，进度条会显示在下方
- 想要正常速度需要 GPU；这个空间的用途是「能跑、能看」
"""

WARNING = """
<div class="warn" style="font-size:14px;color:#5f3b00;background:#fff7e6;border-left:3px solid #e6a23c;padding:10px 14px;border-radius:4px;line-height:1.7;">
<p style="margin:0 0 4px 0;"><b>使用限制（请先看）</b></p>
<p style="margin:0;">本页是研究预览版，结果仅供草稿和演示，<b>务必人工校对，不要直接用于出版、教学或正式材料</b>。</p>
<ul style="margin:4px 0 0 18px;padding:0;">
<li>模型对短句和高频词相对可靠，对长句、抽象句、低频词容易译错、重复或编造。</li>
<li>本空间没有完整的语法翻译能力，模型输出与词典查词都只能作为草稿/词级参考。</li>
<li>本空间不内置词典，词典对照从 tujia.biz 动态加载；<b>未收录词可能被模型编造</b>。</li>
<li>「长文分段对照」只是按标点/长度逐段独立生成，用来避免超出上下文，<b>不会提升准确率</b>，也不保留跨句上下文。</li>
</ul>
</div>
"""

DICTIONARY_SOURCE = """
**词典来源**

词典查词对照来自 [tujia.biz](https://www.tujia.biz/) 的词典数据，页面启动时通过
Gitee 镜像（`luggroo/bizic-dictionary`）动态加载，并由 TujiaNLP 的 `lexicon.bizic` 读取；
词典不随本 Space 存储，结果仅供研究核对。
"""

DICT_FOOTER = ("词典来源：tujia.biz（Gitee 镜像动态加载，经 TujiaNLP 读取，不随空间存储）；"
               "仅供研究核对。")

EXAMPLES = [
    "土家语里的「你好」怎么说？",
    "用三句话介绍土家族。",
    "「吃饭了吗」用土家语怎么说？",
]

_LAUNCH_HAS_CSS = "css" in inspect.signature(gr.Blocks.launch).parameters
# gradio 4.x 没有 mcp_server；本地开发用 4.44 时跳过，线上 6.x 正常开启
_LAUNCH_HAS_MCP = "mcp_server" in inspect.signature(gr.Blocks.launch).parameters

with gr.Blocks(title="土家语大模型 · CPU 演示",
               css=None if _LAUNCH_HAS_CSS else (CSS + IPA_CSS + NAV_CSS)) as demo:
    gr.HTML(nav_html("llm"))
    gr.Markdown(INTRO)
    gr.HTML(WARNING)
    with gr.Accordion("词典来源与使用说明", open=False):
        gr.Markdown(DICTIONARY_SOURCE)
    prompt = gr.Textbox(
        label="提问 / 待处理长文",
        placeholder="例如：土家语里的「谢谢」怎么说？勾选下方「长文分段对照」后可粘贴整段中文或土家语。",
        lines=2,
        elem_id="ipa-input",
    )
    long_mode = gr.Checkbox(
        label="长文分段对照（按标点切分）",
        value=False,
        info="逐段独立生成并保留原标点/换行，附词典查词对照；适合整段文章，CPU 较慢，结果需人工校对。",
    )
    long_direction = gr.Radio(
        choices=["中文 → 土家语", "土家语 → 汉语"],
        value="中文 → 土家语",
        label="长文方向",
        info="土家语长文会按标点/空格/声调边界切分，避免切断音节。",
    )
    with gr.Accordion("输入键盘（Ye / IPA / 语音）", open=False) as kb_acc:
        gr.HTML(IPA_HTML)
    btn = gr.Button("生成", variant="primary")
    status = gr.Markdown("", elem_classes="speed")
    answer = gr.Markdown(label="回答")
    with gr.Accordion("示例与说明", open=False):
        # 点击普通问答示例时同步关闭长文模式，避免被当成待处理长文
        gr.Examples([[t, False] for t in EXAMPLES], inputs=[prompt, long_mode])
        gr.Markdown(
            "<div class='note'>模型：<code>TujiaNLP/tujia-llm-8b-v0.10-gguf</code>，"
            "Q4_K_M 量化，上下文 1024。纯 CPU 推理；长文逐段独立生成，"
            "词典查词仅用于辅助核对，不保证语义连贯，结果仅供演示，未经人工校对。</div>"
        )

    btn.click(chat, inputs=[prompt, long_mode, long_direction], outputs=[status, answer], api_name=False)
    prompt.submit(chat, inputs=[prompt, long_mode, long_direction], outputs=[status, answer], api_name=False)
    # MCP / API 入口：组件不可见，只用来把 ask 暴露成具名端点（api_visibility 默认 public）
    api_btn = gr.Button(visible=False)
    api_out = gr.Markdown(visible=False)
    api_btn.click(ask, inputs=[prompt], outputs=[api_out], api_name="ask")
    demo.load(None, None, None, js=IPA_JS)
    if hasattr(kb_acc, "expand"):
        kb_acc.expand(None, None, None, js=IPA_JS)

# Start downloading/loading in the background as soon as the process is up,
# so the page is usable immediately and the first click does not start from zero.
threading.Thread(target=_warm_lexicon, daemon=True).start()
threading.Thread(target=_warm, daemon=True).start()

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1).launch(
        **({"mcp_server": True} if _LAUNCH_HAS_MCP else {}),
        **({"css": CSS + IPA_CSS + NAV_CSS} if _LAUNCH_HAS_CSS else {})
    )
