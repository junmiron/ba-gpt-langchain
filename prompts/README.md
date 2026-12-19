# prompts

## Overview

This directory holds the Jinja2 prompt templates (`*.md.j2`) used by the Business
Analyst agent. There is exactly one file per model step, so prompts can be edited
without touching Python source. Templates are rendered by `ba_agent.prompts.render`,
which splits each file into a `(system_prompt, user_prompt)` pair on the literal
`---USER---` line; a template without that marker (currently `chat_agent`) is
entirely the system prompt and yields an empty user part. Variables are validated
against the typed contracts in `src/ba_agent/prompt_context.py` before rendering
(`StrictUndefined`), so a misspelled or missing variable fails fast offline.

## Interface

Template files and their contracts:

| Template | File | Purpose | Variables |
|---|---|---|---|
| `chat_agent` | [chat_agent.md.j2](./chat_agent.md.j2) | Interactive BA chat persona answering stakeholder questions from real session state | `awaiting`, `coverage_summary`, `phase`, `project_name`, `requirement_count`, `status` |
| `critic` | [critic.md.j2](./critic.md.j2) | Review a draft FSD for substance; classify issues as `internal`/`user` and return JSON | `lint_report`, `project_name`, `section_ids`, `spec_markdown` |
| `diagram` | [diagram.md.j2](./diagram.md.j2) | Generate Mermaid process diagrams from a Functional Specification | `max_diagrams`, `project_name`, `requirements`, `spec_excerpt` |
| `gaps` | [gaps.md.j2](./gaps.md.j2) | Decide what is still missing before writing the FSD; produce stakeholder questions | `brief`, `coverage_table`, `deterministic_gaps`, `facts`, `max_questions`, `objective`, `project_name`, `requirements` |
| `glossary` | [glossary.md.j2](./glossary.md.j2) | Build the FSD glossary from a corpus of document text | `corpus`, `project_name` |
| `human` | [human.md.j2](./human.md.j2) | Stakeholder simulator answering a question from the brief and captured facts | `brief`, `known_facts`, `question`, `subject` |
| `mermaid_review` | [mermaid_review.md.j2](./mermaid_review.md.j2) | Review/correct a generated Mermaid diagram for parseability, faithfulness, readability | `code`, `spec_excerpt`, `title`, `validation_errors` |
| `plan` | [plan.md.j2](./plan.md.j2) | Plan the requirements-elicitation interview subjects | `brief`, `knowledge_context`, `max_subjects`, `max_subjects_min`, `prior_lessons` |
| `refiner_critics` | [refiner_critics.md.j2](./refiner_critics.md.j2) | One critic-lens call stress-testing a draft idea brief through a single business lens (sees the brief's claims and hypothesis, never the dialogue) | `brief`, `language`, `lens`, `lens_focus` |
| `refiner_dialogue` | [refiner_dialogue.md.j2](./refiner_dialogue.md.j2) | Phrase one open question for a code-chosen brief field, or (re)propose the 2-3 sentence hypothesis (sees the brief's claims, never the dialogue) | `brief`, `field`, `field_focus`, `language`, `task` |
| `refiner_triage` | [refiner_triage.md.j2](./refiner_triage.md.j2) | First triage pass: extract atomic field-tagged, status-tagged claims plus a draft hypothesis and title from the stakeholder's first message | `idea`, `language` |
| `turn` | [turn.md.j2](./turn.md.j2) | One pass over an interview answer: structured ledger entries AND the coverage judgement (one call, one payload) | `answer`, `asked_count`, `brief`, `existing_titles`, `known_facts`, `max_questions`, `next_subject`, `objective`, `previous_questions`, `question`, `subject`, `subject_ledger`, `witness_knowledge_chars` |
| `question` | [question.md.j2](./question.md.j2) | Ask one interview question for a single subject | `asked_count`, `brief`, `coverage_table`, `knowledge_context`, `known_facts`, `max_questions`, `objective`, `previous_questions`, `project_name`, `subject` |
| `section` | [section.md.j2](./section.md.j2) | Write one section of the FSD | `extra_instructions`, `facts`, `knowledge_context`, `objective`, `open_questions`, `outline`, `project_name`, `requirements`, `risks`, `section`, `summary_block`, `target_words` |
| `summary` | [summary.md.j2](./summary.md.j2) | Write the requirements summary for stakeholder approval | `brief`, `facts`, `objective`, `project_name`, `requirements`, `risks`, `transcript` |
| `triage` | [triage.md.j2](./triage.md.j2) | Convert one transcript chunk into structured ledger entries (an interview answer takes the `turn` template, which judges coverage too) | `answer`, `existing_titles`, `question`, `subject`, `witness_knowledge_chars` |
| `use_cases` | [use_cases.md.j2](./use_cases.md.j2) | Produce use cases and user stories for the FSD | `max_use_cases`, `objective`, `process_context`, `project_name`, `requirements`, `stakeholders` |

## Invariants

- System and user halves are separated by a literal `---USER---` line; templates without it are system-only.
- Template variables are declared in `PROMPT_CONTRACTS` (`src/ba_agent/prompt_context.py`); every shipped template has a contract and templates must not read undeclared variables.
- Rendering uses `StrictUndefined`, so missing or misspelled variables raise `PromptContextError`.
- Templates only read their declared inputs; they do not perform side effects.

## Side Effects

None. Templates are read from disk at runtime and rendered in memory; no state mutation, network calls, or disk writes occur during rendering.

## Verification

- Run: `python -m pytest -q`