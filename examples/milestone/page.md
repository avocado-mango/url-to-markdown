# Above the pines

[Original fixture](../../tests/fixtures/milestone/index.html) · 2026-12-19 · Chromium on macOS · 900 px tall · trail note collapsed

## Design tokens

|Group|Names and values|
|---|---|
|Color|Paper #f7f5eb, ink #183e39, link #146655, line #b2bdb1|
|Type|System sans 16/24. Georgia headline 56/60, −2 tracking. Monospace labels 600 12/18, +1 tracking.|
|Size|Frame max 1040. Header 84. Art 6∶5.|
|Space|8, 12, 16, 24, 36, 48 px|
|Border|1px solid line. Illustration radius 12.|
|Art|Warm sun high on the right over three clipped green ridges. Sky fades from #95cfc6 to #f8d598.|

## Content structure

Masthead and issue number. Sunrise scene with a location and time. One story with a category, h1, introduction, distance, elevation gain, elapsed time and a disclosure for the trail note.

## Copyright and sources

Ridge Journal · © 2026 Alex (@avocado-mango). Original demo under the MIT license. The prototype retains the original wordmark, story, captions and CSS artwork. No substitutions.

## Components

- Header uses a centered flex row with the brand and issue at opposite ends. Italic bold Georgia brand 26/32. Bottom rule.
- Main centers Art and Story vertically in a 5∶4 grid. Gap and vertical padding 48. Caption sits 24 from bottom left in white monospace 14/20.
- Title margins 12 above and 16 below. Stats use a flex row with gap 36, two horizontal rules, padding 16 vertically and margins 24 vertically. Labels 14/24, values 600 20/28.
- Note uses a native disclosure with a semibold link-colored toggle. Leave 8 above expanded text.
- Credit shows the publication, offline status and copyright below a rule. Type 12/18, padding 16 above and 24 below.

## Responsive design

Verified in fixture CSS. Through 850 px, stack the columns, use gap and padding 24, Art 2∶1 and Title 44/48. Through 520 px, narrow gutters from 24 to 16, Header 68, Brand 22, labels 11, Art 6∶5, Title 36/40 and Stats gap 24.

### Component layout

Document x,y,w,h in rounded CSS px. Parent and visible sibling order use desktop/tablet/mobile when different. H hidden, A absent, — unavailable, = previous box.

|Component|Parent|Order|1440|768|390|
|---|---|---|---|---|---|
|Header|document|1|200,0,1040,84|24,0,720,84|16,0,358,68|
|Brand|Header|1|200,26,193,32|24,26,193,32|16,18,164,32|
|Issue|Header|2|1109,33,131,18|613,33,131,18|252,25,122,18|
|Main|document|2|200,84,1040,555|24,84,720,738|16,68,358,692|
|Art|Main|1|200,132,551,459|24,108,720,360|16,92,358,298|
|Caption|Art|1|224,547,151,20|48,424,151,20|40,346,151,20|
|Story|Main|2|799,203,441,318|24,492,720,306|16,414,358,322|
|Category|Story|1|799,210,98,14|24,499,98,14|16,422,91,13|
|Title|Story|2|799,239,441,60|24,528,720,48|16,450,358,40|
|Lead|Story|3|799,315,441,48|24,592,720,48|16,506,358,72|
|Stats|Story|4|799,387,441,86|24,664,720,86|16,602,358,86|
|Distance|Stats|1|799,404,63,52|24,681,63,52|16,619,63,52|
|Ascent|Stats|2|899,404,60,52|123,681,60,52|103,619,60,52|
|Time|Stats|3|994,404,71,52|219,681,71,52|187,619,71,52|
|Note|Story|5|799,497,441,24|24,774,720,24|16,712,358,24|
|Toggle|Note|1|799,497,441,24|24,774,720,24|16,712,358,24|
|Detail|Note|—|H799,529,441,48|H24,806,720,48|H16,744,358,72|
|Credit|document|3|200,639,1040,59|24,822,720,59|16,760,358,77|

## Interactions

The note starts closed. Clicking the summary or pressing Enter or Space while it has focus toggles the extra paragraph. No motion is required.

## Verification

The implementation uses the authored sample copy and a CSS illustration. The table records the source before reconstruction.

All 18 components passed at every sampled width on macOS. Header and Main use a centered parent, and Caption has an explicit stacking order. The screenshot comparison reported 0.00% difference at each width. Offline checks passed down to 320 px.
