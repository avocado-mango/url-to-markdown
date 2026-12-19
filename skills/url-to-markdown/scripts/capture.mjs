import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { withPage, resize, widths } from "./browser.mjs";

const [mode, target, output] = process.argv.slice(2);
if (!target || !output) throw new Error("Usage: node capture.mjs --url|--local <target> <scratch-dir>");
await mkdir(output, { recursive: true });

// Sample Web Animations from navigation onward, including scroll-triggered motion.
function observe() {
  const seen = new Set();
  window.readMotion = () => {
    const entries = [...seen].map(item => JSON.parse(item));
    seen.clear();
    return entries;
  };
  setInterval(() => {
    for (const animation of document.getAnimations()) {
      const effect = animation.effect;
      if (!effect?.target || seen.size >= 250) continue;
      const { duration, delay, easing, iterations } = effect.getTiming();
      seen.add(JSON.stringify({
        tag: effect.target.localName,
        name: animation.animationName || animation.transitionProperty || "script",
        duration, delay, easing, iterations: String(iterations),
      }));
    }
  }, 60);
}

await withPage(mode, target, async (page, issues) => {
  for (const width of mode === "--local" ? [...widths, 320] : widths) {
    await resize(page, width);
    const inventory = await page.evaluate(() => {
      const nodes = document.querySelectorAll(
        "header, nav, main, section, article, aside, footer, h1, h2, h3, h4, h5, h6, p, figure, img, body > svg, form, label, button, a, details, summary, dialog, [role]"
      );
      return [...nodes].slice(0, 300).map(node => ({
        tag: node.localName,
        id: node.id,
        lang: node.lang || undefined,
        classes: [...node.classList].slice(0, 3),
        rendered: node.checkVisibility({ visibilityProperty: true, opacityProperty: true }),
      }));
    });
    let reachedEnd = false;
    let shots = 0;
    while (shots < 20) {
      await page.screenshot({ path: join(output, `${width}-${shots}.png`), caret: "hide" });
      shots++;
      const state = await page.evaluate(() => {
        const overflow = (document.scrollingElement ?? document.documentElement).scrollWidth > innerWidth;
        const previous = scrollY;
        window.scrollBy({ top: innerHeight * 0.8, behavior: "instant" });
        return { overflow, stopped: scrollY === previous };
      });
      if (state.overflow) issues.add(`Horizontal overflow at ${width}px`);
      if (state.stopped) {
        reachedEnd = true;
        break;
      }
      await page.waitForTimeout(450);
    }
    const motion = await page.evaluate(() => window.readMotion());
    await writeFile(join(output, `${width}.json`), JSON.stringify({ inventory, motion, shots, reachedEnd }, null, 2));
    console.log(`${width}px: ${shots} screenshots, ${motion.length} motions${reachedEnd ? "" : ", scroll limit reached"}`);
  }
}, observe);
