# -*- coding: utf-8 -*-
"""Retrieval and refusal layer.

The released adapter is a generator: it has no notion of "not in the dictionary",
so out-of-vocabulary words come back as invented syllables. This module adds an
optional local lexicon so that

1. word lookup is answered by the dictionary, not sampled from the model;
2. a word missing from the dictionary is refused instead of invented;
3. generated sentences are checked against the dictionary's syllable inventory
   and flagged when they contain sounds no entry uses.

The lexicon query layer itself now lives in ``tujia_nlp.lexicon.query``
(TujiaNLP >= 0.6.0) and is shared with the other models; this module keeps the
historical names and the ``open_lexicon`` file check used by the CLI.

No dictionary data ships with the package: pass ``--lexicon`` (or set
``TUJIA_LEXICON``) pointing at a JSONL file whose records carry the merged
lexicon schema (``g``, ``w_orth``, ``pos``, ``variety``, ``n_sources``...).
"""
from __future__ import annotations

from tujia_nlp.lexicon.query import (
    CANON,
    POS_CHARS,
    Entry,
    LexiconLookup,
    gloss_senses,
    query_senses,
    strip_tones,
)

# Historical name kept for callers of this module.
Lexicon = LexiconLookup


def open_lexicon(path: str) -> Lexicon | None:
    if not path:
        return None
    try:
        return Lexicon(path)
    except FileNotFoundError:
        raise SystemExit(f"lexicon not found: {path}")


__all__ = [
    "CANON",
    "Entry",
    "Lexicon",
    "LexiconLookup",
    "POS_CHARS",
    "gloss_senses",
    "open_lexicon",
    "query_senses",
    "strip_tones",
]
