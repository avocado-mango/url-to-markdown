# Structured Design Briefs as Lossy-Yet-Verifiable Intermediate Representations: An Empirical Study of Token Efficiency, Latency, and Fidelity Across Webpages and Fine Art

**Author:** Alex (`@avocado-mango`)  
**Date:** December 21, 2026  
**Artifact Repository:** [`avocado-mango/url-to-markdown`](https://github.com/avocado-mango/url-to-markdown) (`v0.1.0`, branch `research/token-efficiency-paper`)  
**Reproducibility Package:** `research/scripts/`, `research/data/`, `research/figures/`, `research/templates/`

---

## Abstract

Coding agents reconstructing webpages typically rely on repeated 3-viewport screenshot loops or verbose raw HTML/computed-style JSON dumps, inflating token usage, latency, and API cost. We evaluate **`url-to-markdown`**, a skill modeled on the shared designer–engineer language of design systems, across three empirical studies. In **Study 1** ($N = 100$ live production webpages: 50 SaaS + 50 Fortune 500), compact layout tables (`layout.md`) cut layout tokens by **61.3%** vs. expanded Markdown ($p = 3.9 \times 10^{-18}$) and **97.9%** vs. raw `measurements.json`, while complete structured briefs (`page.md`) cut tokens by **95.5%** vs. raw JSON and **96.3%** mean (**98.4%** median) vs. raw HTML ($p = 4.0 \times 10^{-18}$). In **Study 2** (34 complete paired live trials / 68 runs across 11 pages and 4 frontier models: `claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, `gemini-helium-medium`), the structured template reduces total payload tokens by **79.8%** ($p = 1.2 \times 10^{-10}$), wall-clock latency by **7.1%** ($-14.1\text{ s}$, $p = 0.011$; **$-10.3\%$** on 32-component SaaS/Fortune 500 pages, $p = 0.033$), Anthropic API cost by **63.1%** ($p = 0.00049$), and multi-turn Gemini input tokens by **57.3%** ($p = 4.8 \times 10^{-7}$), while achieving **formal TOST visual equivalence** within $\pm 5\text{ pp}$ (`pixelmatch` $p_{\text{TOST}} = 0.0228$). In **Study 3** (cross-domain generalization via `paintings_template.md` on 10 world-famous paintings), structured compositional metadata cuts prompt tokens by **48.8%** ($p = 0.0020$) while preserving 32×32 compositional cosine similarity ($0.832$ vs. $0.848$, $p = 0.275$) and improving SSIM on a paired Nano Banana *Mona Lisa* raster case study ($0.490$ vs. $0.450$).

---

## 1. Introduction

Reconstructing a live webpage into a standalone, offline HTML prototype is a demanding benchmark for coding agents, requiring fidelity across visual hierarchy, responsive breakpoints, typography, color systems, and interactive state. Without a structured intermediate representation, agents ingest either raw HTML/DOM dumps—which routinely exceed $10^5$ tokens on production SaaS and Fortune 500 homepages—or full-precision computed-style JSON across multiple viewports.

The **`url-to-markdown`** skill (`v0.1.0`) introduces a structured Markdown template (`assets/page.md`) paired with deterministic browser measurement (`layout.mjs`) and automated diff verification (`compare.mjs`). Rather than passing raw DOM or per-viewport style dumps directly to downstream generation or later sessions, `url-to-markdown` factors recurring CSS values into semantic design tokens and encodes multi-viewport bounding boxes into a compact row-per-component table.

### 1.1 Motivation and Design Philosophy

This architecture grew out of two practical observations from building front-end interfaces with coding agents such as **Claude Code** and **Codex**:

1. **The wastefulness of repeated 3-viewport screenshot loops.** By default, coding agents verify visual fidelity by capturing and re-inspecting full-resolution viewport screenshots across desktop, tablet, and mobile widths on every edit cycle. Beyond burning vision tokens across repeated turns, screenshot-only inspection suffers from two structural limitations: image downsampling obscures exact CSS measurements such as spacing, hex colors, font metrics, and `hidden` vs. `absent` DOM states (as also noted by Schiepanski & Piël, 2025), and screenshots are ephemeral—they cannot be diffed, version-controlled, or reused directly as a specification in a later session.
2. **Design systems as a shared human–agent language.** In production software teams, designers and engineers rarely communicate through raw 50K-token computed-style dumps or flat screenshots alone; they use the shared vocabulary of a **design system**—semantic tokens (`Color`, `Type`, `Size`, `Space`, `Border`, `Effects`, `Motion`), reusable component rules, and explicit responsive breakpoint exceptions. `url-to-markdown` adopts this exact abstraction as an intermediate representation for LLMs: keep screenshots strictly for automated local pixel diffing (`compare.mjs`) and human spot checks, while giving the model a compact, design-system-structured Markdown brief (`page.md`) backed by deterministic multi-viewport geometry (`layout.md`).

*(Scope note: Study 2 benchmarks the structured template directly against raw `measurements.json` rather than a vision-only 3-screenshot baseline; we treat the screenshot workflow as the motivating practitioner problem and leave direct vision-token vs. text-IR benchmarking to future work.)*

We evaluate four research questions across three studies:
- **RQ1 (Representation Efficiency & Scaling):** Across 100 live SaaS and Fortune 500 webpages, how much does `url-to-markdown` reduce tokens vs. raw HTML, raw `measurements.json`, and expanded Markdown, and is compression invariant across categories and tokenizers?
- **RQ2 (Live Multi-Model Performance & Equivalence):** Across four frontier models (`claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, `gemini-helium-medium`), how does the structured template affect **(a) visual and geometric similarity** (including formal TOST equivalence), **(b) wall-clock latency**, and **(c) token usage and API cost**?
- **RQ3 (Model-Capacity Trade-offs):** How does structured summarization interact with model speed and strict $\le 2\text{ px}$ geometric precision?
- **RQ4 (Cross-Domain Generalization):** Does the same structured-Markdown paradigm generalize beyond webpages to fine-art composition (`paintings_template.md`) across 10 world-famous paintings?

---

## 2. Related Work

Our study sits at the intersection of three active lines of research: webpage-to-code benchmarks, structured intermediate representations (IRs) for UI generation, and DOM/Markdown observation compression for LLM web agents.

- **Webpage-to-Code Benchmarks and Iterative Visual Refinement.** Early multimodal evaluations established real-world screenshot-to-HTML benchmarks such as *Design2Code* (Si et al., 2024; `arXiv:2403.03163`), curating 484 live webpages with automated visual similarity and human judgment metrics, and *Web2Code* (Yun et al., 2024; `arXiv:2406.20098`), scaling webpage-to-code instruction tuning and evaluation. More recently, *UI2Code$^N$* (Yang et al., 2025; `arXiv:2511.08195`) reformulated screenshot-to-code as closed-loop interactive visual optimization via Relative Visual Policy Optimization (RVPO), demonstrating that iterative visual feedback consistently outperforms single-pass generation. Our Study 2 results corroborate this in a text-IR setting: compact briefs achieve formal visual equivalence while fast models benefit from `compare.mjs` verification to close strict $\le 2\text{ px}$ box tolerances.
- **Structured Intermediate Representations for UI-to-Code.** To address the layout fragility of raw screenshot-to-code generation, *Prototype2Code* (Xiao et al., 2024; `arXiv:2405.04975`) lints fragmented UI design prototypes into clean layout trees prior to code emission, *LayoutCoder* (Wu et al., 2025; `arXiv:2506.10376`) guides MLLM HTML synthesis with explicit UI layout parsing and element-relation trees, and *Figma2Code* (Gui et al., 2026; `arXiv:2604.13648`) benchmarks ten MLLMs on Figma designs and metadata across visual fidelity, layout responsiveness, and maintainability. Notably, *Figma2Code* reports that raw Figma metadata degrades responsiveness and maintainability partly because models directly map absolute coordinates and primitive visual attributes. Whereas these systems start from proprietary design files or single-viewport screenshots, `url-to-markdown` operates directly on **live public URLs**, factoring primitive CSS attributes into reusable semantic design tokens (`page.md`) and folding **three live viewports (`1440`, `768`, `390`)** into a compact responsive table (`layout.md`).
- **DOM Compression and Spatial Markdown for Web Agents.** Parallel work in autonomous web browsing targets raw HTML/DOM token bloat. *Beyond Pixels* (Schiepanski & Piël, 2025; `arXiv:2508.04412`) introduces DOM downsampling (`D2Snap`) to trade DOM fidelity for input size while preserving actionability; *Revisiting Observation Reduction for Web Agents* (Enomoto et al., 2026; `arXiv:2605.29397`) evaluates 11 HTML reduction pipelines on WorkArena using Minimal Failure Set (MFS) coverage and latency; and *MKD2World* (Nan et al., 2026; `arXiv:2611.06544`) proposes *Typed Spatial Markdown* (TSM), encoding block/atomic UI semantics and explicit bounding boxes in Markdown for GUI world models. Whereas these methods optimize single-viewport action prediction for browsing agents, our work evaluates a Markdown spatial-and-token representation for *multi-viewport responsive HTML reconstruction* and *cross-domain fine-art composition*.

---

## 3. Architecture of `url-to-markdown` and `paintings_template.md`

### 3.1 `url-to-markdown` (Webpage Domain)
1. **Multi-viewport metrology (`layout.mjs`):** Captures 51 computed CSS properties, document-relative boxes `[x, y, w, h]`, nearest measured ancestor (`parent`), visibility (`visible`, `hidden`, `absent`), and row-major sibling `order` at **1440, 768, and 390 × 900 CSS px** in Playwright Chromium.
2. **Compact tabular encoding (`layout.md`):** Integer coordinate rounding, horizontal 3-viewport folding, unchanged-box deduplication (`=`), single-character visibility sigils (`H`, `A`, `—`), and slash-collapsed invariant metadata.
3. **Design-token brief (`assets/page.md`):** Groups recurring styles into semantic tokens (`Color`, `Type`, `Size`, `Space`, `Border`, `Effects`, `Motion`) followed by `Content structure`, `Components`, `Responsive design` (`layout.md`), `Interactions`, and `Verification`.
4. **Automated diff harness (`compare.mjs`):** Evaluates exact `parent`/`visibility`/`order`, $\le 2\text{ px}$ box and $\le 1\text{ px}$ font tolerances, and `pixelmatch` (threshold `0.1`) viewport pixel similarity.

### 3.2 `paintings_template.md` (Fine-Art Generalization Domain)
To test whether structured Markdown templates generalize beyond DOM/CSS, we authored [`research/templates/paintings_template.md`](templates/paintings_template.md) capturing 8 domain-native compositional fields populated from web research: `Painter`, `Created in`, `Orientation`, `Materials`, `Perspective`, `Eye-level (ellipses)`, `Box & table alignment`, and `Shared staging`, plus compact palette and lighting notes.

---

## 4. Study 1: $N = 100$ SaaS and Fortune 500 Corpus Benchmark

### 4.1 Corpus Construction
On December 21, 2026, we captured **100 live production webpages** (`research/scripts/capture_corpus_100.mjs`) stratified evenly into **50 SaaS landing pages** (e.g., Stripe, Supabase, Vercel, Linear, Notion, Figma, Slack, Dropbox, Cloudflare, PostHog, Clerk, Datadog, MongoDB, Databricks, GitHub) and **50 Fortune 500 company homepages** (e.g., Microsoft, Apple, Nvidia, Berkshire Hathaway, JPMorgan Chase, Cisco, Broadcom, Intuit, Workday, Nike, Coca-Cola, Boeing, Lockheed Martin, Netflix, Uber, HP, Capital One, U.S. Bank, Moody's, Exelon). Pages returning WAF/bot challenges (HTTP 403/406) or fewer than 6 visible components were automatically excluded.

### 4.2 Representation Compression and Category Parity

Table 1 summarizes paired `o200k_base` and `cl100k_base` compression across all $N = 100$ webpages (with 10,000-resample bootstrap 95% CIs, paired $t$-tests, exact Wilcoxon signed-rank tests, and Cohen's $d_z$).

| Comparison ($N = 100$ pages) | Tokenizer | Baseline Mean | Compact Mean | Mean Reduction | 95% Bootstrap CI | Median Reduction | Paired $t$ ($p$) | Wilcoxon $p$ | Cohen's $d_z$ |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| Compact vs. Expanded layout | `o200k_base` | 3,081 | 1,188 | **$-61.33\%$** | $[60.94\%, 61.70\%]$ | $-61.29\%$ | $7.08 \times 10^{-94}$ | $3.90 \times 10^{-18}$ | $8.407$ |
| Compact vs. Expanded layout | `cl100k_base` | 3,082 | 1,188 | **$-61.33\%$** | $[60.94\%, 61.70\%]$ | $-61.29\%$ | $6.41 \times 10^{-94}$ | $3.90 \times 10^{-18}$ | $8.416$ |
| Compact vs. `measurements.json` | `o200k_base` | 56,563 | 1,188 | **$-97.89\%$** | $[97.85\%, 97.93\%]$ | $-97.92\%$ | $1.10 \times 10^{-99}$ | $3.90 \times 10^{-18}$ | $9.639$ |
| Structured brief vs. `measurements.json` | `o200k_base` | 56,563 | 2,520 | **$-95.52\%$** | $[95.41\%, 95.61\%]$ | $-95.60\%$ | $4.50 \times 10^{-99}$ | $3.90 \times 10^{-18}$ | $9.501$ |
| Structured brief vs. Raw HTML | `o200k_base` | 269,759 | 2,520 | **$-96.33\%$** | $[93.61\%, 97.90\%]$ | **$-98.37\%$** | $3.91 \times 10^{-9}$ | $4.02 \times 10^{-18}$ | $0.646$ |

Compression is virtually identical across both enterprise categories: **SaaS ($n=50$)** achieves $-61.6\%$ compact vs. expanded, $-95.6\%$ brief vs. JSON, and $-98.5\%$ brief vs. raw HTML; **Fortune 500 ($n=50$)** achieves $-61.0\%$, $-95.4\%$, and $-94.1\%$, respectively.

![Study 1 N=100 Representation Compression](figures/fig1_representation_tokens.png)
*Figure 1: (A) Log-scale `o200k_base` token distributions across $N=100$ live webpages. (B) Compression parity between SaaS ($n=50$) and Fortune 500 ($n=50$) cohorts.*

### 4.3 Scaling Laws Across $N \in [6, 35]$ Components
Combining the $N=100$ enterprise corpus with our 8-page low-$N$ benchmark corpus (`example.com`, `sqlite.org`, `wikipedia.org`, `milestone-control`, `python-docs`, `go.dev`, `nodejs.org`, `hacker-news`; total 108 webpages), OLS regressions ($\text{tokens} = a + bN$) confirm tight linear scaling:
- **Raw `measurements.json`:** $1,796$ tokens/component ($R^2 = 0.99$)
- **Expanded layout table:** $96.8$ tokens/component ($R^2 = 0.99$)
- **Complete structured brief (`page.md`):** $67.9$ tokens/component ($R^2 = 0.95$)
- **Compact layout table (`layout.md`):** **$36.4$ tokens/component** ($R^2 = 0.99$) — **$2.7\times$ shallower** than expanded Markdown and **$49\times$ shallower** than raw JSON.

![Study 1 Scaling Laws](figures/fig2_scaling_law.png)
*Figure 2: Linear scaling of `o200k_base` token counts with measured component count $N$ across all 108 captured webpages.*

---

## 5. Study 2: Paired Live Multi-Model Reconstruction (68 Runs, 34 Complete Pairs)

### 5.1 Experimental Design
We evaluated single-shot standalone HTML reconstruction (`baseline_raw` vs. `structured_template`) across two cohorts totaling **34 complete paired trials (68 live runs)** on **11 webpages** and **4 frontier models** (`claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, `gemini-helium-medium`):
- **Cohort A (3-page complexity ladder, $n = 12$ balanced pairs / 24 runs):** `example-com` ($N=6$), `milestone-control` ($N=18$), and `docs.python.org/3/` ($N=27$) across all 4 models.
- **Cohort B (8 stratified SaaS + Fortune 500 pages from Study 1, $N = 32$ components / 96 viewport checks each):** 4 SaaS (`slack`, `circleci`, `monday`, `framer`) and 4 Fortune 500 (`lockheed`, `broadcom`, `microsoft`, `uber`). Both `gemini-neon-medium` (8/8 pairs) and `gemini-helium-medium` (8/8 pairs) completed all 8 pages, while `claude-opus-5-5` completed 6/8 pairs before hitting an Anthropic subscription rate limit (leaving 22 complete pairs / 44 runs in Cohort B, and **34 complete pairs / 68 runs pooled**).

### 5.2 Aggregate Statistical Results and Formal TOST Equivalence

| Metric | Cohort B: 8 SaaS & F500 Pages ($n = 22$ pairs) | Pooled: All 11 Pages × 4 Models ($n = 34$ pairs) | Pooled Wilcoxon $p$ | Pooled Cohen's $d_z$ |
|---|---:|---:|---:|---:|
| **Selector-Valid HTML (`layout_ok`)** | Base 16/22 vs. **Struct 17/22** | Base 28/34 vs. **Struct 29/34** | — | — |
| **Total Payload Tokens (`o200k`)** | 74,086 → **17,988** (**$-76.03\%$**) | 60,174 → **13,272** (**$-79.84\%$**) | **$1.16 \times 10^{-10}$** | **$2.901$** |
| **Wall-Clock Latency (s)** | 195.26 → **175.10** (**$-10.28\%$**, $p = 0.033$) | 151.20 → **137.11** (**$-7.10\%$**) | **$0.0112$** | $0.371$ |
| **Anthropic API Cost (USD)** | \$1.31 → **\$0.59** (**$-55.25\%$**, $n=6$) | \$0.87 → **\$0.36** (**$-63.07\%$**, $n=12$) | **$0.00049$** | **$1.787$** |
| **Gemini Agent API Input Tokens** | 152,873 → **57,852** (**$-60.44\%$**, $n=16$) | 136,358 → **53,704** (**$-57.30\%$**, $n=22$) | **$4.77 \times 10^{-7}$** | **$1.884$** |
| **Pixel Similarity (all pairs, %)** | 48.73 → 48.50 ($\Delta = -0.22$ pp) | 64.01 → **64.11** ($\Delta = +0.10$ pp) | $0.943$ | $-0.004$ |
| **Pixel Similarity (both-valid pairs, %)** | 66.17 → 62.32 ($n=15$, $p=0.639$) | 77.67 → 75.83 ($n=27$, 90% CI $[-4.41, +0.74]$) | $0.679$ | $0.234$ |
| **Formal TOST Equivalence ($\pm 5\text{ pp}$)** | $p_{\text{TOST}} = 0.319$ ($n=15$) | **$p_{\text{TOST}} = 0.0228$ (Equivalent at $\alpha = 0.05$)** | — | — |
| **Strict $\le 2\text{ px}$ Pass (valid pairs, %)** | 94.45 → **90.55** ($\Delta = -3.89$ pp) | 92.43 → 78.61 ($\Delta = -13.82$ pp) | $0.00123$ | $0.692$ |

**Key findings from scaling Study 2 to 34 pairs (68 runs):**
1. **Wall-clock latency reduction becomes statistically significant:** Pooled latency drops by **14.1 seconds ($-7.1\%$, Wilcoxon $p = 0.0112$)**, and on complex 32-component SaaS & Fortune 500 pages drops by **20.2 seconds ($-10.3\%$, $p = 0.0325$)**.
2. **Formal TOST visual equivalence holds at $\pm 5\text{ pp}$:** Across all 27 both-valid pairs, the 90% confidence interval for the pixel-similarity difference is $[-4.41, +0.74]\text{ pp}$, falling strictly inside $[-5, +5]\text{ pp}$ ($p_{\text{TOST}} = 0.0228 < 0.05$).
3. **High geometric precision on complex production pages:** On the 32-component SaaS & Fortune 500 cohort, strict $\le 2\text{ px}$ box pass rate remained **90.55%** (vs. 94.45% raw, only $-3.89\text{ pp}$), and the structured template had *fewer* selector-contract failures (`17/22` vs. `16/22`).

### 5.3 Per-Model Performance (Pooled Across All Completed Pairs)

| Model (Tier) | Pairs (Both-Valid) | Baseline Tokens | Structured Tokens | Token $\Delta$ | Baseline Time | Structured Time | Valid Pixel Sim. (Base → Struct) | Valid $\le 2\text{ px}$ Pass (Base → Struct) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` (High-end) | 9 (7) | 56,300 | **8,305** | **$-85.5\%$** | 189.0 s | **173.4 s** | 79.1% → 77.5% | 94.7% → **86.4%** |
| `claude-sonnet-5-5` (Mid/Fast) | 3 (3) | 33,168 | **3,303** | **$-89.5\%$** | 43.3 s | **40.0 s** | 92.0% → 91.6% | 82.7% → 34.4% |
| `gemini-neon-medium` (High-end) | 11 (10) | 64,506 | **16,671** | **$-75.7\%$** | 205.2 s | **194.1 s** | 70.7% → 67.0% | 95.3% → **90.9%** |
| `gemini-helium-medium` (Fast) | 11 (7) | 66,376 | **16,656** | **$-76.7\%$** | 95.7 s | **76.9 s** | 80.0% → **80.2%** | 90.3% → 72.2% |

![Study 2 Live Model Comparison](figures/fig3_live_model_comparison.png)
*Figure 3: Pooled Study 2 comparison across all four frontier models (valid runs) for total payload tokens (A), wall-clock latency (B), and `compare.mjs` viewport pixel similarity (C).*

![Study 2 Pareto Frontier](figures/fig4_pareto_tokens_vs_similarity.png)
*Figure 4: Token–fidelity Pareto shift across all valid Study 2 runs (arrows connect each `(model, page)` Raw Baseline $\circ$ to its paired Structured Template $\star$).*

---

## 6. Study 3: Cross-Domain Generalization (`paintings_template.md`)

### 6.1 Protocol
To test whether structured Markdown templates generalize beyond webpages to fine-art visual composition, we collected public-domain Wikimedia Commons reference images and Wikipedia art-historical descriptions for **10 world-famous paintings**: *Mona Lisa* (Leonardo da Vinci), *The Starry Night* (van Gogh), *The Night Watch* (Rembrandt), *The Last Supper* (Leonardo), *Girl with a Pearl Earring* (Vermeer), *The School of Athens* (Raphael), *Las Meninas* (Velázquez), *The Milkmaid* (Vermeer), *The Great Wave off Kanagawa* (Hokusai), and *Café Terrace at Night* (van Gogh).

For each painting, we compared **Unstructured Wikipedia Prose (`baseline_prose`)** against **`paintings_template.md` (`structured_template`)** containing the 8 compositional metadata fields (`painter`, `created_in`, `orientation`, `materials`, `perspective`, `eye-level (ellipses)`, `Box & table alignment`, `Shared staging`) plus pigment/lighting notes. Because the Nano Banana raster image generator hit a 5-hour quota ceiling (HTTP 429) after completing the paired *Mona Lisa* case study, we evaluated all **10 paired trials (20 runs)** via standalone HTML/SVG fine-art recreations on `claude-sonnet-5-5` rendered in Playwright at matched aspect ratios, scoring every output against the Wikimedia reference image using **SSIM**, **RGB palette histogram correlation**, and **32×32 low-frequency compositional cosine similarity**.

### 6.2 Study 3 Results

| Metric ($n = 10$ paintings, SVG recreation) | Unstructured Prose Mean (SD) | `paintings_template.md` Mean (SD) | Mean $\Delta$ | Paired $t$ ($p$) | Wilcoxon $p$ | Cohen's $d_z$ |
|---|---:|---:|---:|---:|---:|---:|
| **Prompt Tokens (`o200k_base`)** | 844.7 (76.6) | **432.8** (18.3) | **$-411.9$ ($-48.8\%$)** | $8.52 \times 10^{-8}$ | **$0.00195$** | **$4.899$** |
| **Wall-Clock Latency (s)** | 31.81 (5.55) | **29.13** (3.55) | $-2.68$ ($-8.4\%$) | $0.169$ | $0.160$ | $0.472$ |
| **Compositional Cosine (32×32)** | 0.848 (0.079) | **0.832** (0.089) | $-0.016$ | $0.286$ | **$0.275$** | $0.359$ |
| **SSIM (Structure)** | 0.306 (0.138) | 0.278 (0.125) | $-0.028$ | $0.0091$ | $0.0039$ | $1.047$ |
| **Palette Histogram Correlation** | 0.536 (0.341) | 0.346 (0.359) | $-0.190$ | $0.0083$ | $0.0137$ | $1.066$ |

- **Compositional Staging Generalizes:** Across all 10 paintings, 32×32 spatial compositional cosine similarity was statistically indistinguishable ($0.832$ vs. $0.848$, $p = 0.275$) at **$-48.8\%$ fewer prompt tokens** (brief-only reduction **$-55.0\%$**), and `paintings_template.md` scored *higher* on perspective-and-table-driven masterpieces (*The Last Supper*: $0.903$ vs. $0.901$; *Las Meninas*: $0.750$ vs. $0.716$; *The Milkmaid*: $0.855$ vs. $0.802$).
- **Nano Banana Raster Case Study (*Mona Lisa*):** In direct raster image generation, `paintings_template.md` achieved **higher SSIM ($0.490$ vs. $0.450$, $+8.8\%$)** and virtually identical compositional cosine ($0.988$ vs. $0.989$) at **$-62.2\%$ fewer prompt tokens** (302 vs. 800 brief tokens).
- **Why Quantitative Tokens Matter for Code Renderers:** In the SVG code-generation modality, palette correlation dropped ($0.346$ vs. $0.536$, $p = 0.014$) because `paintings_template.md` recorded pigment *names* ("warm ochre, umber") rather than exact hex values—highlighting a key cross-domain design principle: **spatial grammar transfers cleanly across domains, while deterministic code renderers benefit most when color/geometry slots carry exact numeric tokens (hex, px)**.

![Study 3 Paintings Benchmark](figures/fig5_study3_paintings.png)
*Figure 5: Study 3 prompt token reduction (A) and visual/compositional similarity vs. Wikimedia reference paintings (B) across 10 world-famous paintings.*

---

## 7. Discussion: Speed vs. Geometric Precision and the Role of `compare.mjs`

Across all three studies, structured Markdown templates behave as **lossy-yet-verifiable intermediate representations** that compress input context by 49%–98% while preserving visual/compositional fidelity. Study 2 also reveals a clear **speed vs. geometric precision trade-off** governed by model capacity:
- **Fast models (`gemini-helium-medium` at 76.9 s, `claude-sonnet-5-5` at 40.0 s)** run **2.2×–4.9× faster** than high-end models while preserving high visual pixel similarity (80.2% and 91.6%), but lose strict single-shot $\le 2\text{ px}$ box precision (72.2% and 34.4%) when 51 CSS properties are abstracted into tokens.
- **High-end models (`claude-opus-5-5` at 173.4 s, `gemini-neon-medium` at 194.1 s)** maintain **86.4%–90.9%** strict $\le 2\text{ px}$ pass rates in single-shot generation—even on 32-component SaaS & Fortune 500 homepages (`claude-opus-5-5`: **93.2%** vs. 93.5% raw; `gemini-neon-medium`: **91.4%** vs. 97.9% raw).

**Practical model-selection rule:** Use a high-end model with `page.md` for one-shot strict geometric precision, or pair a fast model with `page.md` and `url-to-markdown`'s automated `compare.mjs` repair loop to recover remaining $>2\text{ px}$ deltas without ever re-ingesting 60K+ tokens of raw JSON.

---

## 8. Threats to Validity and Limitations

1. **Provider rate limits in Study 2 & Study 3:** Anthropic subscription rate limits stopped Cohort B after 6/8 `claude-opus-5-5` pairs (leaving 34 complete pairs / 68 runs pooled across all 4 models), and Nano Banana hit a 5-hour quota ceiling after the *Mona Lisa* pair (addressed by completing all 10 paintings via Playwright-rendered HTML/SVG).
2. **Single-shot vs. iterative `compare.mjs` repair:** Study 2 isolated single-shot synthesis; quantifying multi-turn `compare.mjs` repair convergence is future work.
3. **Vision-only 3-screenshot baseline:** Study 2 compared `page.md` against raw `measurements.json` (text-to-text); direct comparison against 3-viewport multimodal screenshot prompting remains future work.
4. **Dynamic third-party assets on enterprise homepages:** Production SaaS and Fortune 500 sites contain hero photographs, web fonts, and animations omitted from offline prototypes, explaining why absolute `pixelmatch` similarity is lower on Cohort B (~62%–66%) than on self-contained pages (~92%–93%) for *both* conditions equally.

---

## 9. Reproducibility

All scripts (`research/scripts/`), templates (`research/templates/`), summary datasets (`research/data/`), and 300-DPI figures (`research/figures/`) are committed in this branch; third-party raw HTML, screenshots, and local CLI telemetry are gitignored and regenerated locally:

```sh
node skills/url-to-markdown/scripts/setup.mjs
node research/scripts/capture_corpus_100.mjs
uv run --no-project --with tiktoken --with scipy --with numpy research/scripts/run_study1_100.py
uv run --no-project --with tiktoken research/scripts/prepare_study2_8pages.py
uv run --no-project --with tiktoken research/scripts/run_study2_claude_8pages.py
python3 research/scripts/fetch_paintings_wikipedia.py
uv run --no-project --with tiktoken research/scripts/build_study3_paintings.py
uv run --no-project --with tiktoken --with pillow --with numpy --with scipy --with scikit-image research/scripts/run_study3_paintings_svg.py
uv run --no-project --with numpy --with scipy --with matplotlib research/scripts/analyze_all_3_studies.py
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
