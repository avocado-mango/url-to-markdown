import { pathToFileURL } from "node:url";
import { browserPath, dependency } from "./runtime.mjs";
import { fetchResource, publicURL } from "./network.mjs";

process.env.PLAYWRIGHT_BROWSERS_PATH = browserPath;
const { chromium } = dependency("playwright");
export const widths = [1440, 768, 390];
export const height = 900;

export async function resize(page, width) {
  await page.setViewportSize({ width, height });
  await page.evaluate(async () => {
    window.scrollTo({ top: 0, left: 0, behavior: "instant" });
    await new Promise(requestAnimationFrame);
    await document.fonts.ready;
    const finite = document.getAnimations().filter(animation =>
      animation.playState === "running" && Number.isFinite(animation.effect?.getComputedTiming().endTime)
    );
    await Promise.race([
      Promise.allSettled(finite.map(animation => animation.finished)),
      new Promise(resolve => setTimeout(resolve, 2000)),
    ]);
    await new Promise(requestAnimationFrame);
  });
}

export async function withPage(mode, target, inspect, init) {
  if (!["--url", "--local"].includes(mode)) throw new Error("Choose --url or --local explicitly.");
  const local = mode === "--local";
  const url = local ? pathToFileURL(target) : publicURL(target);
  // A closed proxy is a backstop for requests that miss the context route.
  const browser = await chromium.launch({
    proxy: { server: "http://127.0.0.1:1", bypass: "<-loopback>" },
    args: ["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
  });
  try {
    const context = await browser.newContext({
      viewport: { width: widths[0], height }, offline: local,
      serviceWorkers: "block", acceptDownloads: false,
    });
    const issues = new Set();
    await context.routeWebSocket("**/*", socket => {
      issues.add("WebSocket blocked");
      return socket.close();
    });
    await context.route("**/*", async route => {
      const request = route.request();
      if (local && request.url() === url.href && request.isNavigationRequest()) return route.continue();
      if (!local) {
        try {
          const resource = await fetchResource(request);
          return await route.fulfill(resource);
        } catch {
          issues.add("Blocked or failed " + request.resourceType());
        }
      } else {
        issues.add("External or sibling resource requested");
      }
      await route.abort().catch(() => {});
    });
    const page = await context.newPage();
    page.on("pageerror", () => issues.add("Page script error"));
    page.on("console", message => {
      if (message.type() === "error") issues.add("Console error");
    });
    page.on("requestfailed", () => issues.add("Failed request"));
    if (init) await page.addInitScript(init);
    const response = await page.goto(url.href, { timeout: 30000 }).catch(() => {
      throw new Error("Navigation failed. Check public access, network policy or the local file path.");
    });
    if (response && !response.ok()) throw new Error(`Page returned HTTP ${response.status()}`);
    await inspect(page, issues);
    if (issues.size) {
      const summary = [...issues].join(", ");
      if (local) throw new Error(summary);
      console.error("Source limitations:", summary);
    }
  } finally {
    await browser.close();
  }
}
