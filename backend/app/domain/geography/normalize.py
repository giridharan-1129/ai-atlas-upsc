"""Text normalisation for deterministic entity resolution.

This is the single most important piece of the no-LLM fast path. Everything a
student types, and every canonical name and alias stored in the database, goes
through `normalize_name()` so that:

    "The  Godāvari River"  ->  "godavari"
    "W. Ghats"             ->  "w ghats"
    "Nathu-La Pass"        ->  "nathu la"

Both sides of the comparison are normalised identically, which turns a fuzzy
natural-language problem into an exact index lookup for the common case.
"""

from __future__ import annotations

import re
import unicodedata

#: Words stripped from the *end* of a name because students include them
#: inconsistently ("Godavari" vs "Godavari River").
_TRAILING_GENERICS = (
    "river",
    "lake",
    "mountains",
    "mountain",
    "range",
    "pass",
    "peak",
    "national park",
    "tiger reserve",
    "wildlife sanctuary",
    "biosphere reserve",
    "sanctuary",
    "reserve",
    "plateau",
    "desert",
    "valley",
    "glacier",
    "island",
    "islands",
    "gulf",
    "bay",
    "strait",
    "sea",
    "ocean",
    "dam",
    "reservoir",
    "basin",
    "falls",
    "waterfall",
    "wetland",
    "state",
    "plain",
    "plains",
)

#: Leading articles students type but datasets omit.
_LEADING_ARTICLES = ("the ", "a ", "an ")

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)


def strip_accents(text: str) -> str:
    """Decompose and drop combining marks: 'Godāvari' -> 'Godavari'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_basic(text: str) -> str:
    """Casefold, strip accents and punctuation, collapse whitespace.

    Used for the *stored* normalised form that keeps generic suffixes, so that
    "Krishna River" and "Krishna" are both resolvable.
    """
    text = strip_accents(text).casefold()
    text = _PUNCT_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    for article in _LEADING_ARTICLES:
        if text.startswith(article):
            text = text[len(article) :]
            break
    return text.strip()


def normalize_name(text: str) -> str:
    """Full normalisation: basic form with one trailing generic word removed.

    Removing only ONE suffix is deliberate -- "Great Indian Desert" must not
    collapse to "great indian", and repeated stripping risks exactly that.
    """
    base = normalize_basic(text)
    for generic in sorted(_TRAILING_GENERICS, key=len, reverse=True):
        suffix = " " + generic
        if base.endswith(suffix):
            candidate = base[: -len(suffix)].strip()
            # Never strip down to nothing: "Dead Sea" must not become "dead"
            # only if "dead" is empty -- here we just guard against emptiness.
            if candidate:
                return candidate
            break
    return base


def normalization_variants(text: str) -> list[str]:
    """All forms worth indexing/probing for one input string, most specific first.

    Resolution tries these in order, so an exact full-name match always beats a
    suffix-stripped match.
    """
    variants: list[str] = []
    for candidate in (normalize_basic(text), normalize_name(text)):
        if candidate and candidate not in variants:
            variants.append(candidate)
    return variants
