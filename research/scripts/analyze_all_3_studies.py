"""
Master statistical analysis and 300-DPI figure generator for all 3 studies:
  - Study 1: N=100 webpages (50 SaaS + 50 Fortune 500)
  - Study 2: 32 paired live trials (8 pages x 4 frontier models = 64 runs) + formal TOST equivalence
  - Study 3: 10 world-famous paintings (paintings_template.md vs. unstructured Wikipedia prose)

Run with:
  uv run --no-project --with numpy --with scipy --with matplotlib research/scripts/analyze_all_3_studies.py
"""
from __future__ import annotations

import json
import math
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


def tost_paired(base: np.ndarray, struct: np.ndarray, margin: float, alpha: float = 0.05) -> dict:
    diff = struct - base
    n = len(diff)
    mean_d = float(diff.mean())
    se = float(diff.std(ddof=1) / math.sqrt(n))
    df = n - 1
    t_low = (mean_d - (-margin)) / se
    t_high = (mean_d - margin) / se
    p_low = float(1.0 - stats.t.cdf(t_low, df))
    p_high = float(stats.t.cdf(t_high, df))
    p_tost = max(p_low, p_high)
    # 90% CI corresponds to alpha=0.05 TOST
    t90 = float(stats.t.ppf(1.0 - alpha, df))
    ci90 = [round(mean_d - t90 * se, 2), round(mean_d + t90 * se, 2)]
    return {
        "margin_pp": margin,
        "mean_diff_pp": round(mean_d, 2),
        "ci90_pp": ci90,
        "p_tost": float(f"{p_tost:.6g}"),
        "equivalent_at_alpha_0_05": bool(p_tost < alpha),
    }


def paired_stats(base: np.ndarray, struct: np.ndarray, pct_mode: bool = False) -> dict:
    diff = base - struct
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


def plot_fig1_study1_100(s1_rows: list[dict]):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.5))
    reps = ["raw_html", "measurements_json", "expanded_layout", "structured_brief", "compact_layout"]
    rep_lbls = ["Raw\nHTML", "Raw\nJSON", "Expanded\nTable", "Structured\nBrief", "Compact\nLayout"]
    colors = ["#94a3b8", "#ef4444", "#f59e0b", "#2563eb", "#0f766e"]

    data = [[r["o200k"][k] for r in s1_rows] for k in reps]
    bp = ax1.boxplot(data, tick_labels=rep_lbls, patch_artist=True, showfliers=False)
    for patch, col in zip(bp["boxes"], colors):
        patch.set_facecolor(col)
        patch.set_alpha(0.75)
    ax1.set_yscale("log")
    ax1.set_ylabel("Tokens (o200k_base, log scale)")
    ax1.set_title("A. Token Distribution Across N=100 Webpages")

    saas = [r for r in s1_rows if r["category"] == "SaaS"]
    f500 = [r for r in s1_rows if r["category"] == "Fortune 500"]
    x = np.arange(3)
    w = 0.35
    cats = ["reduction_compact_vs_expanded_pct", "reduction_brief_vs_json_pct", "reduction_brief_vs_raw_html_pct"]
    cat_lbls = ["Compact vs.\nExpanded", "Brief vs.\nRaw JSON", "Brief vs.\nRaw HTML"]
    m_saas = [np.mean([r[c] for r in saas]) for c in cats]
    m_f500 = [np.mean([r[c] for r in f500]) for c in cats]
    ax2.bar(x - w/2, m_saas, w, label=f"SaaS (n={len(saas)})", color="#2563eb")
    ax2.bar(x + w/2, m_f500, w, label=f"Fortune 500 (n={len(f500)})", color="#0f766e")
    ax2.set_ylim(0, 110)
    ax2.set_ylabel("Mean Token Reduction (%)")
    ax2.set_title("B. SaaS vs. Fortune 500 Compression Parity")
    ax2.set_xticks(x)
    ax2.set_xticklabels(cat_lbls)
    ax2.legend()
    for i, (ms, mf) in enumerate(zip(m_saas, m_f500)):
        ax2.text(i - w/2, ms + 1.5, f"-{ms:.1f}%", ha="center", fontsize=8, fontweight="bold")
        ax2.text(i + w/2, mf + 1.5, f"-{mf:.1f}%", ha="center", fontsize=8, fontweight="bold")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_representation_tokens.png")
    plt.close(fig)


