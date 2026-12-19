"""Deterministic pure-Python HTML renderer for Prototype IR using vendored daisyUI 5.8.3 CSS."""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from html import escape
from pathlib import Path
from typing import Any

from .config import AppConfig
from .graphviz_swimlane import render_process_svg
from .prototype_ir import (
    Action,
    Dataset,
    Element,
    FlowEdge,
    Prototype,
    PrototypeCoverageReport,
    Screen,
    SkinName,
    canonical_prototype_json,
    plan_to_flow_ir,
    prototype_ir_sha256,
)

RENDERER_VERSION = "0.1.0"
DAISYUI_VERSION = "5.8.3"
DAISYUI_LICENSE = "MIT"

VENDOR_DAISYUI_DIR = Path(__file__).resolve().parent / "prototype_vendor" / "daisyui"

BASE_CSS_FILES: tuple[str, ...] = (
    "base/properties.css",
    "base/reset.css",
    "base/rootcolor.css",
    "base/rootscrollgutter.css",
    "base/rootscrolllock.css",
    "base/svg.css",
)

COMPONENT_CSS_MAP: dict[str, tuple[str, ...]] = {
    "heading": (),
    "text": (),
    "note": ("alert.css",),
    "button": ("button.css",),
    "link": ("link.css",),
    "badge": ("badge.css",),
    "alert": ("alert.css",),
    "image_placeholder": (),
    "card": ("card.css",),
    "table": ("table.css",),
    "list": ("list.css",),
    "form": ("fieldset.css",),
    "field": (
        "fieldset.css",
        "input.css",
        "select.css",
        "textarea.css",
        "checkbox.css",
        "radio.css",
        "toggle.css",
        "fileinput.css",
        "label.css",
        "validator.css",
    ),
    "tabs": ("tab.css",),
    "modal": ("modal.css", "button.css"),
    "stats": ("stat.css",),
    "steps": ("steps.css",),
    "filter_bar": ("input.css", "button.css", "filter.css"),
    "pagination": ("button.css",),
    "empty_state": ("card.css",),
    "chart": ("card.css",),
    "timeline": ("timeline.css",),
}

SHELL_CSS_FILES: tuple[str, ...] = (
    "navbar.css",
    "menu.css",
    "breadcrumbs.css",
    "alert.css",
    "badge.css",
    "button.css",
    "modal.css",
    "toast.css",
    "loading.css",
    "skeleton.css",
    "tooltip.css",
)

UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "banner_prefix": "PROTOTYPE — NOT FINAL DESIGN",
        "ir_hash_label": "IR sha256",
        "sidebar_root": "Prototype",
        "sidebar_screens": "Screens",
        "overview_nav": "Screen Flow Overview",
        "overview_heading": "Screen Flow Overview",
        "overview_fallback_note": "Screen transitions captured in IR order (Graphviz binary unavailable in this environment).",
        "overview_more_screens_one": "+1 more screen",
        "overview_more_screens_many": "+{count} more screens",
        "overview_collapsed_heading": "Additional screens not expanded in this diagram ({count}):",
        "req_panel_label": "Spec rows for this screen:",
        "req_none": "none",
        "copy_fallback_summary": "Copy feedback (JSON fallback)",
        "copy_button": "Copy feedback",
        "comment_toggle": "Comment mode",
        "state_label": "State:",
        "state_default": "default",
        "state_empty": "empty",
        "state_loading": "loading",
        "state_error": "error",
        "export_button": "Export feedback.json",
        "fb_dialog_title": "Add Prototype Feedback",
        "fb_kind_change": "change",
        "fb_kind_question": "question",
        "fb_kind_bug": "bug",
        "fb_kind_approve": "approve",
        "fb_placeholder": "Comment...",
        "fb_save": "Save",
        "fb_cancel": "Cancel",
        "empty_suffix": "(Empty State)",
        "empty_message": "No records exist yet for this view.",
        "loading_message": "Loading synthetic records...",
        "error_prefix": "Error state",
        "error_message": "Upstream check or validation failed; review specification acceptance rules.",
        "note_prefix": "Note (not simulated):",
        "validator_badge": "Validation Rule",
        "page_of": "Page {current} of {total}",
        "toast_comment_on": "Comment mode ON: click any outlined element",
        "toast_comment_off": "Comment mode OFF",
        "toast_saved": "Feedback saved locally",
        "toast_saved_fallback": "Saved in memory (use Copy feedback fallback)",
        "toast_exported": "Exported feedback.json",
        "toast_copied": "Feedback JSON copied",
        "toast_copy_ready": "Select the fallback text box to copy",
        "toast_default_action": "Action recorded",
        "default_reviewer": "stakeholder",
        "unverified_notice": "Browser note: Firefox interactions and Safari unverified",
        "coverage_summary_note": "Shows {shown} of {total} requirements; {non_ui} are not shown because they are not interface behaviour",
        "non_ui_panel_summary": "Not shown as interface behaviour ({count})",
        "non_ui_panel_empty": "None",
        "partial_coverage_note": (
            "Partial coverage: covers {covered} of {total} UI-relevant requirements "
            "({gaps} uncovered in this {screens}-screen view; see prototype_coverage.json)."
        ),
    },
    # NOTE: "es" UI_STRINGS are draft translations that require native-speaker review
    # and must be reconciled with add-spanish-support's localization (i18n.py) when it merges.
    "es": {
        "banner_prefix": "PROTOTIPO — NO ES DISEÑO FINAL",
        "ir_hash_label": "IR sha256",
        "sidebar_root": "Prototipo",
        "sidebar_screens": "Pantallas",
        "overview_nav": "Mapa de flujo",
        "overview_heading": "Mapa de flujo de pantallas",
        "overview_fallback_note": "Transiciones registradas en el IR (Graphviz no disponible en este entorno).",
        "overview_more_screens_one": "+1 pantalla más",
        "overview_more_screens_many": "+{count} pantallas más",
        "overview_collapsed_heading": "Pantallas adicionales no expandidas en este diagrama ({count}):",
        "req_panel_label": "Requisitos vinculados a esta pantalla:",
        "req_none": "ninguno",
        "copy_fallback_summary": "Copiar comentarios (respaldo JSON)",
        "copy_button": "Copiar comentarios",
        "comment_toggle": "Modo comentario",
        "state_label": "Estado:",
        "state_default": "predeterminado",
        "state_empty": "vacío",
        "state_loading": "cargando",
        "state_error": "error",
        "export_button": "Exportar feedback.json",
        "fb_dialog_title": "Añadir comentario al prototipo",
        "fb_kind_change": "change",
        "fb_kind_question": "question",
        "fb_kind_bug": "bug",
        "fb_kind_approve": "approve",
        "fb_placeholder": "Comentario...",
        "fb_save": "Guardar",
        "fb_cancel": "Cancelar",
        "empty_suffix": "(Estado vacío)",
        "empty_message": "Aún no existen registros para esta vista.",
        "loading_message": "Cargando datos sintéticos...",
        "error_prefix": "Estado de error",
        "error_message": "Fallo de validación o servicio; revise las reglas de aceptación.",
        "note_prefix": "Nota (no simulado):",
        "validator_badge": "Regla de validación",
        "page_of": "Página {current} de {total}",
        "toast_comment_on": "Modo comentario ACTIVO: pulse un elemento marcado",
        "toast_comment_off": "Modo comentario INACTIVO",
        "toast_saved": "Comentario guardado localmente",
        "toast_saved_fallback": "Guardado en memoria (use Copiar comentarios)",
        "toast_exported": "feedback.json exportado",
        "toast_copied": "JSON de comentarios copiado",
        "toast_copy_ready": "Copie el texto desde el cuadro de respaldo",
        "toast_default_action": "Acción registrada",
        "default_reviewer": "interesado",
        "unverified_notice": "Navegadores: interacciones en Firefox y Safari sin verificar",
        "coverage_summary_note": "Muestra {shown} de {total} requisitos; {non_ui} no se muestran porque no son comportamiento de interfaz",
        "non_ui_panel_summary": "No mostrados como comportamiento de interfaz ({count})",
        "non_ui_panel_empty": "Ninguno",
        "partial_coverage_note": (
            "Cobertura parcial: cubre {covered} de {total} requisitos de interfaz "
            "({gaps} sin cubrir en esta vista de {screens} pantallas; consulte prototype_coverage.json)."
        ),
    },
}

# Separate overlay table so UI_STRINGS (embedded verbatim in boot_json for "spec" prototypes)
# remains byte-identical. Applied ONLY when proto.source_kind == "idea_brief".
CONCEPT_UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "banner_prefix": "CONCEPT PROTOTYPE (FROM IDEA BRIEF) — EXPLORATORY, NOT FINAL REQUIREMENTS",
        "req_panel_label": "Brief claims for this screen:",
        "coverage_summary_note": (
            "Shows {shown} of {total} brief claims; {non_ui} are not shown because they are not interface behaviour"
        ),
        "partial_coverage_note": (
            "Partial coverage: covers {covered} of {total} UI-relevant brief claims "
            "({gaps} uncovered in this {screens}-screen view; see concept_prototype_coverage.json)."
        ),
        "error_message": "Simulated error state; confirm edge-case handling during the requirements interview.",
    },
    # Draft Spanish translations pending native-speaker review.
    "es": {
        "banner_prefix": "PROTOTIPO CONCEPTUAL (DESDE BRIEF DE IDEA) — EXPLORATORIO, NO SON REQUISITOS FINALES",
        "req_panel_label": "Afirmaciones del brief en esta pantalla:",
        "coverage_summary_note": (
            "Muestra {shown} de {total} afirmaciones del brief; "
            "{non_ui} no se muestran porque no son comportamiento de interfaz"
        ),
        "partial_coverage_note": (
            "Cobertura parcial: cubre {covered} de {total} afirmaciones de interfaz "
            "({gaps} sin cubrir en esta vista de {screens} pantallas; consulte concept_prototype_coverage.json)."
        ),
        "error_message": "Estado de error simulado; confirme el manejo de casos borde durante la entrevista de requisitos.",
    },
}

