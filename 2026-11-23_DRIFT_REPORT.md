Status: resolved (missing-coverage symbols added to affected contracts; side-effect doc corrected)

## README.md
No drift detected

## src/README.md
No drift detected

## src/ba_agent/README.md
- Missing coverage in `config.py`: `log`
- Missing coverage in `events.py`: `Emitter`, `EventPayload`
- Missing coverage in `export.py`: `metrics_summary`
- Missing coverage in `knowledge.py`: `fit_blocks`, `tokenize`
- Missing coverage in `models.py`: `T`, `log`
- Missing coverage in `prompt_context.py`: `PROMPT_CONTRACTS`
- Missing coverage in `runtime.py`: `TRANSIENT_EVENTS`, `log`
- Missing coverage in `schemas.py`: `AWAITING_USER_PHASES`, `LedgerKind`, `NEAR_DUPLICATE_RATIO`, `QUESTION_DUPLICATE_CONTAINMENT`, `QUESTION_DUPLICATE_CONTAINMENT_UNWEIGHTED`, `QUESTION_DUPLICATE_EXACT_RATIO`, `QUESTION_DUPLICATE_MIN_OVERLAP`, `QUESTION_DUPLICATE_NOVELTY`, `QUESTION_DUPLICATE_NOVELTY_UNWEIGHTED`, `QUESTION_DUPLICATE_RATIO`, `QUESTION_DUPLICATE_SUBSET_CONTAINMENT`, `QUESTION_DUPLICATE_SUBSET_NOVELTY`, `QUESTION_STOPWORDS`, `QuestionKind`, `QuestionPurpose`, `SubjectStatus`
- Missing coverage in `spec.py`: `NFR_UNCOVERED_THRESHOLD`, `SPEC_TEMPLATE`, `STATIC_RENDERERS`, `SectionKind`
- Missing coverage in `store.py`: `MIGRATIONS`, `SCHEMA`, `log`
- Missing coverage in `workflow.py`: `StepHandler`

## src/ba_agent/artifacts/README.md
- Missing coverage in `qa.py`: `MARKDOWN_LEAKS`
- Missing coverage in `typst.py`: `CELL_PAD_PT`, `CONTENT_HEIGHT_PT`, `CONTENT_WIDTH_PT`, `CUT_WINDOW_SPAN`, `DIAGRAM_CAP_PT`, `GLYPH_ADVANCE_PT`, `IDENTITY_TRANSFORM`, `MAX_DIAGRAM_HEIGHT_PT`, `PROJECT_ROOT`
- Side effects: documented external "PDF text extraction tools" are not spawned; PDF text extraction uses the `pypdf` library.

## src/ba_agent/roles/README.md
- Missing coverage in `interview.py`: `DEFAULT_SUBJECTS`, `QUESTION_WINDOW`
- Missing coverage in `review.py`: `CRITIC_SPEC_HEAD_CHARS`, `CRITIC_SPEC_TAIL_CHARS`, `MAX_REVIEW_ISSUES`

## src/ba_agent/server/README.md
- Missing coverage in `app.py`: `DELIVERABLE_CSP`, `MAX_UPLOAD_BYTES`, `MAX_UPLOAD_FILES`, `REPLAY_PAGE_SIZE`, `WEB_DIR`

## src/ba_agent/tools/README.md
No drift detected

## src/ba_agent/web/README.md
- Missing coverage in `app.js`: `ALLOWED_TAGS`, `EVENT_PAGE_SIZE`, `PHASES`, `ROLE_LABELS`, `SESSION_PAGE`, `SETTING_LABELS`, `STREAM_EVENT_TYPES`, `TOKEN_KEY`, `activityPhase`, `activityStartedAt`, `activityTimer`, `closeStreams`, `fillEmbeddingSelect`, `fillModelSelect`, `mermaidSeq`, `modelLabel`, `pushCard`, `refreshTimer`, `renderProviderSelect`, `runFacts`, `scheduleSessionListRefresh`, `sessionListTimer`, `timelineIsNearBottom`

## scripts/README.md
No drift detected

## prompts/README.md
No drift detected
