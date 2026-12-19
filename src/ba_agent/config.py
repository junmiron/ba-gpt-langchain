"""Configuration: ``config.yaml`` + environment overrides, validated with pydantic.

Precedence (lowest → highest): dataclass defaults → ``config.yaml`` → ``.env`` → real env vars.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

log = logging.getLogger(__name__)


def configure_logging(config: AppConfig | None = None, level: str = "INFO") -> None:
    """Put the library loggers on one handler: console for a human watching, a file for post-mortems.

    Nothing else in the project calls `basicConfig`, so without this every `log.warning` goes to
    stderr with no timestamp and no trace afterwards — which is exactly what you need when a run
    failed an hour ago and you are trying to work out why.
    """
    config = config or get_config()
    root = logging.getLogger()
    if getattr(root, "_ba_agent_configured", False):
        return

    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    formatter = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(formatter)
    root.addHandler(console)

    log_file = config._abs(config.paths.logs_dir) / "ba_agent.log"
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3)
    except Exception:  # noqa: BLE001 - an unwritable log dir must not stop the run
        file_handler = None
    if file_handler is not None:
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    root._ba_agent_configured = True  # type: ignore[attr-defined]


# --------------------------------------------------------------------------- paths


def _find_project_root() -> Path:
    """Project root = the folder holding ``pyproject.toml``/``config.yaml`` above this file."""
    here = Path(__file__).resolve()
    for candidate in [here.parent.parent.parent, *here.parents]:
        if (candidate / "config.yaml").exists() or (candidate / "pyproject.toml").exists():
            return candidate
    return Path.cwd()


PROJECT_ROOT = _find_project_root()


def load_dotenv(path: Path) -> None:
    """Minimal ``.env`` loader (no dependency); never overrides real environment variables."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


# --------------------------------------------------------------------------- sections


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8765
    # Comma separated list, or ["*"]. The app is local-first; keep CORS tight by default.
    cors_origins: list[str] = Field(default_factory=lambda: ["http://127.0.0.1:8765", "http://localhost:8765"])
    #: Optional bearer token. Empty (the default) means no auth — correct for a localhost-only tool.
    #: Set it (or BA_AGENT_TOKEN) the moment the server is reachable from anything other than your own machine.
    auth_token: str = ""

    @field_validator("auth_token")
    @classmethod
    def _reject_weak_token(cls, value: str) -> str:
        value = value.strip()
        if value and len(value) < 16:
            raise ValueError("server.auth_token must be at least 16 characters, or empty to disable auth")
        return value


