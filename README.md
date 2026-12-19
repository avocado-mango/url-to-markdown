# url-to-markdown

Give a coding agent a public webpage. Get a compact Markdown design brief and a standalone HTML prototype that opens offline.

[Read the sample brief](examples/milestone/page.md) · [View the HTML source](examples/milestone/index.html) · [See how it was measured](docs/benchmarks.md)

![Ridge Journal example with an illustrated mountain sunrise and an expandable trail note](docs/milestone.png)

## Try it in Codex

> Use $url-to-markdown on https://example.com/. Save the design brief and offline prototype in a new folder called example-preview.

The agent chooses components, records recurring CSS values as tokens, and measures the same page at 1440, 768 and 390 pixels. It saves **page.md** first, uses that brief to build **index.html**, and checks the result against the original measurements. The agent writes the summary and HTML. The included Node scripts handle browser measurements and comparisons.

## Install for Codex

Use Node.js 24 with npm in a project where Codex can run local commands. The first command installs the skill in this project. The second installs its pinned dependencies and Chromium in a separate cache.

```sh
npx skills add avocado-mango/url-to-markdown --skill url-to-markdown -a codex
node .agents/skills/url-to-markdown/scripts/setup.mjs
```

The [Skills CLI](https://skills.sh/docs/cli) reports installation telemetry by default. Set `DISABLE_TELEMETRY=1` before installation to opt out. The skill itself has no telemetry.

For a manual installation, download the [v0.1.0 skill ZIP](https://github.com/avocado-mango/url-to-markdown/releases/download/v0.1.0/url-to-markdown-v0.1.0.zip). Extract the included `url-to-markdown` directory into your project's `.agents/skills/` folder and run the setup command above. For a local checkout, copy the entire `skills/url-to-markdown` directory there instead. Review any existing installation before replacing it.

Reopen the project in Codex. Invoke the skill by name with a public link. For an offline demonstration from a repository checkout, supply the absolute path to the trusted `tests/fixtures/milestone/index.html` file and ask for a fresh output directory.

The installer uses a lockfile-specific folder inside `~/.cache/url-to-markdown`. Set `URL_TO_MARKDOWN_CACHE` to an absolute directory before setup and keep it set for subsequent runs to choose another location. Dependencies and the headless browser live there. The host project's npm files stay untouched.

## What to expect

- The brief describes the observed guest state, responsive layout, text and media slots, keyboard behavior, and any uncertain details. See the [output format](docs/output-format.md).
- The prototype uses inline assets, original or authorized content, and local demo states. Live accounts, transactions and server-side functionality are outside its scope.
- Captures use a fresh browser context. Sites that rely on authentication, nonstandard ports, API writes, streaming or personalization may return a limited view. Review mismatches before relying on a reconstruction.
- The browser and comparison tools run locally. A public website receives requests and your agent may process selected page content. See [security and cleanup](SECURITY.md).

## Can it keep the original text, images and branding?

Yes. The agent preserves authorized copy, photos, illustrations and logos to keep line wrapping, colors and image crops accurate. Tell it which materials you own or have permission to reuse and provide original files or credits when available.

> Use $url-to-markdown on my portfolio. Keep my copy, photos and wordmark. Replace the visitor comments with examples. Credit my studio in both files.

The agent explains each replacement in the brief. Common reasons include private details, unclear reuse terms, missing assets and sign-in controls that could be mistaken for a live service. Both files carry source and copyright information. The skill's MIT license covers the skill itself. It does not grant rights to a captured site.

Original images can make the offline file large. The optional image helper embeds approved raster files without resampling. The brief keeps compact asset references.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Skill missing | Confirm that the project contains `.agents/skills/url-to-markdown/SKILL.md` and reopen Codex. |
| Missing browser or module | Check Node version and cache settings, then rerun setup. On Linux check the [Chromium system dependencies](https://playwright.dev/docs/browsers#install-system-dependencies). |
| Unmatched component | Inspect the saved guest view. Choose a unique selector for the observed state and repeat the capture. |
| Access wall | Use the public screen as observed or provide a trusted, authorized offline export. |
| Different rendering | Check locally installed fonts, dynamic content, animations and the recorded viewport state. |

## Development

From the repository root, run:

```sh
node skills/url-to-markdown/scripts/setup.mjs
node --test tests/cases/*.test.mjs
```

The tests run against authored fixtures and include deliberate failure cases. The [benchmark procedure](docs/benchmarks.md) is optional. The license for this project is [MIT](LICENSE), © 2026 Alex (@avocado-mango).
