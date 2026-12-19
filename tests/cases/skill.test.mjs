import { test, after } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdtempSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const root = resolve(import.meta.dirname, "../..");
const skill = process.env.TEST_SKILL_DIR || join(root, "skills/url-to-markdown");
const scripts = join(skill, "scripts");
const scratch = mkdtempSync(join(tmpdir(), "skill-test-"));
const { withPage, resize } = await import(pathToFileURL(join(scripts, "browser.mjs")));
const { resolvePublic, publicURL } = await import(pathToFileURL(join(scripts, "network.mjs")));
const text = path => readFileSync(path, "utf8");
const fixture = name => join(root, "tests/fixtures", name, "index.html");
const example = join(root, "examples/milestone/index.html");
after(() => rmSync(scratch, { recursive: true, force: true }));

function run(name, args, status = 0) {
  const result = spawnSync(process.execPath, [join(scripts, name + ".mjs"), ...args], {
    encoding: "utf8", cwd: scratch, timeout: 60000,
  });
  const log = result.stdout + result.stderr;
  assert.equal(result.status, status, log);
  return log;
}

function layout(name, source, selectors) {
  const folder = join(scratch, name);
  const file = folder + ".json";
  writeFileSync(file, JSON.stringify(selectors));
  const table = run("layout", ["--local", source, file, folder]);
  const views = JSON.parse(text(join(folder, "measurements.json")));
  assert.deepEqual(views.map(view => view.width), [1440, 768, 390]);
  return { folder, table, rows: views.map(view => view.rows) };
}

test("metadata, template and collision-safe preparation from an unrelated directory", () => {
  const instructions = text(join(skill, "SKILL.md"));
  assert.match(instructions, /^---\nname: url-to-markdown\ndescription: .+\nlicense: MIT\n/);
  const target = join(scratch, "result");
  const first = JSON.parse(run("prepare", [target]));
  const second = JSON.parse(run("prepare", [target]));
  try {
    assert.equal(first.output, target);
    assert.equal(second.output, target + "-2");
    assert.deepEqual(readdirSync(first.output), ["page.md"]);
    assert.equal(text(join(first.output, "page.md")), text(join(skill, "assets/page.md")));
  } finally {
    for (const dir of [first.scratch, second.scratch]) rmSync(dir, { recursive: true, force: true });
  }
});

test("public mode rejects local paths, credentials, private and mixed DNS answers", async () => {
  for (const target of ["file:///tmp/example", "https://u:p@example.org", "http://example.org:8123"]) {
    assert.throws(() => publicURL(target));
  }
  for (const host of ["localhost", "127.1", "10.0.0.1", "169.254.169.254", "[::1]", "[::ffff:7f00:1]"]) {
    await assert.rejects(resolvePublic(publicURL("https://" + host)));
  }
  const publicAddress = { address: "93.184.216.34", family: 4 };
  const target = publicURL("https://example.org");
  await assert.rejects(resolvePublic(target, async () => [publicAddress, { address: "192.168.1.2" }]));
  assert.equal(await resolvePublic(target, async () => [publicAddress]), publicAddress);
});

test("responsive ordering, visibility, boxes, CSS and comparison diagnostics", () => {
  const map = { Main: "main", One: "button:first-child", Two: "button:nth-child(2)", Share: "#share",
    More: "#more", Spacer: "#spacer", Footer: "footer" };
  const original = fixture("responsive-grid");
  const baseline = layout("grid", original, map);
  const [desktop, tablet, phone] = baseline.rows;
  assert.equal(desktop.Share.order, 3);
  assert.equal(phone.Share.order, 2);
  assert.equal(phone.Share.parent, "Main");
  assert.equal(desktop.More.visibility, "hidden");
  assert.equal(tablet.More.visibility, "visible");
  assert.equal(desktop.Footer.visibility, "visible");
  assert.equal(phone.Footer.visibility, "absent");
  assert.equal(phone.Spacer.visibility, "hidden");
  assert.deepEqual(phone.Spacer.box.slice(2), [12, 4]);
  assert.match(desktop.Main.css.borderLeft, /4px dashed/);
  assert.match(baseline.table, /\|Share\|Main\|3\/3\/2\|/);
  const modified = join(scratch, "changed.html");
  writeFileSync(modified, text(original).replace("#579", "#f10"));
  const color = layout("border", modified, map);
  const styleDiff = run("compare", [baseline.folder, color.folder]);
  assert.match(styleDiff, /Main: borderLeft/);
  assert.match(styleDiff, /[1-9]\d*% viewport pixel difference/);
  writeFileSync(modified, text(original).replace("height:39px", "height:45px;font-size:21px"));
  const shifted = layout("regression", modified, map);
  const regression = run("compare", [baseline.folder, shifted.folder], 1);
  assert.match(regression, /height 39 → 45/);
  assert.match(regression, /font size/);
});

