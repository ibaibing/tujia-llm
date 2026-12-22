# -*- coding: utf-8 -*-
"""词典查词对照：动态加载 tujia.biz 词典，对输入做分词查词并生成对照表。

词典不随 Space 存储：页面启动时按 ``TUJIA_LEXICON_URL``（默认 Gitee 镜像，
回退 tujia.biz）下载到临时目录并加载；本地开发可用 ``TUJIA_LEXICON_PATH``。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

from tujia_nlp.lexicon.bizic import parse_dictionary
from tujia_nlp.lexicon.query import LexiconLookup, strip_tones

GITEE_URL = "https://gitee.com/luggroo/bizic-dictionary/raw/main/site/dictionary.json.gz"
TUJIA_BIZ_URL = "https://www.tujia.biz/dictionary.json.gz"
LEXICON_URL = os.environ.get("TUJIA_LEXICON_URL", GITEE_URL)
LEXICON_FALLBACK_URL = (
    "" if os.environ.get("TUJIA_LEXICON_URL") else os.environ.get("TUJIA_LEXICON_FALLBACK_URL", TUJIA_BIZ_URL)
)
LEXICON_PATH = os.environ.get("TUJIA_LEXICON_PATH", "")
LEXICON_CACHE = Path(os.environ.get("TUJIA_LEXICON_CACHE", "/tmp/tujia-bizic-dictionary.json.gz"))

_CJK = re.compile(r"^[\u4e00-\u9fff]+$")
_TONE = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]")
_QUOTE_RE = re.compile(r'“([^”]+)”|「([^」]+)」|『([^』]+)』|"([^"]+)"', re.S)
_TJ_SPLIT = re.compile(r"[\s，。；、,.!?！？;:：\"“”‘’()（）\[\]【】]+")
_IPA_SYL = re.compile(r"[^\s，。；、,.!?！？;:：⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+")


def _download_to(url: str, tmp: Path) -> None:
    """优先用 curl（比 Python urllib 对 Gitee 快很多），否则回退 urllib。"""
    if shutil.which("curl"):
        proc = subprocess.run(
            ["curl", "-fsSL", "--connect-timeout", "15", "--max-time", "180",
             "-A", "Mozilla/5.0", "-o", str(tmp), url],
            capture_output=True,
        )
        if proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 1_000_000:
            return
    urllib.request.urlretrieve(url, tmp)


def prepare_lexicon_file() -> str | None:
    """返回本地词典路径；按环境变量动态下载（不写进 Space 仓库）。"""
    if LEXICON_PATH and Path(LEXICON_PATH).is_file():
        return LEXICON_PATH
    urls = [u for u in (LEXICON_URL, LEXICON_FALLBACK_URL) if u]
    if not urls:
        return None
    cache = Path(LEXICON_CACHE)
    if cache.is_file() and cache.stat().st_size > 1_000_000:
        return str(cache)
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(cache.suffix + ".part")
    errors = []
    for url in urls:
        try:
            _download_to(url, tmp)
            if tmp.is_file() and tmp.stat().st_size > 1_000_000:
                tmp.replace(cache)
                return str(cache)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{url}: {e}")
    raise RuntimeError("词典下载失败：" + "；".join(errors))


def _bizic_from_file(path: str) -> LexiconLookup:
    """把 tujia.biz 的 dictionary.json.gz 投影成 LexiconLookup 可用的索引。"""
    raw = Path(path).read_bytes()
    rows, _stats = parse_dictionary(raw)
    tmp_rows = Path(str(LEXICON_CACHE) + ".rows.jsonl")
    with open(tmp_rows, "w", encoding="utf-8") as f:
        for r in rows:
            rec = {
                "w_orth": r.get("w", ""),
                "w_ipa": r.get("w", ""),
                "g": r.get("g", ""),
                "pos": r.get("pos", ""),
                "variety": [r["variety"]] if r.get("variety") else [],
                "n_sources": 1,
                "status": "bizic",
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return LexiconLookup(str(tmp_rows))


def load_lexicon() -> LexiconLookup | None:
    path = prepare_lexicon_file()
    if not path:
        return None
    source_ref = LEXICON_PATH if (LEXICON_PATH and Path(LEXICON_PATH).is_file()) else LEXICON_URL
    is_bizic = source_ref.rstrip("/").endswith((".json.gz", ".json"))
    if is_bizic:
        return _bizic_from_file(path)
    return LexiconLookup(path)


def _jieba_cut(text: str) -> list[str]:
    try:
        import jieba

        jieba.setLogLevel(20)
        return [t.strip() for t in jieba.cut(text) if t.strip()]
    except Exception:
        # 没有 jieba 时退回词典最长匹配 + 单字
        return [text]


def segment_zh(text: str, lex: LexiconLookup) -> list[dict]:
    """中文分词并查词典：优先合并成词典已有词条，其余交回 jieba 切分。"""
    raw = _jieba_cut(text)
    tokens: list[str] = []
    i = 0
    while i < len(raw):
        best, best_j = raw[i], i + 1
        acc = raw[i]
        for j in range(i + 1, min(len(raw), i + 4)):
            nxt = raw[j]
            if not _CJK.match(nxt):
                break
            acc2 = acc + nxt
            if len(acc2) > 12:
                break
            if acc2 in lex.by_sense:
                best, best_j = acc2, j + 1
            acc = acc2
        tokens.append(best)
        i = best_j

    rows: list[dict] = []
    for tok in tokens:
        if not _CJK.match(tok):
            continue
        hits, match = lex.lookup_zh(tok)
        rows.append({"word": tok, "match": match, "entries": hits[:2]})
    return rows


def _split_tujia_chunks(text: str) -> list[str]:
    chunks = [c for c in _TJ_SPLIT.split(text) if c]
    out: list[str] = []
    for c in chunks:
        # 连续无空格 IPA：按「音节主体 + 声调」切开，避免把整句当一个 token
        if len(c) > 12 and len(_TONE.findall(c)) > 1:
            sylls = _IPA_SYL.findall(c)
            rest = _IPA_SYL.sub("", c)
            if len(sylls) > 1 and not rest.strip():
                out.extend(sylls)
                continue
        out.append(c)
    return out


def segment_tujia(text: str, lex: LexiconLookup, max_join: int = 6) -> list[dict]:
    """土家语 IPA 试探性分词：在连续 token 上做最长词典匹配，标出 OOV。"""
    tokens = _split_tujia_chunks(text)
    rows: list[dict] = []
    i = 0
    while i < len(tokens):
        best_j = None
        best_entries = None
        for j in range(min(len(tokens), i + max_join), i, -1):
            span = "".join(tokens[i:j])
            key = strip_tones(span)
            if not key:
                continue
            entries = lex.by_form.get(key)
            if entries:
                best_j, best_entries = j, entries
                break
        if best_j is None:
            rows.append({"word": tokens[i], "match": "none", "entries": [], "single": True})
            i += 1
            continue
        span = "".join(tokens[i:best_j])
        n_syl = len(_TONE.findall(span)) or max(1, len(span) // 3)
        rows.append({
            "word": span,
            "match": "exact" if n_syl > 1 or best_j - i > 1 else "single",
            "entries": best_entries[:2],
            "single": n_syl <= 1 and best_j - i <= 1,
        })
        i = best_j
    return rows


def _esc(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def _entry_text(e) -> str:
    senses = "/".join(e.senses[:2]) if e.senses else "—"
    if e.pos:
        senses += f"（{e.pos}）"
    warning = "⚠缺调 " if not _TONE.search(e.ipa) else ""
    variety = f" [{e.varieties[0]}]" if e.varieties else ""
    return f"{warning}`{e.ipa}` {senses}{variety}"


def parse_lookup_query(text: str) -> tuple[str, str] | None:
    """识别查词问句，返回 (zh|tj, 词)。不是查词问句返回 None。"""
    raw = (text or "").strip()
    m = _QUOTE_RE.search(raw)
    if not m:
        return None
    word = next((g for g in m.groups() if g is not None) or "", "").strip()
    if not word:
        return None
    has_tone = bool(_TONE.search(word))
    if has_tone and any(k in raw for k in ("什么意思", "意思", "是什么")):
        return "tj", word
    if not has_tone and any(k in raw for k in ("怎么说", "怎么讲")) and "土家语" in raw:
        return "zh", word
    return None


def lookup_query_answer(text: str, lex: LexiconLookup | None) -> str | None:
    """查词问句的词典直答；未命中或非问句返回 None，由调用方退回模型。"""
    parsed = parse_lookup_query(text)
    if not parsed or lex is None:
        return None
    kind, word = parsed
    if kind == "zh":
        hits, match = lex.lookup_zh(word)
    else:
        hits, match = lex.lookup_tj(word)
    if match not in ("exact", "partial") or not hits:
        return None
    direction = "中文 → 土家语" if kind == "zh" else "土家语 → 中文"
    lines = [
        "### 词典查词（tujia.biz）",
        "",
        f"查询：`{_esc(word)}`（{direction}）",
        "",
    ]
    if match == "partial":
        lines += ["仅部分匹配（未收录整条词条，以下为相近词条，慎用）：", ""]
    for e in hits[:5]:
        lines.append("- " + _entry_text(e))
    lines += ["", "以上为词级释义，未做语法组合；仅供核对。"]
    return "\n".join(lines)


def comparison_markdown(text: str, direction: str, lex: LexiconLookup | None,
                        source: str = "") -> str:
    """生成与模型输出并列展示的词典查词对照 Markdown。"""
    head = "### 词典查词对照"
    if lex is None:
        return f"{head}\n\n词典未加载（未配置 `TUJIA_LEXICON_URL` / `TUJIA_LEXICON_PATH`，或仍在加载）。"
    if direction.startswith("中文"):
        rows = segment_zh(text, lex)
        if not rows:
            return f"{head}\n\n没有可查询的中文词。"
        lines = [
            head + (f" · {source}" if source else ""),
            "",
            "| 中文分词 | 词典命中 | 状态 |",
            "|---|---|---|",
        ]
        matched = 0
        for r in rows:
            if r["match"] == "exact" and r["entries"]:
                matched += 1
                cell = "；".join(_entry_text(e) for e in r["entries"])
                status = "命中"
            elif r["match"] == "partial" and r["entries"]:
                cell = "；".join(_entry_text(e) for e in r["entries"])
                status = "仅部分匹配（慎用）"
            else:
                cell = "—"
                status = "未收录 OOV"
            lines.append(f"| {_esc(r['word'])} | {cell} | {status} |")
        lines += [
            "",
            f"分词 {len(rows)} 个，精确命中 {matched} 个；词典结果仅为词级释义，不能直接拼成整句。",
        ]
        return "\n".join(lines)

    rows = segment_tujia(text, lex)
    if not rows:
        return f"{head}\n\n没有可查询的土家语片段。"
    lines = [
        head + (f" · {source}" if source else ""),
        "",
        "| 土家语片段 | 词典反查 | 状态 |",
        "|---|---|---|",
    ]
    matched = 0
    for r in rows:
        if r["match"] in ("exact", "single") and r["entries"]:
            matched += 1
            cell = "；".join(_entry_text(e) for e in r["entries"])
            status = "命中（单音节，慎用）" if r.get("single") else "命中"
        else:
            cell = "—"
            status = "未收录 OOV"
        lines.append(f"| {_esc(r['word'])} | {cell} | {status} |")
    singles = sum(1 for r in rows if r.get("single"))
    lines += [
        "",
        f"切出 {len(rows)} 个片段，命中 {matched} 个（其中单音节 {singles} 个）；"
        "未标调匹配可能误切，结果仅供核对。",
    ]
    return "\n".join(lines)
