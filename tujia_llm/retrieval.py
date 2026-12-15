# -*- coding: utf-8 -*-
"""Retrieval and refusal layer.

The released adapter is a generator: it has no notion of "not in the dictionary",
so out-of-vocabulary words come back as invented syllables. This module adds an
optional local lexicon so that

1. word lookup is answered by the dictionary, not sampled from the model;
2. a word missing from the dictionary is refused instead of invented;
3. generated sentences are checked against the dictionary's syllable inventory
   and flagged when they contain sounds no entry uses.

No dictionary data ships with the package: pass ``--lexicon`` (or set
``TUJIA_LEXICON``) pointing at a JSONL file whose records carry the merged
lexicon schema (``g``, ``w_orth``, ``pos``, ``variety``, ``n_sources``...).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

POS_CHARS = "名动形数量代副助连介叹拟象"
TONES = str.maketrans("", "", "0123456789⁰¹²³⁴⁵⁶⁷⁸⁹")
KEEP = re.compile(r"[^\w\u0234-\u02FF]")

# The merged lexicon stores syllables in a normalized spelling (ɿ->ɨ, ʦ->ts, ʨ->tɕ,
# ʧ->tʂ) while the model writes ɿ / ʦ / ʨ / ʧ and old-style ʻ. Fold both sides so
# verification compares phonology, not typography.
CANON = str.maketrans({
    "ɿ": "ɨ", "ʦ": "ts", "ʧ": "tʂ", "ʨ": "tɕ", "ʥ": "dʑ", "ʣ": "dz", "ʤ": "dʤ",
    "ʼ": "ʰ", "ʻ": "ʰ", "’": "ʰ", "ɡ": "g",
})


def strip_tones(text: str) -> str:
    """Drop tone digits (ASCII and superscript) and punctuation, fold spelling variants."""
    return KEEP.sub("", (text or "").translate(TONES).translate(CANON))


def gloss_senses(gloss: str) -> list[str]:
    """Split a merged-lexicon ``g`` field into short Chinese senses."""
    t = (gloss or "").strip()
    t = re.sub(rf"^(?:[{POS_CHARS}]词?|[0-9１-９]+[.、])", "", t)
    t = re.sub(r"[（(][^）)]*[）)]", "", t)
    out = []
    for part in re.split(r"[，,；;、/／]", t):
        part = part.strip().strip("。").strip()
        part = re.sub(r"(同|等)$", "", part).strip()
        if 1 <= len(part) <= 12:
            out.append(part)
    return out


def query_senses(word: str) -> list[str]:
    """User query -> candidate senses (``砍/割`` asks for two senses at once)."""
    t = re.sub(rf"^(?:[{POS_CHARS}]词?)", "", (word or "").strip())
    # 括号里的内容常常是更常用的说法：擦黑（黄昏）→ 黄昏
    inner = [x.strip() for x in re.findall(r"[（(]([^）)]*)[）)]", t)]
    t = re.sub(r"[（(][^）)]*[）)]", "", t)
    out = []
    for part in re.split(r"[/／、，,；;]", t):
        part = part.strip().strip("。").strip()
        if part:
            out.append(part)
    for x in inner:
        if x and len(x) <= 12:
            out.append(x)
    return out or [(word or "").strip()]


@dataclass
class Entry:
    ipa: str
    pos: str = ""
    senses: list[str] = field(default_factory=list)
    varieties: list[str] = field(default_factory=list)
    n_sources: int = 0
    status: str = ""

    def as_dict(self) -> dict:
        return {
            "ipa": self.ipa,
            "pos": self.pos,
            "senses": self.senses,
            "varieties": self.varieties,
            "n_sources": self.n_sources,
            "status": self.status,
        }


class Lexicon:
    """In-memory merged lexicon with reverse and syllable-inventory lookup."""

    def __init__(self, path: str):
        self.path = path
        self.by_sense: dict[str, list[Entry]] = {}
        self.by_form: dict[str, list[Entry]] = {}
        self.syllables: set[str] = set()
        self._load()

    def _load(self) -> None:
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                r = json.loads(line)
                ipa = (r.get("w_orth") or r.get("w_ipa") or "").strip()
                if not ipa:
                    continue
                senses = gloss_senses(r.get("g", ""))
                e = Entry(
                    ipa=ipa,
                    pos=r.get("pos", ""),
                    senses=senses,
                    varieties=[v for v in (r.get("variety") or []) if v],
                    n_sources=int(r.get("n_sources") or 0),
                    status=r.get("status", ""),
                )
                form = strip_tones(ipa)
                if form:
                    self.by_form.setdefault(form, []).append(e)
                for s in senses:
                    self.by_sense.setdefault(s, []).append(e)
                for s in r.get("syl") or []:
                    b = strip_tones(s)
                    # Some merged records store a whole phrase in ``syl``; keep real syllables.
                    if b and len(b) <= 12:
                        self.syllables.add(b)
        self.max_syl = min(8, max((len(s) for s in self.syllables), default=1))

    def _known(self, tok: str) -> bool:
        """A token counts as known if it is a syllable or segmentable into syllables.

        Generated compounds (toŋtoŋkʰuei) and loan transcriptions are not dictionary
        entries themselves, so plain set membership over-flags them.
        """
        if tok in self.syllables:
            return True
        n = len(tok)
        reach = [False] * (n + 1)
        reach[0] = True
        for i in range(n):
            if not reach[i]:
                continue
            for size in range(1, min(self.max_syl, n - i) + 1):
                if tok[i:i + size] in self.syllables:
                    reach[i + size] = True
        return reach[n]

    def lookup_zh(self, word: str, limit: int = 8, variety: str = "") -> tuple[list[Entry], str]:
        """Return (entries, match) where match is exact | partial | none."""
        q = (word or "").strip()
        if not q:
            return [], "none"
        variants = query_senses(q)
        # 儿化/后缀差异：蚕儿 vs 蚕，只在词典确实有这个短形时才回退
        variants += [v[:-1] for v in list(variants)
                     if len(v) > 1 and v.endswith("儿") and v[:-1] in self.by_sense]
        hits: list[Entry] = []
        for v in variants:
            hits.extend(self.by_sense.get(v) or [])
        if variety:
            hits = [e for e in hits if any(variety in x for x in e.varieties)] or hits
        if hits:
            return self._rank(hits, limit, variants[0]), "exact"
        partial = []
        for sense, entries in self.by_sense.items():
            if len(sense) < 2:
                continue
            for v in variants:
                if v in sense or (sense in v and len(sense) / len(v) >= 0.5):
                    partial.extend(entries)
                    break
        if partial:
            return self._rank(partial, limit, variants[0]), "partial"
        return [], "none"

    def lookup_tj(self, ipa: str, limit: int = 5) -> tuple[list[Entry], str]:
        """Tujia form (tone values optional) -> entries."""
        form = strip_tones(ipa)
        if not form:
            return [], "none"
        hits = self.by_form.get(form)
        if hits:
            return self._rank(hits, limit), "exact"
        return [], "none"

    def verify(self, text: str) -> dict:
        """Check a generated Tujia string against the dictionary's syllable inventory."""
        toks = [strip_tones(t) for t in re.split(r"[\s，。；、,!?！？;:：]+", text or "")]
        toks = [t for t in toks if t]
        unknown = [t for t in toks if not self._known(t)]
        ratio = len(unknown) / len(toks) if toks else 0.0
        return {
            "syllables": len(toks),
            "unknown": unknown,
            "unknown_ratio": round(ratio, 3),
            "verified": bool(toks) and ratio <= 0.3,
        }

    @staticmethod
    def _rank(entries: list[Entry], limit: int, query: str = "") -> list[Entry]:
        """Prefer canonical entries with many sources that answer this query directly."""
        def score(e: Entry) -> int:
            s = e.n_sources
            if e.status == "canonical":
                s += 100
            if query and e.senses and e.senses[0] == query:
                s += 50
            if len(e.senses) > 4:
                s -= 30
            return -s

        seen, out = set(), []
        for e in sorted(entries, key=score):
            if e.ipa in seen:
                continue
            seen.add(e.ipa)
            out.append(e)
            if len(out) >= limit:
                break
        return out


def open_lexicon(path: str) -> Lexicon | None:
    if not path:
        return None
    try:
        return Lexicon(path)
    except FileNotFoundError:
        raise SystemExit(f"lexicon not found: {path}")
