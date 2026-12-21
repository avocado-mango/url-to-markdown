"""
Generate 3 publication-ready visual Appendix figures:
  - figA1_study2_milestone_visual.png: 4 models x (Baseline vs Structured) vs Reference on MIT milestone-control
  - figA2_study3_mona_lisa_nanobanana.png: 3-panel Mona Lisa (Wikimedia Reference | Prose | paintings_template.md)
  - figA3_study3_paintings_grid.png: 10 world-famous paintings x 3 columns (Reference | Prose SVG | Template SVG)

Run with:
  uv run --no-project --with pillow --with matplotlib --with numpy research/scripts/build_appendix_figures.py
"""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
FIG_DIR = ROOT / "research" / "figures"
DATA_DIR = ROOT / "research" / "data"
PDIR = ROOT / "research" / "paintings"


def load_rgb(path: Path, max_w: int = 720) -> Image.Image:
    im = Image.open(path).convert("RGB")
    if im.width > max_w:
        h = int(round(im.height * max_w / im.width))
        im = im.resize((max_w, h), Image.Resampling.LANCZOS)
    return im


def make_figA1():
    """Milestone-control visual comparison across all 4 models (1440px captures)."""
    ref = load_rgb(ROOT / "research" / "corpus" / "milestone-control" / "source" / "1440.png", 640)
    trials = json.loads((DATA_DIR / "live_trials.json").read_text(encoding="utf-8"))
    by_k = {(r["model"], r["page"], r["condition"]): r for r in trials}
    models = [
        ("claude-opus-5-5", "Claude Opus 5.5"),
        ("claude-sonnet-5-5", "Claude Sonnet 5.5"),
        ("gemini-neon", "Gemini Neon"),
        ("gemini-helium", "Gemini Helium"),
    ]

    fig, axes = plt.subplots(4, 3, figsize=(13, 11.5), dpi=220)
    col_titles = ["Ground-Truth Reference (1440 px)", "Raw Baseline (32K prompt tok)", "Structured Template (1.7K prompt tok)"]
    for j, ct in enumerate(col_titles):
        axes[0, j].set_title(ct, fontsize=11, fontweight="bold", pad=8)

    for i, (m, label) in enumerate(models):
        b = by_k[(m, "milestone-control", "baseline_raw")]
        s = by_k[(m, "milestone-control", "structured_template")]
        b_img = load_rgb(ROOT / "research" / "trials" / m / "milestone-control" / "baseline_raw" / "proto" / "1440.png", 640)
        s_img = load_rgb(ROOT / "research" / "trials" / m / "milestone-control" / "structured_template" / "proto" / "1440.png", 640)

        axes[i, 0].imshow(ref)
        axes[i, 0].set_ylabel(label, fontsize=10, fontweight="bold")
        axes[i, 1].imshow(b_img)
        axes[i, 1].set_xlabel(
            f"Tokens: {b['total_tokens_o200k']:,} | Px Sim: {b['evaluation']['mean_pixel_similarity_pct']}% | Pass: {b['evaluation']['component_pass_rate_pct']}%",
            fontsize=8.5,
        )
        axes[i, 2].imshow(s_img)
        axes[i, 2].set_xlabel(
            f"Tokens: {s['total_tokens_o200k']:,} | Px Sim: {s['evaluation']['mean_pixel_similarity_pct']}% | Pass: {s['evaluation']['component_pass_rate_pct']}%",
            fontsize=8.5, fontweight="bold", color="#0f766e",
        )
        for j in range(3):
            axes[i, j].set_xticks([])
            axes[i, j].set_yticks([])

    fig.suptitle("Appendix Figure A1: Visual Reconstruction on MIT Control Page (milestone-control) Across 4 Frontier Models", fontsize=12.5, fontweight="bold", y=0.995)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "figA1_study2_milestone_visual.png")
    plt.close(fig)


