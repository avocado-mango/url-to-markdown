"""
4-Level Painting Color Disentanglement Experiment:
Separates representation syntax (CSS name vs. equivalent hex) from numerical precision
(CSS3-quantized color vs. exact reference-sampled hex) across 10 world-famous paintings
on gpt-6.2-sol and gpt-6.3-astra (10 paintings x 4 conditions x 2 models = 80 runs).

Conditions (all other template fields held 100% identical):
  C1_qualitative : Qualitative art-historical pigment description (e.g., "Warm ochre, umber...")
  C2_css_name    : Nearest W3C CSS3 named color (by CIELAB Delta-E) + area %
  C3_css_hex     : EXACT SAME 6 RGB colors as C2_css_name, written in #rrggbb hex + area %
  C4_sampled_hex : Exact reference-sampled dominant 24-bit hex colors + area %

Planned orthogonal contrasts:
  C1 -> C2 : Qualitative prose -> Deterministic discrete color tokens + area %
  C2 -> C3 : PURE SYNTAX (identical RGB information; CSS name vs. #rrggbb)
  C3 -> C4 : PURE NUMERICAL PRECISION (identical #rrggbb syntax; CSS3 quantization vs. exact RGB)

Run with:
  uv run --no-project --with pillow --with numpy --with scipy --with scikit-image --with matplotlib --with tiktoken research/scripts/run_color_disentanglement.py
"""
from __future__ import annotations

import json
import re
import subprocess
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
from skimage.metrics import structural_similarity as ssim
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
PDIR = ROOT / "research" / "paintings"
BRIEF_DIR = PDIR / "briefs"
PROMPT_DIR = PDIR / "prompts_color_disentangle"
OUT_DIR = PDIR / "generated_color_disentangle"
DATA_DIR = ROOT / "research" / "data"
FIG_DIR = ROOT / "research" / "figures"
RENDER_HELPER = ROOT / "research" / "scripts" / "render_painting_html.mjs"

PROMPT_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

ENC = tiktoken.get_encoding("o200k_base")
LOCK = threading.Lock()

