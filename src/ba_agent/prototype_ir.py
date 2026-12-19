"""Prototype IR schemas, wire-to-internal converters, strict JSON Schema export, lint, coverage, and flow conversion."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from collections import defaultdict, deque
from collections.abc import Iterable, Sequence
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator

from .graphviz_swimlane import (
    MAX_PROCESS_NATURAL_WIDTH_PT,
    MAX_PROCESS_NODES,
    enforce_process_width_budget,
    measure_process_width,
)
from .process_ir import Edge, FidelityLedgerEntry, Lane, Node, ProcessDiagram

logger = logging.getLogger(__name__)

ID_PATTERN = r"^[a-z][a-z0-9_]{0,39}$"
PROTOTYPE_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,63}$"

ID = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
PrototypeID = Annotated[str, StringConstraints(pattern=PROTOTYPE_ID_PATTERN)]
# Human-visible strings use plain `str` so strict JSON Schema never truncates silently;
# length budgets are enforced deterministically by lint instead.
Text = str
EdgeLabel = str

MAX_LABEL_LEN = 120
MAX_BODY_TEXT_LEN = 400
MAX_EDGE_LABEL_LEN = 40

_BODY_TEXT_PROPS: frozenset[tuple[str, str]] = frozenset(
    {
        ("note", "text"),
        ("text", "text"),
        ("alert", "message"),
        ("card", "body"),
        ("modal", "body"),
        ("empty_state", "message"),
        ("field", "hint"),
        ("list", "items"),
        ("timeline", "events"),
    }
)
_NON_TEXT_PROPS: frozenset[str] = frozenset({"dataset", "kind", "variant", "level", "chart_kind"})

EXPECTED_SCRIPTS_BY_LANGUAGE: dict[str, tuple[str, ...]] = {
    "en": ("LATIN",),
    "es": ("LATIN",),
    "fr": ("LATIN",),
    "de": ("LATIN",),
    "pt": ("LATIN",),
    "it": ("LATIN",),
    "nl": ("LATIN",),
    "ca": ("LATIN",),
    "gl": ("LATIN",),
    "eu": ("LATIN",),
    "sv": ("LATIN",),
    "no": ("LATIN",),
    "da": ("LATIN",),
    "fi": ("LATIN",),
    "pl": ("LATIN",),
    "cs": ("LATIN",),
    "ro": ("LATIN",),
    "zh": ("LATIN", "CJK"),
    "ja": ("LATIN", "CJK", "HIRAGANA", "KATAKANA"),
    "ko": ("LATIN", "HANGUL"),
    "ru": ("LATIN", "CYRILLIC"),
    "uk": ("LATIN", "CYRILLIC"),
    "ar": ("LATIN", "ARABIC"),
    "he": ("LATIN", "HEBREW"),
    "el": ("LATIN", "GREEK"),
}

Archetype = Literal["list", "detail", "form", "dashboard", "wizard", "auth", "blank"]
SlotName = Literal["header", "filters", "main", "side", "actions"]
StateName = Literal["default", "empty", "loading", "error"]
ElementType = Literal[
    "heading",
    "text",
    "note",
    "button",
    "link",
    "badge",
    "alert",
    "image_placeholder",
    "card",
    "table",
    "list",
    "form",
    "field",
    "tabs",
    "modal",
    "stats",
    "steps",
    "filter_bar",
    "pagination",
    "empty_state",
    "chart",
    "timeline",
]
ActionKind = Literal["goto", "open_modal", "close_modal", "show_state", "toggle", "set_value", "toast"]
EventTrigger = Literal["click", "submit", "change"]
SkinName = Literal["wireframe", "plain"]
PrototypeSourceKind = Literal["spec", "idea_brief"]
RowDisposition = Literal["ui", "noted", "non-ui"]
FieldKind = Literal["text", "textarea", "select", "checkbox", "radio", "toggle", "date", "file", "validator"]

ARCHETYPE_SLOTS: dict[Archetype, tuple[SlotName, ...]] = {
    "list": ("header", "filters", "main", "actions"),
    "detail": ("header", "main", "side", "actions"),
    "form": ("header", "main", "actions"),
    "dashboard": ("header", "main", "side", "actions"),
    "wizard": ("header", "main", "actions"),
    "auth": ("header", "main", "actions"),
    "blank": ("header", "main", "actions"),
}

VALID_REF_PREFIXES = ("FR-", "US-", "INT-", "NFR-", "DAT-", "KPI-")
COVERAGE_REF_PREFIXES = ("FR-", "US-", "KPI-")
SUPPORTING_REF_PREFIXES = ("INT-", "NFR-", "DAT-")
PROSE_CONTEXT_PREFIXES = ("UC-",)
# Defined locally (mirrors idea_brief.CID_PATTERN) to avoid a circular import:
# idea_brief.py imports strict_json_schema from prototype_ir.py.
BRIEF_CLAIM_ID_RE = re.compile(r"^c[0-9]{1,3}$")
BRIEF_UI_RELEVANT_KINDS: frozenset[str] = frozenset({"problem", "actors", "desired_outcome", "scope_in"})


def is_coverage_ref(rid: str, source_kind: PrototypeSourceKind = "spec") -> bool:
    """Return True when *rid* is a primary coverage identifier for *source_kind*."""
    cleaned = rid.strip()
    if not cleaned:
        return False
    if source_kind == "idea_brief":
        return bool(BRIEF_CLAIM_ID_RE.match(cleaned))
    return cleaned.startswith(COVERAGE_REF_PREFIXES)


DEFAULT_MAX_SCREENS = 12
MAX_ELEMENTS_PER_SCREEN = 40
MAX_NESTING_DEPTH = 4
MAX_TABLE_COLUMNS = 8
MAX_DATASET_ROWS = 10
MAX_IR_BYTES_WARN = 131_072
MAX_IR_BYTES_FAIL = 262_144

_HTML_TAG_RE = re.compile(
    r"<\s*/?\s*(?:script|iframe|object|embed|style|link|img|svg|a|div|span|form|input|textarea|select|button|br|p|h[1-6]|table|tr|td|th)\b[^>]*>",
    re.I,
)
_URL_SCHEME_RE = re.compile(r"(?:https?://|javascript:|vbscript:|data:text/html)", re.I)
_EVENT_ATTR_RE = re.compile(
    r"\bon(?:click|dblclick|load|error|mouseover|mouseenter|focus|blur|submit|change|input)\s*=", re.I
)
_EMAIL_RE = re.compile(r"[\w.+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
_LONG_DIGITS_RE = re.compile(r"(?<!\d)\d{9,}(?!\d)")


# --------------------------------------------------------------------------- Per-type Props Models


class _StrictPropsModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HeadingProps(_StrictPropsModel):
    text: Text
    subtitle: Text | None = None
    level: Literal[1, 2, 3] = 2


class TextProps(_StrictPropsModel):
    text: Text
    muted: bool = False


class NoteProps(_StrictPropsModel):
    text: Text


class ButtonProps(_StrictPropsModel):
    label: Text
    variant: Literal["default", "primary", "secondary", "neutral", "outline", "ghost", "error"] = "neutral"


class LinkProps(_StrictPropsModel):
    label: Text


class BadgeProps(_StrictPropsModel):
    label: Text
    variant: Literal["neutral", "primary", "info", "success", "warning", "error", "outline"] = "neutral"


class AlertProps(_StrictPropsModel):
    title: Text
    message: Text
    level: Literal["info", "success", "warning", "error"] = "info"


class ImagePlaceholderProps(_StrictPropsModel):
    label: Text = "Image Placeholder"
    height: int = Field(default=120, ge=40, le=400)


class CardProps(_StrictPropsModel):
    title: Text
    body: Text = ""


class TableProps(_StrictPropsModel):
    dataset: ID
    caption: Text = ""


class ListProps(_StrictPropsModel):
    title: Text = ""
    items: list[Text] = Field(default_factory=list, max_length=20)


class FormProps(_StrictPropsModel):
    title: Text = "Form"


class FieldProps(_StrictPropsModel):
    kind: FieldKind = "text"
    label: Text
    placeholder: Text = ""
    hint: Text = ""
    options: list[Text] = Field(default_factory=list, max_length=12)
    required: bool = False
    checked: bool = False


class TabsProps(_StrictPropsModel):
    tabs: list[Text] = Field(min_length=1, max_length=8)
    active: Text = ""


class ModalProps(_StrictPropsModel):
    title: Text
    body: Text = ""


class StatsProps(_StrictPropsModel):
    items: list[Text] = Field(min_length=1, max_length=6)


class StepsProps(_StrictPropsModel):
    steps: list[Text] = Field(min_length=1, max_length=8)
    current: int = Field(default=0, ge=0)


class FilterBarProps(_StrictPropsModel):
    placeholder: Text = "Filter..."
    options: list[Text] = Field(default_factory=list, max_length=8)


class PaginationProps(_StrictPropsModel):
    current: int = Field(default=1, ge=1)
    total: int = Field(default=1, ge=1)


class EmptyStateProps(_StrictPropsModel):
    title: Text = "No items"
    message: Text = ""


class ChartProps(_StrictPropsModel):
    title: Text
    dataset: ID
    chart_kind: Literal["bar"] = "bar"


class TimelineProps(_StrictPropsModel):
    events: list[Text] = Field(min_length=1, max_length=12)


PROPS_MODELS: dict[ElementType, type[BaseModel]] = {
    "heading": HeadingProps,
    "text": TextProps,
    "note": NoteProps,
    "button": ButtonProps,
    "link": LinkProps,
    "badge": BadgeProps,
    "alert": AlertProps,
    "image_placeholder": ImagePlaceholderProps,
    "card": CardProps,
    "table": TableProps,
    "list": ListProps,
    "form": FormProps,
    "field": FieldProps,
    "tabs": TabsProps,
    "modal": ModalProps,
    "stats": StatsProps,
    "steps": StepsProps,
    "filter_bar": FilterBarProps,
    "pagination": PaginationProps,
    "empty_state": EmptyStateProps,
    "chart": ChartProps,
    "timeline": TimelineProps,
}


# --------------------------------------------------------------------------- Internal IR Models


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: ActionKind
    target: ID | None = None
    text: Text | None = None


class Element(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: ElementType
    props: dict[str, str | int | float | bool | list[str]] = Field(default_factory=dict)
    children: list[ID] = Field(default_factory=list)
    on: dict[EventTrigger, Action] = Field(default_factory=dict)
    req_refs: list[str] = Field(default_factory=list)


def _default_states() -> list[StateName]:
    return ["default"]


class Screen(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: ID
    title: Text
    actor: ID
    archetype: Archetype
    slots: dict[str, list[ID]]
    elements: dict[ID, Element]
    states: list[StateName] = Field(default_factory=_default_states, min_length=1, max_length=4)
    req_refs: list[str] = Field(default_factory=list)
    state_waiver: Text | None = None

    @field_validator("states", mode="after")
    @classmethod
    def _dedupe_states(cls, value: list[StateName]) -> list[StateName]:
        return list(dict.fromkeys(value))


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    columns: list[Text]
    rows: list[list[Text]] = Field(default_factory=list, max_length=MAX_DATASET_ROWS)


class FlowEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    src: ID
    dst: ID
    label: EdgeLabel = ""


class RowClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    req_id: Text
    disposition: RowDisposition
    reason: Text
    forced_noted: bool = False


class ScreenPlanItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: ID
    title: Text
    actor: ID
    archetype: Archetype
    purpose: Text
    req_refs: list[str] = Field(default_factory=list)


class ScreenPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Text
    actors: list[ID]
    start_screen: ID
    screens: list[ScreenPlanItem]
    flows: list[FlowEdge] = Field(default_factory=list)
    row_classifications: list[RowClassification] = Field(default_factory=list)


class Prototype(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prototype_id: PrototypeID = "prototype-01"
    title: Text
    source_kind: PrototypeSourceKind = "spec"
    skin: SkinName = "wireframe"
    actors: list[ID]
    start_screen: ID
    screens: list[Screen]
    flows: list[FlowEdge] = Field(default_factory=list)
    datasets: dict[ID, Dataset] = Field(default_factory=dict)
    row_classifications: list[RowClassification] = Field(default_factory=list)


# --------------------------------------------------------------------------- Model-Facing Wire Schemas (lists with id)


class _StrictWireModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RowClassificationWire(_StrictWireModel):
    req_id: Text
    disposition: RowDisposition
    reason: Text


class EventActionWire(_StrictWireModel):
    event: EventTrigger
    kind: ActionKind
    target: ID | None = None
    text: Text | None = None


class SlotBindingWire(_StrictWireModel):
    slot: SlotName
    element_ids: list[ID] = Field(default_factory=list)


class DatasetWire(_StrictWireModel):
    id: ID
    columns: list[Text]
    rows: list[list[Text]] = Field(default_factory=list, max_length=MAX_DATASET_ROWS)


class _BaseElementWire(_StrictWireModel):
    id: ID
    children: list[ID] = Field(default_factory=list)
    on: list[EventActionWire] = Field(default_factory=list)
    req_refs: list[str] = Field(default_factory=list)


class HeadingElementWire(_BaseElementWire):
    type: Literal["heading"] = "heading"
    props: HeadingProps


class TextElementWire(_BaseElementWire):
    type: Literal["text"] = "text"
    props: TextProps


class NoteElementWire(_BaseElementWire):
    type: Literal["note"] = "note"
    props: NoteProps


class ButtonElementWire(_BaseElementWire):
    type: Literal["button"] = "button"
    props: ButtonProps


class LinkElementWire(_BaseElementWire):
    type: Literal["link"] = "link"
    props: LinkProps


class BadgeElementWire(_BaseElementWire):
    type: Literal["badge"] = "badge"
    props: BadgeProps


class AlertElementWire(_BaseElementWire):
    type: Literal["alert"] = "alert"
    props: AlertProps


class ImagePlaceholderElementWire(_BaseElementWire):
    type: Literal["image_placeholder"] = "image_placeholder"
    props: ImagePlaceholderProps


class CardElementWire(_BaseElementWire):
    type: Literal["card"] = "card"
    props: CardProps


class TableElementWire(_BaseElementWire):
    type: Literal["table"] = "table"
    props: TableProps


class ListElementWire(_BaseElementWire):
    type: Literal["list"] = "list"
    props: ListProps


class FormElementWire(_BaseElementWire):
    type: Literal["form"] = "form"
    props: FormProps


class FieldElementWire(_BaseElementWire):
    type: Literal["field"] = "field"
    props: FieldProps


class TabsElementWire(_BaseElementWire):
    type: Literal["tabs"] = "tabs"
    props: TabsProps


class ModalElementWire(_BaseElementWire):
    type: Literal["modal"] = "modal"
    props: ModalProps


class StatsElementWire(_BaseElementWire):
    type: Literal["stats"] = "stats"
    props: StatsProps


class StepsElementWire(_BaseElementWire):
    type: Literal["steps"] = "steps"
    props: StepsProps


class FilterBarElementWire(_BaseElementWire):
    type: Literal["filter_bar"] = "filter_bar"
    props: FilterBarProps


class PaginationElementWire(_BaseElementWire):
    type: Literal["pagination"] = "pagination"
    props: PaginationProps


class EmptyStateElementWire(_BaseElementWire):
    type: Literal["empty_state"] = "empty_state"
    props: EmptyStateProps


class ChartElementWire(_BaseElementWire):
    type: Literal["chart"] = "chart"
    props: ChartProps


class TimelineElementWire(_BaseElementWire):
    type: Literal["timeline"] = "timeline"
    props: TimelineProps


ElementWire = Annotated[
    HeadingElementWire
    | TextElementWire
    | NoteElementWire
    | ButtonElementWire
    | LinkElementWire
    | BadgeElementWire
    | AlertElementWire
    | ImagePlaceholderElementWire
    | CardElementWire
    | TableElementWire
    | ListElementWire
    | FormElementWire
    | FieldElementWire
    | TabsElementWire
    | ModalElementWire
    | StatsElementWire
    | StepsElementWire
    | FilterBarElementWire
    | PaginationElementWire
    | EmptyStateElementWire
    | ChartElementWire
    | TimelineElementWire,
    Field(discriminator="type"),
]

_WIRE_CLASS_BY_TYPE: dict[ElementType, type[_BaseElementWire]] = {
    "heading": HeadingElementWire,
    "text": TextElementWire,
    "note": NoteElementWire,
    "button": ButtonElementWire,
    "link": LinkElementWire,
    "badge": BadgeElementWire,
    "alert": AlertElementWire,
    "image_placeholder": ImagePlaceholderElementWire,
    "card": CardElementWire,
    "table": TableElementWire,
    "list": ListElementWire,
    "form": FormElementWire,
    "field": FieldElementWire,
    "tabs": TabsElementWire,
    "modal": ModalElementWire,
    "stats": StatsElementWire,
    "steps": StepsElementWire,
    "filter_bar": FilterBarElementWire,
    "pagination": PaginationElementWire,
    "empty_state": EmptyStateElementWire,
    "chart": ChartElementWire,
    "timeline": TimelineElementWire,
}


class ScreenWire(_StrictWireModel):
    id: ID
    title: Text
    actor: ID
    archetype: Archetype
    elements: list[ElementWire]
    slots: list[SlotBindingWire]
    states: list[StateName] = Field(
        default_factory=_default_states,
        min_length=1,
        max_length=4,
        json_schema_extra={"uniqueItems": True},
    )
    req_refs: list[str] = Field(default_factory=list)
    state_waiver: Text | None = None

    @field_validator("states", mode="after")
    @classmethod
    def _dedupe_states(cls, value: list[StateName]) -> list[StateName]:
        return list(dict.fromkeys(value))


class Stage2ScreenOutput(_StrictWireModel):
    """Schema-constrained model output contract for Stage 2 per-screen authoring."""

    screen: ScreenWire
    datasets: list[DatasetWire] = Field(default_factory=list)


class ScreenPlanWire(_StrictWireModel):
    """Schema-constrained model output contract for Stage 1 planning."""

    title: Text
    actors: list[ID]
    start_screen: ID
    screens: list[ScreenPlanItem]
    flows: list[FlowEdge] = Field(default_factory=list)
    row_classifications: list[RowClassificationWire] = Field(default_factory=list)


class RowClassificationBatchWire(_StrictWireModel):
    """Schema-constrained batch output for classifying a slice of FR/US/KPI rows."""

    row_classifications: list[RowClassificationWire]


class ScreenPlanOutlineWire(_StrictWireModel):
    """Schema-constrained Stage 1 screen/flow outline used when classifications are batched."""

    title: Text
    actors: list[ID]
    start_screen: ID
    screens: list[ScreenPlanItem]
    flows: list[FlowEdge] = Field(default_factory=list)


class PrototypeWire(_StrictWireModel):
    prototype_id: PrototypeID = "prototype-01"
    title: Text
    source_kind: PrototypeSourceKind = "spec"
    skin: SkinName = "wireframe"
    actors: list[ID]
    start_screen: ID
    screens: list[ScreenWire]
    flows: list[FlowEdge] = Field(default_factory=list)
    datasets: list[DatasetWire] = Field(default_factory=list)
    row_classifications: list[RowClassificationWire] = Field(default_factory=list)


def wire_to_screen(wire: ScreenWire) -> Screen:
    """Convert list-with-id ``ScreenWire`` into internal map-keyed ``Screen``."""
    slots_map: dict[str, list[str]] = {}
    for binding in wire.slots:
        if binding.slot in slots_map:
            raise ValueError(f"screen '{wire.id}' declares duplicate slot '{binding.slot}'")
        slots_map[binding.slot] = list(binding.element_ids)

    elements_map: dict[str, Element] = {}
    for el in wire.elements:
        if el.id in elements_map:
            raise ValueError(f"screen '{wire.id}' declares duplicate element id '{el.id}'")
        on_map: dict[EventTrigger, Action] = {}
        for ev in el.on:
            if ev.event in on_map:
                logger.warning(
                    "screen '%s' element '%s' declares duplicate event handler '%s'; dropping later duplicate",
                    wire.id,
                    el.id,
                    ev.event,
                )
                continue
            on_map[ev.event] = Action(kind=ev.kind, target=ev.target, text=ev.text)
        elements_map[el.id] = Element(
            type=el.type,
            props=el.props.model_dump(mode="python", exclude_none=True),
            children=list(el.children),
            on=on_map,
            req_refs=list(el.req_refs),
        )

    return Screen(
        id=wire.id,
        title=wire.title,
        actor=wire.actor,
        archetype=wire.archetype,
        slots=slots_map,
        elements=elements_map,
        states=list(wire.states),
        req_refs=list(wire.req_refs),
        state_waiver=wire.state_waiver,
    )


def wire_to_prototype(wire: PrototypeWire) -> Prototype:
    """Convert list-with-id ``PrototypeWire`` into internal ``Prototype``."""
    datasets_map: dict[str, Dataset] = {}
    for ds in wire.datasets:
        if ds.id in datasets_map:
            raise ValueError(f"duplicate dataset id '{ds.id}'")
        datasets_map[ds.id] = Dataset(columns=list(ds.columns), rows=[list(r) for r in ds.rows])

    screens = [wire_to_screen(sw) for sw in wire.screens]
    return Prototype(
        prototype_id=wire.prototype_id,
        title=wire.title,
        source_kind=wire.source_kind,
        skin=wire.skin,
        actors=list(wire.actors),
        start_screen=wire.start_screen,
        screens=screens,
        flows=[f.model_copy(deep=True) for f in wire.flows],
        datasets=datasets_map,
        row_classifications=[
            RowClassification(req_id=rc.req_id, disposition=rc.disposition, reason=rc.reason)
            for rc in wire.row_classifications
        ],
    )


def screen_to_wire(screen: Screen) -> ScreenWire:
    """Convert internal ``Screen`` into list-with-id ``ScreenWire``."""
    slots_wire = [
        SlotBindingWire.model_validate({"slot": slot, "element_ids": list(eids)}) for slot, eids in screen.slots.items()
    ]
    elements_wire: list[Any] = []
    for eid, el in screen.elements.items():
        props_cls = PROPS_MODELS[el.type]
        wire_cls = _WIRE_CLASS_BY_TYPE[el.type]
        on_wire = [
            EventActionWire(event=ev, kind=act.kind, target=act.target, text=act.text) for ev, act in el.on.items()
        ]
        elements_wire.append(
            wire_cls.model_validate(
                {
                    "id": eid,
                    "type": el.type,
                    "props": props_cls.model_validate(el.props),
                    "children": list(el.children),
                    "on": on_wire,
                    "req_refs": list(el.req_refs),
                }
            )
        )
    return ScreenWire(
        id=screen.id,
        title=screen.title,
        actor=screen.actor,
        archetype=screen.archetype,
        slots=slots_wire,
        elements=elements_wire,
        states=list(screen.states),
        req_refs=list(screen.req_refs),
        state_waiver=screen.state_waiver,
    )


def prototype_to_wire(proto: Prototype) -> PrototypeWire:
    """Convert internal ``Prototype`` into list-with-id ``PrototypeWire``."""
    return PrototypeWire(
        prototype_id=proto.prototype_id,
        title=proto.title,
        source_kind=proto.source_kind,
        skin=proto.skin,
        actors=list(proto.actors),
        start_screen=proto.start_screen,
        screens=[screen_to_wire(scr) for scr in proto.screens],
        flows=[f.model_copy(deep=True) for f in proto.flows],
        datasets=[
            DatasetWire(id=did, columns=list(ds.columns), rows=[list(r) for r in ds.rows])
            for did, ds in proto.datasets.items()
        ],
        row_classifications=[
            RowClassificationWire(req_id=rc.req_id, disposition=rc.disposition, reason=rc.reason)
            for rc in proto.row_classifications
        ],
    )


def _normalise_strict_node(node: Any) -> Any:
    if isinstance(node, list):
        return [_normalise_strict_node(item) for item in node]
    if not isinstance(node, dict):
        return node

    out: dict[str, Any] = {}
    for k, v in node.items():
        if k in ("discriminator", "default", "title"):
            continue
        if k == "oneOf":
            out["anyOf"] = _normalise_strict_node(v)
        elif k == "properties" and isinstance(v, dict):
            # Preserve every property name verbatim (e.g. a field literally named "title").
            out["properties"] = {prop_name: _normalise_strict_node(prop_schema) for prop_name, prop_schema in v.items()}
        elif k == "$defs" and isinstance(v, dict):
            out["$defs"] = {def_name: _normalise_strict_node(def_schema) for def_name, def_schema in v.items()}
        else:
            out[k] = _normalise_strict_node(v)

    if "$ref" in out:
        # OpenAI / strict validators reject sibling keywords alongside $ref.
        return {"$ref": out["$ref"]}

    if out.get("type") == "object" or "properties" in out:
        props = out.get("properties")
        if isinstance(props, dict):
            out["required"] = list(props.keys())
        out["additionalProperties"] = False
    return out


def strict_json_schema(model_cls: type[BaseModel]) -> dict[str, Any]:
    """Export an OpenAI/llama.cpp ``strict: true`` compatible JSON Schema for *model_cls*."""
    raw = model_cls.model_json_schema()
    normalised = _normalise_strict_node(raw)
    assert isinstance(normalised, dict)
    return normalised


# --------------------------------------------------------------------------- Canonical JSON & Hashing


def canonical_prototype_json(proto: Prototype) -> str:
    """Deterministic canonical JSON for stable SHA-256 hashing.

    Omits ``source_kind`` when ``"spec"`` so pre-existing specification IR digests stay unchanged.
    """
    payload = proto.model_dump(mode="json")
    if proto.source_kind == "spec":
        payload.pop("source_kind", None)
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def prototype_ir_sha256(proto: Prototype) -> str:
    """SHA-256 hex digest of ``canonical_prototype_json(proto)``."""
    return hashlib.sha256(canonical_prototype_json(proto).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- Screen Flow Conversion


def _coerce_plan_items_and_flows(
    source: ScreenPlan | Prototype,
) -> tuple[str, list[str], str, list[tuple[str, str, str, str | None]], list[FlowEdge]]:
    if isinstance(source, ScreenPlan):
        items = [(s.id, s.title, s.actor, s.req_refs[0] if s.req_refs else None) for s in source.screens]
        flows = list(source.flows)
        return source.title, list(source.actors), source.start_screen, items, flows

    items = [(s.id, s.title, s.actor, s.req_refs[0] if s.req_refs else None) for s in source.screens]
    if source.flows:
        flows = list(source.flows)
    else:
        seen: set[tuple[str, str, str]] = set()
        flows = []
        for s in source.screens:
            for el in s.elements.values():
                for act in el.on.values():
                    if act.kind == "goto" and act.target:
                        lbl = str(el.props.get("label") or "")[:40]
                        key = (s.id, act.target, lbl)
                        if key not in seen:
                            seen.add(key)
                            flows.append(FlowEdge(src=s.id, dst=act.target, label=lbl))
    return source.title, list(source.actors), source.start_screen, items, flows


def _pick_unique_flow_id(base: str, used: set[str]) -> str:
    candidate = base[:40]
    idx = 1
    while candidate in used:
        suffix = f"_{idx}"
        candidate = f"{base[: 40 - len(suffix)]}{suffix}"
        idx += 1
    used.add(candidate)
    return candidate


def plan_to_flow_ir(
    source: ScreenPlan | Prototype,
    *,
    enforce_budget: bool = True,
    max_nodes: int = MAX_PROCESS_NODES,
    max_width_pt: float = MAX_PROCESS_NATURAL_WIDTH_PT,
) -> tuple[ProcessDiagram, list[FidelityLedgerEntry]]:
    """Convert *source* (``ScreenPlan`` or ``Prototype``) into a swimlane ``ProcessDiagram``."""
    title, actors, start_screen, items, flows = _coerce_plan_items_and_flows(source)
    used_actors = {actor for _, _, actor, _ in items}
    actor_order = [a for a in dict.fromkeys([*actors, *(actor for _, _, actor, _ in items)]) if a in used_actors]
    if not actor_order:
        actor_order = list(dict.fromkeys(actors))[:1] or ["system"]
    lanes = [Lane(id=a, name=a.replace("_", " ").title()[:40] or "Actor") for a in actor_order]
    screen_ids = {sid for sid, _, _, _ in items}
    used_ids = set(screen_ids)

    start_actor = next(
        (actor for sid, _, actor, _ in items if sid == start_screen), actor_order[0] if actor_order else "system"
    )
    start_id = _pick_unique_flow_id("flow_start", used_ids)
    end_id = _pick_unique_flow_id("flow_end", used_ids)

    nodes: list[Node] = [Node(id=start_id, kind="start", label="Start", lane=start_actor)]
    for sid, stitle, actor, step_ref in items:
        nodes.append(Node(id=sid, kind="task", label=(stitle or sid)[:80], lane=actor, step_ref=step_ref))

    edges: list[Edge] = []
    if start_screen in screen_ids:
        edges.append(Edge(src=start_id, dst=start_screen, label="", conditional=False))
    elif items:
        edges.append(Edge(src=start_id, dst=items[0][0], label="", conditional=False))

    valid_flows = [f for f in flows if f.src in screen_ids and f.dst in screen_ids]
    out_targets: dict[str, list[str]] = defaultdict(list)
    for f in valid_flows:
        out_targets[f.src].append(f.dst)
        edges.append(Edge(src=f.src, dst=f.dst, label=f.label[:40], conditional=False))

    # Determine terminal screens cleanly: screens with no outgoing flow, or whose only outgoing
    # flow returns to start_screen; fallback to last screen when all edges cycle onward.
    terminals = [sid for sid, _, _, _ in items if not out_targets[sid]]
    if not terminals:
        terminals = [sid for sid, _, _, _ in items if all(dst == start_screen for dst in out_targets[sid])]
    if not terminals and items:
        terminals = [items[-1][0]]

    end_actor = (
        next((actor for sid, _, actor, _ in items if sid == terminals[-1]), start_actor) if terminals else start_actor
    )
    nodes.append(Node(id=end_id, kind="end", label="Done", lane=end_actor))
    for tid in terminals:
        edges.append(Edge(src=tid, dst=end_id, label="", conditional=False))

    proc = ProcessDiagram(
        title=f"{title} Screen Flow"[:120],
        lanes=lanes,
        nodes=nodes,
        edges=edges,
    )
    if enforce_budget:
        proc, ledger = enforce_process_width_budget(
            proc,
            max_nodes=max_nodes,
            max_width_pt=max_width_pt,
            summary_label_fmt="+{count} more screens",
            merged_suffix="",
        )
        kept_screens = {n.id for n in proc.nodes} & screen_ids
        collapsed_screens = [sid for sid, _, _, _ in items if sid not in kept_screens]
        if collapsed_screens:
            more_label = "+1 more screen" if len(collapsed_screens) == 1 else f"+{len(collapsed_screens)} more screens"
            updated_nodes = [
                n.model_copy(update={"label": more_label}) if n.id.startswith("collapsed_steps") else n
                for n in proc.nodes
            ]
            if any(n.id.startswith("collapsed_steps") for n in updated_nodes):
                proc = proc.model_copy(update={"nodes": updated_nodes})
            normalised_ledger: list[FidelityLedgerEntry] = []
            recorded_collapse = False
            for entry in ledger:
                if entry.kind == "collapse":
                    if not recorded_collapse:
                        normalised_ledger.append(entry.model_copy(update={"ids": list(collapsed_screens)}))
                        recorded_collapse = True
                else:
                    normalised_ledger.append(entry)
            if not recorded_collapse:
                normalised_ledger.append(
                    FidelityLedgerEntry(
                        kind="collapse",
                        ids=list(collapsed_screens),
                        reason=f"{len(collapsed_screens)} screen(s) omitted to stay within flow budget",
                    )
                )
            ledger = normalised_ledger
        return proc, ledger
    return proc, []


# --------------------------------------------------------------------------- Lint Helpers & Public Linters


class LintFinding(BaseModel):
    code: str
    path: str
    message: str
    severity: Literal["error", "warning"]


class PrototypeLintReport(BaseModel):
    ok: bool
    errors: list[LintFinding] = Field(default_factory=list)
    warnings: list[LintFinding] = Field(default_factory=list)


def _walk_strings(value: Any, prefix: str) -> Iterable[tuple[str, str]]:
    if isinstance(value, str):
        yield prefix, value
    elif isinstance(value, list | tuple):
        for idx, item in enumerate(value):
            yield from _walk_strings(item, f"{prefix}[{idx}]")
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _walk_strings(v, f"{prefix}.{k}")
    elif isinstance(value, BaseModel):
        for k in type(value).model_fields:
            yield from _walk_strings(getattr(value, k), f"{prefix}.{k}")


def _check_string_safety_and_privacy(
    obj: Any,
    root_path: str,
    errors: list[LintFinding],
    warnings: list[LintFinding],
    *,
    sensitive_tokens: Sequence[str] = (),
) -> None:
    lowered_tokens = [tok.strip().lower() for tok in sensitive_tokens if len(tok.strip()) >= 4]
    for path, text in _walk_strings(obj, root_path):
        if _HTML_TAG_RE.search(text):
            errors.append(
                LintFinding(
                    code="forbidden_active_content",
                    path=path,
                    message=f"HTML markup is not permitted in prototype IR string: {text[:60]!r}",
                    severity="error",
                )
            )
        if _URL_SCHEME_RE.search(text) or _EVENT_ATTR_RE.search(text):
            errors.append(
                LintFinding(
                    code="forbidden_url_or_script",
                    path=path,
                    message=f"External URL or script scheme is not permitted in prototype IR string: {text[:60]!r}",
                    severity="error",
                )
            )
        for m in _EMAIL_RE.finditer(text):
            domain = m.group(1).lower()
            if domain not in ("example.com", "example.org", "example.net") and not domain.endswith(".example"):
                warnings.append(
                    LintFinding(
                        code="privacy_non_example_email",
                        path=path,
                        message=f"Email domain '{domain}' should use reserved example.* domains in synthetic mock data",
                        severity="warning",
                    )
                )
        if _LONG_DIGITS_RE.search(text):
            warnings.append(
                LintFinding(
                    code="privacy_long_digit_run",
                    path=path,
                    message="Mock text contains 9+ consecutive digits; avoid real phone/account/ID numbers",
                    severity="warning",
                )
            )
        low_text = text.lower()
        for tok in lowered_tokens:
            if tok in low_text:
                warnings.append(
                    LintFinding(
                        code="privacy_sensitive_token",
                        path=path,
                        message=f"Mock text appears to copy sensitive stakeholder token '{tok}'",
                        severity="warning",
                    )
                )


def _check_req_refs(
    refs: Sequence[str],
    path: str,
    known_spec_ids: set[str] | None,
    errors: list[LintFinding],
    warnings: list[LintFinding],
    *,
    source_kind: PrototypeSourceKind = "spec",
) -> None:
    for ref in refs:
        cleaned = ref.strip()
        if not cleaned:
            continue
        if source_kind == "idea_brief":
            if not BRIEF_CLAIM_ID_RE.match(cleaned) and (known_spec_ids is None or cleaned not in known_spec_ids):
                warnings.append(
                    LintFinding(
                        code="non_standard_req_ref",
                        path=path,
                        message=f"req_ref '{cleaned}' does not match brief claim ID pattern '^c[0-9]{{1,3}}$'",
                        severity="warning",
                    )
                )
        elif not cleaned.startswith(VALID_REF_PREFIXES):
            warnings.append(
                LintFinding(
                    code="non_standard_req_ref",
                    path=path,
                    message=f"req_ref '{cleaned}' does not start with {VALID_REF_PREFIXES}",
                    severity="warning",
                )
            )
        if known_spec_ids is not None and cleaned not in known_spec_ids:
            errors.append(
                LintFinding(
                    code="dangling_req_ref",
                    path=path,
                    message=f"req_ref '{cleaned}' does not exist in known {'brief claims' if source_kind == 'idea_brief' else 'specification rows'}",
                    severity="error",
                )
            )


def _coerce_spec_ids(
    spec_rows_or_ids: Iterable[str] | Sequence[dict[str, Any]] | None,
    *,
    source_kind: PrototypeSourceKind = "spec",
) -> tuple[set[str] | None, set[str]]:
    if spec_rows_or_ids is None:
        return None, set()
    all_ids: set[str] = set()
    ui_relevant_ids: set[str] = set()
    for item in spec_rows_or_ids:
        rid = str(item.get("id") if isinstance(item, dict) else item).strip()
        if not rid:
            continue
        all_ids.add(rid)
        if is_coverage_ref(rid, source_kind):
            ui_relevant_ids.add(rid)
    return all_ids, ui_relevant_ids


def _has_confirmed_ui_brief_claim(
    known_spec_rows: Iterable[str] | Sequence[dict[str, Any]] | None,
    unconfirmed_ids: Iterable[str],
) -> bool:
    if known_spec_rows is None:
        return False
    unconfirmed_set = {cid.strip() for cid in unconfirmed_ids if cid.strip()}
    for item in known_spec_rows:
        if not isinstance(item, dict):
            continue
        rid = str(item.get("id") or "").strip()
        kind = str(item.get("kind") or "").strip()
        if rid and kind in BRIEF_UI_RELEVANT_KINDS and rid not in unconfirmed_set:
            return True
    return False


def _find_unexpected_script_chars(text: str, allowed_scripts: tuple[str, ...]) -> list[str]:
    bad: list[str] = []
    seen: set[str] = set()
    for ch in text:
        if not unicodedata.category(ch).startswith("L"):
            continue
        uname = unicodedata.name(ch, "")
        if not any(script in uname for script in allowed_scripts) and ch not in seen:
            seen.add(ch)
            bad.append(ch)
    return bad


def _expected_scripts_for_language(language: str) -> tuple[str, ...] | None:
    lang_code = (language or "en").strip().lower().split("-")[0].split("_")[0]
    return EXPECTED_SCRIPTS_BY_LANGUAGE.get(lang_code)


def _check_len(path: str, val: str, cap: int, errors: list[LintFinding]) -> None:
    if len(val) > cap:
        errors.append(
            LintFinding(
                code="text_too_long",
                path=path,
                message=f"text length {len(val)} exceeds max {cap} characters ({val[:40]!r}...)",
                severity="error",
            )
        )


def _check_script(
    path: str, val: str, lang_code: str, allowed_scripts: tuple[str, ...], errors: list[LintFinding]
) -> None:
    bad = _find_unexpected_script_chars(val, allowed_scripts)
    if bad:
        errors.append(
            LintFinding(
                code="unexpected_script_character",
                path=path,
                message=f"text contains character(s) outside expected script for language '{lang_code}': {''.join(bad[:8])!r} in {val[:60]!r}",
                severity="error",
            )
        )


def _check_text_length_caps_and_script_plan(
    plan: ScreenPlan,
    language: str,
    errors: list[LintFinding],
) -> None:
    lang_code = (language or "en").strip().lower().split("-")[0].split("_")[0]
    allowed_scripts = _expected_scripts_for_language(language)

    def _visit(path: str, val: str, cap: int) -> None:
        _check_len(path, val, cap, errors)
        if allowed_scripts is not None:
            _check_script(path, val, lang_code, allowed_scripts, errors)

    _visit("plan.title", plan.title, MAX_LABEL_LEN)
    for idx, scr in enumerate(plan.screens):
        _visit(f"plan.screens[{idx}].title", scr.title, MAX_LABEL_LEN)
        _visit(f"plan.screens[{idx}].purpose", scr.purpose, MAX_BODY_TEXT_LEN)
    for idx, edge in enumerate(plan.flows):
        _visit(f"plan.flows[{idx}].label", edge.label, MAX_EDGE_LABEL_LEN)
    for idx, rc in enumerate(plan.row_classifications):
        _visit(f"plan.row_classifications[{idx}].reason", rc.reason, MAX_BODY_TEXT_LEN)


def _check_text_length_caps_and_script_proto(
    proto: Prototype,
    language: str,
    errors: list[LintFinding],
) -> None:
    lang_code = (language or "en").strip().lower().split("-")[0].split("_")[0]
    allowed_scripts = _expected_scripts_for_language(language)

    def _visit(path: str, val: str, cap: int | None) -> None:
        if cap is not None:
            _check_len(path, val, cap, errors)
        if allowed_scripts is not None:
            _check_script(path, val, lang_code, allowed_scripts, errors)

    _visit("title", proto.title, MAX_LABEL_LEN)
    for idx, edge in enumerate(proto.flows):
        _visit(f"flows[{idx}].label", edge.label, MAX_EDGE_LABEL_LEN)
    for idx, rc in enumerate(proto.row_classifications):
        _visit(f"row_classifications[{idx}].reason", rc.reason, MAX_BODY_TEXT_LEN)
    for did, ds in proto.datasets.items():
        for c_idx, col in enumerate(ds.columns):
            _visit(f"datasets.{did}.columns[{c_idx}]", col, MAX_LABEL_LEN)
        for r_idx, row in enumerate(ds.rows):
            for c_idx, cell in enumerate(row):
                _visit(f"datasets.{did}.rows[{r_idx}][{c_idx}]", cell, MAX_LABEL_LEN)
    for scr in proto.screens:
        _visit(f"screens.{scr.id}.title", scr.title, MAX_LABEL_LEN)
        if scr.state_waiver:
            _visit(f"screens.{scr.id}.state_waiver", scr.state_waiver, MAX_BODY_TEXT_LEN)
        for eid, el in scr.elements.items():
            for prop_name, prop_val in el.props.items():
                if prop_name in _NON_TEXT_PROPS:
                    continue
                cap = MAX_BODY_TEXT_LEN if (el.type, prop_name) in _BODY_TEXT_PROPS else MAX_LABEL_LEN
                if isinstance(prop_val, str):
                    _visit(f"screens.{scr.id}.elements.{eid}.props.{prop_name}", prop_val, cap)
                elif isinstance(prop_val, list):
                    for item_idx, item in enumerate(prop_val):
                        if isinstance(item, str):
                            _visit(f"screens.{scr.id}.elements.{eid}.props.{prop_name}[{item_idx}]", item, cap)
            for ev_name, act in el.on.items():
                if act.text is not None:
                    _visit(f"screens.{scr.id}.elements.{eid}.on.{ev_name}.text", act.text, MAX_BODY_TEXT_LEN)


def lint_screen_plan(
    plan: ScreenPlan,
    *,
    known_spec_rows: Iterable[str] | Sequence[dict[str, Any]] | None = None,
    max_screens: int = DEFAULT_MAX_SCREENS,
    sensitive_tokens: Sequence[str] = (),
    language: str = "en",
    source_kind: PrototypeSourceKind = "spec",
    unconfirmed_ids: Iterable[str] = (),
) -> PrototypeLintReport:
    """Validate Stage 1 ``ScreenPlan`` deterministically before running Stage 2."""
    errors: list[LintFinding] = []
    warnings: list[LintFinding] = []
    spec_rows_list: list[Any] | None = list(known_spec_rows) if known_spec_rows is not None else None
    known_ids, coverage_ids = _coerce_spec_ids(spec_rows_list, source_kind=source_kind)

    _check_string_safety_and_privacy(plan, "plan", errors, warnings, sensitive_tokens=sensitive_tokens)
    _check_text_length_caps_and_script_plan(plan, language, errors)

    if not plan.actors:
        errors.append(
            LintFinding(
                code="no_actors", path="plan.actors", message="at least one actor is required", severity="error"
            )
        )
    actors_set = set(plan.actors)

    if len(plan.screens) > max_screens:
        errors.append(
            LintFinding(
                code="budget_max_screens",
                path="plan.screens",
                message=f"screen count {len(plan.screens)} exceeds budget {max_screens}",
                severity="error",
            )
        )

    screens_by_id: dict[str, ScreenPlanItem] = {}
    for idx, scr in enumerate(plan.screens):
        if scr.id in screens_by_id:
            errors.append(
                LintFinding(
                    code="duplicate_screen_id",
                    path=f"plan.screens[{idx}].id",
                    message=f"duplicate screen id '{scr.id}'",
                    severity="error",
                )
            )
        screens_by_id[scr.id] = scr
        if scr.actor not in actors_set:
            errors.append(
                LintFinding(
                    code="unknown_actor",
                    path=f"plan.screens[{idx}].actor",
                    message=f"screen '{scr.id}' uses undeclared actor '{scr.actor}'",
                    severity="error",
                )
            )
        _check_req_refs(
            scr.req_refs,
            f"plan.screens[{idx}].req_refs",
            known_ids,
            errors,
            warnings,
            source_kind=source_kind,
        )

    if plan.start_screen not in screens_by_id:
        errors.append(
            LintFinding(
                code="missing_start_screen",
                path="plan.start_screen",
                message=f"start_screen '{plan.start_screen}' not found in screens",
                severity="error",
            )
        )

    adj: dict[str, list[str]] = defaultdict(list)
    for idx, edge in enumerate(plan.flows):
        if edge.src not in screens_by_id:
            errors.append(
                LintFinding(
                    code="dangling_flow_src",
                    path=f"plan.flows[{idx}].src",
                    message=f"flow src '{edge.src}' does not exist",
                    severity="error",
                )
            )
        if edge.dst not in screens_by_id:
            errors.append(
                LintFinding(
                    code="dangling_flow_dst",
                    path=f"plan.flows[{idx}].dst",
                    message=f"flow dst '{edge.dst}' does not exist",
                    severity="error",
                )
            )
        if edge.src in screens_by_id and edge.dst in screens_by_id:
            adj[edge.src].append(edge.dst)

    if plan.start_screen in screens_by_id:
        visited: set[str] = set()
        q: deque[str] = deque([plan.start_screen])
        while q:
            cur = q.popleft()
            if cur in visited:
                continue
            visited.add(cur)
            for nxt in adj.get(cur, ()):
                if nxt not in visited:
                    q.append(nxt)
        for scr in plan.screens:
            if scr.id not in visited:
                errors.append(
                    LintFinding(
                        code="unreachable_screen",
                        path=f"plan.screens.{scr.id}",
                        message=f"screen '{scr.id}' is unreachable from start_screen '{plan.start_screen}'",
                        severity="error",
                    )
                )

    for idx, rc in enumerate(plan.row_classifications):
        _check_req_refs(
            [rc.req_id],
            f"plan.row_classifications[{idx}].req_id",
            known_ids,
            errors,
            warnings,
            source_kind=source_kind,
        )

    if coverage_ids:
        referenced = {r.strip() for scr in plan.screens for r in scr.req_refs}
        classified = {rc.req_id.strip(): rc for rc in plan.row_classifications}
        for rid in sorted(coverage_ids):
            if rid not in referenced and rid not in classified:
                errors.append(
                    LintFinding(
                        code="unclassified_ui_row",
                        path="plan.row_classifications",
                        message=f"{'brief claim' if source_kind == 'idea_brief' else 'specification row'} '{rid}' is neither assigned to a screen nor classified as non-ui",
                        severity="error",
                    )
                )
        if source_kind == "idea_brief" and _has_confirmed_ui_brief_claim(spec_rows_list, unconfirmed_ids):
            assigned_ui = any(is_coverage_ref(rid, "idea_brief") and rid in coverage_ids for rid in referenced)
            classified_ui = any(
                rc.req_id.strip() in coverage_ids and rc.disposition in ("ui", "noted")
                for rc in plan.row_classifications
            )
            if not assigned_ui and not classified_ui:
                errors.append(
                    LintFinding(
                        code="all_claims_non_ui",
                        path="plan.row_classifications",
                        message="all brief claims were classified as 'non-ui' despite confirmed UI-relevant claims",
                        severity="error",
                    )
                )

    if plan.screens:
        proc, _ = plan_to_flow_ir(plan, enforce_budget=False)
        if len(proc.nodes) > MAX_PROCESS_NODES:
            errors.append(
                LintFinding(
                    code="budget_flow_nodes",
                    path="plan.flows",
                    message=f"screen-flow node count {len(proc.nodes)} exceeds cap {MAX_PROCESS_NODES}",
                    severity="error",
                )
            )
        nat_w, _, eff_pt = measure_process_width(proc)
        if nat_w > MAX_PROCESS_NATURAL_WIDTH_PT:
            errors.append(
                LintFinding(
                    code="budget_flow_width",
                    path="plan.flows",
                    message=f"screen-flow width {nat_w:.1f} pt (> {MAX_PROCESS_NATURAL_WIDTH_PT:.1f} pt, {eff_pt:.2f} pt font)",
                    severity="error",
                )
            )

    return PrototypeLintReport(ok=not errors, errors=errors, warnings=warnings)


def enforce_user_story_not_non_ui(
    classifications: Sequence[RowClassification | RowClassificationWire],
) -> list[RowClassification]:
    """Reclassify any ``US-`` row marked ``non-ui`` to ``noted`` with ``forced_noted=True``."""
    enforced: list[RowClassification] = []
    for rc in classifications:
        rid = rc.req_id.strip()
        is_us = rid.upper().startswith("US-")
        if is_us and rc.disposition == "non-ui":
            enforced.append(
                RowClassification(
                    req_id=rc.req_id,
                    disposition="noted",
                    reason=rc.reason,
                    forced_noted=True,
                )
            )
        else:
            enforced.append(
                RowClassification(
                    req_id=rc.req_id,
                    disposition=rc.disposition,
                    reason=rc.reason,
                    forced_noted=bool(getattr(rc, "forced_noted", False)),
                )
            )
    return enforced


def lint_row_classifications(
    classifications: Sequence[RowClassification | RowClassificationWire],
    batch_rows: Sequence[dict[str, Any] | str],
    *,
    sensitive_tokens: Sequence[str] = (),
    language: str = "en",
) -> tuple[list[RowClassification], PrototypeLintReport]:
    """Validate and deduplicate a Stage 1 row-classification batch against *batch_rows*."""
    errors: list[LintFinding] = []
    warnings: list[LintFinding] = []
    expected_ids: list[str] = []
    expected_set: set[str] = set()
    for item in batch_rows:
        rid = str(item.get("id") if isinstance(item, dict) else item).strip()
        if rid and rid not in expected_set:
            expected_set.add(rid)
            expected_ids.append(rid)

    _check_string_safety_and_privacy(
        list(classifications), "row_classifications", errors, warnings, sensitive_tokens=sensitive_tokens
    )
    lang_code = (language or "en").strip().lower().split("-")[0].split("_")[0]
    allowed_scripts = _expected_scripts_for_language(language)

    deduped_by_id: dict[str, RowClassification] = {}
    for idx, rc in enumerate(classifications):
        rid = rc.req_id.strip()
        _check_len(f"row_classifications[{idx}].reason", rc.reason, MAX_BODY_TEXT_LEN, errors)
        if allowed_scripts is not None:
            _check_script(f"row_classifications[{idx}].reason", rc.reason, lang_code, allowed_scripts, errors)
        if rid not in expected_set:
            errors.append(
                LintFinding(
                    code="dangling_req_ref",
                    path=f"row_classifications[{idx}].req_id",
                    message=f"classification req_id '{rid}' is not in the supplied batch",
                    severity="error",
                )
            )
            continue
        if rid not in deduped_by_id:
            deduped_by_id[rid] = RowClassification(req_id=rid, disposition=rc.disposition, reason=rc.reason)

    for rid in expected_ids:
        if rid not in deduped_by_id:
            errors.append(
                LintFinding(
                    code="unclassified_ui_row",
                    path="row_classifications",
                    message=f"specification row '{rid}' is missing from row_classifications batch",
                    severity="error",
                )
            )

    ordered = enforce_user_story_not_non_ui([deduped_by_id[rid] for rid in expected_ids if rid in deduped_by_id])
    return ordered, PrototypeLintReport(ok=not errors, errors=errors, warnings=warnings)


def _check_screen_children_and_depth(
    scr: Screen,
    errors: list[LintFinding],
    warnings: list[LintFinding],
) -> set[str]:
    """Validate slot bindings, child references, DAG acyclicity, and max nesting depth."""
    allowed_slots = set(ARCHETYPE_SLOTS[scr.archetype])
    placed_ids: set[str] = set()

    for slot_name, eids in scr.slots.items():
        if slot_name not in allowed_slots:
            errors.append(
                LintFinding(
                    code="invalid_slot_for_archetype",
                    path=f"screens.{scr.id}.slots.{slot_name}",
                    message=f"slot '{slot_name}' is not allowed for archetype '{scr.archetype}' (allowed: {sorted(allowed_slots)})",
                    severity="error",
                )
            )
        for eid in eids:
            if eid not in scr.elements:
                errors.append(
                    LintFinding(
                        code="dangling_slot_element",
                        path=f"screens.{scr.id}.slots.{slot_name}",
                        message=(
                            f"slot '{slot_name}' references missing element '{eid}' — "
                            f"define element '{eid}' in screen.elements or remove it from slots.{slot_name}"
                        ),
                        severity="error",
                    )
                )
            else:
                placed_ids.add(eid)

    if not placed_ids:
        errors.append(
            LintFinding(
                code="empty_screen_slots",
                path=f"screens.{scr.id}.slots",
                message=(
                    f"screen '{scr.id}' has no elements placed in any slot — "
                    "place at least one existing element ID in a valid slot for its archetype"
                ),
                severity="error",
            )
        )

    for eid, el in scr.elements.items():
        for cid in el.children:
            if cid not in scr.elements:
                errors.append(
                    LintFinding(
                        code="dangling_child_element",
                        path=f"screens.{scr.id}.elements.{eid}.children",
                        message=f"element '{eid}' references missing child '{cid}'",
                        severity="error",
                    )
                )

    cycle_reported: set[str] = set()
    depth_reported: set[str] = set()
    reachable_children: set[str] = set()

    def _dfs(node_id: str, stack: list[str], depth: int) -> None:
        if depth > MAX_NESTING_DEPTH and node_id not in depth_reported:
            depth_reported.add(node_id)
            errors.append(
                LintFinding(
                    code="budget_max_depth",
                    path=f"screens.{scr.id}.elements.{node_id}",
                    message=f"nesting depth {depth} exceeds maximum {MAX_NESTING_DEPTH}",
                    severity="error",
                )
            )
        el = scr.elements.get(node_id)
        if el is None:
            return
        for cid in el.children:
            if cid not in scr.elements:
                continue
            reachable_children.add(cid)
            if cid in stack:
                if cid not in cycle_reported:
                    cycle_reported.add(cid)
                    errors.append(
                        LintFinding(
                            code="child_cycle",
                            path=f"screens.{scr.id}.elements.{node_id}.children",
                            message=f"cycle detected in children involving '{cid}'",
                            severity="error",
                        )
                    )
                continue
            _dfs(cid, [*stack, cid], depth + 1)

    roots = sorted(placed_ids) if placed_ids else list(scr.elements.keys())
    for rid in roots:
        _dfs(rid, [rid], 1)
    # Also scan any disconnected subgraphs for cycles/depth.
    for eid in scr.elements:
        if eid not in placed_ids and eid not in reachable_children:
            _dfs(eid, [eid], 1)
            warnings.append(
                LintFinding(
                    code="unplaced_element",
                    path=f"screens.{scr.id}.elements.{eid}",
                    message=f"element '{eid}' is not placed in any slot or parent element",
                    severity="warning",
                )
            )

    return placed_ids | reachable_children


def lint_prototype(
    proto: Prototype,
    *,
    known_spec_rows: Iterable[str] | Sequence[dict[str, Any]] | None = None,
    max_screens: int = DEFAULT_MAX_SCREENS,
    sensitive_tokens: Sequence[str] = (),
    language: str = "en",
    source_kind: PrototypeSourceKind | None = None,
    unconfirmed_ids: Iterable[str] = (),
) -> PrototypeLintReport:
    """Validate full ``Prototype`` IR deterministically before rendering."""
    effective_source: PrototypeSourceKind = source_kind or proto.source_kind
    errors: list[LintFinding] = []
    warnings: list[LintFinding] = []
    spec_rows_list: list[Any] | None = list(known_spec_rows) if known_spec_rows is not None else None
    known_ids, coverage_ids = _coerce_spec_ids(spec_rows_list, source_kind=effective_source)
    unconfirmed_set = {cid.strip() for cid in unconfirmed_ids if cid.strip()}

    _check_string_safety_and_privacy(proto, "prototype", errors, warnings, sensitive_tokens=sensitive_tokens)
    _check_text_length_caps_and_script_proto(proto, language, errors)

    if not proto.actors:
        errors.append(
            LintFinding(
                code="no_actors", path="actors", message="prototype must declare at least one actor", severity="error"
            )
        )
    actors_set = set(proto.actors)

    if len(proto.screens) > max_screens:
        errors.append(
            LintFinding(
                code="budget_max_screens",
                path="screens",
                message=f"screen count {len(proto.screens)} exceeds budget {max_screens}",
                severity="error",
            )
        )

    for did, ds in proto.datasets.items():
        if len(ds.columns) > MAX_TABLE_COLUMNS:
            errors.append(
                LintFinding(
                    code="budget_max_columns",
                    path=f"datasets.{did}.columns",
                    message=f"dataset '{did}' has {len(ds.columns)} columns exceeding cap {MAX_TABLE_COLUMNS}",
                    severity="error",
                )
            )
        if len(ds.rows) > MAX_DATASET_ROWS:
            errors.append(
                LintFinding(
                    code="budget_max_rows",
                    path=f"datasets.{did}.rows",
                    message=f"dataset '{did}' has {len(ds.rows)} rows exceeding cap {MAX_DATASET_ROWS}",
                    severity="error",
                )
            )
        col_n = len(ds.columns)
        for r_idx, row in enumerate(ds.rows):
            if col_n and len(row) != col_n:
                errors.append(
                    LintFinding(
                        code="dataset_column_mismatch",
                        path=f"datasets.{did}.rows[{r_idx}]",
                        message=f"row has {len(row)} cell(s) but dataset '{did}' has {col_n} column(s)",
                        severity="error",
                    )
                )

    screens_by_id: dict[str, Screen] = {}
    for idx, scr in enumerate(proto.screens):
        if scr.id in screens_by_id:
            errors.append(
                LintFinding(
                    code="duplicate_screen_id",
                    path=f"screens[{idx}].id",
                    message=f"duplicate screen id '{scr.id}'",
                    severity="error",
                )
            )
        screens_by_id[scr.id] = scr
        if scr.actor not in actors_set:
            errors.append(
                LintFinding(
                    code="unknown_actor",
                    path=f"screens[{idx}].actor",
                    message=f"screen '{scr.id}' uses undeclared actor '{scr.actor}'",
                    severity="error",
                )
            )
        _check_req_refs(
            scr.req_refs,
            f"screens.{scr.id}.req_refs",
            known_ids,
            errors,
            warnings,
            source_kind=effective_source,
        )

    if proto.start_screen not in screens_by_id:
        errors.append(
            LintFinding(
                code="missing_start_screen",
                path="start_screen",
                message=f"start_screen '{proto.start_screen}' does not exist",
                severity="error",
            )
        )

    nav_adj: dict[str, set[str]] = defaultdict(set)
    flow_adj: dict[str, set[str]] = defaultdict(set)
    for idx, edge in enumerate(proto.flows):
        if edge.src not in screens_by_id:
            errors.append(
                LintFinding(
                    code="dangling_flow_src",
                    path=f"flows[{idx}].src",
                    message=f"flow src '{edge.src}' does not exist",
                    severity="error",
                )
            )
        if edge.dst not in screens_by_id:
            errors.append(
                LintFinding(
                    code="dangling_flow_dst",
                    path=f"flows[{idx}].dst",
                    message=f"flow dst '{edge.dst}' does not exist",
                    severity="error",
                )
            )
        if edge.src in screens_by_id and edge.dst in screens_by_id:
            nav_adj[edge.src].add(edge.dst)
            flow_adj[edge.src].add(edge.dst)

    goto_out: dict[str, set[str]] = defaultdict(set)
    for scr in proto.screens:
        if len(scr.elements) > MAX_ELEMENTS_PER_SCREEN:
            errors.append(
                LintFinding(
                    code="budget_max_elements",
                    path=f"screens.{scr.id}.elements",
                    message=f"screen '{scr.id}' has {len(scr.elements)} elements exceeding cap {MAX_ELEMENTS_PER_SCREEN}",
                    severity="error",
                )
            )
        _check_screen_children_and_depth(scr, errors, warnings)

        needs_alt_state = False
        for eid, el in scr.elements.items():
            _check_req_refs(
                el.req_refs,
                f"screens.{scr.id}.elements.{eid}.req_refs",
                known_ids,
                errors,
                warnings,
                source_kind=effective_source,
            )
            props_cls = PROPS_MODELS[el.type]
            try:
                validated_props = props_cls.model_validate(el.props)
            except ValidationError as exc:
                errors.append(
                    LintFinding(
                        code="invalid_props",
                        path=f"screens.{scr.id}.elements.{eid}.props",
                        message=f"{el.type} props invalid: {exc.errors()[0]['msg']} ({exc.errors()[0]['loc']})",
                        severity="error",
                    )
                )
                validated_props = None

            if el.type in ("table", "form"):
                needs_alt_state = True
            if (
                el.type in ("table", "chart")
                and isinstance(validated_props, (TableProps, ChartProps))
                and validated_props.dataset not in proto.datasets
            ):
                errors.append(
                    LintFinding(
                        code="dangling_dataset",
                        path=f"screens.{scr.id}.elements.{eid}.props.dataset",
                        message=f"{el.type} '{eid}' references unknown dataset '{validated_props.dataset}'",
                        severity="error",
                    )
                )
            if (
                isinstance(validated_props, FieldProps)
                and validated_props.kind in ("select", "radio")
                and not validated_props.options
            ):
                warnings.append(
                    LintFinding(
                        code="empty_field_options",
                        path=f"screens.{scr.id}.elements.{eid}.props.options",
                        message=f"field '{eid}' of kind '{validated_props.kind}' has no options",
                        severity="warning",
                    )
                )

            for ev_name, act in el.on.items():
                ap = f"screens.{scr.id}.elements.{eid}.on.{ev_name}"
                if act.kind == "goto":
                    if not act.target or act.target not in screens_by_id:
                        errors.append(
                            LintFinding(
                                code="dangling_goto",
                                path=ap,
                                message=f"goto target '{act.target}' does not exist",
                                severity="error",
                            )
                        )
                    else:
                        nav_adj[scr.id].add(act.target)
                        if act.target != scr.id:
                            goto_out[scr.id].add(act.target)
                elif act.kind == "open_modal":
                    tgt_el = scr.elements.get(act.target or "")
                    if tgt_el is None or tgt_el.type != "modal":
                        errors.append(
                            LintFinding(
                                code="dangling_modal",
                                path=ap,
                                message=f"open_modal target '{act.target}' is not a modal on screen '{scr.id}'",
                                severity="error",
                            )
                        )
                elif act.kind == "close_modal" and act.target is not None:
                    tgt_el = scr.elements.get(act.target)
                    if tgt_el is None or tgt_el.type != "modal":
                        errors.append(
                            LintFinding(
                                code="dangling_modal",
                                path=ap,
                                message=f"close_modal target '{act.target}' is not a modal on screen '{scr.id}'",
                                severity="error",
                            )
                        )
                elif act.kind == "show_state":
                    if act.target not in ("default", "empty", "loading", "error") or act.target not in scr.states:
                        errors.append(
                            LintFinding(
                                code="dangling_state",
                                path=ap,
                                message=f"show_state target '{act.target}' is not in screen.states {scr.states}",
                                severity="error",
                            )
                        )
                elif act.kind in ("toggle", "set_value") and (not act.target or act.target not in scr.elements):
                    errors.append(
                        LintFinding(
                            code="dangling_element",
                            path=ap,
                            message=f"{act.kind} target '{act.target}' does not exist on screen '{scr.id}'",
                            severity="error",
                        )
                    )

        if (
            needs_alt_state
            and not ({"empty", "error"} & set(scr.states))
            and not (scr.state_waiver and scr.state_waiver.strip())
        ):
            errors.append(
                LintFinding(
                    code="missing_alt_state",
                    path=f"screens.{scr.id}.states",
                    message=f"screen '{scr.id}' has a table/form so requires 'empty' or 'error' in states (or a non-empty state_waiver)",
                    severity="error",
                )
            )

    # Reachability from start_screen + BFS rank for terminal check
    bfs_rank: dict[str, int] = {}
    if proto.start_screen in screens_by_id:
        q_reach: deque[tuple[str, int]] = deque([(proto.start_screen, 0)])
        while q_reach:
            cur, depth = q_reach.popleft()
            if cur in bfs_rank:
                continue
            bfs_rank[cur] = depth
            for nxt in sorted(nav_adj.get(cur, ())):
                if nxt not in bfs_rank:
                    q_reach.append((nxt, depth + 1))
        for scr in proto.screens:
            if scr.id not in bfs_rank:
                errors.append(
                    LintFinding(
                        code="unreachable_screen",
                        path=f"screens.{scr.id}",
                        message=f"screen '{scr.id}' is unreachable from start_screen '{proto.start_screen}'",
                        severity="error",
                    )
                )

    # Non-start screen way back (only when >1 screen exists)
    if len(proto.screens) > 1:
        for scr in proto.screens:
            if scr.id != proto.start_screen and not goto_out.get(scr.id):
                errors.append(
                    LintFinding(
                        code="no_way_back",
                        path=f"screens.{scr.id}",
                        message=f"non-start screen '{scr.id}' has no outgoing goto action to another screen",
                        severity="error",
                    )
                )

    # Terminal screen per actor journey: an actor's journey ends cleanly if at least one of its
    # screens has no outgoing nav edge, only edges returning to an earlier rank/start_screen,
    # or hands off to another actor whose screens terminate.
    if proto.screens:

        def _is_terminal_screen(sid: str) -> bool:
            outs = flow_adj.get(sid) or nav_adj.get(sid)
            if not outs:
                return True
            cur_rank = bfs_rank.get(sid, 0)
            return all(dst == proto.start_screen or bfs_rank.get(dst, 0) <= cur_rank for dst in outs)

        screens_by_actor: dict[str, list[Screen]] = defaultdict(list)
        for scr in proto.screens:
            screens_by_actor[scr.actor].append(scr)
        if not any(_is_terminal_screen(s.id) for s in proto.screens):
            errors.append(
                LintFinding(
                    code="no_terminal_screen",
                    path="screens",
                    message="prototype has no terminal screen in the flow",
                    severity="error",
                )
            )
        for actor, actor_screens in screens_by_actor.items():
            has_term = any(_is_terminal_screen(s.id) for s in actor_screens)
            hands_off = any(
                dst in screens_by_id and screens_by_id[dst].actor != actor
                for s in actor_screens
                for dst in (flow_adj.get(s.id) or nav_adj.get(s.id) or set())
            )
            if not has_term and not hands_off:
                errors.append(
                    LintFinding(
                        code="actor_no_terminal_screen",
                        path=f"actors.{actor}",
                        message=f"actor '{actor}' has no terminal screen or handoff out of its loop",
                        severity="error",
                    )
                )

    for idx, rc in enumerate(proto.row_classifications):
        _check_req_refs(
            [rc.req_id],
            f"row_classifications[{idx}].req_id",
            known_ids,
            errors,
            warnings,
            source_kind=effective_source,
        )

    if effective_source == "idea_brief" and unconfirmed_set:
        for scr in proto.screens:
            scr_refs = {r.strip() for r in scr.req_refs if r.strip()}
            el_refs = {r.strip() for el in scr.elements.values() for r in el.req_refs if r.strip()}
            disclosed_refs = {
                r.strip()
                for el in scr.elements.values()
                if el.type in ("note", "badge")
                for r in el.req_refs
                if r.strip()
            }
            for cid in sorted((scr_refs | el_refs) & unconfirmed_set):
                if cid not in disclosed_refs:
                    errors.append(
                        LintFinding(
                            code="unconfirmed_claim_missing_disclosure",
                            path=f"screens.{scr.id}",
                            message=(
                                f"screen '{scr.id}' references unconfirmed claim '{cid}' without a "
                                f"'note' or 'badge' element citing '{cid}'"
                            ),
                            severity="error",
                        )
                    )

    if (
        effective_source == "idea_brief"
        and coverage_ids
        and _has_confirmed_ui_brief_claim(spec_rows_list, unconfirmed_set)
    ):
        all_assigned = {
            r.strip()
            for scr in proto.screens
            for r in (*scr.req_refs, *(ref for el in scr.elements.values() for ref in el.req_refs))
            if r.strip()
        }
        if not any(rid in coverage_ids for rid in all_assigned):
            errors.append(
                LintFinding(
                    code="all_claims_non_ui",
                    path="screens",
                    message="no brief claims are shown or noted on any screen despite confirmed UI-relevant claims",
                    severity="error",
                )
            )

    raw_bytes = len(canonical_prototype_json(proto).encode("utf-8"))
    if raw_bytes > MAX_IR_BYTES_FAIL:
        errors.append(
            LintFinding(
                code="budget_max_ir_bytes",
                path="prototype",
                message=f"canonical IR size {raw_bytes} bytes exceeds hard limit {MAX_IR_BYTES_FAIL}",
                severity="error",
            )
        )
    elif raw_bytes > MAX_IR_BYTES_WARN:
        warnings.append(
            LintFinding(
                code="budget_warn_ir_bytes",
                path="prototype",
                message=f"canonical IR size {raw_bytes} bytes exceeds soft warning limit {MAX_IR_BYTES_WARN}",
                severity="warning",
            )
        )

    if proto.screens:
        proc, _ = plan_to_flow_ir(proto, enforce_budget=False)
        if len(proc.nodes) > MAX_PROCESS_NODES:
            errors.append(
                LintFinding(
                    code="budget_flow_nodes",
                    path="flows",
                    message=f"screen-flow node count {len(proc.nodes)} exceeds cap {MAX_PROCESS_NODES}",
                    severity="error",
                )
            )
        nat_w, _, eff_pt = measure_process_width(proc)
        if nat_w > MAX_PROCESS_NATURAL_WIDTH_PT:
            errors.append(
                LintFinding(
                    code="budget_flow_width",
                    path="flows",
                    message=f"screen-flow width {nat_w:.1f} pt (> {MAX_PROCESS_NATURAL_WIDTH_PT:.1f} pt, {eff_pt:.2f} pt font)",
                    severity="error",
                )
            )

    return PrototypeLintReport(ok=not errors, errors=errors, warnings=warnings)


# --------------------------------------------------------------------------- Coverage Computation


class CoverageRowEntry(BaseModel):
    req_id: str
    status: Literal["shown", "noted", "non-ui", "gap"]
    screens: list[str] = Field(default_factory=list)
    elements: list[str] = Field(default_factory=list)
    reason: str = ""


class PrototypeCoverageReport(BaseModel):
    total_coverage_rows: int
    shown_count: int
    noted_count: int
    non_ui_count: int
    gap_count: int
    ui_coverage_ratio: float
    rows: list[CoverageRowEntry] = Field(default_factory=list)
    non_ui_audit: list[RowClassification] = Field(default_factory=list)
    supporting_refs: list[str] = Field(default_factory=list)
    dangling_refs: list[str] = Field(default_factory=list)
    prose_context_ids: list[str] = Field(default_factory=list)


def compute_prototype_coverage(
    proto: Prototype,
    spec_rows: Sequence[dict[str, Any] | str],
    *,
    source_kind: PrototypeSourceKind | None = None,
) -> PrototypeCoverageReport:
    """Compute set-membership coverage across primary IDs for *source_kind*."""
    effective_source: PrototypeSourceKind = source_kind or proto.source_kind
    known_all: set[str] = set()
    coverage_rows: list[str] = []
    prose_context_ids: list[str] = []

    for row in spec_rows:
        rid = str(row.get("id") if isinstance(row, dict) else row).strip()
        if not rid:
            continue
        known_all.add(rid)
        if is_coverage_ref(rid, effective_source):
            if rid not in coverage_rows:
                coverage_rows.append(rid)
        elif effective_source == "spec" and rid.startswith(PROSE_CONTEXT_PREFIXES) and rid not in prose_context_ids:
            prose_context_ids.append(rid)

    non_note_screens: dict[str, set[str]] = defaultdict(set)
    non_note_elements: dict[str, set[str]] = defaultdict(set)
    note_screens: dict[str, set[str]] = defaultdict(set)
    note_elements: dict[str, set[str]] = defaultdict(set)
    all_referenced_ids: set[str] = set()

    for scr in proto.screens:
        for ref in scr.req_refs:
            r = ref.strip()
            if r:
                all_referenced_ids.add(r)
                non_note_screens[r].add(scr.id)
        for eid, el in scr.elements.items():
            for ref in el.req_refs:
                r = ref.strip()
                if not r:
                    continue
                all_referenced_ids.add(r)
                if el.type == "note":
                    note_screens[r].add(scr.id)
                    note_elements[r].add(f"{scr.id}.{eid}")
                else:
                    non_note_screens[r].add(scr.id)
                    non_note_elements[r].add(f"{scr.id}.{eid}")

    effective_classifications = enforce_user_story_not_non_ui(proto.row_classifications)
    classifications_by_id = {rc.req_id.strip(): rc for rc in effective_classifications}
    non_ui_audit = [rc for rc in effective_classifications if rc.disposition == "non-ui" or rc.forced_noted]
    classification_dangling = {
        rc.req_id.strip()
        for rc in effective_classifications
        if rc.req_id.strip() and rc.req_id.strip() not in known_all
    }

    entries: list[CoverageRowEntry] = []
    shown_n = noted_n = non_ui_n = gap_n = 0
    for rid in coverage_rows:
        if non_note_elements[rid] or (non_note_screens[rid] and not note_elements[rid]):
            shown_n += 1
            entries.append(
                CoverageRowEntry(
                    req_id=rid,
                    status="shown",
                    screens=sorted(non_note_screens[rid]),
                    elements=sorted(non_note_elements[rid]),
                )
            )
        elif note_elements[rid]:
            noted_n += 1
            entries.append(
                CoverageRowEntry(
                    req_id=rid,
                    status="noted",
                    screens=sorted(note_screens[rid]),
                    elements=sorted(note_elements[rid]),
                )
            )
        elif rid in classifications_by_id and classifications_by_id[rid].disposition == "non-ui":
            non_ui_n += 1
            entries.append(
                CoverageRowEntry(
                    req_id=rid,
                    status="non-ui",
                    reason=classifications_by_id[rid].reason,
                )
            )
        else:
            gap_n += 1
            entries.append(CoverageRowEntry(req_id=rid, status="gap"))

    ui_denom = shown_n + noted_n + gap_n
    ratio = round((shown_n + noted_n) / ui_denom, 4) if ui_denom > 0 else 1.0

    supporting = (
        sorted(r for r in all_referenced_ids if r in known_all and r.startswith(SUPPORTING_REF_PREFIXES))
        if effective_source == "spec"
        else []
    )
    dangling = sorted({r for r in all_referenced_ids if r not in known_all} | classification_dangling)

    return PrototypeCoverageReport(
        total_coverage_rows=len(coverage_rows),
        shown_count=shown_n,
        noted_count=noted_n,
        non_ui_count=non_ui_n,
        gap_count=gap_n,
        ui_coverage_ratio=ratio,
        rows=entries,
        non_ui_audit=non_ui_audit,
        supporting_refs=supporting,
        dangling_refs=dangling,
        prose_context_ids=prose_context_ids,
    )
