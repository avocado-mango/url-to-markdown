import { readFile, writeFile } from "node:fs/promises";
import { dependency } from "./runtime.mjs";
import { join } from "node:path";

const { PNG } = dependency("pngjs");
const { default: pixelmatch } = dependency("pixelmatch");
const [source, prototype] = process.argv.slice(2);
if (!source || !prototype) {
  throw new Error("Usage: node compare.mjs <source-capture-directory> <prototype-capture-directory>");
}

async function readViews(folder) {
  return JSON.parse(await readFile(join(folder, "measurements.json"), "utf8"));
}

function differences(expected, actual) {
  if (!expected || !actual) return ["missing component mapping"];
  const changes = [];
  for (const key of ["parent", "visibility", "order"]) {
    if (expected[key] !== actual[key]) changes.push(`${key} ${expected[key] ?? "—"} → ${actual[key] ?? "—"}`);
  }
  if (expected.box && actual.box) {
    for (const [index, key] of ["x", "y", "width", "height"].entries()) {
      if (Math.abs(expected.box[index] - actual.box[index]) > 2) {
        changes.push(`${key} ${expected.box[index]} → ${actual.box[index]}`);
      }
    }
  } else if (expected.box || actual.box) {
    changes.push("box presence changed");
  }
  if (expected.css && actual.css) {
    const before = parseFloat(expected.css.fontSize);
    const after = parseFloat(actual.css.fontSize);
    if (Math.abs(before - after) > 1) changes.push(`font size ${before} → ${after}`);
  }
  return changes;
}

async function compareImages({ width, height }) {
  const [before, after] = await Promise.all([source, prototype].map(async folder =>
    PNG.sync.read(await readFile(join(folder, `${width}.png`)))
  ));
  if ([before, after].some(image => image.width !== width || image.height !== height)) {
    throw new Error(`Unexpected screenshot dimensions for ${width} × ${height}`);
  }
  const diff = new PNG({ width, height });
  const pixels = pixelmatch(before.data, after.data, diff.data, width, height, { threshold: 0.1 });
  await writeFile(join(prototype, `diff-${width}.png`), PNG.sync.write(diff));
  return { pixels, percent: (100 * pixels / (width * height)).toFixed(2) };
}

const [original, rebuilt] = await Promise.all([readViews(source), readViews(prototype)]);
for (const view of original) {
  const match = rebuilt.find(other => other.width === view.width && other.height === view.height);
  if (!match) throw new Error(`Missing prototype viewport ${view.width} × ${view.height}`);
  const names = new Set([...Object.keys(view.rows), ...Object.keys(match.rows)]);
  const failures = [];
  const styleChanges = [];
  for (const name of names) {
    const before = view.rows[name];
    const after = match.rows[name];
    const changes = differences(before, after);
    if (changes.length) failures.push(`  ${name}: ${changes.join(", ")}`);
    if (before?.visibility === "visible" && after?.visibility === "visible") {
      const keys = Object.keys(before.css).filter(key =>
        !["width", "height", "fontSize"].includes(key) && before.css[key] !== after.css[key]
      );
      if (keys.length) styleChanges.push(`  ${name}: ${keys.join(", ")}`);
    }
  }
  const { percent, pixels } = await compareImages(view);
  console.log(`${view.width}px: ${failures.length}/${names.size} components outside tolerance, ${percent}% viewport pixel difference (${pixels} pixels)`);
  if (styleChanges.length) console.log("Review computed styles\n" + styleChanges.join("\n"));
  if (failures.length) {
    console.log(failures.join("\n"));
    process.exitCode = 1;
  }
}
