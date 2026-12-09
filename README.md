# Rayyan

Rayyan is a standalone static PWA and Python batch toolkit for evidence-based Pakistani fashion brand discovery and Urdu technology intelligence. It preserves the supplied mobile prototype's colors, typography, spacing, card treatment, and Home / Discover / Updates / Review navigation.

## Run offline fixtures

Python 3.11+ is sufficient; there are no runtime third-party dependencies.

```powershell
python -m rayyan demo
python -m unittest discover -s tests -v
python -m rayyan check-config
python -m rayyan validate-dashboard
python -m rayyan build-pages --output tests/runtime/pages-site
```

Fixture mode writes only to `data/demo/`. `build-pages` creates an allowlisted deployment bundle and excludes the dashboard, configuration and environment files. To preview the app from a local file, open `app/index.html` in Chrome. Browser fetch is unavailable under `file://`; the app honestly shows data unavailable while keeping its shell usable. For a real static preview, use GitHub Pages or any static file host. No PHP, app server, localhost dashboard, paid service or credentials are required for fixture work.

## Configuration

Repository, owner, default branch, visibility and expected Pages URL are set in `config/settings.json`. Automatic discovery is enabled through the keyless Wikimedia English/Urdu Action APIs: centrally configured generic English, Urdu and Roman Urdu queries combine Pakistan city, fashion-category and fabric terms. Three queries are issued serially per run by default; query-pool and result-page cursors persist across scheduled runs. Discovery is bounded to 10 candidates, 6 pages per domain, a 5-second request timeout and a 420-second run ceiling (Actions job limit: 10 minutes). Results are external-link leads only and are crawled/evidence-checked before review. Brand names prefer site metadata/title; marketplace indicators are surfaced and keep reports uncertain for owner review. Configure additional permitted public directories, seeds, RSS and GitHub release sources in settings. Copy `.env.example` to `.env` only for optional future credentials. `python -m rayyan check-config` prints non-secret settings/readiness only. AI stays disabled; search needs no key. Tech updates default to official OpenAI, Google DeepMind and Hugging Face feeds plus ten public GitHub release sources across AI agents, automation, APIs, commerce, open-source and communication software. Feed/release cursors and fingerprints prevent repeated entries. Topic labels are heuristics; source availability/pricing is shown only when stated, and full Urdu analysis remains explicitly unavailable without an analysis provider. The review workflow uses `RAYYAN_OWNER_LOGIN` Actions variable if present, then falls back to `owner_login` in settings. Do not publish `.env` or tracker data.

## GitHub setup and deployment

Configured target: [shaazad007/Rayyan](https://github.com/shaazad007/Rayyan), `main`, public, Pages URL [shaazad007.github.io/Rayyan](https://shaazad007.github.io/Rayyan/). The latest published source commit `4b6e974` deployed successfully in Pages run [48308351602](https://github.com/shaazad007/Rayyan/actions/runs/48308351602); earlier source deployment [48299635299](https://github.com/shaazad007/Rayyan/actions/runs/48299635299) also succeeded. Live keyless discovery run [48300974949](https://github.com/shaazad007/Rayyan/actions/runs/48300974949) and follow-up data deployment [48301067683](https://github.com/shaazad007/Rayyan/actions/runs/48301067683) also succeeded. That run made 3 queries, received 11 source results, and found 0 verified candidate links; the real Review queue is therefore empty. The PWA refresh-on-return fix is included in the latest published commit and is live. Live manual-review acceptance still awaits a verified candidate.

1. Confirm Actions workflow permissions allow the exact workflow grants: contents write for data commits; issues write for the review confirmation; Pages write and id-token write for deployment.
2. `RAYYAN_OWNER_LOGIN` Actions variable is optional when `config/settings.json` has `owner_login`.
3. In GitHub Desktop, select **Fetch origin** first so the bot-generated public data commit is incorporated; then commit and push the local tested changes. A push automatically starts Pages deployment. Confirm the latest Pages run succeeds. Scheduled collection runs at 00:00, 06:00, 12:00, and 18:00 UTC; GitHub may delay or disable scheduled work for inactive repositories.

Discovery also has a `workflow_dispatch` trigger; the app opens the GitHub Actions page so the signed-in owner can start a run without entering a URL. The UI reports actual run metrics and computes the next expected run from the configured six-hour cadence, while noting GitHub may delay it. The workflow commits sanitized operational state. Pages publishes only app assets and the public pending reports, tech feed, registry, and run metrics. The development tracker `dashboard.html` is never deployed. GitHub issue review requests are public if the repository is public; include only report ID, action, domain, and minimal optional edit data. Approval/rejection finalizes a domain and removes the temporary report. Recheck preserves it for follow-up crawling. Git history may retain older public report versions.

## Architecture and limitations

- `rayyan/core.py`: central settings, URL safety, bounded crawler, product/category sampling, Pakistan signals, atomic registry/state writes, source feed parsing, deterministic Urdu fallback, and validated owner review.
- `app/`: static reference-inspired PWA; published data loads network-first and stale/missing state is labeled. The service worker caches the shell, manifest and PNG icons; the manifest includes required 192px/512px and maskable variants.
- `data/`: temporary review/feed/operational JSON and permanent normalized domain lines.
- `.github/workflows/`: serialized bounded collection, owner review processing, and Pages artifact deployment.
- `dashboard.html`: sole canonical development task tracker; open directly from this folder in Chrome and use its file picker to save admin edits.

Crawler coverage is intentionally bounded by configured per-run domains and per-domain pages. It respects robots.txt, rejects unsafe schemes/private IPs, limits response sizes, does not solve CAPTCHAs, and may miss dynamic catalogs. Clothing majority is calculated only over distinct observed structured product records. Confidence reflects sample and explicit Pakistan signals; it does not prove exhaustive inventory or brand ownership. RSS feeds are configured explicitly. Search and generative AI are disabled by default. Keyless MediaWiki search is enabled by default; generative AI remains disabled unless an optional provider is configured. The Urdu fallback says when full analysis is unavailable instead of fabricating it.

## Troubleshooting and rollback

- `check-config` reports only validation and readiness flags; malformed settings show the field name.
- A crawl failure remains unregistered and is retried on a later run. Inspect `last_discovery.json` and workflow logs; logs should not contain credentials.
- If workflows cannot push, verify Actions write permissions and branch protection. Avoid granting broad third-party permissions.
- Roll back app/workflow changes with a reviewed Git revert. Restore operational data from a known commit only after checking that it does not resurrect removed or outdated review reports.
- Test public visibility before enabling Pages. GitHub Pages and Actions quotas/availability are controlled by GitHub.

See [PROJECT.md](PROJECT.md), [CONFIGURATION.md](CONFIGURATION.md), and [TASKS.md](TASKS.md) for design constraints and owner setup requirements.
