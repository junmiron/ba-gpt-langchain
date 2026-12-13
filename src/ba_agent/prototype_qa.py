"""QA gates 1-7 for rendered HTML prototypes (pure-Python + optional headless Chromium)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .config import AppConfig
from .prototype_ir import Prototype, PrototypeCoverageReport, SkinName
from .prototype_renderer import render_gallery, render_prototype

SIZE_WARN_BYTES = 1_000_000
SIZE_FAIL_BYTES = 3_000_000

CHROMIUM_HELPER_PATH = Path(__file__).resolve().parent / "prototype_qa_chromium.mjs"

_VOID_HTML_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_XMLNS_URL_RE = re.compile(
    r'xmlns(?::[A-Za-z0-9_-]+)?\s*=\s*["\']https?://www\.w3\.org/(?:2000/svg|1999/xlink|1999/xhtml)["\']',
    re.I,
)
_HTTP_URL_RE = re.compile(r"https?://", re.I)
_BAD_SCHEME_RE = re.compile(r"(?:javascript:|vbscript:|data:text/html)", re.I)
_JS_EVAL_RE = re.compile(r"\b(?:eval\s*\(|new\s+Function\s*\()")
_URL_ATTRS = frozenset({"src", "href", "action", "formaction", "poster", "data", "cite", "background"})


class QAGateResult(BaseModel):
    name: str
    status: Literal["passed", "warn", "failed", "skipped", "dropped_v1"]
    ok: bool
    detail: str = ""
    findings: list[str] = Field(default_factory=list)


class PrototypeQAReport(BaseModel):
    ok: bool
    raw_bytes: int
    chrome_version: str | None = None
    gates: list[QAGateResult] = Field(default_factory=list)
    unverified_browsers: list[str] = Field(default_factory=lambda: ["firefox_interactions", "safari"])


class _HTMLStructureParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.seen_ids: set[str] = set()
        self.duplicate_ids: list[str] = []
        self.structure_errors: list[str] = []
        self.has_csp_meta = False
        self.has_proto_banner = False
        self.in_svg = 0
        self.in_script_or_style: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        low = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if eid := attr_map.get("id"):
            if eid in self.seen_ids:
                self.duplicate_ids.append(eid)
            self.seen_ids.add(eid)

        if low == "script":
            if "src" in attr_map:
                self.structure_errors.append(f"external script tag forbidden: src={attr_map['src']!r}")
            self.in_script_or_style = "script"
        elif low == "style":
            self.in_script_or_style = "style"

        if low == "meta" and attr_map.get("http-equiv", "").lower() == "content-security-policy":
            content = attr_map.get("content", "")
            if "default-src 'none'" in content:
                self.has_csp_meta = True

        if "proto-banner" in attr_map.get("class", "").split():
            self.has_proto_banner = True

        for ak, av in attr_map.items():
            if ak.startswith("on"):
                self.structure_errors.append(f"inline DOM event handler attribute forbidden: {ak}")
            if _BAD_SCHEME_RE.search(av):
                self.structure_errors.append(f"forbidden script/data scheme in <{low} {ak}>")
            if ak in _URL_ATTRS and _HTTP_URL_RE.search(av):
                self.structure_errors.append(f"external URL forbidden in <{low} {ak}>: {av[:80]!r}")
            if ak == "style" and _HTTP_URL_RE.search(av):
                self.structure_errors.append(f"external URL forbidden in inline style attribute on <{low}>")

        if low in _VOID_HTML_TAGS:
            return
        if low == "svg":
            self.in_svg += 1
        self.stack.append(low)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        low = tag.lower()
        if low not in _VOID_HTML_TAGS and self.stack and self.stack[-1] == low:
            if low == "svg" and self.in_svg > 0:
                self.in_svg -= 1
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low in _VOID_HTML_TAGS:
            return
        if low in ("script", "style"):
            self.in_script_or_style = None
        if not self.stack or self.stack[-1] != low:
            # Allow SVG camelCase or Graphviz oddities gracefully only if present in stack, else error
            if low in self.stack:
                while self.stack and self.stack[-1] != low:
                    unclosed = self.stack.pop()
                    if unclosed == "svg" and self.in_svg > 0:
                        self.in_svg -= 1
                    self.structure_errors.append(f"unclosed tag <{unclosed}> before </{low}>")
                if self.stack:
                    self.stack.pop()
            else:
                self.structure_errors.append(f"unexpected closing tag </{low}>")
            return
        if low == "svg" and self.in_svg > 0:
            self.in_svg -= 1
        self.stack.pop()

    def handle_data(self, data: str) -> None:
        if self.in_script_or_style == "script" and _JS_EVAL_RE.search(data):
            self.structure_errors.append("dynamic eval() or new Function() forbidden inside <script>")


def qa_html_structure(html_text: str) -> QAGateResult:
    """Gate 1: Well-formed HTML, unique IDs, no external scripts/URLs/eval, CSP meta & banner present."""
    parser = _HTMLStructureParser()
    parser.feed(html_text)
    parser.close()

    findings: list[str] = list(parser.structure_errors)
    if parser.stack:
        findings.append(f"unclosed HTML tags at EOF: {parser.stack}")
    if parser.duplicate_ids:
        findings.append(f"duplicate HTML ids: {sorted(set(parser.duplicate_ids))}")
    if not parser.has_csp_meta:
        findings.append("missing Content-Security-Policy meta tag enforcing default-src 'none'")
    if not parser.has_proto_banner:
        findings.append("missing .proto-banner disclosure header")

    masked = _XMLNS_URL_RE.sub("", html_text)
    if _HTTP_URL_RE.search(masked):
        findings.append("external http:// or https:// reference found in HTML payload")
    if _BAD_SCHEME_RE.search(masked):
        findings.append("forbidden javascript:/vbscript:/data:text/html string found in HTML payload")

    ok = not findings
    return QAGateResult(
        name="html_structure",
        status="passed" if ok else "failed",
        ok=ok,
        detail=f"{len(parser.seen_ids)} unique ids checked" if ok else "; ".join(findings[:4]),
        findings=findings,
    )


def qa_size_budget(html_text: str) -> QAGateResult:
    """Gate 7: Warn above 1 MB raw, fail above 3 MB raw."""
    size = len(html_text.encode("utf-8"))
    if size > SIZE_FAIL_BYTES:
        return QAGateResult(
            name="size_budget",
            status="failed",
            ok=False,
            detail=f"{size} bytes exceeds hard cap {SIZE_FAIL_BYTES} bytes",
            findings=[f"HTML size {size} bytes > {SIZE_FAIL_BYTES}"],
        )
    if size > SIZE_WARN_BYTES:
        return QAGateResult(
            name="size_budget",
            status="warn",
            ok=True,
            detail=f"{size} bytes exceeds soft warn threshold {SIZE_WARN_BYTES} bytes",
            findings=[f"HTML size {size} bytes > {SIZE_WARN_BYTES}"],
        )
    return QAGateResult(
        name="size_budget",
        status="passed",
        ok=True,
        detail=f"{size} bytes (under 1 MB threshold)",
    )


def qa_determinism(
    proto: Prototype,
    *,
    skin: SkinName | None = None,
    config: AppConfig | None = None,
    lang: str = "en",
    coverage: PrototypeCoverageReport | None = None,
) -> QAGateResult:
    """Gate 5: Rendering the same IR twice produces byte-identical HTML."""
    html1, meta1 = render_prototype(proto, skin=skin, config=config, lang=lang, coverage=coverage)
    html2, meta2 = render_prototype(proto, skin=skin, config=config, lang=lang, coverage=coverage)
    identical = html1 == html2 and meta1["html_sha256"] == meta2["html_sha256"]
    return QAGateResult(
        name="determinism",
        status="passed" if identical else "failed",
        ok=identical,
        detail=f"sha256={meta1['html_sha256'][:16]} byte-identical" if identical else "non-deterministic render output",
        findings=[] if identical else ["repeated render_prototype produced different bytes"],
    )


def _run_chromium_helper(payload: dict[str, Any], *, timeout_s: float = 90.0) -> dict[str, Any]:
    node_exe = shutil.which("node")
    if not node_exe:
        return {"skipped": True, "reason": "node binary not found on PATH"}
    proc = subprocess.run(
        [node_exe, str(CHROMIUM_HELPER_PATH), json.dumps(payload)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout_s,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "").strip() or f"Chromium QA exited with {proc.returncode}")
    return json.loads(proc.stdout.strip() or "{}")


def qa_chromium(
    html_path: Path,
    *,
    screenshots_dir: Path | None = None,
    capture_all_states: bool = False,
    screenshot_prefix: str = "",
    check_gallery_stability: bool = False,
    named_screenshots: list[dict[str, str]] | None = None,
    timeout_s: float = 90.0,
) -> tuple[QAGateResult, dict[str, Any]]:
    """Gate 2 & 3: Offline file:// load, zero external requests/errors, goto check, optional screenshots."""
    payload: dict[str, Any] = {
        "htmlPath": str(html_path),
        "screenshotsDir": str(screenshots_dir) if screenshots_dir else None,
        "captureAllStates": capture_all_states,
        "screenshotPrefix": screenshot_prefix,
        "checkGalleryStability": check_gallery_stability,
        "namedScreenshots": named_screenshots or [],
    }
    try:
        res = _run_chromium_helper(payload, timeout_s=timeout_s)
    except Exception as exc:  # noqa: BLE001
        return (
            QAGateResult(
                name="chromium_runtime",
                status="failed",
                ok=False,
                detail=str(exc)[:240],
                findings=[str(exc)],
            ),
            {},
        )

    if res.get("skipped"):
        return (
            QAGateResult(
                name="chromium_runtime",
                status="skipped",
                ok=True,
                detail=f"Chromium QA skipped: {res.get('reason', 'unavailable')}",
            ),
            res,
        )

    findings: list[str] = []
    if res.get("externalReqs"):
        findings.append(f"external HTTP(S) requests attempted: {res['externalReqs']}")
    if res.get("consoleErrors"):
        findings.append(f"console errors: {res['consoleErrors']}")
    if res.get("pageErrors"):
        findings.append(f"page errors: {res['pageErrors']}")
    if res.get("missingGotoTargets"):
        findings.append(f"dangling goto targets: {res['missingGotoTargets']}")
    for geom in res.get("geometryIssues") or []:
        findings.append(f"layout geometry ({geom['kind']}) on '{geom['screen']}': {geom['detail']}")
    inter = res.get("interactive") or {}
    if not inter.get("dialogOpened"):
        findings.append("comment feedback dialog failed to open")
    if (inter.get("countAfterReload") or 0) < 1:
        findings.append("localStorage feedback did not persist across file:// reload")
    if not inter.get("blobUrl"):
        findings.append("JSON Blob export URL was not created")
    if check_gallery_stability and not res.get("galleryStable"):
        findings.append("consecutive gallery PNG screenshots were not byte-identical")

    ok = not findings
    detail = (
        f"visited {res.get('visitedCount', 0)} screen/state view(s), "
        f"0 external reqs, 0 errors, chrome={res.get('chromeVersion', 'unknown')}"
        if ok
        else "; ".join(findings[:4])
    )
    return (
        QAGateResult(
            name="chromium_runtime",
            status="passed" if ok else "failed",
            ok=ok,
            detail=detail,
            findings=findings,
        ),
        res,
    )