# Full W3C CSS Color Module Level 3 named colors (147 unique names, gray/grey deduplicated)
CSS3_COLORS: dict[str, str] = {
    "aliceblue": "#f0f8ff", "antiquewhite": "#faebd7", "aqua": "#00ffff", "aquamarine": "#7fffd4",
    "azure": "#f0ffff", "beige": "#f5f5dc", "bisque": "#ffe4c4", "black": "#000000",
    "blanchedalmond": "#ffebcd", "blue": "#0000ff", "blueviolet": "#8a2be2", "brown": "#a52a2a",
    "burlywood": "#deb887", "cadetblue": "#5f9ea0", "chartreuse": "#7fff00", "chocolate": "#d2691e",
    "coral": "#ff7f50", "cornflowerblue": "#6495ed", "cornsilk": "#fff8dc", "crimson": "#dc143c",
    "cyan": "#00ffff", "darkblue": "#00008b", "darkcyan": "#008b8b", "darkgoldenrod": "#b8860b",
    "darkgray": "#a9a9a9", "darkgreen": "#006400", "darkkhaki": "#bdb76b", "darkmagenta": "#8b008b",
    "darkolivegreen": "#556b2f", "darkorange": "#ff8c00", "darkorchid": "#9932cc", "darkred": "#8b0000",
    "darksalmon": "#e9967a", "darkseagreen": "#8fbc8f", "darkslateblue": "#483d8b", "darkslategray": "#2f4f4f",
    "darkturquoise": "#00ced1", "darkviolet": "#9400d3", "deeppink": "#ff1493", "deepskyblue": "#00bfff",
    "dimgray": "#696969", "dodgerblue": "#1e90ff", "firebrick": "#b22222", "floralwhite": "#fffaf0",
    "forestgreen": "#228b22", "fuchsia": "#ff00ff", "gainsboro": "#dcdcdc", "ghostwhite": "#f8f8ff",
    "gold": "#ffd700", "goldenrod": "#daa520", "gray": "#808080", "green": "#008000",
    "greenyellow": "#adff2f", "honeydew": "#f0fff0", "hotpink": "#ff69b4", "indianred": "#cd5c5c",
    "indigo": "#4b0082", "ivory": "#fffff0", "khaki": "#f0e68c", "lavender": "#e6e6fa",
    "lavenderblush": "#fff0f5", "lawngreen": "#7cfc00", "lemonchiffon": "#fffacd", "lightblue": "#add8e6",
    "lightcoral": "#f08080", "lightcyan": "#e0ffff", "lightgoldenrodyellow": "#fafad2", "lightgray": "#d3d3d3",
    "lightgreen": "#90ee90", "lightpink": "#ffb6c1", "lightsalmon": "#ffa07a", "lightseagreen": "#20b2aa",
    "lightskyblue": "#87cefa", "lightslategray": "#778899", "lightsteelblue": "#b0c4de", "lightyellow": "#ffffe0",
    "lime": "#00ff00", "limegreen": "#32cd32", "linen": "#faf0e6", "magenta": "#ff00ff",
    "maroon": "#800000", "mediumaquamarine": "#66cdaa", "mediumblue": "#0000cd", "mediumorchid": "#ba55d3",
    "mediumpurple": "#9370db", "mediumseagreen": "#3cb371", "mediumslateblue": "#7b68ee", "mediumspringgreen": "#00fa9a",
    "mediumturquoise": "#48d1cc", "mediumvioletred": "#c71585", "midnightblue": "#191970", "mintcream": "#f5fffa",
    "mistyrose": "#ffe4e1", "moccasin": "#ffe4b5", "navajowhite": "#ffdead", "navy": "#000080",
    "oldlace": "#fdf5e6", "olive": "#808000", "olivedrab": "#6b8e23", "orange": "#ffa500",
    "orangered": "#ff4500", "orchid": "#da70d6", "palegoldenrod": "#eee8aa", "palegreen": "#98fb98",
    "paleturquoise": "#afeeee", "palevioletred": "#db7093", "papayawhip": "#ffefd5", "peachpuff": "#ffdab9",
    "peru": "#cd853f", "pink": "#ffc0cb", "plum": "#dda0dd", "powderblue": "#b0e0e6",
    "purple": "#800080", "rebeccapurple": "#663399", "red": "#ff0000", "rosybrown": "#bc8f8f",
    "royalblue": "#4169e1", "saddlebrown": "#8b4513", "salmon": "#fa8072", "sandybrown": "#f4a460",
    "seagreen": "#2e8b57", "seashell": "#fff5ee", "sienna": "#a0522d", "silver": "#c0c0c0",
    "skyblue": "#87ceeb", "slateblue": "#6a5acd", "slategray": "#708090", "snow": "#fffafa",
    "springgreen": "#00ff7f", "steelblue": "#4682b4", "tan": "#d2b48c", "teal": "#008080",
    "thistle": "#d8bfd8", "tomato": "#ff6347", "turquoise": "#40e0d0", "violet": "#ee82ee",
    "wheat": "#f5deb3", "white": "#ffffff", "whitesmoke": "#f5f5f5", "yellow": "#ffff00",
    "yellowgreen": "#9acd32",
}

CONDITIONS = ["C1_qualitative", "C2_css_name", "C3_css_hex", "C4_sampled_hex"]
MODELS = ["gpt-6.2-sol", "gpt-6.3-astra"]


def hex_to_rgb01(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float64) / 255.0


# Precompute CSS3 Lab coordinates
CSS3_NAMES = list(CSS3_COLORS.keys())
CSS3_RGB = np.array([hex_to_rgb01(CSS3_COLORS[n]) for n in CSS3_NAMES], dtype=np.float64)
CSS3_LAB = rgb2lab(CSS3_RGB.reshape(-1, 1, 3)).reshape(-1, 3)


def nearest_css3(hex_code: str) -> tuple[str, str, float]:
    """Return (css_name, css_hex, delta_e76) for the perceptually nearest W3C CSS3 color."""
    rgb = hex_to_rgb01(hex_code).reshape(1, 1, 3)
    lab = rgb2lab(rgb).reshape(3)
    dists = np.linalg.norm(CSS3_LAB - lab, axis=1)
    idx = int(np.argmin(dists))
    name = CSS3_NAMES[idx]
    return name, CSS3_COLORS[name], float(dists[idx])


