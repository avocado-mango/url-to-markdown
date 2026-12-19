import { createHash } from "node:crypto";
import { readFileSync, existsSync } from "node:fs";
import { createRequire } from "node:module";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

export const root = resolve(import.meta.dirname, "..");
const lock = readFileSync(join(root, "package-lock.json"));
const key = createHash("sha256").update(lock).digest("hex").slice(0, 16);
const cache = process.env.URL_TO_MARKDOWN_CACHE || join(homedir(), ".cache", "url-to-markdown");
export const runtime = resolve(cache, key);
export const browserPath = join(runtime, "browsers");

export function dependency(name) {
  const path = join(runtime, "node_modules", name);
  if (!existsSync(path)) throw new Error("Run the skill's scripts/setup.mjs with Node 24 first.");
  return createRequire(import.meta.url)(path);
}