def qa_gallery_stability(
    *,
    skin: SkinName = "wireframe",
    lang: str = "en",
    work_dir: Path | None = None,
    run_chromium: bool = True,
) -> tuple[QAGateResult, dict[str, Any]]:
    """Gate 6: Render gallery twice (byte-identical HTML) and optionally verify byte-identical PNGs."""
    html1, meta1 = render_gallery(skin=skin, lang=lang)
    html2, meta2 = render_gallery(skin=skin, lang=lang)
    if html1 != html2 or meta1["html_sha256"] != meta2["html_sha256"]:
        return (
            QAGateResult(
                name="gallery_stability",
                status="failed",
                ok=False,
                detail="repeated render_gallery produced non-identical HTML",
                findings=["gallery HTML mismatch between consecutive renders"],
            ),
            meta1,
        )

    if not run_chromium or work_dir is None:
        return (
            QAGateResult(
                name="gallery_stability",
                status="passed",
                ok=True,
                detail=f"gallery HTML byte-identical ({meta1['raw_bytes']} bytes; Chromium screenshot check not run)",
            ),
            meta1,
        )

    work_dir.mkdir(parents=True, exist_ok=True)
    gal_path = work_dir / "gallery.html"
    gal_path.write_text(html1, encoding="utf-8")
    chrom_gate, chrom_res = qa_chromium(
        gal_path,
        screenshots_dir=work_dir / "shots",
        check_gallery_stability=True,
    )
    if chrom_gate.status == "skipped":
        return (
            QAGateResult(
                name="gallery_stability",
                status="passed",
                ok=True,
                detail=f"gallery HTML byte-identical; {chrom_gate.detail}",
            ),
            {**meta1, "chromium": chrom_res},
        )
    if not chrom_gate.ok:
        return (
            QAGateResult(
                name="gallery_stability",
                status="failed",
                ok=False,
                detail=chrom_gate.detail,
                findings=chrom_gate.findings,
            ),
            {**meta1, "chromium": chrom_res},
        )
    return (
        QAGateResult(
            name="gallery_stability",
            status="passed",
            ok=True,
            detail=f"gallery HTML & PNG screenshots byte-identical ({chrom_res.get('chromeVersion', 'unknown')})",
        ),
        {**meta1, "chromium": chrom_res},
    )