def load_key() -> str:
    env_path = ROOT / ".env"
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENAI_API_KEY="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise RuntimeError("OPENAI_API_KEY not found in .env")


def build_prompts(meta: list[dict]) -> dict[str, dict]:
    """Generate 4 strictly controlled prompts per painting and return mapping metadata."""
    mapping_report: dict[str, dict] = {}
    for item in meta:
        slug, w, h = item["id"], item["width"], item["height"]
        base_brief = (BRIEF_DIR / f"{slug}.md").read_text(encoding="utf-8")

        mapped = []
        for hex_code, pct in item["hex_palette"]:
            cname, chex, de = nearest_css3(hex_code)
            mapped.append({
                "sampled_hex": hex_code,
                "area_pct": pct,
                "css_name": cname,
                "css_hex": chex,
                "delta_e76": round(de, 2),
            })

        mean_de = float(np.mean([m["delta_e76"] for m in mapped]))
        weighted_de = float(sum(m["delta_e76"] * m["area_pct"] for m in mapped) / sum(m["area_pct"] for m in mapped))

        css_name_str = ", ".join(f"{m['css_name']} ({m['area_pct']}%)" for m in mapped)
        css_hex_str = ", ".join(f"{m['css_hex']} ({m['area_pct']}%)" for m in mapped)
        sampled_hex_str = ", ".join(f"{m['sampled_hex']} ({m['area_pct']}%)" for m in mapped)

        # Replace ONLY the "- **Palette:** ..." line so all other lines are byte-identical
        def replace_palette_line(brief: str, new_line: str) -> str:
            out, n = re.subn(r"^- \*\*Palette:\*\*.*$", new_line, brief, flags=re.MULTILINE)
            if n != 1:
                raise RuntimeError(f"Expected 1 Palette line in {slug}.md, found {n}")
            return out

        briefs = {
            "C1_qualitative": base_brief,
            "C2_css_name": replace_palette_line(base_brief, f"- **Palette:** {css_name_str}"),
            "C3_css_hex": replace_palette_line(base_brief, f"- **Palette:** {css_hex_str}"),
            "C4_sampled_hex": replace_palette_line(base_brief, f"- **Palette:** {sampled_hex_str}"),
        }

        header = (
            f"You are an expert fine-art illustrator and SVG/CSS artist. Create a single self-contained offline HTML5 file "
            f"(`<!doctype html>`) whose viewport (`{w}x{h}px`, zero body margin, overflow hidden) renders a rich, layered "
            f"SVG + CSS painting faithfully mimicking the artwork described below. Use rich SVG gradients, shapes, paths, "
            f"lighting, shadows, and composition matching the exact perspective, horizon, staging, and specified color palette. "
            f"Write ONLY the raw HTML starting with `<!doctype html>` (no markdown fences).\n\n"
            f"Recreate/mimic this famous painting faithfully as a high-resolution fine-art painting strictly following this "
            f"structured paintings_template.md specification and its color palette.\n\n"
        )

        tok_counts = {}
        for cond, btxt in briefs.items():
            full_prompt = header + btxt
            (PROMPT_DIR / f"{slug}_{cond}.txt").write_text(full_prompt, encoding="utf-8")
            tok_counts[cond] = len(ENC.encode(full_prompt))

        mapping_report[slug] = {
            "width": w,
            "height": h,
            "mean_delta_e76": round(mean_de, 2),
            "area_weighted_delta_e76": round(weighted_de, 2),
            "colors": mapped,
            "prompt_tokens_o200k": tok_counts,
        }
    return mapping_report


def extract_html(text: str) -> str:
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


def extract_response_text(res: dict) -> str:
    if res.get("output_text"):
        return res["output_text"]
    parts = []
    for item in res.get("output") or []:
        for c in item.get("content") or []:
            if c.get("text"):
                parts.append(c["text"])
    return "\n".join(parts)


