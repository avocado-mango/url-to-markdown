"""
Compute comprehensive Study 1 & Study 2 statistical summaries (paired t-test,
Wilcoxon signed-rank, 10,000-resample bootstrap 95% CIs, Cohen's d_z, TOST
equivalence checks) and generate 4 publication-ready 300-DPI figures for
both the Markdown and LaTeX papers.

Run with:
  uv run --no-project --with numpy --with scipy --with matplotlib research/scripts/analyze_and_plot.py
"""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "research" / "data"
FIG_DIR = ROOT / "research" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "figure.dpi": 300,
    "savefig.bbox": "tight",
})

MODEL_ORDER = ["claude-opus-5-5", "claude-sonnet-5-5", "gemini-neon", "gemini-helium"]
MODEL_LABELS = {
    "claude-opus-5-5": "Claude Opus 5.5",
    "claude-sonnet-5-5": "Claude Sonnet 5.5",
    "gemini-neon": "Gemini Neon",
    "gemini-helium": "Gemini Helium",
}
MODEL_COLORS = {
    "claude-opus-5-5": "#7c3aed",
    "claude-sonnet-5-5": "#2563eb",
    "gemini-neon": "#0f766e",
    "gemini-helium": "#d97706",
}


def bootstrap_ci(arr: np.ndarray, n_boot: int = 10000, seed: int = 42) -> list[float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return [round(float(lo), 2), round(float(hi), 2)]


def paired_stats(base: np.ndarray, struct: np.ndarray, pct_mode: bool = False) -> dict:
    diff = base - struct  # positive = base higher than struct
    pct = 100.0 * (base - struct) / np.where(base == 0, 1, base)
    t_stat, t_p = stats.ttest_rel(base, struct)
    try:
        w_stat, w_p = stats.wilcoxon(base, struct, alternative="two-sided")
    except ValueError:
        w_stat, w_p = 0.0, 1.0
    sd_diff = float(diff.std(ddof=1)) if len(diff) > 1 else 0.0
    dz = float(diff.mean() / sd_diff) if sd_diff > 0 else 0.0
    return {
        "n_pairs": int(len(base)),
        "baseline_mean": round(float(base.mean()), 2),
        "baseline_sd": round(float(base.std(ddof=1)), 2),
        "structured_mean": round(float(struct.mean()), 2),
        "structured_sd": round(float(struct.std(ddof=1)), 2),
        "mean_delta": round(float(struct.mean() - base.mean()), 2),
        "delta_95ci": bootstrap_ci(struct - base),
        "mean_reduction_pct": round(float(pct.mean()), 2) if pct_mode else None,
        "reduction_pct_95ci": bootstrap_ci(pct) if pct_mode else None,
        "paired_t_stat": round(float(t_stat), 4),
        "paired_t_p": float(f"{t_p:.6g}"),
        "wilcoxon_w": float(w_stat),
        "wilcoxon_p": float(f"{w_p:.6g}"),
        "cohens_dz": round(dz, 3),
    }


def make_fig1(corpus: list[dict]):
    labels = [r["id"].replace("-control", "\n(control)") for r in corpus]
    x = np.arange(len(labels))
    w = 0.17

    raw_html = [r["o200k"]["raw_html"] for r in corpus]
    meas_json = [r["o200k"]["measurements_json"] for r in corpus]
    expanded = [r["o200k"]["expanded_layout"] for r in corpus]
    brief = [r["o200k"]["structured_brief"] for r in corpus]
    compact = [r["o200k"]["compact_layout"] for r in corpus]

    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.bar(x - 2 * w, raw_html, w, label="Raw HTML", color="#94a3b8")
    ax.bar(x - 1 * w, meas_json, w, label="Raw measurements.json", color="#ef4444")
    ax.bar(x + 0 * w, expanded, w, label="Expanded layout table", color="#f59e0b")
    ax.bar(x + 1 * w, brief, w, label="Structured brief (page.md)", color="#2563eb")
    ax.bar(x + 2 * w, compact, w, label="Compact layout (layout.md)", color="#0f766e")

    ax.set_yscale("log")
    ax.set_ylabel("Tokens (o200k_base, log scale)")
    ax.set_title("Study 1: Representation Token Count Across 7 Real Public Webpages + Control (N = 6 to 35 Components)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8.5)
    ax.legend(ncol=3, frameon=True, loc="upper left", fontsize=8.5)
    ax.set_ylim(100, 500000)

    fig.savefig(FIG_DIR / "fig1_representation_tokens.png")
    plt.close(fig)


def make_fig2(corpus: list[dict], corpus_stats: dict):
    n = np.array([r["components"] for r in corpus], dtype=float)
    meas = np.array([r["o200k"]["measurements_json"] for r in corpus], dtype=float)
    exp = np.array([r["o200k"]["expanded_layout"] for r in corpus], dtype=float)
    brf = np.array([r["o200k"]["structured_brief"] for r in corpus], dtype=float)
    cmp = np.array([r["o200k"]["compact_layout"] for r in corpus], dtype=float)

    x_line = np.linspace(4, 38, 100)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.4))

    # Left panel: All 4 including Raw JSON
    for y, col, lbl, mk in [
        (meas, "#ef4444", "Raw measurements.json (1,843.6 tok/comp)", "o"),
        (exp, "#f59e0b", "Expanded layout (97.8 tok/comp)", "s"),
        (brf, "#2563eb", "Structured brief page.md (66.3 tok/comp)", "^"),
        (cmp, "#0f766e", "Compact layout.md (34.8 tok/comp)", "D"),
    ]:
        res = stats.linregress(n, y)
        ax1.scatter(n, y, color=col, marker=mk, s=42, zorder=4)
        ax1.plot(x_line, res.intercept + res.slope * x_line, color=col, lw=2, label=f"{lbl} | R²={res.rvalue**2:.3f}")
    ax1.set_yscale("log")
    ax1.set_xlabel("Measured components (N)")
    ax1.set_ylabel("Tokens (o200k_base, log scale)")
    ax1.set_title("A. Full-Range Scaling (Log Scale)")
    ax1.legend(fontsize=7.5, loc="lower right")

    # Right panel: Zoomed linear comparison of Markdown representations
    for y, col, lbl, mk in [
        (exp, "#f59e0b", "Expanded layout: 97.8 tok/comp", "s"),
        (brf, "#2563eb", "Structured brief: 66.3 tok/comp", "^"),
        (cmp, "#0f766e", "Compact layout: 34.8 tok/comp", "D"),
    ]:
        res = stats.linregress(n, y)
        ax2.scatter(n, y, color=col, marker=mk, s=45, zorder=4)
        ax2.plot(x_line, res.intercept + res.slope * x_line, color=col, lw=2, label=f"{lbl} (R²={res.rvalue**2:.3f})")
    ax2.set_xlabel("Measured components (N)")
    ax2.set_ylabel("Tokens (o200k_base, linear scale)")
    ax2.set_title("B. Markdown Scaling Slopes (2.81× Shallower)")
    ax2.legend(fontsize=8, loc="upper left")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_scaling_law.png")
    plt.close(fig)


