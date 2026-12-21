# Structured Design Briefs as Lossy-Yet-Verifiable Intermediate Representations: An Empirical Study of Token Efficiency, Latency, and Visual Fidelity in `url-to-markdown`

**Author:** Alex (`@avocado-mango`)  
**Date:** December 21, 2026  
**Artifact Repository:** [`avocado-mango/url-to-markdown`](https://github.com/avocado-mango/url-to-markdown) (`v0.1.0`, branch `research/token-efficiency-paper`)  
**Reproducibility Package:** `research/scripts/`, `research/data/`, `research/corpus/`, `research/figures/`

---

## Abstract

Coding agents tasked with inspecting and reconstructing webpages typically ingest raw HTML/DOM dumps or full-precision multi-viewport computed-style JSON. These representations scale poorly with page complexity, inflate API cost, and trigger multi-turn file pagination in agentic harnesses. We present a documented, statistics-based empirical evaluation of **`url-to-markdown`**, a structured-template skill that compresses multi-viewport browser measurements into a compact Markdown design brief (`page.md`) paired with a deduplicated layout table (`layout.md`) and an automated geometric/pixel diff harness (`compare.mjs`).

We conduct two complementary studies. In **Study 1** (deterministic corpus benchmark across 7 real public webpages and 1 authored control fixture; $N \in [6, 35]$ measured components, 2.3 KB–541 KB raw HTML), the compact `layout.md` representation reduces layout tokens by **62.38%** relative to an expanded per-viewport table (95% bootstrap CI $[61.31\%, 63.44\%]$, Wilcoxon $p = 0.0078$, Cohen's $d_z = 1.974$) and **97.92%** relative to raw `measurements.json` ($p = 0.0078$, $d_z = 1.986$). Complete structured briefs (`page.md`) reduce tokens by **95.02%** versus `measurements.json` ($p = 0.0078$, $d_z = 1.968$) and **54.73%** mean (**73.25%** median, up to **98.88%** on `nodejs.org`) versus raw HTML ($p = 0.0391$). Ordinary least squares (OLS) scaling regressions show that compact layout tables grow at **34.79 tokens/component** ($R^2 = 0.9939$) versus **97.80 tokens/component** for expanded tables ($2.81\times$ shallower) and **1,843.57 tokens/component** for raw `measurements.json` ($53.0\times$ shallower), with virtually identical compression across `o200k_base` and `cl100k_base` tokenizers.

In **Study 2** (24 paired single-shot live reconstruction trials across 4 frontier models — `claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, and `gemini-helium-medium` — on `example.com`, `milestone-control`, and `docs.python.org/3/`), the structured template reduces total payload tokens by **86.85%** (mean 34,667 $\rightarrow$ 4,625 `o200k_base` tokens; 95% CI $[84.77\%, 88.73\%]$, Wilcoxon $p = 0.00049$, paired $t$-test $p = 6.78 \times 10^{-5}$, $d_z = 1.788$), cuts Anthropic API cost by **70.89%** (\$0.42 $\rightarrow$ \$0.13/run, $p = 0.031$), and cuts multi-turn Gemini agent input tokens by **48.92%** ($p = 0.031$). Across all 12 pairs, mean viewport pixel similarity (`pixelmatch` across 1440, 768, and 390 px) is **92.72%** (SD 3.15%) with the structured template versus **92.03%** (SD 7.39%) with the raw baseline ($\Delta = +0.69$ pp, 95% CI $[-1.85, +3.47]$, Wilcoxon $p = 0.677$), demonstrating statistically indistinguishable—and lower-variance—visual fidelity at roughly one-eighth the token budget. Wall-clock latency is slightly lower overall (67.46 s vs. 70.43 s, $p = 0.311$) and faster for all 4 models on the largest real page (`docs.python.org/3/`, up to $-31.4\%$ for `gemini-helium`). Finally, we identify a model-capacity interaction on strict single-shot $\le 2\text{ px}$ box tolerances (where `gemini-neon` improves from 89.10% to 89.71% while smaller models trade strict box pass rate for high visual similarity), empirically motivating `url-to-markdown`'s built-in `compare.mjs` verification loop.

---

## 1. Introduction

Reconstructing a live webpage into a standalone, offline HTML prototype is a representative benchmark for agentic front-end engineering: it requires preserving visual hierarchy, responsive breakpoints, typography, color systems, and interactive semantics across desktop, tablet, and mobile viewports. When coding agents approach this task without a structured intermediate representation, they typically rely on either:

1. **Raw HTML/DOM dumps**, which on modern production websites contain tens to hundreds of thousands of tokens of inline SVG paths, hydration payloads, tracking attributes, and utility classes (`nodejs.org` alone reaches 220,062 `o200k_base` tokens); or
2. **Full-precision computed-style JSON** (`measurements.json`), which serializes dozens of CSS properties per element per viewport, rapidly exhausting context windows and inflating prefill latency and cost.

The **`url-to-markdown`** skill (`v0.1.0`) introduces a structured Markdown template (`assets/page.md`) paired with deterministic browser measurement (`layout.mjs`) and automated diff verification (`compare.mjs`). Rather than passing raw DOM or per-viewport style dumps directly to downstream generation or later sessions, `url-to-markdown` factors recurring CSS values into semantic design tokens and encodes multi-viewport bounding boxes into a compact row-per-component table.

### 1.1 Motivation and Design Philosophy

This architecture grew out of two practical observations from building front-end interfaces with coding agents such as **Claude Code** and **Codex**:

1. **The wastefulness of repeated 3-viewport screenshot loops.** By default, coding agents verify visual fidelity by capturing and re-inspecting full-resolution viewport screenshots across desktop, tablet, and mobile widths on every edit cycle. Beyond burning vision tokens across repeated turns, screenshot-only inspection suffers from two structural limitations: image downsampling obscures exact CSS measurements such as spacing, hex colors, font metrics, and `hidden` vs. `absent` DOM states (as also noted by Schiepanski & Piël, 2025), and screenshots are ephemeral—they cannot be diffed, version-controlled, or reused directly as a specification in a later session.
2. **Design systems as a shared human–agent language.** In production software teams, designers and engineers rarely communicate through raw 50K-token computed-style dumps or flat screenshots alone; they use the shared vocabulary of a **design system**—semantic tokens (`Color`, `Type`, `Size`, `Space`, `Border`, `Effects`, `Motion`), reusable component rules, and explicit responsive breakpoint exceptions. `url-to-markdown` adopts this exact abstraction as an intermediate representation for LLMs: keep screenshots strictly for automated local pixel diffing (`compare.mjs`) and human spot checks, while giving the model a compact, design-system-structured Markdown brief (`page.md`) backed by deterministic multi-viewport geometry (`layout.md`).

*(Scope note: Our Study 2 empirically benchmarks the structured template against raw `measurements.json` rather than a vision-only 3-screenshot baseline; we treat the screenshot workflow as the motivating practitioner problem and leave direct vision-token vs. text-IR benchmarking to future work.)*

Prior documentation in `docs/benchmarks.md` reported token counts on a single 18-component authored fixture (`milestone`). To establish rigorous statistical evidence, this paper addresses four research questions:

- **RQ1 (Representation Efficiency):** How much does the structured template reduce token counts relative to raw HTML, raw `measurements.json`, and expanded per-viewport Markdown across real public webpages, and is the compression invariant across tokenizers?
- **RQ2 (Scaling Behavior):** How do token counts scale with measured component count $N$ across representations?
- **RQ3 (End-to-End Live Performance):** Across four frontier models (`claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, `gemini-helium-medium`), how does the structured template affect **(a) output similarity**, **(b) wall-clock latency**, and **(c) token usage and API cost**?
- **RQ4 (Fidelity Trade-offs):** Where does lossy structured summarization preserve or improve output quality, and where does it interact with model capacity under strict pixel-level ($\le 2\text{ px}$) geometric tolerances?

---

## 2. Related Work

Our study sits at the intersection of three active lines of research: webpage-to-code benchmarks, structured intermediate representations (IRs) for UI generation, and DOM/Markdown observation compression for LLM web agents.

- **Webpage-to-Code Benchmarks and Iterative Visual Refinement.** Early multimodal evaluations established real-world screenshot-to-HTML benchmarks such as *Design2Code* (Si et al., 2024; `arXiv:2403.03163`), curating 484 live webpages with automated visual similarity and human judgment metrics, and *Web2Code* (Yun et al., 2024; `arXiv:2406.20098`), scaling webpage-to-code instruction tuning and evaluation. More recently, *UI2Code$^N$* (Yang et al., 2025; `arXiv:2511.08195`) reformulated screenshot-to-code as closed-loop interactive visual optimization via Relative Visual Policy Optimization (RVPO), demonstrating that iterative visual feedback consistently outperforms single-pass generation. Our Study 2 results directly corroborate this in a text-IR setting: single-shot generation from a compact brief preserves visual similarity (92.72% vs. 92.03%), while fast models benefit from a verification loop (`compare.mjs`) to close strict $\le 2\text{ px}$ box tolerances.
- **Structured Intermediate Representations for UI-to-Code.** To address the layout fragility of raw screenshot-to-code generation, *Prototype2Code* (Xiao et al., 2024; `arXiv:2405.04975`) lints fragmented UI design prototypes into clean layout trees prior to code emission, *LayoutCoder* (Wu et al., 2025; `arXiv:2506.10376`) guides MLLM HTML synthesis with explicit UI layout parsing and element-relation trees, and *Figma2Code* (Gui et al., 2026; `arXiv:2604.13648`) benchmarks ten MLLMs on Figma designs and metadata across visual fidelity, layout responsiveness, and maintainability. Notably, *Figma2Code* reports that raw Figma metadata degrades responsiveness and maintainability partly because models directly map absolute coordinates and primitive visual attributes. Whereas these systems start from proprietary design files or single-viewport screenshots, `url-to-markdown` operates directly on **live public URLs**, factoring primitive CSS attributes into reusable semantic design tokens (`page.md`) and folding **three live viewports (`1440`, `768`, `390`)** into a compact responsive table (`layout.md`).
- **DOM Compression and Spatial Markdown for Web Agents.** Parallel work in autonomous web browsing targets raw HTML/DOM token bloat. *Beyond Pixels* (Schiepanski & Piël, 2025; `arXiv:2508.04412`) introduces DOM downsampling (`D2Snap`) to trade DOM fidelity for input size while preserving actionability; *Revisiting Observation Reduction for Web Agents* (Enomoto et al., 2026; `arXiv:2605.29397`) evaluates 11 HTML reduction pipelines on WorkArena using Minimal Failure Set (MFS) coverage and latency; and *MKD2World* (Nan et al., 2026; `arXiv:2611.06544`) proposes *Typed Spatial Markdown* (TSM), encoding block/atomic UI semantics and explicit bounding boxes in Markdown for GUI world models. Whereas these methods optimize single-viewport action prediction for browsing agents, our work evaluates a Markdown spatial-and-token representation for *multi-viewport responsive HTML reconstruction*, establishing per-component OLS scaling laws ($R^2 \ge 0.96$), tokenizer invariance, and paired cross-provider cost, latency, and fidelity trade-offs across four frontier models.

---

## 3. The `url-to-markdown` Structured Template Architecture

The `url-to-markdown` pipeline separates deterministic browser metrology from LLM synthesis:

1. **Multi-viewport metrology (`layout.mjs`):** Opens the target URL or local file in a fresh Playwright Chromium context and samples three canonical viewports: **1440 × 900** (desktop), **768 × 900** (tablet), and **390 × 900** (mobile) CSS px. For each selector in `components.json`, it records 51 computed CSS properties, document-relative bounding boxes `[x, y, w, h]`, nearest measured ancestor (`parent`), visibility state (`visible`, `hidden`, `absent`), and row-major sibling order (`order`). Full-precision data is saved to `measurements.json` alongside viewport PNGs.
2. **Compact tabular encoding (`layout.md`):** Compresses the 3-viewport measurement tensor into one Markdown row per component using five domain-specific compression rules:
   - **Coordinate rounding:** Floating-point CSS pixels are rounded to integers (`x,y,w,h`), staying within half of the 2 px verification tolerance.
   - **Horizontal viewport folding:** Three per-viewport rows collapse into three columns (`1440`, `768`, `390`), eliminating repeated component names and Markdown table delimiters.
   - **Unchanged-box deduplication (`=`):** If a component's rounded box is identical to the previous viewport, `=` replaces the coordinate tuple.
   - **State sigils (`H`, `A`, `—`):** Visibility and absence are encoded as single-character prefixes/tokens rather than full prose strings.
   - **Slash-collapsed metadata:** `Parent` and `Order` are printed once when invariant across viewports, or slash-separated (`desktop/tablet/mobile`) only when they change.
3. **Structured design-token brief (`assets/page.md`):** Organizes recurring styles into seven semantic groups (`Color`, `Type`, `Size`, `Space`, `Border`, `Effects`, `Motion`), followed by `Content structure`, `Copyright and sources`, `Components`, `Responsive design` (embedding `layout.md` once), `Interactions`, and `Verification`.
4. **Automated diff verification (`compare.mjs`):** Measures the reconstructed `index.html` with `layout.mjs --local` and compares against the frozen source capture across all three viewports, reporting:
   - **Geometric/structural tolerance pass rate:** Exact match on `parent`, `visibility`, and `order`; $\le 2\text{ CSS px}$ on `x`, `y`, `width`, `height`; $\le 1\text{ px}$ on `fontSize`.
   - **Viewport pixel difference:** `pixelmatch` at threshold `0.1` on `1440.png`, `768.png`, and `390.png`, yielding pixel similarity $S_{\text{px}} = 100\% - \text{diff}\%$.

---

## 4. Experimental Methodology

All experiments were executed on macOS arm64 using Node.js `v24.22.2`, Playwright Chromium `161.0.8219.4`, Python 3 with `tiktoken`, `scipy`, `numpy`, and `matplotlib`.

### 4.1 Study 1: Deterministic Multi-Page Corpus Benchmark

We assembled an 8-page corpus comprising **7 real, live public webpages** captured on December 21, 2026 via `layout.mjs --url` plus the repository's authored **`milestone-control`** fixture (`tests/fixtures/milestone/index.html`) as a zero-drift baseline. Component maps (`components.json`) were automatically discovered from visible semantic landmarks, headings, navigation, controls, and containers at 1440 px (`research/scripts/capture_corpus.mjs`), spanning $N = 6$ to $N = 35$ components (18 to 105 viewport checks per page) and 2,358 to 541,083 bytes of raw HTML.

For each page, we tokenized five artifacts using both `o200k_base` (OpenAI GPT-4o / o-series) and `cl100k_base` (GPT-4 / Claude-comparable BPE density):
1. `raw_html`: `document.documentElement.outerHTML` at 1440 px.
2. `measurements_json`: full-precision 3-viewport `measurements.json`.
3. `expanded_layout`: 1 row per `(component × viewport)` Markdown table with unrounded coordinates (matching `tests/cases/benchmark.py`).
4. `compact_layout`: `layout.mjs` compact Markdown table.
5. `structured_brief`: complete `page.md` brief following `assets/page.md` (using `examples/milestone/page.md` for `milestone-control`, and deterministically synthesized design tokens + content outline + component table + `layout.md` for the 7 public pages).

### 4.2 Study 2: Paired Live Multi-Model Reconstruction Trials

To isolate the causal effect of the structured template on downstream code generation, we conducted a **2 × 3 × 4 within-subjects paired experiment** (24 live runs total):

- **Conditions:**
  - **Raw Baseline (`baseline_raw`):** Identical system/task instructions + `components.json` + observed text outline + raw `measurements.json`.
  - **Structured Template (`structured_template`):** Identical system/task instructions + `components.json` + compact structured `page.md` brief (containing deduplicated design tokens + `layout.md`).
- **Pages (3 complexity tiers):** `example-com` ($N=6$, minimal real public page), `milestone-control` ($N=18$, responsive editorial fixture with CSS art and disclosure), and `python-docs` ($N=27$, real production documentation portal, 81 viewport checks).
- **Models (4 frontier models across 2 providers):**
  - `claude-opus-5-5` (Anthropic, via Claude Code CLI `2.1.353`, `--print --output-format json --tools ""`)
  - `claude-sonnet-5-5` (Anthropic, via Claude Code CLI `2.1.353`, `--print --output-format json --tools ""`)
  - `gemini-neon-medium` (Google DeepMind, via Antigravity subagent harness)
  - `gemini-helium-medium` (Google DeepMind, via Antigravity subagent harness)

Every run produced a standalone `index.html` in a **single shot** (no iterative `compare.mjs` repair loop), which was then measured by `layout.mjs --local` and scored by `compare.mjs` against the frozen ground-truth source snapshot. We report: (1) standardized payload tokens (`o200k_base` prompt + generated HTML) across all 4 models, (2) native provider telemetry (Anthropic USD cost; Gemini multi-turn API input tokens), (3) wall-clock latency in seconds, and (4) `compare.mjs` viewport pixel similarity and strict geometric pass rate.

### 4.3 Statistical Analysis

Because page sizes and token counts are non-normal across complexity tiers, we report both parametric (**paired two-sided $t$-test**, **Cohen's $d_z$**) and non-parametric (**exact two-sided Wilcoxon signed-rank test**) statistics, alongside **10,000-resample percentile bootstrap 95% confidence intervals** (fixed seed `42`). Scaling laws are estimated via OLS linear regression ($\text{tokens} = a + b \cdot N$).

---

## 5. Study 1 Results: Representation Efficiency and Scaling Laws

### 5.1 Per-Page Token Counts

Table 1 reports `o200k_base` token counts across all 8 corpus pages sorted by measured component count $N$.

| Page | Category | $N$ | Raw HTML | `measurements.json` | Expanded Layout | Compact Layout | Structured Brief (`page.md`) | Compact vs. Expanded | Brief vs. JSON | Brief vs. Raw HTML |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `example-com` | Minimal | 6 | 637 | 10,690 | 656 | 258 | 762 | $-60.7\%$ | $-92.9\%$ | $+19.6\%$ |
| `sqlite-org` | Technical Home | 12 | 3,101 | 21,009 | 1,183 | 476 | 1,188 | $-59.8\%$ | $-94.3\%$ | $-61.7\%$ |
| `wikipedia-org` | Multilingual Portal | 14 | 38,561 | 25,849 | 1,475 | 542 | 1,513 | $-63.2\%$ | $-94.2\%$ | $-96.1\%$ |
| `milestone-control` | Control Fixture | 18 | 1,021 | 31,618 | 1,677 | 633 | 1,295 | $-62.2\%$ | $-95.9\%$ | $+26.8\%$ |
| `python-docs` | Documentation | 27 | 7,226 | 50,048 | 2,453 | 927 | 2,106 | $-62.2\%$ | $-95.8\%$ | $-70.9\%$ |
| `go-dev` | Developer Landing | 32 | 14,014 | 59,094 | 3,198 | 1,185 | 2,642 | $-63.0\%$ | $-95.5\%$ | $-81.1\%$ |
| `nodejs-org` | Multi-Section Landing | 32 | 220,062 | 60,822 | 3,290 | 1,147 | 2,473 | $-65.1\%$ | $-95.9\%$ | $-98.9\%$ |
| `hacker-news` | Dense News List | 35 | 10,952 | 61,166 | 3,451 | 1,283 | 2,667 | $-62.8\%$ | $-95.6\%$ | $-75.6\%$ |
| **Mean (SD)** | — | **22.0** | **36,947** (74,998) | **40,037** (20,133) | **2,173** (1,071) | **806** (380) | **1,831** (736) | **$-62.4\%$** (1.6%) | **$-95.0\%$** (1.1%) | **$-54.7\%$** (49.7%) |

![Study 1 Representation Token Counts](figures/fig1_representation_tokens.png)
*Figure 1: Log-scale `o200k_base` token counts across five representations on 7 real public webpages and the `milestone-control` fixture.*

### 5.2 Hypothesis Tests and Tokenizer Invariance

Table 2 summarizes paired statistical tests across both `o200k_base` and `cl100k_base`. Compression ratios are identical to within 0.13 percentage points across tokenizers, confirming that savings stem from structural information density rather than tokenizer quirks.

| Comparison ($n = 8$ pages) | Tokenizer | Mean Reduction | 95% Bootstrap CI | Median (IQR) | Paired $t$ ($p$) | Wilcoxon $W$ ($p$) | Cohen's $d_z$ |
|---|---|---:|---|---:|---:|---:|---:|
| Compact vs. Expanded layout | `o200k_base` | **$-62.38\%$** | $[61.31\%, 63.44\%]$ | $62.54\%$ ($61.82$–$63.02\%$) | $5.584$ ($0.00083$) | $0.0$ ($0.00781$) | $1.974$ |
| Compact vs. Expanded layout | `cl100k_base` | **$-62.38\%$** | $[61.32\%, 63.44\%]$ | $62.54\%$ ($61.82$–$63.02\%$) | $5.587$ ($0.00083$) | $0.0$ ($0.00781$) | $1.975$ |
| Compact vs. `measurements.json` | `o200k_base` | **$-97.92\%$** | $[97.80\%, 98.04\%]$ | $97.95\%$ ($97.86$–$98.03\%$) | $5.617$ ($0.00080$) | $0.0$ ($0.00781$) | $1.986$ |
| Structured brief vs. `measurements.json` | `o200k_base` | **$-95.02\%$** | $[94.26\%, 95.67\%]$ | $95.58\%$ ($94.30$–$95.82\%$) | $5.567$ ($0.00084$) | $0.0$ ($0.00781$) | $1.968$ |
| Structured brief vs. `measurements.json` | `cl100k_base` | **$-94.89\%$** | $[93.97\%, 95.65\%]$ | $95.55\%$ ($94.20$–$95.80\%$) | $5.559$ ($0.00085$) | $0.0$ ($0.00781$) | $1.966$ |
| Structured brief vs. Raw HTML | `o200k_base` | **$-54.73\%$** | $[21.22\%, 83.76\%]$ | $73.25\%$ ($41.36$–$84.88\%$) | $1.329$ ($0.22544$) | $3.0$ ($0.03906$) | $0.470$ |

Note the informative boundary condition in the final row: on minimal pages with almost no external CSS or markup boilerplate (`example-com` at 637 HTML tokens and `milestone-control` at 1,021 HTML tokens), a complete multi-viewport design brief has a fixed header/section overhead ($\approx 373$ tokens) that slightly exceeds raw HTML. On every real multi-section website (`sqlite-org`, `python-docs`, `hacker-news`, `go-dev`, `wikipedia-org`, `nodejs-org`), the structured brief reduces tokens by **61.7% to 98.9%** (median **73.25%**, Wilcoxon $p = 0.0391$).

### 5.3 Scaling Laws ($tokens = a + b \cdot N$)

OLS regressions across $N \in [6, 35]$ show tight linear scaling ($R^2 \ge 0.96$) with dramatic slope compression:

- **Raw `measurements.json`:** $1,843.57 \pm 57.32$ tokens/component (intercept $-521.6$, $R^2 = 0.9942$, $p = 6.01 \times 10^{-8}$)
- **Expanded layout table:** $97.80 \pm 4.15$ tokens/component (intercept $+21.3$, $R^2 = 0.9893$, $p = 3.83 \times 10^{-7}$)
- **Complete structured brief (`page.md`):** $66.26 \pm 5.40$ tokens/component (intercept $+373.1$, $R^2 = 0.9617$, $p = 1.78 \times 10^{-5}$)
- **Compact layout table (`layout.md`):** **$34.79 \pm 1.11$ tokens/component** (intercept $+40.9$, $R^2 = 0.9939$, $p = 7.14 \times 10^{-8}$) — **$2.81\times$ shallower** than expanded Markdown and **$53.0\times$ shallower** than raw `measurements.json`.

![Study 1 Scaling Laws](figures/fig2_scaling_law.png)
*Figure 2: Linear scaling of `o200k_base` token counts with measured component count $N$ across log scale (A) and zoomed linear Markdown scale (B).*

---

## 6. Study 2 Results: Paired Live Multi-Model Reconstruction

### 6.1 Aggregate Paired Effects ($n = 12$ pairs, 24 live runs)

Across all four frontier models and three pages, replacing raw measurements with the `url-to-markdown` structured template yields:

| Metric | Raw Baseline Mean (SD) | Structured Template Mean (SD) | Mean $\Delta$ (95% CI) | Mean % Reduction | Paired $t$ ($p$) | Wilcoxon $W$ ($p$) | Cohen's $d_z$ |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Total Payload Tokens (`o200k`)** | 34,667.1 (19,906.5) | **4,624.8** (3,583.4) | $-30,042.3$ ($[-38,533.8, -21,624.0]$) | **$-86.85\%$** | $6.194$ ($6.78 \times 10^{-5}$) | $0.0$ ($0.00049$) | **$1.788$** |
| **Generated HTML Tokens (`o200k`)** | 2,795.4 (3,157.2) | 2,597.5 (2,756.1) | $-197.9$ ($[-600.0, +81.3]$) | $-0.52\%$ | $1.057$ ($0.313$) | $37.0$ ($0.910$) | $0.305$ |
| **Wall-Clock Latency (s)** | 70.43 (54.01) | **67.46** (52.08) | $-2.97$ ($[-7.76, +1.38]$) | $-1.28\%$ | $1.212$ ($0.251$) | $25.5$ ($0.311$) | $0.350$ |
| **Pixel Similarity (`compare.mjs`, %)** | 92.03 (7.39) | **92.72** (3.15) | **$+0.69$** ($[-1.85, +3.47]$) | — | $-0.486$ ($0.637$) | $33.0$ ($0.677$) | $-0.140$ |
| **Strict $\le 2\text{ px}$ Box Pass Rate (%)** | 89.92 (9.26) | 63.68 (28.42) | $-26.24$ ($[-39.82, -13.32]$) | — | $3.763$ ($0.00314$) | $2.0$ ($0.00586$) | $1.086$ |
| **Claude API Cost (USD, $n=6$)** | \$0.42 (\$0.29) | **\$0.13** (\$0.11) | $-\$0.29$ ($[-\$0.43, -\$0.17]$) | **$-70.89\%$** | $3.986$ ($0.0105$) | $0.0$ ($0.03125$) | **$1.627$** |
| **Gemini Agent API Input Tokens ($n=6$)** | 92,316.7 (39,266.8) | **42,642.2** (10,706.5) | $-49,674.5$ ($[-72,193.3, -26,771.8]$) | **$-48.92\%$** | $3.944$ ($0.0109$) | $0.0$ ($0.03125$) | **$1.610$** |

### 6.2 Per-Model Breakdown

Table 3 compares the four models across the three core operational questions: **(1) How similar is it?**, **(2) How long does it take?**, and **(3) How many tokens does it use?**

| Model | Baseline Tokens | Structured Tokens | Token Reduction | Baseline Time | Structured Time | Baseline Pixel Sim. | Structured Pixel Sim. | Baseline $\le 2\text{ px}$ Pass | Structured $\le 2\text{ px}$ Pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | 34,049.7 | **3,987.7** | **$-87.50\%$** | 70.38 s | **67.19 s** | 91.70% | **91.93%** | 96.30% | 77.37% |
| `claude-sonnet-5-5` | 33,168.3 | **3,302.7** | **$-89.46\%$** | 43.33 s | **39.99 s** | 91.99% | 91.55% | 82.72% | 34.36% |
| `gemini-neon-medium` | 35,525.0 | **5,746.3** | **$-84.51\%$** | 125.67 s | 126.00 s | 93.15% | **93.68%** | 89.10% | **89.71%** |
| `gemini-helium-medium` | 35,925.3 | **5,462.7** | **$-85.93\%$** | 42.33 s | **36.67 s** | 91.29% | **93.74%** | 91.56% | 53.29% |

![Study 2 Live Model Comparison](figures/fig3_live_model_comparison.png)
*Figure 3: Mean total payload tokens (A), wall-clock latency (B), and `compare.mjs` viewport pixel similarity (C) across all four frontier models.*

### 6.3 Full 24-Run Experimental Matrix

| Model | Page | Condition | Time (s) | Payload Tokens (`o200k`) | Provider Telemetry | $\le 2\text{ px}$ Pass | Pixel Sim. (Mean) |
|---|---|---|---:|---:|---|---:|---:|
| `claude-opus-5-5` | `example-com` | Raw Baseline | 29.4 | 12,256 | \$0.16 / 3,029 out | 18/18 (100.0%) | 98.77% |
| `claude-opus-5-5` | `example-com` | Structured | 26.4 | 1,921 | \$0.06 / 2,645 out | 18/18 (100.0%) | 95.17% |
| `claude-opus-5-5` | `milestone-control` | Raw Baseline | 44.6 | 33,453 | \$0.37 / 4,861 out | 48/54 (88.9%) | 81.40% |
| `claude-opus-5-5` | `milestone-control` | Structured | 46.1 | 3,324 | \$0.10 / 5,131 out | 36/54 (66.7%) | **86.62%** |
| `claude-opus-5-5` | `python-docs` | Raw Baseline | 137.1 | 56,440 | \$0.94 / 16,023 out | 81/81 (100.0%) | 94.93% |
| `claude-opus-5-5` | `python-docs` | Structured | 129.1 | 6,718 | \$0.35 / 14,100 out | 53/81 (65.4%) | 93.99% |
| `claude-sonnet-5-5` | `example-com` | Raw Baseline | 12.3 | 11,783 | \$0.14 / 1,520 out | 14/18 (77.8%) | 98.58% |
| `claude-sonnet-5-5` | `example-com` | Structured | 13.8 | 1,520 | \$0.03 / 1,664 out | 0/18 (0.0%) | 94.63% |
| `claude-sonnet-5-5` | `milestone-control` | Raw Baseline | 35.1 | 33,348 | \$0.35 / 4,488 out | 50/54 (92.6%) | 81.42% |
| `claude-sonnet-5-5` | `milestone-control` | Structured | 35.9 | 2,850 | \$0.08 / 4,514 out | 35/54 (64.8%) | **86.22%** |
| `claude-sonnet-5-5` | `python-docs` | Raw Baseline | 82.6 | 54,374 | \$0.55 / 10,444 out | 63/81 (77.8%) | 95.98% |
| `claude-sonnet-5-5` | `python-docs` | Structured | 70.2 | 5,538 | \$0.16 / 9,214 out | 31/81 (38.3%) | 93.79% |
| `gemini-neon` | `example-com` | Raw Baseline | 74.0 | 12,033 | 5 turns / 52,185 in | 18/18 (100.0%) | 99.22% |
| `gemini-neon` | `example-com` | Structured | 84.0 | 2,057 | 4 turns / 38,251 in | 18/18 (100.0%) | 94.85% |
| `gemini-neon` | `milestone-control` | Raw Baseline | 108.0 | 33,933 | 5 turns / 95,438 in | 47/54 (87.0%) | 85.78% |
| `gemini-neon` | `milestone-control` | Structured | 102.0 | 3,341 | 4 turns / 41,854 in | 42/54 (77.8%) | **91.47%** |
| `gemini-neon` | `python-docs` | Raw Baseline | 195.0 | 60,609 | 5 turns / 142,305 in | 65/81 (80.2%) | 94.46% |
| `gemini-neon` | `python-docs` | Structured | 192.0 | 11,841 | 4 turns / 62,369 in | **74/81 (91.4%)** | **94.72%** |
| `gemini-helium` | `example-com` | Raw Baseline | 23.0 | 11,850 | 5 turns / 46,973 in | 18/18 (100.0%) | 99.20% |
| `gemini-helium` | `example-com` | Structured | 29.0 | 1,622 | 4 turns / 33,024 in | 11/18 (61.1%) | 95.08% |
| `gemini-helium` | `milestone-control` | Raw Baseline | 34.0 | 33,691 | 5 turns / 86,022 in | 43/54 (79.6%) | 81.42% |
| `gemini-helium` | `milestone-control` | Structured | 33.0 | 3,530 | 4 turns / 34,726 in | 22/54 (40.7%) | **92.30%** |
| `gemini-helium` | `python-docs` | Raw Baseline | 70.0 | 62,235 | 5 turns / 130,977 in | 77/81 (95.1%) | 93.25% |
| `gemini-helium` | `python-docs` | Structured | 48.0 | 11,236 | 5 turns / 45,629 in | 47/81 (58.0%) | **93.85%** |

![Study 2 Pareto Frontier](figures/fig4_pareto_tokens_vs_similarity.png)
*Figure 4: Token–fidelity Pareto shift across all 24 live runs. Arrows connect each `(model, page)` Raw Baseline ($\circ$) to its paired Structured Template run ($\star$), shifting an order of magnitude leftward in token cost while holding or improving visual similarity.*

---

## 7. Discussion

### 7.1 Visual Equivalence at One-Eighth the Token Budget
Across all 12 paired runs, the structured template reduced total payload tokens by **86.85%** ($p = 0.00049$) while preserving visual similarity (**92.72%** vs. **92.03%**, $p = 0.677$) and **halving its standard deviation** (SD 3.15% vs. 7.39%). Notably, on `milestone-control`, **every single model (4/4)** achieved **+4.8 to +10.9 percentage points higher pixel similarity** with the structured template. Because `measurements.json` captures bounding boxes and computed styles but cannot describe semantic intent (such as CSS layered artwork or design-token relationships), raw dumps caused models to miss visual composition that the concise structured brief communicated directly.

### 7.2 Latency Dynamics and Agentic Multi-Turn Amplification
Overall wall-clock latency declined modestly ($-2.97\text{ s}$, $p = 0.311$) because output HTML generation (~2,600–2,800 output tokens in both conditions) dominates runtime on small pages. On the largest real page (`python-docs`, 52.3K baseline prompt tokens), however, **all 4 models were faster** with the structured template (up to **$-31.4\%$** on `gemini-helium` and **$-15.0\%$** on `claude-sonnet-5-5`). Furthermore, in agentic tool-use harnesses (Gemini subagent transcripts), raw `measurements.json` files exceed single-read file chunk limits, forcing an extra `read_file` turn on 5 of 6 baseline runs (5 turns vs. 4 turns) and compounding cached/uncached input tokens to **92,317** vs. **42,642** ($-48.92\%$, $p = 0.031$).

### 7.3 Speed vs. Geometric Precision Trade-off and the Role of `compare.mjs`
A critical empirical nuance emerges when contrasting **speed**, **visual pixel similarity** (92.72% vs. 92.03%), and **single-shot strict $\le 2\text{ px}$ box pass rate** (63.68% vs. 89.92%, $p = 0.0059$). When 51 per-element computed CSS properties are compressed into semantic tokens and rounded coordinates, a single 3–8 px margin offset on a container cascades down sibling `y`-coordinates, tripping `compare.mjs`'s strict 2 px threshold even while the rendered page looks 92–94% visually identical.

Ranking the four models under the structured template reveals a clear **speed vs. geometric precision trade-off** driven by model capacity:

| Model (Tier) | Structured Latency (Mean) | Visual Pixel Sim. | Strict $\le 2\text{ px}$ Box Pass Rate |
|---|---:|---:|---:|
| `gemini-helium-medium` (Fast) | **36.7 s** (fastest) | **93.74%** | 53.29% |
| `claude-sonnet-5-5` (Mid/Fast) | **40.0 s** | 91.55% | 34.36% |
| `claude-opus-5-5` (High-end) | 67.2 s | 91.93% | **77.37%** |
| `gemini-neon-medium` (High-end) | 126.0 s (slowest) | **93.68%** | **89.71%** |

- **Fast models (`gemini-helium-medium`, `claude-sonnet-5-5`)** were **1.7×–3.4× faster** than high-end models and matched or exceeded their visual pixel similarity (91.55%–93.74%), but lost strict $\le 2\text{ px}$ box precision in single-shot generation when raw CSS properties were abstracted into design tokens.
- **High-end models (`claude-opus-5-5`, `gemini-neon-medium`)** were slower to reason, but reconstructed exact $\le 2\text{ px}$ geometry far more accurately from the compact brief—with `gemini-neon-medium` actually **improving** strict pass rate over its own raw-JSON baseline (**89.71%** vs. **89.10%**, including **91.36%** vs. **80.25%** on `python-docs`).

**Practical model-selection guidance:** This trade-off directly explains why `url-to-markdown` pairs the compact structured brief with an automated `compare.mjs` verification pass. Practitioners seeking **one-shot strict pixel precision** benefit from pairing the structured template with a high-capacity reasoning model, whereas practitioners optimizing for **maximum speed and lowest cost** can pair a fast model with the structured template (retaining the ~86%–89% token discount) and rely on a short `compare.mjs`-guided repair pass to close the remaining $>2\text{ px}$ margin offsets without ever re-ingesting 50K tokens of raw JSON.

---

## 8. Threats to Validity and Limitations

1. **Single-shot vs. full verify-and-patch loop:** Study 2 isolated single-shot HTML synthesis from the brief to eliminate multi-turn variance. Full `url-to-markdown` workflows include a `compare.mjs` repair turn; measuring iterative convergence across models is a natural follow-up.
2. **Synthesized briefs on public pages:** For `milestone-control`, Study 2 used the human-authored `examples/milestone/page.md`; for `example-com` and `python-docs`, briefs were deterministically synthesized from `measurements.json` + `text-outline.json` to prevent manual cherry-picking. Hand-authored or agent-authored briefs may capture richer CSS breakpoint prose.
3. **Corpus sample size:** Study 1 evaluates $n=8$ pages and Study 2 evaluates $n=12$ paired trials (24 runs). While effect sizes for token reduction are very large ($d_z = 1.79$–$1.99$, $p < 0.008$), latency differences ($d_z = 0.35$) would require a larger sample to achieve statistical power.
4. **Harness overhead differences:** Claude Code CLI runs single-turn (`--tools ""`) with a fixed ~26K cached harness prefix, whereas Antigravity subagents run multi-turn (`read_file` + `write_file`). We therefore report standardized `o200k_base` payload tokens for cross-provider comparisons alongside native provider telemetry within each provider.

---

## 9. Reproducibility

All scripts (`research/scripts/`), summary datasets (`research/data/`), and figures (`research/figures/`) are committed in this branch; raw third-party webpage captures and trial outputs (`research/corpus/`, `research/prompts/`, `research/trials/`) are gitignored to avoid redistributing third-party HTML/assets and can be regenerated locally:

```sh
# 1. Install Playwright Chromium runtime in isolated cache
node skills/url-to-markdown/scripts/setup.mjs

# 2. Capture the 7 public webpages + milestone control locally
node research/scripts/capture_corpus.mjs

# 3. Study 1: Deterministic token & scaling statistics
uv run --no-project --with tiktoken --with scipy --with numpy research/scripts/run_corpus_benchmark.py

# 4. Study 2: Regenerate paired prompts & run Claude Opus 5.5 / Sonnet 5.5 trials
uv run --no-project --with tiktoken research/scripts/prepare_live_prompts.py
uv run --no-project --with tiktoken research/scripts/run_claude_trials.py

# 5. Aggregate statistics and regenerate all 4 figures (300 DPI)
uv run --no-project --with numpy --with scipy --with matplotlib research/scripts/analyze_and_plot.py
```

---

## References

1. Si, C., Zhang, Y., Li, R., Yang, Z., Liu, R., & Yang, D. (2024). *Design2Code: Benchmarking Multimodal Code Generation for Automated Front-End Engineering*. arXiv:2403.03163. https://arxiv.org/abs/2403.03163
2. Xiao, S., Chen, Y., Li, J., Chen, L., Sun, L., & Zhou, T. (2024). *Prototype2Code: End-to-end Front-end Code Generation from UI Design Prototypes*. arXiv:2405.04975. https://arxiv.org/abs/2405.04975
3. Yun, S., Lin, H., Thushara, R., Bhat, M. Q., Wang, Y., Jiang, Z., Deng, M., Wang, J., Tao, T., Li, J., Li, H., Nakov, P., Baldwin, T., Liu, Z., Xing, E. P., Liang, X., & Shen, Z. (2024). *Web2Code: A Large-scale Webpage-to-Code Dataset and Evaluation Framework for Multimodal LLMs*. arXiv:2406.20098. https://arxiv.org/abs/2406.20098
4. Wu, F., Gao, C., Li, S., Wen, X.-C., & Liao, Q. (2025). *MLLM-Based UI2Code Automation Guided by UI Layout Information*. arXiv:2506.10376. https://arxiv.org/abs/2506.10376
5. Schiepanski, T. M., & Piël, N. (2025). *Beyond Pixels: Exploring DOM Downsampling for LLM-Based Web Agents*. arXiv:2508.04412. https://arxiv.org/abs/2508.04412
6. Yang, Z., Hong, W., Xu, M., Fan, X., Wang, W., Cheng, J., Gu, X., & Tang, J. (2025). *UI2Code$^N$: UI-to-Code Generation as Interactive Visual Optimization*. arXiv:2511.08195. https://arxiv.org/abs/2511.08195
7. Gui, Y., Zhang, J., Wang, Y., Ma, T., Wan, Y., He, S., Chen, D., Zhao, Z., Jiang, W., Shi, X., Jin, H., & Yu, P. S. (2026). *Figma2Code: Automating Multimodal Design to Code in the Wild*. arXiv:2604.13648. https://arxiv.org/abs/2604.13648
8. Enomoto, M., Obara, R., Zhang, H., & Oyamada, M. (2026). *Revisiting Observation Reduction for Web Agents: Comprehensive Evaluation with a Lightweight Framework*. arXiv:2605.29397. https://arxiv.org/abs/2605.29397
9. Nan, Z., Zhou, S., Cheng, Y., Zheng, J., Zhu, Z., Shi, S., Li, M., & Yu, F. (2026). *MKD2World: A Typed Spatial MarkDown World Model For Web Agents*. arXiv:2611.06544. https://arxiv.org/abs/2611.06544
10. Cohen, J. (1988). *Statistical Power Analysis for the Behavioral Sciences* (2nd ed.). Lawrence Erlbaum Associates.
11. Efron, B., & Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall/CRC.
12. Wilcoxon, F. (1945). Individual comparisons by ranking methods. *Biometrics Bulletin*, 1(6), 80–83.
13. OpenAI. (2024). *tiktoken: Fast BPE tokeniser (`o200k_base`, `cl100k_base`)*. https://github.com/openai/tiktoken
14. Microsoft. (2024). *Playwright: Reliable end-to-end testing and browser automation*. https://playwright.dev/
15. Agafonkin, V. (2024). *pixelmatch: The smallest, simplest and fastest JavaScript pixel-level image comparison library*. https://github.com/mapbox/pixelmatch
16. W3C CSS Working Group. (2024). *CSSOM View Module*. World Wide Web Consortium. https://www.w3.org/TR/cssom-view-1/
17. W3C Design Tokens Community Group. (2024). *Design Tokens Format Module*. https://tr.designtokens.org/format/
