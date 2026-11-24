# Engine baseline — live model, today's code

Companion to `00-baseline.md` (which is `FakeGateway`, deterministic, no latency signal). This one is
a real end-to-end run of the current engine, so it is the number any future "is it better?" claim has
to beat.

| | |
|---|---|
| Session | `ba-20261124-000624-b79116` |
| Commit measured | `81b89c1` (post `align-fsd-output-with-autogen` archive; same code as `a403e73` apart from docs) |
| Run at | 2026-11-24T00:27:42+00:00 |
| Driver | `scripts/e2e_lmstudio.py --provider strata --model iq3_s --rag --deadline-minutes 45` |
| Backend | Strata-compatible server at `http://127.0.0.1:47831/v1`, model `iq3_s`, `json_schema` structured-output rung (44 calls, 0 failures) |
| Brief | Broker Claims Portal (insurance broker claims submission/tracking, REST integration with the legacy policy system) |
| Store | scratch `live_state2` / `live_logs2` via `BA_CONFIG` (the repo `state/ba_agent.db` pins `provider=lmstudio` and would override `config.yaml`) |
| Verdict | `E2E RESULT: PASS`, PDF QA `ok: true`, **zero** QA warnings |

## Cost and volume

| Measure | Value |
|---|---|
| Wall time | 799.3 s (13m 19s) |
| Model time | 791.0 s (99.0% of wall) |
| Slowest phases (from `run_summary`) | review 6m 24s (12 calls), deliver 4m 23s (3 calls), interview 52s (7 calls) |
| Workflow steps attributed by `metrics` | 26 calls |
| Gateway calls actually made (`llm_usage`) | 54 calls — **26 attributed vs 54 actual**; the gap is chat/tool and repair traffic that `metrics.by_phase` does not attribute |
| Prompt / completion chars | 254,042 / 115,315 |
| Questions asked (and answered) | 21 pairs |
| Ledger rows in the store | 185 (153 with no category = notes/facts; registered: 18 functional, 7 non-functional, 4 integration, 3 reporting) |
| Review / gap rounds | 2 / 2; 10 open issues left at delivery |

## Document shape

| Measure | Value |
|---|---|
| Markdown | 72,830 chars; 11,725 words (`spec_stats`) / 10,767 words (word-token count over the file) |
| Structure | 16 `##`, 59 `###`, 32 tables, 249 table rows |
| Reference ids in the text | FR 25, NFR 7, UC 8, US 12, INT 4, REP 3, DAT 0, **KPI 0** |
| `TBD` in the file | 110 word-boundary occurrences; lint reports 63 (`too_many_tbd`, warning/user) — lint and file counts differ, both are reported |
| PDF (Typst) | 35 pages, 86,539 text chars, 704,272 bytes |
| Registers in the PDF | 29 expected, 0 missing, 0 markdown leaks |
| Navigation | PDF outline 76 entries / 76 Contents links; HTML 76 headings / 74 TOC links |
| Diagrams | 2 Mermaid fences in Markdown, 5 rendered diagram bands in the PDF |
| Bundle | `deliverable.html` 552,449 bytes, plus `.md`, `.pdf`, `.typ`, `metadata.json`, `pdf_qa.json` |

## What this baseline says about the engine today

1. **Review is the cost centre** (6m 24s, 12 calls) and **deliver** is second (4m 23s but 261 s of
   model time in only 3 calls — long single generations).
2. **The metrics do not add up**: 26 attributed calls vs 54 gateway calls in the same run. Any future
   latency comparison must say which counter it used.
3. **Completeness is the open defect, not form.** `qa.ok: true` with zero warnings while the document
   still carries 110 `TBD`s and 10 open issues. QA currently certifies *well-formed*, not *complete*.
4. **Section 10 has no referenceable KPI ids** (`KPI-` count is 0 in `src/ba_agent/spec.py`), so KPI
   rows are prose the traceability table cannot point at.
5. **Content depth is still below the AutoGen reference** (10,767 words vs 13,861; 25 FR ids vs 66).
   The scripted e2e driver is a measured suspect, not the model: over those 21 pairs, answer uptake of
   question keywords averages **0.20** (median 0.17), and the same answer text was reused for four
   different questions twice over. Fix the fixture before blaming model terseness.

## Still open on today's engine (observations, not a plan)

- Vector retrieval is BM25-only when the provider exposes no embedding endpoint (Strata on this box). It
  works, but the UI implies semantic search.
- The per-provider structured-output rung ladder has only ever been confirmed on one backend at a time;
  a second-backend pass has never been run to completion.
- Latency on a local quantised model is minutes per phase (see the table above), so single-turn probes
  are not benchmarks. Compare only whole runs, and name the counter (`metrics` vs gateway).

Reproduce with:

```bash
BA_CONFIG="$LOCALAPPDATA/hermes/profiles/dev-lean/cache/scratch/live_config2.yaml" \
  .venv/Scripts/python -u scripts/e2e_lmstudio.py \
  --provider strata --model iq3_s --rag --deadline-minutes 45
```

Artifacts for this run live in the gitignored `outputs/ba-20261124-000624-b79116/`.
