import fs from "node:fs";
import path from "node:path";
import { execSync } from "node:child_process";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);

function resolvePuppeteer() {
  let npmRoot = "";
  try {
    npmRoot = execSync("npm root -g", { encoding: "utf-8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {
    return null;
  }
  const candidates = [
    path.join(npmRoot, "@mermaid-js", "mermaid-cli", "node_modules", "puppeteer"),
    path.join(npmRoot, "puppeteer"),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return require(candidate);
    }
  }
  return null;
}

async function runSingleFile(browser, args) {
  const htmlPath = path.resolve(args.htmlPath);
  const fileUrl = pathToFileURL(htmlPath).href;
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });

  const externalReqs = [];
  const consoleErrors = [];
  const pageErrors = [];
  await page.setRequestInterception(true);
  page.on("request", (req) => {
    const u = req.url();
    if (/^https?:\/\//i.test(u)) {
      externalReqs.push(u);
      req.abort();
    } else {
      req.continue();
    }
  });
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(String(err)));

  await page.goto(fileUrl, { waitUntil: "load" });

  // Verify every goto target resolves to a rendered screen section
  const navAudit = await page.evaluate(() => {
    const missing = [];
    document.querySelectorAll('[data-action="goto"]').forEach((el) => {
      const tgt = el.getAttribute("data-target") || "";
      if (!tgt || !document.getElementById("scr-" + tgt)) {
        missing.push(tgt);
      }
    });
    const screens = Array.from(document.querySelectorAll(".proto-screen")).map((s) => s.id.replace(/^scr-/, ""));
    return { missingGotoTargets: missing, screenIds: screens };
  });

  // Visit every screen and every declared state; optionally capture screenshots
  const shotsDir = args.screenshotsDir ? path.resolve(args.screenshotsDir) : null;
  if (shotsDir) fs.mkdirSync(shotsDir, { recursive: true });

  const visited = [];
  const geometryIssues = [];
  for (const sid of navAudit.screenIds) {
    const states = await page.evaluate((screenId) => {
      window.__protoApi.activateScreen(screenId);
      const sec = document.getElementById("scr-" + screenId);
      return Array.from(sec.querySelectorAll(".proto-state")).map((box) => box.dataset.stateName || "default");
    }, sid);

    for (const st of states) {
      await page.evaluate(
        (screenId, stateName) => {
          window.__protoApi.activateScreen(screenId);
          window.__protoApi.setState(screenId, stateName);
        },
        sid,
        st,
      );
      visited.push({ screen: sid, state: st });
      if (sid !== "_overview" && st === "default") {
        const issues = await page.evaluate((screenId) => {
          const found = [];
          const activeBox = document.querySelector(`#scr-${screenId} .proto-state.active`);
          if (!activeBox) return found;

          if (document.documentElement.scrollWidth > document.documentElement.clientWidth + 2) {
            found.push({
              screen: screenId,
              kind: "horizontal_overflow",
              detail: `document scrollWidth=${document.documentElement.scrollWidth} > clientWidth=${document.documentElement.clientWidth}`,
            });
          }

          activeBox.querySelectorAll(".stats, .stat, [data-proto-el]").forEach((el) => {
            if (el.tagName && el.tagName.toLowerCase() === "svg") return;
            const style = getComputedStyle(el);
            const isStatsBar = el.classList.contains("stats");
            if (!isStatsBar && (style.overflowX === "auto" || style.overflowX === "scroll")) return;
            if (el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 2) {
              const label = el.getAttribute("data-proto-el") || el.className || el.tagName;
              found.push({
                screen: screenId,
                kind: "container_horizontal_overflow",
                detail: `${label} scrollWidth=${el.scrollWidth} > clientWidth=${el.clientWidth}`,
              });
            }
          });

          const walker = document.createTreeWalker(activeBox, NodeFilter.SHOW_TEXT, null);
          let node;
          while ((node = walker.nextNode())) {
            const parent = node.parentElement;
            if (!parent) continue;
            const tag = parent.tagName.toUpperCase();
            if (["SVG", "SCRIPT", "STYLE", "OPTION", "TEXTAREA"].includes(tag)) continue;
            if (parent.closest("svg, [hidden], .modal")) continue;
            if (parent.offsetWidth === 0 || parent.offsetHeight === 0) continue;

            const container = parent.closest(".stat, [data-proto-el]") || parent;
            let containerScrollable = false;
            for (let cur = parent; cur && cur !== activeBox.parentElement; cur = cur.parentElement) {
              if (!cur.classList.contains("stats")) {
                const curStyle = getComputedStyle(cur);
                if (curStyle.overflowX === "auto" || curStyle.overflowX === "scroll") {
                  containerScrollable = true;
                  break;
                }
              }
              if (cur === container) break;
            }
            const cRect = container.getBoundingClientRect();

            const rawText = node.textContent || "";
            const tokenRe = /[^\s\/\-|]+/g;
            let m;
            while ((m = tokenRe.exec(rawText)) !== null) {
              const tok = m[0];
              if (tok.length < 3 || tok.length > 40) continue;
              const range = document.createRange();
              range.setStart(node, m.index);
              range.setEnd(node, m.index + tok.length);
              const rects = Array.from(range.getClientRects()).filter((r) => r.width > 0.5 && r.height > 0.5);
              if (!rects.length) continue;

              const lines = [];
              for (const r of rects) {
                if (!lines.some((top) => Math.abs(top - r.top) <= 2)) lines.push(r.top);
              }
              if (lines.length > 1) {
                found.push({
                  screen: screenId,
                  kind: "word_split_across_lines",
                  detail: `word "${tok}" wrapped across ${lines.length} lines inside ${container.className || tag}`,
                });
              }
              const maxRight = Math.max(...rects.map((r) => r.right));
              if (!containerScrollable && cRect.width > 0 && maxRight > cRect.right + 2) {
                found.push({
                  screen: screenId,
                  kind: "word_wider_than_container",
                  detail: `word "${tok}" right=${Math.round(maxRight)} > container right=${Math.round(cRect.right)}`,
                });
              }
              if (found.length >= 12) break;
            }
            if (found.length >= 12) break;
          }
          return found;
        }, sid);
        for (const iss of issues) {
          if (geometryIssues.length < 20) geometryIssues.push(iss);
        }
      }
      if (shotsDir && args.captureAllStates) {
        const prefix = args.screenshotPrefix ? `${args.screenshotPrefix}__` : "";
        await page.screenshot({ path: path.join(shotsDir, `${prefix}${sid}__${st}.png`), fullPage: true });
      }
    }
  }

  // Return to start_screen (default state) for interactive checks
  const startId = await page.evaluate(() => {
    const meta = JSON.parse(document.getElementById("proto-meta").textContent || "{}");
    window.__protoApi.activateScreen(meta.start_screen);
    window.__protoApi.setState(meta.start_screen, "default");
    return meta.start_screen;
  });

  // Check sticky overlay bar does not overlap main content at bottom of start screen
  const overlayCheck = await page.evaluate(() => {
    const bar = document.getElementById("proto-overlay-bar");
    const pos = bar ? getComputedStyle(bar).position : "";
    return { overlayPosition: pos };
  });

  // Interactive check: Comment mode -> save -> localStorage reload persistence -> export JSON -> Copy fallback
  const interactive = await page.evaluate((startSid) => {
    document.getElementById("btn-comment-toggle").click();
    const firstEl = document.querySelector(`#scr-${startSid} [data-proto-el]`);
    if (firstEl) firstEl.click();
    const dialogOpened = Boolean(document.getElementById("proto-fb-dialog")?.hasAttribute("open"));
    document.getElementById("fb-kind").value = "change";
    document.getElementById("fb-text").value = "QA Chromium feedback probe";
    document.querySelector('#fb-form button[type="submit"]').click();
    document.getElementById("btn-comment-toggle").click(); // comment mode off
    document.getElementById("btn-export-json").click();
    const storedCount = window.__protoApi.loadFeedback().length;
    const copyVal = JSON.parse(document.getElementById("fb-copy-area").value || "{}");
    const copyBtn = document.getElementById("btn-copy-fb");
    if (copyBtn) copyBtn.click();
    return {
      dialogOpened,
      storedCount,
      exportedCount: (copyVal.items || []).length,
      blobUrl: window.__lastExportUrl || "",
    };
  }, startId);

  await page.reload({ waitUntil: "load" });
  interactive.countAfterReload = await page.evaluate(() => window.__protoApi.loadFeedback().length);

  // Clear QA test feedback item so screenshot captures clean state (fb-count = 0)
  await page.evaluate(() => {
    try {
      const meta = JSON.parse(document.getElementById("proto-meta").textContent || "{}");
      localStorage.removeItem("proto_feedback_" + (meta.ir_sha256 || "unknown"));
    } catch {}
  });
  await page.reload({ waitUntil: "load" });

  let galleryStable = null;
  if (args.checkGalleryStability && shotsDir) {
    const g1 = path.join(shotsDir, args.galleryShot1 || "gallery_stability_1.png");
    const g2 = path.join(shotsDir, args.galleryShot2 || "gallery_stability_2.png");
    await page.screenshot({ path: g1, fullPage: true });
    await page.reload({ waitUntil: "load" });
    await page.screenshot({ path: g2, fullPage: true });
    galleryStable = Buffer.compare(fs.readFileSync(g1), fs.readFileSync(g2)) === 0;
  }

  // Named screenshots requested explicitly by caller (screenId -> filename)
  if (shotsDir && args.namedScreenshots) {
    for (const entry of args.namedScreenshots) {
      await page.evaluate(
        (sid, st) => {
          window.__protoApi.activateScreen(sid);
          window.__protoApi.setState(sid, st || "default");
        },
        entry.screen,
        entry.state || "default",
      );
      await page.screenshot({ path: path.join(shotsDir, entry.filename), fullPage: true });
    }
  }

  await page.close();
  return {
    externalReqs,
    consoleErrors,
    pageErrors,
    missingGotoTargets: navAudit.missingGotoTargets,
    visitedCount: visited.length,
    visited,
    geometryIssues,
    overlayCheck,
    interactive,
    galleryStable,
  };
}

