"""
Fetch real Wikipedia prose summaries (for Study 3 baseline_prose prompts)
and public-domain Wikimedia Commons reference images for 10 world-famous
paintings via the official MediaWiki REST / Action API.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "research" / "paintings"
REF_DIR = OUT_DIR / "references"
REF_DIR.mkdir(parents=True, exist_ok=True)

PAINTINGS = [
    ("mona-lisa", "Mona Lisa"),
    ("starry-night", "The Starry Night"),
    ("night-watch", "The Night Watch"),
    ("last-supper", "The Last Supper (Leonardo)"),
    ("girl-pearl-earring", "Girl with a Pearl Earring"),
    ("school-of-athens", "The School of Athens"),
    ("las-meninas", "Las Meninas"),
    ("the-milkmaid", "The Milkmaid (Vermeer)"),
    ("great-wave", "The Great Wave off Kanagawa"),
    ("cafe-terrace-at-night", "Café Terrace at Night"),
]

HEADERS = {"User-Agent": "url-to-markdown-research/0.1 (https://github.com/avocado-mango/url-to-markdown)"}


def api_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    records = []
    for slug, wiki_title in PAINTINGS:
        q = urllib.parse.quote(wiki_title)
        # Fetch plain-text extract (~3000 chars covering lead + composition) + thumbnail
        url = (
            "https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1"
            f"&titles={q}&prop=extracts|pageimages&explaintext=1&exchars=3200&piprop=thumbnail&pithumbsize=1024"
        )
        data = api_json(url)
        pages = data["query"]["pages"]
        page = next(iter(pages.values()))
        extract = (page.get("extract") or "").strip()
        thumb = (page.get("thumbnail") or {}).get("source")

        ref_path = REF_DIR / f"{slug}.jpg"
        if thumb:
            req = urllib.request.Request(thumb, headers=HEADERS)
            img_bytes = urllib.request.urlopen(req, timeout=25).read()
            ref_path.write_bytes(img_bytes)
        else:
            print(f"[WARN] No thumbnail for {slug}")

        rec = {
            "id": slug,
            "wiki_title": page.get("title", wiki_title),
            "thumb_url": thumb,
            "ref_path": str(ref_path) if thumb else None,
            "extract_chars": len(extract),
            "extract": extract,
        }
        records.append(rec)
        print(f"[OK] {slug:<22} extract={len(extract):>4} chars | img={'yes' if thumb else 'NO'}")

    (OUT_DIR / "wiki_research.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(records)} paintings to {OUT_DIR / 'wiki_research.json'}")


if __name__ == "__main__":
    main()