def plot_fig2_scaling(s1_rows: list[dict]):
    # Combine with original 8-page low-N corpus for broad N=[6..35] scaling visibility
    low_n = json.loads((DATA_DIR / "corpus_benchmark.json").read_text(encoding="utf-8"))
    all_rows = s1_rows + low_n
    n = np.array([r["components"] for r in all_rows], dtype=float)
    meas = np.array([r["o200k"]["measurements_json"] for r in all_rows], dtype=float)
    exp = np.array([r["o200k"]["expanded_layout"] for r in all_rows], dtype=float)
    brf = np.array([r["o200k"]["structured_brief"] for r in all_rows], dtype=float)
    cmp = np.array([r["o200k"]["compact_layout"] for r in all_rows], dtype=float)

    x_line = np.linspace(4, 37, 100)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))
    for y, col, lbl, mk in [
        (meas, "#ef4444", "Raw measurements.json", "o"),
        (exp, "#f59e0b", "Expanded layout", "s"),
        (brf, "#2563eb", "Structured brief (page.md)", "^"),
        (cmp, "#0f766e", "Compact layout (layout.md)", "D"),
    ]:
        res = stats.linregress(n, y)
        ax1.scatter(n, y, color=col, marker=mk, s=20, alpha=0.45)
        ax1.plot(x_line, res.intercept + res.slope * x_line, color=col, lw=2, label=f"{lbl}: {res.slope:.1f} tok/comp (R²={res.rvalue**2:.3f})")
    ax1.set_yscale("log")
    ax1.set_xlabel("Measured components (N)")
    ax1.set_ylabel("Tokens (o200k_base, log scale)")
    ax1.set_title(f"A. Full-Range Scaling (N={len(all_rows)} Webpages)")
    ax1.legend(fontsize=7.5, loc="lower right")

    for y, col, lbl, mk in [
        (exp, "#f59e0b", "Expanded layout", "s"),
        (brf, "#2563eb", "Structured brief", "^"),
        (cmp, "#0f766e", "Compact layout", "D"),
    ]:
        res = stats.linregress(n, y)
        ax2.scatter(n, y, color=col, marker=mk, s=22, alpha=0.45)
        ax2.plot(x_line, res.intercept + res.slope * x_line, color=col, lw=2, label=f"{lbl}: {res.slope:.1f} tok/comp")
    ax2.set_xlabel("Measured components (N)")
    ax2.set_ylabel("Tokens (o200k_base, linear scale)")
    ax2.set_title("B. Markdown Scaling Slopes")
    ax2.legend(fontsize=8.5, loc="upper left")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_scaling_law.png")
    plt.close(fig)


