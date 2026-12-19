import { lstat, readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";

const [draft, map, output] = process.argv.slice(2);
if (!output) throw new Error("Usage: node embed.mjs <draft.html> <images.json> <new-index.html>");
const html = await readFile(draft, "utf8");
const files = JSON.parse(await readFile(map, "utf8"));
const token = /\{\{image:([^{}]*)\}\}/g;
const names = new Set([...html.matchAll(token)].map(match => match[1]));
if (!names.size || !files || typeof files !== "object" || Array.isArray(files) ||
    Object.keys(files).some(name => !names.has(name))) {
  throw new Error("Match the image map to the draft placeholders.");
}

// Accept only reviewed raster files beside the map. Page text never selects a path.
function mime(bytes) {
  if (bytes.subarray(0, 8).equals(Buffer.from("89504e470d0a1a0a", "hex"))) return "image/png";
  if (bytes.subarray(0, 3).equals(Buffer.from("ffd8ff", "hex"))) return "image/jpeg";
  if (/^GIF8[79]a$/.test(bytes.toString("latin1", 0, 6))) return "image/gif";
  if (bytes.toString("latin1", 0, 4) === "RIFF" && bytes.toString("latin1", 8, 12) === "WEBP") return "image/webp";
  throw new Error("Expected a PNG, JPEG, WebP or GIF file.");
}

const images = new Map();
for (const name of names) {
  if (!/^[\w-]+$/.test(name) || !Object.hasOwn(files, name)) throw new Error("Missing or invalid image key.");
  const file = files[name];
  if (typeof file !== "string" || !/^[\w-][\w. -]*\.(png|jpe?g|webp|gif)$/i.test(file)) {
    throw new Error("Use a local raster filename without directories.");
  }
  const path = join(dirname(map), file);
  if (!(await lstat(path)).isFile()) throw new Error("Expected a regular image file.");
  const bytes = await readFile(path);
  images.set(name, `data:${mime(bytes)};base64,${bytes.toString("base64")}`);
}
await writeFile(output, html.replace(token, (_, name) => images.get(name)), { flag: "wx", mode: 0o600 });
