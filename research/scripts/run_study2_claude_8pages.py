"""
Study 2 (8 pages x 2 Claude models x 2 conditions = 32 live runs):
Runs claude-opus-5-5 and claude-sonnet-5-5 with 4-way concurrency and evaluates
every generated index.html with layout.mjs + compare.mjs.

Run with:
  uv run --no-project --with tiktoken research/scripts/run_study2_claude_8pages.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_trial import extract_html, count_tokens, evaluate_html

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "research" / "corpus_100"
DATA_DIR = ROOT / "research" / "data"
PROMPTS_DIR = ROOT / "research" / "prompts_study2"
TRIALS_DIR = ROOT / "research" / "trials_study2"
TRIALS_DIR.mkdir(parents=True, exist_ok=True)

MODELS = [
    ("claude-opus-5-5", "opus"),
    ("claude-sonnet-5-5", "sonnet"),
]
CONDITIONS = ["baseline_raw", "structured_template"]
LOCK = threading.Lock()


def run_one_claude(model_alias: str, prompt_text: str) -> tuple[dict, float]:
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)
    t0 = time.perf_counter()
    proc = subprocess.run(
        [
            "claude", "--print", "--output-format", "json",
            "--no-session-persistence", "--tools", "", "--model", model_alias,
        ],
        input=prompt_text,
        capture_output=True,
        text=True,
        env=env,
        timeout=360,
    )
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"claude exited {proc.returncode}: {proc.stderr[:300]} {proc.stdout[:300]}")
    raw = proc.stdout.strip()
    data = None
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            data = json.loads(line)
            break
    if data is None:
        data = json.loads(raw)
    return data, elapsed


def main():
    stats = json.loads((DATA_DIR / "study1_100_stats.json").read_text(encoding="utf-8"))
    pages = stats["study2_selected_pages"]
    manifest = {e["id"]: e for e in json.loads((CORPUS_DIR / "manifest.json").read_text(encoding="utf-8"))}

    out_file = TRIALS_DIR / "claude_results.json"
    results = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else []
    done_keys = {(r["model"], r["page"], r["condition"]) for r in results}

    jobs = []
    for model_label, alias in MODELS:
        for pid in pages:
            for cond in CONDITIONS:
                if (model_label, pid, cond) not in done_keys:
                    jobs.append((model_label, alias, pid, cond))

    print(f"Launching {len(jobs)} Claude Study 2 jobs (already done: {len(done_keys)}) with 4 workers...", flush=True)

    def execute_job(job):
        model_label, alias, pid, cond = job
        entry = manifest[pid]
        prompt_text = (PROMPTS_DIR / pid / f"{cond}.txt").read_text(encoding="utf-8")
        data, wall_s = run_one_claude(alias, prompt_text)
        html = extract_html(data.get("result", ""))

        run_dir = TRIALS_DIR / model_label / pid / cond
        run_dir.mkdir(parents=True, exist_ok=True)
        html_path = run_dir / "index.html"
        html_path.write_text(html, encoding="utf-8")
        (run_dir / "telemetry.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        eval_res = evaluate_html(html_path, Path(entry["componentsFile"]), Path(entry["sourceDir"]), run_dir / "proto")
        p_tok = count_tokens(prompt_text)
        o_tok = count_tokens(html)
        usage = data.get("usage") or {}
        model_usage = data.get("modelUsage") or {}
        canonical = next(iter(model_usage.keys()), model_label)

        rec = {
            "model": model_label,
            "canonical_model": canonical,
            "provider": "Anthropic (Claude Code CLI)",
            "page": pid,
            "category": entry["category"],
            "components": entry["componentsCount"],
            "condition": cond,
            "wall_time_s": round(wall_s, 3),
            "api_duration_ms": data.get("duration_api_ms"),
            "prompt_tokens_o200k": p_tok["o200k"],
            "output_tokens_o200k": o_tok["o200k"],
            "total_tokens_o200k": p_tok["o200k"] + o_tok["o200k"],
            "prompt_tokens_cl100k": p_tok["cl100k"],
            "output_tokens_cl100k": o_tok["cl100k"],
            "total_tokens_cl100k": p_tok["cl100k"] + o_tok["cl100k"],
            "api_input_tokens": usage.get("input_tokens"),
            "api_cache_creation_tokens": usage.get("cache_creation_input_tokens"),
            "api_cache_read_tokens": usage.get("cache_read_input_tokens"),
            "api_output_tokens": usage.get("output_tokens"),
            "api_cost_usd": data.get("total_cost_usd"),
            "evaluation": eval_res,
        }
        with LOCK:
            results.append(rec)
            out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(
                f"[DONE {len(results)}/32] {model_label:<17} {pid:<14} {cond:<19} "
                f"{wall_s:>5.1f}s | tok={rec['total_tokens_o200k']:>6,} | "
                f"pass={eval_res['components_passed']}/{eval_res['components_total']} ({eval_res['component_pass_rate_pct']}%) | "
                f"px_sim={eval_res['mean_pixel_similarity_pct']}%",
                flush=True,
            )
        return rec

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(execute_job, j) for j in jobs]
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception as exc:
                print(f"[ERR] {exc}", flush=True)

    print(f"Finished Claude Study 2: {len(results)}/32 runs saved to {out_file}")


if __name__ == "__main__":
    main()
