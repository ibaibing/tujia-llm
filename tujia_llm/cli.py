"""Command-line interface."""

import argparse
import json
import os
import re
import sys

from . import __version__
from .config import (
    DEFAULT_REPO,
    TPL_LOOKUP,
    TPL_LOOKUP_VAR,
    TPL_TJ2EN,
    TPL_TJ2ZH,
    TPL_ZH2TJ,
    VARIETIES,
    require_mlx,
    settings,
)
from .retrieval import open_lexicon


def _common() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--adapter", default=argparse.SUPPRESS,
                   help="local adapter directory/file, or a Hugging Face repo id")
    p.add_argument("--precision", choices=["auto", "bf16", "4bit"], default=argparse.SUPPRESS,
                   help="auto picks bf16 on machines with 32 GB or more")
    p.add_argument("--max-tokens", type=int, default=argparse.SUPPRESS)
    p.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                   help="machine-readable output")
    p.add_argument("--lexicon", default=argparse.SUPPRESS,
                   help="local merged-lexicon JSONL; answers lookup from the dictionary "
                        "and refuses unknown words instead of inventing them")
    p.add_argument("--allow-generate", action="store_true", default=argparse.SUPPRESS,
                   help="with --lexicon, still generate when a word is not in the dictionary")
    return p


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tujia-llm",
        description="Tujia language generation (research preview).",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    common = _common()
    sub = p.add_subparsers(dest="cmd", required=True)

    lk = sub.add_parser("lookup", parents=[common], help="Chinese word to Tujia form")
    lk.add_argument("word")
    lk.add_argument("--variety", choices=VARIETIES, default="",
                    help="ask for one variety's form (龙山/保靖/泸溪/永顺/来凤)")

    tr = sub.add_parser("translate", parents=[common], help="translate a sentence")
    tr.add_argument("text")
    tr.add_argument("--to", choices=["tj", "zh", "en"], default="tj",
                    help="target language: tj (Tujia), zh (Chinese), en (English)")
    tr.add_argument("--split", action="store_true",
                    help="split long Chinese sentences at punctuation before translating")

    sub.add_parser("info", parents=[common], help="show backend and model settings")
    return p


def _split_zh(text: str) -> list[str]:
    return [x for x in re.split(r"(?<=[，。！？；])", text) if x.strip()]


def run(args) -> dict:
    precision = getattr(args, "precision", "auto")
    max_tokens = getattr(args, "max_tokens", 96)
    adapter = getattr(args, "adapter", "") or os.environ.get("TUJIA_LLM_ADAPTER", "")
    lex_path = getattr(args, "lexicon", "") or os.environ.get("TUJIA_LEXICON", "")
    allow_generate = getattr(args, "allow_generate", False)

    cfg = settings(precision, DEFAULT_REPO)
    lexicon = open_lexicon(lex_path)

    if args.cmd == "info":
        return {
            "version": __version__,
            "base": cfg.base,
            "precision": cfg.precision,
            "ram_gb": cfg.ram_gb,
            "adapter": adapter or cfg.repo,
            "lexicon": lex_path or None,
            "lexicon_entries": len(lexicon.by_form) if lexicon else 0,
            "platform": f"{sys.platform}/{os.uname().machine}",
        }

    # Dictionary answering does not need the 16 GB model at all.
    if args.cmd == "lookup" and lexicon:
        variety = getattr(args, "variety", "")
        hits, match = lexicon.lookup_zh(args.word, variety=variety)
        if hits and match == "exact":
            matched = bool(variety) and any(
                variety in v for e in hits for v in e.varieties)
            return {
                "input": args.word,
                "output": "；".join(e.ipa for e in hits[:3]),
                "match": "exact",
                "source": "lexicon",
                "variety": variety or None,
                "variety_matched": matched if variety else None,
                "entries": [e.as_dict() for e in hits],
            }
        if not allow_generate:
            res = {
                "input": args.word,
                "output": f"词典未收录「{args.word}」，为避免编造不生成。"
                          f"如需模型猜一个，加 --allow-generate。",
                "match": match,
                "source": "refusal",
                "refused": True,
            }
            if hits:
                res["suggestions"] = [e.as_dict() for e in hits]
                res["output"] = (f"词典里没有「{args.word}」这一条，只有相近条目，"
                                 f"为避免编造不生成。加 --allow-generate 可让模型猜。")
            return res

    require_mlx()
    from .backend_mlx import MlxBackend, resolve_adapter

    backend = MlxBackend(cfg.base, resolve_adapter(adapter or None, cfg.repo),
                         max_tokens=max_tokens)

    if args.cmd == "lookup":
        v = getattr(args, "variety", "")
        prompt = (TPL_LOOKUP_VAR.format(zh=args.word, v=v) if v
                  else TPL_LOOKUP.format(zh=args.word))
        out = backend.ask(prompt)
        res = {"input": args.word, "output": out, "source": "model"}
        if v:
            res["variety"] = v
        if lexicon:
            # Generated because the word is missing: hand back the check, do not hide it.
            res["oov"] = True
            res["verify"] = lexicon.verify(out)
        return res

    tpl = {"tj": TPL_ZH2TJ, "zh": TPL_TJ2ZH, "en": TPL_TJ2EN}[args.to]
    if args.to == "tj" and args.split and len(args.text) > 18:
        parts = [backend.ask(tpl.format(text=s), 64) for s in _split_zh(args.text)]
        res = {"input": args.text, "output": " ".join(parts), "split": len(parts)}
    else:
        res = {"input": args.text, "output": backend.ask(tpl.format(text=args.text))}

    if lexicon and args.to == "tj":
        res["verify"] = lexicon.verify(res["output"])
    return res


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    result = run(args)
    if getattr(args, "json", False):
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(result.get("output", result))