def plot_fig3_study2(trials: list[dict]):
    models = [m for m in MODEL_ORDER if any(r["model"] == m for r in trials)]
    x = np.arange(len(models))
    w = 0.36
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.4))

    b_tok = [np.mean([r["total_tokens_o200k"] for r in trials if r["model"] == m and r["condition"] == "baseline_raw"]) for m in models]
    s_tok = [np.mean([r["total_tokens_o200k"] for r in trials if r["model"] == m and r["condition"] == "structured_template"]) for m in models]
    axes[0].bar(x - w/2, b_tok, w, label="Raw Baseline", color="#94a3b8")
    axes[0].bar(x + w/2, s_tok, w, label="Structured Template", color="#0f766e")
    axes[0].set_title("A. Mean Total Tokens (8 Pages)")
    axes[0].set_ylabel("Tokens (o200k_base)")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([MODEL_LABELS[m] for m in models], rotation=18, ha="right", fontsize=8.5)
    axes[0].legend(fontsize=8)
    for i, (bt, st) in enumerate(zip(b_tok, s_tok)):
        axes[0].text(i + w/2, st + 1500, f"-{100*(bt-st)/bt:.0f}%", ha="center", fontsize=8, fontweight="bold", color="#0f766e")

    b_lat = [np.mean([r["wall_time_s"] for r in trials if r["model"] == m and r["condition"] == "baseline_raw"]) for m in models]
    s_lat = [np.mean([r["wall_time_s"] for r in trials if r["model"] == m and r["condition"] == "structured_template"]) for m in models]
    axes[1].bar(x - w/2, b_lat, w, label="Raw Baseline", color="#94a3b8")
    axes[1].bar(x + w/2, s_lat, w, label="Structured Template", color="#2563eb")
    axes[1].set_title("B. Mean Wall-Clock Latency")
    axes[1].set_ylabel("Seconds")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([MODEL_LABELS[m] for m in models], rotation=18, ha="right", fontsize=8.5)
    axes[1].legend(fontsize=8)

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
        axes[2].text(i - w/2, bs + 1.5, f"{bs:.1f}%", ha="center", fontsize=7.5)
        axes[2].text(i + w/2, ss + 1.5, f"{ss:.1f}%", ha="center", fontsize=7.5, fontweight="bold")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_live_model_comparison.png")
    plt.close(fig)


def plot_fig4_pareto(trials: list[dict], pages: list[str]):
    fig, ax = plt.subplots(figsize=(9.0, 5.0))
    by_key = {(r["model"], r["page"], r["condition"]): r for r in trials}
    plotted = set()
    for m in MODEL_ORDER:
        col = MODEL_COLORS[m]
        for pid in pages:
            b = by_key.get((m, pid, "baseline_raw"))
            s = by_key.get((m, pid, "structured_template"))
            if not b or not s:
                continue
            bx, by = b["total_tokens_o200k"], b["evaluation"]["mean_pixel_similarity_pct"]
            sx, sy = s["total_tokens_o200k"], s["evaluation"]["mean_pixel_similarity_pct"]
            lbl = MODEL_LABELS[m] if m not in plotted else None
            plotted.add(m)
            ax.scatter(bx, by, color=col, marker="o", s=45, alpha=0.45, edgecolors="#1e293b", linewidths=0.5)
            ax.scatter(sx, sy, color=col, marker="*", s=130, label=lbl, edgecolors="#1e293b", linewidths=0.5, zorder=5)
            ax.annotate("", xy=(sx, sy), xytext=(bx, by), arrowprops=dict(arrowstyle="->", color=col, alpha=0.35, lw=1.0))

    ax.scatter([], [], color="#475569", marker="o", s=50, label="Raw Baseline (○)")
    ax.scatter([], [], color="#475569", marker="*", s=120, label="Structured Template (★)")
    ax.set_xscale("log")
    ax.set_xlabel("Total Payload Tokens (o200k_base, log scale)")
    ax.set_ylabel("Mean Viewport Pixel Similarity (%)")
    ax.set_title("Study 2: Token–Fidelity Pareto Shift Across 32 Paired Trials (8 SaaS & Fortune 500 Pages × 4 Models)")
    ax.set_ylim(-5, 108)
    ax.legend(fontsize=8.5, loc="lower left", ncol=2)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig4_pareto_tokens_vs_similarity.png")
    plt.close(fig)


