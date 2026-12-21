"""
Generate identical paired prompts (baseline_raw vs. structured_template) for
Study 2 live reconstruction trials across 3 pages:
  - example-com (N=6, real public page)
  - milestone-control (N=18, control fixture)
  - python-docs (N=27, real public documentation portal)
"""
from __future__ import annotations

import json
from pathlib import Path
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "research" / "corpus"
PROMPTS_DIR = ROOT / "research" / "prompts"
PROMPTS_DIR.mkdir(parents=True, exist_ok=True)

TRIAL_PAGES = ["example-com", "milestone-control", "python-docs"]
ENC = tiktoken.get_encoding("o200k_base")

COMMON_RULES = """You are an expert front-end engineer.
Reconstruct the target webpage as a single, self-contained, offline HTML5 document (`<!doctype html>`) with inline `<style>` and inline `<script>` (if needed).

Strict requirements:
1. ZERO external URLs, fonts, scripts, stylesheets, or network requests. Use system fonts and inline CSS only.
2. Every CSS selector in `components.json` below MUST match **exactly one** element in your HTML (no missing selectors, no duplicate matches, and no two component names matching the same DOM element).
3. Match the measured layout geometry (x, y, width, height within 2 CSS px), parent-child hierarchy, sibling order, visibility, font sizes (within 1 px), colors, borders, and responsive behavior across all three sampled viewports: 1440×900, 768×900, and 390×900 CSS px.
4. Output ONLY the complete standalone HTML document inside a single ```html ... ``` code block, with no extra commentary before or after.
"""


def main():
    manifest = {e["id"]: e for e in json.loads((CORPUS_DIR / "manifest.json").read_text(encoding="utf-8"))}
    summary = {}

    for pid in TRIAL_PAGES:
        entry = manifest[pid]
        pdir = CORPUS_DIR / pid
        comps_text = Path(entry["componentsFile"]).read_text(encoding="utf-8").strip()
        meas_text = (pdir / "source" / "measurements.json").read_text(encoding="utf-8").strip()
        brief_text = (pdir / "page.md").read_text(encoding="utf-8").strip()
        outline_path = pdir / "text-outline.json"
        outline_text = outline_path.read_text(encoding="utf-8").strip() if outline_path.exists() else ""

        # Condition A: Unstructured / Raw capture baseline (measurements.json + text outline)
        raw_prompt = (
            f"{COMMON_RULES}\n"
            f"## Required selector contract (`components.json`)\n```json\n{comps_text}\n```\n\n"
            + (f"## Observed visible text outline\n```json\n{outline_text}\n```\n\n" if outline_text else "")
            + f"## Raw multi-viewport measurements (`measurements.json`)\n```json\n{meas_text}\n```\n"
        )

        # Condition B: Structured url-to-markdown template brief (page.md + compact layout.md)
        struct_prompt = (
            f"{COMMON_RULES}\n"
            f"## Required selector contract (`components.json`)\n```json\n{comps_text}\n```\n\n"
            f"## Structured `url-to-markdown` design brief (`page.md`)\n```markdown\n{brief_text}\n```\n"
        )

        out_dir = PROMPTS_DIR / pid
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "baseline_raw.txt").write_text(raw_prompt, encoding="utf-8")
        (out_dir / "structured_template.txt").write_text(struct_prompt, encoding="utf-8")

        t_raw = len(ENC.encode(raw_prompt))
        t_str = len(ENC.encode(struct_prompt))
        red = round(100.0 * (t_raw - t_str) / t_raw, 2)
        summary[pid] = {
            "baseline_raw_o200k": t_raw,
            "structured_template_o200k": t_str,
            "prompt_reduction_pct": red,
        }
        print(f"{pid:<20} baseline_raw={t_raw:>7,} tok | structured_template={t_str:>6,} tok | reduction=-{red:.1f}%")

    (PROMPTS_DIR / "prompt_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
