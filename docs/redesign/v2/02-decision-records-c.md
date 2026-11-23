# Phase 2 spike C — decision records (items 10–11)

Scope of this file: the memory layer (DR-10) and the soul/constitution question (DR-11). Spikes A and
B write their own records; the synthesis card merges all three.

## Record template (identical for every record here)

```
DR-nnn — <the question, phrased so it can be answered yes/no or A/B/C>
Status: ACCEPTED | OPEN | PARKED (with the blocker named)
Evidence: measured facts from this repo, cited to file:line or to a Phase 0/1 finding (F-xx)
Options: each candidate, with the reason it was chosen or rejected
Decision: one sentence
Consequences: what becomes possible, what becomes a burden
Reopen trigger: the observation that forces this record to be written again
```

**Verdict rule.** A store is justified only when all three are true:

1. **Retrieval shape.** The question asked of the knowledge actually needs similarity, multi-hop
   traversal, or filtered lookup. If the answer is "read the whole file", a file is the store.
2. **Write path.** Someone owns the write. Either a human commits it, or the agent writes it behind a
   gate that already exists in the pipeline. A store nobody owns fills with noise and then misleads.
3. **Evidence.** A measurement shows the store changes an outcome. For retrieval that measurement is
   the eval corpus (recommendation 3 in `01-recommendations.md`); for prompt-injected knowledge it is
   a context budget that still fits.

A store that fails test 1 is over-engineering. A store that fails test 2 is a liability. A store that
fails test 3 is a guess.

## Evidence base (measured 2026-11-12, not inferred)

| Fact | Value | Source |
|---|---|---|
| Persistence is one SQLite file | `state/ba_agent.db`, 362 MB | `ls -l state/ba_agent.db` |
| Tables | `sessions`, `qa_pairs`, `events`, `lessons`, `artifacts`, `kb_docs`, `kb_chunks`, `settings`, `schema_version` | `sqlite_master` |
| Sessions | 24; phase distribution 22 `interview`, 2 `intake`/`approval`; **none `done`** | `SELECT phase, COUNT(*)` |
| KB corpus | 5,376 docs, 244,678 chunks, 202,494,390 bytes | `kb_docs`, `kb_chunks` |
| Corpus provenance | `data/` (the configured `docs_dir`, `config.yaml:95`) holds one file today: `claims_policy.txt`. The 202 MB in the app DB is residue from earlier indexing, not the current corpus | `ls data` vs `SELECT SUM(bytes) FROM kb_docs` |
| Embeddings actually present | **0 of 244,678 chunks** (`dim = 0` on every row) | `SELECT COUNT(*) FROM kb_chunks WHERE embedding IS NOT NULL` |
| Active provider has no embedding endpoint | `strata.embedding_model: null` — "Strata serves no embeddings -> BM25-only retrieval" | `config.yaml:42` |
| Cross-session lessons table | exists, `UNIQUE (kind, text)`, `seen_count`, `idx_lessons_rank` | `store.py:33-82, 133-142` |
| Lessons actually recorded | **0 rows** in the app DB (`state/ba_agent.db`, which has no `done` session); 1–2 rows in every completed e2e baseline DB — the Phase 0b live DB (`e2e_outputs/v2-baseline-live3`) has 1 lesson and 1 `done` session | `SELECT COUNT(*) FROM lessons` on each DB |
| Lessons reach the prompt | `prior_lessons` = top 8, injected into the plan contract | `roles/interview.py:50`, `prompt_context.py:55` |
| Only survivor of a finished run | the `lessons` rows; no session is ever re-ingested into `kb_chunks` | F-30 (`01-assessment.md` §2.2) |
| Chat agent thread memory | `run_agent` accepts `history`, runtime never passes it | F-08 (`agent_loop.py:206`, `runtime.py:492-500`) |
| BM25 index lives in Python memory, rebuilt per search session; no FTS5 | F-23 | `knowledge.py:585-627`, `grep -n fts src/ba_agent/store.py` → none |
| "Hybrid" ranking is carried by cosine + substring fallback; BM25 leg often silent | F-17 | `01-assessment.md` §2.2 |
| No style/values file anywhere | grep for `constitution|soul|values|voice` over `src/`, `prompts/`, `docs/` returns role-format rules only | `prompts/critic.md.j2:17`, `prompts/glossary.md.j2:5`, `prompts/section.md.j2:8` |
| Operative style rules live in 14 Jinja templates, one per role | 14 files in `prompts/` | `ls prompts \| wc -l` |
| Phase 0b live baseline (used, not re-run) | session `ba-20261112-061954-1f6124`: 5,545.95 s wall, 77 calls, 18 failures, 5,149.93 s model time | `docs/redesign/v2/live/00-baseline-live.md` |

