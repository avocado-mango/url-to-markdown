import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { withPage, resize, widths, height } from "./browser.mjs";

const [mode, target, componentFile, output] = process.argv.slice(2);
if (!target || !componentFile || !output) {
  throw new Error("Usage: node layout.mjs --url|--local <target> <components.json> <scratch-dir>");
}
const components = Object.entries(JSON.parse(await readFile(componentFile, "utf8")));
if (!components.length) throw new Error("Provide at least one component selector.");
await mkdir(output, { recursive: true });

const properties = [
  "display", "boxSizing", "width", "height", "minWidth", "maxWidth", "minHeight", "maxHeight",
  "aspectRatio", "margin", "padding", "gap", "flexFlow", "flex", "order", "alignItems", "alignSelf",
  "justifyContent", "justifyItems", "gridTemplateColumns", "gridTemplateRows", "gridColumn", "gridRow",
  "position", "inset", "zIndex", "overflow", "transform", "objectFit", "objectPosition",
  "backgroundColor", "backgroundImage", "backgroundSize", "backgroundPosition", "opacity",
  "borderTop", "borderRight", "borderBottom", "borderLeft", "borderRadius", "boxShadow", "outline",
  "color", "fontFamily", "fontSize", "fontWeight", "fontStyle", "lineHeight", "letterSpacing",
  "textAlign", "textTransform", "whiteSpace", "transition", "animation",
];

// Runs inside the page. Only capture styles and boxes, never form values or asset URLs.
function measure({ components, properties }) {
  const names = new Map();
  const nodes = components.map(([name, selector]) => {
    const matches = document.querySelectorAll(selector);
    if (matches.length > 1) throw new Error(`Ambiguous selector for ${name}: ${selector}`);
    const element = matches[0];
    if (element) {
      if (names.has(element)) throw new Error(`${name} also matches ${names.get(element)}`);
      names.set(element, name);
    }
    return element;
  });

  const siblings = new Map();
  const rows = nodes.map(element => {
    if (!element) return { visibility: "absent" };
    let parent = element.parentElement;
    while (parent && !names.has(parent)) parent = parent.parentElement;
    const row = { parent: names.get(parent) ?? "document", visibility: "hidden" };
    const style = getComputedStyle(element);
    row.css = Object.fromEntries(properties.map(key => [key, style[key]]));
    if (row.css.backgroundImage.includes("url(")) row.css.backgroundImage = "image";
    const rect = element.getBoundingClientRect();
    if (element.getClientRects().length) {
      row.box = [rect.left + scrollX, rect.top + scrollY, rect.width, rect.height];
    }
    if (rect.width && rect.height && element.checkVisibility({ opacityProperty: true, visibilityProperty: true })) {
      row.visibility = "visible";
      if (!siblings.has(parent)) siblings.set(parent, []);
      siblings.get(parent).push(row);
    }
    return row;
  });

  // Buttons on one line can have different heights. Compare their top,
  // center and bottom against the first box to avoid chaining adjacent rows.
  function sameLine(first, next) {
    const topDelta = next[1] - first[1];
    const heightDelta = next[3] - first[3];
    return topDelta <= 1 || Math.abs(topDelta + heightDelta / 2) <= 1 ||
      Math.abs(topDelta + heightDelta) <= 1;
  }

  for (const group of siblings.values()) {
    group.sort((a, b) => a.box[1] - b.box[1]);
    let start = 0;
    while (start < group.length) {
      let end = start + 1;
      while (end < group.length && sameLine(group[start].box, group[end].box)) end++;
      const line = group.slice(start, end).sort((a, b) => a.box[0] - b.box[0]);
      line.forEach((row, index) => { row.order = start + index + 1; });
      start = end;
    }
  }
  return Object.fromEntries(components.map(([name], index) => [name, rows[index]]));
}

const views = [];
await withPage(mode, target, async page => {
  for (const width of widths) {
    await resize(page, width);
    const rows = await page.evaluate(measure, { components, properties });
    views.push({ width, height, rows });
    await page.screenshot({ path: join(output, `${width}.png`), caret: "hide" });
  }
});

function compact(values) {
  return values.every(value => value === values[0]) ? values[0] : values.join("/");
}

function formatBox(row) {
  if (row.visibility === "absent") return "A";
  const prefix = row.visibility === "hidden" ? "H" : "";
  return prefix + (row.box ? row.box.map(Math.round).join(",") : "");
}

const lines = [
  "### Component layout",
  "",
  "Document x,y,w,h in rounded CSS px. Parent and visible sibling order use desktop/tablet/mobile when different. H hidden, A absent, — unavailable, = previous box.",
  "",
  `|Component|Parent|Order|${widths.join("|")}|`,
  "|---|---|---|---|---|---|",
];
const escapeCell = text => String(text).replace(/\|/g, "\\|").replace(/[\r\n]+/g, " ");
for (const [name] of components) {
  const rows = views.map(view => view.rows[name]);
  if (rows.every(row => row.visibility === "absent")) {
    throw new Error(`No match at any width for ${name}. Check its selector and page state.`);
  }
  const boxes = rows.map(formatBox);
  const cells = [
    name,
    compact(rows.map(row => row.parent ?? "—")),
    compact(rows.map(row => row.order ?? "—")),
    ...boxes.map((box, index) => box.length > 1 && box === boxes[index - 1] ? "=" : box),
  ];
  lines.push("|" + cells.map(escapeCell).join("|") + "|");
}
await writeFile(join(output, "measurements.json"), JSON.stringify(views, null, 2));
console.log(lines.join("\n"));
