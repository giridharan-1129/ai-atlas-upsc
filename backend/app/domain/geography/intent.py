"""Rule-based intent parsing.

This module is the reason "Show Nathu La" costs zero tokens. It recognises the
shapes a geography question actually takes, using a controlled lexicon of
category and relation words, and only reports `needs_ai=True` when it genuinely
cannot classify the request (spec 7.5).

Everything it produces is validated against the enums in `enums.py`, so a
parsed intent can never name a category or relation the database does not have.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.geography.enums import EntityType, RelationType
from app.domain.geography.normalize import normalize_basic


class IntentKind(StrEnum):
    LOCATE = "locate"
    FILTER = "filter"
    RELATION = "relation"
    ADMIN_MEMBERSHIP = "admin_membership"
    FACT = "fact"
    CONCEPT = "concept"
    COMPARE = "compare"
    UNKNOWN = "unknown"


@dataclass(slots=True)
class ParsedIntent:
    kind: IntentKind
    subject_text: str | None = None
    secondary_text: str | None = None
    entity_types: list[str] = field(default_factory=list)
    region_text: str | None = None
    relation_type: str | None = None
    relation_direction: str = "both"
    fact_keys: list[str] = field(default_factory=list)
    confidence: float = 0.0
    needs_ai: bool = False
    uses_pronoun: bool = False


# ---------------------------------------------------------------------------
# lexicons
# ---------------------------------------------------------------------------
#: Plural/singular category words -> allowed entity types. Longest phrase wins,
#: so "tiger reserves" is not swallowed by "reserves".
CATEGORY_LEXICON: dict[str, list[EntityType]] = {
    "national parks": [EntityType.NATIONAL_PARK],
    "national park": [EntityType.NATIONAL_PARK],
    "tiger reserves": [EntityType.TIGER_RESERVE],
    "tiger reserve": [EntityType.TIGER_RESERVE],
    "wildlife sanctuaries": [EntityType.WILDLIFE_SANCTUARY],
    "wildlife sanctuary": [EntityType.WILDLIFE_SANCTUARY],
    "sanctuaries": [EntityType.WILDLIFE_SANCTUARY],
    "biosphere reserves": [EntityType.BIOSPHERE_RESERVE],
    "biosphere reserve": [EntityType.BIOSPHERE_RESERVE],
    "ramsar sites": [EntityType.RAMSAR_SITE, EntityType.WETLAND],
    "ramsar site": [EntityType.RAMSAR_SITE, EntityType.WETLAND],
    "wetlands": [EntityType.WETLAND, EntityType.RAMSAR_SITE],
    "wetland": [EntityType.WETLAND, EntityType.RAMSAR_SITE],
    "protected areas": [
        EntityType.NATIONAL_PARK,
        EntityType.TIGER_RESERVE,
        EntityType.WILDLIFE_SANCTUARY,
        EntityType.BIOSPHERE_RESERVE,
    ],
    "rivers": [EntityType.RIVER, EntityType.TRIBUTARY],
    "river": [EntityType.RIVER, EntityType.TRIBUTARY],
    "tributaries": [EntityType.TRIBUTARY],
    "river basins": [EntityType.RIVER_BASIN],
    "lakes": [EntityType.LAKE],
    "lake": [EntityType.LAKE],
    "reservoirs": [EntityType.RESERVOIR],
    "dams": [EntityType.DAM],
    "dam": [EntityType.DAM],
    "waterfalls": [EntityType.WATERFALL],
    "waterfall": [EntityType.WATERFALL],
    "falls": [EntityType.WATERFALL],
    "mountain ranges": [EntityType.MOUNTAIN_RANGE],
    "mountain range": [EntityType.MOUNTAIN_RANGE],
    "ranges": [EntityType.MOUNTAIN_RANGE],
    "mountains": [EntityType.MOUNTAIN, EntityType.PEAK, EntityType.MOUNTAIN_RANGE],
    "peaks": [EntityType.PEAK, EntityType.MOUNTAIN],
    "peak": [EntityType.PEAK, EntityType.MOUNTAIN],
    "hills": [EntityType.HILL],
    "plateaus": [EntityType.PLATEAU],
    "plateau": [EntityType.PLATEAU],
    "passes": [EntityType.PASS],
    "pass": [EntityType.PASS],
    "valleys": [EntityType.VALLEY],
    "valley": [EntityType.VALLEY],
    "glaciers": [EntityType.GLACIER],
    "glacier": [EntityType.GLACIER],
    "deserts": [EntityType.DESERT],
    "desert": [EntityType.DESERT],
    "plains": [EntityType.PLAIN],
    "grasslands": [EntityType.GRASSLAND],
    "islands": [EntityType.ISLAND, EntityType.ARCHIPELAGO],
    "island": [EntityType.ISLAND, EntityType.ARCHIPELAGO],
    "archipelagos": [EntityType.ARCHIPELAGO],
    "coastlines": [EntityType.COASTLINE],
    "coasts": [EntityType.COASTLINE],
    "peninsulas": [EntityType.PENINSULA],
    "states": [EntityType.STATE, EntityType.UNION_TERRITORY],
    "state": [EntityType.STATE],
    "union territories": [EntityType.UNION_TERRITORY],
    "countries": [EntityType.COUNTRY],
    "continents": [EntityType.CONTINENT],
    "seas": [EntityType.SEA],
    "sea": [EntityType.SEA],
    "oceans": [EntityType.OCEAN],
    "ocean": [EntityType.OCEAN],
    "gulfs": [EntityType.GULF],
    "gulf": [EntityType.GULF],
    "bays": [EntityType.BAY],
    "straits": [EntityType.STRAIT],
    "strait": [EntityType.STRAIT],
    "channels": [EntityType.CHANNEL],
    "cities": [EntityType.CITY, EntityType.SETTLEMENT],
    "city": [EntityType.CITY],
    "towns": [EntityType.SETTLEMENT, EntityType.CITY],
}

#: Relation phrase -> (relation type, direction relative to the SUBJECT).
#: "tributaries of the Godavari" is an INCOMING tributary_of edge: the
#: tributaries point at the Godavari.
RELATION_LEXICON: dict[str, tuple[RelationType, str]] = {
    "tributaries of": (RelationType.TRIBUTARY_OF, "incoming"),
    "tributary of": (RelationType.TRIBUTARY_OF, "outgoing"),
    "tributaries": (RelationType.TRIBUTARY_OF, "incoming"),
    "drains into": (RelationType.DRAINS_INTO, "outgoing"),
    "drain into": (RelationType.DRAINS_INTO, "outgoing"),
    "empties into": (RelationType.DRAINS_INTO, "outgoing"),
    "falls into": (RelationType.DRAINS_INTO, "outgoing"),
    "mouth of": (RelationType.DRAINS_INTO, "outgoing"),
    "source of": (RelationType.ORIGINATES_IN, "outgoing"),
    "origin of": (RelationType.ORIGINATES_IN, "outgoing"),
    "originates in": (RelationType.ORIGINATES_IN, "outgoing"),
    "rises in": (RelationType.ORIGINATES_IN, "outgoing"),
    "part of": (RelationType.PART_OF, "outgoing"),
    "parts of": (RelationType.PART_OF, "incoming"),
    "belongs to": (RelationType.PART_OF, "outgoing"),
    "borders": (RelationType.BORDERS, "both"),
    "bordering": (RelationType.BORDERS, "both"),
    "neighbours of": (RelationType.BORDERS, "both"),
    "neighbors of": (RelationType.BORDERS, "both"),
    "connects": (RelationType.CONNECTS, "outgoing"),
    "connected by": (RelationType.CONNECTS, "incoming"),
    "passes through": (RelationType.PASSES_THROUGH, "outgoing"),
    "near": (RelationType.NEAR, "both"),
    "close to": (RelationType.NEAR, "both"),
}

#: Question words that indicate a specific stored fact rather than a location.
FACT_LEXICON: dict[str, list[str]] = {
    "how long": ["length_km"],
    "length of": ["length_km"],
    "how high": ["elevation_m", "height_m"],
    "how tall": ["elevation_m", "height_m"],
    "height of": ["height_m", "elevation_m"],
    "elevation of": ["elevation_m"],
    "altitude of": ["elevation_m"],
    "how big": ["area_sq_km"],
    "area of": ["area_sq_km"],
    "capital of": ["capital"],
    "when was": ["established", "ramsar_year", "opened"],
    "established": ["established"],
}

_PRONOUNS = {"it", "its", "this", "that", "they", "them", "there", "these", "those"}

_LOCATE_PREFIXES = (
    "show me the", "show me", "show the", "show all the", "show all", "show",
    "display the", "display", "locate the", "locate", "find the", "find",
    "where is the", "where is", "where are the", "where are", "where exactly is",
    "take me to the", "take me to", "zoom to the", "zoom to", "go to the", "go to",
    "map the", "map", "point out the", "point out", "highlight the", "highlight",
    "i want to see the", "i want to see", "can you show me the", "can you show me",
    "what is the location of", "what is the location of the",
)

_FILLER_SUFFIXES = (
    " on the map", " in the map", " on map", " please", " for me", " now",
)

_CONCEPT_PATTERNS = (
    re.compile(r"\bdifference between (?P<a>.+?) and (?P<b>.+)$"),
    re.compile(r"\bwhat (?:is|are) (?:a|an|the)? ?(?P<a>.+?)\?*$"),
    re.compile(r"\bwhy (?:is|are|does|do) (?P<a>.+)$"),
    re.compile(r"\bhow (?:is|are|does|do) (?P<a>.+?) (?:formed|form|work)"),
    re.compile(r"\bexplain (?P<a>.+)$"),
    re.compile(r"\bdefine (?P<a>.+)$"),
)

_COMPARE_PATTERN = re.compile(r"\bcompare (?P<a>.+?) (?:and|with|to|vs\.?|versus) (?P<b>.+)$")

_ADMIN_MEMBERSHIP_PATTERNS = (
    re.compile(
        r"\bwhich states?(?:/ut|s and union territories)? (?:does|do) (?P<subject>.+?) "
        r"(?:flow through|pass through|run through|cross|go through|flow|traverse)"
    ),
    re.compile(r"\bstates? (?:through which|that) (?P<subject>.+?) (?:flows?|passes?)"),
    re.compile(r"\bwhich states? (?:is|are) (?P<subject>.+?) (?:in|located in|part of)"),
    re.compile(r"\b(?P<subject>.+?) flows? through which states?"),
    re.compile(r"\bstates? covered by (?P<subject>.+)$"),
)

_RELATION_OF_PATTERN = re.compile(
    r"^(?P<phrase>[a-z ]+?) of (?:the )?(?P<subject>.+)$"
)

#: "<category> in <region>" / "<category> of <region>"
_FILTER_PATTERN = re.compile(
    r"^(?P<category>[a-z ]+?) (?:in|of|within|across|located in) (?:the )?(?P<region>.+)$"
)

_QUESTION_TAIL = re.compile(r"[?!.]+$")

#: Openings that signal a question this product does not answer. Catching them
#: here lets us say "out of scope" honestly instead of reporting the student's
#: question as a missing map feature (spec 9.3 `out_of_scope`).
_OUT_OF_SCOPE_OPENERS = (
    "who ", "who's", "whose ", "when did", "when was the first", "what year",
    "how much does", "how much is", "how many people", "what time",
    "who is the", "write ", "translate ", "calculate ", "book ", "buy ",
    "weather in", "temperature in", "news about", "price of", "population of",
)

#: Terms that mark a request as outside the current/static geography scope.
_EXCLUDED_TOPIC_TERMS = (
    "in 1947", "in 1950", "historical", "history of", "ancient", "medieval",
    "empire", "dynasty", "before independence", "colonial", "partition of",
)


def _is_out_of_scope(text: str) -> bool:
    if any(text.startswith(opener) for opener in _OUT_OF_SCOPE_OPENERS):
        return True
    return any(term in text for term in _EXCLUDED_TOPIC_TERMS)


def _strip_prefixes(text: str) -> tuple[str, bool]:
    """Remove a leading imperative. Returns (remainder, matched)."""
    for prefix in sorted(_LOCATE_PREFIXES, key=len, reverse=True):
        if text.startswith(prefix + " "):
            return text[len(prefix) + 1 :].strip(), True
        if text == prefix:
            return "", True
    return text, False


def _strip_fillers(text: str) -> str:
    changed = True
    while changed:
        changed = False
        for suffix in _FILLER_SUFFIXES:
            if text.endswith(suffix):
                text = text[: -len(suffix)].strip()
                changed = True
    return text.strip()


def _match_category(text: str) -> list[str] | None:
    """Longest-phrase category match over the whole string."""
    probe = normalize_basic(text)
    if not probe:
        return None
    if probe in CATEGORY_LEXICON:
        return [t.value for t in CATEGORY_LEXICON[probe]]
    # Allow a leading qualifier: "all national parks", "major rivers".
    for filler in ("all ", "major ", "important ", "famous ", "the ", "any "):
        if probe.startswith(filler):
            trimmed = probe[len(filler) :]
            if trimmed in CATEGORY_LEXICON:
                return [t.value for t in CATEGORY_LEXICON[trimmed]]
    return None


def _contains_pronoun(text: str) -> bool:
    tokens = set(normalize_basic(text).split())
    return bool(tokens & _PRONOUNS)


def parse_intent(message: str) -> ParsedIntent:
    """Classify a student's message. Never raises."""
    raw = (message or "").strip()
    if not raw:
        return ParsedIntent(kind=IntentKind.UNKNOWN, needs_ai=False, confidence=0.0)

    lowered = _QUESTION_TAIL.sub("", raw.strip().lower()).strip()
    lowered = _strip_fillers(lowered)
    pronoun = _contains_pronoun(lowered)

    # --- 0. clearly outside V1 scope ---------------------------------------
    if _is_out_of_scope(lowered):
        return ParsedIntent(kind=IntentKind.UNKNOWN, needs_ai=False, confidence=0.9)

    # --- 1. comparison -----------------------------------------------------
    match = _COMPARE_PATTERN.search(lowered)
    if match:
        return ParsedIntent(
            kind=IntentKind.COMPARE,
            subject_text=match.group("a").strip(),
            secondary_text=match.group("b").strip(),
            confidence=0.85,
            uses_pronoun=pronoun,
        )

    # --- 2. administrative membership -------------------------------------
    for pattern in _ADMIN_MEMBERSHIP_PATTERNS:
        match = pattern.search(lowered)
        if match:
            return ParsedIntent(
                kind=IntentKind.ADMIN_MEMBERSHIP,
                subject_text=match.group("subject").strip(),
                confidence=0.9,
                uses_pronoun=_contains_pronoun(match.group("subject")),
            )

    # --- 3. stored facts ---------------------------------------------------
    for phrase, keys in FACT_LEXICON.items():
        if lowered.startswith(phrase + " ") or f" {phrase} " in f" {lowered} ":
            remainder = lowered.split(phrase, 1)[1].strip()
            remainder = re.sub(r"^(is|are|was|were|the|a|an)\b", "", remainder).strip()
            if remainder:
                return ParsedIntent(
                    kind=IntentKind.FACT,
                    subject_text=remainder,
                    fact_keys=keys,
                    confidence=0.8,
                    uses_pronoun=_contains_pronoun(remainder),
                )

    # --- 4. relations ------------------------------------------------------
    body, _ = _strip_prefixes(lowered)
    body = body or lowered
    for phrase, (relation, direction) in sorted(
        RELATION_LEXICON.items(), key=lambda kv: len(kv[0]), reverse=True
    ):
        marker = f"{phrase} "
        index = body.find(marker)
        if index == -1:
            continue
        subject = body[index + len(marker) :].strip()
        subject = re.sub(r"^(the|a|an)\s+", "", subject)
        if not subject:
            continue
        return ParsedIntent(
            kind=IntentKind.RELATION,
            subject_text=subject,
            relation_type=relation.value,
            relation_direction=direction,
            confidence=0.88,
            uses_pronoun=_contains_pronoun(subject),
        )

    # Bare "<subject> tributaries" / "<subject> tributaries?" form.
    trailing = re.match(r"^(?P<subject>.+?)\s+tributaries$", body)
    if trailing:
        return ParsedIntent(
            kind=IntentKind.RELATION,
            subject_text=trailing.group("subject").strip(),
            relation_type=RelationType.TRIBUTARY_OF.value,
            relation_direction="incoming",
            confidence=0.8,
            uses_pronoun=pronoun,
        )

    # --- 5. category + region filter --------------------------------------
    match = _FILTER_PATTERN.match(body)
    if match:
        types = _match_category(match.group("category"))
        if types:
            return ParsedIntent(
                kind=IntentKind.FILTER,
                entity_types=types,
                region_text=match.group("region").strip(),
                confidence=0.9,
            )

    # Category with no region: "show all national parks".
    bare_types = _match_category(body)
    if bare_types:
        return ParsedIntent(
            kind=IntentKind.FILTER, entity_types=bare_types, confidence=0.7
        )

    # --- 6. conceptual questions ------------------------------------------
    for pattern in _CONCEPT_PATTERNS:
        match = pattern.search(lowered)
        if match:
            groups = match.groupdict()
            # "What is the Godavari" is a lookup, not a concept question; only
            # treat it as conceptual when the subject is a CATEGORY word.
            subject = (groups.get("a") or "").strip()
            if groups.get("b"):
                return ParsedIntent(
                    kind=IntentKind.CONCEPT,
                    subject_text=subject,
                    secondary_text=groups["b"].strip(),
                    confidence=0.75,
                )
            if _match_category(subject):
                return ParsedIntent(
                    kind=IntentKind.CONCEPT, subject_text=subject, confidence=0.7
                )
            return ParsedIntent(
                kind=IntentKind.LOCATE,
                subject_text=subject,
                confidence=0.6,
                uses_pronoun=_contains_pronoun(subject),
            )

    # --- 7. plain lookup ---------------------------------------------------
    subject, had_prefix = _strip_prefixes(lowered)
    subject = subject.strip()
    if subject:
        return ParsedIntent(
            kind=IntentKind.LOCATE,
            subject_text=subject,
            confidence=0.75 if had_prefix else 0.5,
            uses_pronoun=_contains_pronoun(subject),
        )

    return ParsedIntent(kind=IntentKind.UNKNOWN, needs_ai=True, confidence=0.0)
