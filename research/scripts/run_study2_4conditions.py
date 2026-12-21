"""
Phases 2–3 Harness: 4-Condition x 30-Page Study 2 Benchmark
Implements all four reviewer-requested experimental conditions across 30 stratified
distinct webpages (15 SaaS + 15 Fortune 500 from research/corpus_100/):
  1. screenshot_only      — 3 viewport PNGs (1440/768/390) + components.json + text outline
  2. raw_json             — full measurements.json + components.json + text outline
  3. structured_markdown  — compact page.md (design tokens + layout.md) + components.json
  4. structured_verified  — structured_markdown + up to 2 compare.mjs-guided repair turns

Usage:
  # Verify 30-page stratified selection & 120-run plan (zero API calls):
  uv run --no-project --with tiktoken research/scripts/run_study2_4conditions.py --dry-run

  # Execute live runs (resumable, configurable workers & models):
  uv run --no-project --with tiktoken research/scripts/run_study2_4conditions.py --model sonnet --limit 30 --workers 3
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import tiktoken

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_trial import extract_html, count_tokens, evaluate_html

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "research" / "corpus_100"
DATA_DIR = ROOT / "research" / "data"
OUT_DIR = ROOT / "research" / "trials_4cond"
OUT_DIR.mkdir(parents=True, exist_ok=True)

ENC = tiktoken.get_encoding("o200k_base")
CONDITIONS = ["screenshot_only", "raw_json", "structured_markdown", "structured_verified"]

COMMON_RULES = """You are an expert front-end engineer.
Reconstruct the target webpage as a single, self-contained, offline HTML5 document (`<!doctype html>`) with inline `<style>` and inline `<script>` (if needed).