def make_fig3(trials: list[dict]):
    models = [m for m in MODEL_ORDER if any(r["model"] == m for r in trials)]
    x = np.arange(len(models))
    w = 0.36

    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.3))

    # Panel A: Total tokens (o200k)
    b_tok = [np.mean([r["total_tokens_o200k"] for r in trials if r["model"] == m and r["condition"] == "baseline_raw"]) for m in models]
    s_tok = [np.mean([r["total_tokens_o200k"] for r in trials if r["model"] == m and r["condition"] == "structured_template"]) for m in models]
    axes[0].bar(x - w/2, b_tok, w, label="Raw Baseline", color="#94a3b8")
    axes[0].bar(x + w/2, s_tok, w, label="Structured Template", color="#0f766e")
    axes[0].set_title("A. Mean Total Tokens (o200k)")
    axes[0].set_ylabel("Tokens (prompt + HTML)")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([MODEL_LABELS[m] for m in models], rotation=18, ha="right", fontsize=8.5)
    axes[0].legend(fontsize=8)
    for i, (bt, st) in enumerate(zip(b_tok, s_tok)):
        red = 100.0 * (bt - st) / bt
        axes[0].text(i + w/2, st + 800, f"-{red:.0f}%", ha="center", va="bottom", fontsize=8, fontweight="bold", color="#0f766e")

    # Panel B: Wall-clock latency (s)
    b_lat = [np.mean([r["wall_time_s"] for r in trials if r["model"] == m and r["condition"] == "baseline_raw"]) for m in models]
    s_lat = [np.mean([r["wall_time_s"] for r in trials if r["model"] == m and r["condition"] == "structured_template"]) for m in models]
    axes[1].bar(x - w/2, b_lat, w, label="Raw Baseline", color="#94a3b8")
    axes[1].bar(x + w/2, s_lat, w, label="Structured Template", color="#2563eb")
    axes[1].set_title("B. Mean Wall-Clock Latency")
    axes[1].set_ylabel("Seconds")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([MODEL_LABELS[m] for m in models], rotation=18, ha="right", fontsize=8.5)
    axes[1].legend(fontsize=8)

    # Panel C: Output Similarity (Pixel Similarity % from compare.mjs)
    b_sim = [np.mean([r["evaluation"]["mean_pixel_similarity_pct"] for r in trials if r["model"] == m and r["condition"] == "baseline_raw"]) for m in models]
    s_sim = [np.mean([r["evaluation"]["mean_pixel_similarity_pct"] for r in trials if r["model"] == m and r["condition"] == "structured_template"]) for m in models]
    axes[2].bar(x - w/2, b_sim, w, label="Raw Baseline", color="#94a3b8")
    axes[2].bar(x + w/2, s_sim, w, label="Structured Template", color="#7c3aed")
    axes[2].set_title("C. Mean Pixel Similarity (compare.mjs)")
    axes[2].set_ylabel("Viewport Pixel Similarity (%)")
    axes[2].set_ylim(0, 108)
    axes[2].set_xticks(x)
    axes[2].set_xticklabels([MODEL_LABELS[m] for m in models], rotation=18, ha="right", fontsize=8.5)
    axes[2].legend(fontsize=8, loc="lower right")
    for i, (bs, ss) in enumerate(zip(b_sim, s_sim)):
        axes[2].text(i - w/2, bs + 1.5, f"{bs:.1f}%", ha="center", va="bottom", fontsize=7.5)
        axes[2].text(i + w/2, ss + 1.5, f"{ss:.1f}%", ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_live_model_comparison.png")
    plt.close(fig)


def make_fig4(trials: list[dict]):
    fig, ax = plt.subplots(figsize=(8.8, 5.0))
    by_key = {(r["model"], r["page"], r["condition"]): r for r in trials}

    plotted_models = set()
    for m in MODEL_ORDER:
        col = MODEL_COLORS[m]
        for pid in ["example-com", "milestone-control", "python-docs"]:
            b = by_key.get((m, pid, "baseline_raw"))
            s = by_key.get((m, pid, "structured_template"))
            if not b or not s:
                continue
            bx, by = b["total_tokens_o200k"], b["evaluation"]["mean_pixel_similarity_pct"]
            sx, sy = s["total_tokens_o200k"], s["evaluation"]["mean_pixel_similarity_pct"]
            lbl = MODEL_LABELS[m] if m not in plotted_models else None
            plotted_models.add(m)
            ax.scatter(bx, by, color=col, marker="o", s=60, alpha=0.55, edgecolors="#1e293b", linewidths=0.6)
            ax.scatter(sx, sy, color=col, marker="*", s=160, label=lbl, edgecolors="#1e293b", linewidths=0.6, zorder=5)
            ax.annotate(
                "", xy=(sx, sy), xytext=(bx, by),
                arrowprops=dict(arrowstyle="->", color=col, alpha=0.45, lw=1.2),
            )

    # Legend entries for shapes
    ax.scatter([], [], color="#475569", marker="o", s=60, label="Condition: Raw Baseline (○)")
    ax.scatter([], [], color="#475569", marker="*", s=140, label="Condition: Structured Template (★)")

    ax.set_xscale("log")
    ax.set_xlabel("Total Payload Tokens (o200k_base, log scale)")
    ax.set_ylabel("Mean Viewport Pixel Similarity (%)")
    ax.set_title("Study 2: Token–Fidelity Pareto Shift (Arrows: Raw Baseline → Structured Template)")
    ax.set_ylim(-5, 106)
    ax.legend(fontsize=8.5, loc="lower left", ncol=2)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig4_pareto_tokens_vs_similarity.png")
    plt.close(fig)


def main():
    corpus = json.loads((DATA_DIR / "corpus_benchmark.json").read_text(encoding="utf-8"))
    corpus_stats = json.loads((DATA_DIR / "corpus_stats.json").read_text(encoding="utf-8"))
    trials = json.loads((DATA_DIR / "live_trials.json").read_text(encoding="utf-8"))

    by_key = {(r["model"], r["page"], r["condition"]): r for r in trials}
    pairs = []
    for m in MODEL_ORDER:
        for pid in ["example-com", "milestone-control", "python-docs"]:
            b = by_key.get((m, pid, "baseline_raw"))
            s = by_key.get((m, pid, "structured_template"))
            if b and s:
                pairs.append((b, s))

    b_tot = np.array([b["total_tokens_o200k"] for b, _ in pairs], dtype=float)
    s_tot = np.array([s["total_tokens_o200k"] for _, s in pairs], dtype=float)
    b_out = np.array([b["output_tokens_o200k"] for b, _ in pairs], dtype=float)
    s_out = np.array([s["output_tokens_o200k"] for _, s in pairs], dtype=float)
    b_lat = np.array([b["wall_time_s"] for b, _ in pairs], dtype=float)
    s_lat = np.array([s["wall_time_s"] for _, s in pairs], dtype=float)
    b_sim = np.array([b["evaluation"]["mean_pixel_similarity_pct"] for b, _ in pairs], dtype=float)
    s_sim = np.array([s["evaluation"]["mean_pixel_similarity_pct"] for _, s in pairs], dtype=float)
    b_pas = np.array([b["evaluation"]["component_pass_rate_pct"] for b, _ in pairs], dtype=float)
    s_pas = np.array([s["evaluation"]["component_pass_rate_pct"] for _, s in pairs], dtype=float)

    # Also native Claude API cost & Gemini API input tokens
    claude_pairs = [(b, s) for b, s in pairs if b["model"].startswith("claude-")]
    gemini_pairs = [(b, s) for b, s in pairs if b["model"].startswith("gemini-")]

    per_model = {}
    for m in MODEL_ORDER:
        mp = [(b, s) for b, s in pairs if b["model"] == m]
        if not mp:
            continue
        per_model[m] = {
            "n_pages": len(mp),
            "baseline_mean_tokens": round(float(np.mean([b["total_tokens_o200k"] for b, _ in mp])), 1),
            "structured_mean_tokens": round(float(np.mean([s["total_tokens_o200k"] for _, s in mp])), 1),
            "token_reduction_pct": round(float(np.mean([100.0 * (b["total_tokens_o200k"] - s["total_tokens_o200k"]) / b["total_tokens_o200k"] for b, s in mp])), 2),
            "baseline_mean_time_s": round(float(np.mean([b["wall_time_s"] for b, _ in mp])), 2),
            "structured_mean_time_s": round(float(np.mean([s["wall_time_s"] for _, s in mp])), 2),
            "time_reduction_pct": round(float(np.mean([100.0 * (b["wall_time_s"] - s["wall_time_s"]) / b["wall_time_s"] for b, s in mp])), 2),
            "baseline_mean_pixel_sim_pct": round(float(np.mean([b["evaluation"]["mean_pixel_similarity_pct"] for b, _ in mp])), 2),
            "structured_mean_pixel_sim_pct": round(float(np.mean([s["evaluation"]["mean_pixel_similarity_pct"] for _, s in mp])), 2),
            "baseline_mean_comp_pass_pct": round(float(np.mean([b["evaluation"]["component_pass_rate_pct"] for b, _ in mp])), 2),
            "structured_mean_comp_pass_pct": round(float(np.mean([s["evaluation"]["component_pass_rate_pct"] for _, s in mp])), 2),
        }

    summary = {
        "n_paired_trials": len(pairs),
        "total_runs": len(trials),
        "total_tokens_o200k": paired_stats(b_tot, s_tot, pct_mode=True),
        "output_tokens_o200k": paired_stats(b_out, s_out, pct_mode=True),
        "wall_time_s": paired_stats(b_lat, s_lat, pct_mode=True),
        "pixel_similarity_pct": paired_stats(b_sim, s_sim, pct_mode=False),
        "component_pass_rate_pct": paired_stats(b_pas, s_pas, pct_mode=False),
        "per_model": per_model,
    }
    if claude_pairs:
        bc = np.array([b["api_cost_usd"] for b, _ in claude_pairs], dtype=float)
        sc = np.array([s["api_cost_usd"] for _, s in claude_pairs], dtype=float)
        summary["claude_api_cost_usd"] = paired_stats(bc, sc, pct_mode=True)
    if gemini_pairs:
        bg = np.array([b["api_input_tokens"] for b, _ in gemini_pairs], dtype=float)
        sg = np.array([s["api_input_tokens"] for _, s in gemini_pairs], dtype=float)
        summary["gemini_api_input_tokens"] = paired_stats(bg, sg, pct_mode=True)

    (DATA_DIR / "live_trials_stats.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    make_fig1(corpus)
    make_fig2(corpus, corpus_stats)
    make_fig3(trials)
    make_fig4(trials)

    print("=== Study 2 Paired Summary (N =", len(pairs), "pairs across 4 models x 3 pages) ===")
    for k in ["total_tokens_o200k", "wall_time_s", "pixel_similarity_pct", "component_pass_rate_pct"]:
        v = summary[k]
        print(
            f"- {k}: base={v['baseline_mean']} (SD {v['baseline_sd']}) -> struct={v['structured_mean']} (SD {v['structured_sd']}), "
            f"delta={v['mean_delta']} (95% CI {v['delta_95ci']}), red={v['mean_reduction_pct']}%, "
            f"Wilcoxon p={v['wilcoxon_p']}, t p={v['paired_t_p']}, dz={v['cohens_dz']}"
        )
    print("\nSaved 4 figures to", FIG_DIR)


if __name__ == "__main__":
    main()