OWN_LAYOUT_CSS = """
/* Own layout, surface, archetype, and sticky review overlay styles using daisyUI 5 CSS variables */
:root { font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
body { margin: 0; background: var(--color-base-200); color: var(--color-base-content); min-height: 100vh; display: flex; flex-direction: column; }
.proto-banner { background: var(--color-base-300); color: var(--color-base-content); border-bottom: 1px solid color-mix(in oklab, var(--color-base-content) 15%, transparent); padding: 0.45rem 1rem; font-size: 0.82rem; display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
.proto-shell { display: grid; grid-template-columns: 16rem minmax(0, 1fr); flex: 1 0 auto; }
.proto-sidebar { background: var(--color-base-100); border-right: 1px solid color-mix(in oklab, var(--color-base-content) 12%, transparent); padding: 1rem 0.75rem; display: flex; flex-direction: column; gap: 0.75rem; }
.proto-main { padding: 1.5rem 2rem 2.5rem; min-width: 0; display: flex; flex-direction: column; gap: 1.25rem; }
.proto-surface-1 { background: var(--color-base-100); border: 1px solid color-mix(in oklab, var(--color-base-content) 14%, transparent); border-radius: var(--radius-box, 0.25rem); padding: 1.15rem; }
.proto-surface-2 { background: var(--color-base-200); border: 1px solid color-mix(in oklab, var(--color-base-content) 12%, transparent); border-radius: var(--radius-box, 0.25rem); padding: 0.9rem; }
.proto-stack { display: flex; flex-direction: column; gap: 0.95rem; }
.proto-row { display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: center; }
.proto-between { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 0.75rem; }
.proto-grid-detail { display: grid; grid-template-columns: minmax(0, 2fr) minmax(15rem, 1fr); gap: 1rem; align-items: start; }
.proto-grid-dashboard { display: grid; grid-template-columns: minmax(0, 2fr) minmax(15rem, 1fr); gap: 1rem; align-items: start; }
.proto-form-col { max-width: 52rem; width: 100%; }
.proto-auth-wrap { max-width: 30rem; width: 100%; margin: 1.25rem auto; }
.proto-wizard-body { border-top: 3px solid color-mix(in oklab, var(--color-base-content) 30%, transparent); }
.proto-filters-bar { padding: 0.75rem 0.9rem; }
.proto-actions-bar { padding-top: 0.5rem; border-top: 1px solid color-mix(in oklab, var(--color-base-content) 10%, transparent); }
.proto-screen { display: none; }
.proto-screen.active { display: block; }
.proto-state { display: none; }
.proto-state.active { display: block; }
.proto-placeholder { border: 2px dashed color-mix(in oklab, var(--color-base-content) 30%, transparent); background: var(--color-base-200); display: grid; place-items: center; color: color-mix(in oklab, var(--color-base-content) 68%, transparent); font-size: 0.9rem; border-radius: var(--radius-box, 0.25rem); padding: 1rem; }
.proto-heading { font-size: 1.45rem; font-weight: 700; margin: 0; }
.proto-sub { font-size: 0.9rem; opacity: 0.74; margin: 0.2rem 0 0; }
.proto-overlay-bar { position: sticky; top: 0; z-index: 40; background: var(--color-base-300); border-bottom: 1px solid color-mix(in oklab, var(--color-base-content) 18%, transparent); padding: 0.45rem 1rem; display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.proto-overlay-bar label.proto-row { flex-wrap: nowrap; white-space: nowrap; }
.proto-overlay-bar .select { width: auto; min-width: 7.5rem; }
.proto-sidebar .menu a { transition: none; }
.proto-req-panel { padding: 0.85rem 1rem; overflow-wrap: anywhere; }
#proto-coverage-note { display: flex; flex-direction: column; align-items: flex-start; gap: 0.25rem; overflow-wrap: anywhere; }
.proto-non-ui-details { margin-top: 0.5rem; }
.proto-non-ui-details > summary { cursor: pointer; font-weight: 600; font-size: 0.85rem; }
.proto-non-ui-list { margin: 0.4rem 0 0 1.25rem; padding: 0; font-size: 0.82rem; max-height: 16rem; overflow-y: auto; overflow-wrap: anywhere; display: flex; flex-direction: column; gap: 0.2rem; }
body.comment-mode [data-proto-el] { cursor: crosshair; outline: 1px dashed color-mix(in oklab, var(--color-info) 60%, transparent); outline-offset: 2px; }
body.comment-mode [data-proto-el]:hover { outline: 2px solid var(--color-info); background: color-mix(in oklab, var(--color-info) 6%, transparent); }
.proto-fb-toast { position: fixed; right: 1rem; bottom: 4rem; z-index: 50; }
.proto-svg-wrap { background: #fff; border: 1px solid color-mix(in oklab, var(--color-base-content) 15%, transparent); padding: 0.75rem; overflow-x: auto; }
.proto-svg-wrap svg { max-width: 100%; height: auto; display: block; }
.proto-overview-collapsed { padding: 0.85rem 1rem; overflow-wrap: anywhere; }
.proto-overview-collapsed-list { margin: 0.25rem 0 0 1.25rem; padding: 0; font-size: 0.88rem; overflow-wrap: anywhere; display: flex; flex-direction: column; gap: 0.25rem; }
.proto-muted { opacity: 0.72; font-size: 0.9rem; }
/* Left-align vertical timelines instead of daisyUI's 50%-split centered grid */
.timeline-vertical { justify-content: start; }
.timeline-vertical > li { grid-template-columns: 1.5rem minmax(0, 1fr) !important; justify-items: start; }
.timeline-vertical > li > .timeline-middle { grid-column-start: 1; }
.timeline-vertical > li > .timeline-end { grid-column-start: 2; justify-self: stretch; width: auto; max-width: 100%; min-width: 0; margin-inline: 0.25rem 0; overflow-wrap: break-word; }
/* Responsive wrapping for stats bars so 4+ KPIs never clip or squeeze horizontally */
.stats { display: grid; grid-auto-flow: row; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr)); width: 100%; overflow-x: visible; }
.stats > .stat { min-width: 0; border-inline-end: none; border: 1px dashed color-mix(in oklab, var(--color-base-content) 14%, transparent); border-radius: var(--radius-box, 0.25rem); }
.stats .stat-title, .stats .stat-desc { white-space: normal; overflow-wrap: break-word; }
.stats .stat-value { font-size: 1.5rem; white-space: normal; overflow-wrap: break-word; }
@media (max-width: 860px) {
  .proto-shell { grid-template-columns: 1fr; }
  .proto-sidebar { border-right: none; border-bottom: 1px solid color-mix(in oklab, var(--color-base-content) 12%, transparent); }
  .proto-grid-detail, .proto-grid-dashboard { grid-template-columns: 1fr; }
}
"""