test("milestone matches the fixture and works offline down to 320px", async () => {
  const map = JSON.parse(text(join(root, "tests/fixtures/milestone/components.json")));
  const original = layout("milestone", fixture("milestone"), map);
  const rebuilt = layout("preview", example, map);
  const report = run("compare", [original.folder, rebuilt.folder]);
  assert.equal(report.match(/0\/18 components outside tolerance, 0\.00% viewport pixel difference \(0 pixels\)/g)?.length, 3);
  assert.match(run("capture", ["--local", example, join(scratch, "offline")]), /320px/);
  await withPage("--local", example, async page => {
    for (const width of [1440, 768, 390, 320]) {
      await resize(page, width);
      await page.locator("summary").press("Enter");
      assert.ok(await page.locator("details p").isVisible());
      await page.keyboard.press("Space");
      assert.ok(await page.locator("details p").isHidden());
    }
  });
});

test("guest dialog closes, focus returns, and the restricted state stays explicit", async () => {
  await withPage("--local", fixture("guest-dialog"), async page => {
    assert.ok(await page.locator("dialog").isVisible());
    await page.keyboard.press("Escape");
    assert.ok(await page.locator("dialog").isHidden());
    assert.equal(await page.evaluate(() => document.activeElement.id), "open");
    assert.match(await page.locator("main").innerText(), /unavailable to guests/);
    await page.locator("summary").click();
    assert.ok(await page.locator("details p").isVisible());
    await page.keyboard.press("Enter");
    assert.ok(await page.locator("details p").isHidden());
  });
});

test("capture identifies multilingual text, inline marks and disclosure controls without saving text", () => {
  const path = join(scratch, "languages.html");
  const output = join(scratch, "languages");
  writeFileSync(path, '<!doctype html><svg width="40" height="40"></svg><p lang="fr">Bonjour</p><details><summary>Plus</summary></details>');
  run("capture", ["--local", path, output]);
  const report = text(join(output, "390.json"));
  const { inventory } = JSON.parse(report);
  assert.deepEqual(inventory.map(entry => entry.tag), ["svg", "p", "details", "summary"]);
  assert.equal(inventory[1].lang, "fr");
  assert.doesNotMatch(report, /Bonjour/);
});

test("offline checks flag network attempts, console errors and overflow", () => {
  const path = join(scratch, "invalid.html");
  writeFileSync(path, '<div style="width:2000px;height:20px">Wide content</div><img src="https://example.org/test.png"><script>console.error("test")</script>');
  const log = run("capture", ["--local", path, join(scratch, "failed")], 1);
  assert.match(log, /External or sibling resource requested/);
  assert.match(log, /Console error/);
  assert.match(log, /Horizontal overflow/);
});

test("approved raster bytes render offline and unsafe or missing mappings fail without overwriting", async () => {
  const draft = join(scratch, "draft.html");
  const map = join(scratch, "images.json");
  const output = join(scratch, "embedded.html");
  const source = join(root, "docs/milestone.png");
  const bytes = readFileSync(source);
  writeFileSync(join(scratch, "sample.png"), bytes);
  writeFileSync(draft, `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:"><img alt="Ridge Journal" src="{{image:Cover}}">`);
  const args = [draft, map, output];
  for (const bad of [{}, { Cover: "../sample.png" }, { Cover: "https://example.org/image.png" }, { Cover: "file.svg" }]) {
    writeFileSync(map, JSON.stringify(bad));
    run("embed", args, 1);
  }
  writeFileSync(map, JSON.stringify({ Cover: "sample.png" }));
  run("embed", args);
  assert.match(run("embed", args, 1), /EEXIST/);
  assert.ok(text(output).includes("data:image/png;base64," + bytes.toString("base64")));
  await withPage("--local", output, async page => {
    assert.ok(await page.locator("img").evaluate(image => image.complete && image.naturalWidth > 0));
  });
});

test("sample carries the source credit through the Markdown and visible offline footer", async () => {
  const notice = "© 2026 Alex (@avocado-mango)";
  const brief = text(join(root, "examples/milestone/page.md"));
  assert.match(text(join(skill, "assets/page.md")), /## Copyright and sources/);
  assert.ok(brief.includes(notice));
  assert.ok(text(fixture("milestone")).includes(notice));
  await withPage("--local", example, async page => {
    assert.equal(await page.locator('meta[name="copyright"]').getAttribute("content"), notice);
    assert.ok(await page.locator("footer").isVisible());
    assert.ok((await page.locator("footer").innerText()).includes(notice));
  });
});
