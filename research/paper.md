# Structured Design Briefs for Token-Efficient and Verifiable Webpage Reconstruction with Large Language Models

**Author:** Alex (`@avocado-mango`), Independent Researcher  
**Date:** December 21, 2026  
**Artifact Repository:** [`avocado-mango/url-to-markdown`](https://github.com/avocado-mango/url-to-markdown) (`v0.1.0`, branch `research/token-efficiency-paper`)  
**Reproducibility Package:** `research/scripts/`, `research/data/`, `research/figures/`, `research/templates/`

---

## Abstract

Coding agents reconstructing webpages typically rely on repeated 3-viewport screenshot loops or verbose raw HTML/computed-style JSON dumps, inflating token usage, latency, and API cost. We evaluate **`url-to-markdown`**, a structured intermediate representation modeled on the shared designer–engineer language of design systems: it compresses multi-viewport browser measurements into a reusable Markdown brief (`page.md`), a horizontally folded 3-viewport layout table (`layout.md`), and an automated diff harness (`compare.mjs`). Across **$N = 100$ live production webpages** (50 SaaS + 50 Fortune 500; **Study 1**), `layout.md` reduces layout tokens by **61.33%** vs. expanded Markdown ($p = 3.9 \times 10^{-18}$) and **97.89%** vs. raw `measurements.json`, while complete structured briefs (`page.md`) reduce tokens by **95.52%** vs. raw JSON and **96.33%** mean-of-pairs (**99.01%** ratio-of-means, **98.37%** median) vs. raw HTML ($p = 4.0 \times 10^{-18}$). Across **34 complete paired live trials (68 runs)** spanning 11 distinct webpages and 4 frontier models (`claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, `gemini-helium-medium`; **Study 2**), the structured template cuts total payload tokens by **79.84%** mean-of-pairs (**77.94%** ratio-of-means; page-clustered 95% CI $[76.20\%, 83.34\%]$, MixedLM $p = 5.1 \times 10^{-89}$), Anthropic API cost by **63.07%** ($p = 0.00049$), and multi-turn Gemini input tokens by **57.30%** ($p = 4.8 \times 10^{-7}$), while reducing wall-clock latency by **14.1 s** (page-clustered 95% CI $[-28.7, -3.6]\text{ s}$, Wilcoxon $p = 0.011$). Visual pixel similarity remains comparable (**75.83%** vs. **77.67%**, MixedLM $p = 0.274$, naive $\pm 5\text{ pp}$ TOST $p = 0.0228$, page-clustered 95% CI $[-7.07, +2.10]\text{ pp}$), while single-shot strict $\le 2\text{ px}$ box accuracy declines from **92.43%** to **78.61%** (MixedLM $p = 0.0023$)—exposing a capacity-dependent speed-vs.-precision trade-off that motivates automated `compare.mjs` verification and a 4-condition, 30-page follow-up benchmark.

---

## 1. Introduction

Reconstructing a live webpage into a standalone, offline HTML prototype is a demanding benchmark for coding agents, requiring fidelity across visual hierarchy, responsive breakpoints, typography, color systems, and interactive state. Without a structured intermediate representation, agents ingest either raw HTML/DOM dumps—which routinely exceed $10^5$ tokens on production SaaS and Fortune 500 homepages—or full-precision computed-style JSON across multiple viewports.

The **`url-to-markdown`** skill (`v0.1.0`) introduces a structured Markdown template (`assets/page.md`) paired with deterministic browser measurement (`layout.mjs`) and automated diff verification (`compare.mjs`). Rather than passing raw DOM or per-viewport style dumps directly to downstream generation or later sessions, `url-to-markdown` factors recurring CSS values into semantic design tokens and encodes multi-viewport bounding boxes into a compact row-per-component table.

### 1.1 Motivation and Design Philosophy

This architecture grew out of two practical observations from building front-end interfaces with coding agents such as **Claude Code** and **Codex**:

1. **The wastefulness of repeated 3-viewport screenshot loops.** By default, coding agents verify visual fidelity by capturing and re-inspecting full-resolution viewport screenshots across desktop, tablet, and mobile widths on every edit cycle. Beyond burning vision tokens across repeated turns, screenshot-only inspection suffers from two structural limitations: image downsampling obscures exact CSS measurements such as spacing, hex colors, font metrics, and `hidden` vs. `absent` DOM states (as also noted by Schiepanski & Piël, 2025), and screenshots are ephemeral—they cannot be diffed, version-controlled, or reused directly as a specification in a later session.
2. **Design systems as a shared human–agent language.** In production software teams, designers and engineers rarely communicate through raw 50K-token computed-style dumps or flat screenshots alone; they use the shared vocabulary of a **design system**—semantic tokens (`Color`, `Type`, `Size`, `Space`, `Border`, `Effects`, `Motion`), reusable component rules, and explicit responsive breakpoint exceptions. `url-to-markdown` adopts this exact abstraction as an intermediate representation for LLMs: keep screenshots strictly for automated local pixel diffing (`compare.mjs`) and human spot checks, while giving the model a compact, design-system-structured Markdown brief (`page.md`) backed by deterministic multi-viewport geometry (`layout.md`).

*(Scope note: Study 2 benchmarks the structured template directly against raw `measurements.json` rather than a vision-only 3-screenshot baseline; we treat the screenshot workflow as the motivating practitioner problem and leave direct vision-token vs. text-IR benchmarking to future work.)*

We evaluate three core research questions across two primary studies (with an exploratory cross-domain fine-art study archived in Appendix E):
- **RQ1 (Representation Efficiency & Scaling):** Across 100 live SaaS and Fortune 500 webpages, how much does `url-to-markdown` reduce tokens vs. raw HTML, raw `measurements.json`, and expanded Markdown, and is compression invariant across categories and tokenizers?
- **RQ2 (Live Multi-Model Performance & Page-Clustered Fidelity):** Across four frontier models (`claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, `gemini-helium-medium`), how does the structured template affect **(a) visual pixel similarity and strict $\le 2\text{ px}$ box accuracy**, **(b) wall-clock latency**, and **(c) token usage and API cost**, accounting for page-level clustering?
- **RQ3 (Model-Capacity Trade-offs):** How does structured summarization interact with model speed and single-shot strict $\le 2\text{ px}$ geometric precision, and what does this imply for pairing compact briefs with iterative `compare.mjs` verification?

---

## 2. Related Work

Our study sits at the intersection of three active lines of research: webpage-to-code benchmarks, structured intermediate representations (IRs) for UI generation, and DOM/Markdown observation compression for LLM web agents.

- **Webpage-to-Code Benchmarks and Iterative Visual Refinement.** Early multimodal evaluations established real-world screenshot-to-HTML benchmarks such as *Design2Code* (Si et al., 2024; `arXiv:2403.03163`), curating 484 live webpages with automated visual similarity and human judgment metrics, and *Web2Code* (Yun et al., 2024; `arXiv:2406.20098`), scaling webpage-to-code instruction tuning and evaluation. More recently, *UI2Code$^N$* (Yang et al., 2025; `arXiv:2511.08195`) reformulated screenshot-to-code as closed-loop interactive visual optimization via Relative Visual Policy Optimization (RVPO), demonstrating that iterative visual feedback consistently outperforms single-pass generation. Our Study 2 results corroborate this in a text-IR setting: compact briefs achieve formal visual equivalence while fast models benefit from `compare.mjs` verification to close strict $\le 2\text{ px}$ box tolerances.
- **Structured Intermediate Representations for UI-to-Code.** To address the layout fragility of raw screenshot-to-code generation, *Prototype2Code* (Xiao et al., 2024; `arXiv:2405.04975`) lints fragmented UI design prototypes into clean layout trees prior to code emission, *LayoutCoder* (Wu et al., 2025; `arXiv:2506.10376`) guides MLLM HTML synthesis with explicit UI layout parsing and element-relation trees, and *Figma2Code* (Gui et al., 2026; `arXiv:2604.13648`) benchmarks ten MLLMs on Figma designs and metadata across visual fidelity, layout responsiveness, and maintainability. Notably, *Figma2Code* reports that raw Figma metadata degrades responsiveness and maintainability partly because models directly map absolute coordinates and primitive visual attributes. Whereas these systems start from proprietary design files or single-viewport screenshots, `url-to-markdown` operates directly on **live public URLs**, factoring primitive CSS attributes into reusable semantic design tokens (`page.md`) and folding **three live viewports (`1440`, `768`, `390`)** into a compact responsive table (`layout.md`).
- **DOM Compression and Spatial Markdown for Web Agents.** Parallel work in autonomous web browsing targets raw HTML/DOM token bloat. *Beyond Pixels* (Schiepanski & Piël, 2025; `arXiv:2508.04412`) introduces DOM downsampling (`D2Snap`) to trade DOM fidelity for input size while preserving actionability; *Revisiting Observation Reduction for Web Agents* (Enomoto et al., 2026; `arXiv:2605.29397`) evaluates 11 HTML reduction pipelines on WorkArena using Minimal Failure Set (MFS) coverage and latency; and *MKD2World* (Nan et al., 2026; `arXiv:2611.06544`) proposes *Typed Spatial Markdown* (TSM), encoding block/atomic UI semantics and explicit bounding boxes in Markdown for GUI world models. Whereas these methods optimize single-viewport action prediction for browsing agents, our work evaluates a Markdown spatial-and-token representation for *multi-viewport responsive HTML reconstruction* and *cross-domain fine-art composition*.

---

## 3. Architecture of `url-to-markdown`

1. **Multi-viewport metrology (`layout.mjs`):** Captures 51 computed CSS properties, document-relative boxes `[x, y, w, h]`, nearest measured ancestor (`parent`), visibility (`visible`, `hidden`, `absent`), and row-major sibling `order` at **1440, 768, and 390 × 900 CSS px** in Playwright Chromium.
2. **Compact tabular encoding (`layout.md`):** Integer coordinate rounding, horizontal 3-viewport folding, unchanged-box deduplication (`=`), single-character visibility sigils (`H`, `A`, `—`), and slash-collapsed invariant metadata.
3. **Design-token brief (`assets/page.md`):** Groups recurring styles into semantic tokens (`Color`, `Type`, `Size`, `Space`, `Border`, `Effects`, `Motion`) followed by `Content structure`, `Components`, `Responsive design` (`layout.md`), `Interactions`, and `Verification`.
4. **Automated diff harness (`compare.mjs`):** Evaluates exact `parent`/`visibility`/`order`, $\le 2\text{ px}$ box and $\le 1\text{ px}$ font tolerances, and `pixelmatch` (threshold `0.1`) viewport pixel similarity.

---

## 4. Study 1: $N = 100$ SaaS and Fortune 500 Corpus Benchmark

### 4.1 Corpus Construction
On December 21, 2026, we captured **100 live production webpages** (`research/scripts/capture_corpus_100.mjs`) stratified evenly into **50 SaaS landing pages** (e.g., Stripe, Supabase, Vercel, Linear, Notion, Figma, Slack, Dropbox, Cloudflare, PostHog, Clerk, Datadog, MongoDB, Databricks, GitHub) and **50 Fortune 500 company homepages** (e.g., Microsoft, Apple, Nvidia, Berkshire Hathaway, JPMorgan Chase, Cisco, Broadcom, Intuit, Workday, Nike, Coca-Cola, Boeing, Lockheed Martin, Netflix, Uber, HP, Capital One, U.S. Bank, Moody's, Exelon). Pages returning WAF/bot challenges (HTTP 403/406) or fewer than 6 visible components were automatically excluded.

### 4.2 Representation Compression and Category Parity

Table 1 summarizes paired `o200k_base` and `cl100k_base` compression across all $N = 100$ webpages (`research/data/phase1_audit.json`). To prevent aggregation ambiguity, we explicitly report **both** the *mean of per-page percentage reductions* ($\frac{1}{N}\sum_i \frac{b_i - c_i}{b_i}$) and the *ratio-of-means reduction* ($\frac{\bar{b} - \bar{c}}{\bar{b}}$).

| Comparison ($N = 100$ pages) | Tokenizer | Baseline Mean | Compact Mean | Mean-of-Pairs $\Delta$ | Ratio-of-Means $\Delta$ | Median $\Delta$ | Wilcoxon $p$ | Cohen's $d_z$ |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Compact vs. Expanded layout | `o200k_base` | 3,071 | 1,187 | **$-61.33\%$** | $-61.37\%$ | $-61.29\%$ | $3.90 \times 10^{-18}$ | $8.407$ |
| Compact vs. Expanded layout | `cl100k_base` | 3,082 | 1,188 | **$-61.33\%$** | $-61.45\%$ | $-61.29\%$ | $3.90 \times 10^{-18}$ | $8.416$ |
| Compact vs. `measurements.json` | `o200k_base` | 56,535 | 1,187 | **$-97.89\%$** | $-97.90\%$ | $-97.92\%$ | $3.90 \times 10^{-18}$ | $9.639$ |
| Structured brief vs. `measurements.json` | `o200k_base` | 56,535 | 2,513 | **$-95.52\%$** | $-95.55\%$ | $-95.60\%$ | $3.90 \times 10^{-18}$ | $9.501$ |
| Structured brief vs. Raw HTML | `o200k_base` | 253,718 | 2,513 | **$-96.33\%$** | **$-99.01\%$** | **$-98.37\%$** | $4.02 \times 10^{-18}$ | $0.646$ |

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

### 5.3 Page-Clustered Bootstrap and Mixed-Effects Model Audit

Because multiple models evaluated the same 11 distinct webpages ($n = 34$ paired trials), naive pooled tests understate variance when page-level effects dominate. We therefore audited all Study 2 metrics with **page-clustered bootstrap 95% CIs** (10,000 resamples over the 11 distinct pages) and **Linear Mixed-Effects Models** (`outcome ~ condition + (1 | page)`, `research/scripts/audit_and_mixed_effects.py`):

| Outcome ($k = 11$ distinct pages) | Mean-of-Pairs / Ratio-of-Means | Page-Clustered 95% CI | MixedLM $\beta$ (SE) | MixedLM $p$ | Page ICC |
|---|---:|---|---:|---:|---:|
| **Total Payload Tokens (`o200k`)** | $-79.84\%$ / $-77.94\%$ | $[-83.34\%, -76.20\%]$ | $-46{,}902$ (2,345) | **$5.11 \times 10^{-89}$** | $0.663$ |
| **Wall-Clock Latency (s)** | $-7.10\%$ / $-9.32\%$ | $[-28.72, -3.63]\text{ s}$ | $-14.09$ (15.58) | $0.366$ | $0.425$ |
| **Pixel Similarity (valid pairs, pp)** | $-1.83\text{ pp}$ | $[-7.07, +2.10]\text{ pp}$ | $-1.83$ (1.67) | $0.274$ | **$0.936$** |
| **Strict $\le 2\text{ px}$ Pass (valid, pp)** | $-13.82\text{ pp}$ | $[-20.88, -4.66]\text{ pp}$ | $-13.82$ (4.53) | **$0.00230$** | $0.127$ |

This audit surfaces two essential methodological insights:
1. **High page-level clustering on visual similarity ($\text{ICC} = 0.936$):** 93.6% of variance in `pixelmatch` similarity lies between pages rather than between conditions. While naive pooled TOST passes at $\pm 5\text{ pp}$ ($p_{\text{TOST}} = 0.0228$), the page-clustered 95% CI widens to $[-7.07, +2.10]\text{ pp}$. Confirming tight visual equivalence therefore requires expanding to **30–50 distinct webpages** rather than adding more models to the same 11 pages.
2. **Prominence of the single-shot $\le 2\text{ px}$ geometric drop:** Strict $\le 2\text{ px}$ box pass rate declines by **$-13.82\text{ pp}$** ($92.43\% \rightarrow 78.61\%$, MixedLM $p = 0.0023$, page-clustered CI $[-20.88, -4.66]\text{ pp}$) in single-shot mode without repair—making **iterative `compare.mjs` verification** an indispensable companion to the structured brief for fast models.

### 5.4 Per-Model Performance (Pooled Across All Completed Pairs)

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

## 6. Discussion: Speed vs. Geometric Precision and Next-Phase 4-Condition Protocol

Across Study 1 ($N = 100$) and Study 2 ($n = 34$ pairs / 68 runs), structured Markdown templates behave as **lossy-yet-verifiable intermediate representations** that compress input context by 78%–99% while maintaining comparable visual pixel similarity. Crucially, however, Study 2 reveals a **speed vs. geometric precision trade-off** governed by model capacity:
- **Fast models (`gemini-helium-medium` at 76.9 s, `claude-sonnet-5-5` at 40.0 s)** run **2.2×–4.9× faster** than high-end models while preserving high visual pixel similarity (80.2% and 91.6%), but lose strict single-shot $\le 2\text{ px}$ box precision (72.2% and 34.4%) when 51 CSS properties are abstracted into tokens.
- **High-end models (`claude-opus-5-5` at 173.4 s, `gemini-neon-medium` at 194.1 s)** maintain **86.4%–90.9%** strict $\le 2\text{ px}$ pass rates in single-shot generation—even on 32-component SaaS & Fortune 500 homepages (`claude-opus-5-5`: **93.2%** vs. 93.5% raw; `gemini-neon-medium`: **91.4%** vs. 97.9% raw).

**Practical model-selection rule:** Use a high-end model with `page.md` for one-shot strict geometric precision, or pair a fast model with `page.md` and `url-to-markdown`'s automated `compare.mjs` repair loop to recover remaining $>2\text{ px}$ deltas without ever re-ingesting 60K+ tokens of raw JSON.

---

## 7. Threats to Validity, Limitations, and Planned 4-Condition Expansion

1. **Missing screenshot-only and iterative-verification baselines:** Study 2 compared single-shot `page.md` against raw `measurements.json`. To directly test the 3-viewport screenshot motivation and quantify `compare.mjs` repair convergence, we have built and dry-run verified a **4-condition × 30-distinct-page benchmark harness** (`research/scripts/run_study2_4conditions.py`, manifest in `research/data/study2_30page_plan.json`: 15 SaaS + 15 Fortune 500 pages, 30/30 assets ready) spanning: (i) `screenshot_only` (3 PNGs), (ii) `raw_json`, (iii) `structured_markdown` (single-shot), and (iv) `structured_verified` (up to 2 `compare.mjs`-guided repair turns).
2. **Effective sample size and page clustering:** Study 2 covers 34 paired trials across 11 distinct webpages ($\text{ICC} = 0.936$ on pixel similarity). Executing the 30-page harness above will tighten page-clustered equivalence bounds and test latency under mixed-effects modeling.
3. **Provider rate limits:** Anthropic subscription rate limits stopped Cohort B after 6/8 `claude-opus-5-5` pairs (leaving 34 complete pairs / 68 runs pooled across all 4 models).
4. **Dynamic third-party assets on enterprise homepages:** Production SaaS and Fortune 500 sites contain hero photographs, web fonts, and animations omitted from offline prototypes, explaining why absolute `pixelmatch` similarity is lower on Cohort B (~62%–66%) than on self-contained pages (~92%–93%) for *both* conditions equally.

---

## 8. Reproducibility

All scripts (`research/scripts/`), templates (`research/templates/`), summary datasets (`research/data/`), and 300-DPI figures (`research/figures/`) are committed in this branch; third-party raw HTML, screenshots, and local CLI telemetry are gitignored and regenerated locally:

```sh
node skills/url-to-markdown/scripts/setup.mjs
node research/scripts/capture_corpus_100.mjs
uv run --no-project --with tiktoken --with scipy --with numpy research/scripts/run_study1_100.py
uv run --no-project --with numpy --with scipy --with pandas --with statsmodels research/scripts/audit_and_mixed_effects.py
uv run --no-project --with tiktoken research/scripts/run_study2_4conditions.py --dry-run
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

---

## Appendix A: Structured Templates and Exact Prompt Contracts

### A.1 `url-to-markdown` Webpage Template (`skills/url-to-markdown/assets/page.md`)

```markdown
# {{Page title}}

[Source]({{public URL}}) · {{inspection date}} · {{page state and viewport sizes}}

## Design tokens

<!-- Replace braces with observed values. Merge duplicates, omit unused rows, and name tokens by role. -->
|Group|Names and values|
|---|---|
|Color|{{ink, muted, surface, accent, divider, state colors, opacity}}|
|Type|{{family, size/line-height, weight, tracking, alignment}}|
|Size|{{container max-width, control heights, icon sizes, aspect ratios}}|
|Space|{{gutters, padding, margins, gaps}}|
|Border|{{width, style, color per edge and corner radii}}|
|Effects|{{shadows, gradients, overlays}}|
|Motion|{{property, duration, delay, easing, reduced motion}}|

## Content structure

{{Reading order, heading levels, purpose, exact reusable copy, local asset names, responsive crops and actions. Use the component names below.}}

## Copyright and sources

{{Source title or clean URL, observed copyright notice, author and required credits. Mark unknown rights explicitly. Separate prototype credit.}}

- Preserved — {{Text, images and branding kept, with the basis for reuse.}}
- Changed — {{Substitutions or omissions, reason for each and effect on fidelity, or none.}}

## Components

<!-- Write one short rule per component or group of identical components. Reuse tokens. Include responsive changes only where values differ. -->
|Component|Layout and size|Spacing|Border and surface|Type or media|Tablet / mobile changes|
|---|---|---|---|---|---|
|{{Name or group}}|{{grid/flex, alignment, constraints, position}}|{{margin, padding, gap}}|{{edges, radius, fill, shadow}}|{{type token or fit and crop}}|{{changed properties only}}|

## Responsive design

{{Verified breakpoints and layout rules. Mark deductions and unknowns.}}

{{Insert the generated component layout table and its legend here.}}

## Interactions

{{Component · trigger → state change · motion · focus and keyboard behavior · observed or inferred}}

## Verification

{{Measured differences by viewport, unverified behavior and intentional prototype changes.}}
```

### A.2 Study 2 Reconstruction Prompt Contract (Identical Across Conditions)

```text
You are an expert front-end engineer.
Reconstruct the target webpage as a single, self-contained, offline HTML5 document (`<!doctype html>`) with inline `<style>` and inline `<script>` (if needed).

Strict requirements:
1. ZERO external URLs, fonts, scripts, stylesheets, or network requests. Use system fonts and inline CSS only.
2. Every CSS selector in `components.json` below MUST match **exactly one** element in your HTML (no missing selectors, no duplicate matches, and no two component names matching the same DOM element).
3. Match the measured layout geometry (x, y, width, height within 2 CSS px), parent-child hierarchy, sibling order, visibility, font sizes (within 1 px), colors, borders, and responsive behavior across all three sampled viewports: 1440×900, 768×900, and 390×900 CSS px.
4. Output ONLY the complete standalone HTML document inside a single ```html ... ``` code block, with no extra commentary before or after.
```

- **Raw Baseline (`baseline_raw`):** Appends `components.json`, `text-outline.json`, and raw 3-viewport `measurements.json`.

- **Structured Template (`structured_template`):** Appends `components.json` and the compact `page.md` brief (containing deduplicated design tokens + `layout.md`).

### A.3 Study 3 Fine-Art Template (`research/templates/paintings_template.md`)

```markdown
# {{Painting title}}

## Metadata
|Field|Value|
|---|---|
|Painter|{{Artist full name}}|
|Created in|{{Year or date range, location}}|
|Orientation|{{Portrait / Landscape / Square; aspect ratio e.g. 2:3}}|
|Materials|{{Medium and support, e.g. Oil on poplar panel}}|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|{{Linear one-point / atmospheric / isometric / flat; vanishing point location}}|
|Eye-level (ellipses)|{{Horizon height % from bottom; curvature of circular rims, arches, vessels, halos}}|
|Box & table alignment|{{Dominant planes, tables, walls, frames, floors, and orthogonal convergence}}|
|Shared staging|{{Foreground / midground / background planes; figure grouping, gaze lines, lighting direction}}|

## Palette & brushwork
- **Palette:** {{4–6 dominant pigments / color values}}
- **Lighting & surface:** {{Key light direction, chiaroscuro/sfumato/impasto brushwork}}
```

### A.4 Study 3 Painting Recreation Prompt Contract

```text
You are an expert fine-art illustrator and SVG/CSS artist. Create a single self-contained offline HTML5 file (`<!doctype html>`) whose viewport (`{w}x{h}px`, zero body margin, overflow hidden) renders a rich, layered SVG + CSS painting faithfully mimicking the artwork described below. Use rich SVG gradients, shapes, paths, lighting, shadows, and composition matching the exact perspective, horizon, staging, and color palette. Output ONLY the raw HTML inside a single ```html ... ``` code block.
```

---

## Appendix B: Visual Comparison Plates

### B.1 Study 2 MIT Control Page Across All 4 Frontier Models

![Appendix Figure A1: Study 2 Milestone Visual Comparison](figures/figA1_study2_milestone_visual.png)

*Appendix Figure A1: Ground-truth 1440 px capture of `milestone-control` (left) vs. single-shot Raw Baseline (center) and Structured Template (right) across `claude-opus-5-5`, `claude-sonnet-5-5`, `gemini-neon-medium`, and `gemini-helium-medium`. Every model achieved higher visual pixel similarity under the structured brief at ~1/10th the token budget.*

### B.2 Study 3 Nano Banana Raster Case Study (*Mona Lisa*)

![Appendix Figure A2: Study 3 Nano Banana Mona Lisa Case Study](figures/figA2_study3_mona_lisa_nanobanana.png)

*Appendix Figure A2: Public-domain Louvre reference (left) vs. Nano Banana generation from unstructured Wikipedia prose (center, 800 brief tokens, SSIM 0.450) and `paintings_template.md` (right, 302 brief tokens, SSIM 0.490).*

### B.3 Study 3 Complete 10-Painting Visual Contact Sheet

![Appendix Figure A3: Study 3 Complete 10-Painting Grid](figures/figA3_study3_paintings_grid.png)

*Appendix Figure A3: Side-by-side comparison of all 10 world-famous paintings (Public-Domain Wikimedia Reference | Unstructured Prose HTML/SVG | `paintings_template.md` HTML/SVG).*

---

## Appendix C: Exploratory Cross-Domain Extension — Fine-Art Composition (`paintings_template.md`)

As an exploratory probe outside software engineering, we tested whether a structured Markdown template (`research/templates/paintings_template.md`, containing `Painter`, `Created in`, `Orientation`, `Materials`, `Perspective`, `Eye-level (ellipses)`, `Box & table alignment`, and `Shared staging`) transfers to recreating 10 world-famous public-domain paintings against Wikipedia prose (`claude-sonnet-5-5` HTML/SVG rendered in Playwright, plus a paired Nano Banana *Mona Lisa* raster case study before image-generation quota limits).

- **Summary ($n = 10$ paintings):** Prompt tokens dropped **$-48.8\%$** ($844.7 \rightarrow 432.8$, Wilcoxon $p = 0.00195$, $d_z = 4.90$) and wall-clock latency dropped $8.4\%$ ($31.8 \rightarrow 29.1\text{ s}$, $p = 0.160$). Compositional cosine similarity showed no statistically significant difference ($0.832$ vs. $0.848$, $p = 0.275$; note that nonsignificance does not establish formal equivalence). However, in SVG code generation, SSIM ($0.278$ vs. $0.306$, $p = 0.0039$) and RGB palette correlation ($0.346$ vs. $0.536$, $p = 0.0137$) declined significantly because the template recorded pigment *names* rather than exact hex color values—confirming that deterministic code renderers require exact numeric tokens (as in `url-to-markdown`), whereas the Nano Banana *Mona Lisa* raster pair improved SSIM ($0.490$ vs. $0.450$) at $-62.2\%$ fewer brief tokens.

![Exploratory Paintings Benchmark](figures/fig5_study3_paintings.png)

### C.0 Follow-Up Causal Ablation on `gemini-helium-medium`: Pigment Names vs. Exact Hex Color Tokens
To test our hypothesis that naming pigments ("warm ochre, umber") rather than supplying exact hex codes caused the SVG palette drop above, we extracted the 6 dominant hex colors (with area %) from each of the 10 Wikimedia reference paintings (`research/paintings/briefs_hex/*.md`, adding only ~70 tokens: 434 → 504 tokens, still **$-40.5\%$** smaller than unstructured prose) and ran a paired ablation on `gemini-helium-medium` ($n = 8$ complete `v1_names` vs. `v2_hex` pairs + all 10 `v2_hex` paintings; `research/data/study3_gemini_hex_stats.json`):

- **RGB Palette Correlation:** Jumped from **0.468 → 0.847** (**$+0.379$**, **8/8 wins**, Wilcoxon **$p = 0.00781$**, paired $t$ $p = 0.00149$, Cohen's **$d_z = 1.783$**; all-10 `v2_hex` mean **0.852**).
- **SSIM (Structure):** Improved from **0.257 → 0.290** (**$+0.033$**, **8/8 wins**, Wilcoxon **$p = 0.00781$**, paired $t$ $p = 0.0306$, **$d_z = 0.955$**; all-10 `v2_hex` mean **0.297**).
- **Compositional Cosine (32×32):** Preserved at **0.868 vs. 0.865** ($p = 0.641$).

This directly confirms the core design principle of `url-to-markdown`: **pairing compact structural grammar with exact quantitative tokens (hex colors, rounded px coordinates) is what unlocks high-fidelity code generation at a fraction of the token budget.**

![Appendix Figure A4: Gemini Helium Hex-Token Causal Ablation](figures/figA4_study3_gemini_hex_ablation.png)

### C.0b OpenAI 3-Model Painting Benchmark (`gpt-6.3-astra`, `gpt-6.2-sol`, `gpt-image-2.6-sunburst`)
We evaluated the hex-enriched template (`paintings_template_v2_hex.md`) directly against unstructured Wikipedia prose across three OpenAI models (`research/data/study3_openai_stats.json`): two frontier coding/reasoning models rendering HTML/SVG (`gpt-6.3-astra`, `gpt-6.2-sol`; $n = 10$ pairs each) and OpenAI's raster image generator (`gpt-image-2.6-sunburst`; $n = 9$ complete pairs, as one Wikipedia prose prompt returned HTTP 400 while all 10 structured templates succeeded):

| Model (Modality) | Pairs | Prompt Tok (Prose → Hex Tmpl) | Time (Prose → Hex Tmpl) | SSIM (Prose → Hex Tmpl) | Palette Corr. (Prose → Hex Tmpl) | Comp. Cosine (Prose → Hex Tmpl) |
|---|---:|---:|---:|---:|---:|---:|
| `gpt-6.3-astra` (HTML/SVG) | 10 | 847 → **504** ($-40.4\%$, $p=0.002$) | 109.5 → **105.6 s** | 0.250 → **0.277** (**$p=0.0039$**) | 0.568 → **0.758** (**$p=0.049$**) | 0.890 → 0.883 ($p=0.865$) |
| `gpt-6.2-sol` (HTML/SVG) | 10 | 847 → **504** ($-40.4\%$, $p=0.002$) | 85.7 → **74.7 s** (**$p=0.0059$**) | 0.283 → **0.297** ($p=0.275$) | 0.522 → **0.748** (**$p=0.037$**) | 0.894 → 0.878 ($p=0.625$) |
| `gpt-image-2.6-sunburst` (Raster) | 9 | 741 → **394** ($-46.9\%$, $p=0.004$) | 24.3 → 27.6 s ($p=0.012$) | 0.319 → 0.318 ($p=0.910$) | 0.628 → **0.652** ($p=0.496$) | 0.933 → **0.939** ($p=0.820$) |

Across **both** OpenAI coding models, adding exact hex color tokens turned the earlier v1 palette drop into **statistically significant improvements** (`gpt-6.3-astra`: **+0.190 palette correlation** $p=0.049$ and **+11.0% SSIM** $p=0.0039$; `gpt-6.2-sol`: **+0.227 palette correlation** $p=0.037$ and **$-12.9\%$ faster latency** $p=0.0059$), while `gpt-image-2.6-sunburst` matched or slightly exceeded prose across SSIM (0.318 vs. 0.319), palette correlation (0.652 vs. 0.628), and compositional cosine (0.939 vs. 0.933) at **$-46.9\%$ fewer prompt tokens**.

![Appendix Figure A5: OpenAI 3-Model Painting Benchmark](figures/figA5_study3_openai_paintings.png)

| Painting | Painter | Condition | Prompt Tok (`o200k`) | Time (s) | SSIM | Palette Corr. | Comp. Cosine (32×32) |
|---|---|---|---:|---:|---:|---:|---:|
| Mona Lisa | Leonardo da Vinci | Unstructured Prose | 903 | 40.2 | 0.361 | 0.362 | 0.878 |
| Mona Lisa | Leonardo da Vinci | `paintings_template.md` | 405 | 33.6 | 0.339 | 0.229 | 0.856 |
| The Starry Night | Vincent van Gogh | Unstructured Prose | 861 | 29.5 | 0.072 | 0.664 | 0.909 |
| The Starry Night | Vincent van Gogh | `paintings_template.md` | 415 | 28.4 | 0.071 | 0.668 | 0.908 |
| The Night Watch | Rembrandt van Rijn | Unstructured Prose | 935 | 32.6 | 0.355 | 0.853 | 0.740 |
| The Night Watch | Rembrandt van Rijn | `paintings_template.md` | 448 | 28.9 | 0.311 | 0.894 | 0.693 |
| The Last Supper | Leonardo da Vinci | Unstructured Prose | 865 | 36.4 | 0.251 | 0.905 | 0.901 |
| The Last Supper | Leonardo da Vinci | `paintings_template.md` | 445 | 27.8 | 0.235 | 0.430 | 0.903 |
| Girl with a Pearl Earring | Johannes Vermeer | Unstructured Prose | 882 | 36.6 | 0.482 | 0.859 | 0.828 |
| Girl with a Pearl Earring | Johannes Vermeer | `paintings_template.md` | 405 | 27.0 | 0.436 | 0.613 | 0.765 |
| The School of Athens | Raphael | Unstructured Prose | 847 | 22.1 | 0.141 | 0.378 | 0.955 |
| The School of Athens | Raphael | `paintings_template.md` | 454 | 29.5 | 0.119 | 0.204 | 0.942 |
| Las Meninas | Diego Velázquez | Unstructured Prose | 735 | 27.1 | 0.454 | 0.915 | 0.716 |
| Las Meninas | Diego Velázquez | `paintings_template.md` | 436 | 32.6 | 0.365 | 0.612 | 0.750 |
| The Milkmaid | Johannes Vermeer | Unstructured Prose | 800 | 36.0 | 0.441 | 0.163 | 0.802 |
| The Milkmaid | Johannes Vermeer | `paintings_template.md` | 434 | 34.5 | 0.432 | -0.276 | 0.855 |
| The Great Wave off Kanagawa | Katsushika Hokusai | Unstructured Prose | 703 | 30.3 | 0.285 | 0.024 | 0.920 |
| The Great Wave off Kanagawa | Katsushika Hokusai | `paintings_template.md` | 450 | 23.4 | 0.286 | 0.012 | 0.914 |
| Café Terrace at Night | Vincent van Gogh | Unstructured Prose | 916 | 27.3 | 0.214 | 0.237 | 0.826 |
| Café Terrace at Night | Vincent van Gogh | `paintings_template.md` | 436 | 25.6 | 0.183 | 0.076 | 0.731 |

### C.1 All 10 Filled `paintings_template.md` Briefs

<details>
<summary><strong>Mona Lisa</strong> (<code>research/paintings/briefs/mona-lisa.md</code>)</summary>

```markdown
# Mona Lisa

## Metadata
|Field|Value|
|---|---|
|Painter|Leonardo da Vinci|
|Created in|c. 1503–1519, Florence / France|
|Orientation|Portrait (2:3, 77 × 53 cm)|
|Materials|Oil on poplar panel|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Atmospheric aerial perspective; distant winding rivers and misty crags dissolve into blue-grey haze behind sitter|
|Eye-level (ellipses)|Horizon ~62% up canvas (slightly mismatched left/right bridge & mountain lines); subtle arched loggia parapet behind torso|
|Box & table alignment|Sitter seated in three-quarter turn beside wooden chair arm resting parallel to lower-right frame; stone balustrade edge horizontally aligns lower midground|
|Shared staging|Pyramidal half-length foreground figure centered with folded hands; dark veil and bodice anchor lower triangle; winding valley & stone bridge recede in background; soft frontal-left sfumato light|

## Palette & brushwork
- **Palette:** Warm ochre, umber, olive-brown, muted slate blue-green, ivory skin tones
- **Lighting & surface:** Soft diffused frontal-left sfumato; imperceptible tonal transitions, no harsh outlines
```

</details>

<details>
<summary><strong>The Starry Night</strong> (<code>research/paintings/briefs/starry-night.md</code>)</summary>

```markdown
# The Starry Night

## Metadata
|Field|Value|
|---|---|
|Painter|Vincent van Gogh|
|Created in|June 1889, Saint-Rémy-de-Provence, France|
|Orientation|Landscape (5:4, 73.7 × 92.1 cm)|
|Materials|Oil on canvas (heavy impasto)|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Elevated hillside vantage overlooking village; expressive curvilinear sky vortex rather than strict linear perspective|
|Eye-level (ellipses)|Horizon ~32% from bottom along rolling Alpilles ridge; glowing circular halos/ellipses around 11 stars and crescent moon|
|Box & table alignment|Small rectilinear village cottages cluster along lower third; vertical church steeple bisects horizon and anchors horizontal roof planes|
|Shared staging|Dark flame-like cypress tree anchors left foreground vertically; quiet village and rolling hills occupy lower midground; vast swirling cobalt night sky and luminous yellow crescent moon dominate upper two-thirds|

## Palette & brushwork
- **Palette:** Ultramarine, cobalt blue, cadmium yellow, ochre, deep cypress green-black, warm white
- **Lighting & surface:** Radiant nocturnal glow from moon, Venus, and swirling celestial bands; thick rhythmic directional impasto strokes
```

</details>

<details>
<summary><strong>The Night Watch</strong> (<code>research/paintings/briefs/night-watch.md</code>)</summary>

```markdown
# The Night Watch

## Metadata
|Field|Value|
|---|---|
|Painter|Rembrandt van Rijn|
|Created in|1642, Amsterdam, Dutch Republic|
|Orientation|Landscape (6:5, 363 × 437 cm)|
|Materials|Oil on canvas|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Dynamic baroque depth with diagonal foreshortening (captain's outstretched hand and lieutenant's partisan); dark stone archway recedes behind|
|Eye-level (ellipses)|Eye-level ~48% from bottom at center figures' chests/waists; circular drum head (right) and hat brims show tilted elliptical foreshortening|
|Box & table alignment|Stone bridge parapet and monumental arched gateway frame background orthogonal planes; diagonal pikes and halberds establish converging rhythmic vectors|
|Shared staging|Captain Frans Banninck Cocq (black & red sash) and Lieutenant Willem van Ruytenburch (golden yellow) stride forward center-foreground; illuminated young girl in gold stands midground-left; militia pikemen, drummer, and standard-bearer form layered semicircle behind|

## Palette & brushwork
- **Palette:** Deep umber, jet black, luminous ochre-gold, vermilion sash, warm ivory, muted olive
- **Lighting & surface:** Theatrical upper-left chiaroscuro spotlight illuminating the captain's hand, lieutenant, and girl in gold against dark architectural shadows
```

</details>

<details>
<summary><strong>The Last Supper</strong> (<code>research/paintings/briefs/last-supper.md</code>)</summary>

```markdown
# The Last Supper

## Metadata
|Field|Value|
|---|---|
|Painter|Leonardo da Vinci|
|Created in|c. 1495–1498, Santa Maria delle Grazie, Milan|
|Orientation|Wide landscape (2:1, 460 × 880 cm)|
|Materials|Tempera and oil on gesso/pitch/mastic over stone wall|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Strict linear one-point perspective; all ceiling coffers and wall tapestry orthogonals converge at Christ's right temple (exact center)|
|Eye-level (ellipses)|Horizon ~58% from bottom aligned with Christ's eyes; pewter plates, bread bowls, and glass tumblers on table show shallow horizontal ellipses|
|Box & table alignment|Long rectangular white-draped banquet table spans full foreground parallel to picture plane; recessed box-like refectory room with coffered ceiling and three back windows|
|Shared staging|Christ forms calm central equilateral triangle framed by bright central window; twelve apostles arranged in four expressive triads (two left, two right) behind the single long table; light enters from upper left and rear windows|

## Palette & brushwork
- **Palette:** Muted terracotta, faded lapis blue, ochre, chalky plaster white, warm umber, pale sky blue
- **Lighting & surface:** Natural left-hand illumination plus backlit central landscape window creating a natural halo around Christ
```

</details>

<details>
<summary><strong>Girl with a Pearl Earring</strong> (<code>research/paintings/briefs/girl-pearl-earring.md</code>)</summary>

```markdown
# Girl with a Pearl Earring

## Metadata
|Field|Value|
|---|---|
|Painter|Johannes Vermeer|
|Created in|c. 1665, Delft, Dutch Republic|
|Orientation|Portrait (4:5, 44.5 × 39 cm)|
|Materials|Oil on canvas|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Close-up tronie portrait with no architectural depth; pure dark void isolates three-quarter turning head|
|Eye-level (ellipses)|Eye-level ~58% from bottom directly meeting sitter's gaze; spherical pearl earring and wrapped turban folds form crisp curved highlights|
|Box & table alignment|No furniture or room planes; diagonal shoulder line and crisp white collar edge provide geometric counterbalance to dark rectangular ground|
|Shared staging|Single half-bust young woman turned left looking over left shoulder toward viewer; ultramarine and ochre headscarf drapes down right; luminous teardrop pearl anchors focal center|

## Palette & brushwork
- **Palette:** Deep dark background black-green, ultramarine blue, warm ochre-gold, ivory collar, soft rose skin
- **Lighting & surface:** Soft raking upper-left window light modeling cheek, nose, parted lips, and specular highlight on pearl
```

</details>

<details>
<summary><strong>The School of Athens</strong> (<code>research/paintings/briefs/school-of-athens.md</code>)</summary>

```markdown
# The School of Athens

## Metadata
|Field|Value|
|---|---|
|Painter|Raphael|
|Created in|1509–1511, Apostolic Palace, Vatican City|
|Orientation|Wide lunette landscape (3:2, 500 × 770 cm)|
|Materials|Fresco on wet plaster|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Monumental linear one-point perspective through successive coffered barrel vaults converging between Plato and Aristotle at center|
|Eye-level (ellipses)|Horizon ~46% from bottom between central philosophers' shoulders; grand semicircular arches, celestial/terrestrial globes (right), and vault medallions show strict elliptical foreshortening|
|Box & table alignment|Geometric marble floor grid, broad stepped podium spanning midground, and cubic marble block (center-left foreground) align squarely with architectural orthogonals|
|Shared staging|Plato (red/purple, pointing up) and Aristotle (blue/ochre, hand horizontal) anchor center beneath open sky arch; philosophers cluster symmetrically on upper steps and lower foreground left (Pythagoras, Heraclitus) and right (Euclid, Ptolemy, Zoroaster)|

## Palette & brushwork
- **Palette:** Warm travertine ochre, fresco terracotta, ultramarine, sage green, ivory marble, cerulean sky
- **Lighting & surface:** Even, luminous classical daylight entering from upper right and rear open arches
```

</details>

<details>
<summary><strong>Las Meninas</strong> (<code>research/paintings/briefs/las-meninas.md</code>)</summary>

```markdown
# Las Meninas

## Metadata
|Field|Value|
|---|---|
|Painter|Diego Velázquez|
|Created in|1656, Royal Alcázar, Madrid|
|Orientation|Portrait (7:8, 318 × 276 cm)|
|Materials|Oil on canvas|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Deep one-point interior perspective converging near the open sunlit rear doorway on the right; layered planes create trompe-l'oeil spatial recession|
|Eye-level (ellipses)|Eye-level ~42% from bottom aligned with Infanta Margarita and rear doorway silhouette; silver salver and wide guardainfante skirt hoops show shallow ellipses|
|Box & table alignment|Tall rectilinear studio walls, dark framed paintings, rear rectangular mirror reflecting King & Queen, and towering reverse-facing canvas stretcher (left) lock into crisp box orthogonals|
|Shared staging|Infanta Margarita in luminous ivory dress stands center-foreground flanked by kneeling maids of honor, dwarf, and resting mastiff (right); Velázquez stands left-midground holding brush behind giant easel; courtier stands in bright back doorway|

## Palette & brushwork
- **Palette:** Warm umber, charcoal grey, luminous pearl white, muted crimson, olive-black, gold accents
- **Lighting & surface:** Bright natural window light from foreground right illuminating the Infanta, balanced by sunlit rear doorway
```

</details>

<details>
<summary><strong>The Milkmaid</strong> (<code>research/paintings/briefs/the-milkmaid.md</code>)</summary>

```markdown
# The Milkmaid

## Metadata
|Field|Value|
|---|---|
|Painter|Johannes Vermeer|
|Created in|c. 1658, Delft, Dutch Republic|
|Orientation|Portrait (9:10, 45.5 × 41 cm)|
|Materials|Oil on canvas|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Intimate low-vantage interior corner perspective; leaded side window recedes diagonally left-to-center|
|Eye-level (ellipses)|Low horizon ~42% from bottom giving the figure monumental stature; circular earthenware pitcher rim, wide bowl, and woven bread basket show clear horizontal ellipses|
|Box & table alignment|Square cloth-draped table anchors lower-left foreground; whitewashed plaster corner wall, leaded glass casement panes, and wooden foot-warmer box on floor establish crisp rectilinear planes|
|Shared staging|Single robust maid stands center-right pouring thin stream of milk into earthenware bowl on left table; rustic bread loaves and blue pitcher occupy foreground tabletop; bare plaster wall with hanging brass basket frames calm background|

## Palette & brushwork
- **Palette:** Lead-tin yellow bodice, ultramarine apron, terracotta earthenware, warm chalky white plaster, ochre bread
- **Lighting & surface:** Crisp directional daylight streaming from upper-left leaded window with pointillé specular highlights on bread and pottery
```

</details>

<details>
<summary><strong>The Great Wave off Kanagawa</strong> (<code>research/paintings/briefs/great-wave.md</code>)</summary>

```markdown
# The Great Wave off Kanagawa

## Metadata
|Field|Value|
|---|---|
|Painter|Katsushika Hokusai|
|Created in|c. 1831, Edo (Tokyo), Japan|
|Orientation|Landscape (3:2, 25.7 × 37.9 cm)|
|Materials|Polychrome woodblock print (ukiyo-e), Prussian blue & organic inks on washi paper|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Layered spatial depth combining European low-horizon foreshortening with flattened woodblock graphic contours|
|Eye-level (ellipses)|Low sea-level horizon ~28% from bottom; sweeping circular C-curve arc of the cresting rogue wave frames distant Mount Fuji|
|Box & table alignment|No architectural boxes; three sleek curved wooden oshiokuri-bune fishing boats slice diagonally through wave troughs, countering the giant curling crest|
|Shared staging|Colossal claw-frothed blue wave rises from left foreground arching right; three narrow boats with crouched rowers ride foreground and midground swells; snow-capped Mount Fuji sits small and calm in lower-center background under warm pale sky|

## Palette & brushwork
- **Palette:** Prussian blue, indigo, pale ivory foam, warm cream-ochre sky, muted slate grey
- **Lighting & surface:** Flat, high-contrast woodblock graphic tonal blocks with crisp dark keyblock outlines and subtle bokashi sky gradation
```

</details>

<details>
<summary><strong>Café Terrace at Night</strong> (<code>research/paintings/briefs/cafe-terrace-at-night.md</code>)</summary>

```markdown
# Café Terrace at Night

## Metadata
|Field|Value|
|---|---|
|Painter|Vincent van Gogh|
|Created in|September 1888, Arles, France|
|Orientation|Portrait (4:5, 80.7 × 65.3 cm)|
|Materials|Oil on canvas|

## Compositional geometry
|Axis|Observed structure|
|---|---|
|Perspective|Strong one-point receding cobblestone street perspective converging left-of-center down a narrow nocturnal lane|
|Eye-level (ellipses)|Eye-level ~36% from bottom along seated patrons' shoulders; round bistro tabletops and starry halos display tilted ellipses|
|Box & table alignment|Illuminated café awning, tall shuttered facade windows (left), dark opposite building walls (right), and cobblestone paving lines converge sharply toward center-background vanishing point|
|Shared staging|Warm golden-yellow lantern-lit café terrace with round tables, seated diners, and white-aproned waiter fills left midground; cobblestone street with strolling figures and distant carriage recedes center; deep indigo starry sky fills upper-right wedge|

## Palette & brushwork
- **Palette:** Cadmium yellow, warm orange, cobalt & Prussian blue, emerald accents, warm violet-grey cobblestones
- **Lighting & surface:** Warm gas-lantern glow radiating outward from café awning contrasting sharply against cool deep-blue starlit night sky
```

</details>

---

## Appendix D: Complete Study 2 68-Run Experimental Matrix

| Model | Page | Condition | Time (s) | Payload Tok (`o200k`) | Valid HTML | $\le 2\text{ px}$ Pass | Mean Pixel Sim. |
|---|---|---|---:|---:|:---:|---:|---:|
| `claude-opus-5-5` | `example-com` | Raw Baseline | 29.4 | 12,256 | Yes | 18/18 (100.0%) | 98.77% |
| `claude-opus-5-5` | `example-com` | Structured | 26.4 | 1,921 | Yes | 18/18 (100.0%) | 95.17% |
| `claude-opus-5-5` | `milestone-control` | Raw Baseline | 44.6 | 33,453 | Yes | 48/54 (88.89%) | 81.4% |
| `claude-opus-5-5` | `milestone-control` | Structured | 46.1 | 3,324 | Yes | 36/54 (66.67%) | 86.62% |
| `claude-opus-5-5` | `python-docs` | Raw Baseline | 137.1 | 56,440 | Yes | 81/81 (100.0%) | 94.93% |
| `claude-opus-5-5` | `python-docs` | Structured | 129.1 | 6,718 | Yes | 53/81 (65.43%) | 93.99% |
| `claude-sonnet-5-5` | `example-com` | Raw Baseline | 12.3 | 11,783 | Yes | 14/18 (77.78%) | 98.58% |
| `claude-sonnet-5-5` | `example-com` | Structured | 13.8 | 1,520 | Yes | 0/18 (0.0%) | 94.63% |
| `claude-sonnet-5-5` | `milestone-control` | Raw Baseline | 35.1 | 33,348 | Yes | 50/54 (92.59%) | 81.42% |
| `claude-sonnet-5-5` | `milestone-control` | Structured | 35.9 | 2,850 | Yes | 35/54 (64.81%) | 86.22% |
| `claude-sonnet-5-5` | `python-docs` | Raw Baseline | 82.6 | 54,374 | Yes | 63/81 (77.78%) | 95.98% |
| `claude-sonnet-5-5` | `python-docs` | Structured | 70.2 | 5,538 | Yes | 31/81 (38.27%) | 93.79% |
| `gemini-neon` | `example-com` | Raw Baseline | 74.0 | 12,033 | Yes | 18/18 (100.0%) | 99.22% |
| `gemini-neon` | `example-com` | Structured | 84.0 | 2,057 | Yes | 18/18 (100.0%) | 94.85% |
| `gemini-neon` | `milestone-control` | Raw Baseline | 108.0 | 33,933 | Yes | 47/54 (87.04%) | 85.78% |
| `gemini-neon` | `milestone-control` | Structured | 102.0 | 3,341 | Yes | 42/54 (77.78%) | 91.47% |
| `gemini-neon` | `python-docs` | Raw Baseline | 195.0 | 60,609 | Yes | 65/81 (80.25%) | 94.46% |
| `gemini-neon` | `python-docs` | Structured | 192.0 | 11,841 | Yes | 74/81 (91.36%) | 94.72% |
| `gemini-helium` | `example-com` | Raw Baseline | 23.0 | 11,850 | Yes | 18/18 (100.0%) | 99.2% |
| `gemini-helium` | `example-com` | Structured | 29.0 | 1,622 | Yes | 11/18 (61.11%) | 95.08% |
| `gemini-helium` | `milestone-control` | Raw Baseline | 34.0 | 33,691 | Yes | 43/54 (79.63%) | 81.42% |
| `gemini-helium` | `milestone-control` | Structured | 33.0 | 3,530 | Yes | 22/54 (40.74%) | 92.3% |
| `gemini-helium` | `python-docs` | Raw Baseline | 70.0 | 62,235 | Yes | 77/81 (95.06%) | 93.25% |
| `gemini-helium` | `python-docs` | Structured | 48.0 | 11,236 | Yes | 47/81 (58.02%) | 93.85% |
| `claude-opus-5-5` | `circleci` | Raw Baseline | 190.2 | 70,260 | Yes | 79/96 (82.29%) | 68.33% |
| `claude-opus-5-5` | `slack` | Structured | 198.3 | 10,710 | Yes | 92/96 (95.83%) | 59.98% |
| `claude-opus-5-5` | `slack` | Raw Baseline | 234.4 | 70,782 | Yes | 94/96 (97.92%) | 56.73% |
| `claude-opus-5-5` | `circleci` | Structured | 250.5 | 11,531 | Yes | 88/96 (91.67%) | 47.3% |
| `claude-opus-5-5` | `monday` | Raw Baseline | 289.8 | 66,361 | No | — | — |
| `claude-opus-5-5` | `framer` | Raw Baseline | 250.2 | 67,877 | Yes | 96/96 (100.0%) | 75.95% |
| `claude-opus-5-5` | `monday` | Structured | 304.2 | 14,102 | Yes | 60/96 (62.5%) | 88.71% |
| `claude-opus-5-5` | `framer` | Structured | 298.6 | 9,585 | Yes | 88/96 (91.67%) | 77.6% |
| `claude-opus-5-5` | `lockheed` | Structured | 143.4 | 8,168 | No | — | — |
| `claude-opus-5-5` | `broadcom` | Raw Baseline | 210.1 | 63,659 | Yes | 90/96 (93.75%) | 77.52% |
| `claude-opus-5-5` | `broadcom` | Structured | 164.2 | 8,682 | Yes | 90/96 (93.75%) | 81.7% |
| `claude-opus-5-5` | `lockheed` | Raw Baseline | 315.1 | 65,615 | No | — | — |
| `gemini-helium` | `slack` | Raw Baseline | 102.0 | 80,255 | Yes | 88/96 (91.67%) | 80.66% |
| `gemini-helium` | `slack` | Structured | 113.0 | 26,441 | Yes | 92/96 (95.83%) | 81.12% |
| `gemini-helium` | `circleci` | Raw Baseline | 99.0 | 81,347 | No | — | — |
| `gemini-helium` | `circleci` | Structured | 87.0 | 20,979 | Yes | 82/96 (85.42%) | 43.53% |
| `gemini-helium` | `monday` | Raw Baseline | 142.0 | 83,226 | Yes | 93/96 (96.88%) | 86.3% |
| `gemini-helium` | `monday` | Structured | 84.0 | 19,791 | Yes | 84/96 (87.5%) | 88.94% |
| `gemini-helium` | `framer` | Raw Baseline | 117.0 | 77,576 | Yes | 49/96 (51.04%) | 79.44% |
| `gemini-helium` | `framer` | Structured | 115.0 | 23,401 | No | — | — |
| `gemini-helium` | `lockheed` | Raw Baseline | 93.0 | 74,299 | No | — | — |
| `gemini-helium` | `lockheed` | Structured | 81.0 | 17,170 | No | — | — |
| `gemini-helium` | `broadcom` | Raw Baseline | 102.0 | 73,565 | Yes | 92/96 (95.83%) | 78.53% |
| `gemini-helium` | `broadcom` | Structured | 73.0 | 15,744 | Yes | 86/96 (89.58%) | 81.12% |
| `gemini-helium` | `microsoft` | Raw Baseline | 99.0 | 74,571 | Yes | 70/96 (72.92%) | 40.92% |
| `gemini-helium` | `microsoft` | Structured | 85.0 | 20,694 | Yes | 70/96 (72.92%) | 28.67% |
| `gemini-helium` | `uber` | Raw Baseline | 172.0 | 77,518 | No | — | — |
| `gemini-helium` | `uber` | Structured | 98.0 | 22,605 | No | — | — |
| `gemini-neon` | `slack` | Raw Baseline | 199.0 | 80,136 | Yes | 96/96 (100.0%) | 80.51% |
| `gemini-neon` | `slack` | Structured | 210.0 | 21,319 | Yes | 92/96 (95.83%) | 80.44% |
| `gemini-neon` | `circleci` | Raw Baseline | 244.0 | 81,898 | Yes | 96/96 (100.0%) | 68.07% |
| `gemini-neon` | `circleci` | Structured | 216.0 | 24,168 | Yes | 84/96 (87.5%) | 43.52% |
| `gemini-neon` | `monday` | Raw Baseline | 244.0 | 73,837 | No | — | — |
| `gemini-neon` | `monday` | Structured | 237.0 | 23,960 | No | — | — |
| `gemini-neon` | `framer` | Raw Baseline | 263.0 | 79,656 | Yes | 96/96 (100.0%) | 80.99% |
| `gemini-neon` | `framer` | Structured | 219.0 | 19,812 | Yes | 96/96 (100.0%) | 72.47% |
| `gemini-neon` | `lockheed` | Raw Baseline | 249.0 | 69,363 | Yes | 90/96 (93.75%) | 26.13% |
| `gemini-neon` | `lockheed` | Structured | 217.0 | 17,534 | Yes | 74/96 (77.08%) | 29.42% |
| `gemini-neon` | `broadcom` | Raw Baseline | 212.0 | 71,950 | Yes | 96/96 (100.0%) | 79.42% |
| `gemini-neon` | `broadcom` | Structured | 205.0 | 18,919 | Yes | 92/96 (95.83%) | 80.77% |
| `gemini-neon` | `microsoft` | Raw Baseline | 246.0 | 72,888 | Yes | 88/96 (91.67%) | 48.73% |
| `gemini-neon` | `microsoft` | Structured | 230.0 | 20,809 | Yes | 80/96 (83.33%) | 39.18% |
| `gemini-neon` | `uber` | Raw Baseline | 223.0 | 73,259 | Yes | 96/96 (100.0%) | 43.8% |
| `gemini-neon` | `uber` | Structured | 223.0 | 19,621 | Yes | 96/96 (100.0%) | 42.62% |
