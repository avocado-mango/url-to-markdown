/**
 * Capture frozen ground-truth snapshots (raw HTML, measurements.json, layout.md,
 * viewport PNGs, and visible text summary) for 7 real public webpages + the
 * existing milestone control fixture.
 *
 * Usage: node research/scripts/capture_corpus.mjs
 */
import { mkdir, writeFile } from "node:fs/promises";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { join, resolve } from "node:path";
import { withPage, resize } from "../../skills/url-to-markdown/scripts/browser.mjs";

const run = promisify(execFile);
const ROOT = resolve(import.meta.dirname, "../..");
const LAYOUT_SCRIPT = join(ROOT, "skills/url-to-markdown/scripts/layout.mjs");
const CORPUS_DIR = join(ROOT, "research/corpus");

const PAGES = [
  { id: "example-com", mode: "--url", target: "https://example.com/", category: "Minimal", maxComponents: 12 },
  { id: "sqlite-org", mode: "--url", target: "https://sqlite.org/", category: "Technical Home", maxComponents: 28 },
  { id: "python-docs", mode: "--url", target: "https://docs.python.org/3/", category: "Documentation", maxComponents: 28 },
  { id: "go-dev", mode: "--url", target: "https://go.dev/", category: "Developer Landing", maxComponents: 32 },
  { id: "nodejs-org", mode: "--url", target: "https://nodejs.org/en", category: "Multi-Section Landing", maxComponents: 34 },
  { id: "hacker-news", mode: "--url", target: "https://news.ycombinator.com/", category: "Dense News List", maxComponents: 36 },
  { id: "wikipedia-org", mode: "--url", target: "https://www.wikipedia.org/", category: "Multilingual Portal", maxComponents: 32 },
  {
    id: "milestone-control",
    mode: "--local",
    target: join(ROOT, "tests/fixtures/milestone/index.html"),
    category: "Control Fixture",
    existingComponents: join(ROOT, "tests/fixtures/milestone/components.json"),
  },
];

/**
 * Extract a clean, unique, deterministic CSS selector map covering semantic
 * landmarks, headings, navigation, primary containers, controls, and footer
 * visible at 1440px (up to maxComponents).
 */
function discoverComponents(maxComponents) {
  function cssPath(el) {
    if (el.id && /^[A-Za-z_][A-Za-z0-9_-]*$/.test(el.id)) {
      const idSel = `#${el.id}`;
      if (document.querySelectorAll(idSel).length === 1) return idSel;
    }
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur !== document.documentElement) {
      const tag = cur.tagName.toLowerCase();
      if (cur.id && /^[A-Za-z_][A-Za-z0-9_-]*$/.test(cur.id)) {
        const idSel = `#${cur.id}`;
        if (document.querySelectorAll(idSel).length === 1) {
          parts.unshift(idSel);
          break;
        }
      }
      const parent = cur.parentElement;
      if (!parent) {
        parts.unshift(tag);
        break;
      }
      const sameTag = Array.from(parent.children).filter(c => c.tagName === cur.tagName);
      if (sameTag.length === 1) {
        parts.unshift(tag);
      } else {
        const idx = sameTag.indexOf(cur) + 1;
        parts.unshift(`${tag}:nth-of-type(${idx})`);
      }
      cur = parent;
    }
    return parts.join(" > ");
  }

  const candidateSelectors = [
    "header", "nav", "main", "section", "article", "aside", "footer",
    "h1", "h2", "h3", "form", "input[type='search']", "input[type='text']",
    "button", "table", "tr.athing", "p", "ul", "dl", "figure", "div[id]",
  ];

  const seenEls = new Set();
  const picked = [];
  const usedNames = new Map();

  function makeName(el) {
    const tag = el.tagName.toLowerCase();
    const raw = (el.id || el.getAttribute("aria-label") || tag)
      .replace(/[^A-Za-z0-9]+/g, " ")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
      .join("");
    const base = raw || tag.toUpperCase();
    const count = (usedNames.get(base) || 0) + 1;
    usedNames.set(base, count);
    return count === 1 ? base : `${base}${count}`;
  }

  for (const sel of candidateSelectors) {
    for (const el of document.querySelectorAll(sel)) {
      if (picked.length >= maxComponents) break;
      if (seenEls.has(el)) continue;
      if (el === document.body || el === document.documentElement) continue;
      const rect = el.getBoundingClientRect();
      if (rect.width < 12 || rect.height < 12) continue;
      if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      // Avoid picking giant full-page wrappers repeatedly if already covered
      const path = cssPath(el);
      try {
        const matches = document.querySelectorAll(path);
        if (matches.length !== 1 || matches[0] !== el) continue;
      } catch {
        continue;
      }
      seenEls.add(el);
      picked.push([makeName(el), path]);
    }
    if (picked.length >= maxComponents) break;
  }

  // Extract visible text outline for downstream brief/prompt creation
  const textOutline = picked.map(([name, path]) => {
    const el = document.querySelector(path);
    const txt = (el?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 140);
    return { name, tag: el?.tagName.toLowerCase(), text: txt };
  });

  return {
    title: document.title,
    html: document.documentElement.outerHTML,
    components: Object.fromEntries(picked),
    textOutline,
  };
}

