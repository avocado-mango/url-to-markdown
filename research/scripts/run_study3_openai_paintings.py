"""
Study 3 OpenAI Painting Benchmark:
- Part A (HTML/SVG with exact hex tokens): gpt-6.3-astra & gpt-6.2-sol
  (10 paintings x 2 conditions [baseline_prose vs template_v2_hex] x 2 models = 40 runs)
- Part B (Direct Raster Image Generation): gpt-image-2.6-sunburst
  (10 paintings x 2 conditions [baseline_prose vs template_v2_hex] = 20 raster runs)

Reads OPENAI_API_KEY from .env (never logs or prints the key).
Run with:
  uv run --no-project --with pillow --with numpy --with scipy --with scikit-image --with matplotlib --with tiktoken research/scripts/run_study3_openai_paintings.py
"""
from __future__ import annotations

import base64
import json
import re
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import stats
from skimage.metrics import structural_similarity as ssim
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
PDIR = ROOT / "research" / "paintings"
PROMPT_DIR = PDIR / "prompts_hex"
OUT_DIR = PDIR / "generated_openai"
OUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR = ROOT / "research" / "data"
FIG_DIR = ROOT / "research" / "figures"
RENDER_HELPER = ROOT / "research" / "scripts" / "render_painting_html.mjs"

ENC = tiktoken.get_encoding("o200k_base")
LOCK = threading.Lock()


def load_key() -> str:
    env_path = ROOT / ".env"
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENAI_API_KEY="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise RuntimeError("OPENAI_API_KEY not found in .env")


