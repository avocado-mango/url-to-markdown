"""
Extract exact 6-color dominant hex palettes (with % coverage) from each of the
10 public-domain Wikimedia reference paintings and build paintings_template_v2_hex.md
briefs + paired prompts for the Gemini Helium causal ablation:
  1. baseline_prose     (unstructured Wikipedia prose)
  2. template_v1_names  (structured template with pigment names only)
  3. template_v2_hex    (structured template with exact hex color tokens)
"""
from __future__ import annotations

import json
from pathlib import Path
from PIL import Image
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
PDIR = ROOT / "research" / "paintings"
REF_DIR = PDIR / "references"
BRIEF_V1_DIR = PDIR / "briefs"
BRIEF_V2_DIR = PDIR / "briefs_hex"
PROMPT_V1_DIR = PDIR / "prompts"
PROMPT_V2_DIR = PDIR / "prompts_hex"
BRIEF_V2_DIR.mkdir(parents=True, exist_ok=True)
PROMPT_V2_DIR.mkdir(parents=True, exist_ok=True)

ENC = tiktoken.get_encoding("o200k_base")

PAINTINGS = [
    "mona-lisa", "starry-night", "night-watch", "last-supper", "girl-pearl-earring",
    "school-of-athens", "las-meninas", "the-milkmaid", "great-wave", "cafe-terrace-at-night",
]


def extract_hex_palette(img_path: Path, k: int = 6) -> tuple[list[tuple[str, float]], int, int]:
    im = Image.open(img_path).convert("RGB")
    w = 640
    h = max(240, int(round(640 * im.height / im.width)))
    small = im.resize((256, max(64, int(round(256 * im.height / im.width)))), Image.Resampling.LANCZOS)
    q = small.quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: k * 3]
    counts = sorted(q.getcolors(), reverse=True)
    total = sum(c for c, _ in counts)
    out = []
    for cnt, idx in counts[:k]:
        r, g, b = pal[idx * 3 : idx * 3 + 3]
        out.append((f"#{r:02x}{g:02x}{b:02x}", round(100.0 * cnt / total, 1)))
    return out, w, h


def main():
    meta = []
    for slug in PAINTINGS:
        ref = REF_DIR / f"{slug}.jpg"
        palette, w, h = extract_hex_palette(ref, k=6)
        hex_str = ", ".join(f"{hx} ({pct}%)" for hx, pct in palette)

        v1_brief = (BRIEF_V1_DIR / f"{slug}.md").read_text(encoding="utf-8")
        # Inject exact Color hex row into Metadata table & update Palette line
        v2_brief = v1_brief.replace(
            "|Materials|",
            f"|Color hex|{hex_str}|\n|Materials|",
        )
        (BRIEF_V2_DIR / f"{slug}.md").write_text(v2_brief, encoding="utf-8")

        header = (
            f"You are an expert fine-art illustrator and SVG/CSS artist. Create a single self-contained offline HTML5 file "
            f"(`<!doctype html>`) whose viewport (`{w}x{h}px`, zero body margin, overflow hidden) renders a rich, layered "
            f"SVG + CSS painting faithfully mimicking the artwork described below. Use rich SVG gradients, shapes, paths, "
            f"lighting, shadows, and composition matching the exact perspective, horizon, staging, and color palette. "
            f"Write ONLY the raw HTML starting with `<!doctype html>` (no markdown fences).\n\n"
        )

        p_prose = header + (PROMPT_V1_DIR / f"{slug}_baseline_prose.txt").read_text(encoding="utf-8")
        p_v1 = header + (PROMPT_V1_DIR / f"{slug}_structured_template.txt").read_text(encoding="utf-8")
        p_v2 = (
            header
            + "Recreate/mimic this famous painting faithfully as a high-resolution fine-art painting "
            + "strictly following this structured paintings_template.md specification (using the exact hex color palette).\n\n"
            + v2_brief
        )

        (PROMPT_V2_DIR / f"{slug}_baseline_prose.txt").write_text(p_prose, encoding="utf-8")
        (PROMPT_V2_DIR / f"{slug}_template_v1_names.txt").write_text(p_v1, encoding="utf-8")
        (PROMPT_V2_DIR / f"{slug}_template_v2_hex.txt").write_text(p_v2, encoding="utf-8")

        meta.append({
            "id": slug,
            "width": w,
            "height": h,
            "hex_palette": palette,
            "tokens_prose": len(ENC.encode(p_prose)),
            "tokens_v1_names": len(ENC.encode(p_v1)),
            "tokens_v2_hex": len(ENC.encode(p_v2)),
        })
        print(f"{slug:<22} {w}x{h} | prose={meta[-1]['tokens_prose']} | v1={meta[-1]['tokens_v1_names']} | v2_hex={meta[-1]['tokens_v2_hex']} | {hex_str}")

    (PDIR / "hex_experiment_manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
