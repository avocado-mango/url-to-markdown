"""
Study 1 (N=100): Deterministic token compression & scaling benchmark across
50 SaaS landing pages + 50 Fortune 500 company homepages (o200k_base & cl100k_base).
Also selects 8 clean, stratified pages (4 SaaS + 4 Fortune 500) for Study 2.

Run with:
  uv run --no-project --with tiktoken --with scipy --with numpy research/scripts/run_study1_100.py
"""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
from scipy import stats
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "research" / "corpus_100"
DATA_DIR = ROOT / "research" / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

ENC_O200K = tiktoken.get_encoding("o200k_base")
ENC_CL100K = tiktoken.get_encoding("cl100k_base")


def tok(text: str, enc) -> int:
    return len(enc.encode(text))


def render_expanded_layout(views: list[dict]) -> str:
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
        snippet = (item.get("text") or "")[:80].replace("\n", " ")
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
        "Navigation, disclosure controls, links, and search inputs observed in guest state; remote actions simulated offline.",
        "",
        "## Verification",
        "",
        f"Measured {len(desktop)} components across 3 viewports ({len(desktop) * 3} checks).",
    ]
    return "\n".join(lines) + "\n"


def bootstrap_ci(values: np.ndarray, n_boot: int = 10000, seed: int = 42) -> list[float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(values), size=(n_boot, len(values)))
    means = values[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return [round(float(lo), 2), round(float(hi), 2)]


def paired_summary(a: np.ndarray, b: np.ndarray, label: str) -> dict:
    diff = a - b
    pct = 100.0 * (a - b) / a
    t_stat, t_p = stats.ttest_rel(a, b)
    w_stat, w_p = stats.wilcoxon(a, b, alternative="two-sided")
    d_z = float(diff.mean() / diff.std(ddof=1)) if diff.std(ddof=1) > 0 else float("inf")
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
        "bootstrap_95ci_pct": bootstrap_ci(pct),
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


def compute_block(rows: list[dict], enc_name: str) -> dict:
    raw_h = np.array([r[enc_name]["raw_html"] for r in rows], dtype=float)
    meas_j = np.array([r[enc_name]["measurements_json"] for r in rows], dtype=float)
    exp_l = np.array([r[enc_name]["expanded_layout"] for r in rows], dtype=float)
    cmp_l = np.array([r[enc_name]["compact_layout"] for r in rows], dtype=float)
    brief = np.array([r[enc_name]["structured_brief"] for r in rows], dtype=float)
    return {
        "compact_vs_expanded_layout": paired_summary(exp_l, cmp_l, "Compact layout vs. Expanded layout"),
        "compact_vs_measurements_json": paired_summary(meas_j, cmp_l, "Compact layout vs. Raw measurements.json"),
        "brief_vs_measurements_json": paired_summary(meas_j, brief, "Structured brief vs. Raw measurements.json"),
        "brief_vs_raw_html": paired_summary(raw_h, brief, "Structured brief vs. Raw HTML"),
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
        (page_dir / "page.md").write_text(brief_md, encoding="utf-8")

        o = {
            "raw_html": tok(raw_html, ENC_O200K),
            "measurements_json": tok(meas_text, ENC_O200K),
            "expanded_layout": tok(expanded_md, ENC_O200K),
            "compact_layout": tok(compact_md, ENC_O200K),
            "structured_brief": tok(brief_md, ENC_O200K),
        }
        c = {
            "raw_html": tok(raw_html, ENC_CL100K),
            "measurements_json": tok(meas_text, ENC_CL100K),
            "expanded_layout": tok(expanded_md, ENC_CL100K),
            "compact_layout": tok(compact_md, ENC_CL100K),
            "structured_brief": tok(brief_md, ENC_CL100K),
        }
        rows.append({
            "id": entry["id"],
            "target": entry["target"],
            "category": entry["category"],
            "components": entry["componentsCount"],
            "viewport_checks": entry["componentsCount"] * 3,
            "raw_html_bytes": entry["rawHtmlBytes"],
            "o200k": o,
            "cl100k": c,
            "reduction_compact_vs_expanded_pct": round(100.0 * (o["expanded_layout"] - o["compact_layout"]) / o["expanded_layout"], 2),
            "reduction_brief_vs_json_pct": round(100.0 * (o["measurements_json"] - o["structured_brief"]) / o["measurements_json"], 2),
            "reduction_brief_vs_raw_html_pct": round(100.0 * (o["raw_html"] - o["structured_brief"]) / o["raw_html"], 2),
        })

    saas_rows = [r for r in rows if r["category"] == "SaaS"]
    f500_rows = [r for r in rows if r["category"] == "Fortune 500"]

    n_arr = np.array([r["components"] for r in rows], dtype=float)
    meas_j = np.array([r["o200k"]["measurements_json"] for r in rows], dtype=float)
    exp_l = np.array([r["o200k"]["expanded_layout"] for r in rows], dtype=float)
    cmp_l = np.array([r["o200k"]["compact_layout"] for r in rows], dtype=float)
    brief = np.array([r["o200k"]["structured_brief"] for r in rows], dtype=float)

    stats_out = {
        "n_total": len(rows),
        "n_saas": len(saas_rows),
        "n_f500": len(f500_rows),
        "o200k_all": compute_block(rows, "o200k"),
        "cl100k_all": compute_block(rows, "cl100k"),
        "o200k_saas": compute_block(saas_rows, "o200k") if len(saas_rows) >= 5 else {},
        "o200k_f500": compute_block(f500_rows, "o200k") if len(f500_rows) >= 5 else {},
        "scaling_o200k": [
            ols_scaling(n_arr, meas_j, "Raw measurements.json"),
            ols_scaling(n_arr, exp_l, "Expanded layout table"),
            ols_scaling(n_arr, brief, "Complete structured brief (page.md)"),
            ols_scaling(n_arr, cmp_l, "Compact layout table (layout.md)"),
        ],
    }

    # Pick 8 clean stratified pages (4 SaaS + 4 Fortune 500) across quantiles of raw_html size for Study 2
    def pick_4(group: list[dict]) -> list[str]:
        s = sorted(group, key=lambda r: (r["components"], r["o200k"]["raw_html"]))
        idxs = [int(round(q * (len(s) - 1))) for q in [0.15, 0.4, 0.65, 0.9]]
        chosen = []
        for idx in idxs:
            if s[idx]["id"] not in chosen:
                chosen.append(s[idx]["id"])
        for item in s:
            if len(chosen) >= 4:
                break
            if item["id"] not in chosen:
                chosen.append(item["id"])
        return chosen[:4]

    study2_pages = pick_4(saas_rows) + pick_4(f500_rows)
    stats_out["study2_selected_pages"] = study2_pages

    (DATA_DIR / "study1_100_benchmark.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    (DATA_DIR / "study1_100_stats.json").write_text(json.dumps(stats_out, indent=2) + "\n", encoding="utf-8")

    print(f"\n=== Study 1 (N={len(rows)}: {len(saas_rows)} SaaS + {len(f500_rows)} Fortune 500) ===")
    for k, v in stats_out["o200k_all"].items():
        print(
            f"- {v['comparison']}: mean -{v['mean_reduction_pct']}% "
            f"(median -{v['median_reduction_pct']}%, 95% CI {v['bootstrap_95ci_pct']}), "
            f"Wilcoxon p={v['wilcoxon_p']}, t p={v['paired_t_p']}, dz={v['cohens_dz']}"
        )
    print("\nSelected 8 stratified Study 2 pages:", study2_pages)


if __name__ == "__main__":
    main()