def extract_html(text: str) -> str:
    m = re.search(r"```(?:html)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip() + "\n"
    idx = text.lower().find("<!doctype")
    if idx != -1:
        return text[idx:].strip() + "\n"
    idx = text.lower().find("<html")
    if idx != -1:
        return text[idx:].strip() + "\n"
    return text.strip() + "\n"


def extract_response_text(res: dict) -> str:
    if res.get("output_text"):
        return res["output_text"]
    parts = []
    for item in res.get("output") or []:
        for c in item.get("content") or []:
            if c.get("text"):
                parts.append(c["text"])
    return "\n".join(parts)


def score_pair(ref_path: Path, gen_path: Path) -> dict:
    ref = Image.open(ref_path).convert("RGB")
    gen = Image.open(gen_path).convert("RGB")
    w, h = 512, max(128, int(round(512 * ref.height / ref.width)))
    ref_r = np.asarray(ref.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    gen_r = np.asarray(gen.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

    ssim_val = float(ssim(ref_r, gen_r, channel_axis=2, data_range=1.0))
    corrs = []
    for ch in range(3):
        h1, _ = np.histogram(ref_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        h2, _ = np.histogram(gen_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        c = np.corrcoef(h1, h2)[0, 1]
        corrs.append(0.0 if np.isnan(c) else float(c))
    palette_corr = float(np.mean(corrs))

    g1 = np.asarray(ref.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    g2 = np.asarray(gen.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    denom = float(np.linalg.norm(g1) * np.linalg.norm(g2))
    comp_cos = float(np.dot(g1, g2) / denom) if denom > 0 else 0.0
    return {
        "ssim": round(ssim_val, 4),
        "palette_corr": round(palette_corr, 4),
        "compositional_cosine": round(comp_cos, 4),
    }


def call_responses(key: str, model: str, prompt: str) -> tuple[dict, float]:
    hdr = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    concise_prompt = prompt + "\nKeep the SVG clean and compact (under 140 SVG elements, under 4000 tokens)."
    body = json.dumps({
        "model": model,
        "input": concise_prompt,
        "max_output_tokens": 5500,
        "reasoning": {"effort": "low"},
    }).encode("utf-8")
    t0 = time.perf_counter()
    req = urllib.request.Request("https://api.openai.com/v1/responses", data=body, headers=hdr)
    res = json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8"))
    return res, time.perf_counter() - t0


def call_image_gen(key: str, model: str, prompt: str, size: str) -> tuple[bytes, dict, float]:
    hdr = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    body = json.dumps({"model": model, "prompt": prompt, "size": size, "quality": "low"}).encode("utf-8")
    t0 = time.perf_counter()
    req = urllib.request.Request("https://api.openai.com/v1/images/generations", data=body, headers=hdr)
    res = json.loads(urllib.request.urlopen(req, timeout=120).read().decode("utf-8"))
    elapsed = time.perf_counter() - t0
    item = res["data"][0]
    if item.get("b64_json"):
        img_bytes = base64.b64decode(item["b64_json"])
    else:
        img_bytes = urllib.request.urlopen(item["url"], timeout=60).read()
    return img_bytes, res.get("usage") or {}, elapsed


def paired_stats(a: np.ndarray, b: np.ndarray) -> dict:
    diff = b - a
    t_s, t_p = stats.ttest_rel(a, b)
    try:
        w_s, w_p = stats.wilcoxon(a, b, alternative="two-sided")
    except ValueError:
        w_s, w_p = 0.0, 1.0
    sd = float(diff.std(ddof=1)) if len(diff) > 1 else 0.0
    dz = float(diff.mean() / sd) if sd > 0 else 0.0
    return {
        "n_pairs": int(len(a)),
        "baseline_mean": round(float(a.mean()), 4),
        "structured_mean": round(float(b.mean()), 4),
        "delta": round(float(diff.mean()), 4),
        "paired_t_p": float(f"{t_p:.6g}"),
        "wilcoxon_p": float(f"{w_p:.6g}"),
        "cohens_dz": round(dz, 3),
    }


def main():
    key = load_key()
    meta = json.loads((PDIR / "hex_experiment_manifest.json").read_text(encoding="utf-8"))
    out_file = DATA_DIR / "study3_openai_results.json"
    results = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else []
    done = {(r["model"], r["id"], r["condition"]) for r in results}

    # Part A: gpt-6.3-astra & gpt-6.2-sol (HTML/SVG)
    svg_jobs = []
    for model in ["gpt-6.3-astra", "gpt-6.2-sol"]:
        for item in meta:
            for cond in ["baseline_prose", "template_v2_hex"]:
                if (model, item["id"], cond) not in done:
                    svg_jobs.append((model, item, cond))

    print(f"=== Part A: {len(svg_jobs)} OpenAI HTML/SVG runs (gpt-6.3-astra & gpt-6.2-sol) ===", flush=True)

    def run_svg(job):
        model, item, cond = job
        slug, w, h = item["id"], item["width"], item["height"]
        prompt = (PROMPT_DIR / f"{slug}_{cond}.txt").read_text(encoding="utf-8")
        res, wall_s = call_responses(key, model, prompt)
        html = extract_html(extract_response_text(res))

        rdir = OUT_DIR / model / slug / cond
        rdir.mkdir(parents=True, exist_ok=True)
        html_path = rdir / "index.html"
        png_path = rdir / "render.png"
        html_path.write_text(html, encoding="utf-8")

        subprocess.run(["node", str(RENDER_HELPER), str(html_path), str(png_path), str(w), str(h)], check=True, timeout=45)
        sc = score_pair(PDIR / "references" / f"{slug}.jpg", png_path)
        usage = res.get("usage") or {}
        rec = {
            "model": model,
            "modality": "html_svg",
            "id": slug,
            "condition": cond,
            "wall_time_s": round(wall_s, 3),
            "prompt_tokens_o200k": len(ENC.encode(prompt)),
            "api_input_tokens": usage.get("input_tokens"),
            "api_output_tokens": usage.get("output_tokens"),
            "api_reasoning_tokens": (usage.get("output_tokens_details") or {}).get("reasoning_tokens"),
            **sc,
        }
        with LOCK:
            results.append(rec)
            out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(f"[SVG] {model:<14} {slug:<22} {cond:<16} {wall_s:>5.1f}s | in={rec['api_input_tokens']} | SSIM={sc['ssim']:.3f} | pal={sc['palette_corr']:.3f} | cos={sc['compositional_cosine']:.3f}", flush=True)
        return rec

    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(run_svg, j) for j in svg_jobs]
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception as e:
                print(f"[SVG ERR] {e}", flush=True)

    # Part B: gpt-image-2.6-sunburst (direct raster image generation!)
    img_model = "gpt-image-2.6-sunburst"
    img_jobs = []
    for item in meta:
        for cond in ["baseline_prose", "template_v2_hex"]:
            if (img_model, item["id"], cond) not in done:
                img_jobs.append((img_model, item, cond))

    print(f"\n=== Part B: {len(img_jobs)} OpenAI Raster runs ({img_model}) ===", flush=True)

    def run_img(job):
        model, item, cond = job
        slug, w, h = item["id"], item["width"], item["height"]
        # Pick closest supported size (1024x1536 portrait, 1536x1024 landscape, 1024x1024 near-square)
        ratio = w / h
        size = "1536x1024" if ratio > 1.15 else ("1024x1536" if ratio < 0.85 else "1024x1024")
        # Strip SVG wrapper header for raster image generation
        if cond == "baseline_prose":
            prompt = (PDIR / "prompts" / f"{slug}_baseline_prose.txt").read_text(encoding="utf-8")
        else:
            brief = (PDIR / "briefs_hex" / f"{slug}.md").read_text(encoding="utf-8")
            prompt = "Recreate/mimic this famous painting faithfully as a high-resolution fine-art painting strictly following this structured template (including the exact hex color palette).\n\n" + brief

        img_bytes, usage, wall_s = call_image_gen(key, model, prompt, size)
        rdir = OUT_DIR / model / slug / cond
        rdir.mkdir(parents=True, exist_ok=True)
        png_path = rdir / "render.png"
        png_path.write_bytes(img_bytes)
        sc = score_pair(PDIR / "references" / f"{slug}.jpg", png_path)
        rec = {
            "model": model,
            "modality": "raster_image",
            "id": slug,
            "condition": cond,
            "size": size,
            "wall_time_s": round(wall_s, 3),
            "prompt_tokens_o200k": len(ENC.encode(prompt)),
            "api_input_tokens": usage.get("input_tokens"),
            "api_output_tokens": usage.get("output_tokens"),
            **sc,
        }
        with LOCK:
            results.append(rec)
            out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(f"[IMG] {model:<22} {slug:<22} {cond:<16} {wall_s:>5.1f}s | tok={rec['prompt_tokens_o200k']} | SSIM={sc['ssim']:.3f} | pal={sc['palette_corr']:.3f} | cos={sc['compositional_cosine']:.3f}", flush=True)
        return rec

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(run_img, j) for j in img_jobs]
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception as e:
                print(f"[IMG ERR] {e}", flush=True)

    # Summarize per model
    summary = {}
    for model in ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-image-2.6-sunburst"]:
        mrows = [r for r in results if r["model"] == model]
        by_k = {(r["id"], r["condition"]): r for r in mrows}
        ids = [m["id"] for m in meta if (m["id"], "baseline_prose") in by_k and (m["id"], "template_v2_hex") in by_k]
        if not ids:
            continue
        summary[model] = {
            "n_pairs": len(ids),
            "prompt_tokens_o200k": paired_stats(
                np.array([by_k[(i, "baseline_prose")]["prompt_tokens_o200k"] for i in ids], dtype=float),
                np.array([by_k[(i, "template_v2_hex")]["prompt_tokens_o200k"] for i in ids], dtype=float),
            ),
            "wall_time_s": paired_stats(
                np.array([by_k[(i, "baseline_prose")]["wall_time_s"] for i in ids], dtype=float),
                np.array([by_k[(i, "template_v2_hex")]["wall_time_s"] for i in ids], dtype=float),
            ),
            "ssim": paired_stats(
                np.array([by_k[(i, "baseline_prose")]["ssim"] for i in ids], dtype=float),
                np.array([by_k[(i, "template_v2_hex")]["ssim"] for i in ids], dtype=float),
            ),
            "palette_corr": paired_stats(
                np.array([by_k[(i, "baseline_prose")]["palette_corr"] for i in ids], dtype=float),
                np.array([by_k[(i, "template_v2_hex")]["palette_corr"] for i in ids], dtype=float),
            ),
            "compositional_cosine": paired_stats(
                np.array([by_k[(i, "baseline_prose")]["compositional_cosine"] for i in ids], dtype=float),
                np.array([by_k[(i, "template_v2_hex")]["compositional_cosine"] for i in ids], dtype=float),
            ),
        }

    (DATA_DIR / "study3_openai_stats.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Build 3-panel summary bar chart across all 3 OpenAI models
    models_ok = [m for m in ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-image-2.6-sunburst"] if m in summary]
    if models_ok:
        fig, axes = plt.subplots(1, len(models_ok), figsize=(4.3 * len(models_ok), 4.3), dpi=280)
        if len(models_ok) == 1:
            axes = [axes]
        metrics = ["ssim", "palette_corr", "compositional_cosine"]
        mlbls = ["SSIM", "Palette\nCorr.", "Comp.\nCosine"]
        x = np.arange(len(metrics))
        w_bar = 0.35
        for ax, m in zip(axes, models_ok):
            bv = [summary[m][k]["baseline_mean"] for k in metrics]
            sv = [summary[m][k]["structured_mean"] for k in metrics]
            ax.bar(x - w_bar / 2, bv, w_bar, label="Prose", color="#94a3b8")
            ax.bar(x + w_bar / 2, sv, w_bar, label="v2 Hex Template", color="#0f766e")
            ax.set_title(m, fontsize=10, fontweight="bold")
            ax.set_xticks(x)
            ax.set_xticklabels(mlbls, fontsize=8.5)
            ax.set_ylim(0, 1.1)
            ax.legend(fontsize=8)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.grid(axis="y", alpha=0.25)
            for i, (b, s) in enumerate(zip(bv, sv)):
                ax.text(i - w_bar / 2, b + 0.02, f"{b:.2f}", ha="center", fontsize=7.5)
                ax.text(i + w_bar / 2, s + 0.02, f"{s:.2f}", ha="center", fontsize=7.5, fontweight="bold")
        fig.suptitle("OpenAI Painting Benchmark (N=10): Unstructured Prose vs. paintings_template_v2_hex (-40% to -50% Tokens)", fontsize=11, fontweight="bold")
        fig.tight_layout()
        fig.savefig(FIG_DIR / "figA5_study3_openai_paintings.png")
        plt.close(fig)

    print("\n=== OpenAI Painting Benchmark Summary ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