def plot_fig5_study3_paintings(p_rows: list[dict]):
    by_k = {(r["id"], r["condition"]): r for r in p_rows}
    ids = list(dict.fromkeys(r["id"] for r in p_rows))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))

    x = np.arange(len(ids))
    w = 0.36
    b_tok = [by_k[(i, "baseline_prose")]["prompt_tokens_o200k"] for i in ids]
    s_tok = [by_k[(i, "structured_template")]["prompt_tokens_o200k"] for i in ids]
    ax1.bar(x - w/2, b_tok, w, label="Unstructured Prose", color="#94a3b8")
    ax1.bar(x + w/2, s_tok, w, label="paintings_template.md", color="#0f766e")
    ax1.set_xticks(x)
    ax1.set_xticklabels([i.replace("-", "\n") for i in ids], fontsize=7.5)
    ax1.set_ylabel("Prompt Tokens (o200k_base)")
    ax1.set_title("A. Prompt Tokens Across 10 World-Famous Paintings")
    ax1.legend(fontsize=8)

    metrics = ["ssim", "palette_corr", "compositional_cosine"]
    m_lbls = ["SSIM\n(Structure)", "Palette\nCorrelation", "Compositional\nCosine (32×32)"]
    mx = np.arange(len(metrics))
    bm = [np.mean([by_k[(i, "baseline_prose")][m] for i in ids]) for m in metrics]
    sm = [np.mean([by_k[(i, "structured_template")][m] for i in ids]) for m in metrics]
    ax2.bar(mx - w/2, bm, w, label="Unstructured Prose", color="#94a3b8")
    ax2.bar(mx + w/2, sm, w, label="paintings_template.md", color="#7c3aed")
    ax2.set_xticks(mx)
    ax2.set_xticklabels(m_lbls)
    ax2.set_ylim(0, 1.08)
    ax2.set_ylabel("Similarity Score (0–1)")
    ax2.set_title("B. Visual & Compositional Fidelity vs. Reference Paintings")
    ax2.legend(fontsize=8)
    for i, (b, s) in enumerate(zip(bm, sm)):
        ax2.text(i - w/2, b + 0.02, f"{b:.3f}", ha="center", fontsize=8)
        ax2.text(i + w/2, s + 0.02, f"{s:.3f}", ha="center", fontsize=8, fontweight="bold")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig5_study3_paintings.png")
    plt.close(fig)


