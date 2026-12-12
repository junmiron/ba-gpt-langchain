"""The UI half of the consistency signal family (change task 4.3, design D8).

``handleEvent`` in ``web/app.js`` had no ``case "log"``: the no-change / report-recorded signal
rides the registered ``log`` stream type, so it arrived and rendered nothing — the owner was met
with silence on a deduped rebuild. This suite runs the REAL ``app.js`` in node's ``vm`` against a
minimal fake DOM (offline — no browser, no network), feeds it SSE-shaped events, and asserts:

* a ``log`` event with a ``consistency_*`` discriminator and a ``message`` renders the message
  (muted) and shows the discriminator as its tag;
* a ``model_call`` debug line (no ``message``) still renders nothing — exactly as before;
* the message is escaped, never injected as markup.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

APP_JS = Path("src/ba_agent/web/app.js")

# Runs the real app.js in node's vm against a minimal fake DOM. argv[2] = app.js path,
# argv[3] = JSON array of SSE-shaped events. Prints the cards that landed on the timeline.
HARNESS = r"""
"use strict";
const fs = require("fs");
const vm = require("vm");

const appPath = process.argv[2];
const events = JSON.parse(process.argv[3]);
const appSource = fs.readFileSync(appPath, "utf-8");

class FakeElement {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.className = "";
    this.hidden = false;
    this.dataset = {};
    this.style = {};
    this.parentElement = null;
    this._innerHTML = "";
    this._text = "";
    const self = this;
    this.classList = {
      add(...names) {
        self.className = (self.className ? self.className + " " : "") + names.join(" ");
      },
      remove() {},
      contains(name) {
        return self.className.split(/\s+/).includes(name);
      },
    };
  }
  set innerHTML(value) { this._innerHTML = String(value); }
  get innerHTML() { return this._innerHTML; }
  set textContent(value) { this._text = String(value); }
  get textContent() { return this._text; }
  appendChild(child) { this.children.push(child); child.parentElement = this; return child; }
  append(...items) { for (const item of items) this.appendChild(item); }
  remove() {}
  querySelector() { return null; }
  querySelectorAll() { return []; }
  addEventListener() {}
  setAttribute() {}
  focus() {}
}

function makeDocument() {
  const byId = {};
  return {
    createElement: (tag) => new FakeElement(tag),
    querySelector: (sel) => {
      if (sel.startsWith("#")) {
        const id = sel.slice(1);
        if (!byId[id]) {
          const el = new FakeElement("div");
          el.parentElement = new FakeElement("div"); // panes live inside a tab strip
          byId[id] = el;
        }
        return byId[id];
      }
      return null;
    },
    querySelectorAll: () => [],
    addEventListener: () => {},
  };
}

const sandbox = {
  console,
  Date,
  JSON,
  Math,
  String,
  Number,
  Boolean,
  Array,
  Object,
  Set,
  Map,
  Promise,
  RegExp,
  Error,
  setTimeout: () => 0, // debounced refreshes never need to fire inside the harness
  clearTimeout: () => {},
  setInterval: () => 0,
  clearInterval: () => {},
  document: makeDocument(),
  localStorage: { getItem: () => "", setItem: () => {}, removeItem: () => {} },
  EventSource: class { addEventListener() {} close() {} },
  fetch: async () => { throw new Error("network is disabled in the harness"); },
  confirm: () => false,
  prompt: () => "",
  alert: () => {},
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(appSource, sandbox, { filename: appPath });

(async () => {
  for (const event of events) {
    await sandbox.handleEvent(event);
  }
  const timeline = sandbox.document.querySelector("#timeline");
  const cards = timeline.children
    .filter((el) => el.className.startsWith("card"))
    .map((el) => ({
      classes: el.className,
      header: el.children[0] ? el.children[0].innerHTML : "",
      body: el.children[1] ? el.children[1].innerHTML : "",
    }));
  process.stdout.write(JSON.stringify({ cards }));
})().catch((error) => {
  console.error(error && error.stack ? error.stack : String(error));
  process.exit(1);
});
"""

TS = "2026-12-11T10:00:00+00:00"


def _render(tmp_path: Path, events: list[dict]) -> list[dict]:
    """Feed SSE-shaped events through the real handleEvent and return the rendered cards."""
    script = tmp_path / "log_case_harness.js"
    script.write_text(HARNESS, encoding="utf-8")
    result = subprocess.run(
        ["node", str(script), str(APP_JS.resolve()), json.dumps(events)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"the UI harness failed: {result.stderr.strip()}"
    return json.loads(result.stdout)["cards"]


def _log_event(payload: dict, event_id: int = 0) -> dict:
    return {"id": event_id, "type": "log", "ts": TS, "payload": payload}


def test_a_consistency_log_event_renders_its_message_and_tag(tmp_path):
    cards = _render(
        tmp_path,
        [
            _log_event(
                {
                    "event": "consistency_no_change",
                    "message": "Rebuild identical to the last shipped version — no change.",
                    "target_sha256": "abc123",
                }
            ),
            _log_event(
                {
                    "event": "consistency_report_recorded",
                    "message": "Report already recorded for this rebuild; nothing new to review.",
                    "report_id": "rep-0001",
                }
            ),
        ],
    )
    assert len(cards) == 2
    first, second = cards
    # the message renders, muted; the discriminator is visible as the card tag
    assert "Rebuild identical to the last shipped version — no change." in first["body"]
    assert 'class="muted"' in first["body"]
    assert "consistency_no_change" in first["header"]
    assert "Report already recorded for this rebuild; nothing new to review." in second["body"]
    assert "consistency_report_recorded" in second["header"]
    # engine-role cards, consistent with every other timeline entry
    assert all('role-badge">Workflow</span>' in card["header"] for card in cards)


def test_a_message_less_log_line_still_renders_nothing(tmp_path):
    """The model_call debug lines (category, no message) stay trace-only — unchanged behaviour."""
    cards = _render(
        tmp_path,
        [
            _log_event(
                {"category": "model_call", "role": "writer", "step": "write:scope", "model": "m", "method": "prompt"}
            ),
        ],
    )
    assert cards == []


def test_the_rendered_message_is_escaped_not_injected(tmp_path):
    cards = _render(
        tmp_path,
        [_log_event({"event": "consistency_no_change", "message": "<script>alert(1)</script>"})],
    )
    assert len(cards) == 1
    assert "<script>" not in cards[0]["body"]
    assert "&lt;script&gt;" in cards[0]["body"]


def test_app_js_still_parses():
    result = subprocess.run(["node", "--check", str(APP_JS)], capture_output=True, text=True)
    if result.returncode != 0:
        pytest.fail(f"app.js is not valid JavaScript: {result.stderr.strip()}")