def run_prototype_qa(
    proto: Prototype,
    *,
    html_path: Path | None = None,
    screenshots_dir: Path | None = None,
    capture_all_states: bool = False,
    skin: SkinName | None = None,
    config: AppConfig | None = None,
    lang: str = "en",
    coverage: PrototypeCoverageReport | None = None,
    run_chromium: bool = True,
) -> tuple[str, dict[str, Any], PrototypeQAReport]:
    """Run all prototype QA gates (1-7, with Gate 4 axe-core dropped in v1)."""
    html_text, meta = render_prototype(proto, skin=skin, config=config, lang=lang, coverage=coverage)
    gates: list[QAGateResult] = [
        qa_html_structure(html_text),
        qa_determinism(proto, skin=skin, config=config, lang=lang, coverage=coverage),
        qa_size_budget(html_text),
        QAGateResult(
            name="a11y_axe",
            status="dropped_v1",
            ok=True,
            detail="Dropped in v1 per G0 decision #5",
        ),
    ]

    chrome_version: str | None = None
    if run_chromium and html_path is not None:
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_text, encoding="utf-8")
        chrom_gate, chrom_res = qa_chromium(
            html_path,
            screenshots_dir=screenshots_dir,
            capture_all_states=capture_all_states,
            screenshot_prefix=proto.prototype_id,
        )
        gates.append(chrom_gate)
        chrome_version = chrom_res.get("chromeVersion")
    else:
        gates.append(
            QAGateResult(
                name="chromium_runtime",
                status="skipped",
                ok=True,
                detail="Chromium QA not requested",
            )
        )

    ok = all(g.ok for g in gates)
    report = PrototypeQAReport(
        ok=ok,
        raw_bytes=meta["raw_bytes"],
        chrome_version=chrome_version,
        gates=gates,
    )
    return html_text, meta, report