RUNTIME_JS = r"""
(function(){
  const boot = JSON.parse(document.getElementById("proto-meta").textContent || "{}");
  const S = boot.strings || {};
  const irHash = boot.ir_sha256 || "unknown";
  const storageKey = "proto_feedback_" + irHash;
  let commentMode = false;
  let currentScreen = boot.start_screen || "";
  const currentState = {};
  let pendingAnchor = null;

  function loadFeedback(){
    try {
      const raw = localStorage.getItem(storageKey);
      return raw ? JSON.parse(raw) : [];
    } catch (_e) { return []; }
  }
  function saveFeedback(items){
    try { localStorage.setItem(storageKey, JSON.stringify(items)); return true; }
    catch (_e) { return false; }
  }
  function showToast(msg){
    const host = document.getElementById("proto-toast-host");
    if (!host) return;
    const el = document.createElement("div");
    el.className = "alert alert-info shadow";
    el.textContent = msg;
    host.appendChild(el);
    setTimeout(function(){ el.remove(); }, 2500);
  }
  function setState(sid, st){
    currentState[sid] = st;
    const scr = document.getElementById("scr-" + sid);
    if (!scr) return;
    scr.querySelectorAll(".proto-state").forEach(function(box){
      box.classList.toggle("active", box.dataset.stateName === st);
    });
  }
  function activateScreen(sid){
    const target = document.getElementById("scr-" + sid) ? sid : boot.start_screen;
    currentScreen = target;
    document.querySelectorAll(".proto-screen").forEach(function(s){
      s.classList.toggle("active", s.id === "scr-" + target);
    });
    document.querySelectorAll("[data-nav-screen]").forEach(function(a){
      a.classList.toggle("menu-active", a.dataset.navScreen === target);
    });
    const st = currentState[target] || "default";
    setState(target, st);
    const refs = (boot.screen_reqs && boot.screen_reqs[target]) || [];
    const reqBox = document.getElementById("proto-req-list");
    if (reqBox) reqBox.textContent = refs.length ? refs.join(", ") : (S.req_none || "none");
    const sel = document.getElementById("proto-state-select");
    if (sel) sel.value = st;
    if (location.hash !== "#" + target) history.replaceState(null, "", "#" + target);
  }
  function buildPayload(){
    return {
      prototype_id: boot.prototype_id,
      ir_sha256: irHash,
      reviewer: S.default_reviewer || "stakeholder",
      created: new Date().toISOString(),
      items: loadFeedback()
    };
  }
  function syncCopyArea(){
    const payload = JSON.stringify(buildPayload(), null, 2);
    const area = document.getElementById("fb-copy-area");
    if (area) area.value = payload;
    return payload;
  }
  function runAction(actEl){
    const kind = actEl.dataset.action;
    const tgt = actEl.dataset.target || "";
    const txt = actEl.dataset.text || "";
    const ownerSec = actEl.closest ? actEl.closest(".proto-screen") : null;
    const screenKey = ownerSec ? ownerSec.id.replace(/^scr-/, "") : currentScreen;
    if (kind === "goto") { activateScreen(tgt); }
    else if (kind === "show_state") {
      const nextSt = tgt || "default";
      setState(screenKey, nextSt);
      const sel = document.getElementById("proto-state-select");
      if (sel) sel.value = nextSt;
    }
    else if (kind === "open_modal") {
      const d = document.getElementById("dlg-" + screenKey + "--" + tgt) || document.getElementById("dlg-" + tgt);
      if (d && d.showModal) d.showModal(); else if (d) d.setAttribute("open", "");
    }
    else if (kind === "close_modal") {
      const d = document.getElementById("dlg-" + screenKey + "--" + tgt) || document.getElementById("dlg-" + tgt) || actEl.closest("dialog");
      if (d && d.close) d.close(); else if (d) d.removeAttribute("open");
    }
    else if (kind === "toggle") {
      const el = document.getElementById("el-" + screenKey + "--" + tgt) || document.getElementById("el-" + tgt);
      if (el) el.hidden = !el.hidden;
    }
    else if (kind === "set_value") {
      const el = document.getElementById("el-" + screenKey + "--" + tgt) || document.getElementById("el-" + tgt);
      if (el && "value" in el) el.value = txt;
    }
    else if (kind === "toast") { showToast(txt || S.toast_default_action || "Action recorded"); }
  }
  document.addEventListener("click", function(ev){
    if (commentMode) {
      const targetEl = ev.target.closest("[data-proto-el]");
      if (targetEl && !ev.target.closest("#proto-overlay-bar") && !ev.target.closest("#proto-fb-dialog")) {
        ev.preventDefault();
        ev.stopPropagation();
        pendingAnchor = {
          screen: currentScreen,
          element: targetEl.dataset.protoEl,
          state: currentState[currentScreen] || "default",
          req_refs: (targetEl.dataset.reqRefs || "").split(",").filter(Boolean)
        };
        document.getElementById("fb-anchor-label").textContent =
          pendingAnchor.screen + " / " + pendingAnchor.element + " (" + pendingAnchor.state + ")";
        const dlg = document.getElementById("proto-fb-dialog");
        if (dlg && dlg.showModal) dlg.showModal(); else if (dlg) dlg.setAttribute("open", "");
        return;
      }
    }
    const actEl = ev.target.closest("[data-action]");
    if (!actEl) return;
    if (actEl.tagName === "FORM" || actEl.tagName === "SELECT") return;
    runAction(actEl);
  });
  document.addEventListener("change", function(ev){
    const actEl = ev.target.closest("[data-action]");
    if (actEl && (actEl.tagName === "SELECT" || actEl.tagName === "INPUT")) runAction(actEl);
  });
  const fbForm = document.getElementById("fb-form");
  if (fbForm) {
    fbForm.addEventListener("submit", function(ev){
      ev.preventDefault();
      if (!pendingAnchor) return;
      const items = loadFeedback();
      items.push({
        id: "fb" + (items.length + 1),
        screen: pendingAnchor.screen,
        element: pendingAnchor.element,
        state: pendingAnchor.state,
        req_refs: pendingAnchor.req_refs,
        kind: document.getElementById("fb-kind").value,
        text: document.getElementById("fb-text").value.trim()
      });
      const ok = saveFeedback(items);
      document.getElementById("fb-count").textContent = String(items.length);
      document.getElementById("fb-text").value = "";
      syncCopyArea();
      const dlg = document.getElementById("proto-fb-dialog");
      if (dlg && dlg.close) dlg.close();
      showToast(ok ? (S.toast_saved || "Feedback saved locally") : (S.toast_saved_fallback || "Saved in memory"));
    });
  }
  document.addEventListener("submit", function(ev){
    const actEl = ev.target && ev.target.closest ? ev.target.closest("[data-action]") : null;
    if (actEl) { ev.preventDefault(); runAction(actEl); }
  });
  document.getElementById("btn-comment-toggle").addEventListener("click", function(){
    commentMode = !commentMode;
    document.body.classList.toggle("comment-mode", commentMode);
    this.classList.toggle("btn-neutral", commentMode);
    showToast(commentMode ? (S.toast_comment_on || "Comment mode ON") : (S.toast_comment_off || "Comment mode OFF"));
  });
  document.getElementById("proto-state-select").addEventListener("change", function(){
    setState(currentScreen, this.value);
  });
  document.getElementById("btn-export-json").addEventListener("click", function(){
    const payload = syncCopyArea();
    const blob = new Blob([payload], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    window.__lastExportUrl = url;
    const a = document.createElement("a");
    a.href = url;
    a.download = (boot.prototype_id || "prototype") + "-feedback.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    showToast(S.toast_exported || "Exported feedback.json");
  });
  const copyBtn = document.getElementById("btn-copy-fb");
  if (copyBtn) {
    copyBtn.addEventListener("click", function(){
      const payload = syncCopyArea();
      const area = document.getElementById("fb-copy-area");
      if (area && area.select) area.select();
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(payload).then(
            function(){ showToast(S.toast_copied || "Feedback JSON copied"); },
            function(){ showToast(S.toast_copy_ready || "Copy from box"); }
          );
          return;
        }
      } catch (_e) {}
      showToast(S.toast_copy_ready || "Copy from box");
    });
  }
  window.__protoApi = { loadFeedback, buildPayload, activateScreen, setState };
  window.addEventListener("hashchange", function(){ activateScreen((location.hash || "").slice(1)); });
  document.getElementById("fb-count").textContent = String(loadFeedback().length);
  syncCopyArea();
  activateScreen((location.hash || "").slice(1) || boot.start_screen);
})();
"""


def get_ui_strings(lang: str = "en") -> dict[str, str]:
    """Return UI chrome strings for *lang*, falling back to ``en``."""
    base = (lang or "en").strip().lower().split("-")[0]
    chosen = dict(UI_STRINGS["en"])
    if base in UI_STRINGS and base != "en":
        chosen.update(UI_STRINGS[base])
    return chosen


def _clean_lang_attr(lang: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9-]", "", (lang or "en").strip())
    return cleaned or "en"


def vendored_daisyui_info(vendor_dir: Path = VENDOR_DAISYUI_DIR) -> dict[str, Any]:
    """Read vendored daisyUI manifest metadata."""
    manifest_path = vendor_dir / "manifest.json"
    if not manifest_path.is_file():
        return {"package": "daisyui", "version": "missing", "license": DAISYUI_LICENSE, "files": {}}
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def verify_vendored_daisyui(vendor_dir: Path = VENDOR_DAISYUI_DIR) -> tuple[bool, list[str]]:
    """Verify vendored daisyUI CSS & LICENSE files against ``manifest.json`` SHA-256 digests."""
    manifest_path = vendor_dir / "manifest.json"
    if not manifest_path.is_file():
        return False, [f"missing manifest.json at {manifest_path}"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    if manifest.get("version") != DAISYUI_VERSION:
        errors.append(f"version mismatch: {manifest.get('version')!r} != {DAISYUI_VERSION!r}")
    if manifest.get("license") != DAISYUI_LICENSE:
        errors.append(f"license mismatch: {manifest.get('license')!r} != {DAISYUI_LICENSE!r}")
    files = manifest.get("files") or {}
    for rel, expected_hash in sorted(files.items()):
        fpath = vendor_dir / rel
        if not fpath.is_file():
            errors.append(f"missing vendored file: {rel}")
            continue
        actual = hashlib.sha256(fpath.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if actual != expected_hash:
            errors.append(f"SHA-256 mismatch for {rel}")
    return not errors, errors


def _collect_css(proto: Prototype, *, skin: SkinName, vendor_dir: Path = VENDOR_DAISYUI_DIR) -> tuple[str, list[str]]:
    needed: set[str] = set(SHELL_CSS_FILES)
    for scr in proto.screens:
        for el in scr.elements.values():
            needed.update(COMPONENT_CSS_MAP.get(el.type, ()))

    theme_file = "theme/light.css" if skin == "plain" else "theme/wireframe.css"
    license_path = vendor_dir / "LICENSE"
    license_text = (
        license_path.read_text(encoding="utf-8").replace("*/", "* /").strip() if license_path.is_file() else ""
    )
    chunks: list[str] = []
    if license_text:
        chunks.append(f"/* daisyUI {DAISYUI_VERSION} ({DAISYUI_LICENSE})\n{license_text}\n*/")
    chunks.extend((vendor_dir / rel).read_text(encoding="utf-8") for rel in BASE_CSS_FILES)
    chunks.append((vendor_dir / theme_file).read_text(encoding="utf-8"))

    used_components = sorted(needed)
    for fname in used_components:
        comp_path = vendor_dir / "components" / fname
        if comp_path.is_file():
            chunks.append(comp_path.read_text(encoding="utf-8"))
    chunks.append(OWN_LAYOUT_CSS)
    return "\n".join(chunks), used_components


def _render_chart_svg(title: str, dataset: Dataset) -> str:
    rows = dataset.rows[:8]
    vals: list[tuple[str, float]] = []
    for r in rows:
        lbl = str(r[0]) if r else ""
        try:
            num = float(str(r[1])) if len(r) > 1 else 0.0
        except ValueError:
            num = 0.0
        vals.append((lbl, max(0.0, num)))
    max_v = max((v for _, v in vals), default=1.0) or 1.0
    w, h = 440, 172
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff" stroke="#d4d4d4"/>',
        f'<text x="14" y="22" font-family="system-ui, sans-serif" font-size="13" font-weight="600" fill="#222222">{escape(title)}</text>',
    ]
    bar_w = 50
    gap = 20
    base_y = 136
    for idx, (lbl, v) in enumerate(vals):
        bh = max(4.0, (v / max_v) * 84.0)
        x = 20 + idx * (bar_w + gap)
        y = base_y - bh
        val_txt = str(int(v) if v.is_integer() else round(v, 2))
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w}" height="{bh:.1f}" fill="#bdbdbd" stroke="#525252"/>'
        )
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{y - 4:.1f}" text-anchor="middle" font-family="system-ui, sans-serif" font-size="11" fill="#222222">{escape(val_txt)}</text>'
        )
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="154" text-anchor="middle" font-family="system-ui, sans-serif" font-size="11" fill="#333333">{escape(lbl[:12])}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _render_screen_flow(proto: Prototype, strings: dict[str, str]) -> tuple[str, str, list[dict[str, Any]]]:
    if not proto.screens:
        return "", "none", []
    proc, ledger = plan_to_flow_ir(proto, enforce_budget=True)
    collapsed_count = len({eid for entry in ledger if entry.kind == "collapse" for eid in entry.ids})
    if collapsed_count > 0 and any(n.id.startswith("collapsed_steps") for n in proc.nodes):
        local_label = (
            strings["overview_more_screens_one"]
            if collapsed_count == 1
            else strings["overview_more_screens_many"].format(count=collapsed_count)
        )
        proc = proc.model_copy(
            update={
                "nodes": [
                    n.model_copy(update={"label": local_label}) if n.id.startswith("collapsed_steps") else n
                    for n in proc.nodes
                ]
            }
        )
    ledger_dicts = [entry.model_dump(mode="json") for entry in ledger]
    try:
        svg = render_process_svg(proc, slug="proto-flow")
        return svg, "graphviz", ledger_dicts
    except (FileNotFoundError, RuntimeError):
        items = "".join(
            f'<li class="list-row"><code>{escape(edge.src)}</code> &rarr; <code>{escape(edge.dst)}</code>'
            f"{(' (' + escape(edge.label) + ')') if edge.label else ''}</li>"
            for edge in proc.edges
        )
        fallback = (
            f'<div class="proto-surface-1 proto-stack">'
            f'<p class="proto-muted">{escape(strings["overview_fallback_note"])}</p>'
            f'<ul class="list">{items}</ul></div>'
        )
        return fallback, "fallback", ledger_dicts


