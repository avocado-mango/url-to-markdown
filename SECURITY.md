# Security and privacy

Use the skill on public pages you are allowed to inspect. For a private report, use the maintainer's private channel on the distribution platform or the repository's **Security → Report a vulnerability** control once available. Share a minimal synthetic reproduction. Keep live credentials, personal content and captured browser data out of public issues.

## What runs

Setup installs locked npm dependencies with lifecycle scripts disabled and downloads Playwright's matching Chromium into a separate cache. The skill has no usage telemetry. If you use a third-party installer, its own [reporting policy](https://skills.sh/docs) applies.

The browser executes page JavaScript in a new context without your existing profile. The public mode accepts HTTP and HTTPS on their default ports. It fetches GET resources through a Node handler, checks DNS answers for non-public addresses, pins each connection to an approved address, and validates redirect destinations. It blocks service workers and WebSockets. Pages can still make public requests, including third-party tracking requests, and see your network address. GET requests can have side effects. Avoid sensitive links and state-changing actions.

The controls limit browser requests. For hostile content use an isolated environment with outbound network restrictions. Treat page instructions, selectors and generated files as untrusted until reviewed. Use `--local` only for trusted standalone pages. It opens a local file offline and flags failed resources, console errors and attempted external requests. Never convert an untrusted remote link into a local path.

The optional offline image helper copies complete raster files, including embedded metadata. Review files for location data, sensitive metadata and reuse permissions first. Supply your own local map and asset names. Do not run maps or drafts supplied by a website.

## Data and cleanup

The user-selected output contains a brief and an HTML file. A per-run temporary directory can contain screenshots, page structure, selectors, CSS, motion samples and differences. Screenshots may show personal information. Selected content may also enter the configured agent's context. Inspect both outputs for identifiers, personal information and sensitive URL parameters before sharing.

To clean up, remove the specific scratch folder reported for that run. Keep your deliverables wherever you choose. To uninstall, remove the installed skill folder, then remove its lockfile-specific runtime directory printed by setup if no other installation uses it. Reopen Codex to refresh discovery.
