"""
Study 2 (Claude Opus 5.5 & Claude Sonnet 5.5):
Run paired live reconstruction trials (baseline_raw vs. structured_template)
across example-com, milestone-control, and python-docs, recording exact API
telemetry, standardized o200k/cl100k token counts, wall-clock duration, and
compare.mjs geometric + pixelmatch similarity.

Run with:
  uv run --no-project --with tiktoken research/scripts/run_claude_trials.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_trial import extract_html, count_tokens, evaluate_html

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "research" / "corpus"
PROMPTS_DIR = ROOT / "research" / "prompts"
TRIALS_DIR = ROOT / "research" / "trials"
TRIALS_DIR.mkdir(parents=True, exist_ok=True)

TRIAL_PAGES = ["example-com", "milestone-control", "python-docs"]
CONDITIONS = ["baseline_raw", "structured_template"]
MODELS = [
    ("claude-opus-5-5", "opus"),
    ("claude-sonnet-5-5", "sonnet"),
]


def run_one_claude(model_alias: str, prompt_text: str) -> tuple[dict, float]:
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)
    t0 = time.perf_counter()
    proc = subprocess.run(
        [
            "claude",
            "--print",
            "--output-format", "json",
            "--no-session-persistence",
            "--tools", "",
            "--model", model_alias,
        ],
        input=prompt_text,
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"claude exited {proc.returncode}: {proc.stderr[:400]} {proc.stdout[:400]}")
    # Parse last JSON line (in case of stderr/warning lines on stdout)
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
    manifest = {e["id"]: e for e in json.loads((CORPUS_DIR / "manifest.json").read_text(encoding="utf-8"))}
    out_file = TRIALS_DIR / "claude_results.json"
    results = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else []
    done_keys = {(r["model"], r["page"], r["condition"]) for r in results}

    for model_label, alias in MODELS:
        for pid in TRIAL_PAGES:
            entry = manifest[pid]
            comps_path = Path(entry["componentsFile"])
            source_dir = Path(entry["sourceDir"])
            for cond in CONDITIONS:
                key = (model_label, pid, cond)
                if key in done_keys:
                    print(f"[SKIP] {key}")
                    continue

                prompt_text = (PROMPTS_DIR / pid / f"{cond}.txt").read_text(encoding="utf-8")
                print(f"[RUN] {model_label} | {pid} | {cond} ...", flush=True)
                data, wall_s = run_one_claude(alias, prompt_text)

                result_text = data.get("result", "")
                html = extract_html(result_text)

                run_dir = TRIALS_DIR / model_label / pid / cond
                run_dir.mkdir(parents=True, exist_ok=True)
                html_path = run_dir / "index.html"
                html_path.write_text(html, encoding="utf-8")
                (run_dir / "telemetry.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

                eval_res = evaluate_html(html_path, comps_path, source_dir, run_dir / "proto")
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
                    "api_thinking_tokens": (usage.get("output_tokens_details") or {}).get("thinking_tokens"),
                    "api_cost_usd": data.get("total_cost_usd"),
                    "evaluation": eval_res,
                }
                results.append(rec)
                out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
                print(
                    f"  -> {wall_s:.1f}s | tok(o200k)={rec['total_tokens_o200k']:,} "
                    f"| api_out={rec['api_output_tokens']} | pass={eval_res['components_passed']}/{eval_res['components_total']} "
                    f"({eval_res['component_pass_rate_pct']}%) | px_sim={eval_res['mean_pixel_similarity_pct']}%",
                    flush=True,
                )


if __name__ == "__main__":
    main()
