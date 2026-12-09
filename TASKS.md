# Rayyan task plan

Canonical status: `embedded task data in dashboard.html`. Do not edit this static list for progress.

## Phase 1: Foundation

- **RAY-01 — Architecture and repository** | Dependencies: Independent | Implementation
  - Define modules, data contracts, threat model and free-tier budget.

- **RAY-02 — Prototype fidelity** | Dependencies: RAY-01 | Implementation
  - Inspect reference HTML; preserve layout, colors, typography, spacing and four bottom tabs; capture baseline screenshots.

- **RAY-03 — Configuration loader** | Dependencies: RAY-01 | Implementation
  - Validate central config and environment secrets; redact values; expose readiness flags only.

- **RAY-04 — Task tracker** | Dependencies: RAY-01 | Implementation
  - Maintain embedded task data in dashboard.html atomically; validate IDs, dependencies and status transitions.

## Phase 2: Discovery engine

- **RAY-05 — Source adapters** | Dependencies: RAY-01, RAY-03 | Implementation
  - Implement autonomous generic English/Urdu/Roman Urdu search queries plus permitted public directories and optional seeds; rotate queries, paginate results and persist source cursors without brand lists or user-entered URLs.

- **RAY-06 — Domain normalization** | Dependencies: RAY-01 | Implementation
  - Normalize IDNA, www, paths, ports and redirects; handle shared hosting and aliases; reject unsafe URLs.

- **RAY-07 — Visited registry** | Dependencies: RAY-06 | Implementation
  - Use sorted unique domains.txt; atomic writes, exact membership, pending-domain guard and concurrent-run safety.

- **RAY-08 — Crawler** | Dependencies: RAY-05, RAY-06, RAY-07 | Implementation
  - Fetch permitted homepage, sitemap, category and product pages; bounded requests, a central run deadline, per-request timeouts, robots rules and SSRF protections.

- **RAY-09 — Product classification** | Dependencies: RAY-08 | Implementation
  - Deduplicate products; classify clothing, fragrances, cosmetics and other; calculate observed proportions and sample coverage; flag marketplace evidence separately from individual brands.

- **RAY-10 — Pakistan verification** | Dependencies: RAY-08 | Implementation
  - Extract evidence from official contact/about pages, PKR, Pakistan addresses and shipping; distinguish strong and weak evidence.

- **RAY-11 — Review queue** | Dependencies: RAY-09, RAY-10 | Implementation
  - Store temporary reports with extracted brand identity, marketplace signals, source URLs, counts, confidence and timestamps; failed crawls remain retryable.

- **RAY-12 — Discovery orchestration** | Dependencies: RAY-07, RAY-11 | Implementation
  - Skip known and pending domains before crawling; retry transient failures with bounded backoff, enforce the central run budget without partial reports, and record source/crawl metrics.

## Phase 3: Technology intelligence

- **RAY-13 — Feed adapters** | Dependencies: RAY-01, RAY-03 | Implementation
  - Collect official RSS, release feeds and GitHub releases; respect rate limits and source terms.

- **RAY-14 — News deduplication** | Dependencies: RAY-13 | Implementation
  - Canonical URLs and event/version fingerprints; retain multiple sources; uncertain matches remain separate.

- **RAY-15 — Urdu analysis** | Dependencies: RAY-14 | Implementation
  - Generate Urdu explanations, usage, relevance, costs and limitations with citations; distinguish facts from estimates; fallback when AI unavailable.

- **RAY-16 — Update retention** | Dependencies: RAY-15 | Implementation
  - Publish bounded recent update feed; persist compact event fingerprints and source cursors; prune old entries.

## Phase 4: Mobile UI and review

- **RAY-17 — Home and navigation** | Dependencies: RAY-02 | Implementation
  - Implement responsive reference UI and four tabs; PWA manifest, accessible controls and offline shell.

- **RAY-18 — Discover and details** | Dependencies: RAY-11, RAY-17 | Implementation
  - Display real pending reports, search, category filters, source links, evidence and observed clothing percentage.

- **RAY-19 — Updates screen** | Dependencies: RAY-16, RAY-17 | Implementation
  - Render Urdu RTL summaries, original sources, dates and freshness; clearly label unavailable analysis.

- **RAY-20 — Review interaction** | Dependencies: RAY-18 | Implementation
  - Approve, reject, edit, merge and recheck with confirmation and validation; never fake successful writes.

- **RAY-21 — Secure review transport** | Dependencies: RAY-03, RAY-20 | Implementation
  - Implement owner-only GitHub issue-form review transport with login; validate actor, report ID and action in workflow; no browser tokens.

- **RAY-22 — Review persistence** | Dependencies: RAY-07, RAY-11, RAY-21 | Implementation
  - On accepted decision add normalized domain to registry and remove temporary report; merge aliases; recheck remains pending; idempotent processing.

- **RAY-23 — PWA refresh** | Dependencies: RAY-17, RAY-18, RAY-19, RAY-22 | Implementation
  - Network-first data, stale indicator, safe service worker caching; refresh after review processing.

## Phase 5: Automation and delivery

- **RAY-24 — Scheduled workflows** | Dependencies: RAY-12, RAY-16, RAY-22 | Implementation
  - GitHub Actions every six hours, manual dispatch, serialized writes, bounded runtime and permissions; publish only sanitized data.

- **RAY-25 — Pages deployment** | Dependencies: RAY-23, RAY-24 | Implementation
  - Build and deploy static app using Pages workflow; no secrets or private logs in public artifacts.

- **RAY-26 — Local execution** | Dependencies: RAY-12, RAY-16, RAY-23 | Implementation
  - Provide documented one-command local demo and fixture mode without credentials.

- **RAY-27 — Security and tests** | Dependencies: RAY-24, RAY-25, RAY-26 | Implementation
  - Unit, integration, browser, failure, retry, duplicate and secret-leak tests; dependency pinning and audit.

- **RAY-28 — Documentation and acceptance** | Dependencies: RAY-27 | Implementation
  - README, setup, troubleshooting, rollback, architecture, screenshots and end-to-end acceptance evidence.

## Phase 6: External configuration and live verification

- **RAY-29 — GitHub repository setup** | Dependencies: RAY-25, RAY-28 | External configuration
  - Owner creates repository, enables Actions and Pages, sets permissions and owner identity.

- **RAY-30 — Optional provider credentials** | Dependencies: RAY-03, RAY-28 | External configuration
  - Owner supplies optional search/AI provider credentials if selected; otherwise record explicit disabled mode.

- **RAY-31 — Live smoke test** | Dependencies: RAY-29, RAY-30 | Implementation
  - Run actual discovery, tech feed, owner review and deployment; verify next run skips approved/rejected domains.

- **RAY-32 — Final handover** | Dependencies: RAY-31 | Implementation
  - Confirm live URL, evidence, remaining limitations and final task status.
