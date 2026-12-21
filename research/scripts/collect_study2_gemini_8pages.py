"""
Collect exact telemetry from all 32 Gemini Neon & Gemini Helium Study 2 subagent
transcripts (8 SaaS + Fortune 500 pages x 2 models x 2 conditions), evaluate every
generated index.html with layout.mjs + compare.mjs, and merge with claude_results.json
into research/data/study2_64_trials.json.

Run with:
  uv run --no-project --with tiktoken research/scripts/collect_study2_gemini_8pages.py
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
CORPUS_DIR = ROOT / "research" / "corpus_100"
PROMPTS_DIR = ROOT / "research" / "prompts_study2"
TRIALS_DIR = ROOT / "research" / "trials_study2"
DATA_DIR = ROOT / "research" / "data"
BRAIN_DIR = Path(os.environ.get("ANTIGRAVITY_BRAIN_DIR", Path.home() / ".gemini" / "antigravity" / "brain"))

GEMINI_RUNS = [
    # Helium - SaaS
    ("gemini-helium", "slack", "baseline_raw", "81c7db21-38c7-483a-aa15-672ec27cba68"),
    ("gemini-helium", "slack", "structured_template", "41969f0b-52d1-4849-bffa-3226a042a843"),
    ("gemini-helium", "circleci", "baseline_raw", "4e28ed54-ae9f-47c6-a0a5-a702b6a8ab74"),
    ("gemini-helium", "circleci", "structured_template", "954f251a-d039-4418-af8d-07420f30d995"),
    ("gemini-helium", "monday", "baseline_raw", "a706ab0f-3520-473d-9f0a-93e43359df6a"),
    ("gemini-helium", "monday", "structured_template", "b535d0eb-f432-4ea8-8f65-88ea6fadb3ba"),
    ("gemini-helium", "framer", "baseline_raw", "40c18a19-1240-41de-85e1-a59ca51b3f05"),
    ("gemini-helium", "framer", "structured_template", "17f496ea-c8f2-4c7d-9bc0-f6bb1095e1a8"),
    # Helium - Fortune 500
    ("gemini-helium", "lockheed", "baseline_raw", "db750f0c-8512-4346-9d67-9c5052850159"),
    ("gemini-helium", "lockheed", "structured_template", "e1dcabfc-c8c5-4780-b229-2bdc31aff474"),
    ("gemini-helium", "broadcom", "baseline_raw", "ff0aa364-c50b-4125-a66f-a17e43359da3"),
    ("gemini-helium", "broadcom", "structured_template", "b1c1c5a8-9cb9-4950-89fb-bca7ef8b9996"),
    ("gemini-helium", "microsoft", "baseline_raw", "26e42086-474c-42f1-8299-339561df8456"),
    ("gemini-helium", "microsoft", "structured_template", "16645e0e-52a4-4b89-9665-08eba9b28aeb"),
    ("gemini-helium", "uber", "baseline_raw", "86a38c89-3813-4b22-ae0d-1524e2f6ffe5"),
    ("gemini-helium", "uber", "structured_template", "a6849b18-c3d4-495c-a18d-59678652625b"),
    # Neon - SaaS
    ("gemini-neon", "slack", "baseline_raw", "6b8dea0f-4afb-42c5-bc02-03bbd673fe62"),
    ("gemini-neon", "slack", "structured_template", "90355eac-eee5-4720-8535-0e07207a7b72"),
    ("gemini-neon", "circleci", "baseline_raw", "32a54510-13bd-4b2f-9d0f-ebd39192ad5a"),
    ("gemini-neon", "circleci", "structured_template", "27abb3d4-ff38-4ff3-868a-04f1a1d926e6"),
    ("gemini-neon", "monday", "baseline_raw", "98b717f1-db74-49d2-962f-69073aaad553"),
    ("gemini-neon", "monday", "structured_template", "c3645a6a-770d-4407-aa9b-806a443f3c59"),
    ("gemini-neon", "framer", "baseline_raw", "a4b7e05d-a1d7-4b3c-b67f-a6a73366f7a7"),
    ("gemini-neon", "framer", "structured_template", "c0a15045-3eff-43fb-a542-d541616c25b5"),
    # Neon - Fortune 500
    ("gemini-neon", "lockheed", "baseline_raw", "867bbacf-7575-4c58-bf99-e228878e729c"),
    ("gemini-neon", "lockheed", "structured_template", "bc5cb5fc-87af-4bae-ae4b-2d293408e31d"),
    ("gemini-neon", "broadcom", "baseline_raw", "346c71d4-3a75-4ae8-9342-596ec1f7e5e8"),
    ("gemini-neon", "broadcom", "structured_template", "83129efb-3f35-4225-a46b-ca5f6532179e"),
    ("gemini-neon", "microsoft", "baseline_raw", "48291bf3-9af8-4084-a361-3c93859cac3a"),
    ("gemini-neon", "microsoft", "structured_template", "8f0041af-db1f-498f-a14a-4fad0e28f784"),
    ("gemini-neon", "uber", "baseline_raw", "5e5d5cff-df97-46cc-a70b-b0dd222e7535"),
    ("gemini-neon", "uber", "structured_template", "106ddfd4-f8b0-45a6-834a-b5e66c782c83"),
]


def parse_iso(ts: str) -> float:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def parse_transcript(conv_id: str) -> dict:
    tpath = BRAIN_DIR / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    steps = [json.loads(line) for line in tpath.read_text(encoding="utf-8").splitlines() if line.strip()]
    t_start = parse_iso(steps[0]["created_at"])
    t_end = parse_iso(steps[-1]["created_at"])
    write_end = t_end
    for i, s in enumerate(steps):
        if s.get("type") == "PLANNER_RESPONSE" and any(tc.get("name") == "write_file" for tc in (s.get("tool_calls") or [])):
            if i + 1 < len(steps):
                write_end = parse_iso(steps[i + 1]["created_at"])

    in_tok = cache_tok = out_tok = turns = 0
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
            print(f"[MISSING] {model_label} {pid} {cond}")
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
            "category": entry["category"],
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
            f"[GEM {len(gemini_results):>2}/32] {model_label:<14} {pid:<11} {cond:<19} "
            f"{tr['wall_time_s']:>5.1f}s | turns={tr['agent_turns']} | o200k={rec['total_tokens_o200k']:>6,} | "
            f"pass={eval_res['components_passed']}/{eval_res['components_total']} ({eval_res['component_pass_rate_pct']}%) | "
            f"px_sim={eval_res['mean_pixel_similarity_pct']}%"
        )

    (TRIALS_DIR / "gemini_results.json").write_text(json.dumps(gemini_results, indent=2) + "\n", encoding="utf-8")
    claude_file = TRIALS_DIR / "claude_results.json"
    claude_results = json.loads(claude_file.read_text(encoding="utf-8")) if claude_file.exists() else []
    combined = claude_results + gemini_results
    (DATA_DIR / "study2_64_trials.json").write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8")
    print(f"\nMerged {len(claude_results)} Claude + {len(gemini_results)} Gemini = {len(combined)} runs -> research/data/study2_64_trials.json")


if __name__ == "__main__":
    main()