def main():
    s1_rows = json.loads((DATA_DIR / "study1_100_benchmark.json").read_text(encoding="utf-8"))
    s1_stats = json.loads((DATA_DIR / "study1_100_stats.json").read_text(encoding="utf-8"))
    pages = s1_stats["study2_selected_pages"]

    s2_trials = json.loads((DATA_DIR / "study2_64_trials.json").read_text(encoding="utf-8"))
    s2_orig = json.loads((DATA_DIR / "live_trials.json").read_text(encoding="utf-8"))

    def extract_pairs(trial_list: list[dict]) -> list[tuple[dict, dict]]:
        by_k = {(r["model"], r["page"], r["condition"]): r for r in trial_list}
        out = []
        seen = set()
        for r in trial_list:
            k = (r["model"], r["page"])
            if k in seen:
                continue
            b = by_k.get((r["model"], r["page"], "baseline_raw"))
            s = by_k.get((r["model"], r["page"], "structured_template"))
            if b and s:
                seen.add(k)
                out.append((b, s))
        return out

    pairs_s2 = extract_pairs(s2_trials)
    pairs_all = extract_pairs(s2_orig + s2_trials)

    def summarize_pairs(pairs: list[tuple[dict, dict]]) -> dict:
        b_tot = np.array([b["total_tokens_o200k"] for b, _ in pairs], dtype=float)
        s_tot = np.array([s["total_tokens_o200k"] for _, s in pairs], dtype=float)
        b_lat = np.array([b["wall_time_s"] for b, _ in pairs], dtype=float)
        s_lat = np.array([s["wall_time_s"] for _, s in pairs], dtype=float)
        b_sim = np.array([b["evaluation"]["mean_pixel_similarity_pct"] for b, _ in pairs], dtype=float)
        s_sim = np.array([s["evaluation"]["mean_pixel_similarity_pct"] for _, s in pairs], dtype=float)
        b_pas = np.array([b["evaluation"]["component_pass_rate_pct"] for b, _ in pairs], dtype=float)
        s_pas = np.array([s["evaluation"]["component_pass_rate_pct"] for _, s in pairs], dtype=float)

        valid_pairs = [(b, s) for b, s in pairs if b["evaluation"].get("layout_ok") and s["evaluation"].get("layout_ok")]
        vb_sim = np.array([b["evaluation"]["mean_pixel_similarity_pct"] for b, _ in valid_pairs], dtype=float)
        vs_sim = np.array([s["evaluation"]["mean_pixel_similarity_pct"] for _, s in valid_pairs], dtype=float)
        vb_pas = np.array([b["evaluation"]["component_pass_rate_pct"] for b, _ in valid_pairs], dtype=float)
        vs_pas = np.array([s["evaluation"]["component_pass_rate_pct"] for _, s in valid_pairs], dtype=float)

        b_ok = sum(1 for b, _ in pairs if b["evaluation"].get("layout_ok"))
        s_ok = sum(1 for _, s in pairs if s["evaluation"].get("layout_ok"))

        claude_p = [(b, s) for b, s in pairs if b["model"].startswith("claude-")]
        gemini_p = [(b, s) for b, s in pairs if b["model"].startswith("gemini-")]

        per_m = {}
        for m in MODEL_ORDER:
            mp = [(b, s) for b, s in pairs if b["model"] == m]
            if not mp:
                continue
            vmp = [(b, s) for b, s in mp if b["evaluation"].get("layout_ok") and s["evaluation"].get("layout_ok")]
            per_m[m] = {
                "n_pairs": len(mp),
                "n_both_valid": len(vmp),
                "baseline_valid": sum(1 for b, _ in mp if b["evaluation"].get("layout_ok")),
                "structured_valid": sum(1 for _, s in mp if s["evaluation"].get("layout_ok")),
                "baseline_mean_tokens": round(float(np.mean([b["total_tokens_o200k"] for b, _ in mp])), 1),
                "structured_mean_tokens": round(float(np.mean([s["total_tokens_o200k"] for _, s in mp])), 1),
                "token_reduction_pct": round(float(np.mean([100.0 * (b["total_tokens_o200k"] - s["total_tokens_o200k"]) / b["total_tokens_o200k"] for b, s in mp])), 2),
                "baseline_mean_time_s": round(float(np.mean([b["wall_time_s"] for b, _ in mp])), 2),
                "structured_mean_time_s": round(float(np.mean([s["wall_time_s"] for _, s in mp])), 2),
                "time_reduction_pct": round(float(np.mean([100.0 * (b["wall_time_s"] - s["wall_time_s"]) / b["wall_time_s"] for b, s in mp])), 2),
                "valid_baseline_pixel_sim_pct": round(float(np.mean([b["evaluation"]["mean_pixel_similarity_pct"] for b, _ in vmp])), 2) if vmp else None,
                "valid_structured_pixel_sim_pct": round(float(np.mean([s["evaluation"]["mean_pixel_similarity_pct"] for _, s in vmp])), 2) if vmp else None,
                "valid_baseline_comp_pass_pct": round(float(np.mean([b["evaluation"]["component_pass_rate_pct"] for b, _ in vmp])), 2) if vmp else None,
                "valid_structured_comp_pass_pct": round(float(np.mean([s["evaluation"]["component_pass_rate_pct"] for _, s in vmp])), 2) if vmp else None,
            }

        res = {
            "n_paired_trials": len(pairs),
            "n_both_valid_pairs": len(valid_pairs),
            "baseline_layout_ok": f"{b_ok}/{len(pairs)}",
            "structured_layout_ok": f"{s_ok}/{len(pairs)}",
            "total_tokens_o200k": paired_stats(b_tot, s_tot, pct_mode=True),
            "wall_time_s": paired_stats(b_lat, s_lat, pct_mode=True),
            "pixel_similarity_all_pairs_pct": paired_stats(b_sim, s_sim, pct_mode=False),
            "pixel_similarity_valid_pairs_pct": paired_stats(vb_sim, vs_sim, pct_mode=False),
            "tost_valid_pixel_sim_3pp": tost_paired(vb_sim, vs_sim, 3.0),
            "tost_valid_pixel_sim_5pp": tost_paired(vb_sim, vs_sim, 5.0),
            "component_pass_valid_pairs_pct": paired_stats(vb_pas, vs_pas, pct_mode=False),
            "per_model": per_m,
        }
        if claude_p:
            res["claude_api_cost_usd"] = paired_stats(
                np.array([b["api_cost_usd"] for b, _ in claude_p], dtype=float),
                np.array([s["api_cost_usd"] for _, s in claude_p], dtype=float),
                pct_mode=True,
            )
        if gemini_p:
            res["gemini_api_input_tokens"] = paired_stats(
                np.array([b["api_input_tokens"] for b, _ in gemini_p], dtype=float),
                np.array([s["api_input_tokens"] for _, s in gemini_p], dtype=float),
                pct_mode=True,
            )
        return res

    s2_stats = {
        "cohort_saas_f500_8pages": summarize_pairs(pairs_s2),
        "pooled_all_11pages_4models": summarize_pairs(pairs_all),
    }

    (DATA_DIR / "study2_64_stats.json").write_text(json.dumps(s2_stats, indent=2) + "\n", encoding="utf-8")

    # Plot figures using pooled 68 runs for maximum cross-model visibility
    pooled_valid = [r for r in (s2_orig + s2_trials) if r["evaluation"].get("layout_ok")]
    plot_fig1_study1_100(s1_rows)
    plot_fig2_scaling(s1_rows)
    plot_fig3_study2(pooled_valid)
    plot_fig4_pareto(pooled_valid, list(dict.fromkeys([r["page"] for r in pooled_valid])))

    s3_path = DATA_DIR / "study3_paintings_results.json"
    if s3_path.exists():
        p_rows = json.loads(s3_path.read_text(encoding="utf-8"))
        plot_fig5_study3_paintings(p_rows)

    for label, blk in [("SaaS+F500 8-page cohort", s2_stats["cohort_saas_f500_8pages"]), ("Pooled 11-page 4-model", s2_stats["pooled_all_11pages_4models"])]:
        print(f"\n=== {label} (N={blk['n_paired_trials']} pairs, {blk['n_both_valid_pairs']} both-valid, layout_ok base={blk['baseline_layout_ok']} struct={blk['structured_layout_ok']}) ===")
        for k in ["total_tokens_o200k", "wall_time_s", "pixel_similarity_valid_pairs_pct", "component_pass_valid_pairs_pct"]:
            v = blk[k]
            print(f"- {k}: base={v['baseline_mean']} -> struct={v['structured_mean']}, delta={v['mean_delta']}, red={v['mean_reduction_pct']}%, Wilcoxon p={v['wilcoxon_p']}, dz={v['cohens_dz']}")
        print("- TOST ±3pp:", blk["tost_valid_pixel_sim_3pp"])
        print("- TOST ±5pp:", blk["tost_valid_pixel_sim_5pp"])
        if "claude_api_cost_usd" in blk:
            c = blk["claude_api_cost_usd"]
            print(f"- Claude USD cost: ${c['baseline_mean']} -> ${c['structured_mean']} (-{c['mean_reduction_pct']}%, p={c['wilcoxon_p']})")
        if "gemini_api_input_tokens" in blk:
            g = blk["gemini_api_input_tokens"]
            print(f"- Gemini API input tok: {g['baseline_mean']} -> {g['structured_mean']} (-{g['mean_reduction_pct']}%, p={g['wilcoxon_p']})")
    print("\nSaved 5 figures to", FIG_DIR)


if __name__ == "__main__":
    main()