class LMStudioConfig(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    base_url: str = "http://127.0.0.1:1234/v1"
    admin_url: str = "http://127.0.0.1:1234/api/v0"
    api_key: str = "lm-studio"
    request_timeout_s: float = 600.0
    connect_timeout_s: float = 10.0
    max_concurrency: int = 1
    default_model: str | None = None
    embedding_model: str | None = "text-embedding-nomic-embed-text-v1.5"
    # auto | json_schema | function_calling | prompt
    structured_output_method: str = "auto"
    #: Explicit rung order for this profile, e.g. ["json_schema", "prompt"]. Empty = probe the model.
    structured_output_rungs: list[str] = Field(default_factory=list)
    max_retries: int = 2
    #: A batched tool call on a local Qwen gets truncated mid-payload, so the AutoGen reference
    # implementation turns parallel tool calls off on both local lanes.
    parallel_tool_calls: bool = False

    @field_validator("structured_output_rungs")
    @classmethod
    def _normalise_rungs(cls, value: list[str]) -> list[str]:
        allowed = {"json_schema", "function_calling", "prompt"}
        return [rung.strip().lower() for rung in value if rung.strip().lower() in allowed]

    @field_validator("base_url", "admin_url")
    @classmethod
    def _strip_slash(cls, v: str) -> str:
        return v.rstrip("/")


class StrataConfig(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    base_url: str = "http://127.0.0.1:47831/v1"  # local Strata server (no key required)
    api_key: str = "strata"  # placeholder; never a real credential
    # Read timeout per chunk, not total wall time. Kept tight because a hung generation costs this
    # whole value for every attempt the ladder makes.
    request_timeout_s: float = 120.0
    connect_timeout_s: float = 10.0
    max_concurrency: int = 1
    #: Unset by default: `resolve_model` asks the backend what it serves (`GET /v1/models`) rather than baking one
    #: operator's id into the code. A pinned id that the instance has not loaded fails every lane that falls
    #: through to the provider default — the state this file used to ship with `q2_0`.
    default_model: str | None = None
    embedding_model: str | None = None  # no embeddings served -> BM25-only retrieval
    # auto | json_schema | function_calling | prompt
    structured_output_method: str = "auto"
    #: Explicit rung order for this profile, e.g. ["json_schema", "prompt"]. Empty = probe the model.
    structured_output_rungs: list[str] = Field(default_factory=list)
    max_retries: int = 2
    #: Local Qwen lanes spend most of the budget on reasoning before the first tool call; letting the
    # backend batch tool calls in parallel truncates the payload mid-call and the tool never runs.
    # The AutoGen reference implementation sets this to false for both local lanes.
    parallel_tool_calls: bool = False

    @field_validator("structured_output_rungs")
    @classmethod
    def _normalise_rungs(cls, value: list[str]) -> list[str]:
        allowed = {"json_schema", "function_calling", "prompt"}
        return [rung.strip().lower() for rung in value if rung.strip().lower() in allowed]

    @field_validator("base_url")
    @classmethod
    def _strip_slash(cls, v: str) -> str:
        return v.rstrip("/")


class RoleParams(BaseModel):
    model: str | None = None
    temperature: float = 0.4
    max_output_tokens: int | None = None
    # Extra context tokens this role may use on top of the shared ledger digest.
    context_budget: int = 3_000


# Writer caps are generous on purpose: thinking models (e.g. Qwen3 via LM Studio) spend thousands of tokens
# on internal reasoning before any visible output, so a small cap starves them into an empty section.
# If a capped call still returns nothing visible the gateway retries once without a cap (see models.py).
def _default_roles() -> dict[str, RoleParams]:
    return {
        "plan": RoleParams(temperature=0.2),
        "interview": RoleParams(temperature=0.6),
        "triage": RoleParams(temperature=0.1),
        "summary": RoleParams(temperature=0.3),
        "writer": RoleParams(temperature=0.4, max_output_tokens=16384),
        "use_cases": RoleParams(temperature=0.5, max_output_tokens=16384),
        "glossary": RoleParams(temperature=0.3),
        "critic": RoleParams(temperature=0.1),
        "diagrammer": RoleParams(temperature=0.3),
        "mermaid_reviewer": RoleParams(temperature=0.1),
        "human": RoleParams(temperature=0.2),
        # The sign-off lane. `model` stays None in every shipped profile: an approval gate always waits for a
        # real sponsor unless a session explicitly sets `model_overrides["approver"]`, which only the e2e
        # harness does (scripts/e2e_lmstudio.py --simulate-approval). The product never approves itself.
        "approver": RoleParams(temperature=0.3),
    }


class InterviewConfig(BaseModel):
    # WP2 (phase 3): 2 -> 3, with the evidence comment in config.yaml; 10 x 3 + 2 x 5 stays under the
    # max_total_questions stall ceiling.
    max_questions_per_subject: int = 3
    min_subjects: int = 4
    max_subjects: int = 10
    max_gap_rounds: int = 2
    max_gap_questions_per_round: int = 5  # WP4: see config.yaml
    # Ceiling on "request changes" at the approval gate, so summary ⇄ approval cannot ping-pong forever.
    max_summary_rejections: int = 2
    # Hard ceiling on interview questions so a run can never stall.
    max_total_questions: int = 40
    # Transcript ingestion (Phase 3): how much of an uploaded transcript the engine will triage, and how
    # much evidence a subject needs before the transcript counts as having answered it. Evidence is counted
    # as (excerpt x distinct subject term) pairs, so a single rich chunk can cover a subject.
    max_transcript_chunks: int = 24
    transcript_chunk_chars: int = 1200
    subject_coverage_threshold: int = 2


class ReviewConfig(BaseModel):
    #: 3, not 2: the critic sees whole sections under one budget, which on a measured 32,109-character / 17
    #: section spec is 10 sections a round and 15/17 across two rounds. A third round closes the last two
    #: (measured 17/17) for two more model calls. This is also the cap of the single post-draft loop — the
    #: separate confirmation pass that used to run after it is retired (design D3, option A), so the rounds
    #: that remain have to be enough to drain what the linter found.
    max_review_rounds: int = 3
    #: Anti-infinite-loop cap for the machine-only remediation loop that runs after EVERY human loop has
    #: closed (change `machine-review-loop-and-swimlane-attribution`, design D4). Owner ruling, 2026-12-02:
    #: interview and review question budgets protect the human's attention and stay as they are; once the
    #: questioning is done the system "should be able to do as many review and fix loops as possible if the
    #: information exist, a cap can be set up to avoid infinite loop but should it be high". 12 is that high
    #: cap; the everyday exit is the no-progress stop, not this number. Config-only in v1: deliberately
    #: absent from the BA_* overrides map and the settings UI, so SETTABLE/BOUNDS/app.js parity are untouched.
    machine_rounds: int = Field(default=12, ge=1, le=50)
    min_functional_requirements: int = 5
    require_acceptance_criteria: bool = True
    #: The single post-assembly gate (docs/designs/2026-11-30-post-leg-defect-fixes.md): after the diagram
    #: phase, before deliver — derived-story confirm/discard, the final pass's fix register, and the blocker
    #: findings that hold delivery. Off = the diagram phase goes straight to deliver, the legacy path.
    final_gate: bool = True


class FinalPassConfig(BaseModel):
    #: The read-only final pass over the assembled markdown (R5). Off = the gate still runs with story
    #: decisions and lint findings; only the one LLM call is skipped, and the "final: pass not run"
    #: gate marker is not booked (the pass was never promised when disabled).
    enabled: bool = True


class ConsistencyCheckConfig(BaseModel):
    """Consistency-review flags (OpenSpec change ``add-consistency-check-review``, slice 1).

    Defaults preserve current behaviour exactly: the Mode 3 post-edit report is the only producer in
    slice 1 and runs only when BOTH ``enabled`` and ``mode3_post_edit`` are true. Mode 2 lands in
    OpenSpec change ``add-mode2-final-gate-advisory``: the final-gate advisory runs only when BOTH
    ``enabled`` and ``mode2_final_gate`` are true. The Mode 1/4 flags and their budgets belong to
    the later changes named in the design's phased order — this section grows one mode per change,
    because the config audit (``config_audit.py``) fails on a knob nothing reads yet. Like
    ``review.machine_rounds`` this section is config-only: deliberately absent from the BA_*
    overrides map, the SETTABLE knobs and the settings UI, so the UI/config parity surfaces are
    untouched.
    """

    enabled: bool = False
    mode3_post_edit: bool = False
    mode2_final_gate: bool = False


class CoverageConfig(BaseModel):
    """What a finished register should hold, kept separate from the hard floors that block a run.

    The phase-3 arms landed 5 functional / 2 non-functional / 2 metrics rows and no lint said how far short of the
    reference deliverable that was (`docs/baseline/09` §2). These floors name the gap. They are configured numbers
    rather than constants so a genuinely small project is not failed by the tool, and they warn by default because
    `review.min_functional_requirements: 5` is the value that blocks (`design.md` decision 5): jumping straight to a
    blocking 25 would make ordinary runs unusable. Set the floors to 0 to switch the reports off entirely.
    """

    # Re-based 2026-12-02 (candidate A, docs/baseline/11-floors-and-provenance.md §4) from the
    # 20 post-floor substantive sessions in docs/baseline/10-floor-reachability-all.json: volume floors
    # at the observed median, nfr_categories kept as a breadth gate. The previous 25/12/5/8 cleared
    # 2 distinct sessions / blocked 9 of 11 finished post-floor legs.
    min_functional: int = 17
    min_non_functional: int = 10
    #: Reporting (KPI-) rows the metrics section needs to have anything measurable in it.
    min_metrics: int = 2
    #: How many of the 19 NFR categories the reference catalogue lists a run should touch.
    min_nfr_categories: int = 7
    #: False: a shortfall is a `warning` finding for the stakeholder. True: it is a sign-off `blocker`.
    enforce_targets: bool = False


class DiagramConfig(BaseModel):
    authoring: Literal["mermaid", "ir"] = "mermaid"
    max_revision_rounds: int = 1
    max_diagrams: int = 3
    # Optional external renderer/parser (e.g. https://kroki.io) used as an extra syntax check and to
    # produce an SVG for the deliverable bundle. OFF by default: it would send your specification to a
    # third party. Rendering failures never block the pipeline — the browser renders mermaid locally.
    validator_url: str | None = None
    #: Render SVG/PNG for the PDF deliverable with the local mermaid-cli (`mmdc`) instead of a remote
    #: endpoint. Requires Node + mermaid-cli on PATH; silently skipped when absent.
    local_renderer: bool = True
    render_timeout_seconds: float = 120.0
    #: Also emit a raster PNG next to each SVG. Costs a second headless-browser render per diagram, so it
    #: is off unless a stakeholder actually wants the bitmap.
    emit_png: bool = False
    #: Ask the model to re-read a diagram the syntax validator already accepts. Off by default: the reviewer's
    #: only fixable finding on a valid diagram is style, and the two calls cost ~2 of 98 model calls on the
    #: measured live run. Turn it on when you want a semantic check that the picture matches section 7.
    semantic_review: bool = False


class PrototypeConfig(BaseModel):
    """On-demand interactive prototype generation and rendering configuration (invocation is opt-in)."""

    skin: Literal["wireframe", "plain"] = "wireframe"
    max_screens: int = Field(default=12, ge=1, le=20)
    max_fix_rounds: int = Field(default=2, ge=0, le=2)
    review: bool = False


class KnowledgeConfig(BaseModel):
    docs_dir: str = "data"
    #: A chunk_size of 0 (or a negative one) makes the packer append empty blocks forever, so the bounds
    #: are enforced here rather than relying on the UI's BOUNDS table — config.yaml and env are also input.
    chunk_size: int = Field(default=900, ge=100, le=8000)
    chunk_overlap: int = Field(default=140, ge=0, le=2000)
    #: Chunk on markdown headings (langchain-text-splitters). Falls back to paragraph packing if the
    #: optional dependency is missing.
    heading_aware: bool = True
    top_k: int = 6
    #: **Deprecated alias of `min_cosine`.** It used to gate the *fused* score, where a reciprocal-rank sum
    #: tops out near 1/60 and a 0.05 floor let everything through; the vector leg now reads `min_cosine` and
    #: falls back to this only when `min_cosine` is set to 0. Kept so old `config.yaml` files still load.
    min_score: float = Field(default=0.05, description="Deprecated alias of min_cosine for the vector leg.")
    #: The pinned corpus (design WP1): a hash manifest of documents every project must be able to retrieve,
    #: shipped in the repo. `ensure_pinned_corpus()` indexes the sources it lists — never the directory, which
    #: would also index the manifest and the unavailable-link record.
    corpus_manifest: str = "corpus/manifest.json"
    #: The NFR category checklist the coverage floors count against (task 4.3 generates it from the pinned NFR
    #: family). Listed in the manifest under `checklists`, never indexed: the retrieval baseline stays 21 sources /
    #: 594 chunks, and a checklist is a measuring stick, not content to retrieve.
    nfr_checklist: str = "corpus/nfr_categories.yaml"
    # WP2/WP4 (phase 3): retrieval for the side that supplies facts and finds holes.
    # Sized per prompt because the answers they feed measured 139-299 characters (docs/baseline/08 §3).
    knowledge_block_chars_gaps: int = 1600
    knowledge_block_chars_critic: int = 1200
    #: Corpus block for the review-family machine passes — the final pass and the remediation rounds
    #: (change `machine-review-loop-and-swimlane-attribution`, design D5). Owner ruling 2026-12-02: the
    #: post-interview machine loops "should have ALL the information collected available including the RAG".
    knowledge_block_chars_review: int = 1200
    #: WP1 precondition: `advance()` refuses to plan an interview while the pinned corpus is not in the
    #: index. The measured state before this phase was a live run that indexed 1 document / 281 bytes and
    #: asked 26 questions against it (docs/baseline/03-corpus-and-quality-gap.md). The rule is on the
    #: *index*, not on the vectors: `local-embed` is an optional extra, so BM25-only retrieval over the real
    #: corpus is a reported degrade, not a halt. Set false only to run deliberately without the corpus.
    require_corpus: bool = True
    embed_batch_size: int = 16
    #: Where the knowledge base's vectors come from (see `ba_agent.embeddings`). `local_onnx` computes them on
    #: CPU with fastembed/ONNX and needs no model loaded in an inference slot; `gateway` uses the active
    #: profile's `embedding_model`; `auto` prefers local when `fastembed` is importable. `off` is BM25-only.
    #: A missing producer never silently becomes another one: `status()` reports which was chosen and why not.
    embedding_provider: Literal["auto", "local_onnx", "gateway", "off"] = "auto"
    #: The fastembed model id for the local path. Measured pick on the pinned corpus: MRR@10 0.869 for
    #: `nomic-ai/nomic-embed-text-v1.5` (768-dim, 0.52 GB, 21.7 s per 191 chunks on CPU) and 0.851 for
    #: `sentence-transformers/all-MiniLM-L6-v2` (384-dim, 0.09 GB, 3.8 s).
    local_embedding_model: str = "nomic-ai/nomic-embed-text-v1.5"
    #: Cosine floor for the vector leg. `min_score: 0.05` was inert under reciprocal-rank fusion (the fused
    #: score tops out near 1/60), so the vector side gets a threshold with a meaning.
    min_cosine: float = 0.35
    #: Per-leg weights in reciprocal-rank fusion (`w / (60 + rank)`). The design proposed dense-first (1.5/1.0)
    #: because fusion measured *below* dense on the pre-fix corpus (0.789 vs 0.869 MRR@10 over 191 chunks). That
    #: premise is gone: with the chunking fixed, fusion beats **both** single legs at every chunk size
    #: (900: fused 0.565 vs dense 0.541 vs BM25 0.511; 700: 0.627 vs 0.547 vs 0.521; 500: 0.613 vs 0.550 vs
    #: 0.490 — `scripts/corpus_audit.py`, table in `docs/baseline/07-corpus-indexed-measurement.md`), and at the
    #: two sizes with the best recall 1/1 is at least as good as 1.5/1. Equal weights ship; the knobs stay
    #: because the audit sweep exists to change them with evidence.
    fusion_weight_dense: float = Field(default=1.0, ge=0.0, le=5.0)
    fusion_weight_lexical: float = Field(default=1.0, ge=0.0, le=5.0)


class RefinerConfig(BaseModel):
    """Idea-refiner settings (change add-idea-refiner-dialogue, design Decision 9). Default off.

    The ``refiner`` section in ``config.yaml`` mirrors these defaults (``mode: "off"``), because the
    config audit requires every AppConfig section to appear there; with mode off nothing changes at
    runtime. Per owner D4, live legs still enable the refiner through leg-local config copies + the
    BA_REFINER_MODE env var, never by editing the repo config at run time.
    """

    #: off = the refiner never runs (default); auto = triage/readiness decides (a ready brief offers
    #: to skip, a faint one refines); always = the refiner engages even for a ready brief (design
    #: Decision 2). The BA_REFINER_MODE caster validates the same set: the _ENV_MAP loop setattr's
    #: after model_validate (config.py:554-573), so pydantic does not re-validate an env value.
    mode: Literal["off", "auto", "always"] = "off"
    #: Cap on the refiner's open questions; bounds the dialogue loop (design Decision 5).
    max_questions: int = Field(default=8, ge=1)
    #: Critic lenses the objection loop uses (design Decision 7). Each entry is validated against the
    #: IR ``Lens`` set — imported lazily inside the validator so config.py keeps its standalone, light
    #: import profile. Default mirrors R3's DEFAULT_LENSES (idea_refiner_critics.py); a unit test pins
    #: the two together. ``ideal_outcome`` is critiqued only when explicitly included.
    lenses: list[str] = Field(default_factory=lambda: ["need", "value", "scope", "constraints", "adoption"])

    @field_validator("lenses")
    @classmethod
    def _lenses_are_known(cls, value: list[str]) -> list[str]:
        from typing import get_args

        from .idea_brief import Lens

        known = set(get_args(Lens))
        bad = [item for item in value if item not in known]
        if bad:
            raise ValueError(f"unknown refiner lens {bad}; allowed: {sorted(known)}")
        return value


class PathsConfig(BaseModel):
    state_dir: str = "state"
    outputs_dir: str = "outputs"
    logs_dir: str = "logs"
    prompts_dir: str = "prompts"


class AppConfig(BaseModel):
    server: ServerConfig = Field(default_factory=ServerConfig)
    # Which backend the agents talk to: lmstudio | strata.
    # Strata is the shipped default because it is the lane the AutoGen version runs on (q2_0 on the 5090),
    # so an out-of-the-box run here exercises the same model as the reference implementation.
    provider: str = "strata"
    lmstudio: LMStudioConfig = Field(default_factory=LMStudioConfig)
    strata: StrataConfig = Field(default_factory=StrataConfig)
    roles: dict[str, RoleParams] = Field(default_factory=_default_roles)
    interview: InterviewConfig = Field(default_factory=InterviewConfig)
    review: ReviewConfig = Field(default_factory=ReviewConfig)
    final_pass: FinalPassConfig = Field(default_factory=FinalPassConfig)
    consistency_check: ConsistencyCheckConfig = Field(default_factory=ConsistencyCheckConfig)
    coverage: CoverageConfig = Field(default_factory=CoverageConfig)
    diagram: DiagramConfig = Field(default_factory=DiagramConfig)
    prototype: PrototypeConfig = Field(default_factory=PrototypeConfig)
    knowledge: KnowledgeConfig = Field(default_factory=KnowledgeConfig)
    refiner: RefinerConfig = Field(default_factory=RefinerConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    root: Path = PROJECT_ROOT

    # -- helpers -------------------------------------------------------------

    @field_validator("provider")
    @classmethod
    def _known_provider(cls, v: str) -> str:
        v = (v or "strata").strip().lower()
        if v not in ("lmstudio", "strata"):
            raise ValueError(f"provider must be 'lmstudio' or 'strata', got {v!r}")
        return v

    @property
    def active_profile(self) -> LMStudioConfig | StrataConfig:
        """The model profile the gateway actually uses."""
        return self.strata if self.provider == "strata" else self.lmstudio

    def role(self, name: str) -> RoleParams:
        return self.roles.get(name) or RoleParams()

    @property
    def db_path(self) -> Path:
        return self._abs(self.paths.state_dir) / "ba_agent.db"

    def _abs(self, value: str) -> Path:
        p = Path(value).expanduser()
        return p if p.is_absolute() else (self.root / p)

    @property
    def outputs_root(self) -> Path:
        return self._abs(self.paths.outputs_dir)

    def session_dir(self, session_id: str) -> Path:
        """Where a session's artefacts live. Does **not** create the directory."""
        return self.outputs_root / session_id

    def out_dir(self, session_id: str) -> Path:
        d = self.session_dir(session_id)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def ensure_dirs(self) -> None:
        for value in (
            self.paths.state_dir,
            self.paths.outputs_dir,
            self.paths.logs_dir,
            self.knowledge.docs_dir,
            "uploads",
        ):
            self._abs(value).mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- loading


def _cast_refiner_mode(value: str) -> str:
    """BA_REFINER_MODE caster: the _ENV_MAP loop setattr's after model_validate (config.py:554-573),
    so pydantic does not re-validate an env-injected mode. Validate against the same set as
    RefinerConfig.mode here; the loader catches the ValueError and logs "ignoring …" (:558-571)."""
    v = (value or "").strip().lower()
    if v not in ("off", "auto", "always"):
        raise ValueError(f"BA_REFINER_MODE must be 'off', 'auto' or 'always', got {value!r}")
    return v


_ENV_MAP: dict[str, tuple[str | None, str, Callable[[str], Any]]] = {
    "BA_HOST": ("server", "host", str),
    "BA_PORT": ("server", "port", int),
    "BA_CORS_ORIGINS": ("server", "cors_origins", lambda v: [x.strip() for x in v.split(",") if x.strip()]),
    "LMSTUDIO_BASE_URL": ("lmstudio", "base_url", str),
    "LMSTUDIO_ADMIN_URL": ("lmstudio", "admin_url", str),
    "LMSTUDIO_API_KEY": ("lmstudio", "api_key", str),
    "BA_MODEL": ("lmstudio", "default_model", str),
    "BA_EMBEDDING_MODEL": ("lmstudio", "embedding_model", str),
    "BA_STRUCTURED_METHOD": ("lmstudio", "structured_output_method", str),
    "BA_STRUCTURED_RUNGS": (
        "lmstudio",
        "structured_output_rungs",
        lambda value: [rung.strip() for rung in value.split(",") if rung.strip()],
    ),
    "BA_MAX_CONCURRENCY": ("lmstudio", "max_concurrency", int),
    "BA_REQUEST_TIMEOUT_S": ("lmstudio", "request_timeout_s", float),
    "BA_PROVIDER": (None, "provider", str),
    "STRATA_BASE_URL": ("strata", "base_url", str),
    "STRATA_MODEL": ("strata", "default_model", str),
    # LEG-F2 (leg ba-20261204-060703): BA_REQUEST_TIMEOUT_S reaches only lmstudio, so a strata
    # leg could not raise its per-chunk read timeout without editing YAML.
    "STRATA_REQUEST_TIMEOUT_S": ("strata", "request_timeout_s", float),
    "STRATA_STRUCTURED_RUNGS": (
        "strata",
        "structured_output_rungs",
        lambda value: [rung.strip() for rung in value.split(",") if rung.strip()],
    ),
    "BA_MAX_QUESTIONS_PER_SUBJECT": ("interview", "max_questions_per_subject", int),
    "BA_MAX_GAP_ROUNDS": ("interview", "max_gap_rounds", int),
    "BA_MAX_SUMMARY_REJECTIONS": ("interview", "max_summary_rejections", int),
    "BA_MAX_REVIEW_ROUNDS": ("review", "max_review_rounds", int),
    "BA_REFINER_MODE": ("refiner", "mode", _cast_refiner_mode),
    "BA_KROKI_URL": ("diagram", "validator_url", str),
    "BA_AGENT_TOKEN": ("server", "auth_token", str),
}


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load configuration from YAML + env. A missing DEFAULT file is fine; an unresolvable
    BA_CONFIG is not (LEG-F1: a live leg silently ran on defaults because git-bash hands the
    POSIX path un-converted — `/d/Code/...` is not a Windows path — and the old code read that
    as "no file, use defaults")."""
    load_dotenv(PROJECT_ROOT / ".env")

    raw: dict[str, Any] = {}
    env_cfg = os.environ.get("BA_CONFIG") if path is None else None
    cfg_path = Path(path) if path is not None else Path(env_cfg or PROJECT_ROOT / "config.yaml")
    # LEG-F1 + #31 F31-2: ANY named config - env-set or passed explicitly - must resolve, or the
    # caller gets defaults silently and every number measured afterwards describes the wrong run.
    # Only the implicit DEFAULT file may be absent ("defaults are usable").
    if (env_cfg is not None or path is not None) and not cfg_path.exists():
        origin = f" (from BA_CONFIG={env_cfg!r})" if env_cfg else ""
        raise FileNotFoundError(
            f"config file {cfg_path}{origin} does not exist. From git-bash/MSYS shells paths reach "
            "native Windows python un-converted (e.g. /d/Code/...); use a native D:/... path or "
            'BA_CONFIG="$(cygpath -w path/to/config.yaml)".'
        )
    if cfg_path.exists():
        try:
            text = cfg_path.read_text(encoding="utf-8")
        except (IsADirectoryError, PermissionError, UnicodeDecodeError) as exc:
            raise ValueError(f"config path {cfg_path} is not a readable UTF-8 file: {exc}") from exc
        try:
            loaded = yaml.safe_load(text) or {}
        except yaml.YAMLError as exc:
            raise ValueError(f"{cfg_path} is not valid YAML: {exc}") from exc
        if not isinstance(loaded, dict):
            raise ValueError(f"{cfg_path} must contain a YAML mapping")
        raw = loaded

    raw.pop("root", None)
    # Merge role defaults with whatever the file provides.
    roles_raw = raw.get("roles") or {}
    merged_roles = _default_roles()
    for name, params in roles_raw.items():
        base = merged_roles.get(name, RoleParams())
        if isinstance(params, dict):
            merged_roles[name] = base.model_copy(update=params)
        elif params is None:
            merged_roles[name] = base
        else:  # `writer: qwen3-32b` shorthand → just a model override
            merged_roles[name] = base.model_copy(update={"model": str(params)})
    raw["roles"] = merged_roles

    cfg = AppConfig.model_validate(raw)
    if cfg.root != PROJECT_ROOT:  # keep resolved root stable when config lives elsewhere
        cfg.root = PROJECT_ROOT

    for env_key, (section, field_name, caster) in _ENV_MAP.items():
        value = os.environ.get(env_key)
        if value in (None, ""):
            continue
        try:
            cast_value = caster(value)
        except (TypeError, ValueError) as exc:
            # A typo in an environment variable silently falling back to config.yaml is the hardest
            # kind of misconfiguration to spot, so name the key that was ignored.
            log.warning(
                "ignoring %s=%r for %s.%s: %s",
                env_key,
                value,
                section or "config",
                field_name,
                exc,
            )
            continue
        section_obj = cfg if section is None else getattr(cfg, section)
        setattr(section_obj, field_name, cast_value)

    cfg.ensure_dirs()
    return cfg


_config: AppConfig | None = None


def get_config(reload: bool = False) -> AppConfig:
    global _config
    if _config is None or reload:
        _config = load_config()
    return _config
