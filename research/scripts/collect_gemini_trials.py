"""
Collect exact telemetry (wall-clock time, provider input/cache/output tokens, turns)
from Gemini Neon and Gemini Helium subagent transcripts, evaluate every generated
index.html with layout.mjs + compare.mjs, and merge with claude_results.json into
research/data/live_trials.json.

Run with:
  uv run --no-project --with tiktoken research/scripts/collect_gemini_trials.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_trial import count_tokens, evaluate_html

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "research" / "corpus"
PROMPTS_DIR = ROOT / "research" / "prompts"
TRIALS_DIR = ROOT / "research" / "trials"
DATA_DIR = ROOT / "research" / "data"
BRAIN_DIR = Path(os.environ.get("ANTIGRAVITY_BRAIN_DIR", Path.home() / ".gemini" / "antigravity" / "brain"))

GEMINI_RUNS = [
    ("gemini-neon", "example-com", "baseline_raw", "0b7f79cc-4c45-413c-bb3b-5a9a033513de"),
    ("gemini-neon", "example-com", "structured_template", "6196a43a-e0bd-45d1-a450-44ee679e2fd0"),
    ("gemini-neon", "milestone-control", "baseline_raw", "28ed8a45-13c6-4469-9a34-08fed7580e3e"),
    ("gemini-neon", "milestone-control", "structured_template", "f1205167-b454-4026-8853-83bc99a29068"),
    ("gemini-neon", "python-docs", "baseline_raw", "5172325a-ee7d-4096-aea2-707a53566985"),
    ("gemini-neon", "python-docs", "structured_template", "63395eef-d73b-4822-bffc-bfb279db12ed"),
    ("gemini-helium", "example-com", "baseline_raw", "837d73a2-dc41-40d0-9afe-db48f8cab95e"),
    ("gemini-helium", "example-com", "structured_template", "43981297-414e-471e-8f47-905eaaa88636"),
    ("gemini-helium", "milestone-control", "baseline_raw", "f82f3c24-b0a7-45f8-ab74-6d549eb5857e"),
    ("gemini-helium", "milestone-control", "structured_template", "cbce5570-7df3-4ade-8fc2-41a256698b0e"),
    ("gemini-helium", "python-docs", "baseline_raw", "84d357bd-db02-4c97-a4a3-39c8be2f52d8"),
    ("gemini-helium", "python-docs", "structured_template", "31d9cffe-7a66-4c8e-b8b5-440628c3a3ee"),
]


def parse_iso(ts: str) -> float:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def parse_transcript(conv_id: str) -> dict:
    tpath = BRAIN_DIR / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    steps = [json.loads(line) for line in tpath.read_text(encoding="utf-8").splitlines() if line.strip()]
    t_start = parse_iso(steps[0]["created_at"])
    t_end = parse_iso(steps[-1]["created_at"])

    # Measure up to write_file completion so send_message overhead is separated
    write_end = t_end
    for i, s in enumerate(steps):
        if s.get("type") == "PLANNER_RESPONSE" and any(tc.get("name") == "write_file" for tc in (s.get("tool_calls") or [])):
            if i + 1 < len(steps):
                write_end = parse_iso(steps[i + 1]["created_at"])

    in_tok = 0
    cache_tok = 0
    out_tok = 0
    turns = 0
    canonical = None
    for s in steps:
        if s.get("type") == "PLANNER_RESPONSE":
            turns += 1
            in_tok += int(s.get("input_tokens") or 0)
            cache_tok += int(s.get("cache_read_tokens") or 0)
            out_tok += int(s.get("output_tokens") or 0)
            if s.get("model"):
                canonical = s["model"]

    return {
        "canonical_model": canonical,
        "wall_time_s": round(max(1.0, write_end - t_start), 3),
        "total_session_time_s": round(max(1.0, t_end - t_start), 3),
        "agent_turns": turns,
        "api_input_tokens": in_tok,
        "api_cache_read_tokens": cache_tok,
        "api_output_tokens": out_tok,
    }


def main():
    manifest = {e["id"]: e for e in json.loads((CORPUS_DIR / "manifest.json").read_text(encoding="utf-8"))}
    gemini_results = []

    for model_label, pid, cond, conv_id in GEMINI_RUNS:
        entry = manifest[pid]
        run_dir = TRIALS_DIR / model_label / pid / cond
        html_path = run_dir / "index.html"
        if not html_path.exists():
            print(f"[MISSING] {html_path}")
            continue

        prompt_text = (PROMPTS_DIR / pid / f"{cond}.txt").read_text(encoding="utf-8")
        html_text = html_path.read_text(encoding="utf-8")
        p_tok = count_tokens(prompt_text)
        o_tok = count_tokens(html_text)
        tr = parse_transcript(conv_id)
        eval_res = evaluate_html(html_path, Path(entry["componentsFile"]), Path(entry["sourceDir"]), run_dir / "proto")

        rec = {
            "model": model_label,
            "canonical_model": tr["canonical_model"] or model_label,
            "provider": "Google DeepMind (Antigravity Subagent)",
            "page": pid,
            "components": entry["componentsCount"],
            "condition": cond,
            "wall_time_s": tr["wall_time_s"],
            "total_session_time_s": tr["total_session_time_s"],
            "agent_turns": tr["agent_turns"],
            "prompt_tokens_o200k": p_tok["o200k"],
            "output_tokens_o200k": o_tok["o200k"],
            "total_tokens_o200k": p_tok["o200k"] + o_tok["o200k"],
            "prompt_tokens_cl100k": p_tok["cl100k"],
            "output_tokens_cl100k": o_tok["cl100k"],
            "total_tokens_cl100k": p_tok["cl100k"] + o_tok["cl100k"],
            "api_input_tokens": tr["api_input_tokens"],
            "api_cache_read_tokens": tr["api_cache_read_tokens"],
            "api_output_tokens": tr["api_output_tokens"],
            "api_cost_usd": None,
            "evaluation": eval_res,
        }
        gemini_results.append(rec)
        print(
            f"[GEM] {model_label:<14} {pid:<18} {cond:<20} "
            f"{tr['wall_time_s']:>5.1f}s | turns={tr['agent_turns']} | "
            f"o200k={rec['total_tokens_o200k']:>6,} | api_in={tr['api_input_tokens']:>7,} | "
            f"pass={eval_res['components_passed']}/{eval_res['components_total']} ({eval_res['component_pass_rate_pct']}%) | "
            f"px_sim={eval_res['mean_pixel_similarity_pct']}%"
        )

    (TRIALS_DIR / "gemini_results.json").write_text(json.dumps(gemini_results, indent=2) + "\n", encoding="utf-8")

    claude_file = TRIALS_DIR / "claude_results.json"
    claude_results = json.loads(claude_file.read_text(encoding="utf-8")) if claude_file.exists() else []
    combined = claude_results + gemini_results
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "live_trials.json").write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8")
    print(f"\nMerged {len(claude_results)} Claude + {len(gemini_results)} Gemini = {len(combined)} total runs -> research/data/live_trials.json")


if __name__ == "__main__":
    main()
