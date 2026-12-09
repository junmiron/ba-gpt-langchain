"""Mermaid validation, cleaning and optional server-side rendering.

v1 delegated this to an MCP server plus ``xelatex`` (with absolute Linux paths baked into the YAML), so on Windows
the diagram step simply could not run. Here validation is pure Python — always available — and PNG/SVG rendering
happens in the browser with vendored mermaid.js. An optional HTTP renderer (kroki) can be enabled for a real parse
check; it is **off by default** because it would send your specification to a third party.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DIAGRAM_KEYWORDS = (
    "flowchart",
    "graph",
    "sequenceDiagram",
    "stateDiagram",
    "classDiagram",
    "erDiagram",
    "journey",
    "gantt",
    "mindmap",
    "timeline",
)

RESERVED_IDS = {"end", "graph", "class", "subgraph", "click", "style", "linkStyle"}
_NODE_DECL_RE = re.compile(r"(?P<id>[A-Za-z0-9_\u00C0-\u024F]+)\s*(?P<open>[\[{\(])")
_ARROW_RE = re.compile(r"(-->|->>|---|--|\\.\\.>|==>)")
# A node label is a run of plain characters, one balanced ``(...)`` group, or one balanced ``[...]`` group, so
# ``A[total (net)]`` and ``A[T[inner]]`` are matched whole. A stray mismatch (``A[x (y]``) is left for the
# validator's balance check to flag.
_UNQUOTED_RISKY_RE = re.compile(
    r"(?P<open>[\[{(])(?P<label>(?:[^\[\]{}()\"]|\([^[\]{}()]*\)|\[[^\[\]{}]*\]|\{[^[\]{}]*\})*?)(?P<close>[\]})])"
)
_CLOSER_FOR = {"[": "]", "{": "}", "(": ")"}
_DIRECTIONS = {"TD", "TB", "BT", "LR", "RL"}
#: Characters an unquoted label cannot contain. Verified against mermaid-cli: a pipe is read as an edge-label
#: separator and a bracket/brace opens a second node, both hard parse errors. Commas, colons and semicolons,
# which an earlier version flagged, parse fine — flagging them quoted every label and burned a repair round
# on diagrams that were already correct.
_RISKY_LABEL_CHARS = re.compile(r"[|()\[\]{}]")

# sequenceDiagram blocks that must be closed with `end`. An unbalanced one is a hard parse error in
# mermaid, and models produce it constantly when they nest an alt inside an alt.
_SEQ_BLOCK_OPENERS = {"alt", "loop", "opt", "par", "rect", "block"}


def _block_balance(text: str) -> tuple[int, list[int], int]:
    """Walk a sequence diagram and return (unclosed_blocks, opener_lines, stray_ends)."""
    stack: list[int] = []
    stray = 0
    for number, line in enumerate(text.splitlines(), start=1):
        head = line.strip().split(maxsplit=1)[0].lower() if line.strip() else ""
        if head in _SEQ_BLOCK_OPENERS:
            stack.append(number)
        elif head == "end":
            if stack:
                stack.pop()
            else:
                stray += 1
    return len(stack), stack, stray


def _label_is_risky(opener: str, label: str) -> bool:
    """True when an *unquoted* node label is likely to break the mermaid parser.

    Measured against mermaid-cli, not guessed: the characters that actually fail inside a label are a pipe
    (read as an edge-label separator) and any nested bracket or brace. Commas, colons and semicolons parse
    fine, so they are no longer flagged — quoting a label that was already valid costs a repair round and
    makes the QA report claim a fix that never happened. Quoting is still applied whenever a label carries a
    character that genuinely breaks the parse.
    """
    if not label or label.startswith('"') or '"' in label:
        return False
    return bool(_RISKY_LABEL_CHARS.search(label))


@dataclass
class MermaidReport:
    code: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def strip_fences(code: str) -> str:
    text = (code or "").strip()
    match = re.match(r"^```(?:mermaid|markdown|md)?\s*\n(?P<body>.*)\n?```\s*$", text, re.S)
    if match:
        text = match.group("body").strip()
    # Models sometimes emit several fenced blocks; keep everything that is not a fence line.
    lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
    return "\n".join(lines).strip()


#: The mermaid config `mmdc` is handed (CR-01). Mermaid defaults to ``htmlLabels: true`` for flowcharts,
#: which emits labels as ``<foreignObject>`` XHTML. Typst's SVG engine drops ``<foreignObject>`` entirely, so
#: every flowchart box in the PDF rendered blank while the HTML looked fine. With ``htmlLabels: false`` the
#: labels come out as native ``<text>`` elements — selectable PDF text, and visible geometry for the ink profile.
#: The spacing values match the reference renderer (`TFM_BA_GPT/.../typst_render.py`): tighter rank/node spacing
#: keeps a tall flowchart from growing past two extra pages once word-wrap is no longer done by CSS.
VECTOR_MERMAID_CONFIG: dict[str, Any] = {
    "htmlLabels": False,
    "flowchart": {"htmlLabels": False, "rankSpacing": 20, "nodeSpacing": 12},
}

#: A `%%{init: ...}%%` directive is *not* a comment: it is how a diagram sets its own orientation and theme.
#: `clean_mermaid` used to drop every line starting with `%%`, which threw those settings away.
_INIT_DIRECTIVE_RE = re.compile(r"^\s*%%\{.*\}\s*%%\s*$")


def _fix_semicolon_messages(text: str) -> str:
    """Rewrite semicolons inside a diagram's message text (ported from the reference Mermaid MCP).

    Mermaid reads `;` as a statement separator, so `PC-->>S: Open record; same actions allowed` parses as a
    message followed by a dangling statement and the whole render fails. Only lines whose text before the
    colon contains an arrow are touched, so `classDef` separators on a definition line survive.
    """
    out: list[str] = []
    for line in text.splitlines():
        head, colon, tail = line.partition(":")
        if colon and ";" in tail and re.search(r"->|>>|<-|\.\.", head):
            line = head + colon + tail.replace(";", ",")
        out.append(line)
    return "\n".join(out)


#: A node label longer than this gets wrapped. The trigger is deliberately higher than the wrap width:
#: with `htmlLabels: false` (see VECTOR_MERMAID_CONFIG) Mermaid no longer wraps labels with CSS, so an
#: unwrapped sentence turns into one enormous box that pushes the whole flowchart off the page. Wrapping
#: only long labels keeps short ones untouched and keeps the `.mmd` source byte-stable.
LABEL_WRAP_AT = 40
LABEL_WRAP_WIDTH = 28
_QUOTED_LABEL_RE = re.compile(r'(?P<open>[\[{(])"(?P<label>[^"]*)"(?P<close>[\]})])')
_PLAIN_LABEL_RE = re.compile(r'(?P<open>[\[{(])(?P<label>[^"()\[\]{}|>]*)(?P<close>[\]})])')


def _wrap_label(label: str) -> str:
    """Break one long label at word boundaries and rejoin with `<br/>`.

    Mermaid splits a label on `<br/>` into stacked tspans whether or not `htmlLabels` is on, so this is
    the deterministic replacement for the CSS word-wrap that `htmlLabels: false` turns off. An existing
    `<br/>` is respected: only a segment that is still too long gets split further.
    """
    segments = [part.strip() for part in re.split(r"<br\s*/?>", label) if part.strip()]
    if not segments or max(len(part) for part in segments) <= LABEL_WRAP_AT:
        return label
    wrapped: list[str] = []
    for segment in segments:
        current = ""
        for word in segment.split():
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > LABEL_WRAP_WIDTH:
                wrapped.append(current)
                current = word
            else:
                current = candidate
        if current:
            wrapped.append(current)
    return "<br/>".join(wrapped)


#: Every spelling of a Mermaid line break. `_wrap_label` splits on this pattern, so the prose-side inverse
#: below matches the same set: a short label never reaches the wrapper, and a model that writes `<br>` by
#: hand would otherwise carry its markup straight into a table cell.
LINE_BREAK_RE = re.compile(r"<br\s*/?>", re.I)


def unwrap_label(label: str) -> str:
    """Join a diagram label's line breaks back into one readable line of prose.

    The reader-facing inverse of :func:`_wrap_label`. The figure keeps its `<br/>` — Mermaid stacks a label
    on it, and the diagram is not to change — but everything the document *echoes* from the diagram (the
    swimlane rows, the canonical status model, the narrative) has to reach the reader as text. Without this
    the markup lands in the cells and, worse, in the one sentence the status model assembles without the
    table cell sanitizer. Whitespace runs the join leaves behind are collapsed; a label with no markup comes
    back unchanged. `openspec/changes/fix-diagram-label-markup-in-reader-text`.
    """
    return re.sub(r"\s+", " ", LINE_BREAK_RE.sub(" ", label)).strip()


def wrap_labels(code: str) -> str:
    """Wrap over-long node labels so a flowchart fits the page instead of growing one huge box."""
    if not any(len(line) > LABEL_WRAP_AT for line in code.splitlines()):
        return code

    def _fix(match: re.Match[str]) -> str:
        opener, close = match.group("open"), match.group("close")
        if _CLOSER_FOR.get(opener) != close:
            return match.group(0)
        label = (match.group("label") or "").strip()
        if not label:
            return match.group(0)
        new_label = _wrap_label(label)
        if new_label == label:
            return match.group(0)
        # A wrapped label carries `<br/>` markup, so it has to be quoted to survive the parser.
        safe = new_label.replace('"', "'")
        return f'{opener}"{safe}"{close}'

    text = _QUOTED_LABEL_RE.sub(_fix, code)
    return _PLAIN_LABEL_RE.sub(_fix, text)


def clean_mermaid(code: str) -> str:
    """Normalise whitespace, drop comments/emoji that break parsers, keep indentation."""
    cleaned: list[str] = []
    for raw in strip_fences(code).splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if _INIT_DIRECTIVE_RE.match(line):
            cleaned.append(line.strip())  # a real directive: orientation/theme, not a comment
            continue
        if line.lstrip().startswith("%%"):  # mermaid comments are fine but models emit junk there
            continue
        line = line.replace("\t", "    ")
        cleaned.append(line)
    return wrap_labels(_fix_semicolon_messages("\n".join(cleaned)).strip())


def validate_mermaid(code: str, *, max_nodes: int = 40) -> MermaidReport:
    """Static checks for the failure modes local models actually produce."""
    text = clean_mermaid(code)
    errors: list[str] = []
    warnings: list[str] = []

    if not text:
        return MermaidReport(code="", errors=["diagram is empty"])

    lines = text.splitlines()
    first = lines[0].strip()
    if not first.startswith(DIAGRAM_KEYWORDS):
        errors.append(f"first line must be a diagram type keyword ({', '.join(DIAGRAM_KEYWORDS[:5])} …); got '{first}'")
    elif len(lines) > 1:
        head = first.split()
        if head[0] in {"graph", "flowchart"} and len(head) < 2:
            errors.append(f"line 1: '{head[0]}' needs a direction — write '{head[0]} TD' (or LR/BT/RL)")
        elif head[0] in {"graph", "flowchart"} and head[1].upper() not in _DIRECTIONS:
            warnings.append(f"line 1: unknown direction '{head[1]}' — expected one of {'/'.join(sorted(_DIRECTIONS))}")

    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        for opener, closer in (("[", "]"), ("{", "}"), ("(", ")")):
            if stripped.count(opener) != stripped.count(closer):
                errors.append(f"line {number}: unbalanced '{opener}…{closer}' — {stripped[:70]}")
        if stripped.count('"') % 2:
            errors.append(f"line {number}: odd number of double quotes — {stripped[:70]}")

        for match in _NODE_DECL_RE.finditer(stripped):
            node_id = match.group("id")
            if node_id.lower() in RESERVED_IDS and match.group("open") in "[{(":
                errors.append(f"line {number}: '{node_id}' is a reserved Mermaid word, rename the node id")
            if re.match(r"^\d", node_id) and match.group("open") in "[{(":
                warnings.append(f"line {number}: numeric node id '{node_id}' can confuse some renderers")

        # Parentheses/commas inside an unquoted label are the classic parse error.
        for match in _UNQUOTED_RISKY_RE.finditer(stripped):
            label = (match.group("label") or "").strip()
            if _label_is_risky(match.group("open"), label):
                errors.append(
                    f"line {number}: unquoted label '{label[:40]}' is risky — "
                    f'wrap it in double quotes, e.g. A["{label[:40]}"]'
                )
                break

    if len(text.splitlines()) > 1 and not _ARROW_RE.search(text):
        warnings.append("no arrows found: the diagram has nodes but no connections")

    if first.startswith("sequenceDiagram"):
        unclosed, openers, stray = _block_balance(text)
        if unclosed:
            opener_lines = ", ".join(str(number) for number in openers)
            errors.append(
                f"sequenceDiagram has {unclosed} block(s) opened on line(s) {opener_lines} with no matching 'end'"
            )
        if stray:
            errors.append(f"sequenceDiagram has {stray} stray 'end' with no matching block opener")

    node_ids = {m.group("id") for m in _NODE_DECL_RE.finditer(text)} - RESERVED_IDS
    if len(node_ids) > max_nodes:
        warnings.append(f"{len(node_ids)} nodes — consider splitting the diagram (readability)")

    return MermaidReport(code=text, errors=errors, warnings=warnings)


def quote_risky_labels(code: str) -> str:
    """Best-effort auto-fix for the most common error class before asking a model to repair it."""
    fixed_lines: list[str] = []
    for line in clean_mermaid(code).splitlines():

        def _fix(match: re.Match[str]) -> str:
            label = (match.group("label") or "").strip()
            opener, closer = match.group("open"), match.group("close")
            if _CLOSER_FOR.get(opener) != closer or not _label_is_risky(opener, label):
                return match.group(0)
            safe = label.replace('"', "'")
            return f'{opener}"{safe}"{closer}'

        fixed_lines.append(_UNQUOTED_RISKY_RE.sub(_fix, line))
    return "\n".join(fixed_lines).strip()


def close_open_blocks(code: str) -> str:
    """Append the `end`s a sequenceDiagram is missing.

    Deterministic and safe: an unclosed block is always a parse error, and adding the closers at the end
    keeps every statement inside the block it was written in. A stray `end` cannot be fixed this way, so
    the code is returned unchanged in that case and the model gets asked to repair it.
    """
    text = clean_mermaid(code)
    unclosed, _, stray = _block_balance(text)
    if not text.startswith("sequenceDiagram") or unclosed == 0 or stray:
        return text
    return (text + "\n" + "end\n" * unclosed).rstrip()


def mermaid_cli() -> str | None:
    """Resolve ``mmdc``. npm on Windows installs both an extension-less script and a .cmd shim; only the
    shim is runnable via CreateProcess, so prefer it.

    Falls back to common npm global bin locations so the renderer works even when the npm bin directory
    is not on PATH (a frequent cause of "mermaid-cli not installed" on Windows boxes)."""
    import os
    import shutil

    found = shutil.which("mmdc.cmd") or shutil.which("mmdc")
    if found:
        return found

    # Common npm global bin locations (Windows + POSIX).
    candidates = []
    # npm sets the lowercase name, the capitalised spelling is the documented one, and os.environ is
    # case-sensitive on POSIX — so both spellings are checked rather than collapsed into one.
    npm_prefix = os.environ.get("npm_config_prefix") or os.environ.get("NPM_CONFIG_PREFIX")  # noqa: SIM112
    if npm_prefix:
        candidates.append(os.path.join(npm_prefix, "mmdc.cmd"))
        candidates.append(os.path.join(npm_prefix, "mmdc"))
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(os.path.join(appdata, "npm", "mmdc.cmd"))
        candidates.append(os.path.join(appdata, "npm", "mmdc"))
    home = os.path.expanduser("~")
    candidates.append(os.path.join(home, ".npm-global", "bin", "mmdc"))
    candidates.append(os.path.join(home, "AppData", "Roaming", "npm", "mmdc.cmd"))

    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def normalize_svg_root(svg_text: str, *, svg_id: str | None = None) -> str:
    """Give an mmdc SVG an explicit `width`/`height` and drop its `max-width` style.

    mmdc writes the root as `width=\"100%\"` with `style=\"max-width: 168px\"` and *no* `height`. Typst and the
    HTML frame both need a real intrinsic size to scale a diagram proportionally: a percentage width plus a
    stale `max-width` is what let a 648 x 2583 flowchart collapse to ~175 px in the HTML deliverable, and
    band crops inherit the mess (CR-02).
    """
    if "<svg" not in svg_text:
        return svg_text
    box = _svg_viewbox_root(svg_text)
    if not box:
        return svg_text
    _origin_x, _origin_y, width, height = box
    start, end = svg_text.find("<svg"), svg_text.find(">", svg_text.find("<svg"))
    if end < 0 or end < start:
        return svg_text
    root = svg_text[start:end]
    root = re.sub(r'\s+style="[^"]*max-width[^"]*"', "", root)
    root = re.sub(r'\bwidth="[^"]*"', f'width="{width}"', root)
    root = re.sub(r'\bheight="[^"]*"', f'height="{height}"', root)
    if 'width="' not in root:
        root = root.replace("<svg", f'<svg width="{width}" height="{height}"', 1)
    if svg_id:
        root = re.sub(r'\bid="[^"]*"', f'id="{svg_id}"', root, count=1)
    return svg_text[:start] + root + svg_text[end:]


def _svg_viewbox_root(svg_text: str) -> tuple[float, float, float, float] | None:
    """The root `<svg>`'s viewBox as (origin_x, origin_y, width, height), negative origins allowed."""
    start = svg_text.find("<svg")
    end = svg_text.find(">", start)
    if start < 0 or end < 0:
        return None
    match = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"', svg_text[start:end])
    if not match:
        return None
    origin_x, origin_y, width, height = (float(value) for value in match.groups())
    return (origin_x, origin_y, width, height) if width > 0 and height > 0 else None