def _action_attrs(el: Element) -> str:
    on = el.on
    for trigger in ("click", "change", "submit"):
        if trigger in on:
            act = on[trigger]
            return (
                f' data-action="{escape(act.kind)}"'
                f' data-target="{escape(act.target or "")}"'
                f' data-text="{escape(act.text or "")}"'
            )
    return ""


def _as_int(value: Any, default: int) -> int:
    return int(value) if isinstance(value, int | float) and not isinstance(value, bool) else default


def _render_element(
    screen_id: str,
    el_id: str,
    elements_by_id: dict[str, Element],
    datasets_by_id: dict[str, Dataset],
    strings: dict[str, str],
    rendered_ids: set[str],
) -> str:
    if el_id in rendered_ids:
        return ""
    rendered_ids.add(el_id)
    el = elements_by_id[el_id]
    etype = el.type
    p = el.props
    refs_attr = escape(",".join(el.req_refs))
    act = _action_attrs(el)
    scoped_dom_id = f"{escape(screen_id)}--{escape(el_id)}"
    data_attrs = f' data-proto-el="{escape(el_id)}" data-req-refs="{refs_attr}"'
    wrap_attr = f' id="el-{scoped_dom_id}"{data_attrs}'

    if etype == "heading":
        lvl = _as_int(p.get("level"), 2)
        lvl = lvl if lvl in (1, 2, 3) else 2
        tag = f"h{lvl}"
        sub_val = str(p.get("subtitle") or "")
        sub = f'<p class="proto-sub">{escape(sub_val)}</p>' if sub_val else ""
        return f'<div{wrap_attr}><{tag} class="proto-heading">{escape(str(p.get("text", el_id)))}</{tag}>{sub}</div>'
    if etype == "text":
        cls = ' class="proto-muted"' if p.get("muted") else ""
        return f"<p{wrap_attr}{cls}>{escape(str(p.get('text', '')))}</p>"
    if etype == "note":
        return (
            f'<div{wrap_attr} class="alert alert-warning">'
            f"<span><strong>{escape(strings['note_prefix'])}</strong> {escape(str(p.get('text', '')))}</span></div>"
        )
    if etype == "badge":
        var = escape(str(p.get("variant", "neutral")))
        return f'<span{wrap_attr} class="badge badge-{var}">{escape(str(p.get("label", "")))}</span>'
    if etype == "alert":
        alert_lvl = escape(str(p.get("level", "info")))
        title = escape(str(p.get("title", "")))
        msg = escape(str(p.get("message", "")))
        return f'<div{wrap_attr} class="alert alert-{alert_lvl}"><div><strong>{title}:</strong> {msg}</div></div>'
    if etype == "button":
        var = escape(str(p.get("variant", "neutral")))
        cls = "btn btn-sm" if var == "default" else f"btn btn-sm btn-{var}"
        return f'<button type="button"{wrap_attr} class="{cls}"{act}>{escape(str(p.get("label", el_id)))}</button>'
    if etype == "link":
        click_act = el.on.get("click")
        href = f"#{escape(click_act.target or '')}" if click_act and click_act.kind == "goto" else "#top"
        return f'<a href="{href}"{wrap_attr} class="link"{act}>{escape(str(p.get("label", el_id)))}</a>'
    if etype == "card":
        kids = "".join(
            _render_element(screen_id, cid, elements_by_id, datasets_by_id, strings, rendered_ids)
            for cid in el.children
            if cid in elements_by_id
        )
        body = str(p.get("body", ""))
        body_html = f"<p>{escape(body)}</p>" if body else ""
        return (
            f'<div{wrap_attr} class="card border proto-surface-1">'
            f'<div class="card-body"><h3 class="card-title">{escape(str(p.get("title", "")))}</h3>'
            f"{body_html}{kids}</div></div>"
        )
    if etype == "stats":
        raw_items = p.get("items")
        items_list = raw_items if isinstance(raw_items, list) else []
        cells = []
        for raw in items_list:
            k, _, v = str(raw).partition("|")
            cells.append(
                f'<div class="stat"><div class="stat-title">{escape(k)}</div><div class="stat-value">{escape(v)}</div></div>'
            )
        return f'<div{wrap_attr} class="stats shadow proto-surface-1">{"".join(cells)}</div>'
    if etype == "tabs":
        active = str(p.get("active", ""))
        raw_tabs = p.get("tabs")
        tab_list = raw_tabs if isinstance(raw_tabs, list) else []
        ts = "".join(
            f'<button type="button" class="tab{" tab-active" if str(t) == active else ""}">{escape(str(t))}</button>'
            for t in tab_list
        )
        return f'<div{wrap_attr} class="tabs tabs-border">{ts}</div>'
    if etype == "steps":
        cur = _as_int(p.get("current"), 0)
        raw_steps = p.get("steps")
        step_list = raw_steps if isinstance(raw_steps, list) else []
        items = "".join(
            f'<li class="step{" step-primary" if i <= cur else ""}">{escape(str(st))}</li>'
            for i, st in enumerate(step_list)
        )
        return f'<ul{wrap_attr} class="steps">{items}</ul>'
    if etype == "timeline":
        raw_events = p.get("events")
        events = raw_events if isinstance(raw_events, list) else []
        last_idx = len(events) - 1
        lis = []
        for idx, ev in enumerate(events):
            hr_top = "<hr/>" if idx > 0 else ""
            hr_bot = "<hr/>" if idx < last_idx else ""
            lis.append(
                f'<li>{hr_top}<div class="timeline-middle">*</div><div class="timeline-end timeline-box">{escape(str(ev))}</div>{hr_bot}</li>'
            )
        return f'<ul{wrap_attr} class="timeline timeline-vertical">{"".join(lis)}</ul>'
    if etype == "filter_bar":
        raw_opts = p.get("options")
        opts_list = raw_opts if isinstance(raw_opts, list) else []
        opts = "".join(
            f'<button type="button" class="btn btn-xs btn-outline">{escape(str(o))}</button>' for o in opts_list
        )
        return (
            f'<div{wrap_attr} class="proto-row proto-surface-2">'
            f'<input class="input input-sm" type="search" placeholder="{escape(str(p.get("placeholder", "Filter...")))}"/>{opts}</div>'
        )
    if etype == "pagination":
        cur_p = _as_int(p.get("current"), 1)
        tot_p = _as_int(p.get("total"), 1)
        page_lbl = strings["page_of"].format(current=cur_p, total=tot_p)
        return (
            f'<div{wrap_attr} class="proto-row"><button type="button" class="btn btn-xs">&laquo;</button>'
            f'<span class="text-sm">{escape(page_lbl)}</span>'
            f'<button type="button" class="btn btn-xs">&raquo;</button></div>'
        )
    if etype == "image_placeholder":
        h_raw = p.get("height", 120)
        h_px = int(h_raw) if isinstance(h_raw, int | float) else 120
        return (
            f'<div{wrap_attr} class="proto-placeholder" style="min-height:{h_px}px">'
            f"{escape(str(p.get('label', 'Image Placeholder')))}</div>"
        )
    if etype == "empty_state":
        return (
            f'<div{wrap_attr} class="proto-surface-2"><strong>{escape(str(p.get("title", "No items")))}</strong>'
            f"<p>{escape(str(p.get('message', '')))}</p></div>"
        )
    if etype == "list":
        raw_items = p.get("items")
        items_list = raw_items if isinstance(raw_items, list) else []
        list_html = "".join(f'<li class="list-row">{escape(str(item))}</li>' for item in items_list)
        return (
            f'<div{wrap_attr} class="proto-surface-1"><strong>{escape(str(p.get("title", "")))}</strong>'
            f'<ul class="list">{list_html}</ul></div>'
        )
    if etype == "table":
        ds = datasets_by_id.get(str(p.get("dataset", "")), Dataset(columns=[], rows=[]))
        ths = "".join(f"<th>{escape(str(c))}</th>" for c in ds.columns)
        trs = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in row) + "</tr>" for row in ds.rows)
        cap_txt = str(p.get("caption", ""))
        cap = f'<div style="font-weight:600;margin-bottom:0.4rem">{escape(cap_txt)}</div>' if cap_txt else ""
        return (
            f'<div{wrap_attr} class="proto-surface-1">{cap}'
            f'<div style="overflow-x:auto"><table class="table table-zebra"><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></div></div>'
        )
    if etype == "chart":
        ds = datasets_by_id.get(str(p.get("dataset", "")), Dataset(columns=[], rows=[]))
        return f'<div{wrap_attr} class="proto-surface-1">{_render_chart_svg(str(p.get("title", "Chart")), ds)}</div>'
    if etype == "form":
        kids = "".join(
            _render_element(screen_id, cid, elements_by_id, datasets_by_id, strings, rendered_ids)
            for cid in el.children
            if cid in elements_by_id
        )
        return (
            f'<fieldset{wrap_attr} class="fieldset proto-surface-1 proto-stack">'
            f'<legend class="fieldset-legend">{escape(str(p.get("title", "Form")))}</legend>{kids}</fieldset>'
        )
    if etype == "field":
        kind = str(p.get("kind", "text"))
        lbl = escape(str(p.get("label", el_id)))
        ph = escape(str(p.get("placeholder", "")))
        hint = escape(str(p.get("hint", "")))
        raw_opts = p.get("options")
        opts_list = raw_opts if isinstance(raw_opts, list) else []
        if kind == "textarea":
            return f'<label{wrap_attr} class="proto-stack"><span>{lbl}</span><textarea class="textarea" placeholder="{ph}"></textarea></label>'
        if kind == "select":
            opts = "".join(f"<option>{escape(str(o))}</option>" for o in opts_list)
            return f'<label{wrap_attr} class="proto-stack"><span>{lbl}</span><select class="select"{act}>{opts}</select></label>'
        if kind == "checkbox":
            chk = " checked" if p.get("checked") else ""
            return f'<label{wrap_attr} class="proto-row"><input type="checkbox" class="checkbox"{chk}{act}/><span>{lbl}</span></label>'
        if kind == "toggle":
            chk = " checked" if p.get("checked") else ""
            return f'<label{wrap_attr} class="proto-row"><input type="checkbox" class="toggle"{chk}{act}/><span>{lbl}</span></label>'
        if kind == "radio":
            opts = "".join(
                f'<label class="proto-row"><input type="radio" name="rad-{scoped_dom_id}" class="radio"{act}/><span>{escape(str(o))}</span></label>'
                for o in opts_list
            )
            return f'<div{wrap_attr} class="proto-stack"><span>{lbl}</span><div class="proto-row">{opts}</div></div>'
        if kind == "file":
            hint_html = f"<small>{hint}</small>" if hint else ""
            return f'<label{wrap_attr} class="proto-stack"><span>{lbl}</span><input type="file" class="file-input"/>{hint_html}</label>'
        if kind == "date":
            return f'<label{wrap_attr} class="proto-stack"><span>{lbl}</span><input type="date" class="input"/></label>'
        if kind == "validator":
            return (
                f'<div{wrap_attr} class="proto-surface-2"><span class="badge badge-outline">{escape(strings["validator_badge"])}</span> '
                f"<span>{lbl}: {hint}</span></div>"
            )
        return f'<label{wrap_attr} class="proto-stack"><span>{lbl}</span><input type="text" class="input" placeholder="{ph}"/></label>'
    if etype == "modal":
        kids = "".join(
            _render_element(screen_id, cid, elements_by_id, datasets_by_id, strings, rendered_ids)
            for cid in el.children
            if cid in elements_by_id
        )
        return (
            f'<dialog id="dlg-{scoped_dom_id}" class="modal"{data_attrs}>'
            f'<div class="modal-box proto-surface-1"><h3>{escape(str(p.get("title", "Dialog")))}</h3>'
            f'<p>{escape(str(p.get("body", "")))}</p><div class="modal-action proto-row">{kids}</div></div></dialog>'
        )
    return f"<div{wrap_attr}>{escape(el_id)}</div>"