async function runServerCheck(browser, serverUrl) {
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  const cspViolations = [];
  const consoleErrors = [];
  const pageErrors = [];
  const externalReqs = [];
  let mainHeaders = {};

  await page.setRequestInterception(true);
  page.on("request", (req) => {
    const u = req.url();
    if (/^https?:\/\//i.test(u) && !u.startsWith("http://127.0.0.1:") && !u.startsWith("http://localhost:")) {
      externalReqs.push(u);
      req.abort();
    } else {
      req.continue();
    }
  });
  page.on("response", (resp) => {
    if (resp.url() === serverUrl) mainHeaders = resp.headers();
  });
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(String(err)));
  await page.exposeFunction("__reportCsp", (dir) => cspViolations.push(dir));
  await page.evaluateOnNewDocument(() => {
    document.addEventListener("securitypolicyviolation", (e) => {
      window.__reportCsp(e.violatedDirective);
    });
  });

  await page.goto(serverUrl, { waitUntil: "load" });
  const serverProbe = await page.evaluate(() => {
    const overview = document.getElementById("scr-_overview");
    if (overview) window.__protoApi.activateScreen("_overview");
    const flowSvg = overview ? overview.querySelector("svg") : null;
    const flowTexts = flowSvg ? flowSvg.querySelectorAll("text").length : 0;
    const dlgBtn = document.querySelector('[data-action="open_modal"]');
    if (dlgBtn) dlgBtn.click();
    const openedModal = Boolean(document.querySelector("dialog[open]"));
    return { flowSvgPresent: Boolean(flowSvg), flowTexts, openedModal };
  });
  await page.close();
  return {
    cspHeader: mainHeaders["content-security-policy"] || "",
    externalReqs,
    consoleErrors,
    pageErrors,
    cspViolations,
    serverProbe,
  };
}

async function main() {
  const args = JSON.parse(process.argv[2]);
  const puppeteer = resolvePuppeteer();
  if (!puppeteer) {
    console.log(JSON.stringify({ skipped: true, reason: "puppeteer package not found via npm root -g" }));
    return;
  }

  let browser;
  try {
    browser = await puppeteer.launch({ headless: "shell", args: ["--no-sandbox"] });
  } catch (err) {
    console.log(JSON.stringify({ skipped: true, reason: `chromium launch failed: ${String(err)}` }));
    return;
  }

  try {
    const chromeVersion = await browser.version();
    if (args.serverUrl) {
      const serverRun = await runServerCheck(browser, args.serverUrl);
      console.log(JSON.stringify({ skipped: false, chromeVersion, serverRun }));
      return;
    }
    const fileRun = await runSingleFile(browser, args);
    console.log(JSON.stringify({ skipped: false, chromeVersion, ...fileRun }));
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