def score_pair(ref_path: Path, gen_path: Path) -> dict:
    ref = Image.open(ref_path).convert("RGB")
    gen = Image.open(gen_path).convert("RGB")
    w, h = 512, max(128, int(round(512 * ref.height / ref.width)))
    ref_r = np.asarray(ref.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    gen_r = np.asarray(gen.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

    ssim_val = float(ssim(ref_r, gen_r, channel_axis=2, data_range=1.0))

    # RGB 16-bin histogram Pearson correlation + Wasserstein distance (EMD)
    corrs = []
    emds = []
    bin_centers = (np.arange(16) + 0.5) / 16.0
    for ch in range(3):
        h1, _ = np.histogram(ref_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        h2, _ = np.histogram(gen_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        c = np.corrcoef(h1, h2)[0, 1]
        corrs.append(0.0 if np.isnan(c) else float(c))
        p1 = h1 / max(h1.sum(), 1e-9)
        p2 = h2 / max(h2.sum(), 1e-9)
        emds.append(float(stats.wasserstein_distance(bin_centers, bin_centers, p1, p2)))
    palette_corr = float(np.mean(corrs))
    palette_emd = float(np.mean(emds))

    # Perceptual CIELAB channel mean difference (Delta-E of global mean color) + Lab histogram corr
    ref_lab = rgb2lab(ref_r)
    gen_lab = rgb2lab(gen_r)
    lab_mean_de = float(np.linalg.norm(ref_lab.mean(axis=(0, 1)) - gen_lab.mean(axis=(0, 1))))

    g1 = np.asarray(ref.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    g2 = np.asarray(gen.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    denom = float(np.linalg.norm(g1) * np.linalg.norm(g2))
    comp_cos = float(np.dot(g1, g2) / denom) if denom > 0 else 0.0

    return {
        "ssim": round(ssim_val, 4),
        "palette_corr": round(palette_corr, 4),
        "palette_emd": round(palette_emd, 4),
        "lab_mean_de": round(lab_mean_de, 2),
        "compositional_cosine": round(comp_cos, 4),
    }


def call_responses(key: str, model: str, prompt: str) -> tuple[dict, float]:
    hdr = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    concise_prompt = prompt + "\nKeep the SVG clean and compact (under 140 SVG elements, under 4000 tokens)."
    body = json.dumps({
        "model": model,
        "input": concise_prompt,
        "max_output_tokens": 5500,
        "reasoning": {"effort": "low"},
    }).encode("utf-8")
    t0 = time.perf_counter()
    req = urllib.request.Request("https://api.openai.com/v1/responses", data=body, headers=hdr)
    res = json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8"))
    return res, time.perf_counter() - t0


def paired_contrast(a: np.ndarray, b: np.ndarray) -> dict:
    diff = b - a
    t_s, t_p = stats.ttest_rel(a, b)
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


def build_figure(stats_summary: dict):
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.3), dpi=300)
    labels = ["C1\nQualitative\n(prose)", "C2\nCSS Name\n(e.g. peru)", "C3\nCSS Hex\n(same RGB)", "C4\nSampled Hex\n(exact RGB)"]
    x = np.arange(len(CONDITIONS))
    colors = {"gpt-6.2-sol": "#2563eb", "gpt-6.3-astra": "#dc2626"}
    markers = {"gpt-6.2-sol": "o", "gpt-6.3-astra": "s"}

    metrics = [
        ("palette_corr", "RGB Palette Correlation (↑)", "A. Palette Fidelity Across 4 Color Levels"),
        ("palette_emd", "RGB Histogram EMD (↓)", "B. Color Distribution Distortion (↓ better)"),
        ("ssim", "Structural Similarity — SSIM (↑)", "C. Overall Structural Similarity"),
    ]
    for ax, (metric, ylabel, title) in zip(axes, metrics):
        for model in MODELS:
            means = [stats_summary["by_model"][model]["condition_means"][c][metric] for c in CONDITIONS]
            sds = [stats_summary["by_model"][model]["condition_se"][c][metric] for c in CONDITIONS]
            ax.errorbar(
                x, means, yerr=sds, label=model, color=colors[model],
                marker=markers[model], linewidth=2.2, markersize=6.5, capsize=4,
            )
            for xi, yi in zip(x, means):
                offset = 8 if model == "gpt-6.2-sol" else -14
                ax.annotate(f"{yi:.3f}", (xi, yi), textcoords="offset points", xytext=(0, offset),
                            ha="center", fontsize=8, color=colors[model], fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=8.5)
        ax.set_ylabel(ylabel, fontsize=9.5)
        ax.set_title(title, fontsize=10, fontweight="bold", pad=8)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    axes[0].legend(frameon=False, fontsize=8.5, loc="lower right")
    fig.suptitle(
        "4-Level Color Disentanglement (N=10 Paintings × 2 Models): Representation Syntax (C2→C3) vs. Numerical Precision (C3→C4)",
        fontsize=11, fontweight="bold", y=1.02,
    )
    plt.tight_layout()
    out_png = FIG_DIR / "fig_color_disentanglement.png"
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved figure: {out_png}", flush=True)


def main():
    key = load_key()
    meta = json.loads((PDIR / "hex_experiment_manifest.json").read_text(encoding="utf-8"))
    mapping_report = build_prompts(meta)

    mean_de_all = float(np.mean([v["mean_delta_e76"] for v in mapping_report.values()]))
    print(f"Built 40 controlled prompts across 10 paintings (mean CSS3 quantization Delta-E76 = {mean_de_all:.2f}).", flush=True)

    out_file = DATA_DIR / "study_color_disentanglement_results.json"
    results = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else []
    done = {(r["model"], r["id"], r["condition"]) for r in results}

    jobs = []
    for model in MODELS:
        for item in meta:
            for cond in CONDITIONS:
                if (model, item["id"], cond) not in done:
                    jobs.append((model, item, cond))

    print(f"Running {len(jobs)} jobs (already done: {len(done)}/80)...", flush=True)

    def run_one(job):
        model, item, cond = job
        slug, w, h = item["id"], item["width"], item["height"]
        prompt = (PROMPT_DIR / f"{slug}_{cond}.txt").read_text(encoding="utf-8")
        res, wall_s = call_responses(key, model, prompt)
        html = extract_html(extract_response_text(res))

        rdir = OUT_DIR / model / slug / cond
        rdir.mkdir(parents=True, exist_ok=True)
        html_path = rdir / "index.html"
        png_path = rdir / "render.png"
        html_path.write_text(html, encoding="utf-8")

        subprocess.run(["node", str(RENDER_HELPER), str(html_path), str(png_path), str(w), str(h)], check=True, timeout=45)
        sc = score_pair(PDIR / "references" / f"{slug}.jpg", png_path)
        usage = res.get("usage") or {}
        rec = {
            "model": model,
            "id": slug,
            "condition": cond,
            "wall_time_s": round(wall_s, 3),
            "prompt_tokens_o200k": len(ENC.encode(prompt)),
            "api_input_tokens": usage.get("input_tokens"),
            "api_output_tokens": usage.get("output_tokens"),
            "api_reasoning_tokens": (usage.get("output_tokens_details") or {}).get("reasoning_tokens"),
            **sc,
        }
        with LOCK:
            results.append(rec)
            out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(
                f"[{len(results):>2}/80] {model:<14} {slug:<20} {cond:<15} {wall_s:>5.1f}s | "
                f"tok={rec['prompt_tokens_o200k']:>3} | pal={sc['palette_corr']:.3f} | emd={sc['palette_emd']:.3f} | "
                f"dE={sc['lab_mean_de']:>5.1f} | SSIM={sc['ssim']:.3f}",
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

    # Aggregate statistics
    slugs = [item["id"] for item in meta]
    stats_out: dict = {
        "n_paintings": len(slugs),
        "conditions": CONDITIONS,
        "models": MODELS,
        "css3_quantization_mean_delta_e76": round(mean_de_all, 2),
        "color_mappings": mapping_report,
        "by_model": {},
        "pooled": {},
    }

    contrast_pairs = [
        ("C1_to_C2_discrete_name", "C1_qualitative", "C2_css_name"),
        ("C2_to_C3_pure_syntax", "C2_css_name", "C3_css_hex"),
        ("C3_to_C4_pure_precision", "C3_css_hex", "C4_sampled_hex"),
        ("C1_to_C4_total", "C1_qualitative", "C4_sampled_hex"),
    ]
    metric_keys = ["prompt_tokens_o200k", "palette_corr", "palette_emd", "lab_mean_de", "ssim", "compositional_cosine", "wall_time_s"]

    for model in MODELS:
        by_key = {(r["id"], r["condition"]): r for r in results if r["model"] == model}
        cond_means = {}
        cond_se = {}
        for c in CONDITIONS:
            rows = [by_key[(s, c)] for s in slugs if (s, c) in by_key]
            cond_means[c] = {m: round(float(np.mean([r[m] for r in rows])), 4) for m in metric_keys}
            cond_se[c] = {m: round(float(np.std([r[m] for r in rows], ddof=1) / np.sqrt(len(rows))), 4) if len(rows) > 1 else 0.0 for m in metric_keys}

        contrasts = {}
        for cname, c_a, c_b in contrast_pairs:
            common = [s for s in slugs if (s, c_a) in by_key and (s, c_b) in by_key]
            contrasts[cname] = {}
            for m in metric_keys:
                a = np.array([by_key[(s, c_a)][m] for s in common], dtype=float)
                b = np.array([by_key[(s, c_b)][m] for s in common], dtype=float)
                contrasts[cname][m] = paired_contrast(a, b)

        # Rate-distortion marginal priority P_color = Delta(palette_corr) / Delta(tokens) for C1->C4
        dt = cond_means["C4_sampled_hex"]["prompt_tokens_o200k"] - cond_means["C1_qualitative"]["prompt_tokens_o200k"]
        d_pal = cond_means["C4_sampled_hex"]["palette_corr"] - cond_means["C1_qualitative"]["palette_corr"]
        d_emd = cond_means["C1_qualitative"]["palette_emd"] - cond_means["C4_sampled_hex"]["palette_emd"]
        stats_out["by_model"][model] = {
            "condition_means": cond_means,
            "condition_se": cond_se,
            "contrasts": contrasts,
            "rate_distortion_P_color_per_100tok": {
                "delta_tokens_C1_to_C4": round(dt, 2),
                "delta_palette_corr_per_100tok": round(100.0 * d_pal / dt, 4) if dt != 0 else None,
                "delta_emd_reduction_per_100tok": round(100.0 * d_emd / dt, 4) if dt != 0 else None,
            },
        }

    # Pooled across both models (n=20 paired painting-model observations)
    by_mk = {(r["model"], r["id"], r["condition"]): r for r in results}
    pooled_contrasts = {}
    for cname, c_a, c_b in contrast_pairs:
        common = [(m, s) for m in MODELS for s in slugs if (m, s, c_a) in by_mk and (m, s, c_b) in by_mk]
        pooled_contrasts[cname] = {}
        for metric in metric_keys:
            a = np.array([by_mk[(m, s, c_a)][metric] for m, s in common], dtype=float)
            b = np.array([by_mk[(m, s, c_b)][metric] for m, s in common], dtype=float)
            pooled_contrasts[cname][metric] = paired_contrast(a, b)
    stats_out["pooled"]["contrasts"] = pooled_contrasts

    stats_file = DATA_DIR / "study_color_disentanglement_stats.json"
    stats_file.write_text(json.dumps(stats_out, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved stats: {stats_file}", flush=True)

    build_figure(stats_out)

    print("\n=== SUMMARY (POOLED n=20) ===")
    for cname, _, _ in contrast_pairs:
        c = pooled_contrasts[cname]
        print(
            f"{cname:<26} | dTok={c['prompt_tokens_o200k']['delta']:+6.1f} | "
            f"dPal={c['palette_corr']['delta']:+.4f} (W p={c['palette_corr']['wilcoxon_p']:.4g}, wins={c['palette_corr']['wins_b']}/{c['palette_corr']['n']}) | "
            f"dEMD={c['palette_emd']['delta']:+.4f} (W p={c['palette_emd']['wilcoxon_p']:.4g}) | "
            f"dSSIM={c['ssim']['delta']:+.4f} (W p={c['ssim']['wilcoxon_p']:.4g})"
        )


if __name__ == "__main__":
    main()
