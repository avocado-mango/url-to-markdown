"""
Build Study 3 structured Markdown briefs (following research/templates/paintings_template.md)
and paired unstructured web-research prose prompts for 10 world-famous paintings.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path
import tiktoken

ROOT = Path(__file__).resolve().parents[2]
PDIR = ROOT / "research" / "paintings"
BRIEF_DIR = PDIR / "briefs"
PROMPT_DIR = PDIR / "prompts"
BRIEF_DIR.mkdir(parents=True, exist_ok=True)
PROMPT_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "url-to-markdown-research/0.1 (https://github.com/avocado-mango/url-to-markdown)"}
ENC_O200K = tiktoken.get_encoding("o200k_base")
ENC_CL100K = tiktoken.get_encoding("cl100k_base")

TEMPLATES = {
    "mona-lisa": {
        "title": "Mona Lisa",
        "painter": "Leonardo da Vinci",
        "created_in": "c. 1503–1519, Florence / France",
        "orientation": "Portrait (2:3, 77 × 53 cm)",
        "materials": "Oil on poplar panel",
        "perspective": "Atmospheric aerial perspective; distant winding rivers and misty crags dissolve into blue-grey haze behind sitter",
        "eye_level": "Horizon ~62% up canvas (slightly mismatched left/right bridge & mountain lines); subtle arched loggia parapet behind torso",
        "box_table": "Sitter seated in three-quarter turn beside wooden chair arm resting parallel to lower-right frame; stone balustrade edge horizontally aligns lower midground",
        "shared_staging": "Pyramidal half-length foreground figure centered with folded hands; dark veil and bodice anchor lower triangle; winding valley & stone bridge recede in background; soft frontal-left sfumato light",
        "palette": "Warm ochre, umber, olive-brown, muted slate blue-green, ivory skin tones",
        "lighting": "Soft diffused frontal-left sfumato; imperceptible tonal transitions, no harsh outlines",
    },
    "starry-night": {
        "title": "The Starry Night",
        "painter": "Vincent van Gogh",
        "created_in": "June 1889, Saint-Rémy-de-Provence, France",
        "orientation": "Landscape (5:4, 73.7 × 92.1 cm)",
        "materials": "Oil on canvas (heavy impasto)",
        "perspective": "Elevated hillside vantage overlooking village; expressive curvilinear sky vortex rather than strict linear perspective",
        "eye_level": "Horizon ~32% from bottom along rolling Alpilles ridge; glowing circular halos/ellipses around 11 stars and crescent moon",
        "box_table": "Small rectilinear village cottages cluster along lower third; vertical church steeple bisects horizon and anchors horizontal roof planes",
        "shared_staging": "Dark flame-like cypress tree anchors left foreground vertically; quiet village and rolling hills occupy lower midground; vast swirling cobalt night sky and luminous yellow crescent moon dominate upper two-thirds",
        "palette": "Ultramarine, cobalt blue, cadmium yellow, ochre, deep cypress green-black, warm white",
        "lighting": "Radiant nocturnal glow from moon, Venus, and swirling celestial bands; thick rhythmic directional impasto strokes",
    },
    "night-watch": {
        "title": "The Night Watch",
        "painter": "Rembrandt van Rijn",
        "created_in": "1642, Amsterdam, Dutch Republic",
        "orientation": "Landscape (6:5, 363 × 437 cm)",
        "materials": "Oil on canvas",
        "perspective": "Dynamic baroque depth with diagonal foreshortening (captain's outstretched hand and lieutenant's partisan); dark stone archway recedes behind",
        "eye_level": "Eye-level ~48% from bottom at center figures' chests/waists; circular drum head (right) and hat brims show tilted elliptical foreshortening",
        "box_table": "Stone bridge parapet and monumental arched gateway frame background orthogonal planes; diagonal pikes and halberds establish converging rhythmic vectors",
        "shared_staging": "Captain Frans Banninck Cocq (black & red sash) and Lieutenant Willem van Ruytenburch (golden yellow) stride forward center-foreground; illuminated young girl in gold stands midground-left; militia pikemen, drummer, and standard-bearer form layered semicircle behind",
        "palette": "Deep umber, jet black, luminous ochre-gold, vermilion sash, warm ivory, muted olive",
        "lighting": "Theatrical upper-left chiaroscuro spotlight illuminating the captain's hand, lieutenant, and girl in gold against dark architectural shadows",
    },
    "last-supper": {
        "title": "The Last Supper",
        "painter": "Leonardo da Vinci",
        "created_in": "c. 1495–1498, Santa Maria delle Grazie, Milan",
        "orientation": "Wide landscape (2:1, 460 × 880 cm)",
        "materials": "Tempera and oil on gesso/pitch/mastic over stone wall",
        "perspective": "Strict linear one-point perspective; all ceiling coffers and wall tapestry orthogonals converge at Christ's right temple (exact center)",
        "eye_level": "Horizon ~58% from bottom aligned with Christ's eyes; pewter plates, bread bowls, and glass tumblers on table show shallow horizontal ellipses",
        "box_table": "Long rectangular white-draped banquet table spans full foreground parallel to picture plane; recessed box-like refectory room with coffered ceiling and three back windows",
        "shared_staging": "Christ forms calm central equilateral triangle framed by bright central window; twelve apostles arranged in four expressive triads (two left, two right) behind the single long table; light enters from upper left and rear windows",
        "palette": "Muted terracotta, faded lapis blue, ochre, chalky plaster white, warm umber, pale sky blue",
        "lighting": "Natural left-hand illumination plus backlit central landscape window creating a natural halo around Christ",
    },
    "girl-pearl-earring": {
        "title": "Girl with a Pearl Earring",
        "painter": "Johannes Vermeer",
        "created_in": "c. 1665, Delft, Dutch Republic",
        "orientation": "Portrait (4:5, 44.5 × 39 cm)",
        "materials": "Oil on canvas",
        "perspective": "Close-up tronie portrait with no architectural depth; pure dark void isolates three-quarter turning head",
        "eye_level": "Eye-level ~58% from bottom directly meeting sitter's gaze; spherical pearl earring and wrapped turban folds form crisp curved highlights",
        "box_table": "No furniture or room planes; diagonal shoulder line and crisp white collar edge provide geometric counterbalance to dark rectangular ground",
        "shared_staging": "Single half-bust young woman turned left looking over left shoulder toward viewer; ultramarine and ochre headscarf drapes down right; luminous teardrop pearl anchors focal center",
        "palette": "Deep dark background black-green, ultramarine blue, warm ochre-gold, ivory collar, soft rose skin",
        "lighting": "Soft raking upper-left window light modeling cheek, nose, parted lips, and specular highlight on pearl",
    },
    "school-of-athens": {
        "title": "The School of Athens",
        "painter": "Raphael",
        "created_in": "1509–1511, Apostolic Palace, Vatican City",
        "orientation": "Wide lunette landscape (3:2, 500 × 770 cm)",
        "materials": "Fresco on wet plaster",
        "perspective": "Monumental linear one-point perspective through successive coffered barrel vaults converging between Plato and Aristotle at center",
        "eye_level": "Horizon ~46% from bottom between central philosophers' shoulders; grand semicircular arches, celestial/terrestrial globes (right), and vault medallions show strict elliptical foreshortening",
        "box_table": "Geometric marble floor grid, broad stepped podium spanning midground, and cubic marble block (center-left foreground) align squarely with architectural orthogonals",
        "shared_staging": "Plato (red/purple, pointing up) and Aristotle (blue/ochre, hand horizontal) anchor center beneath open sky arch; philosophers cluster symmetrically on upper steps and lower foreground left (Pythagoras, Heraclitus) and right (Euclid, Ptolemy, Zoroaster)",
        "palette": "Warm travertine ochre, fresco terracotta, ultramarine, sage green, ivory marble, cerulean sky",
        "lighting": "Even, luminous classical daylight entering from upper right and rear open arches",
    },
    "las-meninas": {
        "title": "Las Meninas",
        "painter": "Diego Velázquez",
        "created_in": "1656, Royal Alcázar, Madrid",
        "orientation": "Portrait (7:8, 318 × 276 cm)",
        "materials": "Oil on canvas",
        "perspective": "Deep one-point interior perspective converging near the open sunlit rear doorway on the right; layered planes create trompe-l'oeil spatial recession",
        "eye_level": "Eye-level ~42% from bottom aligned with Infanta Margarita and rear doorway silhouette; silver salver and wide guardainfante skirt hoops show shallow ellipses",
        "box_table": "Tall rectilinear studio walls, dark framed paintings, rear rectangular mirror reflecting King & Queen, and towering reverse-facing canvas stretcher (left) lock into crisp box orthogonals",
        "shared_staging": "Infanta Margarita in luminous ivory dress stands center-foreground flanked by kneeling maids of honor, dwarf, and resting mastiff (right); Velázquez stands left-midground holding brush behind giant easel; courtier stands in bright back doorway",
        "palette": "Warm umber, charcoal grey, luminous pearl white, muted crimson, olive-black, gold accents",
        "lighting": "Bright natural window light from foreground right illuminating the Infanta, balanced by sunlit rear doorway",
    },
    "the-milkmaid": {
        "title": "The Milkmaid",
        "painter": "Johannes Vermeer",
        "created_in": "c. 1658, Delft, Dutch Republic",
        "orientation": "Portrait (9:10, 45.5 × 41 cm)",
        "materials": "Oil on canvas",
        "perspective": "Intimate low-vantage interior corner perspective; leaded side window recedes diagonally left-to-center",
        "eye_level": "Low horizon ~42% from bottom giving the figure monumental stature; circular earthenware pitcher rim, wide bowl, and woven bread basket show clear horizontal ellipses",
        "box_table": "Square cloth-draped table anchors lower-left foreground; whitewashed plaster corner wall, leaded glass casement panes, and wooden foot-warmer box on floor establish crisp rectilinear planes",
        "shared_staging": "Single robust maid stands center-right pouring thin stream of milk into earthenware bowl on left table; rustic bread loaves and blue pitcher occupy foreground tabletop; bare plaster wall with hanging brass basket frames calm background",
        "palette": "Lead-tin yellow bodice, ultramarine apron, terracotta earthenware, warm chalky white plaster, ochre bread",
        "lighting": "Crisp directional daylight streaming from upper-left leaded window with pointillé specular highlights on bread and pottery",
    },
    "great-wave": {
        "title": "The Great Wave off Kanagawa",
        "painter": "Katsushika Hokusai",
        "created_in": "c. 1831, Edo (Tokyo), Japan",
        "orientation": "Landscape (3:2, 25.7 × 37.9 cm)",
        "materials": "Polychrome woodblock print (ukiyo-e), Prussian blue & organic inks on washi paper",
        "perspective": "Layered spatial depth combining European low-horizon foreshortening with flattened woodblock graphic contours",
        "eye_level": "Low sea-level horizon ~28% from bottom; sweeping circular C-curve arc of the cresting rogue wave frames distant Mount Fuji",
        "box_table": "No architectural boxes; three sleek curved wooden oshiokuri-bune fishing boats slice diagonally through wave troughs, countering the giant curling crest",
        "shared_staging": "Colossal claw-frothed blue wave rises from left foreground arching right; three narrow boats with crouched rowers ride foreground and midground swells; snow-capped Mount Fuji sits small and calm in lower-center background under warm pale sky",
        "palette": "Prussian blue, indigo, pale ivory foam, warm cream-ochre sky, muted slate grey",
        "lighting": "Flat, high-contrast woodblock graphic tonal blocks with crisp dark keyblock outlines and subtle bokashi sky gradation",
    },
    "cafe-terrace-at-night": {
        "title": "Café Terrace at Night",
        "painter": "Vincent van Gogh",
        "created_in": "September 1888, Arles, France",
        "orientation": "Portrait (4:5, 80.7 × 65.3 cm)",
        "materials": "Oil on canvas",
        "perspective": "Strong one-point receding cobblestone street perspective converging left-of-center down a narrow nocturnal lane",
        "eye_level": "Eye-level ~36% from bottom along seated patrons' shoulders; round bistro tabletops and starry halos display tilted ellipses",
        "box_table": "Illuminated café awning, tall shuttered facade windows (left), dark opposite building walls (right), and cobblestone paving lines converge sharply toward center-background vanishing point",
        "shared_staging": "Warm golden-yellow lantern-lit café terrace with round tables, seated diners, and white-aproned waiter fills left midground; cobblestone street with strolling figures and distant carriage recedes center; deep indigo starry sky fills upper-right wedge",
        "palette": "Cadmium yellow, warm orange, cobalt & Prussian blue, emerald accents, warm violet-grey cobblestones",
        "lighting": "Warm gas-lantern glow radiating outward from café awning contrasting sharply against cool deep-blue starlit night sky",
    },
}


def render_template_md(t: dict) -> str:
    return (
        f"# {t['title']}\n\n"
        "## Metadata\n"
        "|Field|Value|\n|---|---|\n"
        f"|Painter|{t['painter']}|\n"
        f"|Created in|{t['created_in']}|\n"
        f"|Orientation|{t['orientation']}|\n"
        f"|Materials|{t['materials']}|\n\n"
        "## Compositional geometry\n"
        "|Axis|Observed structure|\n|---|---|\n"
        f"|Perspective|{t['perspective']}|\n"
        f"|Eye-level (ellipses)|{t['eye_level']}|\n"
        f"|Box & table alignment|{t['box_table']}|\n"
        f"|Shared staging|{t['shared_staging']}|\n\n"
        "## Palette & brushwork\n"
        f"- **Palette:** {t['palette']}\n"
        f"- **Lighting & surface:** {t['lighting']}\n"
    )


def fetch_long_wiki_prose(title: str) -> str:
    """Fetch richer unstructured Wikipedia prose (~3,000-4,000 chars) via extracts without exchars 1200 cap."""
    q = urllib.parse.quote(title)
    url = f"https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&titles={q}&prop=extracts&explaintext=1"
    req = urllib.request.Request(url, headers=HEADERS)
    data = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    page = next(iter(data["query"]["pages"].values()))
    full = (page.get("extract") or "").strip()
    # Keep first ~3,500 chars (lead + description/composition prose, stopping at paragraph boundary)
    if len(full) <= 3500:
        return full
    cut = full[:3500]
    last_nl = cut.rfind("\n")
    return cut[:last_nl].strip() if last_nl > 2000 else cut.strip()


def main():
    wiki_rows = json.loads((PDIR / "wiki_research.json").read_text(encoding="utf-8"))
    summary = []

    for row in wiki_rows:
        slug = row["id"]
        t = TEMPLATES[slug]
        prose = fetch_long_wiki_prose(row["wiki_title"])
        brief_md = render_template_md(t)

        (BRIEF_DIR / f"{slug}.md").write_text(brief_md, encoding="utf-8")

        base_prompt = (
            "Recreate/mimic this famous painting faithfully as a high-resolution fine-art oil/woodblock/fresco painting "
            "based on the following unstructured web research description. Match the composition, perspective, lighting, "
            "color palette, brushwork, and orientation.\n\n"
            f"{prose}\n"
        )
        struct_prompt = (
            "Recreate/mimic this famous painting faithfully as a high-resolution fine-art painting "
            "strictly following this structured paintings_template.md specification.\n\n"
            f"{brief_md}"
        )

        (PROMPT_DIR / f"{slug}_baseline_prose.txt").write_text(base_prompt, encoding="utf-8")
        (PROMPT_DIR / f"{slug}_structured_template.txt").write_text(struct_prompt, encoding="utf-8")

        b_o200k = len(ENC_O200K.encode(base_prompt))
        s_o200k = len(ENC_O200K.encode(struct_prompt))
        b_cl100k = len(ENC_CL100K.encode(base_prompt))
        s_cl100k = len(ENC_CL100K.encode(struct_prompt))
        red = round(100.0 * (b_o200k - s_o200k) / b_o200k, 2)

        summary.append({
            "id": slug,
            "title": t["title"],
            "painter": t["painter"],
            "orientation": t["orientation"],
            "ref_path": row["ref_path"],
            "baseline_prose_o200k": b_o200k,
            "structured_template_o200k": s_o200k,
            "baseline_prose_cl100k": b_cl100k,
            "structured_template_cl100k": s_cl100k,
            "token_reduction_pct": red,
        })
        print(f"{slug:<22} prose={b_o200k:>4} tok | template={s_o200k:>3} tok | reduction=-{red:.1f}%")

    (PDIR / "paintings_manifest.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    avg_red = sum(r["token_reduction_pct"] for r in summary) / len(summary)
    print(f"\nMean prompt token reduction across 10 paintings: -{avg_red:.2f}%")


if __name__ == "__main__":
    main()
