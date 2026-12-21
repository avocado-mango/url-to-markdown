"""
Study 4: Webpage Attribute-Level Precision Allocation (Rate-Distortion Ablation)
Empirically measures marginal distortion-per-token priority P_i = Delta D_i / Delta T_i
across Color, Geometry, and Typography on 12 stratified live webpages (6 SaaS + 6 Fortune 500)
using gpt-6.2-sol, then tests budget-matched Adaptive (G) vs. Uniform (U) allocation.

Stage 1 (Factorial Rate-Distortion Curve, 12 pages x 6 conditions = 72 runs):
  A_all_semantic    : Color=Semantic, Geometry=Semantic, Typography=Semantic, Content=Semantic
  B_exact_color     : Color=Exact,    Geometry=Semantic, Typography=Semantic, Content=Semantic
  C_exact_geom      : Color=Semantic, Geometry=Exact,    Typography=Semantic, Content=Semantic
  D_color_geom      : Color=Exact,    Geometry=Exact,    Typography=Semantic, Content=Semantic
  E_color_geom_type : Color=Exact,    Geometry=Exact,    Typography=Exact,    Content=Semantic (full page.md)
  F_full_raw        : Color=Full,     Geometry=Full,     Typography=Full,     Content=Full     (measurements.json)

Stage 2 (Budget-Matched Allocation Test, 12 pages x 2 conditions = 24 runs):
  U_uniform_budget  : Uniformly coarsened precision across ALL attributes (CSS3 color names,
                      32px-quantized geometry, S/M/L typography)
  G_adaptive_budget : Empirical P_i-allocated precision at <= U_uniform_budget token count
                      (exact precision on highest-P_i attributes + exact geometry on highest-area
                      above-the-fold landmarks, semantic hierarchy on low-impact components)

Run with:
  uv run --no-project --with pillow --with numpy --with scipy --with scikit-image --with matplotlib --with tiktoken research/scripts/run_study4_precision_ablation.py
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from scipy import stats
from skimage.color import rgb2lab
import tiktoken

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_trial import extract_html, evaluate_html

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "research" / "corpus_100"
DATA_DIR = ROOT / "research" / "data"
FIG_DIR = ROOT / "research" / "figures"
OUT_DIR = ROOT / "research" / "trials_study4"
OUT_DIR.mkdir(parents=True, exist_ok=True)

ENC = tiktoken.get_encoding("o200k_base")
LOCK = threading.Lock()

MODEL = "gpt-6.2-sol"
STAGE1_CONDITIONS = [
    "A_all_semantic",
    "B_exact_color",
    "C_exact_geom",
    "D_color_geom",
    "E_color_geom_type",
    "F_full_raw",
]
STAGE2_CONDITIONS = ["U_uniform_budget", "G_adaptive_budget"]
ALL_CONDITIONS = STAGE1_CONDITIONS + STAGE2_CONDITIONS

COMMON_RULES = """You are an expert front-end engineer.
Reconstruct the target webpage as a single, self-contained, offline HTML5 document (`<!doctype html>`) with inline `<style>` and minimal inline `<script>` (only if needed).