def _render_slot_items(
    slot_name: str,
    scr: Screen,
    datasets_by_id: dict[str, Dataset],
    strings: dict[str, str],
    rendered_ids: set[str],
) -> str:
    return "".join(
        _render_element(scr.id, cid, scr.elements, datasets_by_id, strings, rendered_ids)
        for cid in scr.slots.get(slot_name, [])
        if cid in scr.elements
    )


def _render_archetype_layout(scr: Screen, datasets_by_id: dict[str, Dataset], strings: dict[str, str]) -> str:
    rendered_ids: set[str] = set()
    hdr_html = _render_slot_items("header", scr, datasets_by_id, strings, rendered_ids)
    flt_html = _render_slot_items("filters", scr, datasets_by_id, strings, rendered_ids)
    main_html = _render_slot_items("main", scr, datasets_by_id, strings, rendered_ids)
    side_html = _render_slot_items("side", scr, datasets_by_id, strings, rendered_ids)
    act_html = _render_slot_items("actions", scr, datasets_by_id, strings, rendered_ids)

    header_block = (
        f'<div class="proto-between" data-slot="header">'
        f'<div class="proto-stack">{hdr_html}</div>'
        f'<span class="badge badge-outline">{escape(scr.actor)} &middot; {escape(scr.archetype)}</span>'
        f"</div>"
    )
    actions_block = f'<div class="proto-row proto-actions-bar" data-slot="actions">{act_html}</div>' if act_html else ""

    arch = scr.archetype
    if arch == "list":
        filters_block = (
            f'<div class="proto-stack proto-filters-bar" data-slot="filters">{flt_html}</div>' if flt_html else ""
        )
        main_block = f'<div class="proto-stack" data-slot="main">{main_html}</div>'
        return f'<div class="proto-archetype proto-arch-list proto-stack">{header_block}{filters_block}{main_block}{actions_block}</div>'

    if arch in ("detail", "dashboard"):
        grid_cls = "proto-grid-detail" if arch == "detail" else "proto-grid-dashboard"
        main_col = f'<div class="proto-stack" data-slot="main">{main_html}</div>'
        side_col = (
            f'<aside class="proto-stack proto-surface-2" data-slot="side">{side_html}</aside>' if side_html else ""
        )
        grid_wrap = f'<div class="{grid_cls}">{main_col}{side_col}</div>' if side_col else main_col
        return (
            f'<div class="proto-archetype proto-arch-{arch} proto-stack">{header_block}{grid_wrap}{actions_block}</div>'
        )

    if arch == "form":
        main_block = f'<div class="proto-form-col proto-stack" data-slot="main">{main_html}</div>'
        return (
            f'<div class="proto-archetype proto-arch-form proto-stack">{header_block}{main_block}{actions_block}</div>'
        )

    if arch == "wizard":
        main_block = f'<div class="proto-surface-1 proto-wizard-body proto-stack" data-slot="main">{main_html}</div>'
        return f'<div class="proto-archetype proto-arch-wizard proto-stack">{header_block}{main_block}{actions_block}</div>'

    if arch == "auth":
        main_block = f'<div class="proto-stack" data-slot="main">{main_html}</div>'
        return (
            f'<div class="proto-archetype proto-arch-auth proto-auth-wrap proto-surface-1 proto-stack">'
            f"{header_block}{main_block}{actions_block}</div>"
        )

    # blank
    main_block = f'<div class="proto-stack" data-slot="main">{main_html}</div>'
    return f'<div class="proto-archetype proto-arch-blank proto-stack">{header_block}{main_block}{actions_block}</div>'


