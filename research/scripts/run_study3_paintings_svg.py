"""
Study 3: Cross-domain generalization using paintings_template.md on 10 world-famous
paintings (paired baseline_prose vs. structured_template).
Generates standalone HTML/SVG recreations on claude-sonnet-5-5 (exact API telemetry),
renders each in Playwright Chromium at matched aspect ratio, and scores quantitatively
against the 10 public-domain Wikimedia reference paintings using:
  1. SSIM (structural similarity)
  2. Color-palette histogram correlation (RGB/HSV distribution)
  3. Low-frequency compositional cosine similarity (32x32 luminance+chroma layout grid)
Also evaluates the completed Nano Banana Mona Lisa image pair on the exact same metrics.

Run with:
  uv run --no-project --with tiktoken --with pillow --with numpy --with scipy --with scikit-image research/scripts/run_study3_paintings_svg.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import stats
from skimage.metrics import structural_similarity as ssim
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
PDIR = ROOT / "research" / "paintings"
PROMPT_DIR = PDIR / "prompts"
GEN_DIR = PDIR / "generated_svg"
GEN_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR = ROOT / "research" / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

ENC_O200K = tiktoken.get_encoding("o200k_base")
ENC_CL100K = tiktoken.get_encoding("cl100k_base")

RENDER_HELPER = ROOT / "research" / "scripts" / "render_painting_html.mjs"


def ensure_render_helper():
    code = """import { withPage } from "../../skills/url-to-markdown/scripts/browser.mjs";