Strict requirements:
1. ZERO external URLs, fonts, scripts, stylesheets, or network requests. Use system fonts and inline CSS only.
2. Every CSS selector in `components.json` below MUST match **exactly one** element in your HTML.
3. Match the layout geometry (within 2 CSS px where specified), parent-child hierarchy, sibling order, visibility, typography, colors, borders, and responsive behavior across 1440×900, 768×900, and 390×900 CSS px.
4. Keep the HTML clean and concise (under 6500 tokens). Output ONLY the complete standalone HTML document inside a single ```html ... ``` code block.
"""


def load_key() -> str:
    env_path = ROOT / ".env"
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENAI_API_KEY="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise RuntimeError("OPENAI_API_KEY not found in .env")


def rgb_to_semantic_color(rgb_str: str) -> str:
    """Map rgb(r, g, b) or rgba(...) to a coarse qualitative color descriptor."""
    m = re.search(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", rgb_str)
    if not m:
        return "neutral"
    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    sat = max(r, g, b) - min(r, g, b)
    if sat < 22:
        if lum < 35:
            return "near-black"
        if lum < 95:
            return "dark gray"
        if lum < 175:
            return "medium gray"
        if lum < 235:
            return "light gray"
        return "white"
    tone = "dark " if lum < 85 else ("light " if lum > 185 else "")
    if r >= g and r >= b:
        if g > 0.75 * r and b < 0.5 * r:
            hue = "yellow-gold"
        elif g > 0.45 * r and b < 0.45 * r:
            hue = "orange"
        elif b > 0.55 * r:
            hue = "magenta-purple"
        else:
            hue = "red"
    elif g >= r and g >= b:
        hue = "teal" if b > 0.7 * g else "green"
    else:
        hue = "purple" if r > 0.55 * b else "blue"
    return f"{tone}{hue}"


def rgb_to_css_coarse(rgb_str: str) -> str:
    """Coarse 16-color standard CSS keyword for uniform quantization baseline U."""
    m = re.search(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", rgb_str)
    if not m:
        return "gray"
    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    basic = {
        "black": (0, 0, 0), "white": (255, 255, 255), "gray": (128, 128, 128),
        "silver": (192, 192, 192), "navy": (0, 0, 128), "blue": (0, 0, 255),
        "teal": (0, 128, 128), "green": (0, 128, 0), "purple": (128, 0, 128),
        "maroon": (128, 0, 0), "red": (255, 0, 0), "orange": (255, 165, 0),
        "olive": (128, 128, 0), "yellow": (255, 255, 0), "darkslategray": (47, 79, 79),
        "whitesmoke": (245, 245, 245),
    }
    best = min(basic.items(), key=lambda kv: (kv[1][0] - r) ** 2 + (kv[1][1] - g) ** 2 + (kv[1][2] - b) ** 2)
    return best[0]


def px_to_type_bucket(type_str: str) -> str:
    """Convert '64px / 700' or '16px/normal 400' to semantic size+weight bucket."""
    m = re.search(r"(\d+(?:\.\d+)?)px", type_str)
    sz = float(m.group(1)) if m else 16.0
    wm = re.search(r"\b([1-9]00)\b", type_str)
    wt = int(wm.group(1)) if wm else 400
    size_lbl = "display" if sz >= 40 else ("heading" if sz >= 24 else ("subhead" if sz >= 18 else ("body" if sz >= 14 else "small")))
    wt_lbl = "bold" if wt >= 600 else "regular"
    return f"{size_lbl} {wt_lbl}"


def quantize_box(cell: str, step: int = 32) -> str:
    """Uniformly quantize 'x,y,w,h' to nearest multiple of `step` CSS px."""
    if cell in ("H", "A", "—", "="):
        return cell
    parts = cell.split(",")
    if len(parts) != 4:
        return cell
    try:
        vals = [int(round(int(p) / step) * step) for p in parts]
        return ",".join(str(v) for v in vals)
    except ValueError:
        return cell


def box_to_semantic(cell: str) -> str:
    """Reduce 'x,y,w,h' to purely semantic visibility/region label."""
    if cell in ("H", "A", "—"):
        return cell
    if cell == "=":
        return "visible"
    parts = cell.split(",")
    if len(parts) != 4:
        return "visible"
    try:
        _, y, w, h = [int(p) for p in parts]
        band = "above-fold" if y < 900 else ("mid" if y < 3000 else "lower")
        size = "wide" if w >= 700 else ("medium" if w >= 300 else "compact")
        return f"vis({band},{size})"
    except ValueError:
        return "visible"


def box_area_priority(cell1440: str) -> float:
    """Heuristic importance score for above-the-fold & large-area landmark components."""
    if cell1440 in ("H", "A", "—", "="):
        return 0.0
    parts = cell1440.split(",")
    if len(parts) != 4:
        return 0.0
    try:
        _, y, w, h = [int(p) for p in parts]
        area = max(0, w) * max(0, h)
        # Strong bonus for above-the-fold (y < 900) because pixelmatch checks viewport 0..900px
        fold_mult = 10.0 if y < 900 else (2.0 if y < 1800 else 0.5)
        return area * fold_mult
    except ValueError:
        return 0.0


def parse_page_md(md_text: str) -> dict:
    """Parse page.md sections cleanly so each attribute axis can be independently controlled."""
    lines = md_text.splitlines()
    title = lines[0] if lines else "# page"
    meta_line = lines[2] if len(lines) > 2 else ""

    sections: dict[str, list[str]] = {}
    cur = "header"
    sections[cur] = []
    for ln in lines:
        if ln.startswith("## "):
            cur = ln[3:].strip()
            sections[cur] = []
        elif ln.startswith("### "):
            cur = ln[4:].strip()
            sections[cur] = []
        else:
            sections[cur].append(ln)

    # Parse Design tokens rows
    tokens = {"Color": "", "Type": "", "Border": ""}
    for ln in sections.get("Design tokens", []):
        if ln.startswith("|Color|"):
            tokens["Color"] = ln.split("|")[2].strip()
        elif ln.startswith("|Type|"):
            tokens["Type"] = ln.split("|")[2].strip()
        elif ln.startswith("|Border|"):
            tokens["Border"] = ln.split("|")[2].strip()

    # Parse Content structure bullets
    content_lines = [ln for ln in sections.get("Content structure", []) if ln.strip().startswith("- ")]

    # Parse Components table rows: |Component|Display|Padding|Surface / Border|Type|
    comp_rows = []
    for ln in sections.get("Components", []):
        if ln.startswith("|") and not ln.startswith("|Component|") and not ln.startswith("|---"):
            cols = [c.strip() for c in ln.strip("|").split("|")]
            if len(cols) >= 5:
                comp_rows.append({
                    "component": cols[0],
                    "display": cols[1],
                    "padding": cols[2],
                    "surface": cols[3],
                    "type": cols[4],
                })

    # Parse Component layout rows: |Component|Parent|Order|1440|768|390|
    layout_rows = []
    for ln in sections.get("Component layout", []):
        if ln.startswith("|") and not ln.startswith("|Component|") and not ln.startswith("|---"):
            cols = [c.strip() for c in ln.strip("|").split("|")]
            if len(cols) >= 6:
                layout_rows.append({
                    "component": cols[0],
                    "parent": cols[1],
                    "order": cols[2],
                    "1440": cols[3],
                    "768": cols[4],
                    "390": cols[5],
                })

    return {
        "title": title,
        "meta_line": meta_line,
        "tokens": tokens,
        "content_lines": content_lines,
        "comp_rows": comp_rows,
        "layout_rows": layout_rows,
    }


def render_ablation_brief(
    parsed: dict,
    color_mode: str,   # "semantic" | "coarse" | "exact"
    geom_mode: str,    # "semantic" | "coarse" | "exact" | "adaptive"
    type_mode: str,    # "semantic" | "exact"
    adaptive_top_k: int = 14,
) -> str:
    """Re-serialize page.md with controlled attribute-level precision."""
    out = [parsed["title"], "", parsed["meta_line"], "", "## Design tokens", "", "|Group|Names and values|", "|---|---|"]

    # 1. Color token row
    raw_color = parsed["tokens"]["Color"]
    if color_mode == "exact":
        out.append(f"|Color|{raw_color}|")
    elif color_mode == "coarse":
        c_coarse = re.sub(r"rgba?\([^)]+\)", lambda m: rgb_to_css_coarse(m.group(0)), raw_color)
        out.append(f"|Color|{c_coarse}|")
    else:
        c_sem = re.sub(r"rgba?\([^)]+\)", lambda m: rgb_to_semantic_color(m.group(0)), raw_color)
        out.append(f"|Color|{c_sem}|")

    # 2. Typography token row
    raw_type = parsed["tokens"]["Type"]
    if type_mode == "exact":
        out.append(f"|Type|{raw_type}|")
    else:
        parts = [p.strip() for p in raw_type.split(";") if p.strip()]
        sem_types = sorted(set(px_to_type_bucket(p) for p in parts))
        out.append(f"|Type|System sans-serif scale: {', '.join(sem_types)}|")

    # 3. Border row
    if geom_mode == "exact" or geom_mode == "adaptive":
        if parsed["tokens"]["Border"]:
            out.append(f"|Border|{parsed['tokens']['Border']}|")
    else:
        out.append("|Border|Subtle rounded corners where appropriate|")

    # 4. Content structure (held constant as Semantic across A-E, U, G)
    out.extend(["", "## Content structure", ""])
    out.extend(parsed["content_lines"])

    # 5. Components table
    out.extend(["", "## Components", ""])
    if geom_mode == "exact":
        out.extend(["|Component|Display|Padding|Surface / Border|Type|", "|---|---|---|---|---|"])
    elif geom_mode == "coarse":
        out.extend(["|Component|Display|Padding|Surface / Border|Type|", "|---|---|---|---|---|"])
    else:
        out.extend(["|Component|Surface / Border|Type|", "|---|---|---|"])

    for r in parsed["comp_rows"]:
        surf = r["surface"]
        if color_mode == "semantic":
            surf = re.sub(r"rgba?\([^)]+\)", lambda m: rgb_to_semantic_color(m.group(0)), surf)
        elif color_mode == "coarse":
            surf = re.sub(r"rgba?\([^)]+\)", lambda m: rgb_to_css_coarse(m.group(0)), surf)

        tp = r["type"] if type_mode == "exact" else px_to_type_bucket(r["type"])

        if geom_mode == "exact":
            out.append(f"|{r['component']}|{r['display']}|{r['padding']}|{surf}|{tp}|")
        elif geom_mode == "coarse":
            pad = "none" if r["padding"] == "0px" else "spaced"
            out.append(f"|{r['component']}|{r['display']}|{pad}|{surf}|{tp}|")
        else:
            out.append(f"|{r['component']}|{surf}|{tp}|")

    # 6. Responsive Component Layout table
    out.extend(["", "## Responsive design", "", "Observed at 1440, 768, and 390 × 900 CSS px.", "", "### Component layout", ""])
    if geom_mode == "exact":
        out.append("Document x,y,w,h in rounded CSS px. H hidden, A absent, — unavailable, = previous box.")
    elif geom_mode == "coarse":
        out.append("Document x,y,w,h quantized to 32px grid. H hidden, A absent, — unavailable, = previous box.")
    elif geom_mode == "adaptive":
        out.append("High-impact landmarks use exact x,y,w,h in CSS px; minor/below-fold elements use semantic visibility.")
    else:
        out.append("Semantic hierarchy, sibling order, and qualitative visibility/region only (no pixel coordinates).")

    out.extend(["", "|Component|Parent|Order|1440|768|390|", "|---|---|---|---|---|---|"])

    # Determine top-k exact landmarks for adaptive mode
    exact_set: set[str] = set()
    if geom_mode == "adaptive":
        ranked = sorted(parsed["layout_rows"], key=lambda row: box_area_priority(row["1440"]), reverse=True)
        exact_set = {row["component"] for row in ranked[:adaptive_top_k]}

    for r in parsed["layout_rows"]:
        if geom_mode == "exact" or (geom_mode == "adaptive" and r["component"] in exact_set):
            c1440, c768, c390 = r["1440"], r["768"], r["390"]
        elif geom_mode == "coarse":
            c1440 = quantize_box(r["1440"], 32)
            c768 = quantize_box(r["768"], 32)
            c390 = quantize_box(r["390"], 32)
        else:
            c1440 = box_to_semantic(r["1440"])
            c768 = box_to_semantic(r["768"])
            c390 = box_to_semantic(r["390"])
        out.append(f"|{r['component']}|{r['parent']}|{r['order']}|{c1440}|{c768}|{c390}|")

    return "\n".join(out) + "\n"


def choose_adaptive_k(parsed: dict, target_tokens: int, color_mode: str, type_mode: str) -> int:
    """Pick the largest k (number of exact-geometry landmarks) whose brief fits <= target_tokens."""
    best_k = 0
    for k in range(len(parsed["layout_rows"]), -1, -1):
        txt = render_ablation_brief(parsed, color_mode=color_mode, geom_mode="adaptive", type_mode=type_mode, adaptive_top_k=k)
        if len(ENC.encode(txt)) <= target_tokens:
            best_k = k
            break
    return best_k


def build_prompt(pid: str, cond: str, manifest_entry: dict, adaptive_color: str = "exact", adaptive_type: str = "exact") -> tuple[str, int]:
    pdir = CORPUS_DIR / pid
    src_dir = pdir / "source"
    comps = Path(manifest_entry["componentsFile"]).read_text(encoding="utf-8").strip()

    if cond == "F_full_raw":
        meas = (src_dir / "measurements.json").read_text(encoding="utf-8").strip()
        outline = (pdir / "text-outline.json").read_text(encoding="utf-8").strip()
        prompt = (
            f"{COMMON_RULES}\n"
            f"## Required selector contract (`components.json`)\n```json\n{comps}\n```\n\n"
            f"## Observed visible text outline\n```json\n{outline}\n```\n\n"
            f"## Raw multi-viewport measurements (`measurements.json`)\n```json\n{meas}\n```\n"
        )
        return prompt, len(ENC.encode(meas)) + len(ENC.encode(outline))

    page_md = (pdir / "page.md").read_text(encoding="utf-8")
    parsed = parse_page_md(page_md)

    if cond == "A_all_semantic":
        brief = render_ablation_brief(parsed, "semantic", "semantic", "semantic")
    elif cond == "B_exact_color":
        brief = render_ablation_brief(parsed, "exact", "semantic", "semantic")
    elif cond == "C_exact_geom":
        brief = render_ablation_brief(parsed, "semantic", "exact", "semantic")
    elif cond == "D_color_geom":
        brief = render_ablation_brief(parsed, "exact", "exact", "semantic")
    elif cond == "E_color_geom_type":
        brief = render_ablation_brief(parsed, "exact", "exact", "exact")
    elif cond == "U_uniform_budget":
        brief = render_ablation_brief(parsed, "coarse", "coarse", "semantic")
    elif cond == "G_adaptive_budget":
        u_brief = render_ablation_brief(parsed, "coarse", "coarse", "semantic")
        target_tok = len(ENC.encode(u_brief))
        k = choose_adaptive_k(parsed, target_tok, adaptive_color, adaptive_type)
        brief = render_ablation_brief(parsed, adaptive_color, "adaptive", adaptive_type, adaptive_top_k=k)
    else:
        raise ValueError(f"Unknown condition: {cond}")

    prompt = (
        f"{COMMON_RULES}\n"
        f"## Required selector contract (`components.json`)\n```json\n{comps}\n```\n\n"
        f"## Design specification\n```markdown\n{brief}\n```\n"
    )
    return prompt, len(ENC.encode(brief))


def score_color_fidelity(source_dir: Path, proto_dir: Path) -> dict:
    """Compute mean RGB palette correlation and CIELAB mean Delta-E across 1440/768/390 screenshots."""
    corrs, des = [], []
    for w in (1440, 768, 390):
        rp = source_dir / f"{w}.png"
        gp = proto_dir / f"{w}.png"
        if not rp.exists() or not gp.exists():
            continue
        ref = np.asarray(Image.open(rp).convert("RGB").resize((360, 225), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        gen = np.asarray(Image.open(gp).convert("RGB").resize((360, 225), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
        ch_c = []
        for ch in range(3):
            h1, _ = np.histogram(ref[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
            h2, _ = np.histogram(gen[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
            c = np.corrcoef(h1, h2)[0, 1]
            ch_c.append(0.0 if np.isnan(c) else float(c))
        corrs.append(float(np.mean(ch_c)))
        rlab = rgb2lab(ref)
        glab = rgb2lab(gen)
        des.append(float(np.linalg.norm(rlab.mean(axis=(0, 1)) - glab.mean(axis=(0, 1)))))
    return {
        "mean_palette_corr": round(float(np.mean(corrs)), 4) if corrs else 0.0,
        "mean_lab_de": round(float(np.mean(des)), 2) if des else 100.0,
    }


def call_openai(key: str, prompt: str) -> tuple[dict, float]:
    hdr = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    body = json.dumps({
        "model": MODEL,
        "input": prompt,
        "max_output_tokens": 8000,
        "reasoning": {"effort": "low"},
    }).encode("utf-8")
    t0 = time.perf_counter()
    req = urllib.request.Request("https://api.openai.com/v1/responses", data=body, headers=hdr)
    res = json.loads(urllib.request.urlopen(req, timeout=240).read().decode("utf-8"))
    return res, time.perf_counter() - t0


def extract_response_text(res: dict) -> str:
    if res.get("output_text"):
        return res["output_text"]
    parts = []
    for item in res.get("output") or []:
        for c in item.get("content") or []:
            if c.get("text"):
                parts.append(c["text"])
    return "\n".join(parts)


def select_12_pages() -> list[dict]:
    plan = json.loads((DATA_DIR / "study2_30page_plan.json").read_text(encoding="utf-8"))
    selected = []
    for cat in ["SaaS", "Fortune 500"]:
        grp = [p for p in plan if p["category"] == cat and p["assets_ready"]]
        idxs = [int(round(i * (len(grp) - 1) / 5)) for i in range(6)]
        for idx in idxs:
            selected.append(grp[idx])
    return selected


def paired_test(a: np.ndarray, b: np.ndarray) -> dict:
    diff = b - a
    _, t_p = stats.ttest_rel(a, b)
    try:
        _, w_p = stats.wilcoxon(a, b, alternative="two-sided")
    except ValueError:
        w_p = 1.0
    sd = float(diff.std(ddof=1)) if len(diff) > 1 else 0.0
    dz = float(diff.mean() / sd) if sd > 0 else 0.0
    return {
        "n": int(len(a)),
        "mean_a": round(float(a.mean()), 4),
        "mean_b": round(float(b.mean()), 4),
        "delta": round(float(diff.mean()), 4),
        "wins_b": int(np.sum(diff > 0)),
        "paired_t_p": float(f"{t_p:.6g}"),
        "wilcoxon_p": float(f"{w_p:.6g}"),
        "cohens_dz": round(dz, 3),
    }


def build_figure(stats_out: dict):
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.6), dpi=300)
    conds_rd = STAGE1_CONDITIONS
    short = {
        "A_all_semantic": "A\nAll Sem.",
        "B_exact_color": "B\n+Color",
        "C_exact_geom": "C\n+Geom",
        "D_color_geom": "D\n+Col+Geo",
        "E_color_geom_type": "E\n+Type\n(page.md)",
        "F_full_raw": "F\nFull JSON",
        "U_uniform_budget": "U\nUniform",
        "G_adaptive_budget": "G\nAdaptive",
    }

    # Panel A: Rate-Distortion Curve (Brief tokens log scale vs Pixel Similarity)
    ax = axes[0]
    for c in conds_rd:
        m = stats_out["condition_means"][c]
        ax.scatter(m["brief_tokens_o200k"], m["mean_pixel_similarity_pct"], s=85, zorder=4, color="#2563eb")
        ax.annotate(short[c].replace("\n", " "), (m["brief_tokens_o200k"], m["mean_pixel_similarity_pct"]),
                    textcoords="offset points", xytext=(6, 4), fontsize=7.5)
    # Highlight U vs G
    mu = stats_out["condition_means"]["U_uniform_budget"]
    mg = stats_out["condition_means"]["G_adaptive_budget"]
    ax.scatter(mu["brief_tokens_o200k"], mu["mean_pixel_similarity_pct"], s=110, marker="s", color="#dc2626", label="U (Uniform)", zorder=5)
    ax.scatter(mg["brief_tokens_o200k"], mg["mean_pixel_similarity_pct"], s=130, marker="*", color="#16a34a", label="G (Adaptive)", zorder=6)
    ax.set_xscale("log")
    ax.set_xlabel("Specification Tokens (o200k, log scale)", fontsize=9.5)
    ax.set_ylabel("Pixel Similarity % (↑)", fontsize=9.5)
    ax.set_title("A. Rate–Distortion Plane (Pixel Fidelity)", fontsize=10, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(frameon=False, fontsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Panel B: Empirical Marginal Priority P_i (Delta Fidelity per 100 tokens)
    ax = axes[1]
    pri = stats_out["marginal_priorities_per_100tok"]
    names = ["Color\n(A→B)", "Typography\n(D→E)", "Geometry\n(A→C)"]
    vals_pix = [pri["color"]["pixel_sim_per_100tok"], pri["typography"]["pixel_sim_per_100tok"], pri["geometry"]["pixel_sim_per_100tok"]]
    vals_geo = [pri["color"]["box_pass_per_100tok"], pri["typography"]["box_pass_per_100tok"], pri["geometry"]["box_pass_per_100tok"]]
    x = np.arange(3)
    w = 0.35
    ax.bar(x - w / 2, vals_pix, w, label="ΔPixel Sim / 100 tok", color="#2563eb")
    ax.bar(x + w / 2, vals_geo, w, label="ΔBox Pass / 100 tok", color="#0ea5e9")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=9)
    ax.set_ylabel("Marginal Gain per +100 Tokens (pp)", fontsize=9.5)
    ax.set_title("B. Empirical Priority $P_i = \\Delta D_i / \\Delta T_i$", fontsize=10, fontweight="bold")
    ax.legend(frameon=False, fontsize=8)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Panel C: Matched-Budget Allocation Test (U_uniform vs G_adaptive)
    ax = axes[2]
    metrics_c = [
        ("Pixel Sim %", mu["mean_pixel_similarity_pct"], mg["mean_pixel_similarity_pct"]),
        ("Box Pass %", mu["component_pass_rate_pct"], mg["component_pass_rate_pct"]),
        ("Palette Corr ×100", mu["mean_palette_corr"] * 100, mg["mean_palette_corr"] * 100),
    ]
    x = np.arange(len(metrics_c))
    ax.bar(x - w / 2, [m[1] for m in metrics_c], w, label=f"U Uniform ({mu['brief_tokens_o200k']:.0f} tok)", color="#dc2626", alpha=0.85)
    ax.bar(x + w / 2, [m[2] for m in metrics_c], w, label=f"G Adaptive ({mg['brief_tokens_o200k']:.0f} tok)", color="#16a34a", alpha=0.9)
    for i, (_, vu, vg) in enumerate(metrics_c):
        ax.text(i - w / 2, vu + 1.2, f"{vu:.1f}", ha="center", fontsize=8, color="#dc2626", fontweight="bold")
        ax.text(i + w / 2, vg + 1.2, f"{vg:.1f}", ha="center", fontsize=8, color="#16a34a", fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([m[0] for m in metrics_c], fontsize=8.8)
    ax.set_ylabel("Score (0–100, ↑ better)", fontsize=9.5)
    ax.set_title("C. Matched-Budget Test: Uniform vs. Adaptive", fontsize=10, fontweight="bold")
    ax.set_ylim(0, 108)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.suptitle("Study 4 — Webpage Attribute-Level Precision Allocation (N=12 Stratified Pages, gpt-6.2-sol)", fontsize=11, fontweight="bold", y=1.02)
    plt.tight_layout()
    out_png = FIG_DIR / "fig_study4_precision_ablation.png"
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved figure: {out_png}", flush=True)


def main():
    key = load_key()
    pages = select_12_pages()
    manifest = {e["id"]: e for e in json.loads((CORPUS_DIR / "manifest.json").read_text(encoding="utf-8"))}

    out_file = DATA_DIR / "study4_precision_ablation_results.json"
    results = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else []
    done = {(r["page"], r["condition"]) for r in results}

    print(f"Study 4: {len(pages)} stratified pages ({[p['id'] for p in pages]})", flush=True)

    def run_jobs(cond_list: list[str], stage_name: str):
        jobs = [(p["id"], c) for p in pages for c in cond_list if (p["id"], c) not in done]
        print(f"=== {stage_name}: {len(jobs)} jobs to run (already done: {len(done)}) ===", flush=True)

        def run_one(job):
            pid, cond = job
            entry = manifest[pid]
            prompt, brief_tok = build_prompt(pid, cond, entry)
            res, wall_s = call_openai(key, prompt)
            html = extract_html(extract_response_text(res))

            rdir = OUT_DIR / pid / cond
            rdir.mkdir(parents=True, exist_ok=True)
            html_path = rdir / "index.html"
            html_path.write_text(html, encoding="utf-8")

            ev = evaluate_html(html_path, Path(entry["componentsFile"]), Path(entry["sourceDir"]), rdir / "proto")
            col = score_color_fidelity(Path(entry["sourceDir"]), rdir / "proto") if ev.get("layout_ok") else {"mean_palette_corr": 0.0, "mean_lab_de": 100.0}
            usage = res.get("usage") or {}
            rec = {
                "model": MODEL,
                "page": pid,
                "category": entry.get("category", ""),
                "condition": cond,
                "brief_tokens_o200k": brief_tok,
                "prompt_tokens_o200k": len(ENC.encode(prompt)),
                "api_input_tokens": usage.get("input_tokens"),
                "api_output_tokens": usage.get("output_tokens"),
                "wall_time_s": round(wall_s, 3),
                "layout_ok": ev.get("layout_ok", False),
                "component_pass_rate_pct": ev.get("component_pass_rate_pct", 0.0),
                "mean_pixel_diff_pct": ev.get("mean_pixel_diff_pct", 100.0),
                "mean_pixel_similarity_pct": ev.get("mean_pixel_similarity_pct", 0.0),
                **col,
            }
            with LOCK:
                results.append(rec)
                done.add((pid, cond))
                out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
                print(
                    f"[{len(results):>2}/96] {pid:<14} {cond:<18} {wall_s:>5.1f}s | "
                    f"brief={brief_tok:>5} | ok={int(rec['layout_ok'])} | "
                    f"pix={rec['mean_pixel_similarity_pct']:>5.1f}% | box={rec['component_pass_rate_pct']:>5.1f}% | "
                    f"pal={rec['mean_palette_corr']:.3f} | dE={rec['mean_lab_de']:>4.1f}",
                    flush=True,
                )
            return rec

        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = [ex.submit(run_one, j) for j in jobs]
            for fut in as_completed(futs):
                try:
                    fut.result()
                except Exception as e:
                    print(f"[ERR] {e}", flush=True)

    run_jobs(STAGE1_CONDITIONS, "Stage 1 (Factorial A-F)")
    run_jobs(STAGE2_CONDITIONS, "Stage 2 (Matched-Budget U vs G)")

    # Aggregate statistics
    by_key = {(r["page"], r["condition"]): r for r in results}
    pids = [p["id"] for p in pages]
    metrics = [
        "brief_tokens_o200k", "prompt_tokens_o200k", "wall_time_s",
        "mean_pixel_similarity_pct", "component_pass_rate_pct",
        "mean_palette_corr", "mean_lab_de",
    ]
    cond_means = {}
    for c in ALL_CONDITIONS:
        rows = [by_key[(pid, c)] for pid in pids if (pid, c) in by_key]
        cond_means[c] = {m: round(float(np.mean([r[m] for r in rows])), 4) for m in metrics}
        cond_means[c]["valid_rate_pct"] = round(100.0 * sum(1 for r in rows if r["layout_ok"]) / max(len(rows), 1), 1)
        cond_means[c]["n"] = len(rows)

    def calc_priority(c_from: str, c_to: str) -> dict:
        dt = cond_means[c_to]["brief_tokens_o200k"] - cond_means[c_from]["brief_tokens_o200k"]
        dpix = cond_means[c_to]["mean_pixel_similarity_pct"] - cond_means[c_from]["mean_pixel_similarity_pct"]
        dbox = cond_means[c_to]["component_pass_rate_pct"] - cond_means[c_from]["component_pass_rate_pct"]
        dpal = cond_means[c_to]["mean_palette_corr"] - cond_means[c_from]["mean_palette_corr"]
        return {
            "delta_brief_tokens": round(dt, 2),
            "delta_pixel_sim_pp": round(dpix, 3),
            "delta_box_pass_pp": round(dbox, 3),
            "delta_palette_corr": round(dpal, 4),
            "pixel_sim_per_100tok": round(100.0 * dpix / dt, 4) if dt != 0 else 0.0,
            "box_pass_per_100tok": round(100.0 * dbox / dt, 4) if dt != 0 else 0.0,
            "palette_corr_per_100tok": round(100.0 * dpal / dt, 4) if dt != 0 else 0.0,
        }

    priorities = {
        "color": calc_priority("A_all_semantic", "B_exact_color"),
        "geometry": calc_priority("A_all_semantic", "C_exact_geom"),
        "typography": calc_priority("D_color_geom", "E_color_geom_type"),
    }

    contrast_specs = [
        ("A_to_B_color", "A_all_semantic", "B_exact_color"),
        ("A_to_C_geometry", "A_all_semantic", "C_exact_geom"),
        ("D_to_E_typography", "D_color_geom", "E_color_geom_type"),
        ("A_to_E_structured", "A_all_semantic", "E_color_geom_type"),
        ("E_to_F_raw_json", "E_color_geom_type", "F_full_raw"),
        ("U_to_G_adaptive_vs_uniform", "U_uniform_budget", "G_adaptive_budget"),
    ]
    contrasts = {}
    for name, ca, cb in contrast_specs:
        common = [pid for pid in pids if (pid, ca) in by_key and (pid, cb) in by_key]
        contrasts[name] = {}
        for m in metrics:
            a = np.array([by_key[(pid, ca)][m] for pid in common], dtype=float)
            b = np.array([by_key[(pid, cb)][m] for pid in common], dtype=float)
            contrasts[name][m] = paired_test(a, b)

    stats_out = {
        "model": MODEL,
        "n_pages": len(pids),
        "pages": pids,
        "condition_means": cond_means,
        "marginal_priorities_per_100tok": priorities,
        "contrasts": contrasts,
    }
    stats_file = DATA_DIR / "study4_precision_ablation_stats.json"
    stats_file.write_text(json.dumps(stats_out, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved stats: {stats_file}", flush=True)

    build_figure(stats_out)

    print("\n=== STUDY 4 CONDITION MEANS (N=12 PAGES) ===")
    for c in ALL_CONDITIONS:
        m = cond_means[c]
        print(
            f"{c:<20} | brief={m['brief_tokens_o200k']:>7.1f} | valid={m['valid_rate_pct']:>5.1f}% | "
            f"pix={m['mean_pixel_similarity_pct']:>5.2f}% | box={m['component_pass_rate_pct']:>5.2f}% | "
            f"pal={m['mean_palette_corr']:.3f} | dE={m['mean_lab_de']:>4.1f} | t={m['wall_time_s']:>5.1f}s"
        )
    print("\n=== EMPIRICAL PRIORITIES P_i (PER +100 TOKENS) ===")
    for k, v in priorities.items():
        print(f"  {k:<12}: dTok={v['delta_brief_tokens']:+7.1f} | dPix/100tok={v['pixel_sim_per_100tok']:+.3f} | dBox/100tok={v['box_pass_per_100tok']:+.3f} | dPal/100tok={v['palette_corr_per_100tok']:+.4f}")
    ug = contrasts["U_to_G_adaptive_vs_uniform"]
    print("\n=== MATCHED-BUDGET TEST: U_uniform vs G_adaptive ===")
    print(
        f"  Brief tokens: {ug['brief_tokens_o200k']['mean_a']:.1f} -> {ug['brief_tokens_o200k']['mean_b']:.1f} | "
        f"Pixel Sim: {ug['mean_pixel_similarity_pct']['mean_a']:.2f}% -> {ug['mean_pixel_similarity_pct']['mean_b']:.2f}% (W p={ug['mean_pixel_similarity_pct']['wilcoxon_p']}) | "
        f"Box Pass: {ug['component_pass_rate_pct']['mean_a']:.2f}% -> {ug['component_pass_rate_pct']['mean_b']:.2f}% (W p={ug['component_pass_rate_pct']['wilcoxon_p']}) | "
        f"Palette: {ug['mean_palette_corr']['mean_a']:.3f} -> {ug['mean_palette_corr']['mean_b']:.3f} (W p={ug['mean_palette_corr']['wilcoxon_p']})"
    )


if __name__ == "__main__":
    main()
