## ADDED Requirements

### Requirement: Spanish interview elicitation, gap prompts, and handoff
In Spanish sessions, deterministic interview agendas, gap and metric-field questions, propose-and-confirm prompts and options, interview handoff notices, summary fallback drafts, and undecided-answer detection SHALL operate in neutral formal Spanish.

#### Scenario: Fallback agenda and deterministic gap questions render in Spanish
- **WHEN** a Spanish session falls back to the standard BA agenda or generates deterministic NFR or metric-field gap questions
- **THEN** the agenda subjects, rationale strings, and generated gap questions are emitted in Spanish

#### Scenario: Propose-and-confirm prompt, options, and handoff card render in Spanish
- **WHEN** a Spanish session offers standard practices for confirmation or finishes its interview question rounds
- **THEN** the confirm prompt and clickable options (`Aceptar`, `Diferir`) and the interview handoff notice are emitted in Spanish, and selecting `Diferir` records `accepted=False` without restamping `confirmed`

#### Scenario: Spanish undecided answer keeps subject open and defers confirmation
- **WHEN** a stakeholder in a Spanish session replies with undecided phrasing such as `no lo hemos decidido`, `no decidido`, or `por definir`
- **THEN** the engine treats the answer as undecided, keeps the subject from closing solely on that turn, and treats a confirmation reply as deferred

### Requirement: Cross-lingual NFR category census and localized display labels
In Spanish sessions, NFR category coverage counting and duplicate-question checks SHALL match Spanish NFR evidence needles alongside English checklist terms without modifying the pinned corpus, and SHALL render uncovered category questions and transcript subject matching using Spanish display labels and accented subject terms.

#### Scenario: Spanish NFR ledger rows register coverage across NFR categories
- **WHEN** a Spanish session captures non-functional requirements mentioning Spanish concepts such as `disponibilidad`, `respaldo`, `recuperación ante desastres`, `latencia`, `seguridad`, `usabilidad`, or `cumplimiento normativo`
- **THEN** the NFR category census credits the corresponding canonical NFR categories toward coverage without requiring English wording in the ledger

#### Scenario: Uncovered NFR category questions use Spanish category display labels
- **WHEN** a Spanish session generates candidate questions for uncovered NFR categories or deduplicates clarify questions against asked history
- **THEN** each queued question uses the Spanish category display label, raw English `corpus/` questions do not leak verbatim into Spanish clarify rounds, and canonical NFR alias deduplication keeps distinct Spanish NFR categories unblocked

#### Scenario: Spanish transcript coverage counts accented Spanish subject terms
- **WHEN** a Spanish transcript is triaged against Spanish agenda subjects containing accented words and Spanish stopwords
- **THEN** transcript subject matching preserves accented terms and excludes Spanish stopwords rather than truncating diacritics
