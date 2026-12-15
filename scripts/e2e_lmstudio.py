#!/usr/bin/env python3
"""Real end-to-end test against a live model backend — DESIGN §8's manual checklist, automated.

Starts its own server (the **real** gateway, no fakes) on a free port, drives one full interview to
completion with canned stakeholder answers, then verifies every artifact is downloadable through the API.

Works with whichever provider `config.yaml` (or `BA_PROVIDER`) selects — LM Studio or Strata::

    python scripts/e2e_lmstudio.py                          # whatever model the provider serves
    python scripts/e2e_lmstudio.py --provider strata        # force the Strata lane
    python scripts/e2e_lmstudio.py --model qwen3.8-27b      # pin a specific id
    python scripts/e2e_lmstudio.py --request-changes-first  # also exercise the "Request changes" path
    python scripts/e2e_lmstudio.py --rag                    # index a document and check retrieval end-to-end
    python scripts/e2e_lmstudio.py --simulate-stakeholder   # the engine answers its own questions (see below)
    python scripts/e2e_lmstudio.py --simulate-approval      # the engine's sponsor lane signs the summary (see below)
    python scripts/e2e_lmstudio.py --simulate-all           # both: the brief is the only scripted input
    python scripts/e2e_lmstudio.py --brief-index 2          # rotate to another brief (see BRIEFS below)
    python scripts/e2e_lmstudio.py --language es --brief "<spanish brief>"  # a Spanish session (default en)

``--simulate-stakeholder`` replaces this harness's scripted stakeholder with the engine's own. The default driver
answers every question from ``ANSWER_RULES``/``DEFAULT_ANSWER`` below, which is a nine-rule keyword table: it bounds
what any arm can ever elicit (``docs/baseline/10-*`` §5.6 measured 108 answers drawn from 42 distinct strings, and
``knowledge_chars=0`` on every question of every arm session, so the answer-time corpus block never existed). With the
flag the session is created with ``model_overrides["human"]`` set, which is the condition
``workflow._human_model`` tests, so the engine routes each question through ``_simulate_stakeholder_answer`` — the
path that retrieves the witness block and records its size on the question. Use this for anything that measures the
answer path or claim provenance; the scripted driver is only fit for plumbing tests.

``--simulate-approval`` does the same for the sign-off gate, which until now this driver always scripted: every leg in
``docs/baseline/10-*`` ended with a ``POST /approve`` this harness sent itself, so "reached done" was a statement about
the harness. With the flag the session carries ``model_overrides["approver"]``, the condition
``workflow._approver_model`` tests, and the engine puts the rendered summary to a model sponsor
(``prompts/approver.md.j2``) which answers ``approve`` or ``changes``. ``--simulate-all`` sets both, and is what a
measurement leg should use: brief in, everything else model-generated. The shipped product keeps the gate human —
``roles["approver"].model`` is unset in every profile, so a model signs off only for a session that names the lane.

Three briefs are defined below and ``--brief-index`` rotates between them, because a single brief makes every leg a
measurement of that one brief: §5.11's corpus-OFF win (14 NFR ids, 15 of 19 categories) versus corpus-ON (0 NFR ids,
8 of 19) was one run each, on the same paragraph. The alternates stay in the same family — an internal insurance
process app with a REST integration, a demand peak and regulated data — because the pinned corpus is an NFR checklist
for exactly that kind of project; a brief the corpus plainly does not apply to would confound the corpus arm with
topic drift. Index 0 is the paragraph every earlier leg used, so the series stays comparable.

Exit code 0 = run reached ``done`` and every artifact downloaded; anything else prints what failed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import httpx  # noqa: E402
import uvicorn  # noqa: E402

from ba_agent.cli import configure_console  # noqa: E402
from ba_agent.config import get_config  # noqa: E402
from ba_agent.server.app import create_app  # noqa: E402

# Rotated briefs, index 0 first. Kept one paragraph and in the same family on purpose: the pinned corpus is an NFR
# checklist for an internal insurance process app with a REST integration, a demand peak and regulated data, so an
# out-of-family brief would measure topic fit rather than the corpus. Leg series must name which index it ran.
BRIEFS: tuple[str, ...] = (
    # 0 — the paragraph every leg in docs/baseline/10-* up to this change used.
    "We need a portal for insurance brokers to submit and track claims. Today everything is email. "
    "About 300 brokers, peak in winter, must integrate with the existing policy system over REST.",
    # 1 — same shape of system, different actors and peak.
    "We need a workspace where underwriters assemble and review commercial policy wordings at renewal. "
    "Today it is email threads and a shared drive. About 120 underwriters and 20 reviewers, a hard peak in the "
    "January renewal window, and the workspace has to pull current terms from the existing policy administration "
    "system over REST. Policyholder data is regulated, so who may see and change what has to be controlled.",
    # 2 — same shape of system, different workflow and retention rule.
    "We need a desk where claims adjusters handle disputes against denied insurance claims. "
    "Right now it is email plus spreadsheets. Around 60 adjusters and 15 supervisors, disputes spike after storm "
    "events, and the desk must read claim and policy detail from the existing system over REST. Every decision has "
    "to be auditable and kept for seven years, and only the assigned adjuster may change it.",
)
BRIEF = BRIEFS[0]

# Keyword-routed canned stakeholder answers: specific enough that triage can extract real requirements,
# generic enough to fit whatever the interviewer asks about this domain.
ANSWER_RULES: list[tuple[tuple[str, ...], str]] = [
    (
        ("who", "actor", "user group", "role", "stakeholder"),
        "Three actor groups: brokers (about 300 of them) submit and track their own claims; internal claims "
        "adjusters review, approve or reject claims and assign follow-ups; managers get read-only dashboards. "
        "Brokers sign in with the credentials they already use for the policy system.",
    ),
    (
        ("how many", "volume", "peak", "scale", "per month", "concurrent"),
        "Roughly 400 claims per month, spiking to about three times that in winter (around 1,200). We expect "
        "about 50 concurrent users at peak. Each claim can carry up to 10 attachments.",
    ),
    (
        ("integrat", "api", "policy system", "rest"),
        "The portal must call the existing policy system over REST: validate the broker's policy number when a "
        "claim is opened, and push approved claims back for payment processing. The API is documented; it "
        "rate-limits to 10 requests per second per client.",
    ),
    (
        ("attachment", "upload", "document", "file"),
        "Attachments are PDFs, images (JPG/PNG) and Office documents, up to 25 MB each, max 10 files per claim. "
        "Uploads must survive a dropped connection — brokers often work from poor connections.",
    ),
    (
        ("track", "status", "workflow", "state", "lifecycle"),
        "A claim moves through: submitted, under review, approved or rejected, then payment requested and "
        "closed when approved. Brokers need to see the current state plus a history of every change; adjusters "
        "are the ones who move claims between states.",
    ),
    (
        ("security", "auth", "access", "permission"),
        "Brokers can only see their own claims; adjusters see all claims in their region; managers see "
        "everything read-only. Sessions must time out after 15 minutes of inactivity, and every state change is "
        "logged with user and timestamp.",
    ),
    (
        ("report", "export", "dashboard"),
        "Managers need a monthly report: claims by status, average handling time, rejection reasons — exportable "
        "to CSV. No real-time analytics needed for v1.",
    ),
    (
        ("notification", "email", "alert"),
        "Email notifications when a claim changes state (to the broker) and when a new claim arrives (to the "
        "on-duty adjuster). No SMS or push in v1.",
    ),
    (
        ("priority", "deadline", "timeline", "mvp", "phase"),
        "MVP target is three months: submission, tracking and the policy-system integration are must-haves. "
        "Reports and dashboards can wait for phase 2. The email intake process runs in parallel until cutover.",
    ),
]

DEFAULT_ANSWER = (
    "Keep it simple: brokers submit a claim with attachments, adjusters review it against the policy data "
    "from the existing REST API, and everyone can see the current status at any time. Anything not covered "
    "here can be decided in phase 2."
)

CONFIRM_ANSWER = "Yes, that matches what we do today."


def canned_answer(question: dict) -> str:
    text = (question.get("text") or "").lower()
    if question.get("kind") == "confirm" or text.startswith(("is ", "are ", "do you confirm", "correct?")):
        return CONFIRM_ANSWER
    for keywords, answer in ANSWER_RULES:
        if any(k in text for k in keywords):
            return answer
    return DEFAULT_ANSWER


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


#: F31-7 (task 4.1): the durability record used to be stdout-only - a crash before the shell's
#: redirection was set up, or a launch that forgot `> leg.log`, lost the config sha, deadline and
#: provider lines that every later forensic pass had to reconstruct. Every log() line also lands
#: in a per-run driver log file, opened at main() start, independent of redirection.
_DRIVER_LOG: Path | None = None


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    if _DRIVER_LOG is not None:
        try:
            with _DRIVER_LOG.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass  # a log file must never sink the leg it is logging


def get_json_or_fail(
    client: httpx.Client, url: str, *, params: dict[str, Any] | None = None, what: str
) -> tuple[Any, str | None]:
    """GET ``url`` and decode JSON; return ``(payload, None)`` or ``(None, FAIL line)``.

    For the one-shot read sites after the run: a dead server, an error status or a non-JSON
    body must never surface as a traceback. The 2026-12-14 es leg's driver polled a session
    whose server died mid-run and exited on a raw ``httpx.ConnectError`` with no FAIL line,
    so the run left no verdict in the log. The poll loop is the only site that retries a busy
    server (a ``TimeoutException`` there is a dropped tick, not a failure), so every other
    transport error — including every timeout flavour — is a failure line here.
    """
    try:
        response = client.get(url, params=params)
    except httpx.HTTPError as exc:
        return None, f"FAIL: {what}: the server did not answer ({type(exc).__name__}: {exc})"
    if response.status_code != 200:
        return None, f"FAIL: {what}: server answered {response.status_code} {response.text[:200]}"
    try:
        return response.json(), None
    except ValueError:
        return None, f"FAIL: {what}: the response was not JSON: {response.text[:200]}"


def read_session_state(response: httpx.Response) -> tuple[dict[str, Any] | None, str | None]:
    """Decode a session-detail response into ``(state, None)``, or ``(None, FAIL line)``.

    The poll loop's contract: only a 200 whose body is a JSON object carrying the fields the
    driver branches on (``phase``/``status``/``awaiting``) is usable. The pre-fix code fed
    ``state["phase"]`` off an unchecked ``.json()`` body, so any error object reaching it
    exited the run as a raw KeyError with no verdict line (the 2026-12-14 es leg shape).
    """
    if response.status_code != 200:
        return None, f"FAIL: session read -> {response.status_code} {response.text[:300]}"
    try:
        state = response.json()
    except ValueError:
        return None, f"FAIL: session read returned a non-JSON body: {response.text[:300]}"
    if not isinstance(state, dict) or not {"phase", "status", "awaiting"} <= state.keys():
        return None, f"FAIL: session read returned an unusable body: {str(state)[:300]}"
    return state, None


def build_session_payload(brief: str, title: str, language: str, model_overrides: dict[str, str]) -> dict[str, Any]:
    """The ``POST /api/sessions`` body. ``language`` rides here: the API defaults to "en", so a
    Spanish leg that forgot the flag would silently run in English — the metadata check at the
    end of the run is the backstop, this is the send site.
    """
    return {
        "brief": brief,
        "title": title,
        "language": language,
        "model_overrides": model_overrides,
    }


def language_mismatch(meta: dict[str, Any] | None, requested: str) -> str | None:
    """Problem text when the delivered bundle's ``metadata.json`` language disagrees with the
    run's ``--language``; ``None`` when it matches, or when metadata is missing (that has its
    own failure line — the language check must not pile a second one on top).
    """
    if meta is None:
        return None
    delivered = meta.get("language")
    if delivered == requested:
        return None
    return (
        f"language: metadata.json records {delivered!r} but the run requested {requested!r} — "
        f"the bundle did not ship in the requested language"
    )


def main() -> int:
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--provider",
        choices=("lmstudio", "strata"),
        default=None,
        help="override config.yaml's provider for this run",
    )
    parser.add_argument("--model", default=None, help="chat model id (default: first served chat model)")
    parser.add_argument(
        "--language",
        choices=("en", "es"),
        default="en",
        help=(
            "session language sent when creating the session (default en); with --resume, the language of "
            "the session being resumed. The run FAILs when the delivered bundle's metadata.json records a "
            "different language."
        ),
    )
    parser.add_argument("--rag", action="store_true", help="index a sample document and verify retrieval")
    parser.add_argument(
        "--resume", metavar="SESSION_ID", help="drive an existing session instead of creating a new one"
    )
    parser.add_argument(
        "--brief",
        default=None,
        help="one-paragraph project idea; overrides --brief-index. This is the only scripted product input.",
    )
    parser.add_argument(
        "--brief-index",
        type=int,
        default=0,
        metavar="N",
        help=f"which of the {len(BRIEFS)} rotated briefs to run (0-based; 0 = the paragraph every earlier leg used)",
    )
    parser.add_argument(
        "--request-changes-first",
        action="store_true",
        help="send one 'Request changes' at the approval gate before approving (scripted; not with --simulate-approval)",
    )
    parser.add_argument(
        "--simulate-stakeholder",
        action="store_true",
        help="let the engine answer its own questions (model_overrides['human']) instead of this driver's canned table",
    )
    parser.add_argument(
        "--simulate-approval",
        action="store_true",
        help="let the engine's sponsor lane (model_overrides['approver']) sign the summary instead of this driver posting /approve",
    )
    parser.add_argument(
        "--simulate-all",
        action="store_true",
        help="--simulate-stakeholder and --simulate-approval together: the brief is the only scripted input",
    )
    parser.add_argument(
        # `--persona` is the alias the design document's recipe uses, and the one an operator reaches for
        # under time pressure; `--persona-file` stays for the arm scripts that pass an explicit path.
        "--persona-file",
        "--persona",
        default=None,
        metavar="PATH",
        help=(
            "staged as <root>/prompts/human.md.j2 for this run (the arm's simulated-stakeholder "
            "persona); its sha256 is logged, written to the bundle as persona_hash.txt and recorded in "
            "metadata.json as simulator_persona. A bare name resolves under prompts/personas/ (e.g. `oracle`)"
        ),
    )
    parser.add_argument("--deadline-minutes", type=float, default=45.0)
    args = parser.parse_args()

    simulate_stakeholder = args.simulate_all or args.simulate_stakeholder
    simulate_approval = args.simulate_all or args.simulate_approval
    if args.brief is None:
        if not 0 <= args.brief_index < len(BRIEFS):
            parser.error(f"--brief-index must be 0..{len(BRIEFS) - 1}")
        brief = BRIEFS[args.brief_index]
    else:
        brief = args.brief
    if args.request_changes_first and simulate_approval:
        parser.error(
            "--request-changes-first scripts the rejection this driver is meant to stop scripting; "
            "drop it, or let the sponsor lane decide (a 'changes' verdict is what the approver prompt asks for)"
        )

    global _DRIVER_LOG
    # #39-F1/F2: PID suffix so two legs started in the same second cannot share one file, and
    # create the e2e reports root so a fresh clone's tee does not silently no-op.
    _e2e_dir = ROOT / ".scratch" / "reports" / "e2e"
    _e2e_dir.mkdir(parents=True, exist_ok=True)
    _DRIVER_LOG = _e2e_dir / f"e2e_driver_{time.strftime('%Y%m%d-%H%M%S')}_{os.getpid()}.log"

    config = get_config()
    # Durability (leg ba-20261204-060703 left no artifact naming the config that actually loaded
    # or the deadline flag it ran under - both were reconstructed from memory afterwards).
    _cfg_src = Path(os.environ.get("BA_CONFIG") or (ROOT / "config.yaml"))
    try:
        _cfg_sha = hashlib.sha256(_cfg_src.read_bytes()).hexdigest()[:16]
    except OSError:
        _cfg_sha = "MISSING"
    log(
        f"config source: {_cfg_src} sha256={_cfg_sha}; deadline_minutes={args.deadline_minutes}; "
        f"provider={config.provider} (cli override={args.provider})"
    )
    if args.provider:
        config.provider = args.provider
    persona_hash = ""
    persona_target: Path | None = None
    persona_saved: bytes | None = None
    if args.persona_file:
        persona_path = Path(args.persona_file)
        if not persona_path.exists():
            #: A bare name is a persona shipped in the repo, so the happy-path oracle is `--persona oracle`
            #: rather than a path the operator has to remember. `human_oracle.md.j2` answers every question with
            #: its baseline, target, owner and cadence, which is the only way to measure whether the deliverable
            #: can reach zero `TBD` when nothing is actually missing from the interview.
            shipped = ROOT / "prompts" / "personas" / f"{args.persona_file}.md.j2"
            if not shipped.exists():
                # The happy-path shorthand is a bare name (`oracle`), but the file it names is
                # `human_oracle.md.j2` — resolve the human-persona prefix as well.
                prefixed = ROOT / "prompts" / "personas" / f"human_{args.persona_file}.md.j2"
                if prefixed.exists():
                    shipped = prefixed
            if shipped.exists():
                persona_path = shipped
            else:
                parser.error(f"--persona-file not found: {persona_path} (nor {shipped})")
        # ba_agent.prompts resolves paths.prompts_dir against config.root and only falls
        # back to the repo when the directory itself is missing — so an arm persona must
        # stage the WHOLE template set into the arm root first, then swap human.md.j2.
        # A lone copy in a fresh prompts/ dir would shadow nothing and silently run the
        # shipped persona (each arm's yaml pins its own root).
        prompts_dest = Path(config.root) / config.paths.prompts_dir
        if not prompts_dest.exists():
            shutil.copytree(ROOT / "prompts", prompts_dest)
        # copy2 leaves no way back, and with the repo-root config (`get_config` ignores BA_CONFIG) the
        # staged persona lands ON the committed prompts/human.md.j2 and stays there after the run -
        # observed on the 2026-12-03 leg, where the oracle overwrote the shipped persona. Snapshot the
        # target first; the finally unstages it.
        persona_target = prompts_dest / "human.md.j2"
        persona_saved = persona_target.read_bytes() if persona_target.exists() else None
        shutil.copy2(persona_path, persona_target)
        persona_hash = hashlib.sha256(persona_path.read_bytes()).hexdigest()[:16]
        log(f"persona staged: {persona_path} -> {prompts_dest / 'human.md.j2'} sha256={persona_hash}")
    # Provenance for forensics (task 4.8b): an arm config's `paths:` entries are ABSOLUTE, so
    # the store/artifacts can land in a directory the operator did not intend - the 2026-12-04
    # re-arm run wrote to the morning leg's root until the yaml was repointed. Name them up front.
    log(
        f"state store: {config.root / config.paths.state_dir}; outputs: "
        f"{config.root / config.paths.outputs_dir}; prompts: {config.root / config.paths.prompts_dir}"
    )
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(config), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, name="e2e-server", daemon=True).start()

    base_url = f"http://127.0.0.1:{port}"
    client = httpx.Client(base_url=base_url, timeout=30.0)
    deadline = time.time() + args.deadline_minutes * 60

    try:
        # -- wait for the server -------------------------------------------------
        while time.time() < deadline:
            try:
                if client.get("/api/health").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        else:
            log("FAIL: server did not come up")
            return 1

        # The health payload's reachability test is the gateway's own model list (`reachable = bool(models)`),
        # so a cold gateway reads as `backend_unreachable` for the first second or two even though the HTTP probe
        # above already returned 200 - that check proves only that the app is listening. Poll for the payload and
        # keep the cap short, so a genuinely unloaded backend still fails fast, and name what was probed in the
        # failure so "wrong port" and "no models served" are distinguishable from the log line alone.
        startup_cap = time.time() + 90
        while True:
            health = client.get("/api/health").json()
            if health["status"] == "ok" or time.time() > startup_cap:
                break
            time.sleep(1.0)
        if health["status"] != "ok":
            probed = health.get("gateway") or {}
            log(
                f"FAIL: the model backend is unreachable ({health['status']}) after 90s: "
                f"provider={probed.get('provider')} base_url={probed.get('base_url')} "
                f"chat_models={len(probed.get('chat_models') or [])} loaded={probed.get('loaded')}"
            )
            return 1

        # -- pick the model ------------------------------------------------------
        catalog = client.get("/api/models").json()
        served = [m["id"] for m in catalog["chat_models"] if m.get("state") != "unavailable"]
        model_id = args.model or catalog.get("default_model") or (served[0] if served else None)
        if not model_id:
            log("FAIL: the provider served no chat models — pass --model or load one first")
            return 1
        log(f"server up on :{port}; provider={catalog['provider']} model={model_id!r}")

        # -- create the session (per-session routing, global settings untouched) -
        if args.resume:
            sid = args.resume
            response = client.get(f"/api/sessions/{sid}")
            if response.status_code != 200:
                log(f"FAIL: unknown session {sid}")
                return 1
            state = response.json()
            log(
                f"resuming session {sid} (phase={state['phase']} status={state['status']}) — "
                f"using its stored model routing"
            )
            response = client.post(f"/api/sessions/{sid}/resume")
            if response.status_code != 200:
                log(f"FAIL: resume -> {response.status_code} {response.text}")
                return 1
        else:
            # `human` in the overrides is what `workflow._human_model` looks for: set, and the engine answers its own
            # questions through the simulated-stakeholder path (with the witness block); unset, and this driver has to
            # answer, which is the scripted path the docstring warns about.
            overrides = {"default": model_id}
            if simulate_stakeholder:
                overrides["human"] = model_id
            if simulate_approval:
                # `approver` is what `workflow._approver_model` looks for, and `session_model` reads it back for the
                # lane. The `"default"` entry above deliberately does NOT activate it: the gate stays a real person
                # unless this leg names the lane (scripts/e2e_lmstudio.py --simulate-approval).
                overrides["approver"] = model_id
            response = client.post(
                "/api/sessions",
                json=build_session_payload(brief, f"E2E {time.strftime('%Y-%m-%d %H:%M')}", args.language, overrides),
            )
            if response.status_code != 200:
                log(f"FAIL: create session -> {response.status_code} {response.text}")
                return 1
            sid = response.json()["session"]["id"]
            lanes = "+".join(sorted(k for k in overrides if k != "default")) or "none"
            log(f"session {sid} created; language={args.language}; model lanes: {lanes}")
            log(f"brief-index={args.brief_index}")
            log(f"brief: {brief}")

        answered: set[int] = set()
        requested_changes = False
        last_phase = ""
        outcome: str | None = None

        # -- drive the run ---------------------------------------------------------
        while time.time() < deadline:
            try:
                response = client.get(f"/api/sessions/{sid}", timeout=120.0)
            except httpx.TimeoutException:
                # A detailed session summary reads the whole spec (assemble/lint over ~100 KB) on the
                # server's event loop, so during a long pass it can outlast the client's default 30 s read
                # timeout. That is a busy server, not a dead one: log it, drop the tick, keep driving
                # against the deadline. (Measured: a 70-minute leg died on one such timeout at review.)
                log("session read timed out — server busy, retrying this tick")
                time.sleep(2.0)
                continue
            except httpx.HTTPError as exc:
                # The 2026-12-14 es leg: its server died mid-run (the pinned worktree was removed
                # from under it) and the driver exited on a raw ConnectError traceback with no
                # verdict line. A lost server is a failed run: say so, and exit 1.
                log(f"FAIL: lost the server while polling session {sid} ({type(exc).__name__}: {exc})")
                return 1
            state, read_fail = read_session_state(response)
            if state is None:
                log(read_fail or "FAIL: session read returned no state")
                return 1
            phase, status, awaiting = state["phase"], state["status"], state["awaiting"]
            if (phase, status) != last_phase:
                log(f"phase={phase} status={status} awaiting={awaiting}")
                last_phase = (phase, status)

            question = state.get("pending_question")
            if awaiting == "answer" and question and question["id"] not in answered:
                if simulate_stakeholder:
                    # The engine owns this answer now; posting here would win the race and leave the witness block
                    # unsampled, which is the whole thing this mode exists to measure.
                    time.sleep(2.0)
                    continue
                answer = canned_answer(question)
                log(f"Q{question['id']} ({question.get('subject', '?')}): {question['text'][:100]}...")
                response = client.post(
                    f"/api/sessions/{sid}/answer", json={"question_id": question["id"], "answer": answer}
                )
                if response.status_code == 200:
                    answered.add(question["id"])
                    log(f"    A: {answer[:100]}...")
                elif response.status_code != 409:  # 409 = already resolved, harmless race
                    log(f"FAIL: answer -> {response.status_code} {response.text}")
                    return 1

            if awaiting == "approval" and simulate_approval:
                # The sponsor lane decides: the engine renders the summary, puts it to `prompts/approver.md.j2`, and
                # applies the verdict through `_apply_approval(source="simulated")`. Posting here would race it and
                # put a scripted signature back into the measurement. The final gate goes through the same lane:
                # the modelled sponsor confirms the stories, applies the fixes and acknowledges the open items,
                # and the decision lands in metadata.json where the assertions below read it back.
                time.sleep(2.0)
                continue

            if awaiting == "approval":
                if phase == "final":
                    # The post-assembly gate (R4/R5): this driver plays the sponsor. It accepts the register's
                    # own proposal — confirm every derived story, apply every proposed fix — and acknowledges
                    # the open gate items, which is what clears the hold. The JSON rides the `notes` field of the
                    # same endpoint; metadata.json records what was acknowledged, so a hold can be seen in the
                    # delivered bundle rather than only in the event log.
                    gate = state.get("final_gate") or {}
                    payload = {
                        "stories": {s["id"]: "confirmed" for s in gate.get("stories", [])},
                        "fixes": {f["id"]: "applied" for f in gate.get("fixes", [])},
                        "acknowledge": list(gate.get("gate_items", [])),
                    }
                    response = client.post(
                        f"/api/sessions/{sid}/approve",
                        json={"approved": True, "notes": json.dumps(payload)},
                    )
                    log(
                        f"final gate: approved — {len(payload['stories'])} story(s) confirmed, "
                        f"{len(payload['fixes'])} fix(es) applied, {len(payload['acknowledge'])} item(s) acknowledged"
                    )
                elif args.request_changes_first and not requested_changes:
                    requested_changes = True
                    response = client.post(
                        f"/api/sessions/{sid}/approve",
                        json={
                            "approved": False,
                            "notes": "Please add the winter peak (3x normal volume) to the non-functional requirements.",
                        },
                    )
                    log("approval gate: sent 'Request changes'")
                else:
                    response = client.post(f"/api/sessions/{sid}/approve", json={"approved": True})
                    log("approval gate: approved summary")
                if response.status_code != 200:
                    log(f"FAIL: approve -> {response.status_code} {response.text}")
                    return 1

            if status == "done":
                outcome = "done"
                break
            if status in ("error", "cancelled"):
                outcome = f"{status}: {state.get('error')}"
                break
            # Nudge a session that is neither waiting on the human nor running: without this the harness
            # idles until the deadline if a background task ended without scheduling the next step.
            if not state.get("busy") and awaiting == "none" and status != "done":
                response = client.post(f"/api/sessions/{sid}/resume")
                if response.status_code not in (200, 409):
                    log(f"FAIL: resume -> {response.status_code} {response.text}")
                    return 1
            time.sleep(1.0)

        if outcome is None:
            log(f"FAIL: deadline ({args.deadline_minutes} min) reached; last phase={last_phase}")
            return 1
        log(f"run finished -> {outcome}")
        if not str(outcome).startswith("done"):
            #: Verdict first: a session that ended in error/cancel must leave a FAIL line even
            #: when the server is too far gone to answer the sign-off read (the 2026-12-14 es
            #: leg exited without one).
            log(f"FAIL: session {sid} ended with outcome '{outcome}'")

        # Who signed the document? The APPROVAL event carries `source` — "human" for a posted /approve, "simulated"
        # for the sponsor lane — which is the difference between "the model finished the run" and "the harness clicked
        # approve" (§5.7). Log it on every leg, pass or fail.
        signoffs: list[dict] = []
        signoff_events, signoff_fail = get_json_or_fail(
            client, f"/api/sessions/{sid}/events", params={"limit": 500}, what="sign-off event read"
        )
        if signoff_fail:
            log(signoff_fail)
            return 1
        if not isinstance(signoff_events, list):
            log(f"FAIL: sign-off event read returned a non-list body: {str(signoff_events)[:200]}")
            return 1
        for event in signoff_events:
            if event.get("type") != "approval":
                continue
            payload = event.get("payload")
            if isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except ValueError:
                    continue
            if isinstance(payload, dict) and "approved" in payload:
                signoffs.append(payload)
        for payload in signoffs:
            log(f"sign-off: approved={payload['approved']} source={payload.get('source', '?')}")
        if not signoffs:
            log("sign-off: no APPROVAL decision event recorded")

        if not str(outcome).startswith("done"):
            events, events_fail = get_json_or_fail(
                client, f"/api/sessions/{sid}/events", params={"limit": 200}, what="failure event dump"
            )
            if events_fail:
                #: Best-effort forensics: the FAIL line above is the verdict; a server too far
                #: gone to answer the dump must not turn it into a traceback.
                log(f"  (event dump unavailable: {events_fail})")
            elif isinstance(events, list):
                for event in events[-15:]:
                    log(f"  last event {event.get('type')}: {str(event.get('payload'))[:200]}")
            return 1

        # -- verify artifacts through the API --------------------------------------
        detailed, detailed_fail = get_json_or_fail(client, f"/api/sessions/{sid}", what="session detail read")
        if detailed_fail:
            log(detailed_fail)
            return 1
        artifacts = detailed.get("artifacts") if isinstance(detailed, dict) else None
        if not isinstance(artifacts, list):
            log("FAIL: session detail carried no artifact list")
            return 1
        log(f"artifacts registered: {[a['name'] for a in artifacts]}")
        failures = []
        for artifact in artifacts:
            response = client.get(f"/api/artifacts/{sid}/{artifact['name']}")
            ok = response.status_code == 200 and len(response.content) > 0
            log(f"  download {artifact['name']}: {response.status_code} ({len(response.content)} bytes)")
            if not ok:
                failures.append(artifact["name"])

        # -- event summary (ladder behaviour, warnings) -----------------------------
        events, events_fail = get_json_or_fail(
            client, f"/api/sessions/{sid}/events", params={"limit": 2000}, what="event summary read"
        )
        if events_fail:
            log(events_fail)
            return 1
        if not isinstance(events, list):
            log(f"FAIL: event summary read returned a non-list body: {str(events)[:200]}")
            return 1
        by_type: dict[str, int] = {}
        for event in events:
            by_type[event["type"]] = by_type.get(event["type"], 0) + 1
        log(f"event counts: {by_type}")
        warnings = [e for e in events if e["type"] == "warning"]
        for event in warnings[:20]:
            log(f"  warning [{event.get('step', '')}]: {str(event.get('payload'))[:180]}")

        # -- RAG: index a document, search it, and make sure it reached a prompt ----
        if args.rag:
            policy_text = (
                "Claims Policy PR-44. A claim must be opened within 30 days of the incident. "
                "Claims above 5000 EUR require a senior adjuster and a second review. "
                "Duplicate claims are detected by policy number plus incident date. "
                "Payment is issued to the broker within five working days of approval."
            )
            response = client.post(
                "/api/knowledge/upload",
                files={"file": ("claims_policy.txt", policy_text, "text/plain")},
            )
            if response.status_code != 200:
                log(f"FAIL: knowledge upload -> {response.status_code} {response.text}")
                return 1
            status, status_fail = get_json_or_fail(client, "/api/knowledge/status", what="knowledge status read")
            if status_fail:
                log(status_fail)
                return 1
            log(
                f"knowledge: {status['document_count']} doc(s), {status['chunks']} chunk(s), "
                f"bm25={status['bm25']} vector={status['vector_search']} ({status['vector_search_reason']})"
            )
            hits = client.post("/api/knowledge/search", json={"query": "senior adjuster threshold", "k": 3}).json()
            if not hits:
                log("FAIL: searching the indexed policy returned nothing")
                return 1
            log(f"  search hits: {len(hits)}; top: {str(hits[0].get('text', ''))[:120]}")
            modes = sorted({h.get("mode", "") for h in hits})
            log(f"  retrieval modes used: {modes}")
            if status["vector_search"] and modes == ["bm25"]:
                log("FAIL: vector search is reported on but no hit used a vector score")
                return 1

        # -- post-delivery chat: does the tool channel still work on a finished run? --
        # The chat turn runs the agent synchronously (model call plus tool calls), which is far slower than the
        # 30 s the client uses for polling; a live run lost its chat evidence to ReadTimeout here after every
        # artifact had been downloaded.
        response = client.post(
            f"/api/sessions/{sid}/chat",
            json={
                "message": "Which requirement covers the attachment size limit, and what did the policy "
                "document say about senior adjusters?"
            },
            timeout=300.0,
        )
        if response.status_code != 200:
            log(f"FAIL: post-delivery chat -> {response.status_code} {response.text}")
            return 1
        reply = response.json()
        log(
            f"chat reply: {len(str(reply.get('reply', '')))} chars, {reply.get('tool_calls', 0)} tool call(s), "
            f"model={reply.get('model')}"
        )
        if not reply.get("ok"):
            log(f"FAIL: chat agent errored: {reply.get('error')}")
            return 1
        if not str(reply.get("reply", "")).strip():
            log("FAIL: the chat agent returned an empty reply")
            return 1

        # -- on-disk deliverables ----------------------------------------------------
        out_dir = ROOT / config.paths.outputs_dir / sid
        spec_path = out_dir / "functional_specification.md"
        if spec_path.exists():
            spec_text = spec_path.read_text(encoding="utf-8")
            log(
                f"spec: {len(spec_text)} chars, appendix={'Appendix A' in spec_text}, "
                f"sections={spec_text.count(chr(10) + '## ')}"
            )
        else:
            failures.append("functional_specification.md (missing on disk)")

        metadata_path = out_dir / "metadata.json"
        meta: dict | None = None
        if metadata_path.exists():
            meta = json.loads(metadata_path.read_text(encoding="utf-8"))
            log(f"metadata: {json.dumps(meta, ensure_ascii=False)[:400]}")
            #: Language backstop: the create call now sends `language`, but a resumed session or
            #: a server-side default must not pass silently — metadata.json is the delivery-side
            #: proof of which language the bundle actually shipped in.
            mismatch = language_mismatch(meta, args.language)
            if mismatch:
                failures.append(mismatch)
            else:
                log(f"language: metadata.json matches the requested {args.language!r}")
        if persona_hash:
            (out_dir / "persona_hash.txt").write_text(
                f"{persona_hash}\t{Path(args.persona_file).name}\n", encoding="utf-8"
            )

        # The PDF-QA verdict is part of PASS, not advice (arm D: this line printed PASS while its
        # bundle's pdf_qa.json said "mermaid-cli produced no SVG" x2 — a diagram-free deliverable
        # shipped under a green result).
        qa_path = out_dir / "pdf_qa.json"
        if not qa_path.exists():
            failures.append("pdf_qa.json missing on disk (PDF QA never ran)")
        else:
            qa = json.loads(qa_path.read_text(encoding="utf-8"))
            failures.extend(
                f"diagram render failure: {p}" for p in qa.get("checks", {}).get("diagram_render_failures", [])
            )
            if not qa.get("ok", True):
                failures.extend(f"pdf_qa warning: {w}" for w in qa.get("warnings", []))
            if not qa.get("html", {}).get("ok", True):
                failures.append("pdf_qa html checks failed")
            checks = qa.get("checks", {})
            log(
                "pdf geometry census: "
                f"rules={checks.get('table_rules')} rule_free_pages={checks.get('table_rule_free_pages')} "
                f"orphan_candidates={len(checks.get('table_orphan_rows', []))} "
                f"split_tails={len(checks.get('table_split_row_tails', []))} "
                f"unverified={len(checks.get('table_unverified_continuations', []))} "
                f"row_boundary_splits={len(checks.get('table_row_boundary_splits', []))} "
                "(report-only, never gates PASS)"
            )

        # -- proof of the post-leg fixes (docs/designs/2026-11-30-post-leg-defect-fixes.md) ------------
        # Every assertion targets the recorded leg's defect CLASS against the delivered artifact, not the code
        # path that produced it: a fix that only runs is not a fix that works.
        delivered = spec_path.read_text(encoding="utf-8") if spec_path.exists() else ""
        if delivered:
            from ba_agent.spec import _kpi_trace_defects, _placeholder_table_defects

            # R1/R3(a): a table row that renders as dashes - the recorded leg shipped these in 4.1-4.5.
            placeholder_rows = _placeholder_table_defects(delivered)
            for line_no, why in placeholder_rows[:5]:
                failures.append(f"R3(a) placeholder table row at line {line_no}: {why}")
            # R2/R3(b): a KPI row with an empty or bare-TBD Traces-to cell — the recorded leg shipped 14 of them.
            kpi_trace_rows = _kpi_trace_defects(delivered)
            for line_no, why in kpi_trace_rows[:5]:
                failures.append(f"R3(b) KPI Traces-to defect at line {line_no}: {why}")
            # R4: the hardcoded acceptance cell may only exist when the gate never ran (it did — see below);
            # a confirmed row quotes the register, a discarded row is a named gap in section 14.
            hardcoded = delivered.count("derived — no acceptance criteria captured")
            if hardcoded:
                failures.append(
                    f"R4: {hardcoded} story row(s) still carry the hardcoded acceptance cell — the final "
                    "gate did not confirm or discard them"
                )

        if meta is None:
            failures.append("metadata.json missing on disk")
        else:
            final_gate = meta.get("final_gate") or {}
            if final_gate.get("rounds", 0) < 1:
                failures.append("M6: the final gate never ran (metadata final_gate.rounds < 1)")
            open_items = [
                item for item in final_gate.get("gate_items", []) if item not in final_gate.get("acknowledged", [])
            ]
            if open_items:
                failures.append(
                    f"M6: {len(open_items)} gate item(s) shipped unresolved and unacknowledged: {open_items[:3]}"
                )
            decisions = final_gate.get("story_decisions") or {}
            discarded = [story_id for story_id, decision in decisions.items() if decision == "discarded"]
            log(
                f"final gate: rounds={final_gate.get('rounds')} stories={len(decisions)} "
                f"(discarded={len(discarded)}) proposed={len(final_gate.get('proposed_fixes') or [])} "
                f"applied={len(final_gate.get('applied_fixes') or [])} acknowledged={len(final_gate.get('acknowledged') or [])}"
            )
            # Machine review loop (archived change 2026-12-02-machine-review-loop-and-swimlane-attribution;
            # owner instruction 2026-12-02: every oracle leg doubles as a leg for the loop). The loop must
            # have recorded itself, and the review lane must have queried the corpus at least once - the
            # corpus is a leg precondition, so zero retrieval is a regression, not a clean run.
            loop = final_gate.get("machine_remediation")
            if loop is None:
                failures.append("machine loop: metadata carries no final_gate.machine_remediation record")
            else:
                metrics = meta.get("metrics") or {}
                log(
                    f"machine loop: rounds={loop.get('rounds')} applied={len(loop.get('applied') or [])} "
                    f"conflicts={len(loop.get('conflicts') or [])} stop={loop.get('stop')} "
                    f"knowledge_review={metrics.get('knowledge_review_queries', 0)}q/"
                    f"{int(metrics.get('knowledge_review_chars', 0))}c"
                )
                if not metrics.get("knowledge_review_queries", 0):
                    failures.append(
                        "machine loop: knowledge_review_queries=0 - the final-gate/remediation lane never "
                        "queried the corpus"
                    )
            # M13 cross-check: a discarded story must surface as the named gap in section 14, not vanish.
            if discarded and delivered:
                for story_id in discarded[:5]:
                    if story_id not in delivered:
                        failures.append(f"M13: discarded story {story_id} has no named gap in the delivered document")

        if failures:
            log(f"E2E RESULT: FAIL — problems: {failures}")
            return 1
        log("E2E RESULT: PASS — full pipeline reached done; all artifacts downloadable")
        return 0
    finally:
        server.should_exit = True
        client.close()
        if persona_target is not None:
            if persona_saved is None:
                persona_target.unlink(missing_ok=True)
            else:
                persona_target.write_bytes(persona_saved)
            log(f"persona unstaged: restored {persona_target}")


if __name__ == "__main__":
    raise SystemExit(main())
