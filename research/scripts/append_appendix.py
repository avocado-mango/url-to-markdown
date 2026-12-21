"""
Append complete Appendices A–D (templates, exact prompt contracts, all 10 filled
paintings_template.md briefs, visual appendix plates figA1–figA3, full Study 3
per-painting results, and full Study 2 68-run results) to paper.md and paper.tex.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "research" / "data"
PDIR = ROOT / "research" / "paintings"
TMPL_PAGE = (ROOT / "skills" / "url-to-markdown" / "assets" / "page.md").read_text(encoding="utf-8").strip()
TMPL_PAINT = (ROOT / "research" / "templates" / "paintings_template.md").read_text(encoding="utf-8").strip()

STUDY2_PROMPT = """You are an expert front-end engineer.
Reconstruct the target webpage as a single, self-contained, offline HTML5 document (`<!doctype html>`) with inline `<style>` and inline `<script>` (if needed).

Strict requirements:
1. ZERO external URLs, fonts, scripts, stylesheets, or network requests. Use system fonts and inline CSS only.
2. Every CSS selector in `components.json` below MUST match **exactly one** element in your HTML (no missing selectors, no duplicate matches, and no two component names matching the same DOM element).
3. Match the measured layout geometry (x, y, width, height within 2 CSS px), parent-child hierarchy, sibling order, visibility, font sizes (within 1 px), colors, borders, and responsive behavior across all three sampled viewports: 1440×900, 768×900, and 390×900 CSS px.
4. Output ONLY the complete standalone HTML document inside a single ```html ... ``` code block, with no extra commentary before or after."""

STUDY3_PROMPT = """You are an expert fine-art illustrator and SVG/CSS artist. Create a single self-contained offline HTML5 file (`<!doctype html>`) whose viewport (`{w}x{h}px`, zero body margin, overflow hidden) renders a rich, layered SVG + CSS painting faithfully mimicking the artwork described below. Use rich SVG gradients, shapes, paths, lighting, shadows, and composition matching the exact perspective, horizon, staging, and color palette. Output ONLY the raw HTML inside a single ```html ... ``` code block."""


def build_md_appendix() -> str:
    s3_rows = json.loads((DATA_DIR / "study3_paintings_results.json").read_text(encoding="utf-8"))
    s3_by_k = {(r["id"], r["condition"]): r for r in s3_rows}
    s3_ids = list(dict.fromkeys(r["id"] for r in s3_rows))

    s2_orig = json.loads((DATA_DIR / "live_trials.json").read_text(encoding="utf-8"))
    s2_new = json.loads((DATA_DIR / "study2_64_trials.json").read_text(encoding="utf-8"))
    s2_all = s2_orig + s2_new

    out = [
        "\n---\n",
        "## Appendix A: Structured Templates and Exact Prompt Contracts\n",
        "### A.1 `url-to-markdown` Webpage Template (`skills/url-to-markdown/assets/page.md`)\n",
        "```markdown\n" + TMPL_PAGE + "\n```\n",
        "### A.2 Study 2 Reconstruction Prompt Contract (Identical Across Conditions)\n",
        "```text\n" + STUDY2_PROMPT + "\n```\n",
        "- **Raw Baseline (`baseline_raw`):** Appends `components.json`, `text-outline.json`, and raw 3-viewport `measurements.json`.\n",
        "- **Structured Template (`structured_template`):** Appends `components.json` and the compact `page.md` brief (containing deduplicated design tokens + `layout.md`).\n",
        "### A.3 Study 3 Fine-Art Template (`research/templates/paintings_template.md`)\n",
        "```markdown\n" + TMPL_PAINT + "\n```\n",
        "### A.4 Study 3 Painting Recreation Prompt Contract\n",
        "```text\n" + STUDY3_PROMPT + "\n```\n",
        "---\n",
        "## Appendix B: Visual Comparison Plates\n",
        "### B.1 Study 2 MIT Control Page Across All 4 Frontier Models\n",
        "![Appendix Figure A1: Study 2 Milestone Visual Comparison](figures/figA1_study2_milestone_visual.png)\n",
        "*Appendix Figure A1: Ground-truth 1440 px capture of `milestone-control` (left) vs. single-shot Raw Baseline (center) and Structured Template (right) across `claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, and `gemini-helium-medium`. Every model achieved higher visual pixel similarity under the structured brief at ~1/10th the token budget.*\n",
        "### B.2 Study 3 Nano Banana Raster Case Study (*Mona Lisa*)\n",
        "![Appendix Figure A2: Study 3 Nano Banana Mona Lisa Case Study](figures/figA2_study3_mona_lisa_nanobanana.png)\n",
        "*Appendix Figure A2: Public-domain Louvre reference (left) vs. Nano Banana generation from unstructured Wikipedia prose (center, 800 brief tokens, SSIM 0.450) and `paintings_template.md` (right, 302 brief tokens, SSIM 0.490).*\n",
        "### B.3 Study 3 Complete 10-Painting Visual Contact Sheet\n",
        "![Appendix Figure A3: Study 3 Complete 10-Painting Grid](figures/figA3_study3_paintings_grid.png)\n",
        "*Appendix Figure A3: Side-by-side comparison of all 10 world-famous paintings (Public-Domain Wikimedia Reference | Unstructured Prose HTML/SVG | `paintings_template.md` HTML/SVG).*\n",
        "---\n",
        "## Appendix C: Study 3 Full Per-Painting Results and All 10 Filled Templates\n",
        "| Painting | Painter | Condition | Prompt Tok (`o200k`) | Time (s) | SSIM | Palette Corr. | Comp. Cosine (32×32) |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]

    for slug in s3_ids:
        for cond, lbl in [("baseline_prose", "Unstructured Prose"), ("structured_template", "`paintings_template.md`")]:
            r = s3_by_k[(slug, cond)]
            out.append(
                f"| {r['title']} | {r['painter']} | {lbl} | {r['prompt_tokens_o200k']:,} | {r['wall_time_s']:.1f} | "
                f"{r['ssim']:.3f} | {r['palette_corr']:.3f} | {r['compositional_cosine']:.3f} |"
            )

    out.append("\n### C.1 All 10 Filled `paintings_template.md` Briefs\n")
    for slug in s3_ids:
        b_path = PDIR / "briefs" / f"{slug}.md"
        txt = b_path.read_text(encoding="utf-8").strip()
        title = s3_by_k[(slug, "structured_template")]["title"]
        out.append(f"<details>\n<summary><strong>{title}</strong> (<code>research/paintings/briefs/{slug}.md</code>)</summary>\n\n```markdown\n{txt}\n```\n\n</details>\n")

    out += [
        "---\n",
        "## Appendix D: Complete Study 2 68-Run Experimental Matrix\n",
        "| Model | Page | Condition | Time (s) | Payload Tok (`o200k`) | Valid HTML | $\\le 2\\text{ px}$ Pass | Mean Pixel Sim. |",
        "|---|---|---|---:|---:|:---:|---:|---:|",
    ]
    for r in s2_all:
        ev = r["evaluation"]
        ok = "Yes" if ev.get("layout_ok") else "No"
        pas = f"{ev['components_passed']}/{ev['components_total']} ({ev['component_pass_rate_pct']}%)" if ev.get("layout_ok") else "—"
        sim = f"{ev['mean_pixel_similarity_pct']}%" if ev.get("layout_ok") else "—"
        cond_lbl = "Structured" if r["condition"] == "structured_template" else "Raw Baseline"
        out.append(
            f"| `{r['model']}` | `{r['page']}` | {cond_lbl} | {r['wall_time_s']:.1f} | {r['total_tokens_o200k']:,} | {ok} | {pas} | {sim} |"
        )
    return "\n".join(out) + "\n"


def build_tex_appendix() -> str:
    s3_rows = json.loads((DATA_DIR / "study3_paintings_results.json").read_text(encoding="utf-8"))
    s3_by_k = {(r["id"], r["condition"]): r for r in s3_rows}
    s3_ids = list(dict.fromkeys(r["id"] for r in s3_rows))

    rows_tex = []
    for slug in s3_ids:
        b = s3_by_k[(slug, "baseline_prose")]
        s = s3_by_k[(slug, "structured_template")]
        title = b["title"].replace("&", "\\&")
        rows_tex.append(
            f"{title} & {b['prompt_tokens_o200k']} $\\rightarrow$ {s['prompt_tokens_o200k']} & "
            f"{b['ssim']:.3f} / {s['ssim']:.3f} & {b['palette_corr']:.3f} / {s['palette_corr']:.3f} & "
            f"{b['compositional_cosine']:.3f} / {s['compositional_cosine']:.3f} \\\\"
        )

    return (
        "\n\\appendix\n"
        "\\section{Templates, Prompt Contracts, and Visual Appendix}\n"
        "Full Markdown templates (\\texttt{assets/page.md} and \\texttt{research/templates/paintings\\_template.md}), "
        "exact prompt contracts, all 10 filled painting briefs (\\texttt{research/paintings/briefs/*.md}), and the complete "
        "68-run Study~2 matrix are archived in the repository and in \\texttt{research/paper.md}. "
        "Figures~\\ref{fig:a1}--\\ref{fig:a3} present visual reconstruction plates for Study~2 and Study~3, and Table~\\ref{tab:s3full} "
        "reports per-painting quantitative results across all 10 masterpieces.\n\n"
        "\\begin{table*}[t]\n"
        "\\centering\n"
        "\\caption{Appendix Table A1: Study 3 per-painting results (Unstructured Prose / \\texttt{paintings\\_template.md}).}\n"
        "\\label{tab:s3full}\n"
        "\\small\n"
        "\\begin{tabular}{lrrrr}\n"
        "\\toprule\n"
        "Painting & Prompt Tokens & SSIM (Prose/Tmpl) & Palette (Prose/Tmpl) & Comp.\\ Cos (Prose/Tmpl) \\\\\n"
        "\\midrule\n"
        + "\n".join(rows_tex) + "\n"
        "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\end{table*}\n\n"
        "\\begin{figure*}[t]\n"
        "\\centering\n"
        "\\includegraphics[width=0.95\\linewidth]{figures/figA1_study2_milestone_visual.png}\n"
        "\\caption{Appendix Figure A1: Visual reconstruction on \\texttt{milestone-control} across all four frontier models.}\n"
        "\\label{fig:a1}\n"
        "\\end{figure*}\n\n"
        "\\begin{figure*}[t]\n"
        "\\centering\n"
        "\\includegraphics[width=0.92\\linewidth]{figures/figA2_study3_mona_lisa_nanobanana.png}\n"
        "\\caption{Appendix Figure A2: Study 3 Nano Banana raster case study (\\emph{Mona Lisa}).}\n"
        "\\label{fig:a2}\n"
        "\\end{figure*}\n\n"
        "\\begin{figure*}[p]\n"
        "\\centering\n"
        "\\includegraphics[width=0.88\\linewidth]{figures/figA3_study3_paintings_grid.png}\n"
        "\\caption{Appendix Figure A3: Study 3 complete 10-painting visual comparison grid.}\n"
        "\\label{fig:a3}\n"
        "\\end{figure*}\n"
    )


def main():
    md_path = ROOT / "research" / "paper.md"
    md = md_path.read_text(encoding="utf-8")
    if "## Appendix A:" not in md:
        md_path.write_text(md.rstrip() + "\n" + build_md_appendix(), encoding="utf-8")
        print("Appended Appendices A-D to paper.md")

    tex_path = ROOT / "research" / "paper.tex"
    tex = tex_path.read_text(encoding="utf-8")
    if "\\appendix" not in tex:
        tex = tex.replace("\\end{document}", build_tex_appendix() + "\n\\end{document}")
        tex_path.write_text(tex, encoding="utf-8")
        print("Appended Appendix to paper.tex")


if __name__ == "__main__":
    main()
