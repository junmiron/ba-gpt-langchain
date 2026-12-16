"""Build spike/ideas.json for the RS1 baseline spike.

Deterministic source of the 6 synthetic ideas + hidden ground truth. Run:
    D:/Code/Ba_gpt/Ba_langchain/.venv/Scripts/python.exe spike/_build_ideas.py
The script self-validates (unique ids, level in {clear, vague, faint}, 15-25 facts,
valid tags, unique non-empty facts) and writes ideas.json next to this file.
Facts are embedded VERBATIM in the matching persona file by _build_personas.py.
"""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "ideas.json"

LEVELS = {
    "clear": "The brief states most of what is known; the persona answers fully and volunteers related facts.",
    "vague": "The brief is short and hazy; the persona knows the facts but answers as asked and volunteers little.",
    "faint": "The brief is a one-liner; the persona is terse, easily confused by jargon, and answers only directly asked questions.",
}

# (fact, tag) — tag in {spec_critical, nice_to_have}
IDEAS: list[dict] = [
    {
        "id": "clear-1",
        "level": "clear",
        "title": "VanTrack fleet maintenance",
        "brief": (
            "VanTrack - fleet maintenance tracker. We run a small delivery company with 12 vans "
            "(mostly Mercedes Sprinters and 2 Ford Transits). Service happens every 15,000 km or "
            "every 6 months, whichever comes first. Today maintenance is written in paper logbooks "
            "in each van; our office manager Marta de Vries types the entries into an Excel file "
            "every week, and the file has become unmanageable: three years of history, two people "
            "editing at the same time, rows lost. We want a web application where service reminders "
            "are generated from mileage and date, every van has a full service history visible at a "
            "glance, and costs per van and per month are reported. Drivers report defects via "
            "WhatsApp today; we want that intake in the app. The workshop is external (Van Dam "
            "Garage); they invoice us and Marta approves costs above EUR 200. Service costs must "
            "flow into our Exact accounting package. Budget is under EUR 5,000 to build, and we want "
            "it live before the end of Q2 next year. Drivers use tablets and a browser is enough - "
            "no native app. The lease company requires service proof within 30 days of a request; we "
            "want an annual maintenance report export for them."
        ),
        "ground_truth": [
            ("The fleet consists of 12 vans.", "spec_critical"),
            ("The vans are mostly Mercedes Sprinters plus 2 Ford Transits.", "nice_to_have"),
            ("Service interval is every 15,000 km or every 6 months, whichever comes first.", "spec_critical"),
            ("Maintenance is recorded today in paper logbooks kept in each van.", "spec_critical"),
            ("Office manager Marta de Vries transcribes logbook entries into an Excel file every week.", "spec_critical"),
            ("The Excel file has three years of history and loses rows when two people edit at the same time.", "spec_critical"),
            ("Drivers report defects by WhatsApp or verbally to Marta.", "spec_critical"),
            ("There are 2 drivers, Jan and Piet, and each has a company phone with no app installed.", "nice_to_have"),
            ("Service reminders must be generated from mileage and date.", "spec_critical"),
            ("Every van needs a full service history visible at a glance.", "spec_critical"),
            ("Costs per van and per month must be reported.", "spec_critical"),
            ("Service costs must flow into the Exact accounting package.", "spec_critical"),
            ("The build budget is under EUR 5,000.", "spec_critical"),
            ("The application must be a web app; a browser on the drivers' tablets is enough, no native app.", "spec_critical"),
            ("The workshop is external (Van Dam Garage); they invoice the company and Marta approves costs above EUR 200.", "spec_critical"),
            ("The lease company requires service proof within 30 days of a request.", "spec_critical"),
            ("An annual maintenance report export is wanted for the lease company.", "nice_to_have"),
            ("Vans have patchy 4G signal in rural areas; there is no offline requirement.", "nice_to_have"),
            ("Go-live target is before the end of Q2 next year.", "spec_critical"),
            ("Marta is not technical and needs training.", "nice_to_have"),
            ("Tyre rotation counts as maintenance and is logged the same way as service.", "nice_to_have"),
        ],
    },
    {
        "id": "vague-1",
        "level": "vague",
        "title": "Plumbing job tracker",
        "brief": (
            "We are a plumbing company (Vermeulen Loodgieters) with 2 plumbers and an office "
            "manager. We are not good at keeping track of jobs: paperwork gets lost, nobody knows "
            "who is doing what, and the whiteboard in the office keeps getting erased. We want some "
            "kind of system to keep track of jobs better. Nothing fancy - just something that works."
        ),
        "ground_truth": [
            ("The company is Vermeulen Loodgieters with 4 employees in total.", "spec_critical"),
            ("The 2 plumbers are Sander and Kees.", "spec_critical"),
            ("The office manager is Anneke and she works 32 hours a week.", "nice_to_have"),
            ("Jobs are tracked today on a whiteboard in the office plus Anneke's notebook.", "spec_critical"),
            ("The company does roughly 25-30 jobs per week.", "spec_critical"),
            ("Jobs range from emergency leaks to bathroom renovations lasting 3 days.", "spec_critical"),
            ("Emergency jobs must be dispatched the same day.", "spec_critical"),
            ("Plumbers do not return to the office between jobs; they work from the van.", "spec_critical"),
            ("Anneke assigns jobs by phone in the morning.", "spec_critical"),
            ("Invoicing is done monthly in an online accounting package.", "nice_to_have"),
            ("They want to see who is assigned to which job at a glance.", "spec_critical"),
            ("Job status must show: assigned, in progress, done, invoiced.", "spec_critical"),
            ("Photos of damage are taken with the plumbers' phones and get lost in WhatsApp.", "nice_to_have"),
            ("Customers call the office directly; there is no online booking.", "spec_critical"),
            ("There is no GPS or routing requirement.", "nice_to_have"),
            ("The budget is up to EUR 100 per month.", "spec_critical"),
            ("Anneke should be the only one who can manage users.", "nice_to_have"),
            ("They want to know which jobs were unprofitable last quarter; they cannot tell today.", "nice_to_have"),
            ("Each plumber takes 2 weeks vacation per year; the schedule must show availability.", "nice_to_have"),
            ("They want reminders for maintenance contracts with 8 building companies.", "nice_to_have"),
            ("No mobile app for plumbers is needed; a phone browser is enough.", "spec_critical"),
            ("Data must stay in the EU.", "nice_to_have"),
        ],
    },
    {
        "id": "faint-1",
        "level": "faint",
        "title": "Home bakery order app",
        "brief": (
            "I make cakes from home and I want an app so I can keep track of orders. "
            "That's basically it, I think."
        ),
        "ground_truth": [
            ("Fatima runs a home bakery alone; there are no employees.", "spec_critical"),
            ("She sells mostly birthday cakes and cupcake bouquets.", "spec_critical"),
            ("Orders come in via Instagram messages and WhatsApp.", "spec_critical"),
            ("She takes roughly 15-20 orders per month.", "spec_critical"),
            ("December and the week before Mother's Day are her busiest periods.", "nice_to_have"),
            ("Orders are written in a paper notebook and dates sometimes get double-booked.", "spec_critical"),
            ("Each cake takes 4-6 hours including decoration.", "spec_critical"),
            ("She can bake at most 2 large cakes per day.", "spec_critical"),
            ("She needs 48 hours notice for an order.", "spec_critical"),
            ("Prices: small cake EUR 25, large cake EUR 45-60, cupcakes EUR 2.50 each.", "spec_critical"),
            ("She takes a 50 percent deposit by bank transfer before baking.", "spec_critical"),
            ("Nut allergies are tracked manually and there was one incident last year.", "spec_critical"),
            ("There is no website; sales go through Instagram only.", "spec_critical"),
            ("She wants to see upcoming orders on one screen.", "spec_critical"),
            ("She wants reminders for unpaid deposits.", "nice_to_have"),
            ("She does not want online payments yet; it is too much admin.", "spec_critical"),
            ("The budget is at most EUR 300 one-time or EUR 15 per month.", "spec_critical"),
            ("She has a laptop and is not technical.", "nice_to_have"),
            ("Customers pick up at her home; she once delivered locally for EUR 5.", "nice_to_have"),
            ("She wants to remember regular customers' preferences.", "nice_to_have"),
            ("She orders flour weekly and wants a simple weekly order list.", "nice_to_have"),
            ("She has no bookkeeping system at all today; income is noted in the notebook.", "nice_to_have"),
        ],
    },
    {
        "id": "clear-2",
        "level": "clear",
        "title": "Dental practice recall system",
        "brief": (
            "I run a 3-chair dental practice with 4,200 registered patients. Our recall rate is "
            "38 percent and the goal is 70 percent within a year. The recall list today is a "
            "static Excel file exported monthly from our practice management system, and the front "
            "desk spends two days a month phoning patients from that list. We want automated "
            "reminders: an SMS six weeks before a recall is due, email as a fallback for patients "
            "without a mobile number, message templates approved by the responsible dentist, SMS "
            "consent recorded per patient, and opt-outs honoured immediately. We want a dashboard "
            "with the recall rate per month and appointments booked versus targeted. Budget is EUR "
            "500 per month and we want to be live within 6 months. Patient data must stay in the EU. "
            "The practice management system vendor wants EUR 8,000 for API access, so we plan a "
            "monthly CSV import of the patient list instead. A second location is planned in 2 years, "
            "so the system must not paint us into a corner on locations. Quarterly recall letters by "
            "post for long-term non-responders stay as they are."
        ),
        "ground_truth": [
            ("The practice has 3 chairs and 6 staff: 2 dentists, 2 hygienists and 2 front-desk staff.", "spec_critical"),
            ("The practice manager is Sanne Verhoeven.", "nice_to_have"),
            ("There are 4,200 registered patients.", "spec_critical"),
            ("The current recall rate is 38 percent; the target is 70 percent within a year.", "spec_critical"),
            ("The recall list today is a static Excel file exported monthly from the practice management system.", "spec_critical"),
            ("The practice management system has no API access; the vendor asks EUR 8,000 for it.", "spec_critical"),
            ("The front desk spends two days a month phoning patients from the Excel list.", "spec_critical"),
            ("Automated SMS reminders six weeks before a recall is due are wanted.", "spec_critical"),
            ("Email reminders are a fallback for patients without a mobile number.", "nice_to_have"),
            ("SMS consent must be recorded per patient.", "spec_critical"),
            ("Reminder templates must be approved by the responsible dentist.", "spec_critical"),
            ("Hygienist check-ups follow a 4-week cycle for adult patients.", "nice_to_have"),
            ("A dashboard is wanted: recall rate per month, appointments booked versus targeted.", "spec_critical"),
            ("The software budget is EUR 500 per month.", "spec_critical"),
            ("Go-live within 6 months.", "spec_critical"),
            ("Patient data must stay in the EU.", "spec_critical"),
            ("A monthly CSV import of the patient list from the practice management system is planned.", "spec_critical"),
            ("Reminder opt-outs must be honoured immediately.", "spec_critical"),
            ("A second location is planned in 2 years; the system must support more locations later.", "nice_to_have"),
            ("One of the two front-desk staff is part-time.", "nice_to_have"),
            ("Quarterly recall letters by post for long-term non-responders stay as they are.", "nice_to_have"),
            ("Success is measured as the recall rate per month from PMS exports.", "spec_critical"),
        ],
    },
    {
        "id": "vague-2",
        "level": "vague",
        "title": "Warehouse shelf-life tracking",
        "brief": (
            "We run a small warehouse distributing food products to restaurants. Sometimes products "
            "sit too long and we either throw them away or sell them close to expiry. We think a "
            "system could help us keep better track of what we have and where. We are not sure "
            "exactly what we need yet."
        ),
        "ground_truth": [
            ("The warehouse is about 900 square metres with roughly 800 products.", "spec_critical"),
            ("The staff are warehouse manager Peter de Wit, 4 pickers and 1 admin.", "spec_critical"),
            ("Products are mostly fresh and semi-perishable food: cheese, sauced meals, baked goods.", "spec_critical"),
            ("Some products have a shelf life as short as 3 days.", "spec_critical"),
            ("Stock today is an Excel list updated twice a day.", "spec_critical"),
            ("Waste last quarter was roughly EUR 4,000 in expired products.", "spec_critical"),
            ("First-expired-first-out is the rule but pickers do not always follow it.", "spec_critical"),
            ("Batch numbers are recorded on delivery but not tracked per pallet.", "spec_critical"),
            ("Restaurants receive deliveries on Tuesday, Thursday and Saturday.", "nice_to_have"),
            ("There are 35 restaurant customers within 50 km.", "spec_critical"),
            ("Alerts for products expiring within 7 days are wanted.", "spec_critical"),
            ("Discounting near-expiry stock is done manually by the sales team; no automatic discounting.", "nice_to_have"),
            ("20-30 suppliers deliver per week.", "nice_to_have"),
            ("There is no barcode scanning today; labels exist but are not scanned.", "spec_critical"),
            ("They are willing to invest in barcode scanning.", "spec_critical"),
            ("The budget is under EUR 15,000 one-time.", "spec_critical"),
            ("A warehouse management system proposal was rejected as too complex.", "nice_to_have"),
            ("Peter wants one overview screen: what expires when, and where.", "spec_critical"),
            ("Pickers use paper pick lists today.", "spec_critical"),
            ("HACCP temperature logs are a separate system and out of scope.", "nice_to_have"),
            ("Full stock count every 6 months; cycle counts are wanted.", "nice_to_have"),
            ("Two new restaurant chains are in the pipeline as growth.", "nice_to_have"),
        ],
    },
    {
        "id": "faint-2",
        "level": "faint",
        "title": "School conference sign-up fix",
        "brief": (
            "Parent-teacher conferences at our school are pure chaos: paper sign-up sheets, double "
            "bookings, parents showing up at the wrong time. I want something that fixes this, but I "
            "really don't know what."
        ),
        "ground_truth": [
            ("The school is a primary school with about 200 pupils in grades 1-6.", "spec_critical"),
            ("Conferences happen twice a year, in October and in March.", "spec_critical"),
            ("Ruud Peeters from the school office coordinates the evening.", "spec_critical"),
            ("Teacher teams run the actual meetings.", "nice_to_have"),
            ("Sign-up today is a paper sheet in the staff room plus an email round.", "spec_critical"),
            ("About 350 parent-teacher pairs are scheduled in one evening.", "spec_critical"),
            ("Each meeting slot is 10 minutes.", "spec_critical"),
            ("About 15 double bookings happen per conference.", "spec_critical"),
            ("Teachers get a printed list per class; the lists are handwritten and hard to read.", "nice_to_have"),
            ("Parents who missed the sign-up walk in anyway and are handled at the door.", "spec_critical"),
            ("Online sign-up with time slots per teacher is wanted.", "spec_critical"),
            ("Automatic rescheduling when a parent cancels would be nice.", "nice_to_have"),
            ("There are 2 teachers per class and 4 classes per grade.", "nice_to_have"),
            ("8 classrooms are available for the evening.", "spec_critical"),
            ("A printed fallback for parents without internet is wanted.", "nice_to_have"),
            ("Reminders one week before and one day before are wanted.", "nice_to_have"),
            ("There is no budget for commercial scheduling software; free or open source is preferred.", "spec_critical"),
            ("The school has a WordPress website where a sign-up page could be embedded.", "nice_to_have"),
            ("Parent email addresses exist in the pupil registration system.", "spec_critical"),
            ("The evening runs from 16:30 to 20:30.", "spec_critical"),
            ("Interpreters are needed for 12 families and must be scheduled too.", "nice_to_have"),
            ("Success means zero double bookings at the next conference.", "spec_critical"),
        ],
    },
]

