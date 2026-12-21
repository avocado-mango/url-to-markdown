import { withPage } from "../../skills/url-to-markdown/scripts/browser.mjs";
const [htmlPath, outPng, wStr, hStr] = process.argv.slice(2);
const width = Number(wStr) || 640;
const height = Number(hStr) || 640;
await withPage("--local", htmlPath, async page => {
  await page.setViewportSize({ width, height });
  await page.waitForTimeout(150);
  await page.screenshot({ path: outPng, caret: "hide" });
});