def make_figA2():
    """Nano Banana Mona Lisa 3-panel raster comparison."""
    ref = load_rgb(PDIR / "references" / "mona-lisa.jpg", 640)
    nb_prose = load_rgb(Path("/Users/yuyeonglim/.gemini/antigravity/brain/0aefcd01-f799-4110-bd44-4ffb74f64ac9/mona_lisa_recreation_1797842465745.jpg"), 640)
    nb_tmpl = load_rgb(Path("/Users/yuyeonglim/.gemini/antigravity/brain/0aefcd01-f799-4110-bd44-4ffb74f64ac9/mona_lisa_1797842466553.jpg"), 640)
    s3_stats = json.loads((DATA_DIR / "study3_paintings_stats.json").read_text(encoding="utf-8"))["nano_banana_mona_lisa_case_study"]

    fig, axes = plt.subplots(1, 3, figsize=(11.5, 5.2), dpi=250)
    panels = [
        (ref, "Public-Domain Reference\n(Leonardo da Vinci, Louvre)", ""),
        (nb_prose, "Unstructured Wikipedia Prose\n(800 brief tokens)", f"SSIM={s3_stats['baseline_prose']['ssim']:.3f} | Pal={s3_stats['baseline_prose']['palette_corr']:.3f} | Cos={s3_stats['baseline_prose']['compositional_cosine']:.3f}"),
        (nb_tmpl, "Structured paintings_template.md\n(302 brief tokens, -62.2%)", f"SSIM={s3_stats['structured_template']['ssim']:.3f} (+8.8%) | Pal={s3_stats['structured_template']['palette_corr']:.3f} | Cos={s3_stats['structured_template']['compositional_cosine']:.3f}"),
    ]
    for ax, (im, title, cap) in zip(axes, panels):
        ax.imshow(im)
        ax.set_title(title, fontsize=10, fontweight="bold")
        ax.set_xlabel(cap, fontsize=8.5)
        ax.set_xticks([])
        ax.set_yticks([])

    fig.suptitle("Appendix Figure A2: Study 3 Nano Banana Raster Case Study — Mona Lisa", fontsize=12, fontweight="bold", y=0.99)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "figA2_study3_mona_lisa_nanobanana.png")
    plt.close(fig)


def make_figA3():
    """10 world-famous paintings x 3 columns (Reference | Prose SVG | Template SVG)."""
    rows = json.loads((DATA_DIR / "study3_paintings_results.json").read_text(encoding="utf-8"))
    by_k = {(r["id"], r["condition"]): r for r in rows}
    ids = list(dict.fromkeys(r["id"] for r in rows))

    fig, axes = plt.subplots(10, 3, figsize=(11.5, 28), dpi=180)
    for j, ct in enumerate(["Public-Domain Reference", "Unstructured Prose (HTML/SVG)", "paintings_template.md (HTML/SVG)"]):
        axes[0, j].set_title(ct, fontsize=11, fontweight="bold", pad=8)

    for i, slug in enumerate(ids):
        b = by_k[(slug, "baseline_prose")]
        s = by_k[(slug, "structured_template")]
        ref = load_rgb(PDIR / "references" / f"{slug}.jpg", 420)
        b_im = load_rgb(PDIR / "generated_svg" / slug / "baseline_prose" / "render.png", 420)
        s_im = load_rgb(PDIR / "generated_svg" / slug / "structured_template" / "render.png", 420)

        axes[i, 0].imshow(ref)
        axes[i, 0].set_ylabel(f"{b['title']}\n({b['painter']})", fontsize=8.5, fontweight="bold")
        axes[i, 1].imshow(b_im)
        axes[i, 1].set_xlabel(f"{b['prompt_tokens_o200k']} tok | SSIM {b['ssim']:.3f} | Cos {b['compositional_cosine']:.3f}", fontsize=8)
        axes[i, 2].imshow(s_im)
        axes[i, 2].set_xlabel(f"{s['prompt_tokens_o200k']} tok | SSIM {s['ssim']:.3f} | Cos {s['compositional_cosine']:.3f}", fontsize=8, fontweight="bold", color="#0f766e")
        for j in range(3):
            axes[i, j].set_xticks([])
            axes[i, j].set_yticks([])

    fig.suptitle("Appendix Figure A3: Study 3 Complete 10-Painting Visual Comparison (Reference vs. Prose vs. paintings_template.md)", fontsize=12.5, fontweight="bold", y=0.998)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "figA3_study3_paintings_grid.png")
    plt.close(fig)


def main():
    make_figA1()
    make_figA2()
    make_figA3()
    print("Generated figA1, figA2, figA3 in", FIG_DIR)


if __name__ == "__main__":
    main()