Baseline numbers are taken from Phase 0 as instructed; nothing here was re-measured by re-running the
suite or the sample session.

---

# DR-10 — The memory layer: which store for which kind of knowledge

**Status: ACCEPTED (split store). One sub-decision is PARKED: graph memory.**
**Verdict for synthesis: adapt** — adopt git ADRs + the existing SQLite/KB stores, adapted to a
knowledge-kind split; **skip** `memory.md` and general-purpose vector memory; **skip** graph memory
until the eval corpus justifies it.

## Question

Should v2 adopt a `memory.md`-style notes file, a vector memory store, a graph memory store, or an
ADR repository — and where does retrieval over approved sessions actually belong?

## What the four candidates actually are

| Candidate | What it is | Standard? | Correct use |
|---|---|---|---|
| `memory.md` notes in the prompt | A small human-editable Markdown file concatenated into the system prompt. Closest open format is `AGENTS.md` (root file, closest-file-wins, nested per subproject, 60–300 lines in practice) | Convention, not a standard | **Procedural** knowledge: rules, boundaries, style. Small, stable, read whole. |
| Vector memory | Embeddings + similarity search over chunks. LangGraph's own long-term memory is namespace/key JSON documents in a `BaseStore` (`InMemoryStore` for dev, `PostgresStore` in production) with optional semantic search | Library feature, well-defined API | **Semantic** knowledge: fuzzy recall of unstructured facts you cannot enumerate in advance. |
| Graph memory | Entities and relations extracted from the corpus, traversed at query time (community summaries in the GraphRAG pattern) | No standard; implementation-specific | **Multi-hop and whole-corpus** questions no single passage answers. Costs an LLM extraction pass per chunk and makes extraction quality load-bearing. |
| ADR repository | Numbered Markdown decision records in the repo, with a status lifecycle (`proposed → accepted → superseded`), never deleted | MADR / adr-tools conventions | **Decisions**: the *why*, versioned with the code, immutable once accepted. |

These are not alternatives. They answer different questions, and this repo already needs three of them.

## Mapping each kind of knowledge to a store