#: A source node that carries a label (``A[text]``, ``A{decision?}``, ``A("actor")``). Only its presence
#: matters: it says the rendered SVG owes the reader some words.
_LABELLED_NODE_RE = re.compile(r"""[A-Za-z_][\w-]*\s*[\[{(]""")


def render_svg_local(
    code: str,
    working_dir: Path,
    *,
    timeout: float = 120.0,
    want_png: bool = False,
    svg_id: str | None = None,
) -> tuple[str | None, bytes | None, str | None]:
    """Render with the local mermaid CLI -> ``(svg, png, error)``.

    No network, no third party: the diagram never leaves the machine. Returns (None, None, reason) when
    ``mmdc`` is not installed, which is the normal case and is not an error for the pipeline.

    ``-b`` in mermaid-cli is *background colour*, not a second output file, so the PNG needs its own
    invocation. It is opt-in because each call spins up a headless browser; the PDF and HTML deliverables
    only need the SVG.

    Three flags carry the fix for the blank-label PDF (CR-01) and the bloated HTML (a nit):
      * ``-c`` hands Mermaid :data:`VECTOR_MERMAID_CONFIG`, so labels become ``<text>`` instead of
        ``<foreignObject>`` — Typst drops ``<foreignObject>``, which is why every flowchart box was blank.
      * ``-I`` gives each diagram its own root id, so the ``#id`` rules inside each SVG's ``<style>`` block
        cannot collide when several diagrams share one HTML page.
      * ``--no-font-embed`` stops mmdc inlining a base64 WOFF2 per diagram; three diagrams were worth ~360 KB
        of duplicated font data in ``deliverable.html``.
    """
    binary = mermaid_cli()
    if not binary:
        return None, None, "mermaid-cli (mmdc) not installed"

    import subprocess

    working_dir.mkdir(parents=True, exist_ok=True)
    source = working_dir / "diagram.mmd"
    svg_path = working_dir / "diagram.svg"
    png_path = working_dir / "diagram.png"
    config_path = working_dir / "mermaid-config.json"
    source.write_text(clean_mermaid(code), encoding="utf-8")
    config_path.write_text(json.dumps(VECTOR_MERMAID_CONFIG), encoding="utf-8")
    command = [binary, "-i", str(source), "-o", str(svg_path), "-c", str(config_path), "-q", "--no-font-embed"]
    if svg_id:
        command += ["-I", svg_id]
    # Second attempt on the observed load flake, which shows up in two shapes. mermaid-cli exits 0, writes
    # nothing at all (measured on a 3-hour chained run; the same source renders fine seconds later), or —
    # the meaner one — it writes an SVG whose boxes and edges are drawn but whose words are gone. The
    # QA gate counts `<text>` nodes exactly because that second shape is the blank-box PDF this whole
    # path exists to prevent (CR-01), so a label-less SVG is treated here as a failed render and the
    # same source is tried again. A source that names no labelled node is accepted as-is: nothing was
    # dropped, so there is nothing to retry, and a repeated headless-browser launch would be pure cost.
    labelled = _LABELLED_NODE_RE.search(clean_mermaid(code))
    svg: str | None = None
    error = ""
    for _attempt in range(2):
        svg_path.unlink(missing_ok=True)
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                stdin=subprocess.DEVNULL,
            )
        except Exception as exc:  # noqa: BLE001 - a missing/hung renderer must not fail the run
            return None, None, f"mermaid-cli failed: {type(exc).__name__}: {exc}"
        if result.returncode == 0 and svg_path.exists():
            candidate = svg_path.read_text(encoding="utf-8", errors="replace")
            if labelled and "<text" not in candidate:
                error = "mermaid-cli wrote an SVG with no text labels"
                continue
            svg = candidate
            break
        error = (result.stderr or result.stdout or "mermaid-cli produced no SVG").strip()[:300]
    if svg is None:
        return None, None, error

    png: bytes | None = None
    if want_png:
        try:
            png_result = subprocess.run(
                [binary, "-i", str(source), "-o", str(png_path), "-c", str(config_path), "-q"],
                capture_output=True,
                text=True,
                timeout=timeout,
                stdin=subprocess.DEVNULL,
            )
            if png_result.returncode == 0 and png_path.exists():
                png = png_path.read_bytes()
        except Exception:  # noqa: BLE001 - the PNG is a bonus; the SVG is the deliverable
            png = None
    return normalize_svg_root(svg, svg_id=svg_id), png, None


async def render_svg(code: str, endpoint: str | None, *, timeout: float = 20.0) -> tuple[str | None, str | None]:
    """Render via kroki-compatible endpoint → ``(svg_or_None, error_or_None)``.

    Returns ``(None, None)`` when no endpoint is configured (the browser renders instead). Only call this with
    content you are willing to send to that host.
    """
    if not endpoint:
        return None, None
    import httpx

    text = clean_mermaid(code)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{endpoint.rstrip('/')}/mermaid/svg",
                content=text.encode("utf-8"),
                headers={"content-type": "text/plain"},
            )
    except Exception as exc:  # noqa: BLE001 — offline is normal here
        return None, f"renderer unreachable: {type(exc).__name__}: {exc}"

    if response.status_code >= 400:
        detail = response.text[:300].replace("\n", " ")
        return None, f"renderer rejected the diagram (HTTP {response.status_code}): {detail}"
    body = response.text
    if "<svg" not in body.lower():
        return None, "renderer returned a non-SVG payload"
    return body, None
