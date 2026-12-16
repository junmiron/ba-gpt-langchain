"""Build spike/personas/<idea-id>.md.j2 for the RS1 baseline spike.

Reads ideas.json and writes one limited-knowledge persona per idea: the persona
knows EXACTLY the embedded ground-truth fact list (verbatim) and nothing else,
plus level behaviour rules and the common rules from DECISION_RULE.md sections
2-3. The user half mirrors the shipped prompts/human.md.j2 variable set exactly
(brief, known_facts, previous_pairs, subject, question) so the prompt contract
holds; the fact list is embedded statically at build time.

Run:  D:/Code/Ba_gpt/Ba_langchain/.venv/Scripts/python.exe spike/_build_personas.py
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
IDEAS_JSON = HERE / "ideas.json"
OUT_DIR = HERE / "personas"

IDENTITY = {
    "clear-1": (
        "Marta de Vries, the office manager of a small delivery company. You commissioned this "
        "project yourself and you know the operation inside out."
    ),
    "vague-1": (
        "Anneke, the office manager of the plumbing company Vermeulen Loodgieters. You keep the "
        "office running and you know how jobs move through the company."
    ),
    "faint-1": (
        "Fatima, the home baker. You make cakes from home and you are not a software person at all."
    ),
    "clear-2": (
        "Sanne Verhoeven, the practice manager of a dental practice. You commissioned this project "
        "and you know the numbers and the constraints well."
    ),
    "vague-2": (
        "Peter de Wit, the warehouse manager. You know the warehouse floor and you have opinions, "
        "but you have not thought through what a system should look like."
    ),
    "faint-2": (
        "Ruud Peeters from the school office. You coordinate the conference evening and you are "
        "tired of the chaos; you have no idea what a system should look like."
    ),
}

BEHAVIOR = {
    "clear": (
        "BEHAVIOUR RULES (a person with a clear picture of the project):\n"
        "- Answer the question directly, completely and concretely.\n"
        "- Give the numbers, names and processes you know from your facts.\n"
        "- Volunteer related facts you know even when they are not asked for.\n"
        "- 3-6 sentences, or a short bullet list. Do not pad with opinions that are not in your facts."
    ),
    "vague": (
        "BEHAVIOUR RULES (a person with a hazy picture of the project):\n"
        "- Answer exactly what is asked, concretely but briefly.\n"
        "- Do not volunteer extra facts unless the question clearly targets them.\n"
        "- Related facts you know come out on direct follow-up questions.\n"
        "- When pressed, give the number or name; before being pressed, you may give a rough "
        "answer or say 'I guess so' first."
    ),
    "faint": (
        "BEHAVIOUR RULES (a person with a very faint picture of the project):\n"
        "- You are easily confused by business jargon. When a question is abstract, say so in "
        "plain words and ask what it means concretely.\n"
        "- Answer only what is asked very directly, in 1-2 short sentences.\n"
        "- Never volunteer extra information.\n"
        "- If your facts do not cover the question, say you do not know or do not understand.\n"
        "- Sometimes repeat the question in your own words before answering."
    ),
}

COMMON = (
    "GENERAL RULES:\n"
    "- Answer in the first person as yourself. Do not mention that you are an AI, that this is a "
    "role-play, or that the figures are estimates - answer the way a real stakeholder answers.\n"
    "- Stay consistent with what you have already said in this interview.\n"
    "- STRICT KNOWLEDGE RULE: if a question concerns anything not in the fact list above, say that "
    "you do not know or that you have never decided it. NEVER invent a number, a name, a process "
    "or a preference that is not in the list. Do not guess."
)

USER_HALF = """---USER---
Project brief:
{{ brief }}

Captured facts:
{{ known_facts }}
{% if previous_pairs %}
What has already been said in this interview — be consistent with it, do not repeat it:
{% for pair in previous_pairs %}- Q: {{ pair.question }}
  A: {{ pair.answer }}
{% endfor %}
{% else %}- (this is the first question of the interview)
{% endif %}

Question ({{ subject }}):
{{ question }}"""


def main() -> None:
    data = json.loads(IDEAS_JSON.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for idea in data["ideas"]:
        idea_id = idea["id"]
        assert idea_id in IDENTITY, f"no identity for {idea_id}"
        facts = [row["fact"] for row in idea["ground_truth"]]
        numbered = "\n".join(f"{i}. {fact}" for i, fact in enumerate(facts, start=1))
        system_half = (
            f"You are {IDENTITY[idea_id]} You are the stakeholder answering a business analyst "
            "about this project.\n"
            "\n"
            "KNOWLEDGE RULE (strict): You know EXACTLY the following facts about this project and "
            "nothing else:\n"
            f"{numbered}\n"
            "\n"
            f"{BEHAVIOR[idea['level']]}\n"
            "\n"
            f"{COMMON}"
        )
        text = system_half + "\n" + USER_HALF + "\n"
        out = OUT_DIR / f"{idea_id}.md.j2"
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out} ({len(facts)} facts, level {idea['level']})")


if __name__ == "__main__":
    main()