| Kind of knowledge | Store it in | Why that store, based on what already exists here |
|---|---|---|
| **Decisions** (why LangGraph is out, why Typst over ReportLab, why the ledger is capped) | `docs/adr/NNNN-title.md` in git, one file per decision, status + supersede chain | A decision is read whole, not searched by meaning. It needs provenance and immutability, which git gives for free and a vector index does not. `docs/redesign/02-decision-records.md` already uses this shape (DR-001..DR-003); the v2 chain should continue it in a real ADR directory instead of one long file. |
| **Lessons** (recurring gaps, stakeholder behaviour, critic patterns) | The `lessons` table — relational rows, ranked by `seen_count`, top-N injected into the plan prompt | Already implemented (`store.py:475-512`), already deduplicated, already ranked. The corpus is 8 rows deep at injection time: similarity search over eight strings is noise. Vector memory is unjustified by test 1. |
| **Assumptions** (claimed-but-unverified statements in a spec) | Typed fields in the session ledger/spec (`state_json`), with owner and verification status; promoted to an ADR when they harden into a project decision | Assumptions are per-session and auditable, so they belong with the artifact they came from. `data/claims_policy.txt` is a policy text, not a store — nothing in the schema records an assumption's status. Not memory. |
| **Patterns** (structural regularities across sessions) | Relational queries over `qa_pairs` + `lessons`, surfaced as a view; **not** a graph | The entities here are systems, stakeholders and requirement categories. That is a two-hop relationship at most, and there is no eval showing retrieval fails on it. Graph memory is PARKED (see reopen trigger). |
| **Preferences** (tone, format, terminology, "how we write") | One human-owned Markdown file injected into the prompt (DR-11) | Small, stable, changes rarely, and a change must be reviewable as a commit. A vector store cannot express "always write acceptance criteria". |
| **Organisational knowledge** (policies, templates, uploaded docs) | The existing KB: `kb_docs` / `kb_chunks` + `KnowledgeRetriever` | This is the one place fuzzy retrieval genuinely belongs. It currently needs the Tier-0 fixes first: real embeddings or an honest BM25-only label (F-19), FTS5 instead of a per-search Python rebuild (F-23, recommendation 4), and a recall eval before any ranking tuning (recommendation 3). |
| **Approved sessions** | **Retrieval layer, not a Markdown file.** Re-ingest the approved deliverable and its ledger as `kb_docs` with `source = "session:<id>"` and an approval filter | F-30 is decisive: today no session is ever re-ingested; the only thing that survives a run is the 8-row `lessons` list. A `memory.md` cannot hold 24 sessions, cannot be filtered by approval state, and would blow the context budget. The approval flag already exists (`schemas.py:721 approved_summary`, `runtime.py:415 approve`) — the retrieval layer needs to read it. |
| **Conversation state within a run** | Thread-scoped history, not memory at all | F-08: `run_agent` already accepts `history` and the runtime never passes it. Fix the plumbing; do not add a store. |

## Options considered

- **A. One `memory.md` the agent reads and writes.** Rejected. It fails test 1 (its contents are
  heterogeneous), test 2 (the agent writing its own prompt is an ungated self-modification path) and
  test 3 (context cost is real: the Phase 0b live run produced a 49,435-character spec in a single session (`docs/redesign/v2/live/00-baseline-live.md`), which is exactly this failure mode at a different
  scale).
- **B. Vector memory as the general memory layer.** Rejected as a general layer, accepted for the KB.
  0 of 244,678 chunks carry embeddings today, and F-17 shows the "hybrid" ranking is already carried
  by cosine plus a substring fallback. Adding another embedding corpus before the eval corpus exists
  is tuning a code path that does not fire (recommendation 3).
- **C. Graph memory.** PARKED, not rejected on principle. Justified only when a corpus of recorded
  questions demonstrably fails multi-hop retrieval. No such corpus exists here.
- **D. ADRs only.** Rejected as the whole answer: ADRs cannot serve retrieval over approved sessions,
  and they cannot rank recurring lessons.

## Decision

**Split the memory layer by knowledge kind: git ADRs for decisions, SQLite relational rows for lessons
and assumptions, the existing hybrid KB for approved sessions and organisational documents, and one
human-owned Markdown file for preferences and style. No `memory.md` and no general-purpose vector or
graph memory.**

Order of work that follows from this, with the dependency:

1. **Make the lesson loop useful, not just functional.** It fires — `_record_lessons` runs at
   delivery (`workflow.py:957, 985`) and each completed baseline run wrote 1–2 rows. But after every
   offline and live baseline in `e2e_outputs/`, the generalisable corpus is a handful of rows, and the
   app's own DB has zero. The decision is therefore not *which store* (relational is correct) but
   *what counts as a lesson worth keeping*, because a store this thin cannot support ranking, recall
   or "lessons from previous runs" as a real feature.
2. **Ingest approved sessions into the KB.** Gate on `approved_summary`; store
   `source="session:<id>"` so retrieval can filter to approved material only. This is the item
   recommendation 14 asks the owner to decide, and F-30 says the assumption behind every other
   memory design is currently false.
3. **Fix retrieval before adding to it.** Tier 0 items 1, 2, 4 and 11 in `01-recommendations.md`
   exist because the code reports something it does not do; any new memory layer inherits those bugs.
4. **Add the eval corpus (recommendation 3) before deciding on embeddings or graphs.** Recall@6 over
   a labelled query set is the evidence that decides whether C is ever reopened.

## Consequences