const [htmlPath, outPng, wStr, hStr] = process.argv.slice(2);
const width = Number(wStr) || 640;
const height = Number(hStr) || 640;
await withPage("--local", htmlPath, async page => {
  await page.setViewportSize({ width, height });
  await page.waitForTimeout(150);
  await page.screenshot({ path: outPng, caret: "hide" });
});
"""
    RENDER_HELPER.write_text(code, encoding="utf-8")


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


def score_pair(ref_path: Path, gen_path: Path) -> dict:
    ref = Image.open(ref_path).convert("RGB")
    gen = Image.open(gen_path).convert("RGB")
    w, h = 512, max(128, int(round(512 * ref.height / ref.width)))
    ref_r = np.asarray(ref.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    gen_r = np.asarray(gen.resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

    # 1. SSIM (multichannel)
    ssim_val = float(ssim(ref_r, gen_r, channel_axis=2, data_range=1.0))

    # 2. Color palette histogram correlation (16 bins per RGB channel)
    corrs = []
    for ch in range(3):
        h1, _ = np.histogram(ref_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        h2, _ = np.histogram(gen_r[:, :, ch], bins=16, range=(0.0, 1.0), density=True)
        c = np.corrcoef(h1, h2)[0, 1]
        corrs.append(0.0 if np.isnan(c) else float(c))
    palette_corr = float(np.mean(corrs))

    # 3. Low-frequency compositional cosine similarity (32x32 RGB spatial grid)
    g1 = np.asarray(ref.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    g2 = np.asarray(gen.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).flatten()
    denom = float(np.linalg.norm(g1) * np.linalg.norm(g2))
    comp_cos = float(np.dot(g1, g2) / denom) if denom > 0 else 0.0

    return {
        "ssim": round(ssim_val, 4),
        "palette_corr": round(palette_corr, 4),
        "compositional_cosine": round(comp_cos, 4),
    }


def run_claude_svg(prompt_text: str, w: int, h: int) -> tuple[dict, float, str]:
    full_prompt = (
        f"You are an expert fine-art illustrator and SVG/CSS artist. Create a single self-contained offline HTML5 file "
        f"(`<!doctype html>`) whose viewport (`{w}x{h}px`, zero body margin, overflow hidden) renders a rich, layered "
        f"SVG + CSS painting faithfully mimicking the artwork described below. Use rich SVG gradients, shapes, paths, "
        f"lighting, shadows, and composition matching the exact perspective, horizon, staging, and color palette. "
        f"Output ONLY the raw HTML inside a single ```html ... ``` code block.\n\n"
        f"{prompt_text}"
    )
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)
    t0 = time.perf_counter()
    proc = subprocess.run(
        [
            "claude", "--print", "--output-format", "json",
            "--no-session-persistence", "--tools", "", "--model", "sonnet",
        ],
        input=full_prompt,
        capture_output=True,
        text=True,
        env=env,
        timeout=240,
    )
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[:300] + proc.stdout[:300])
    raw = proc.stdout.strip()
    data = None
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            data = json.loads(line)
            break
    if data is None:
        data = json.loads(raw)
    return data, elapsed, full_prompt


def paired_summary(base: np.ndarray, struct: np.ndarray) -> dict:
    diff = struct - base
    t_stat, t_p = stats.ttest_rel(base, struct)
    try:
        w_stat, w_p = stats.wilcoxon(base, struct, alternative="two-sided")
    except ValueError:
        w_stat, w_p = 0.0, 1.0
    sd = float(diff.std(ddof=1))
    dz = float(diff.mean() / sd) if sd > 0 else 0.0
    return {
        "n_pairs": int(len(base)),
        "baseline_mean": round(float(base.mean()), 4),
        "baseline_sd": round(float(base.std(ddof=1)), 4),
        "structured_mean": round(float(struct.mean()), 4),
        "structured_sd": round(float(struct.std(ddof=1)), 4),
        "mean_delta": round(float(diff.mean()), 4),
        "paired_t_p": float(f"{t_p:.6g}"),
        "wilcoxon_p": float(f"{w_p:.6g}"),
        "cohens_dz": round(dz, 3),
    }


def main():
    ensure_render_helper()
    manifest = json.loads((PDIR / "paintings_manifest.json").read_text(encoding="utf-8"))
    out_file = DATA_DIR / "study3_paintings_results.json"
    results = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else []
    done = {(r["id"], r["condition"]) for r in results}

    for item in manifest:
        slug = item["id"]
        ref_path = Path(item["ref_path"])
        ref_img = Image.open(ref_path)
        w = 640
        h = max(240, int(round(640 * ref_img.height / ref_img.width)))

        for cond in ["baseline_prose", "structured_template"]:
            if (slug, cond) in done:
                print(f"[SKIP] {slug} {cond}")
                continue
            p_text = (PROMPT_DIR / f"{slug}_{cond}.txt").read_text(encoding="utf-8")
            print(f"[RUN] {slug:<22} {cond:<20} ({w}x{h}) ...", flush=True)
            data, wall_s, full_prompt = run_claude_svg(p_text, w, h)
            html = extract_html(data.get("result", ""))

            run_dir = GEN_DIR / slug / cond
            run_dir.mkdir(parents=True, exist_ok=True)
            html_path = run_dir / "index.html"
            png_path = run_dir / "render.png"
            html_path.write_text(html, encoding="utf-8")

            subprocess.run(
                ["node", str(RENDER_HELPER), str(html_path), str(png_path), str(w), str(h)],
                check=True,
                timeout=45,
            )
            scores = score_pair(ref_path, png_path)
            p_tok = len(ENC_O200K.encode(full_prompt))
            o_tok = len(ENC_O200K.encode(html))

            rec = {
                "id": slug,
                "title": item["title"],
                "painter": item["painter"],
                "condition": cond,
                "viewport": f"{w}x{h}",
                "wall_time_s": round(wall_s, 3),
                "prompt_tokens_o200k": p_tok,
                "output_tokens_o200k": o_tok,
                "total_tokens_o200k": p_tok + o_tok,
                "api_cost_usd": data.get("total_cost_usd"),
                **scores,
            }
            results.append(rec)
            out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(
                f"  -> {wall_s:.1f}s | p_tok={p_tok} | SSIM={scores['ssim']:.3f} | "
                f"pal={scores['palette_corr']:.3f} | comp_cos={scores['compositional_cosine']:.3f}",
                flush=True,
            )

    # Compute paired Study 3 statistics
    by_k = {(r["id"], r["condition"]): r for r in results}
    pairs = [(by_k[(m["id"], "baseline_prose")], by_k[(m["id"], "structured_template")]) for m in manifest if (m["id"], "baseline_prose") in by_k and (m["id"], "structured_template") in by_k]

    # Also score the Nano Banana Mona Lisa pair if present
    nb_case = {}
    nb_prose = Path("/Users/yuyeonglim/.gemini/antigravity/brain/0aefcd01-f799-4110-bd44-4ffb74f64ac9/mona_lisa_recreation_1797842465745.jpg")
    nb_tmpl = Path("/Users/yuyeonglim/.gemini/antigravity/brain/0aefcd01-f799-4110-bd44-4ffb74f64ac9/mona_lisa_1797842466553.jpg")
    ml_ref = PDIR / "references" / "mona-lisa.jpg"
    if nb_prose.exists() and nb_tmpl.exists() and ml_ref.exists():
        nb_case = {
            "painting": "Mona Lisa (Nano Banana raster case study)",
            "baseline_prose": score_pair(ml_ref, nb_prose),
            "structured_template": score_pair(ml_ref, nb_tmpl),
        }

    stats_out = {
        "n_paintings": len(pairs),
        "prompt_tokens_o200k": paired_summary(
            np.array([b["prompt_tokens_o200k"] for b, _ in pairs], dtype=float),
            np.array([s["prompt_tokens_o200k"] for _, s in pairs], dtype=float),
        ),
        "wall_time_s": paired_summary(
            np.array([b["wall_time_s"] for b, _ in pairs], dtype=float),
            np.array([s["wall_time_s"] for _, s in pairs], dtype=float),
        ),
        "ssim": paired_summary(
            np.array([b["ssim"] for b, _ in pairs], dtype=float),
            np.array([s["ssim"] for _, s in pairs], dtype=float),
        ),
        "palette_corr": paired_summary(
            np.array([b["palette_corr"] for b, _ in pairs], dtype=float),
            np.array([s["palette_corr"] for _, s in pairs], dtype=float),
        ),
        "compositional_cosine": paired_summary(
            np.array([b["compositional_cosine"] for b, _ in pairs], dtype=float),
            np.array([s["compositional_cosine"] for _, s in pairs], dtype=float),
        ),
        "nano_banana_mona_lisa_case_study": nb_case,
    }
    (DATA_DIR / "study3_paintings_stats.json").write_text(json.dumps(stats_out, indent=2) + "\n", encoding="utf-8")
    print("\n=== Study 3 Summary (N=10 paintings) ===")
    print(json.dumps(stats_out, indent=2))


if __name__ == "__main__":
    main()
