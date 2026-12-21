"""
Phase 1 Statistical Audit:
1. Scrubs local home-directory paths from layout_error traces in study2_64_trials.json.
2. Audits Study 1 (N=100) and Study 2 (N=34 pairs / 68 runs across 11 distinct pages),
   explicitly reporting BOTH mean-of-pair-reductions and ratio-of-means reductions.
3. Computes page-clustered bootstrap 95% CIs (resampling over the 11 distinct pages,
   10,000 resamples) to account for multi-model statistical dependence on shared pages.
4. Fits Linear Mixed-Effects Models (outcome ~ condition + (1 | page)) via statsmodels.

Run with:
  uv run --no-project --with numpy --with scipy --with pandas --with statsmodels research/scripts/audit_and_mixed_effects.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "research" / "data"


def scrub_local_paths():
    p = DATA_DIR / "study2_64_trials.json"
    txt = p.read_text(encoding="utf-8")
    cleaned = re.sub(r"file:///Users/[^/]+/url-to-markdown-research/", "", txt)
    cleaned = re.sub(r"/Users/[^/]+/url-to-markdown-research/", "", cleaned)
    if cleaned != txt:
        p.write_text(cleaned, encoding="utf-8")
        print("Scrubbed local paths from research/data/study2_64_trials.json")


def page_clustered_bootstrap(df: pd.DataFrame, col: str, n_boot: int = 10000, seed: int = 42) -> list[float]:
    """Resample distinct pages with replacement to account for within-page clustering."""
    pages = df["page"].unique()
    by_page = {pg: df.loc[df["page"] == pg, col].to_numpy(dtype=float) for pg in pages}
    rng = np.random.default_rng(seed)
    boot_means = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        sampled = rng.choice(pages, size=len(pages), replace=True)
        vals = np.concatenate([by_page[pg] for pg in sampled])
        boot_means[i] = vals.mean()
    lo, hi = np.percentile(boot_means, [2.5, 97.5])
    return [round(float(lo), 2), round(float(hi), 2)]


def fit_mixed_lm(long_df: pd.DataFrame, y_col: str) -> dict:
    """Fit y ~ C(condition, Treatment('baseline_raw')) + (1 | page)."""
    md = smf.mixedlm(f"{y_col} ~ C(condition, Treatment('baseline_raw'))", long_df, groups=long_df["page"])
    mdf = md.fit(reml=True, method="lbfgs")
    key = [k for k in mdf.params.index if "structured_template" in k][0]
    beta = float(mdf.params[key])
    se = float(mdf.bse[key])
    z_val = float(mdf.tvalues[key])
    p_val = float(mdf.pvalues[key])
    var_page = float(mdf.cov_re.iloc[0, 0])
    var_resid = float(mdf.scale)
    icc = var_page / (var_page + var_resid) if (var_page + var_resid) > 0 else 0.0
    return {
        "n_obs": int(len(long_df)),
        "n_pages": int(long_df["page"].nunique()),
        "beta_structured_vs_raw": round(beta, 2),
        "se": round(se, 2),
        "z_stat": round(z_val, 3),
        "p_value": float(f"{p_val:.6g}"),
        "ci95": [round(beta - 1.96 * se, 2), round(beta + 1.96 * se, 2)],
        "page_icc": round(icc, 3),
    }


def main():
    scrub_local_paths()

    s1_rows = json.loads((DATA_DIR / "study1_100_benchmark.json").read_text(encoding="utf-8"))
    s2_orig = json.loads((DATA_DIR / "live_trials.json").read_text(encoding="utf-8"))
    s2_new = json.loads((DATA_DIR / "study2_64_trials.json").read_text(encoding="utf-8"))
    s2_all = s2_orig + s2_new

    # Study 1 ratio-of-means vs mean-of-ratios audit
    s1_audit = {}
    for label, b_key, c_key in [
        ("compact_vs_expanded", "expanded_layout", "compact_layout"),
        ("compact_vs_json", "measurements_json", "compact_layout"),
        ("brief_vs_json", "measurements_json", "structured_brief"),
        ("brief_vs_raw_html", "raw_html", "structured_brief"),
    ]:
        b = np.array([r["o200k"][b_key] for r in s1_rows], dtype=float)
        c = np.array([r["o200k"][c_key] for r in s1_rows], dtype=float)
        mean_of_ratios = float(np.mean(100.0 * (b - c) / b))
        ratio_of_means = float(100.0 * (b.mean() - c.mean()) / b.mean())
        s1_audit[label] = {
            "n_pages": len(s1_rows),
            "baseline_mean": round(float(b.mean()), 1),
            "compact_mean": round(float(c.mean()), 1),
            "mean_of_pair_reductions_pct": round(mean_of_ratios, 2),
            "ratio_of_means_reduction_pct": round(ratio_of_means, 2),
        }

    # Study 2 paired & long-format dataframes
    by_k = {(r["model"], r["page"], r["condition"]): r for r in s2_all}
    pair_rows = []
    long_all = []
    long_valid = []
    seen = set()

    for r in s2_all:
        k = (r["model"], r["page"])
        if k in seen:
            continue
        b = by_k.get((r["model"], r["page"], "baseline_raw"))
        s = by_k.get((r["model"], r["page"], "structured_template"))
        if not (b and s):
            continue
        seen.add(k)
        both_valid = bool(b["evaluation"].get("layout_ok") and s["evaluation"].get("layout_ok"))
        pair_rows.append({
            "model": r["model"],
            "page": r["page"],
            "both_valid": both_valid,
            "base_tok": b["total_tokens_o200k"],
            "struct_tok": s["total_tokens_o200k"],
            "tok_diff": s["total_tokens_o200k"] - b["total_tokens_o200k"],
            "tok_red_pct": 100.0 * (b["total_tokens_o200k"] - s["total_tokens_o200k"]) / b["total_tokens_o200k"],
            "base_time": b["wall_time_s"],
            "struct_time": s["wall_time_s"],
            "time_diff": s["wall_time_s"] - b["wall_time_s"],
            "time_red_pct": 100.0 * (b["wall_time_s"] - s["wall_time_s"]) / b["wall_time_s"],
            "base_sim": b["evaluation"]["mean_pixel_similarity_pct"],
            "struct_sim": s["evaluation"]["mean_pixel_similarity_pct"],
            "sim_diff": s["evaluation"]["mean_pixel_similarity_pct"] - b["evaluation"]["mean_pixel_similarity_pct"],
            "base_pass": b["evaluation"]["component_pass_rate_pct"],
            "struct_pass": s["evaluation"]["component_pass_rate_pct"],
            "pass_diff": s["evaluation"]["component_pass_rate_pct"] - b["evaluation"]["component_pass_rate_pct"],
        })
        for cond, rec in [("baseline_raw", b), ("structured_template", s)]:
            row_l = {
                "model": r["model"],
                "page": r["page"],
                "condition": cond,
                "tokens": float(rec["total_tokens_o200k"]),
                "wall_time": float(rec["wall_time_s"]),
                "pixel_sim": float(rec["evaluation"]["mean_pixel_similarity_pct"]),
                "comp_pass": float(rec["evaluation"]["component_pass_rate_pct"]),
            }
            long_all.append(row_l)
            if both_valid:
                long_valid.append(row_l)

    pdf = pd.DataFrame(pair_rows)
    vpdf = pdf[pdf["both_valid"]].copy()
    ldf_all = pd.DataFrame(long_all)
    ldf_val = pd.DataFrame(long_valid)

    s2_audit = {
        "n_pairs": int(len(pdf)),
        "n_distinct_pages": int(pdf["page"].nunique()),
        "n_both_valid_pairs": int(len(vpdf)),
        "n_distinct_valid_pages": int(vpdf["page"].nunique()),
        "tokens": {
            "baseline_mean": round(float(pdf["base_tok"].mean()), 1),
            "structured_mean": round(float(pdf["struct_tok"].mean()), 1),
            "mean_of_pair_reductions_pct": round(float(pdf["tok_red_pct"].mean()), 2),
            "ratio_of_means_reduction_pct": round(float(100.0 * (pdf["base_tok"].mean() - pdf["struct_tok"].mean()) / pdf["base_tok"].mean()), 2),
            "page_clustered_95ci_red_pct": page_clustered_bootstrap(pdf, "tok_red_pct"),
            "mixed_lm": fit_mixed_lm(ldf_all, "tokens"),
        },
        "wall_time_s": {
            "baseline_mean": round(float(pdf["base_time"].mean()), 2),
            "structured_mean": round(float(pdf["struct_time"].mean()), 2),
            "mean_of_pair_reductions_pct": round(float(pdf["time_red_pct"].mean()), 2),
            "ratio_of_means_reduction_pct": round(float(100.0 * (pdf["base_time"].mean() - pdf["struct_time"].mean()) / pdf["base_time"].mean()), 2),
            "page_clustered_95ci_diff_s": page_clustered_bootstrap(pdf, "time_diff"),
            "mixed_lm": fit_mixed_lm(ldf_all, "wall_time"),
        },
        "pixel_similarity_valid_pct": {
            "baseline_mean": round(float(vpdf["base_sim"].mean()), 2),
            "structured_mean": round(float(vpdf["struct_sim"].mean()), 2),
            "mean_diff_pp": round(float(vpdf["sim_diff"].mean()), 2),
            "page_clustered_95ci_diff_pp": page_clustered_bootstrap(vpdf, "sim_diff"),
            "mixed_lm": fit_mixed_lm(ldf_val, "pixel_sim"),
        },
        "component_pass_valid_pct": {
            "baseline_mean": round(float(vpdf["base_pass"].mean()), 2),
            "structured_mean": round(float(vpdf["struct_pass"].mean()), 2),
            "mean_diff_pp": round(float(vpdf["pass_diff"].mean()), 2),
            "page_clustered_95ci_diff_pp": page_clustered_bootstrap(vpdf, "pass_diff"),
            "mixed_lm": fit_mixed_lm(ldf_val, "comp_pass"),
        },
    }

    audit_out = {"study1_audit": s1_audit, "study2_audit": s2_audit}
    (DATA_DIR / "phase1_audit.json").write_text(json.dumps(audit_out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit_out, indent=2))


if __name__ == "__main__":
    main()
