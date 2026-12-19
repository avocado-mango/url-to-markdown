# Output format · v0.1.0

The agent writes two files in a new directory. If the name exists, preparation selects a numbered sibling. A partially completed run may contain just the template or brief.

## page.md

Start with a sanitized source, date, guest state and viewport heights. Group recurring styles into named tokens. Use one short rule per component family and specify tablet and mobile exceptions. Keep measured values separate from inferences about breakpoints. Describe visible content in reading order. List each interaction's trigger, state changes and keyboard behavior. Close with verified results and limitations.

|Component|Parent|Order|1440|768|390|
|---|---|---|---|---|---|
|Card|Feed|2|324,142,616,798|24,138,720,861|24,182,342,658|
|Menu|Header|—/—/1|H|H|342,19,32,38|

Each box is the document-relative left edge, top edge, width and height in rounded CSS pixels. The parent is the nearest measured ancestor. The order is one-based among visible siblings, grouped by approximate visual row and then left edge. Slash-separated values are desktop/tablet/phone. H means hidden, A absent, — unavailable, and = the same box as the previous width. An H prefix before coordinates preserves a hidden box. Below-fold or occluded elements can count as visible. Review unusual stacking and reading directions manually.

### Copyright and sources

Record the page credit as observed, the reuse basis for retained copy, images and branding, and a separate credit for new work when known. Mark unknowns explicitly. Explain each substitution and its visual effect. If all assets were retained, say so. Keep image bytes and sensitive URLs out of the brief.

## index.html

Use local semantic markup, inline styles and embedded assets. Keep interactive demos self-contained. Open the saved file directly. Preserve required source credits and show the offline status and attribution in a visible footer. Mirror copyright in head metadata. The optional `scripts/embed.mjs` fills named image placeholders from a trusted local map. Include the finished image data when counting HTML tokens. Compare text wrapping, image fit and credit placement as well as boxes.

## Scratch files

Each capture set contains a viewport PNG for each sampled width and full-precision measurements in `measurements.json`. Comparison creates `diff-<width>.png` in the prototype capture directory. Scroll inspection records up to 20 screenshots per width plus a limited DOM inventory and sampled Web Animations. A guest dialog can restrict scrolling. Manual interaction tests complement this initial capture.

Comparison flags discrepancies exceeding 2 CSS pixels for position or dimensions and 1 pixel for font size. Parent, visibility and order are exact comparisons. Review other computed-style differences separately. Pixel percentages cover initial viewports using pixelmatch at threshold 0.1. Compare exits unsuccessfully for component mismatches or execution errors. Pixel differences alone are informational.