- Two write paths, both gated: humans commit ADRs and the style file; the agent writes lessons at
  delivery, only generalisable text (`workflow.py:986-990` already enforces that).
- Retrieval answers "what did we decide and what do we know" from the KB; git answers "why". A record
  must not be duplicated in both.
- Context budget becomes an explicit design object: the plan prompt already caps lessons at 8 items;
  approved-session retrieval must be capped per query (`retriever.context_block(..., max_chars)`)
  rather than per session.

## Reopen trigger

- **Graph memory** reopens when the eval corpus contains ≥5 recorded multi-hop questions that the
  hybrid retriever answers wrongly. That is the honest threshold: without a failing question, a graph
  is a second index to operate for no measured benefit.
- **Vector memory beyond the KB** reopens when `lessons` exceeds a few hundred rows and top-8
  injection demonstrably misses relevant entries — then namespace-scoped semantic search (LangGraph
  `BaseStore` semantics) becomes the right tool, and it needs a DB-backed store, not SQLite blobs.
- **`memory.md`** reopens if a per-user preference layer is ever shipped (multi-user hosting): then
  preferences move into namespaced store rows and the Markdown file becomes the org-level default only.

---

# DR-11 — Soul / constitution: separate file, or one style-and-values profile

**Status: ACCEPTED — no separate soul file. One company-level profile, project overrides only for
deliverable format and vocabulary.**
**Verdict for synthesis: adapt** — fold the constitution into one company style-and-values profile;
**skip** a separate soul file; **skip** a global tier. Scope: company/product level.

## Question

Is a distinct "constitution" file justified alongside the style/values profile, and at what scope:
global, per company, per project?

## What exists today (evidence, not assumption)

There is no constitution, values file or style guide anywhere in the repo. The identity is written
**14 separate times**, once per role template, and it already drifts:

```
prompts/plan.md.j2:1        You are a senior Business Analyst preparing a requirements-elicitation interview
prompts/critic.md.j2:1      You are a demanding Business Analyst reviewing a draft FSD
prompts/question.md.j2:1    You are an experienced Business Analyst interviewing a stakeholder
prompts/human.md.j2:1       You are a stakeholder simulator ...
prompts/mermaid_review.md.j2:1 You are a Mermaid expert ...
```

