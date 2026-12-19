# Milestone benchmark

The authored [Ridge Journal fixture](../tests/fixtures/milestone/index.html) and its [offline reconstruction](../examples/milestone/index.html) use the same 18 named components, including the visible credit. The trail note was closed during measurement. Measurements were collected at 1440, 768 and 390 × 900 CSS pixels on macOS 27.3 arm64, Node 24.22.2 and Chromium 161.0.8219.4.

| Token count | Expanded | Compact |
|---|---:|---:|
| Layout section including legend | 1,677 | 633 |
| Complete brief | 2,339 | 1,295 |
| Standalone HTML | 1,334 | 1,334 |
| Combined | 3,673 | 2,629 |

The expanded baseline renders the same raw measurements as one row per width, with unrounded coordinates. The compact version rounds coordinates and groups widths. Both versions use the same surrounding brief, HTML and o200k_base encoding. The combined count adds the complete brief and HTML once. Agent reasoning, prompts, tool output and images are excluded.

All 54 component checks passed on this fixture. Each viewport reported 0.00% pixel difference. The offline page also passed at 320 px. This small example uses identical authored content and the same local fonts. Different fonts, page states and substituted assets can change results.

## Reproduce

Run setup first. From the repository root, use a fresh temporary folder. The optional token step requires Python, uv and tiktoken.

```sh
scratch=$(mktemp -d)
skill=skills/url-to-markdown/scripts
fixture=tests/fixtures/milestone
node "$skill/layout.mjs" --local "$fixture/index.html" "$fixture/components.json" "$scratch/source" > "$scratch/layout.md"
cp "$scratch/layout.md" "$scratch/source/layout.md"
node "$skill/layout.mjs" --local examples/milestone/index.html "$fixture/components.json" "$scratch/prototype" > "$scratch/preview.md"
node "$skill/compare.mjs" "$scratch/source" "$scratch/prototype"
uv run --no-project --with tiktoken tests/cases/benchmark.py "$scratch/source"
```

## Local release check · 2026-12-19

Codex CLI 0.155.1 discovered the extracted skill in a clean project on the Mac described above. Setup installed dependencies in a separate cache. All nine automated tests passed.

In a separate public-page trial, the agent saved a brief before writing the offline HTML. The initial comparison caught line wrapping differences in translated text. After revising the sample copy, all nine measured components passed the geometry tolerances at each width. Replacement text and artwork still produced pixel differences of 2.06% at 1440, 3.86% at 768 and 7.78% at 390. The local link worked by keyboard at 320. The trial files are excluded from the distribution. Linux and public installation remain unverified.
