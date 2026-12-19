import { copyFile, mkdir, mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { root } from "./runtime.mjs";

const [destination] = process.argv.slice(2);
if (!destination) throw new Error("Usage: node prepare.mjs <new-output-directory>");
const base = resolve(destination);
let output = base;
for (let suffix = 2; ; suffix++) {
  try {
    await mkdir(output, { mode: 0o700 });
    break;
  } catch (error) {
    if (error.code !== "EEXIST") throw error;
    output = base + "-" + suffix;
  }
}
const scratch = await mkdtemp(join(tmpdir(), "url-to-markdown-"));
await copyFile(join(root, "assets/page.md"), join(output, "page.md"));
console.log(JSON.stringify({ output, scratch }));