The behavioural rules that a "soul" would contain are already in those files, in imperative form:
`critic.md.j2:17` ("Do not nitpick formatting or style. At most 8 issues, blockers first. Never invent
missing information yourself."), `section.md.j2:8` ("write `TBD — <what is missing>` rather than
guessing"), `summary.md.j2:5` ("Use ONLY information from the ledger ... Add nothing"),
`glossary.md.j2:5` (exact output format). Those are values expressed as prompt mechanics — the
"never invent", "add nothing", "TBD rather than guess" rules *are* the constitution, scattered.

Every render goes through a typed contract (`prompt_context.py:26-29`, `_Contract` with `ConfigDict(extra="forbid")`), so
a new global prompt input is not free: it has to be added to 14 contracts or injected centrally.

## The scope test

A rule belongs at a scope only if changing it changes behaviour for everything at that scope.

| Scope | Does it exist as a real layer here? | Verdict |
|---|---|---|
| **Global** (cross-repo, all tools) | No. There is one product, one owner, one repo. A global file would govern nothing that is not already governed by the repo | Not justified |
| **Company / product** (how we work, what we refuse to invent, how a deliverable reads) | Yes — the values are product-wide and stable across every session | **This is the right level: one profile** |
| **Project** (a specific client brief) | Partly. Each *session* has a brief and a domain vocabulary, but that is per-run data, not per-project config | Only two things vary per project: deliverable conventions and domain vocabulary. Both already live in the session state and the KB |

## Options

- **A. A standalone `SOUL.md` / constitution, plus a style-and-values profile.** Rejected. Two files
  that say the same thing in different registers is how drift starts, and this repo already has the
  drift pattern in front of it: `handoff.md` claims "590 passed in ~86 s" while Phase 1 measured 590
  passed in 175.83 s and 538 test functions (`01-assessment.md:30, 43`). Two sources for one fact
  means neither is trustworthy. A "soul" file would be the second source.
- **B. Nothing — keep the persona in the 14 templates.** Rejected. It is already the status quo and it
  produces 14 slightly different identities and no place to put a rule that applies to all roles.
- **C. One company-level profile, referenced by every role.** Accepted.

## Decision

**One profile. `docs/constitution.md`, human-owned, read-only to the agent, injected once into every
role's system prompt as a shared Jinja partial rather than repeated prose.** Its sections: values
(non-negotiables — no invented facts, TBD over guessing, stakeholder approval gates), voice and
format (what an FSD section reads like), boundaries (always / ask first / never), and deliverable
conventions. Scope is **company/product level**, with per-session overrides limited to vocabulary and
output format, carried in the session state, not in new files.

Practical constraints that follow from the existing code:

- **Injection point.** The templates are rendered by one cached Jinja environment (`prompts.py:51, 63-64`) and
  split system/user with a literal `---USER---` line. Add the constitution as an `{% include %}` partial at the top of
  each template, or prepend it centrally in `render()` — the central route avoids touching 14 files
  and 14 contracts.
- **Budget.** Keep it short and fixed: 150–250 lines max, in the spirit of the `AGENTS.md` convention
  (60–300 lines). It must not grow with the run. The 49,435-character spec produced by one live Phase 0b session is the
  cautionary case: unbounded text in the prompt is a symptom of an uncapped ledger, not a feature.
- **Write path.** The agent may write lessons (`workflow.py:985`, gated to generalisable text) and may
  propose an ADR, but it must not edit its own constitution. A profile the model can rewrite at run
  time is an ungated self-modification path — it fails test 2 of the verdict rule.
- **Testability.** The constitution is a prompt input, so it belongs in the prompt-contract tests
  (`tests/test_prompt_contracts.py`), and any rule that is stated twice (once in the constitution,
  once in a role template) must be deleted from the role template.

## Consequences

- The persona line in 14 templates becomes one line plus one include; "senior/demanding/experienced"
  modifiers disappear as a source of inconsistency.
- New cross-cutting rules have a single home, so a rule change is one commit reviewable by a human.
- Role-specific mechanics stay where they are: `critic.md.j2` still knows it must cap at 8 issues.
  The constitution states the value ("blockers before cosmetics"); the template states the number.
- Docs consolidation is implied: `handoff.md`, `docs/DESIGN.md` and `docs/ANALYSIS.md` currently each
  carry parts of the same identity and status. Spike C does not merge them — it says the profile is
  where the values go, and the rest is status/history.

## Reopen trigger

- A second product, a second company, or multi-tenant hosting: then the profile splits into an org
  layer plus per-tenant profiles, and per-tenant preferences move into namespaced store rows (the
  `memory.md` reopen condition in DR-10).
- If the constitution exceeds ~250 lines or must be retrieved selectively to fit the context budget,
  it stops being a profile and becomes organisational knowledge — i.e. it moves into the KB retrieval
  layer with chunking and provenance.

---

# What this spike does not decide

These are handed to Phase 3 (`01-assessment.md` open questions defer the memory layer):

1. **Schema for approved-session ingest.** `kb_docs` has no `kind`/`approved` column; adding one is a
   `SCHEMA_VERSION` bump (`store.py:30`), which the project's gate requires before implementation.
2. **Embedding model choice.** Deferred to retrieval spike A. This spike only establishes which
   knowledge goes into the retrieval corpus, not which scorer ranks it.
3. **Whether `lessons` becomes semantic search.** PARKED with a numeric trigger in DR-10.
4. **ADR tooling.** The record format above is enough; no `adr-tools` dependency is proposed. If a
   `docs/adr/` index and numbering convention are adopted, record that adoption as the first ADR, per
   convention.

## One-line handoff to the synthesis card

**DR-10: the memory layer is not one store — decisions in git ADRs, lessons and assumptions in the
existing SQLite tables, approved sessions and organisational documents in the hybrid KB, preferences
in one Markdown profile; graph memory parked until an eval corpus shows multi-hop failure.
DR-11: no separate soul file — one company-level, human-owned, read-only profile injected once into
every role prompt; project scope changes only vocabulary and deliverable format.**