await mkdir(CORPUS_DIR, { recursive: true });
const manifest = [];

for (const pageSpec of PAGES) {
  const pageDir = join(CORPUS_DIR, pageSpec.id);
  const sourceDir = join(pageDir, "source");
  await mkdir(sourceDir, { recursive: true });

  console.log(`\n=== Capturing ${pageSpec.id} (${pageSpec.target}) ===`);
  let compPath = pageSpec.existingComponents;

  let meta;
  await withPage(pageSpec.mode, pageSpec.target, async page => {
    await resize(page, 1440);
    if (pageSpec.existingComponents) {
      meta = {
        title: await page.title(),
        html: await page.evaluate(() => document.documentElement.outerHTML),
      };
    } else {
      meta = await page.evaluate(discoverComponents, pageSpec.maxComponents);
    }
  });

  await writeFile(join(pageDir, "raw.html"), meta.html, "utf8");
  if (!compPath) {
    compPath = join(pageDir, "components.json");
    await writeFile(compPath, JSON.stringify(meta.components, null, 2) + "\n", "utf8");
    await writeFile(join(pageDir, "text-outline.json"), JSON.stringify(meta.textOutline, null, 2) + "\n", "utf8");
  }

  // Run the official url-to-markdown layout.mjs script
  const { stdout } = await run("node", [LAYOUT_SCRIPT, pageSpec.mode, pageSpec.target, compPath, sourceDir], {
    maxBuffer: 20 * 1024 * 1024,
  });
  await writeFile(join(sourceDir, "layout.md"), stdout, "utf8");

  const compCount = pageSpec.existingComponents
    ? Object.keys(JSON.parse(await (await import("node:fs/promises")).readFile(compPath, "utf8"))).length
    : Object.keys(meta.components).length;

  const entry = {
    id: pageSpec.id,
    target: pageSpec.target,
    mode: pageSpec.mode,
    category: pageSpec.category,
    title: meta.title,
    capturedAt: new Date().toISOString(),
    componentsCount: compCount,
    rawHtmlBytes: Buffer.byteLength(meta.html, "utf8"),
    componentsFile: compPath,
    sourceDir,
  };
  manifest.push(entry);
  console.log(`Captured ${pageSpec.id}: ${compCount} components, ${entry.rawHtmlBytes} raw HTML bytes`);
}

await writeFile(join(CORPUS_DIR, "manifest.json"), JSON.stringify(manifest, null, 2) + "\n", "utf8");
console.log(`\nSaved manifest with ${manifest.length} pages to ${join(CORPUS_DIR, "manifest.json")}`);
