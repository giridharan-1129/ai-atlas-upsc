"""Curated conceptual explanations.

Spec 3.7 asks for verified concept content first, and a bounded generated
answer only when none exists. These entries cover the comparisons that come up
constantly in UPSC geography, so the common conceptual questions are answered
deterministically - and each one names real catalogue entities as examples, so
the map can illustrate the concept without inventing anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.geography.normalize import normalize_basic


@dataclass(frozen=True, slots=True)
class Concept:
    key: str
    title: str
    explanation: str
    #: Slugs of catalogue entities that illustrate the concept.
    example_slugs: list[str] = field(default_factory=list)
    source_slugs: list[str] = field(default_factory=list)


_CONCEPTS: tuple[Concept, ...] = (
    Concept(
        key="gulf|strait",
        title="Gulf versus strait",
        explanation=(
            "A gulf is a large area of sea partly enclosed by land, open to the ocean "
            "on one side - it is a body of water. A strait is a narrow channel of "
            "water that connects two larger bodies of water and usually separates two "
            "landmasses - it is a passage. Put simply: a gulf is a bay-like indentation "
            "you sail into, a strait is a corridor you sail through."
        ),
        example_slugs=["gulf-of-khambhat", "gulf-of-mannar", "palk-strait", "strait-of-malacca"],
        source_slugs=["ncert-geography", "gebco"],
    ),
    Concept(
        key="bay|gulf",
        title="Bay versus gulf",
        explanation=(
            "Both are coastal indentations where the sea reaches into the land, and the "
            "terms overlap in practice. By convention a gulf is larger, deeper and more "
            "enclosed with a narrower mouth, while a bay is wider and shallower relative "
            "to its opening. The naming is often historical rather than strictly "
            "geometric - the Bay of Bengal is far larger than most gulfs."
        ),
        example_slugs=["bay-of-bengal", "gulf-of-kutch", "gulf-of-khambhat"],
        source_slugs=["gebco"],
    ),
    Concept(
        key="national park|wildlife sanctuary",
        title="National park versus wildlife sanctuary",
        explanation=(
            "Both are protected areas under the Wild Life (Protection) Act, 1972, but "
            "they differ in how strictly they are protected. A national park has the "
            "higher level of protection: no human activity, grazing or private land "
            "rights are permitted, and boundaries are fixed by legislature. A wildlife "
            "sanctuary allows certain regulated human activities such as grazing or "
            "collection of forest produce where they do not harm wildlife, and its "
            "boundaries can be altered by notification. A sanctuary can be upgraded to "
            "a national park, but not the reverse."
        ),
        example_slugs=["kanha-national-park", "dachigam-wildlife-sanctuary"],
        source_slugs=["moefcc-protected-areas"],
    ),
    Concept(
        key="national park|tiger reserve",
        title="National park versus tiger reserve",
        explanation=(
            "A national park is a legal protection category. A tiger reserve is an "
            "administrative designation created under Project Tiger and notified by the "
            "National Tiger Conservation Authority, built around a 'core' critical tiger "
            "habitat plus a surrounding buffer zone where regulated use is allowed. The "
            "core is usually an existing national park or sanctuary, which is why Kanha "
            "National Park sits inside Kanha Tiger Reserve: the reserve is the larger "
            "management unit."
        ),
        example_slugs=["kanha-national-park", "kanha-tiger-reserve", "sariska-tiger-reserve"],
        source_slugs=["ntca", "moefcc-protected-areas"],
    ),
    Concept(
        key="western ghats|eastern ghats",
        title="Western Ghats versus Eastern Ghats",
        explanation=(
            "The Western Ghats are a continuous, steep escarpment running close and "
            "parallel to the west coast, averaging 900-1,600 m, and they intercept the "
            "south-west monsoon - which is why the windward side is so wet. The Eastern "
            "Ghats are discontinuous, lower and more irregular, broken up by the major "
            "east-flowing rivers (Mahanadi, Godavari, Krishna, Kaveri) that cut through "
            "them to reach the Bay of Bengal. The two meet in the Nilgiri Hills."
        ),
        example_slugs=["western-ghats", "eastern-ghats", "nilgiri-hills"],
        source_slugs=["ncert-geography"],
    ),
    Concept(
        key="himalayan river|peninsular river",
        title="Himalayan rivers versus peninsular rivers",
        explanation=(
            "Himalayan rivers such as the Ganga, Indus and Brahmaputra are perennial: "
            "they are fed by both snowmelt and monsoon rain, they flow through young "
            "fold mountains, and they actively erode, meander and build large deltas. "
            "Peninsular rivers such as the Godavari, Krishna and Kaveri are largely "
            "seasonal and rain-fed, they flow over hard, stable old rock in shallow "
            "valleys with fixed courses, and most are shorter with smaller basins."
        ),
        example_slugs=["ganga-river", "brahmaputra-river", "godavari-river", "krishna-river"],
        source_slugs=["ncert-geography"],
    ),
    Concept(
        key="lake|lagoon",
        title="Lake versus lagoon",
        explanation=(
            "A lake is an inland body of standing water, usually fresh. A lagoon is a "
            "shallow coastal body of water separated from the sea by a barrier such as a "
            "sandbar, spit or coral reef, and it is typically brackish because it still "
            "exchanges water with the sea. Chilika and Pulicat are called lakes in common "
            "usage but are properly coastal lagoons."
        ),
        example_slugs=["chilika-lake", "pulicat-lake", "vembanad-lake", "lake-baikal"],
        source_slugs=["ramsar-sis"],
    ),
    Concept(
        key="plateau|plain",
        title="Plateau versus plain",
        explanation=(
            "A plateau is an elevated, relatively flat-topped upland standing distinctly "
            "above the land around it, usually bounded by steep slopes or escarpments - "
            "the Deccan and the Chota Nagpur plateaus, for example. A plain is a large "
            "area of low, level or gently rolling land at low elevation, typically built "
            "from river-deposited alluvium, like the Indo-Gangetic Plain."
        ),
        example_slugs=["deccan-plateau", "chota-nagpur-plateau", "indo-gangetic-plain"],
        source_slugs=["ncert-geography"],
    ),
    Concept(
        key="pass|valley",
        title="Mountain pass versus valley",
        explanation=(
            "A pass is a navigable gap or saddle through a mountain ridge - the lowest "
            "point on a crest line, used as a route across the range, such as the Nathu "
            "La or the Zoji La. A valley is the elongated low area between ranges, "
            "usually carved by a river or a glacier, such as the Kashmir or Spiti valley. "
            "A pass crosses a barrier; a valley runs along between barriers."
        ),
        example_slugs=["nathu-la", "zoji-la", "kashmir-valley", "spiti-valley"],
        source_slugs=["ncert-geography"],
    ),
    Concept(
        key="tributary|distributary",
        title="Tributary versus distributary",
        explanation=(
            "A tributary is a stream that flows INTO a larger river, adding its water - "
            "the Yamuna is a tributary of the Ganga. A distributary branches OFF a main "
            "river and carries water away from it, typically in a delta where the channel "
            "splits before reaching the sea - the Hooghly is a distributary of the Ganga. "
            "Tributaries converge upstream; distributaries diverge downstream."
        ),
        example_slugs=["yamuna-river", "ganga-river", "chambal-river"],
        source_slugs=["ncert-geography", "india-wris"],
    ),
    Concept(
        key="biosphere reserve",
        title="What a biosphere reserve is",
        explanation=(
            "A biosphere reserve is a large protected area designated to conserve a whole "
            "ecosystem together with the communities living in it. It is organised in "
            "three zones: a strictly protected core (often an existing national park), a "
            "buffer zone permitting research and limited use, and a transition zone where "
            "sustainable human activity continues. Some are also recognised internationally "
            "under UNESCO's Man and the Biosphere Programme."
        ),
        example_slugs=["nilgiri-biosphere-reserve", "nanda-devi-biosphere-reserve"],
        source_slugs=["unesco-mab"],
    ),
    Concept(
        key="ramsar site",
        title="What a Ramsar site is",
        explanation=(
            "A Ramsar site is a wetland designated as internationally important under the "
            "Convention on Wetlands, signed at Ramsar in Iran in 1971. Designation commits "
            "the country to maintaining the site's ecological character and using it "
            "sustainably. India's first Ramsar sites, designated in 1981, were Chilika Lake "
            "and Keoladeo National Park."
        ),
        example_slugs=["chilika-lake", "keoladeo-national-park", "loktak-lake", "wular-lake"],
        source_slugs=["ramsar-sis"],
    ),
)


def _tokens(text: str) -> set[str]:
    return set(normalize_basic(text).split())


def find_concept(subject: str, secondary: str | None = None) -> Concept | None:
    """Best matching curated concept, or None.

    For a comparison both sides must match; for a definition the single subject
    must match one side of the key.
    """
    subject_tokens = _tokens(subject or "")
    secondary_tokens = _tokens(secondary or "") if secondary else set()
    if not subject_tokens:
        return None

    best: tuple[int, Concept] | None = None
    for concept in _CONCEPTS:
        sides = [set(side.split()) for side in concept.key.split("|")]

        if secondary_tokens:
            if len(sides) < 2:
                continue
            forward = sides[0] & subject_tokens and sides[1] & secondary_tokens
            reverse = sides[1] & subject_tokens and sides[0] & secondary_tokens
            if not (forward or reverse):
                continue
            score = len(sides[0] & (subject_tokens | secondary_tokens)) + len(
                sides[1] & (subject_tokens | secondary_tokens)
            )
        else:
            overlap = max(len(side & subject_tokens) for side in sides)
            # A single-sided match needs the whole side to be present, so
            # "what is a lake" does not match "lake|lagoon".
            if not any(side <= subject_tokens for side in sides):
                continue
            score = overlap

        if best is None or score > best[0]:
            best = (score, concept)

    return best[1] if best else None
