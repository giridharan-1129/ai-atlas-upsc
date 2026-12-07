"""Chat orchestration: the deterministic geography engine.

Pipeline (spec 7.4):
    parse intent -> resolve canonical entities -> query PostGIS ->
    compose a grounded answer -> derive allowlisted map actions -> validate

The LLM is optional and sits at the very end, used only when the rule-based
parser could not classify the request. Everything above still works with the
model provider switched off entirely (spec 1.3 principle 6).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.geography.actions import (
    build_collection_actions,
    build_focus_actions,
    build_relation_actions,
    validate_actions,
)
from app.domain.geography.camera import combined_bounds
from app.domain.geography.concepts import find_concept
from app.domain.geography.enums import EntityType, RelationType
from app.domain.geography.intent import IntentKind, ParsedIntent, parse_intent
from app.repositories.entity_repository import EntityRow
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    Clarification,
    ClarificationOption,
)
from app.schemas.entity import EntitySummary, RelatedEntityOut, SourceOut
from app.schemas.map import MapAction
from app.services.entity_service import EntityService, row_to_summary, rows_to_summaries

logger = logging.getLogger(__name__)

#: Human-readable labels for entity types, used in composed answers.
TYPE_LABELS: dict[str, str] = {
    EntityType.NATIONAL_PARK: "national park",
    EntityType.TIGER_RESERVE: "tiger reserve",
    EntityType.WILDLIFE_SANCTUARY: "wildlife sanctuary",
    EntityType.BIOSPHERE_RESERVE: "biosphere reserve",
    EntityType.RAMSAR_SITE: "Ramsar site",
    EntityType.RIVER: "river",
    EntityType.TRIBUTARY: "tributary",
    EntityType.RIVER_BASIN: "river basin",
    EntityType.MOUNTAIN_RANGE: "mountain range",
    EntityType.PEAK: "peak",
    EntityType.MOUNTAIN: "mountain",
    EntityType.HILL: "range of hills",
    EntityType.PLATEAU: "plateau",
    EntityType.PASS: "mountain pass",
    EntityType.VALLEY: "valley",
    EntityType.GLACIER: "glacier",
    EntityType.LAKE: "lake",
    EntityType.RESERVOIR: "reservoir",
    EntityType.DAM: "dam",
    EntityType.WETLAND: "wetland",
    EntityType.WATERFALL: "waterfall",
    EntityType.DESERT: "desert",
    EntityType.PLAIN: "plain",
    EntityType.GRASSLAND: "grassland",
    EntityType.ISLAND: "island",
    EntityType.ARCHIPELAGO: "island group",
    EntityType.COASTLINE: "coastline",
    EntityType.PENINSULA: "peninsula",
    EntityType.STATE: "state",
    EntityType.UNION_TERRITORY: "union territory",
    EntityType.COUNTRY: "country",
    EntityType.CONTINENT: "continent",
    EntityType.SEA: "sea",
    EntityType.OCEAN: "ocean",
    EntityType.GULF: "gulf",
    EntityType.BAY: "bay",
    EntityType.STRAIT: "strait",
    EntityType.CHANNEL: "channel",
    EntityType.CITY: "city",
    EntityType.SETTLEMENT: "settlement",
    EntityType.PLACE: "place",
}

PLURAL_LABELS: dict[str, str] = {
    EntityType.NATIONAL_PARK: "national parks",
    EntityType.TIGER_RESERVE: "tiger reserves",
    EntityType.WILDLIFE_SANCTUARY: "wildlife sanctuaries",
    EntityType.BIOSPHERE_RESERVE: "biosphere reserves",
    EntityType.RAMSAR_SITE: "Ramsar sites",
    EntityType.RIVER: "rivers",
    EntityType.TRIBUTARY: "tributaries",
    EntityType.MOUNTAIN_RANGE: "mountain ranges",
    EntityType.PEAK: "peaks",
    EntityType.PASS: "mountain passes",
    EntityType.LAKE: "lakes",
    EntityType.DAM: "dams",
    EntityType.WATERFALL: "waterfalls",
    EntityType.GLACIER: "glaciers",
    EntityType.VALLEY: "valleys",
    EntityType.PLATEAU: "plateaus",
    EntityType.DESERT: "deserts",
    EntityType.ISLAND: "islands",
    EntityType.STRAIT: "straits",
    EntityType.GULF: "gulfs",
    EntityType.STATE: "states",
    EntityType.CITY: "cities",
}


def type_label(entity_type: str, *, plural: bool = False) -> str:
    if plural:
        return PLURAL_LABELS.get(entity_type, entity_type.replace("_", " ") + "s")
    return TYPE_LABELS.get(entity_type, entity_type.replace("_", " "))


def format_fact_value(fact: object) -> str | None:
    """Render a typed fact value for prose, or None when there is nothing to show."""
    text = getattr(fact, "value_text", None)
    if text:
        return str(text)
    numeric = getattr(fact, "value_numeric", None)
    if numeric is not None:
        rendered = f"{numeric:,.0f}" if numeric == int(numeric) else f"{numeric:,.2f}"
        unit = getattr(fact, "unit", None)
        return f"{rendered} {unit}" if unit else rendered
    value_date = getattr(fact, "value_date", None)
    if value_date is not None:
        return value_date.isoformat()
    return None


def join_names(names: list[str], *, limit: int = 6) -> str:
    shown = names[:limit]
    remainder = len(names) - len(shown)
    if not shown:
        return ""
    text = shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]
    if remainder > 0:
        text += f", and {remainder} more"
    return text


def describe_relation(relation_type: str, direction: str, subject: str, count: int) -> str:
    """Phrase a relation result honestly, never implying exhaustiveness."""
    plural = count != 1
    verb = "are" if plural else "is"
    mapping: dict[tuple[str, str], str] = {
        (RelationType.TRIBUTARY_OF, "incoming"): (
            f"The verified catalogue records {count} "
            f"{'tributaries' if plural else 'tributary'} of the {subject}."
        ),
        (RelationType.TRIBUTARY_OF, "outgoing"): (
            f"The {subject} {verb} recorded as a tributary of the following."
        ),
        (RelationType.DRAINS_INTO, "outgoing"): f"The {subject} drains into the following.",
        (RelationType.DRAINS_INTO, "incoming"): (
            f"These rivers are recorded as draining into the {subject}."
        ),
        (RelationType.ORIGINATES_IN, "outgoing"): f"The {subject} originates here.",
        (RelationType.PART_OF, "outgoing"): f"The {subject} forms part of the following.",
        (RelationType.PART_OF, "incoming"): (
            f"These features are recorded as part of the {subject}."
        ),
        (RelationType.BORDERS, "both"): f"The {subject} borders the following.",
        (RelationType.CONNECTS, "outgoing"): f"The {subject} connects these water bodies.",
        (RelationType.PASSES_THROUGH, "outgoing"): f"The {subject} crosses the following.",
        (RelationType.PASSES_THROUGH, "incoming"): (
            f"These passes cross the {subject}."
        ),
        (RelationType.NEAR, "both"): f"Features recorded near the {subject}."
    }
    return mapping.get(
        (relation_type, direction),
        f"Recorded {relation_type.replace('_', ' ')} relationships for the {subject}.",
    )


#: A fuzzy match is only auto-accepted above this trigram similarity.
FUZZY_ACCEPT_SCORE = 0.55
#: ...and only when it is clearly ahead of the next distinct entity, either by
#: score or - when scores tie, which happens when two entities share an alias
#: form - by a decisive prominence margin.
FUZZY_SCORE_MARGIN = 0.08
FUZZY_PROMINENCE_MARGIN = 20


@dataclass(slots=True)
class ResolutionOutcome:
    rows: list[EntityRow]
    ambiguous: bool
    suggestions: list[EntityRow]
    #: True when the single row was accepted from a FUZZY match, so the answer
    #: can say so instead of silently pretending it was an exact hit.
    corrected_spelling: bool = False


class ChatService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        ai_engine: object | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.entity_service = EntityService(session)
        self.entities = self.entity_service.entities
        self.relations = self.entity_service.relations
        self.regions = self.entity_service.regions
        self.ai_engine = ai_engine

    # -- public ------------------------------------------------------------
    async def handle(self, request: ChatRequest) -> ChatResponse:
        intent = parse_intent(request.message)

        # Pronoun resolution against bounded canonical context (spec 3.10).
        if intent.uses_pronoun or (
            intent.subject_text is None and request.context_entity_ids
        ):
            intent = await self._resolve_pronoun(intent, request)

        handlers = {
            IntentKind.LOCATE: self._handle_locate,
            IntentKind.FILTER: self._handle_filter,
            IntentKind.RELATION: self._handle_relation,
            IntentKind.ADMIN_MEMBERSHIP: self._handle_admin_membership,
            IntentKind.FACT: self._handle_fact,
            IntentKind.CONCEPT: self._handle_concept,
            IntentKind.COMPARE: self._handle_compare,
        }
        handler = handlers.get(intent.kind)
        if handler is None:
            return await self._handle_unknown(request, intent)

        response = await handler(request, intent)  # type: ignore[operator]

        # Fall through to the AI path only when the deterministic engine could
        # not answer AND a provider is actually available.
        if (
            response.status == "not_found"
            and self.ai_engine is not None
            and self.settings.ai_available
        ):
            ai_response = await self._try_ai(request, intent, response)
            if ai_response is not None:
                return ai_response

        return response

    # -- helpers -----------------------------------------------------------
    async def _resolve_pronoun(
        self, intent: ParsedIntent, request: ChatRequest
    ) -> ParsedIntent:
        """Replace 'it'/'this' with the most recent context entity's name.

        If context holds more than one plausible referent we leave the pronoun
        in place; the handler will then ask for clarification rather than
        guessing which feature the student meant (spec 3.10).
        """
        if not request.context_entity_ids:
            return intent
        context_rows = await self.entities.get_many(request.context_entity_ids)
        if len(context_rows) != 1:
            return intent

        referent = context_rows[0].canonical_name
        if intent.subject_text:
            tokens = intent.subject_text.split()
            replaced = [
                referent
                if token.strip(",.").lower()
                in {"it", "its", "this", "that", "there", "these", "those"}
                else token
                for token in tokens
            ]
            intent.subject_text = " ".join(replaced)
            if referent not in intent.subject_text:
                intent.subject_text = referent
        else:
            intent.subject_text = referent
        intent.uses_pronoun = False
        return intent

    async def _resolve(self, text: str | None) -> ResolutionOutcome:
        if not text:
            return ResolutionOutcome(rows=[], ambiguous=False, suggestions=[])
        rows = await self.entities.resolve_by_name(text)
        if not rows:
            return ResolutionOutcome(rows=[], ambiguous=False, suggestions=[])

        exact_like = [r for r in rows if r.match_kind in ("exact", "alias")]
        if exact_like:
            # Several distinct entities share this name -> genuine ambiguity.
            if len({r.id for r in exact_like}) > 1:
                return ResolutionOutcome(
                    rows=exact_like, ambiguous=True, suggestions=exact_like
                )
            return ResolutionOutcome(rows=exact_like[:1], ambiguous=False, suggestions=[])

        # Only fuzzy hits. Accept the top one ONLY when it dominates clearly,
        # so a misspelling still works (checklist 19: "without knowing exact
        # spelling") without the system guessing between close candidates.
        top = rows[0]
        runner_up = rows[1] if len(rows) > 1 else None
        if top.match_score >= FUZZY_ACCEPT_SCORE:
            if runner_up is None:
                return ResolutionOutcome(
                    rows=[top], ambiguous=False, suggestions=[], corrected_spelling=True
                )
            score_gap = top.match_score - runner_up.match_score
            prominence_gap = top.prominence - runner_up.prominence
            if score_gap >= FUZZY_SCORE_MARGIN or (
                score_gap >= 0.0 and prominence_gap >= FUZZY_PROMINENCE_MARGIN
            ):
                return ResolutionOutcome(
                    rows=[top],
                    ambiguous=False,
                    suggestions=rows[1:4],
                    corrected_spelling=True,
                )

        return ResolutionOutcome(rows=[], ambiguous=False, suggestions=rows[:5])

    def _not_found(
        self, request: ChatRequest, term: str | None, suggestions: list[EntityRow]
    ) -> ChatResponse:
        term_text = f"'{term}'" if term else "that feature"
        if suggestions:
            names = join_names([r.canonical_name for r in suggestions], limit=4)
            answer = (
                f"I could not find {term_text} in the verified catalogue. "
                f"Did you mean {names}?"
            )
        else:
            answer = (
                f"I could not find {term_text} in the verified catalogue, so I have not "
                "moved the map. Try a different spelling, or ask about a river, mountain "
                "range, national park, pass, lake or strait."
            )
        return ChatResponse(
            request_id=request.request_id,
            conversation_id=request.conversation_id,
            status="not_found",
            answer=answer,
            entities=rows_to_summaries(suggestions),
            map_actions=[],  # never move the map on a miss (spec 3.6)
            diagnostic_code="entity_not_found",
        )

    def _clarify(
        self, request: ChatRequest, term: str | None, candidates: list[EntityRow]
    ) -> ChatResponse:
        options = [
            ClarificationOption(
                entity_id=row.id,
                label=row.canonical_name,
                description=" · ".join(
                    part
                    for part in (
                        type_label(row.entity_type).capitalize(),
                        ", ".join(row.region_names) if row.region_names else None,
                    )
                    if part
                ),
            )
            for row in candidates[:5]
        ]
        return ChatResponse(
            request_id=request.request_id,
            conversation_id=request.conversation_id,
            status="clarification_required",
            answer=(
                f"'{term}' matches more than one feature in the catalogue. "
                "Which one did you mean?"
            ),
            entities=rows_to_summaries(candidates[:5]),
            map_actions=[],  # no camera movement until the target is unique
            clarification=Clarification(
                question="Which one did you mean?", options=options
            ),
            diagnostic_code="ambiguous_entity",
        )

    async def _finish(
        self,
        request: ChatRequest,
        *,
        status: str,
        answer: str,
        entities: list[EntitySummary],
        actions: list[MapAction],
        related: list[RelatedEntityOut] | None = None,
        source_ids: list[uuid.UUID] | None = None,
        diagnostic_code: str | None = None,
        resolution_path: str = "deterministic",
    ) -> ChatResponse:
        actions = validate_actions(
            actions, entities, max_entities=self.settings.map_action_max_entities
        )
        sources: list[SourceOut] = []
        if source_ids:
            sources = await self.entity_service.sources_for(source_ids)
        approximate = any(
            e.geometry.available and e.geometry.is_approximate for e in entities
        )
        return ChatResponse(
            request_id=request.request_id,
            conversation_id=request.conversation_id,
            status=status,  # type: ignore[arg-type]
            answer=answer,
            entities=entities,
            related=related or [],
            map_actions=actions,
            sources=sources,
            diagnostic_code=diagnostic_code,
            resolution_path=resolution_path,  # type: ignore[arg-type]
            has_approximate_geometry=approximate,
        )

    # -- handlers ----------------------------------------------------------
    async def _handle_locate(
        self, request: ChatRequest, intent: ParsedIntent
    ) -> ChatResponse:
        outcome = await self._resolve(intent.subject_text)
        if outcome.ambiguous:
            return self._clarify(request, intent.subject_text, outcome.suggestions)
        if not outcome.rows:
            return self._not_found(request, intent.subject_text, outcome.suggestions)

        row = outcome.rows[0]
        summary = row_to_summary(row)
        facts = await self.entities.get_facts(row.id)

        parts: list[str] = []
        if outcome.corrected_spelling:
            # Say so rather than silently correcting the student (spec 9.4:
            # fuzzy matches must be distinguishable from exact ones).
            parts.append(
                f"Showing the closest match for '{intent.subject_text}'."
            )
        label = type_label(row.entity_type)
        article = "an" if label[0] in "aeiou" else "a"
        where = ""
        if row.region_names:
            where = f" in {join_names(row.region_names, limit=4)}"
        parts.append(f"{row.canonical_name} is {article} {label}{where}.")

        if row.summary:
            parts.append(row.summary)

        highlights = []
        for fact in facts[:2]:
            value = format_fact_value(fact)
            if value:
                highlights.append(f"{fact.label}: {value}.")
        if highlights:
            parts.append(" ".join(highlights))

        if summary.camera is None:
            parts.append(
                "The catalogue has no verified geometry for it yet, so the map has "
                "not moved."
            )
        elif summary.geometry.is_approximate:
            parts.append(
                "The outline shown is an approximate development geometry, not a "
                "survey boundary."
            )

        actions = build_focus_actions(
            [summary], max_entities=self.settings.map_action_max_entities
        )
        return await self._finish(
            request,
            status="resolved",
            answer=" ".join(parts),
            entities=[summary],
            actions=actions,
            source_ids=[row.id],
        )

    async def _handle_filter(
        self, request: ChatRequest, intent: ParsedIntent
    ) -> ChatResponse:
        region_codes: list[str] | None = None
        region_name: str | None = None

        if intent.region_text:
            region = await self.regions.resolve(intent.region_text)
            if region is None:
                # The region might itself be a catalogue entity (e.g. "the
                # Western Ghats"), which is not an administrative filter.
                outcome = await self._resolve(intent.region_text)
                if not outcome.rows:
                    return self._not_found(request, intent.region_text, outcome.suggestions)
                region_name = outcome.rows[0].canonical_name
                return await self._handle_filter_by_country(
                    request, intent, outcome.rows[0]
                )
            region_codes = [region.code]
            region_name = region.name

        limit = min(self.settings.search_page_size_max, 40)
        rows, has_more = await self.entities.filter_entities(
            entity_types=intent.entity_types, region_codes=region_codes, limit=limit
        )
        if not rows:
            label = (
                type_label(intent.entity_types[0], plural=True)
                if intent.entity_types
                else "features"
            )
            where = f" in {region_name}" if region_name else ""
            return ChatResponse(
                request_id=request.request_id,
                conversation_id=request.conversation_id,
                status="not_found",
                answer=(
                    f"The verified catalogue has no {label}{where} yet. "
                    "Coverage is being expanded in batches."
                ),
                map_actions=[],
                diagnostic_code="empty_filter_result",
            )

        summaries = rows_to_summaries(rows)
        label = type_label(rows[0].entity_type, plural=True)
        where = f" in {region_name}" if region_name else ""
        answer = (
            f"The catalogue records {len(rows)} {label}{where}: "
            f"{join_names([r.canonical_name for r in rows], limit=6)}."
        )
        if has_more:
            answer += (
                f" Showing the first {len(rows)}; narrow the category or region to "
                "see fewer."
            )
        answer += " This reflects current catalogue coverage, not a complete national list."

        actions = build_collection_actions(
            summaries, max_entities=self.settings.map_action_max_entities
        )
        return await self._finish(
            request,
            status="resolved" if not has_more else "partial",
            answer=answer,
            entities=summaries,
            actions=actions,
            source_ids=[r.id for r in rows[:12]],
            diagnostic_code="result_truncated" if has_more else None,
        )

    async def _handle_filter_by_country(
        self, request: ChatRequest, intent: ParsedIntent, region_row: EntityRow
    ) -> ChatResponse:
        """'<category> in <a non-administrative feature>' - e.g. peaks in the Himalayas.

        Answered through the relation graph (part_of / passes_through), which is
        the only verified connection we have between a feature and a region.
        """
        pairs = await self.relations.find(
            region_row.id,
            relation_types=[
                RelationType.PART_OF.value,
                RelationType.PASSES_THROUGH.value,
                RelationType.LOCATED_IN.value,
                RelationType.ORIGINATES_IN.value,
            ],
            direction="incoming",
            limit=60,
        )
        member_ids = [rel.source_entity_id for rel, _way in pairs]
        rows = await self.entities.get_many(member_ids)
        if intent.entity_types:
            rows = [r for r in rows if r.entity_type in intent.entity_types]

        if not rows:
            label = (
                type_label(intent.entity_types[0], plural=True)
                if intent.entity_types
                else "features"
            )
            return ChatResponse(
                request_id=request.request_id,
                conversation_id=request.conversation_id,
                status="not_found",
                answer=(
                    f"The catalogue does not yet record any {label} linked to "
                    f"{region_row.canonical_name}."
                ),
                map_actions=[],
                diagnostic_code="empty_relation_result",
            )

        summaries = rows_to_summaries(rows)
        main = row_to_summary(region_row)
        label = type_label(rows[0].entity_type, plural=True)
        answer = (
            f"The catalogue links {len(rows)} {label} to {region_row.canonical_name}: "
            f"{join_names([r.canonical_name for r in rows], limit=6)}. "
            "This reflects recorded relationships, not an exhaustive list."
        )
        actions = build_relation_actions(
            main, summaries, max_entities=self.settings.map_action_max_entities
        )
        return await self._finish(
            request,
            status="resolved",
            answer=answer,
            entities=[main, *summaries],
            actions=actions,
            source_ids=[region_row.id, *[r.id for r in rows[:12]]],
        )

    async def _handle_relation(
        self, request: ChatRequest, intent: ParsedIntent
    ) -> ChatResponse:
        outcome = await self._resolve(intent.subject_text)
        if outcome.ambiguous:
            return self._clarify(request, intent.subject_text, outcome.suggestions)
        if not outcome.rows:
            return self._not_found(request, intent.subject_text, outcome.suggestions)

        subject = outcome.rows[0]
        pairs = await self.relations.find(
            subject.id,
            relation_types=[intent.relation_type] if intent.relation_type else None,
            direction=intent.relation_direction,
            limit=60,
        )
        if not pairs:
            main = row_to_summary(subject)
            relation_text = (intent.relation_type or "related").replace("_", " ")
            return await self._finish(
                request,
                status="partial",
                answer=(
                    f"The verified catalogue does not currently record any "
                    f"'{relation_text}' relationships for {subject.canonical_name}. "
                    "I have focused the map on it instead."
                ),
                entities=[main],
                actions=build_focus_actions(
                    [main], max_entities=self.settings.map_action_max_entities
                ),
                source_ids=[subject.id],
                diagnostic_code="no_recorded_relations",
            )

        other_ids = [
            (rel.target_entity_id if way == "outgoing" else rel.source_entity_id)
            for rel, way in pairs
        ]
        others = {r.id: r for r in await self.entities.get_many(other_ids)}

        related_out: list[RelatedEntityOut] = []
        related_rows: list[EntityRow] = []
        for relation, way in pairs:
            other_id = (
                relation.target_entity_id if way == "outgoing" else relation.source_entity_id
            )
            other = others.get(other_id)
            if other is None:
                continue
            other.match_kind = "relation"
            related_rows.append(other)
            related_out.append(
                RelatedEntityOut(
                    relation_type=relation.relation_type,
                    direction=way,
                    entity=row_to_summary(other),
                    note=relation.note,
                    source_id=relation.source_id,
                )
            )

        main = row_to_summary(subject)
        related_summaries = rows_to_summaries(related_rows)
        headline = describe_relation(
            intent.relation_type or pairs[0][0].relation_type,
            intent.relation_direction,
            subject.canonical_name,
            len(related_rows),
        )
        names = join_names([r.canonical_name for r in related_rows], limit=8)
        separator = " " if headline.endswith(":") else ": "
        answer = (
            f"{headline.rstrip('.')}{separator}{names}. "
            "The catalogue may not list every recorded relationship."
        )

        actions = build_relation_actions(
            main, related_summaries, max_entities=self.settings.map_action_max_entities
        )
        return await self._finish(
            request,
            status="resolved",
            answer=answer,
            entities=[main, *related_summaries],
            actions=actions,
            related=related_out,
            source_ids=[subject.id, *[r.id for r in related_rows[:12]]],
        )

    async def _handle_admin_membership(
        self, request: ChatRequest, intent: ParsedIntent
    ) -> ChatResponse:
        outcome = await self._resolve(intent.subject_text)
        if outcome.ambiguous:
            return self._clarify(request, intent.subject_text, outcome.suggestions)
        if not outcome.rows:
            return self._not_found(request, intent.subject_text, outcome.suggestions)

        subject = outcome.rows[0]
        regions = await self.entities.get_regions(subject.id)
        states = [
            (code, name, membership)
            for code, name, region_type, membership in regions
            if region_type in ("state", "union_territory")
        ]
        main = row_to_summary(subject)

        if not states:
            return await self._finish(
                request,
                status="partial",
                answer=(
                    f"The catalogue does not record state-level coverage for "
                    f"{subject.canonical_name}."
                ),
                entities=[main],
                actions=build_focus_actions(
                    [main], max_entities=self.settings.map_action_max_entities
                ),
                source_ids=[subject.id],
                diagnostic_code="no_region_membership",
            )

        membership = states[0][2]
        verb = {
            RelationType.FLOWS_THROUGH.value: "flows through",
            RelationType.PASSES_THROUGH.value: "passes through",
            RelationType.LOCATED_IN.value: "lies in",
        }.get(membership, "is recorded in")
        names = [name for _code, name, _m in states]

        answer = (
            f"The {subject.canonical_name} {verb} {len(names)} "
            f"{'states/UTs' if len(names) != 1 else 'state/UT'}: {join_names(names, limit=10)}."
        )
        entities = [main]
        actions = build_focus_actions(
            [main], max_entities=self.settings.map_action_max_entities
        )
        return await self._finish(
            request,
            status="resolved",
            answer=answer,
            entities=entities,
            actions=actions,
            source_ids=[subject.id],
        )

    async def _handle_fact(
        self, request: ChatRequest, intent: ParsedIntent
    ) -> ChatResponse:
        outcome = await self._resolve(intent.subject_text)
        if outcome.ambiguous:
            return self._clarify(request, intent.subject_text, outcome.suggestions)
        if not outcome.rows:
            return self._not_found(request, intent.subject_text, outcome.suggestions)

        subject = outcome.rows[0]
        facts = await self.entities.get_facts(subject.id)
        wanted = [f for f in facts if f.fact_key in intent.fact_keys]
        main = row_to_summary(subject)

        if not wanted:
            answer = (
                f"The catalogue does not record that measurement for "
                f"{subject.canonical_name}. I have focused the map on it instead."
            )
            status = "partial"
        else:
            bits = []
            for fact in wanted:
                value = format_fact_value(fact)
                if value:
                    bits.append(
                        f"{fact.label.lower()} of {subject.canonical_name} is {value}"
                    )
            answer = "The recorded " + "; the ".join(bits) + "."
            status = "resolved"

        return await self._finish(
            request,
            status=status,
            answer=answer,
            entities=[main],
            actions=build_focus_actions(
                [main], max_entities=self.settings.map_action_max_entities
            ),
            source_ids=[subject.id],
            diagnostic_code=None if wanted else "fact_not_recorded",
        )

    async def _handle_concept(
        self, request: ChatRequest, intent: ParsedIntent
    ) -> ChatResponse:
        concept = find_concept(intent.subject_text or "", intent.secondary_text)
        if concept is None:
            return ChatResponse(
                request_id=request.request_id,
                conversation_id=request.conversation_id,
                status="not_found",
                answer=(
                    "I do not have a verified explanation for that concept yet. "
                    "Try asking about a specific feature, or about the difference "
                    "between two geography terms such as a gulf and a strait."
                ),
                map_actions=[],
                diagnostic_code="concept_not_available",
            )

        rows: list[EntityRow] = []
        for slug in concept.example_slugs:
            row = await self.entities.get_by_slug(slug)
            if row is not None:
                rows.append(row)

        summaries = rows_to_summaries(rows)
        answer = concept.explanation
        actions: list[MapAction] = []
        if summaries:
            answer += (
                " Verified examples in this atlas: "
                f"{join_names([r.canonical_name for r in rows], limit=4)}."
            )
            # A concept answer is text-first: highlight examples but do not
            # take over the camera unless they sit together sensibly.
            actions = build_collection_actions(
                summaries, max_entities=self.settings.map_action_max_entities
            )
            bounds = combined_bounds([s.camera for s in summaries if s.camera])
            if bounds is None:
                actions = [a for a in actions if a.type != "fit_entities"]

        return await self._finish(
            request,
            status="resolved",
            answer=answer,
            entities=summaries,
            actions=actions,
            source_ids=[r.id for r in rows[:8]],
        )

    async def _handle_compare(
        self, request: ChatRequest, intent: ParsedIntent
    ) -> ChatResponse:
        first = await self._resolve(intent.subject_text)
        second = await self._resolve(intent.secondary_text)

        if first.ambiguous:
            return self._clarify(request, intent.subject_text, first.suggestions)
        if second.ambiguous:
            return self._clarify(request, intent.secondary_text, second.suggestions)

        if not first.rows and not second.rows:
            concept = find_concept(intent.subject_text or "", intent.secondary_text)
            if concept is not None:
                return await self._handle_concept(request, intent)
            return self._not_found(
                request, intent.subject_text, first.suggestions + second.suggestions
            )
        if not first.rows:
            return self._not_found(request, intent.subject_text, first.suggestions)
        if not second.rows:
            return self._not_found(request, intent.secondary_text, second.suggestions)

        rows = [first.rows[0], second.rows[0]]
        summaries = rows_to_summaries(rows)
        facts_by_entity = await self.entities.get_facts_for_many(
            [r.id for r in rows], limit_per_entity=3
        )

        lines = []
        for row in rows:
            label = type_label(row.entity_type)
            where = f" in {join_names(row.region_names, limit=3)}" if row.region_names else ""
            detail = []
            for fact in facts_by_entity.get(row.id, []):
                value = format_fact_value(fact)
                if value:
                    detail.append(f"{fact.label.lower()} {value}")
            suffix = f" ({'; '.join(detail)})" if detail else ""
            lines.append(f"{row.canonical_name} is a {label}{where}{suffix}.")

        answer = " ".join(lines) + " Both are highlighted on the map for comparison."

        actions = build_collection_actions(
            summaries, max_entities=self.settings.map_action_max_entities
        )
        return await self._finish(
            request,
            status="resolved",
            answer=answer,
            entities=summaries,
            actions=actions,
            source_ids=[r.id for r in rows],
        )

    async def _handle_unknown(
        self, request: ChatRequest, intent: ParsedIntent
    ) -> ChatResponse:
        # `needs_ai=False` on an UNKNOWN intent means the parser positively
        # identified the question as outside V1 scope, so spending a model call
        # on it would be wasted (spec 11.4).
        if intent.needs_ai and self.ai_engine is not None and self.settings.ai_available:
            result = await self._try_ai(request, intent, None)
            if result is not None:
                return result
        return ChatResponse(
            request_id=request.request_id,
            conversation_id=request.conversation_id,
            status="out_of_scope",
            answer=(
                "I can help with current geography: locating features, listing them by "
                "category and region, and explaining how they relate. Try 'Show the "
                "Western Ghats', 'National parks in Madhya Pradesh' or 'Tributaries of "
                "the Godavari'."
            ),
            map_actions=[],  # an unrecognised question must not move the map
            diagnostic_code="intent_not_understood",
        )

    async def _try_ai(
        self,
        request: ChatRequest,
        intent: ParsedIntent,
        deterministic: ChatResponse | None,
    ) -> ChatResponse | None:
        """Hand off to the AI path. Returns None if it cannot help.

        Wired in Step G; failures here are swallowed so the deterministic
        result always survives (spec 1.3 principle 6).
        """
        engine = self.ai_engine
        if engine is None:
            return None
        try:
            return await engine.answer(  # type: ignore[attr-defined]
                request=request,
                intent=intent,
                chat_service=self,
                deterministic=deterministic,
            )
        except Exception:  # noqa: BLE001 - never let the AI path break chat
            logger.warning("ai_path_failed", exc_info=True, extra={"stage": "ai_engine"})
            return None