Strict requirements:
1. ZERO external URLs, fonts, scripts, stylesheets, or network requests. Use system fonts and inline CSS only.
2. Every CSS selector in `components.json` below MUST match **exactly one** element in your HTML.
3. Match the layout geometry (within 2 CSS px), parent-child hierarchy, sibling order, visibility, font sizes (within 1 px), colors, borders, and responsive behavior across 1440×900, 768×900, and 390×900 CSS px.
4. Output ONLY the complete standalone HTML document inside a single ```html ... ``` code block.
"""


def select_30_pages() -> list[dict]:
    rows = json.loads((DATA_DIR / "study1_100_benchmark.json").read_text(encoding="utf-8"))
    selected = []
    for cat in ["SaaS", "Fortune 500"]:
        grp = sorted([r for r in rows if r["category"] == cat], key=lambda r: r["o200k"]["raw_html"])
        # Evenly stratified 15 quantiles across raw HTML complexity
        idxs = [int(round(i * (len(grp) - 1) / 14)) for i in range(15)]
        seen = set()
        for idx in idxs:
            if grp[idx]["id"] not in seen:
                seen.add(grp[idx]["id"])
                selected.append(grp[idx])
        for item in grp:
            if len([x for x in selected if x["category"] == cat]) >= 15:
                break
            if item["id"] not in seen:
                seen.add(item["id"])
                selected.append(item)
    return selected


def call_claude(model_alias: str, prompt_text: str, extra_args: list[str] | None = None) -> tuple[dict, float]:
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)
    cmd = [
        "claude", "--print", "--output-format", "json",
        "--no-session-persistence", "--model", model_alias,
    ]
    if extra_args:
        cmd.extend(extra_args)
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, input=prompt_text, capture_output=True, text=True, env=env, timeout=360)
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"claude exited {proc.returncode}: {(proc.stderr or proc.stdout)[:300]}")
    raw = proc.stdout.strip()
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            return json.loads(line), elapsed
    return json.loads(raw), elapsed


def build_prompt(pid: str, cond: str, manifest_entry: dict) -> tuple[str, list[str]]:
    pdir = CORPUS_DIR / pid
    src_dir = pdir / "source"
    comps = Path(manifest_entry["componentsFile"]).read_text(encoding="utf-8").strip()
    outline = (pdir / "text-outline.json").read_text(encoding="utf-8").strip()

    if cond == "screenshot_only":
        imgs = [str(src_dir / f"{w}.png") for w in (1440, 768, 390)]
        prompt = (
            f"{COMMON_RULES}\n"
            f"Inspect the three viewport screenshots using your file-reading tool:\n"
            f"- Desktop (1440×900): {imgs[0]}\n"
            f"- Tablet (768×900): {imgs[1]}\n"
            f"- Mobile (390×900): {imgs[2]}\n\n"
            f"## Required selector contract (`components.json`)\n```json\n{comps}\n```\n\n"
            f"## Observed visible text outline\n```json\n{outline}\n```\n"
        )
        return prompt, ["--allowedTools", "Read"]

    if cond == "raw_json":
        meas = (src_dir / "measurements.json").read_text(encoding="utf-8").strip()
        prompt = (
            f"{COMMON_RULES}\n"
            f"## Required selector contract (`components.json`)\n```json\n{comps}\n```\n\n"
            f"## Observed visible text outline\n```json\n{outline}\n```\n\n"
            f"## Raw multi-viewport measurements (`measurements.json`)\n```json\n{meas}\n```\n"
        )
        return prompt, ["--tools", ""]

    brief = (pdir / "page.md").read_text(encoding="utf-8").strip()
    prompt = (
        f"{COMMON_RULES}\n"
        f"## Required selector contract (`components.json`)\n```json\n{comps}\n```\n\n"
        f"## Structured `url-to-markdown` design brief (`page.md`)\n```markdown\n{brief}\n```\n"
    )
    return prompt, ["--tools", ""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Verify 30-page plan without calling any LLM API")
    ap.add_argument("--model", default="sonnet", choices=["opus", "sonnet"])
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--max-repairs", type=int, default=2)
    args = ap.parse_args()

    pages = select_30_pages()[: args.limit]
    manifest = {e["id"]: e for e in json.loads((CORPUS_DIR / "manifest.json").read_text(encoding="utf-8"))}

    plan_path = DATA_DIR / "study2_30page_plan.json"
    plan_records = []
    for p in pages:
        pdir = CORPUS_DIR / p["id"]
        src_dir = pdir / "source"
        ok = all((src_dir / f).exists() for f in ["1440.png", "768.png", "390.png", "measurements.json", "layout.md"]) and (pdir / "page.md").exists()
        plan_records.append({
            "id": p["id"],
            "category": p["category"],
            "components": p["components"],
            "raw_html_o200k": p["o200k"]["raw_html"],
            "measurements_json_o200k": p["o200k"]["measurements_json"],
            "structured_brief_o200k": p["o200k"]["structured_brief"],
            "assets_ready": ok,
        })
    plan_path.write_text(json.dumps(plan_records, indent=2) + "\n", encoding="utf-8")

    ready = sum(1 for r in plan_records if r["assets_ready"])
    print(f"Study 2 4-Condition Plan: {len(plan_records)} distinct pages ({sum(r['category']=='SaaS' for r in plan_records)} SaaS + {sum(r['category']=='Fortune 500' for r in plan_records)} Fortune 500), assets_ready={ready}/{len(plan_records)}")
    print(f"Total planned runs per model: {len(plan_records) * len(CONDITIONS)} ({len(CONDITIONS)} conditions: {', '.join(CONDITIONS)})")
    print(f"Saved plan -> {plan_path}")
    if args.dry_run:
        return

    out_file = OUT_DIR / f"results_{args.model}.json"
    results = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else []
    done = {(r["page"], r["condition"]) for r in results}

    def run_one(pid: str, cond: str):
        entry = manifest[pid]
        prompt, extra = build_prompt(pid, cond, entry)
        data, wall_s = call_claude(args.model, prompt, extra)
        html = extract_html(data.get("result", ""))
        total_cost = float(data.get("total_cost_usd") or 0.0)
        total_wall = wall_s
        total_prompt_tok = count_tokens(prompt)["o200k"]
        total_out_tok = count_tokens(html)["o200k"]
        repairs = 0

        run_dir = OUT_DIR / args.model / pid / cond
        run_dir.mkdir(parents=True, exist_ok=True)
        html_path = run_dir / "index.html"
        html_path.write_text(html, encoding="utf-8")
        ev = evaluate_html(html_path, Path(entry["componentsFile"]), Path(entry["sourceDir"]), run_dir / "proto")

        # Condition 4: iterative compare.mjs-guided surgical repair loop
        if cond == "structured_verified":
            while repairs < args.max_repairs and (not ev.get("layout_ok") or ev["component_pass_rate_pct"] < 100.0):
                repairs += 1
                diff_txt = ev.get("layout_error") if not ev.get("layout_ok") else (run_dir / "proto" / "compare.txt").read_text(encoding="utf-8")
                repair_prompt = (
                    f"{COMMON_RULES}\n"
                    f"Your previous HTML had verification failures reported by `compare.mjs`:\n```text\n{diff_txt[:4000]}\n```\n\n"
                    f"Fix ONLY the geometry, selector, and responsive discrepancies while keeping the rest of the page intact.\n\n"
                    f"## Previous HTML\n```html\n{html}\n```\n"
                )
                rdata, rwall = call_claude(args.model, repair_prompt, ["--tools", ""])
                html = extract_html(rdata.get("result", ""))
                html_path.write_text(html, encoding="utf-8")
                ev = evaluate_html(html_path, Path(entry["componentsFile"]), Path(entry["sourceDir"]), run_dir / f"proto_r{repairs}")
                total_cost += float(rdata.get("total_cost_usd") or 0.0)
                total_wall += rwall
                total_prompt_tok += count_tokens(repair_prompt)["o200k"]
                total_out_tok += count_tokens(html)["o200k"]

        return {
            "model": args.model,
            "page": pid,
            "category": entry["category"],
            "condition": cond,
            "repairs_used": repairs,
            "wall_time_s": round(total_wall, 3),
            "total_tokens_o200k": total_prompt_tok + total_out_tok,
            "api_cost_usd": round(total_cost, 6),
            "evaluation": ev,
        }

    jobs = [(p["id"], c) for p in pages for c in CONDITIONS if (p["id"], c) not in done]
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(run_one, pid, c): (pid, c) for pid, c in jobs}
        for fut in as_completed(futs):
            rec = fut.result()
            results.append(rec)
            out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(f"[DONE] {rec['page']:<14} {rec['condition']:<20} repairs={rec['repairs_used']} tok={rec['total_tokens_o200k']:,} pass={rec['evaluation']['component_pass_rate_pct']}% px={rec['evaluation']['mean_pixel_similarity_pct']}%")


if __name__ == "__main__":
    main()
