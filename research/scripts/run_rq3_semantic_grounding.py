"""
RQ3 — Semantic Grounding Direct Causal Test (C5_labeled_hex vs. C4_sampled_hex)
Holds the 6 exact 24-bit reference-sampled hex values and area percentages 100% IDENTICAL
to C4_sampled_hex, adding ONLY meaningful semantic design-token labels (e.g., --veil-shadow: #191022).

Runs 10 paintings x 2 models (gpt-6.2-sol, gpt-6.3-astra) = 20 runs, evaluates both color
and color-invariant geometric metrics (Grayscale SSIM, Sobel Edge Corr, Luminance 32x32 Cos),
and compares C5_labeled_hex directly against C1..C4 from study_color_disentanglement_results.json.

Run with:
  uv run --no-project --with pillow --with numpy --with scipy --with scikit-image --with matplotlib --with tiktoken research/scripts/run_rq3_semantic_grounding.py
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
from skimage.filters import sobel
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

ENC = tiktoken.get_encoding("o200k_base")
LOCK = threading.Lock()
MODELS = ["gpt-6.2-sol", "gpt-6.3-astra"]

# Semantic design-token role labels for the exact 6 sampled hex values of each painting
SEMANTIC_LABELS: dict[str, list[str]] = {
    "mona-lisa": [
        "--veil-shadow", "--umber-robe", "--olive-valley",
        "--bodice-dark", "--chestnut-hair", "--ochre-skin-light",
    ],
    "starry-night": [
        "--swirling-sky-blue", "--cypress-midnight", "--horizon-mist-teal",
        "--deep-night-cobalt", "--hillside-indigo", "--moonlight-glow-pale",
    ],
    "night-watch": [
        "--archway-void", "--cloak-shadow", "--dark-background-brown",
        "--warm-amber-glaze", "--deep-umber-mid", "--golden-coat-highlight",
    ],
    "last-supper": [
        "--deep-recess-shadow", "--warm-stone-wall", "--wood-coffer-brown",
        "--plaster-midtone", "--dark-robe-umber", "--tablecloth-linen-light",
    ],
    "girl-pearl-earring": [
        "--dark-backdrop", "--deep-shadow-black", "--olive-jacket-shadow",
        "--ochre-coat-mid", "--pearl-skin-highlight", "--turban-shadow-slate",
    ],
    "school-of-athens": [
        "--marble-shadow-ochre", "--foreground-dark-umber", "--arch-stone-mid",
        "--warm-sandstone-column", "--bright-sky-plaster", "--travertine-steps-light",
    ],
    "las-meninas": [
        "--studio-shadow-brown", "--deep-canvas-black", "--dark-wall-umber",
        "--deep-recess-void", "--warm-wainscot-brown", "--lit-floor-ochre",
    ],
    "the-milkmaid": [
        "--dark-table-shadow", "--deep-skirt-indigo", "--plaster-wall-light",
        "--warm-bread-ochre", "--shadowed-wall-taupe", "--sunlit-wall-cream",
    ],
    "great-wave": [
        "--sky-parchment-warm", "--prussian-wave-blue", "--foam-crest-ivory",
        "--sea-mist-gray", "--distant-cloud-ochre", "--bright-paper-highlight",
    ],
    "cafe-terrace-at-night": [
        "--night-cobblestone-dark", "--lantern-awning-gold", "--starry-sky-indigo",
        "--shaded-facade-teal", "--warm-cafe-glow", "--lit-terrace-olive",
    ],
}


def load_key() -> str:
    env_path = ROOT / ".env"
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENAI_API_KEY="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise RuntimeError("OPENAI_API_KEY not found in .env")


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


def score_full(ref_path: Path, gen_path: Path) -> dict:
    ref_rgb = Image.open(ref_path).convert("RGB")
    gen_rgb = Image.open(gen_path).convert("RGB")
    w, h = 512, max(128, int(round(512 * ref_rgb.height / ref_rgb.width)))
    ref_r = np.asarray(ref_rgb.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    gen_r = np.asarray(gen_rgb.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

    ssim_val = float(ssim(ref_r, gen_r, channel_axis=2, data_range=1.0))

    corrs, emds = [], []
    bin_centers = (np.arange(16) + 0.5) / 16.0
    for ch in range(3):
        h1, _ = np.histogram(ref_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        h2, _ = np.histogram(gen_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        c = np.corrcoef(h1, h2)[0, 1]
        corrs.append(0.0 if np.isnan(c) else float(c))
        p1 = h1 / max(h1.sum(), 1e-9)
        p2 = h2 / max(h2.sum(), 1e-9)
        emds.append(float(stats.wasserstein_distance(bin_centers, bin_centers, p1, p2)))

    ref_lab = rgb2lab(ref_r)
    gen_lab = rgb2lab(gen_r)
    lab_mean_de = float(np.linalg.norm(ref_lab.mean(axis=(0, 1)) - gen_lab.mean(axis=(0, 1))))

    g1 = np.asarray(ref_rgb.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    g2 = np.asarray(gen_rgb.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    comp_cos = float(np.dot(g1, g2) / max(float(np.linalg.norm(g1) * np.linalg.norm(g2)), 1e-9))

    # Color-invariant geometric metrics
    ref_g = Image.open(ref_path).convert("L")
    gen_g = Image.open(gen_path).convert("L")
    rg = np.asarray(ref_g.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    gg = np.asarray(gen_g.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    gray_ssim = float(ssim(rg, gg, data_range=1.0))
    er, eg = sobel(rg), sobel(gg)
    sobel_corr = float(np.corrcoef(er.ravel(), eg.ravel())[0, 1])
    if np.isnan(sobel_corr):
        sobel_corr = 0.0
    r32 = np.asarray(ref_g.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).ravel()
    g32 = np.asarray(gen_g.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).ravel()
    lum_cos = float(np.dot(r32, g32) / max(float(np.linalg.norm(r32) * np.linalg.norm(g32)), 1e-9))

    return {
        "ssim": round(ssim_val, 4),
        "palette_corr": round(float(np.mean(corrs)), 4),
        "palette_emd": round(float(np.mean(emds)), 4),
        "lab_mean_de": round(lab_mean_de, 2),
        "compositional_cosine": round(comp_cos, 4),
        "gray_ssim": round(gray_ssim, 4),
        "sobel_edge_corr": round(sobel_corr, 4),
        "luminance_32_cos": round(lum_cos, 4),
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


def main():
    key = load_key()
    meta = json.loads((PDIR / "hex_experiment_manifest.json").read_text(encoding="utf-8"))

    # Build C5_labeled_hex prompts (identical to C4_sampled_hex except semantic token label per hex)
    for item in meta:
        slug, w, h = item["id"], item["width"], item["height"]
        base_brief = (BRIEF_DIR / f"{slug}.md").read_text(encoding="utf-8")
        labels = SEMANTIC_LABELS[slug]
        assert len(labels) == len(item["hex_palette"])
        labeled_str = ", ".join(
            f"{lbl}: {hx} ({pct}%)" for lbl, (hx, pct) in zip(labels, item["hex_palette"])
        )
        brief_c5, n = re.subn(r"^- \*\*Palette:\*\*.*$", f"- **Palette:** {labeled_str}", base_brief, flags=re.MULTILINE)
        assert n == 1
        header = (
            f"You are an expert fine-art illustrator and SVG/CSS artist. Create a single self-contained offline HTML5 file "
            f"(`<!doctype html>`) whose viewport (`{w}x{h}px`, zero body margin, overflow hidden) renders a rich, layered "
            f"SVG + CSS painting faithfully mimicking the artwork described below. Use rich SVG gradients, shapes, paths, "
            f"lighting, shadows, and composition matching the exact perspective, horizon, staging, and specified color palette. "
            f"Write ONLY the raw HTML starting with `<!doctype html>` (no markdown fences).\n\n"
            f"Recreate/mimic this famous painting faithfully as a high-resolution fine-art painting strictly following this "
            f"structured paintings_template.md specification and its color palette.\n\n"
        )
        (PROMPT_DIR / f"{slug}_C5_labeled_hex.txt").write_text(header + brief_c5, encoding="utf-8")

    out_file = DATA_DIR / "study_color_disentanglement_results.json"
    results = json.loads(out_file.read_text(encoding="utf-8"))
    done = {(r["model"], r["id"], r["condition"]) for r in results}

    jobs = [(m, item) for m in MODELS for item in meta if (m, item["id"], "C5_labeled_hex") not in done]
    print(f"=== RQ3 C5_labeled_hex: {len(jobs)} jobs to run ===", flush=True)

    def run_one(job):
        model, item = job
        slug, w, h = item["id"], item["width"], item["height"]
        prompt = (PROMPT_DIR / f"{slug}_C5_labeled_hex.txt").read_text(encoding="utf-8")
        res, wall_s = call_responses(key, model, prompt)
        html = extract_html(extract_response_text(res))

        rdir = OUT_DIR / model / slug / "C5_labeled_hex"
        rdir.mkdir(parents=True, exist_ok=True)
        html_path = rdir / "index.html"
        png_path = rdir / "render.png"
        html_path.write_text(html, encoding="utf-8")

        subprocess.run(["node", str(RENDER_HELPER), str(html_path), str(png_path), str(w), str(h)], check=True, timeout=45)
        sc = score_full(PDIR / "references" / f"{slug}.jpg", png_path)
        usage = res.get("usage") or {}
        rec = {
            "model": model,
            "id": slug,
            "condition": "C5_labeled_hex",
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
                f"[C5] {model:<14} {slug:<20} {wall_s:>5.1f}s | tok={rec['prompt_tokens_o200k']:>3} | "
                f"pal={sc['palette_corr']:.3f} | dE={sc['lab_mean_de']:>4.1f} | "
                f"SSIM={sc['ssim']:.3f} | cos={sc['compositional_cosine']:.3f} | sobel={sc['sobel_edge_corr']:.3f}",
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

    # Backfill color-invariant metrics on C1..C4 records so all 100 runs have all 8 metrics
    updated = False
    for r in results:
        if "gray_ssim" not in r:
            ref_p = PDIR / "references" / f"{r['id']}.jpg"
            gen_p = OUT_DIR / r["model"] / r["id"] / r["condition"] / "render.png"
            sc = score_full(ref_p, gen_p)
            r["gray_ssim"] = sc["gray_ssim"]
            r["sobel_edge_corr"] = sc["sobel_edge_corr"]
            r["luminance_32_cos"] = sc["luminance_32_cos"]
            updated = True
    if updated:
        out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    # Compute full 5-condition stats + RQ3 contrasts
    conds5 = ["C1_qualitative", "C2_css_name", "C3_css_hex", "C4_sampled_hex", "C5_labeled_hex"]
    metrics = [
        "prompt_tokens_o200k", "palette_corr", "palette_emd", "lab_mean_de",
        "ssim", "compositional_cosine", "gray_ssim", "sobel_edge_corr", "luminance_32_cos",
    ]
    by_mk = {(r["model"], r["id"], r["condition"]): r for r in results}
    slugs = [m["id"] for m in meta]

    pooled_means = {}
    for c in conds5:
        rows = [by_mk[(m, s, c)] for m in MODELS for s in slugs if (m, s, c) in by_mk]
        pooled_means[c] = {k: round(float(np.mean([r[k] for r in rows])), 4) for k in metrics}

    contrast_list = [
        ("RQ1_C2_vs_C3_syntax", "C2_css_name", "C3_css_hex"),
        ("Precision_C3_vs_C4", "C3_css_hex", "C4_sampled_hex"),
        ("RQ3_C4_vs_C5_semantic_grounding", "C4_sampled_hex", "C5_labeled_hex"),
        ("C2_vs_C5_design_token_vs_name", "C2_css_name", "C5_labeled_hex"),
        ("C1_vs_C5_total_design_token", "C1_qualitative", "C5_labeled_hex"),
    ]
    contrasts = {}
    for cname, ca, cb in contrast_list:
        common = [(m, s) for m in MODELS for s in slugs if (m, s, ca) in by_mk and (m, s, cb) in by_mk]
        contrasts[cname] = {}
        for k in metrics:
            a = np.array([by_mk[(m, s, ca)][k] for m, s in common], dtype=float)
            b = np.array([by_mk[(m, s, cb)][k] for m, s in common], dtype=float)
            contrasts[cname][k] = paired_contrast(a, b)

    by_model_c4_c5 = {}
    for m in MODELS:
        common = [s for s in slugs if (m, s, "C4_sampled_hex") in by_mk and (m, s, "C5_labeled_hex") in by_mk]
        by_model_c4_c5[m] = {}
        for k in metrics:
            a = np.array([by_mk[(m, s, "C4_sampled_hex")][k] for s in common], dtype=float)
            b = np.array([by_mk[(m, s, "C5_labeled_hex")][k] for s in common], dtype=float)
            by_model_c4_c5[m][k] = paired_contrast(a, b)

    stats_out = {
        "n_runs": len(results),
        "conditions": conds5,
        "pooled_means": pooled_means,
        "pooled_contrasts": contrasts,
        "by_model_C4_to_C5": by_model_c4_c5,
    }
    stats_path = DATA_DIR / "study_rq3_semantic_grounding_stats.json"
    stats_path.write_text(json.dumps(stats_out, indent=2) + "\n", encoding="utf-8")

    # 5-level figure
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.4), dpi=300)
    x = np.arange(5)
    xlabels = ["C1\nQual.\nProse", "C2\nCSS\nName", "C3\nCSS\nHex", "C4\nSampled\nHex", "C5\nSemantic\n+ Hex"]
    panels = [
        ("palette_corr", "RGB Palette Correlation (↑)", "A. Color Fidelity (Precision Gain)"),
        ("luminance_32_cos", "Luminance 32×32 Cosine (↑)", "B. Color-Invariant Composition"),
        ("ssim", "Structural Similarity — SSIM (↑)", "C. Overall Structural Fidelity"),
    ]
    bar_colors = ["#94a3b8", "#3b82f6", "#ef4444", "#f59e0b", "#16a34a"]
    for ax, (metric, ylabel, title) in zip(axes, panels):
        vals = [pooled_means[c][metric] for c in conds5]
        bars = ax.bar(x, vals, color=bar_colors, width=0.62, edgecolor="#1e293b", linewidth=0.7)
        for xi, yi in zip(x, vals):
            ax.text(xi, yi + (max(vals) - min(vals)) * 0.06, f"{yi:.3f}", ha="center", fontsize=8.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(xlabels, fontsize=8.5)
        ax.set_ylabel(ylabel, fontsize=9.5)
        ax.set_title(title, fontsize=10, fontweight="bold")
        lo = min(vals) - (max(vals) - min(vals)) * 0.35
        hi = max(vals) + (max(vals) - min(vals)) * 0.25
        ax.set_ylim(max(0, lo), hi)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.suptitle("5-Level Disentanglement (N=100 Runs): RQ1 Syntax (C2→C3), Precision (C3→C4), & RQ3 Semantic Grounding (C4→C5)", fontsize=10.8, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig_rq3_5level_disentanglement.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    print("\n=== 5-LEVEL POOLED MEANS (n=20 per condition, N=100 total runs) ===")
    for c in conds5:
        m = pooled_means[c]
        print(
            f"{c:<16} | tok={m['prompt_tokens_o200k']:>5.1f} | pal={m['palette_corr']:.4f} | "
            f"dE={m['lab_mean_de']:>5.2f} | SSIM={m['ssim']:.4f} | cos={m['compositional_cosine']:.4f} | "
            f"lum={m['luminance_32_cos']:.4f} | sobel={m['sobel_edge_corr']:.4f}"
        )
    print("\n=== RQ3 DIRECT CONTRAST: C4_sampled_hex -> C5_labeled_hex (n=20, IDENTICAL 24-BIT HEX) ===")
    c45 = contrasts["RQ3_C4_vs_C5_semantic_grounding"]
    for k in ["prompt_tokens_o200k", "palette_corr", "palette_emd", "lab_mean_de", "ssim", "compositional_cosine", "gray_ssim", "sobel_edge_corr", "luminance_32_cos"]:
        v = c45[k]
        print(f"  {k:<22}: {v['mean_a']:.4f} -> {v['mean_b']:.4f} (delta={v['delta']:+.4f}, wins={v['wins_b']}/20, W p={v['wilcoxon_p']:.5g}, dz={v['cohens_dz']:+.3f})")


if __name__ == "__main__":
    main()