VALID_TAGS = {"spec_critical", "nice_to_have"}


def validate() -> None:
    ids = [idea["id"] for idea in IDEAS]
    assert len(ids) == len(set(ids)) == 6, f"expected 6 unique idea ids, got {ids}"
    levels = [idea["level"] for idea in IDEAS]
    assert sorted(levels) == ["clear", "clear", "faint", "faint", "vague", "vague"], f"level mix wrong: {levels}"
    for idea in IDEAS:
        assert idea["level"] in LEVELS, idea["id"]
        assert idea["brief"].strip(), idea["id"]
        facts = idea["ground_truth"]
        assert 15 <= len(facts) <= 25, f"{idea['id']}: {len(facts)} facts outside 15-25"
        texts = []
        for fact in facts:
            assert isinstance(fact, tuple) and len(fact) == 2, f"{idea['id']}: bad fact entry {fact!r}"
            text, tag = fact
            assert tag in VALID_TAGS, f"{idea['id']}: bad tag {tag!r}"
            assert text.strip() == text and len(text) > 10, f"{idea['id']}: bad fact {text!r}"
            texts.append(text)
        assert len(texts) == len(set(texts)), f"{idea['id']}: duplicate facts"
        # facts must not appear verbatim inside the brief for vague/faint ideas
        if idea["level"] in ("vague", "faint"):
            for text in texts:
                assert text not in idea["brief"], f"{idea['id']}: fact leaks into brief: {text!r}"


def main() -> None:
    validate()
    payload = {
        "version": 1,
        "created": "2026-12-16",
        "note": (
            "Synthetic ideas for the RS1 baseline spike (idea refiner). Fictional; evaluator-side "
            "hidden ground truth. Never enters the brief or the session state. Fact lists are "
            "embedded verbatim in the matching persona file by _build_personas.py."
        ),
        "levels": LEVELS,
        "ideas": [
            {
                "id": idea["id"],
                "level": idea["level"],
                "title": idea["title"],
                "brief": idea["brief"],
                "ground_truth": [{"fact": text, "tag": tag} for text, tag in idea["ground_truth"]],
            }
            for idea in IDEAS
        ],
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    for idea in IDEAS:
        crit = sum(1 for _, tag in idea["ground_truth"] if tag == "spec_critical")
        print(f"  {idea['id']:>8} [{idea['level']:>5}] {len(idea['ground_truth'])} facts ({crit} spec_critical)")


if __name__ == "__main__":
    main()