#!/usr/bin/env python3
"""Which evidence level can answer each swimlane actor — measured, before any renderer changes.

Task 1.0 of `machine-review-loop-and-swimlane-attribution`: the shipped §7.3 table left 15 of 25 printed
steps `Unattributed` and turned "Duplicate check blocked" into an actor literally named `Duplicate`, while
the same store carries diagram node→ledger-row links whose verdicts all verify. The design's fix is an
actor precedence (verified linked row → role named in the node label → regex capture only when it names a
known role/system → Unattributed). This probe measures what that precedence would actually produce on a
real store — per derived step, which level answers it — so the acceptance target is set from data instead
of from a guessed "≤4".

Read-only: it opens nothing for write and calls no model lane.

Usage:  python scripts/swimlane_probe.py CONFIG.yaml SESSION_ID [--detail]
"""

from __future__ import annotations

import json
import sys

from ba_agent.config import load_config
from ba_agent.spec import (
    _MMD_ACTOR_RE,
    _UNATTRIBUTED_LANE,
    _integration_systems,
    _mermaid_graph,
    _stakeholder_roles,
    _story_roles,
    _swimlane_rows,
)
from ba_agent.store import Store


def _known_names(roles: list[str], systems: list[str]) -> list[str]:
    return [n for n in roles + systems if n.strip()]


def _name_in(text: str, names: list[str]) -> str:
    """The first known name evidenced in `text`: exact substring, or every word of the name present."""
    lowered = text.lower()
    for name in names:
        if name.lower() in lowered:
            return name
        words = [w for w in name.lower().replace("/", " ").split() if len(w) > 3]
        if words and all(w in lowered for w in words):
            return name
    return ""


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cfg = load_config(sys.argv[1])
    detail = "--detail" in sys.argv
    state = Store(cfg.db_path).load_state(sys.argv[2])
    if state is None:
        print(f"no session {sys.argv[2]!r} at {cfg.db_path}")
        return 1

    roles = _stakeholder_roles(state) or _story_roles(state)
    systems = [g["name"] for g in _integration_systems(state)]
    known = _known_names(roles, systems)
    print(f"known roles ({len(roles)}): {roles}")
    print(f"known systems ({len(systems)}): {systems}")

    # Verified node -> row_id, first link per node in emitted order (the D1 collision rule).
    ledger_by_id = {item.id: item for item in state.ledger}
    node_row: dict[str, str] = {}
    verdict_counts = {"verified": 0, "unverified": 0}
    for diagram in state.diagrams or []:
        if not isinstance(diagram, dict):
            continue
        code = (diagram.get("code") or "").strip()
        if not code:
            continue
        labels, _decisions, edges, _triggers = _mermaid_graph(code)
        nodes = {s for s, _b, _t in edges} | {t for _s, _b, t in edges}
        for link in diagram.get("links") or []:
            if not isinstance(link, dict):
                continue
            step_ref = str(link.get("step_ref") or "").strip()
            row_id = str(link.get("row_id") or "").strip()
            ok = bool(step_ref) and step_ref in nodes and row_id in ledger_by_id
            verdict_counts["verified" if ok else "unverified"] += 1
            if ok and step_ref not in node_row:
                node_row[step_ref] = row_id
    print(f"links: {verdict_counts}, nodes with a verified row: {len(node_row)}")

    _rows, unattributed_now, sources_now = _swimlane_rows(state)
    print(f"shipped precedence: rows={len(_rows)} unattributed={unattributed_now} sources={sources_now}")

    # Re-derive with the D1 precedence, same dedup, per source node.
    tiers = {"linked_row": 0, "linked_row_target": 0, "label": 0, "lane_word": 0, "unattributed": 0}
    per_row: list[dict[str, str]] = []
    suppressed: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for diagram in state.diagrams or []:
        if not isinstance(diagram, dict):
            continue
        code = (diagram.get("code") or "").strip()
        if not code:
            continue
        labels, decisions, edges, triggers = _mermaid_graph(code)
        for source, branch, target in edges:
            stage = labels.get(source, " ".join(source.split()))
            if branch:
                stage = f"{stage} — {branch}"
            state_to = labels.get(target, " ".join(target.split()))
            outcome = f"{state_to} (decision)" if target in decisions and "stateDiagram" not in code else state_to
            action = triggers.get((source, target)) or outcome
            if (stage, action) in seen:
                continue
            seen.add((stage, action))
            label = labels.get(source, "")
            actor = tier = ""
            # Measured precedence (this probe, task 1.0): a name written in the step's own label is
            # stronger evidence than a name merely present in the authorising row's text — link-first
            # demoted "Claims Desk Officer triages claim in portal" to "Claims system".
            for name in known:
                if name.lower() in label.lower():
                    actor, tier = name, "label"
                    break
            if not actor:
                for node, tier_name in ((source, "linked_row"), (target, "linked_row_target")):
                    row_id = node_row.get(node, "")
                    if not row_id:
                        continue
                    item = ledger_by_id[row_id]
                    text = " ".join([item.title, item.body, item.owner, " ".join(item.acceptance)])
                    hit = _name_in(text, known)
                    if hit:
                        actor, tier = hit, tier_name
                        break
            if not actor:
                match = _MMD_ACTOR_RE.match(label)
                capture = (match.group(1) if match else "").strip().lower()

                def _keeps(name: str, cap_words: set[str]) -> bool:
                    words = set(name.lower().replace("/", " ").split())
                    if not cap_words <= words:
                        return False
                    return len(cap_words) >= 2 or name in roles

                kept = next((n for n in known if capture and _keeps(n, set(capture.split()))), "")
                if kept:
                    actor, tier = kept, "lane_word"
                else:
                    if match is not None and capture:
                        suppressed.append((stage, match.group(1).strip()))
                    actor, tier = "", "unattributed"
            tiers[tier] += 1
            per_row.append({"stage": stage, "actor": actor or _UNATTRIBUTED_LANE, "tier": tier})
            if detail:
                print(f"  [{tier:17}] {stage[:44]:44} -> {actor or _UNATTRIBUTED_LANE}")
    print(f"D1 simulated precedence: {tiers}")
    if "--json" in sys.argv:
        print("PROBE_JSON " + json.dumps(per_row))
    print(f"label-captures the new rule suppresses ({len(suppressed)}): {suppressed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
