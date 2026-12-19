import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, renameSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { browserPath, root, runtime } from "./runtime.mjs";

if (parseInt(process.versions.node) < 24) throw new Error("Node.js 24 or later is required.");
if (!existsSync(runtime)) {
  const parent = dirname(runtime);
  mkdirSync(parent, { recursive: true, mode: 0o700 });
  const stage = mkdtempSync(join(parent, "install-"));
  try {
    for (const file of ["package.json", "package-lock.json"]) {
      copyFileSync(join(root, file), join(stage, file));
    }
    execFileSync("npm", ["ci", "--ignore-scripts", "--no-audit", "--no-fund"], {
      cwd: stage, stdio: "inherit",
    });
    if (!existsSync(runtime)) renameSync(stage, runtime);
  } finally {
    rmSync(stage, { recursive: true, force: true });
  }
}
execFileSync(process.execPath, [join(runtime, "node_modules/playwright/cli.js"), "install", "--only-shell", "chromium"], {
  cwd: runtime, stdio: "inherit", env: { ...process.env, PLAYWRIGHT_BROWSERS_PATH: browserPath },
});
console.log("Runtime ready at", runtime);
