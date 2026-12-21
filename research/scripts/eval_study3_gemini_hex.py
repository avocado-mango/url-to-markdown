"""
Render and score all 30 Gemini Helium painting runs (10 paintings x 3 conditions:
baseline_prose, template_v1_names, template_v2_hex) in Playwright Chromium against
the 10 public-domain Wikimedia reference paintings.

Run with:
  uv run --no-project --with pillow --with numpy --with scipy --with scikit-image --with matplotlib research/scripts/eval_study3_gemini_hex.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import stats
from skimage.metrics import structural_similarity as ssim
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
PDIR = ROOT / "research" / "paintings"
GEN_DIR = PDIR / "generated_gemini"
DATA_DIR = ROOT / "research" / "data"
FIG_DIR = ROOT / "research" / "figures"
RENDER_HELPER = ROOT / "research" / "scripts" / "render_painting_html.mjs"

CONDITIONS = ["baseline_prose", "template_v1_names", "template_v2_hex"]


def score_pair(ref_path: Path, gen_path: Path) -> dict:
    ref = Image.open(ref_path).convert("RGB")
    gen = Image.open(gen_path).convert("RGB")
    w, h = 512, max(128, int(round(512 * ref.height / ref.width)))
    ref_r = np.asarray(ref.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    gen_r = np.asarray(gen.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

    ssim_val = float(ssim(ref_r, gen_r, channel_axis=2, data_range=1.0))
    corrs = []
    for ch in range(3):
        h1, _ = np.histogram(ref_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        h2, _ = np.histogram(gen_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        c = np.corrcoef(h1, h2)[0, 1]
        corrs.append(0.0 if np.isnan(c) else float(c))
    palette_corr = float(np.mean(corrs))

    g1 = np.asarray(ref.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    g2 = np.asarray(gen.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    denom = float(np.linalg.norm(g1) * np.linalg.norm(g2))
    comp_cos = float(np.dot(g1, g2) / denom) if denom > 0 else 0.0

    return {
        "ssim": round(ssim_val, 4),
        "palette_corr": round(palette_corr, 4),
        "compositional_cosine": round(comp_cos, 4),
    }


def paired(a: np.ndarray, b: np.ndarray) -> dict:
    diff = b - a
    t_s, t_p = stats.ttest_rel(a, b)
    try:
        w_s, w_p = stats.wilcoxon(a, b, alternative="two-sided")
    except ValueError:
        w_s, w_p = 0.0, 1.0
    sd = float(diff.std(ddof=1))
    dz = float(diff.mean() / sd) if sd > 0 else 0.0
    return {
        "a_mean": round(float(a.mean()), 4),
        "b_mean": round(float(b.mean()), 4),
        "delta": round(float(diff.mean()), 4),
        "paired_t_p": float(f"{t_p:.6g}"),
        "wilcoxon_p": float(f"{w_p:.6g}"),
        "cohens_dz": round(dz, 3),
    }


def main():
    meta = json.loads((PDIR / "hex_experiment_manifest.json").read_text(encoding="utf-8"))
    rows = []

    for item in meta:
        slug = item["id"]
        w, h = item["width"], item["height"]
        ref_path = PDIR / "references" / f"{slug}.jpg"
        for cond in CONDITIONS:
            html_path = GEN_DIR / slug / cond / "index.html"
            png_path = GEN_DIR / slug / cond / "render.png"
            if not html_path.exists():
                print(f"[MISSING] {slug} {cond}")
                continue
            subprocess.run(
                ["node", str(RENDER_HELPER), str(html_path), str(png_path), str(w), str(h)],
                check=True,
                timeout=45,
            )
            sc = score_pair(ref_path, png_path)
            tok_key = {"baseline_prose": "tokens_prose", "template_v1_names": "tokens_v1_names", "template_v2_hex": "tokens_v2_hex"}[cond]
            rows.append({
                "id": slug,
                "condition": cond,
                "prompt_tokens_o200k": item[tok_key],
                **sc,
            })
            print(f"{slug:<22} {cond:<18} tok={item[tok_key]:>3} | SSIM={sc['ssim']:.3f} | pal={sc['palette_corr']:.3f} | cos={sc['compositional_cosine']:.3f}")

    by_k = {(r["id"], r["condition"]): r for r in rows}
    ids_v1_v2 = [m["id"] for m in meta if (m["id"], "template_v1_names") in by_k and (m["id"], "template_v2_hex") in by_k]
    ids_v2_all = [m["id"] for m in meta if (m["id"], "template_v2_hex") in by_k]

    summary = {
        "n_paired_v1_vs_v2": len(ids_v1_v2),
        "n_all_v2_hex": len(ids_v2_all),
        "means_paired_8": {},
        "means_all_10_v2_hex": {
            "prompt_tokens": round(float(np.mean([by_k[(i, "template_v2_hex")]["prompt_tokens_o200k"] for i in ids_v2_all])), 1),
            "ssim": round(float(np.mean([by_k[(i, "template_v2_hex")]["ssim"] for i in ids_v2_all])), 4),
            "palette_corr": round(float(np.mean([by_k[(i, "template_v2_hex")]["palette_corr"] for i in ids_v2_all])), 4),
            "compositional_cosine": round(float(np.mean([by_k[(i, "template_v2_hex")]["compositional_cosine"] for i in ids_v2_all])), 4),
        },
        "comparisons": {},
    }
    for c in ["template_v1_names", "template_v2_hex"]:
        summary["means_paired_8"][c] = {
            "prompt_tokens": round(float(np.mean([by_k[(i, c)]["prompt_tokens_o200k"] for i in ids_v1_v2])), 1),
            "ssim": round(float(np.mean([by_k[(i, c)]["ssim"] for i in ids_v1_v2])), 4),
            "palette_corr": round(float(np.mean([by_k[(i, c)]["palette_corr"] for i in ids_v1_v2])), 4),
            "compositional_cosine": round(float(np.mean([by_k[(i, c)]["compositional_cosine"] for i in ids_v1_v2])), 4),
        }

    summary["comparisons"]["v2_hex_vs_v1_names"] = {
        m: paired(
            np.array([by_k[(i, "template_v1_names")][m] for i in ids_v1_v2], dtype=float),
            np.array([by_k[(i, "template_v2_hex")][m] for i in ids_v1_v2], dtype=float),
        )
        for m in ["ssim", "palette_corr", "compositional_cosine"]
    }

    (DATA_DIR / "study3_gemini_hex_results.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    (DATA_DIR / "study3_gemini_hex_stats.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Plot v1 (pigment names) vs v2 (exact hex tokens) ablation bar chart
    fig, ax = plt.subplots(figsize=(8.6, 4.4), dpi=280)
    metrics = ["ssim", "palette_corr", "compositional_cosine"]
    lbls = ["SSIM\n(Structure)", "RGB Palette\nCorrelation", "Compositional\nCosine (32×32)"]
    x = np.arange(len(metrics))
    w_bar = 0.34
    for idx, (c, clbl, col) in enumerate([
        ("template_v1_names", "Template v1: Pigment Names (434 tok)", "#f59e0b"),
        ("template_v2_hex", "Template v2: +6 Exact Hex Tokens (504 tok)", "#0f766e"),
    ]):
        vals = [summary["means_paired_8"][c][m] for m in metrics]
        offset = (idx - 0.5) * w_bar
        ax.bar(x + offset, vals, w_bar, label=clbl, color=col)
        for i, v in enumerate(vals):
            ax.text(i + offset, v + 0.015, f"{v:.3f}", ha="center", fontsize=8.5, fontweight="bold" if idx == 1 else "normal")
    ax.set_xticks(x)
    ax.set_xticklabels(lbls)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Similarity vs. Public-Domain Reference (0–1)")
    ax.set_title("Gemini Helium Causal Ablation (n=8 Paired Paintings): Pigment Names vs. Exact Hex Tokens")
    ax.legend(fontsize=8.5)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "figA4_study3_gemini_hex_ablation.png")
    plt.close(fig)

    print("\n=== Gemini Helium Hex-Token Causal Ablation Summary ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
