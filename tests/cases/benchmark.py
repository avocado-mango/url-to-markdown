"""Count the same brief with per-viewport rows and with compact component rows."""
from pathlib import Path
import sys
import json
import tiktoken

example = Path(__file__).resolve().parents[2] / "examples" / "milestone"
brief = (example / "page.md").read_text()
html = (example / "index.html").read_text()
start = brief.index("### Component layout")
end = brief.index("## Interactions")
views = json.loads((Path(sys.argv[1]) / "measurements.json").read_text())
compact = (Path(sys.argv[1]) / "layout.md").read_text()
header = [
    "### Component layout", "",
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
            name, view["width"], row.get("parent", "—"), row.get("order", "—"),
            f"{box[0]}, {box[1]}" if box else "—",
            f"{box[2]} × {box[3]}" if box else "—", row["visibility"],
        ]
        header.append("| " + " | ".join(map(str, fields)) + " |")
encoding = tiktoken.get_encoding("o200k_base")


def count(text):
    return len(encoding.encode(text))


for name, layout in [("expanded", "\n".join(header) + "\n"), ("compact", compact)]:
    md = brief[:start] + layout + "\n" + brief[end:]
    print(name, "layout", count(layout), "brief", count(md),
          "HTML", count(html), "total", count(md) + count(html))
