"""
Shared evaluation helper for Study 2 live reconstruction trials.
Extracts standalone HTML from a model response, runs layout.mjs and compare.mjs
against the frozen ground-truth source capture, and computes exact token counts
and similarity metrics.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
LAYOUT_SCRIPT = ROOT / "skills" / "url-to-markdown" / "scripts" / "layout.mjs"
COMPARE_SCRIPT = ROOT / "skills" / "url-to-markdown" / "scripts" / "compare.mjs"

ENC_O200K = tiktoken.get_encoding("o200k_base")
ENC_CL100K = tiktoken.get_encoding("cl100k_base")


def extract_html(text: str) -> str:
    """Extract raw HTML from markdown code fences if present, else return trimmed text."""
    m = re.search(r"```(?:html)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip() + "\n"
    idx = text.lower().find("<!doctype")
    if idx != -1:
        return text[idx:].strip() + "\n"
    idx = text.lower().find("<html")
    if idx != -1:
        return text[idx:].strip() + "\n"
    return text.strip() + "\n"


def count_tokens(text: str) -> dict[str, int]:
    return {
        "o200k": len(ENC_O200K.encode(text)),
        "cl100k": len(ENC_CL100K.encode(text)),
    }


def evaluate_html(
    html_path: Path,
    components_path: Path,
    source_dir: Path,
    proto_dir: Path,
) -> dict:
    """Run layout.mjs --local and compare.mjs and parse structured similarity metrics."""
    proto_dir.mkdir(parents=True, exist_ok=True)
    layout_proc = subprocess.run(
        ["node", str(LAYOUT_SCRIPT), "--local", str(html_path), str(components_path), str(proto_dir)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if layout_proc.returncode != 0:
        return {
            "layout_ok": False,
            "layout_error": (layout_proc.stderr or layout_proc.stdout).strip()[:500],
            "components_passed": 0,
            "components_total": 0,
            "component_pass_rate_pct": 0.0,
            "viewports": {},
            "mean_pixel_diff_pct": 100.0,
            "mean_pixel_similarity_pct": 0.0,
        }

    (proto_dir / "layout.md").write_text(layout_proc.stdout, encoding="utf-8")

    cmp_proc = subprocess.run(
        ["node", str(COMPARE_SCRIPT), str(source_dir), str(proto_dir)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = cmp_proc.stdout + "\n" + cmp_proc.stderr
    (proto_dir / "compare.txt").write_text(output, encoding="utf-8")

    # Parse lines like:
    # 1440px: 0/18 components outside tolerance, 0.00% viewport pixel difference (0 pixels)
    viewports = {}
    total_checks = 0
    total_passed = 0
    diffs = []
    for line in output.splitlines():
        m = re.match(
            r"^(\d+)px:\s+(\d+)/(\d+)\s+components outside tolerance,\s+([\d.]+)%\s+viewport pixel difference\s+\((\d+)\s+pixels\)",
            line.strip(),
        )
        if m:
            w = int(m.group(1))
            failed = int(m.group(2))
            total = int(m.group(3))
            diff_pct = float(m.group(4))
            diff_px = int(m.group(5))
            passed = total - failed
            total_checks += total
            total_passed += passed
            diffs.append(diff_pct)
            viewports[str(w)] = {
                "passed": passed,
                "failed": failed,
                "total": total,
                "pass_rate_pct": round(100.0 * passed / total, 2) if total else 0.0,
                "pixel_diff_pct": diff_pct,
                "pixel_similarity_pct": round(100.0 - diff_pct, 2),
                "diff_pixels": diff_px,
            }

    mean_diff = round(sum(diffs) / len(diffs), 2) if diffs else 100.0
    return {
        "layout_ok": True,
        "compare_exit_code": cmp_proc.returncode,
        "components_passed": total_passed,
        "components_total": total_checks,
        "component_pass_rate_pct": round(100.0 * total_passed / total_checks, 2) if total_checks else 0.0,
        "viewports": viewports,
        "mean_pixel_diff_pct": mean_diff,
        "mean_pixel_similarity_pct": round(100.0 - mean_diff, 2),
    }
