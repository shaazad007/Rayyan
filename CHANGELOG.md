- 2026-12-09: Published PWA refresh fix in commit 4b6e974; Pages run 48308351602 succeeded. Tracker now records 29 done / 3 pending after acceptance; pending work is Chrome file-dashboard owner check and candidate-dependent manual-review/duplicate-skip smoke test.
- 2026-12-09: Refreshed deployment/config docs with live workflow evidence; audited 35 tracked files (zero secret-pattern findings) and removed generated Pages/test/runtime caches from the Git index.
- 2026-12-09: Live mobile navigation and feed screens verified at published Pages URL. Discovery Actions run 48300974949 and follow-up Pages deployment 48301067683 passed; 11 source results yielded no verified brand leads, so live manual-review acceptance remains pending. Tracker updated with 22 done, 7 implementation, 3 pending.
# Changelog

- 2026-12-09: Rayyan refreshes all published data when the app becomes visible again, so owner review results appear after returning from GitHub. Added regression coverage for resume refresh and safe offline shell behavior.

- 2026-12-09: Stored owner-supplied repository settings centrally, kept optional providers disabled, added a testable Pages artifact builder with a strict public-file allowlist, and documented the empty remote repository blocker.
- 2026-12-09: Replaced the prototype demo with a reference-styled static PWA, fixture-friendly Python discovery and feed engine, owner-gated GitHub review processing, bounded Actions workflows, and setup documentation. No live repository credentials or external services were used.

- 2026-12-09: Fixed the local app shell to render before loading published data, clarified empty/unavailable data states without demo records, and injected configured Pages URL into the built app.

- 2026-12-09: Made approve, reject, and recheck visibly present but correctly disabled in the empty Review queue; they activate only for actual pending reports.

- 2026-12-09: Verified owner upload, successful GitHub Pages build/deploy run 48179961842, and live Review queue rendering at the configured public URL. Live discovery/review smoke checks await source configuration and a real candidate.

- 2026-12-09: Verified the uploaded .gitignore and placeholder-only .env.example on main; confirmed the example has no credentials and the ignore rules exclude local secrets.

- 2026-12-09: Removed an extra Home status card so the live-data Home layout follows the prototype’s grid-to-Next steps spacing; empty-data messages remain in the notice and Review states.

- 2026-12-09: Strengthened the standalone tracker with exact ID/phase/dependency/status validation, transition gates, blocker/evidence requirements, escaped serialization, and full-file optimistic locking before admin save.

- 2026-12-09: Reopened the incomplete autonomous discovery adapter and added keyless multilingual MediaWiki search, rotating/paginated query cursors, verified candidate evidence flow, run metrics, and an owner-authenticated GitHub Actions launch link. Updated setup guides and expanded regression coverage to 20 passing tests; no live discovery was claimed.

- 2026-12-09: Enabled zero-credential official RSS and public GitHub release inputs, source-derived topic/availability labels, feed/release cursors and retention fixtures; bounded crawls to a central timeout, page/domain cap and run deadline.

- 2026-12-09: Final autonomous discovery/feed/crawl/UI fixture suite: 22 tests passed; configured limits and Pages artifact syntax verified.

- 2026-12-09: Reports now prefer official site brand metadata/title and record marketplace indicators; marketplace leads stay uncertain. Expanded regression suite to 24 passing tests.

- 2026-12-09: Complete discovery and tech-source fixture regression run passed (24 tests); tracker evidence refreshed for all affected tasks.

- 2026-12-09: Completed the PWA installability assets: generated matching SVG/192px/512px/maskable icons, declared manifest identity and Apple touch icon, and added icons to offline shell caching and Pages allowlist. Current suite remains 24 passing tests.

## 2026-12-09
- Clarified empty Discover/Updates screens: explain when no live records have been published, provide the owner-run discovery action, and never substitute mock records.

## 2026-12-09
- Corrected README provider status: keyless MediaWiki discovery is enabled by default; optional generative AI remains disabled.