def render_prototype(
    proto: Prototype,
    *,
    skin: SkinName | None = None,
    config: AppConfig | None = None,
    lang: str = "en",
    include_overview: bool = True,
    coverage: PrototypeCoverageReport | None = None,
    vendor_dir: Path = VENDOR_DAISYUI_DIR,
) -> tuple[str, dict[str, Any]]:
    """Deterministically render *proto* to a single self-contained HTML string and metadata dict."""
    ok_vendor, vendor_errs = verify_vendored_daisyui(vendor_dir)
    if not ok_vendor:
        raise RuntimeError(f"vendored daisyUI integrity failure: {vendor_errs}")

    effective_skin: SkinName = skin or (config.prototype.skin if config is not None else proto.skin)
    theme_attr = "light" if effective_skin == "plain" else "wireframe"
    lang_attr = _clean_lang_attr(lang)
    strings = get_ui_strings(lang_attr)
    if proto.source_kind == "idea_brief":
        base_lang = (lang_attr or "en").strip().lower().split("-")[0]
        strings.update(CONCEPT_UI_STRINGS["en"])
        if base_lang in CONCEPT_UI_STRINGS and base_lang != "en":
            strings.update(CONCEPT_UI_STRINGS[base_lang])

    ir_sha = prototype_ir_sha256(proto)
    css, used_components = _collect_css(proto, skin=effective_skin, vendor_dir=vendor_dir)

    nav_items = [
        f'<li><a href="#{escape(s.id)}" data-nav-screen="{escape(s.id)}" data-action="goto" data-target="{escape(s.id)}">{escape(s.title)}</a></li>'
        for s in proto.screens
    ]
    flow_markup = ""
    overview_renderer = "disabled"
    flow_ledger: list[dict[str, Any]] = []
    if include_overview:
        flow_markup, overview_renderer, flow_ledger = _render_screen_flow(proto, strings)
        if flow_markup:
            nav_items.append(
                f'<li><a href="#_overview" data-nav-screen="_overview" data-action="goto" data-target="_overview">{escape(strings["overview_nav"])}</a></li>'
            )

    screens_html: list[str] = []
    screen_reqs: dict[str, list[str]] = {}
    for scr in proto.screens:
        sid = scr.id
        screen_reqs[sid] = list(scr.req_refs)
        default_state = (
            f'<div class="proto-state active" data-state-name="default">'
            f"{_render_archetype_layout(scr, proto.datasets, strings)}</div>"
        )
        other_states: list[str] = []
        if "empty" in scr.states:
            other_states.append(
                '<div class="proto-state" data-state-name="empty"><div class="proto-surface-1 proto-stack">'
                f"<h2>{escape(scr.title)} {escape(strings['empty_suffix'])}</h2>"
                f"<p>{escape(strings['empty_message'])}</p></div></div>"
            )
        if "loading" in scr.states:
            other_states.append(
                '<div class="proto-state" data-state-name="loading"><div class="proto-surface-1 proto-stack">'
                f'<div class="proto-row"><span class="loading loading-spinner"></span><span>{escape(strings["loading_message"])}</span></div>'
                '<div class="skeleton" style="height:2rem;width:60%"></div>'
                '<div class="skeleton" style="height:6rem;width:100%"></div></div></div>'
            )
        if "error" in scr.states:
            other_states.append(
                '<div class="proto-state" data-state-name="error"><div class="alert alert-error">'
                f"<span><strong>{escape(strings['error_prefix'])} ({escape(scr.title)}):</strong> "
                f"{escape(strings['error_message'])}</span></div></div>"
            )
        screens_html.append(
            f'<section id="scr-{escape(sid)}" class="proto-screen">{default_state}{"".join(other_states)}</section>'
        )

    if flow_markup:
        screen_reqs["_overview"] = []
        screens_by_id = {scr.id: scr for scr in proto.screens}
        collapsed_screen_ids = list(
            dict.fromkeys(eid for entry in flow_ledger for eid in entry.get("ids", []) if eid in screens_by_id)
        )
        collapsed_panel_html = ""
        if collapsed_screen_ids:
            collapsed_items_html = "".join(
                f'<li><a href="#{escape(csid)}" class="link" data-action="goto" data-target="{escape(csid)}">'
                f"{escape(screens_by_id[csid].title)}</a> "
                f'<span class="proto-muted">({escape(screens_by_id[csid].actor)})</span></li>'
                for csid in collapsed_screen_ids
            )
            collapsed_heading = strings["overview_collapsed_heading"].format(count=len(collapsed_screen_ids))
            collapsed_panel_html = (
                '<div id="proto-overview-collapsed" class="proto-surface-2 proto-stack proto-overview-collapsed">'
                f"<strong>{escape(collapsed_heading)}</strong>"
                f'<ul id="proto-overview-collapsed-list" class="proto-overview-collapsed-list">{collapsed_items_html}</ul>'
                "</div>"
            )
        screens_html.append(
            '<section id="scr-_overview" class="proto-screen"><div class="proto-state active" data-state-name="default">'
            f'<div class="proto-stack"><h2 class="proto-heading">{escape(strings["overview_heading"])}</h2>'
            f'<div class="proto-svg-wrap">{flow_markup}</div>{collapsed_panel_html}</div></div></section>'
        )

    boot_json = (
        json.dumps(
            {
                "prototype_id": proto.prototype_id,
                "ir_sha256": ir_sha,
                "start_screen": proto.start_screen,
                "screen_reqs": screen_reqs,
                "strings": strings,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )

    coverage_summary_text = ""
    partial_note_text = ""
    coverage_note_html = ""
    non_ui_panel_html = ""
    if coverage is not None:
        ui_covered = coverage.shown_count + coverage.noted_count
        ui_total = ui_covered + coverage.gap_count
        coverage_summary_text = strings["coverage_summary_note"].format(
            shown=ui_covered,
            total=coverage.total_coverage_rows,
            non_ui=coverage.non_ui_count,
        )
        note_parts = [f"<span>{escape(coverage_summary_text)}</span>"]
        alert_cls = "alert-info"
        if proto.source_kind == "idea_brief":
            disc_text = (
                "Exclusiones fuera de alcance y recortes registrados en idea_brief.md y concept_prototype_metadata.json."
                if (lang_attr or "en").strip().lower().split("-")[0] == "es"
                else "Out-of-scope exclusions and clipped-claim marks are recorded in idea_brief.md and concept_prototype_metadata.json."
            )
            note_parts.append(f"<span>{escape(disc_text)}</span>")
        if ui_total > 0 and ui_covered < ui_total:
            partial_note_text = strings["partial_coverage_note"].format(
                covered=ui_covered,
                total=ui_total,
                gaps=coverage.gap_count,
                screens=len(proto.screens),
            )
            note_parts.append(f"<span>{escape(partial_note_text)}</span>")
            alert_cls = "alert-warning"
        coverage_note_html = (
            f'<div id="proto-coverage-note" class="alert {alert_cls}" role="status">{"".join(note_parts)}</div>'
        )

        non_ui_entries: list[tuple[str, str]] = []
        if coverage.non_ui_audit:
            non_ui_entries = [
                (item.req_id, item.reason)
                for item in coverage.non_ui_audit
                if item.disposition == "non-ui" and not item.forced_noted
            ]
        elif coverage.rows:
            non_ui_entries = [(r.req_id, r.reason) for r in coverage.rows if r.status == "non-ui"]
        non_ui_label = strings["non_ui_panel_summary"].format(count=coverage.non_ui_count)
        if non_ui_entries:
            non_ui_items = "".join(
                f"<li><code>{escape(rid)}</code>: {escape(reason)}</li>"
                if reason
                else f"<li><code>{escape(rid)}</code></li>"
                for rid, reason in non_ui_entries
            )
            non_ui_body = f'<ul class="proto-non-ui-list">{non_ui_items}</ul>'
        else:
            non_ui_body = f'<p class="proto-muted">{escape(strings["non_ui_panel_empty"])}</p>'
        non_ui_panel_html = (
            f'<details id="proto-non-ui-details" class="proto-non-ui-details">'
            f"<summary>{escape(non_ui_label)}</summary>{non_ui_body}</details>"
        )

    doc = (
        f'<!doctype html><html lang="{escape(lang_attr)}" data-theme="{theme_attr}"><head><meta charset="utf-8"/>'
        '<meta name="viewport" content="width=device-width,initial-scale=1"/>'
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:;\"/>"
        f"<title>{escape(proto.title)} — {escape(strings['sidebar_root'])}</title>"
        f"<style>{css}</style></head><body>"
        '<div id="top" class="proto-banner">'
        f"<span><strong>{escape(strings['banner_prefix'])}</strong> &middot; {escape(proto.title)}</span>"
        f"<span>{escape(strings['ir_hash_label'])}: <code>{ir_sha[:12]}</code> &middot; daisyUI {DAISYUI_VERSION} ({DAISYUI_LICENSE})</span>"
        "</div>"
        '<div id="proto-overlay-bar" class="proto-overlay-bar">'
        '<div class="proto-row">'
        f'<button id="btn-comment-toggle" type="button" class="btn btn-sm">{escape(strings["comment_toggle"])} (<span id="fb-count">0</span>)</button>'
        f'<label class="proto-row"><span>{escape(strings["state_label"])}</span>'
        '<select id="proto-state-select" class="select select-sm">'
        f'<option value="default">{escape(strings["state_default"])}</option>'
        f'<option value="empty">{escape(strings["state_empty"])}</option>'
        f'<option value="loading">{escape(strings["state_loading"])}</option>'
        f'<option value="error">{escape(strings["state_error"])}</option></select></label>'
        "</div>"
        f'<button id="btn-export-json" type="button" class="btn btn-sm btn-primary">{escape(strings["export_button"])}</button>'
        "</div>"
        '<div class="proto-shell">'
        '<aside class="proto-sidebar">'
        f'<div class="breadcrumbs text-xs"><ul><li>{escape(strings["sidebar_root"])}</li><li>{escape(strings["sidebar_screens"])}</li></ul></div>'
        f'<ul class="menu menu-sm">{"".join(nav_items)}</ul>'
        "</aside>"
        f'<main class="proto-main">{coverage_note_html}{"".join(screens_html)}'
        '<section id="proto-req-box" class="proto-surface-2 proto-req-panel">'
        f'<strong>{escape(strings["req_panel_label"])}</strong> <span id="proto-req-list"></span>'
        f"{non_ui_panel_html}"
        "</section>"
        f"<details><summary>{escape(strings['copy_fallback_summary'])}</summary>"
        '<div class="proto-stack" style="margin-top:0.5rem">'
        '<textarea id="fb-copy-area" class="textarea" style="width:100%;min-height:6rem" readonly></textarea>'
        f'<div class="proto-row"><button id="btn-copy-fb" type="button" class="btn btn-xs btn-outline">{escape(strings["copy_button"])}</button></div>'
        "</div></details>"
        "</main></div>"
        '<dialog id="proto-fb-dialog" class="modal"><form id="fb-form" class="modal-box proto-surface-1 proto-stack">'
        f'<h3>{escape(strings["fb_dialog_title"])}</h3><div id="fb-anchor-label" class="text-xs"></div>'
        '<select id="fb-kind" class="select select-sm">'
        f'<option value="change">{escape(strings["fb_kind_change"])}</option>'
        f'<option value="question">{escape(strings["fb_kind_question"])}</option>'
        f'<option value="bug">{escape(strings["fb_kind_bug"])}</option>'
        f'<option value="approve">{escape(strings["fb_kind_approve"])}</option></select>'
        f'<textarea id="fb-text" class="textarea" placeholder="{escape(strings["fb_placeholder"])}" required></textarea>'
        '<div class="modal-action proto-row">'
        f'<button type="submit" class="btn btn-sm btn-primary">{escape(strings["fb_save"])}</button>'
        f'<button type="button" class="btn btn-sm btn-ghost" data-action="close_modal" data-target="fb-dialog">{escape(strings["fb_cancel"])}</button></div>'
        "</form></dialog>"
        '<div id="proto-toast-host" class="toast toast-end proto-fb-toast"></div>'
        f'<script id="proto-meta" type="application/json">{boot_json}</script>'
        f"<script>{RUNTIME_JS}</script>"
        "</body></html>"
    )

    meta = {
        "renderer_version": RENDERER_VERSION,
        "source_kind": proto.source_kind,
        "daisyui_version": DAISYUI_VERSION,
        "daisyui_license": DAISYUI_LICENSE,
        "skin": effective_skin,
        "lang": lang_attr,
        "canonical_ir_chars": len(canonical_prototype_json(proto)),
        "ir_sha256": ir_sha,
        "html_sha256": hashlib.sha256(doc.encode("utf-8")).hexdigest(),
        "used_components": used_components,
        "raw_bytes": len(doc.encode("utf-8")),
        "gzip_bytes": len(gzip.compress(doc.encode("utf-8"))),
        "overview_renderer": overview_renderer,
        "flow_ledger": flow_ledger,
        "unverified_notice": strings["unverified_notice"],
        "unverified_browsers": ["firefox_interactions", "safari"],
        "coverage_summary_note": coverage_summary_text or None,
        "partial_coverage_note": partial_note_text or None,
    }
    return doc, meta


def build_gallery_prototype() -> Prototype:
    """Build a valid ``Prototype`` IR showcasing every Catalog v1 element and all 7 archetypes."""
    datasets = {
        "gal_tbl": Dataset(
            columns=["Component", "Variant", "Status"],
            rows=[["Table", "Zebra", "Ready"], ["Badge", "Neutral", "Ready"]],
        ),
        "gal_chart": Dataset(
            columns=["Category", "Count"],
            rows=[["Content", "8"], ["Input", "9"], ["Feedback", "6"]],
        ),
    }

    catalog_elements: dict[str, Element] = {
        "g_hdr": Element(
            type="heading",
            props={"text": "Catalog v1 Component Showcase", "subtitle": "All 22 Catalog v1 element types & variants"},
            req_refs=["FR-001"],
        ),
        "g_txt": Element(
            type="text",
            props={"text": "Plain escaped paragraph rendered via daisyUI 5.8.3 + own .proto-* CSS (no Tailwind CDN)."},
            req_refs=["FR-001"],
        ),
        "g_note": Element(
            type="note",
            props={"text": "First-class unsimulated-behaviour note keeping customers aware of prototype boundaries."},
            req_refs=["FR-001"],
        ),
        "g_badge": Element(
            type="badge",
            props={"label": "Neutral / Success / Warning / Error Badge", "variant": "success"},
            req_refs=["FR-001"],
        ),
        "g_alert": Element(
            type="alert",
            props={
                "level": "info",
                "title": "Info Alert",
                "message": "Static wireframe alert component with native semantic borders.",
            },
            req_refs=["FR-001"],
        ),
        "g_card": Element(
            type="card",
            props={"title": "Card Component", "body": "Wireframe card rendered inside .proto-surface-1 container."},
            req_refs=["FR-001"],
        ),
        "g_stats": Element(
            type="stats", props={"items": ["Elements|22", "External Requests|0", "Archetypes|7"]}, req_refs=["FR-001"]
        ),
        "g_tabs": Element(
            type="tabs", props={"tabs": ["Overview", "Properties", "States"], "active": "Overview"}, req_refs=["FR-001"]
        ),
        "g_steps": Element(
            type="steps", props={"steps": ["Plan", "Author IR", "Render", "Review"], "current": 2}, req_refs=["FR-001"]
        ),
        "g_timeline": Element(
            type="timeline",
            props={"events": ["09:00 Draft created", "09:15 Lint passed", "09:30 Ready for review"]},
            req_refs=["FR-001"],
        ),
        "g_filter": Element(
            type="filter_bar",
            props={"placeholder": "Filter catalog items...", "options": ["All", "Input", "Navigation"]},
            req_refs=["FR-001"],
        ),
        "g_tbl": Element(
            type="table", props={"caption": "Catalog Sample Table", "dataset": "gal_tbl"}, req_refs=["FR-001"]
        ),
        "g_pager": Element(type="pagination", props={"current": 1, "total": 3}, req_refs=["FR-001"]),
        "g_list": Element(
            type="list",
            props={"title": "List Block", "items": ["Synthetic row 1", "Synthetic row 2"]},
            req_refs=["FR-001"],
        ),
        "g_chart": Element(
            type="chart", props={"title": "Static Inline SVG Bar Chart", "dataset": "gal_chart"}, req_refs=["FR-001"]
        ),
        "g_img": Element(
            type="image_placeholder", props={"label": "Image Placeholder (16:9)", "height": 90}, req_refs=["FR-001"]
        ),
        "g_empty": Element(
            type="empty_state",
            props={"title": "Empty State Component", "message": "Displayed when filtered dataset is empty."},
            req_refs=["FR-001"],
        ),
        "g_link": Element(
            type="link",
            props={"label": "Jump to List Archetype ->"},
            on={"click": Action(kind="goto", target="arch_list")},
            req_refs=["FR-001"],
        ),
        "g_form": Element(
            type="form",
            props={"title": "All 9 Field Kinds"},
            children=["gf_txt", "gf_ta", "gf_sel", "gf_chk", "gf_rad", "gf_tog", "gf_dt", "gf_file", "gf_val"],
            req_refs=["FR-001"],
        ),
        "gf_txt": Element(
            type="field",
            props={"kind": "text", "label": "Text Field", "placeholder": "Sample text"},
            req_refs=["FR-001"],
        ),
        "gf_ta": Element(
            type="field",
            props={"kind": "textarea", "label": "Textarea Field", "placeholder": "Multi-line note"},
            req_refs=["FR-001"],
        ),
        "gf_sel": Element(
            type="field",
            props={"kind": "select", "label": "Select Field", "options": ["Option A", "Option B"]},
            req_refs=["FR-001"],
        ),
        "gf_chk": Element(
            type="field", props={"kind": "checkbox", "label": "Checkbox Field", "checked": True}, req_refs=["FR-001"]
        ),
        "gf_rad": Element(
            type="field",
            props={"kind": "radio", "label": "Radio Group Field", "options": ["Choice 1", "Choice 2"]},
            req_refs=["FR-001"],
        ),
        "gf_tog": Element(
            type="field", props={"kind": "toggle", "label": "Toggle Field", "checked": True}, req_refs=["FR-001"]
        ),
        "gf_dt": Element(type="field", props={"kind": "date", "label": "Date Field"}, req_refs=["FR-001"]),
        "gf_file": Element(
            type="field",
            props={"kind": "file", "label": "File Input Mock", "hint": "No network upload"},
            req_refs=["FR-001"],
        ),
        "gf_val": Element(
            type="field",
            props={"kind": "validator", "label": "Validator Message", "hint": "Inline rule notice"},
            req_refs=["FR-001"],
        ),
        "g_modal": Element(
            type="modal",
            props={"title": "Sample Modal Dialog", "body": "Triggered by closed action open_modal."},
            children=["gm_close"],
            req_refs=["FR-001"],
        ),
        "gm_close": Element(
            type="button",
            props={"label": "Close Modal", "variant": "ghost"},
            on={"click": Action(kind="close_modal", target="g_modal")},
            req_refs=["FR-001"],
        ),
        "gb_toast": Element(
            type="button",
            props={"label": "Trigger Toast", "variant": "primary"},
            on={"click": Action(kind="toast", text="Gallery action works")},
            req_refs=["FR-001"],
        ),
        "gb_modal": Element(
            type="button",
            props={"label": "Open Modal", "variant": "outline"},
            on={"click": Action(kind="open_modal", target="g_modal")},
            req_refs=["FR-001"],
        ),
        "gb_next": Element(
            type="button",
            props={"label": "Explore Archetypes", "variant": "neutral"},
            on={"click": Action(kind="goto", target="arch_list")},
            req_refs=["FR-001"],
        ),
    }
    catalog_screen = Screen(
        id="catalog_components",
        title="Catalog v1 Components",
        actor="reviewer",
        archetype="dashboard",
        states=["default", "empty", "loading", "error"],
        req_refs=["FR-001"],
        slots={
            "header": ["g_hdr", "g_badge"],
            "main": [
                "g_txt",
                "g_note",
                "g_alert",
                "g_stats",
                "g_tabs",
                "g_steps",
                "g_filter",
                "g_tbl",
                "g_pager",
                "g_chart",
                "g_form",
                "g_modal",
            ],
            "side": ["g_card", "g_list", "g_timeline", "g_img", "g_empty", "g_link"],
            "actions": ["gb_toast", "gb_modal", "gb_next"],
        },
        elements=catalog_elements,
    )

    screens: list[Screen] = [
        catalog_screen,
        Screen(
            id="arch_list",
            title="Archetype: list",
            actor="reviewer",
            archetype="list",
            states=["default", "empty"],
            req_refs=["FR-001"],
            slots={"header": ["al_h"], "filters": ["al_f"], "main": ["al_t"], "actions": ["al_b1", "al_b2"]},
            elements={
                "al_h": Element(
                    type="heading",
                    props={"text": "Archetype: list", "subtitle": "Named slots: header, filters, main, actions"},
                ),
                "al_f": Element(
                    type="filter_bar", props={"placeholder": "Filter records...", "options": ["All", "Ready"]}
                ),
                "al_t": Element(type="table", props={"caption": "List Main Slot", "dataset": "gal_tbl"}),
                "al_b1": Element(
                    type="button",
                    props={"label": "Next: detail", "variant": "primary"},
                    on={"click": Action(kind="goto", target="arch_detail")},
                ),
                "al_b2": Element(
                    type="button",
                    props={"label": "Back to Catalog", "variant": "ghost"},
                    on={"click": Action(kind="goto", target="catalog_components")},
                ),
            },
        ),
        Screen(
            id="arch_detail",
            title="Archetype: detail",
            actor="reviewer",
            archetype="detail",
            states=["default"],
            req_refs=["FR-001"],
            slots={"header": ["ad_h"], "main": ["ad_c"], "side": ["ad_s"], "actions": ["ad_b1", "ad_b2"]},
            elements={
                "ad_h": Element(
                    type="heading",
                    props={
                        "text": "Archetype: detail",
                        "subtitle": "Named slots: header, main (2fr), side (1fr), actions",
                    },
                ),
                "ad_c": Element(
                    type="card", props={"title": "Detail Main Slot", "body": "Primary entity inspection panel."}
                ),
                "ad_s": Element(
                    type="list", props={"title": "Detail Side Slot", "items": ["Owner: Analyst", "SLA: 24h"]}
                ),
                "ad_b1": Element(
                    type="button",
                    props={"label": "Next: form", "variant": "primary"},
                    on={"click": Action(kind="goto", target="arch_form")},
                ),
                "ad_b2": Element(
                    type="button",
                    props={"label": "Catalog", "variant": "ghost"},
                    on={"click": Action(kind="goto", target="catalog_components")},
                ),
            },
        ),
        Screen(
            id="arch_form",
            title="Archetype: form",
            actor="reviewer",
            archetype="form",
            states=["default", "error"],
            req_refs=["FR-001"],
            slots={"header": ["af_h"], "main": ["af_f"], "actions": ["af_b1", "af_b2"]},
            elements={
                "af_h": Element(
                    type="heading",
                    props={"text": "Archetype: form", "subtitle": "Named slots: header, focused main column, actions"},
                ),
                "af_f": Element(type="form", props={"title": "Form Main Slot"}, children=["af_in"]),
                "af_in": Element(
                    type="field", props={"kind": "text", "label": "Reference Name", "placeholder": "Example input"}
                ),
                "af_b1": Element(
                    type="button",
                    props={"label": "Next: dashboard", "variant": "primary"},
                    on={"click": Action(kind="goto", target="arch_dashboard")},
                ),
                "af_b2": Element(
                    type="button",
                    props={"label": "Catalog", "variant": "ghost"},
                    on={"click": Action(kind="goto", target="catalog_components")},
                ),
            },
        ),
        Screen(
            id="arch_dashboard",
            title="Archetype: dashboard",
            actor="reviewer",
            archetype="dashboard",
            states=["default"],
            req_refs=["FR-001"],
            slots={"header": ["ada_h"], "main": ["ada_ch"], "side": ["ada_st"], "actions": ["ada_b1", "ada_b2"]},
            elements={
                "ada_h": Element(
                    type="heading",
                    props={
                        "text": "Archetype: dashboard",
                        "subtitle": "Named slots: header, main (2fr), side (1fr), actions",
                    },
                ),
                "ada_ch": Element(type="chart", props={"title": "Dashboard Main Slot", "dataset": "gal_chart"}),
                "ada_st": Element(type="stats", props={"items": ["Throughput|94%", "Open Gaps|0"]}),
                "ada_b1": Element(
                    type="button",
                    props={"label": "Next: wizard", "variant": "primary"},
                    on={"click": Action(kind="goto", target="arch_wizard")},
                ),
                "ada_b2": Element(
                    type="button",
                    props={"label": "Catalog", "variant": "ghost"},
                    on={"click": Action(kind="goto", target="catalog_components")},
                ),
            },
        ),
        Screen(
            id="arch_wizard",
            title="Archetype: wizard",
            actor="reviewer",
            archetype="wizard",
            states=["default"],
            req_refs=["FR-001"],
            slots={"header": ["aw_h", "aw_s"], "main": ["aw_c"], "actions": ["aw_b1", "aw_b2"]},
            elements={
                "aw_h": Element(
                    type="heading",
                    props={
                        "text": "Archetype: wizard",
                        "subtitle": "Named slots: header (steps), carded main, actions",
                    },
                ),
                "aw_s": Element(type="steps", props={"steps": ["Setup", "Configure", "Confirm"], "current": 1}),
                "aw_c": Element(
                    type="card",
                    props={"title": "Wizard Main Slot", "body": "Focused step card guiding progressive disclosure."},
                ),
                "aw_b1": Element(
                    type="button",
                    props={"label": "Next: auth", "variant": "primary"},
                    on={"click": Action(kind="goto", target="arch_auth")},
                ),
                "aw_b2": Element(
                    type="button",
                    props={"label": "Catalog", "variant": "ghost"},
                    on={"click": Action(kind="goto", target="catalog_components")},
                ),
            },
        ),
        Screen(
            id="arch_auth",
            title="Archetype: auth",
            actor="reviewer",
            archetype="auth",
            states=["default", "error"],
            req_refs=["FR-001"],
            slots={"header": ["au_h"], "main": ["au_f"], "actions": ["au_b1", "au_b2"]},
            elements={
                "au_h": Element(
                    type="heading",
                    props={"text": "Archetype: auth", "subtitle": "Centered narrow card: header, main, actions"},
                ),
                "au_f": Element(type="form", props={"title": "Sign In (Mocked)"}, children=["au_in"]),
                "au_in": Element(
                    type="field", props={"kind": "text", "label": "Work Email", "placeholder": "reviewer@example.com"}
                ),
                "au_b1": Element(
                    type="button",
                    props={"label": "Next: blank", "variant": "primary"},
                    on={"click": Action(kind="goto", target="arch_blank")},
                ),
                "au_b2": Element(
                    type="button",
                    props={"label": "Catalog", "variant": "ghost"},
                    on={"click": Action(kind="goto", target="catalog_components")},
                ),
            },
        ),
        Screen(
            id="arch_blank",
            title="Archetype: blank",
            actor="reviewer",
            archetype="blank",
            states=["default"],
            req_refs=["FR-001"],
            slots={"header": ["ab_h"], "main": ["ab_t"], "actions": ["ab_b1"]},
            elements={
                "ab_h": Element(
                    type="heading",
                    props={
                        "text": "Archetype: blank",
                        "subtitle": "Clean general-purpose stack: header, main, actions",
                    },
                ),
                "ab_t": Element(type="text", props={"text": "Unconstrained content stack inside blank archetype."}),
                "ab_b1": Element(
                    type="button",
                    props={"label": "Return to Catalog", "variant": "primary"},
                    on={"click": Action(kind="goto", target="catalog_components")},
                ),
            },
        ),
    ]

    flows = [
        FlowEdge(src="catalog_components", dst="arch_list", label="list"),
        FlowEdge(src="arch_list", dst="arch_detail", label="detail"),
        FlowEdge(src="arch_detail", dst="arch_form", label="form"),
        FlowEdge(src="arch_form", dst="arch_dashboard", label="dashboard"),
        FlowEdge(src="arch_dashboard", dst="arch_wizard", label="wizard"),
        FlowEdge(src="arch_wizard", dst="arch_auth", label="auth"),
        FlowEdge(src="arch_auth", dst="arch_blank", label="blank"),
        FlowEdge(src="arch_blank", dst="catalog_components", label="done"),
    ]

    return Prototype(
        prototype_id="catalog-gallery-v1",
        title="Catalog v1 & Archetypes Gallery",
        skin="wireframe",
        actors=["reviewer"],
        start_screen="catalog_components",
        screens=screens,
        flows=flows,
        datasets=datasets,
    )


def render_gallery(
    *,
    skin: SkinName = "wireframe",
    lang: str = "en",
    vendor_dir: Path = VENDOR_DAISYUI_DIR,
) -> tuple[str, dict[str, Any]]:
    """Render the visual regression gallery covering all Catalog v1 elements and all 7 archetypes."""
    proto = build_gallery_prototype()
    return render_prototype(proto, skin=skin, lang=lang, include_overview=True, vendor_dir=vendor_dir)
