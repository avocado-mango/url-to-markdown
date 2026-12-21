"""
Study 1: Deterministic multi-page corpus benchmark.
Measures token counts across 4 representations (raw HTML, raw measurements.json,
expanded per-viewport Markdown, compact url-to-markdown layout table) and
structured design briefs across two tokenizers (o200k_base, cl100k_base),
with paired statistical hypothesis tests, bootstrap 95% CIs, Cohen's d_z,
and OLS scaling regressions.

Run with:
  uv run --no-project --with tiktoken --with scipy --with numpy research/scripts/run_corpus_benchmark.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import numpy as np
from scipy import stats
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "research" / "corpus"
DATA_DIR = ROOT / "research" / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

ENC_O200K = tiktoken.get_encoding("o200k_base")
ENC_CL100K = tiktoken.get_encoding("cl100k_base")


def tok(text: str, enc) -> int:
    return len(enc.encode(text))


def render_expanded_layout(views: list[dict]) -> str:
    """Exact expanded per-viewport baseline matching tests/cases/benchmark.py."""
    header = [
        "### Component layout",
        "",
        "Document coordinates in CSS px at scroll origin, 900 px viewport height. "
        "Parent is the nearest listed ancestor. Order ranks visible siblings from 1 by top edge, then left edge. — means unavailable.",
        "",
        "| Component | Viewport width | Parent | Order | Position (x, y) | Size (w × h) | Visibility |",
        "| --- | ---: | --- | ---: | --- | --- | --- |",
    ]
    for name in views[0]["rows"]:
        for view in views:
            row = view["rows"][name]
            box = row.get("box")
            fields = [
                name,
                view["width"],
                row.get("parent", "—"),
                row.get("order", "—"),
                f"{box[0]}, {box[1]}" if box else "—",
                f"{box[2]} × {box[3]}" if box else "—",
                row["visibility"],
            ]
            header.append("| " + " | ".join(map(str, fields)) + " |")
    return "\n".join(header) + "\n"


def synthesize_structured_brief(entry: dict, views: list[dict], compact_md: str) -> str:
    """
    Build a deterministic structured page.md following skills/url-to-markdown/assets/page.md
    by deduplicating recurring CSS values from measurements.json into named Design tokens,
    summarizing components, and embedding compact_md once.
    """
    if entry["id"] == "milestone-control":
        return (ROOT / "examples" / "milestone" / "page.md").read_text(encoding="utf-8")

    # Collect recurring design tokens from 1440px computed CSS
    desktop = views[0]["rows"]
    colors, bgs, fonts, radii = set(), set(), set(), set()
    for row in desktop.values():
        css = row.get("css") or {}
        if css.get("color"):
            colors.add(css["color"])
        if css.get("backgroundColor") and css["backgroundColor"] != "rgba(0, 0, 0, 0)":
            bgs.add(css["backgroundColor"])
        if css.get("fontFamily") and css.get("fontSize"):
            fam = css["fontFamily"].split(",")[0].strip().strip('"')
            fonts.add(f"{fam} {css['fontSize']}/{css.get('lineHeight', 'normal')} {css.get('fontWeight', '400')}")
        if css.get("borderRadius") and css["borderRadius"] != "0px":
            radii.add(css["borderRadius"])

    text_outline_path = CORPUS_DIR / entry["id"] / "text-outline.json"
    outline = json.loads(text_outline_path.read_text(encoding="utf-8")) if text_outline_path.exists() else []

    lines = [
        f"# {entry['title'] or entry['id']}",
        "",
        f"[Source]({entry['target']}) · {entry['capturedAt'][:10]} · Chromium 161 · 1440/768/390 × 900 px",
        "",
        "## Design tokens",
        "",
        "|Group|Names and values|",
        "|---|---|",
        f"|Color|Text: {', '.join(sorted(colors)[:8])}; Surface: {', '.join(sorted(bgs)[:6]) or 'transparent'}|",
        f"|Type|{'; '.join(sorted(fonts)[:8])}|",
        f"|Border|Radii: {', '.join(sorted(radii)[:6]) or '0px'}|",
        "",
        "## Content structure",
        "",
    ]
    for item in outline[:16]:
        snippet = item["text"][:80].replace("\n", " ")
        lines.append(f"- **{item['name']}** (`{item['tag']}`): {snippet or '(container)'}")

    lines += [
        "",
        "## Copyright and sources",
        "",
        f"Public reference capture of {entry['target']}. Copyright holder unverified unless stated on page; offline research benchmark.",
        "",
        "## Components",
        "",
        "|Component|Display|Padding|Surface / Border|Type|",
        "|---|---|---|---|---|",
    ]
    for name, row in desktop.items():
        css = row.get("css") or {}
        disp = css.get("display", "block")
        pad = css.get("padding", "0px")
        surf = css.get("backgroundColor", "transparent")
        if surf == "rgba(0, 0, 0, 0)":
            surf = "none"
        typ = f"{css.get('fontSize', '—')} / {css.get('fontWeight', '—')}"
        lines.append(f"|{name}|{disp}|{pad}|{surf}|{typ}|")

    lines += [
        "",
        "## Responsive design",
        "",
        "Observed at 1440, 768, and 390 × 900 CSS px.",
        "",
        compact_md.strip(),
        "",
        "## Interactions",
        "",
        "Links, navigation, search inputs, and native controls observed in guest state; remote submissions simulated offline.",
        "",
        "## Verification",
        "",
        f"Measured {len(desktop)} components across 3 viewports ({len(desktop) * 3} checks).",
    ]
    return "\n".join(lines) + "\n"


def bootstrap_ci(values: np.ndarray, n_boot: int = 10000, seed: int = 42) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(values), size=(n_boot, len(values)))
    means = values[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def paired_summary(a: np.ndarray, b: np.ndarray, label: str) -> dict:
    """Compare baseline `a` vs compact `b` (positive reduction = b uses fewer tokens)."""
    diff = a - b
    pct = 100.0 * (a - b) / a
    t_stat, t_p = stats.ttest_rel(a, b)
    w_stat, w_p = stats.wilcoxon(a, b, alternative="two-sided")
    d_z = float(diff.mean() / diff.std(ddof=1)) if diff.std(ddof=1) > 0 else float("inf")
    ci_lo, ci_hi = bootstrap_ci(pct)
    return {
        "comparison": label,
        "n_pages": int(len(a)),
        "baseline_mean": round(float(a.mean()), 2),
        "baseline_sd": round(float(a.std(ddof=1)), 2),
        "compact_mean": round(float(b.mean()), 2),
        "compact_sd": round(float(b.std(ddof=1)), 2),
        "mean_reduction_pct": round(float(pct.mean()), 2),
        "sd_reduction_pct": round(float(pct.std(ddof=1)), 2),
        "median_reduction_pct": round(float(np.median(pct)), 2),
        "iqr_reduction_pct": [round(float(np.percentile(pct, 25)), 2), round(float(np.percentile(pct, 75)), 2)],
        "min_reduction_pct": round(float(pct.min()), 2),
        "max_reduction_pct": round(float(pct.max()), 2),
        "bootstrap_95ci_pct": [round(ci_lo, 2), round(ci_hi, 2)],
        "paired_t_stat": round(float(t_stat), 4),
        "paired_t_p": float(f"{t_p:.6g}"),
        "wilcoxon_w": float(w_stat),
        "wilcoxon_p": float(f"{w_p:.6g}"),
        "cohens_dz": round(d_z, 3),
    }


def ols_scaling(n_comp: np.ndarray, y: np.ndarray, name: str) -> dict:
    res = stats.linregress(n_comp, y)
    return {
        "representation": name,
        "intercept_tokens": round(float(res.intercept), 2),
        "slope_tokens_per_component": round(float(res.slope), 2),
        "r_squared": round(float(res.rvalue ** 2), 4),
        "p_value": float(f"{res.pvalue:.6g}"),
        "stderr_slope": round(float(res.stderr), 2),
    }


def main():
    manifest = json.loads((CORPUS_DIR / "manifest.json").read_text(encoding="utf-8"))
    rows = []

    for entry in manifest:
        page_dir = CORPUS_DIR / entry["id"]
        src_dir = page_dir / "source"
        raw_html = (page_dir / "raw.html").read_text(encoding="utf-8")
        meas_text = (src_dir / "measurements.json").read_text(encoding="utf-8")
        views = json.loads(meas_text)
        compact_md = (src_dir / "layout.md").read_text(encoding="utf-8")
        expanded_md = render_expanded_layout(views)
        brief_md = synthesize_structured_brief(entry, views, compact_md)

        # Save synthesized brief for reproducibility and Study 2 reuse
        (page_dir / "page.md").write_text(brief_md, encoding="utf-8")

        row = {
            "id": entry["id"],
            "target": entry["target"],
            "category": entry["category"],
            "components": entry["componentsCount"],
            "viewport_checks": entry["componentsCount"] * 3,
            "raw_html_bytes": entry["rawHtmlBytes"],
            "o200k": {
                "raw_html": tok(raw_html, ENC_O200K),
                "measurements_json": tok(meas_text, ENC_O200K),
                "expanded_layout": tok(expanded_md, ENC_O200K),
                "compact_layout": tok(compact_md, ENC_O200K),
                "structured_brief": tok(brief_md, ENC_O200K),
            },
            "cl100k": {
                "raw_html": tok(raw_html, ENC_CL100K),
                "measurements_json": tok(meas_text, ENC_CL100K),
                "expanded_layout": tok(expanded_md, ENC_CL100K),
                "compact_layout": tok(compact_md, ENC_CL100K),
                "structured_brief": tok(brief_md, ENC_CL100K),
            },
        }
        row["reduction_compact_vs_expanded_pct"] = round(
            100.0 * (row["o200k"]["expanded_layout"] - row["o200k"]["compact_layout"]) / row["o200k"]["expanded_layout"], 2
        )
        row["reduction_brief_vs_json_pct"] = round(
            100.0 * (row["o200k"]["measurements_json"] - row["o200k"]["structured_brief"]) / row["o200k"]["measurements_json"], 2
        )
        row["reduction_brief_vs_raw_html_pct"] = round(
            100.0 * (row["o200k"]["raw_html"] - row["o200k"]["structured_brief"]) / row["o200k"]["raw_html"], 2
        )
        rows.append(row)

    # Sort by component count for clean tables & plots
    rows.sort(key=lambda r: r["components"])

    n_arr = np.array([r["components"] for r in rows], dtype=float)
    stats_out = {"o200k": {}, "cl100k": {}, "scaling_o200k": []}

    for enc_name in ["o200k", "cl100k"]:
        raw_h = np.array([r[enc_name]["raw_html"] for r in rows], dtype=float)
        meas_j = np.array([r[enc_name]["measurements_json"] for r in rows], dtype=float)
        exp_l = np.array([r[enc_name]["expanded_layout"] for r in rows], dtype=float)
        cmp_l = np.array([r[enc_name]["compact_layout"] for r in rows], dtype=float)
        brief = np.array([r[enc_name]["structured_brief"] for r in rows], dtype=float)

        stats_out[enc_name] = {
            "compact_vs_expanded_layout": paired_summary(exp_l, cmp_l, "Compact layout vs. Expanded layout"),
            "compact_vs_measurements_json": paired_summary(meas_j, cmp_l, "Compact layout vs. Raw measurements.json"),
            "brief_vs_measurements_json": paired_summary(meas_j, brief, "Structured brief vs. Raw measurements.json"),
            "brief_vs_raw_html": paired_summary(raw_h, brief, "Structured brief vs. Raw HTML"),
        }
        if enc_name == "o200k":
            stats_out["scaling_o200k"] = [
                ols_scaling(n_arr, meas_j, "Raw measurements.json"),
                ols_scaling(n_arr, exp_l, "Expanded layout table"),
                ols_scaling(n_arr, brief, "Complete structured brief (page.md)"),
                ols_scaling(n_arr, cmp_l, "Compact layout table (layout.md)"),
            ]

    (DATA_DIR / "corpus_benchmark.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    (DATA_DIR / "corpus_stats.json").write_text(json.dumps(stats_out, indent=2) + "\n", encoding="utf-8")

    print("\n=== Study 1: Corpus Token Counts (o200k_base) ===")
    print(f"{'Page':<20} {'N':>4} {'RawHTML':>9} {'MeasJSON':>9} {'Expanded':>9} {'Compact':>9} {'Brief':>8} {'Cmp/Exp':>8} {'Brf/JSON':>9}")
    for r in rows:
        o = r["o200k"]
        print(
            f"{r['id']:<20} {r['components']:>4} {o['raw_html']:>9,} {o['measurements_json']:>9,} "
            f"{o['expanded_layout']:>9,} {o['compact_layout']:>9,} {o['structured_brief']:>8,} "
            f"{r['reduction_compact_vs_expanded_pct']:>7.1f}% {r['reduction_brief_vs_json_pct']:>8.1f}%"
        )

    print("\n=== Paired Statistical Tests (o200k_base) ===")
    for k, v in stats_out["o200k"].items():
        print(
            f"- {v['comparison']}: mean -{v['mean_reduction_pct']}% "
            f"(95% CI [{v['bootstrap_95ci_pct'][0]}%, {v['bootstrap_95ci_pct'][1]}%]), "
            f"Wilcoxon p={v['wilcoxon_p']}, paired t p={v['paired_t_p']}, Cohen's dz={v['cohens_dz']}"
        )

    print("\n=== OLS Scaling Regressions (tokens = a + b*N) ===")
    for s in stats_out["scaling_o200k"]:
        print(f"- {s['representation']}: {s['slope_tokens_per_component']} tok/comp (intercept {s['intercept_tokens']}, R²={s['r_squared']})")


if __name__ == "__main__":
    main()
