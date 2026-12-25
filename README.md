# MarketV

A production-deployed financial-market dashboard built with Flask, Neon PostgreSQL, and vanilla JavaScript. MarketV combines delayed market quotes and interactive SVG charts, a curated financial news feed, cookie-scoped watchlists, an automated U.S. economic calendar, a U.S. earnings calendar, and a transparent multi-factor Market Sentiment & Fear & Greed model.

**[Live Demo — marketv.vercel.app](https://marketv.vercel.app)**

![CI](https://github.com/JDN099/market-dashboard/actions/workflows/ci.yml/badge.svg)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/Neon_PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)
![Vercel](https://img.shields.io/badge/Deployed_on-Vercel-000000?logo=vercel&logoColor=white)

## Screenshots

| Markets (Dark Mode) | Markets (Light Mode) |
|---|---|
| ![MarketV Markets dashboard in dark mode](docs/screenshots/markets-dark.png) | ![MarketV Markets dashboard in light mode](docs/screenshots/markets-light.png) |

| Economic Calendar | Earnings Calendar |
|---|---|
| ![MarketV Economic Calendar](docs/screenshots/economic-calendar.png) | ![MarketV Earnings Calendar](docs/screenshots/earnings.png) |

| Market Sentiment | Mobile Layout (390px) |
|---|---|
| ![MarketV Market Sentiment and Fear & Greed](docs/screenshots/sentiment.png) | ![MarketV Markets dashboard on a 390px mobile viewport](docs/screenshots/markets-mobile-390.png) |

*Note: Economic Calendar shows the honest empty-state message captured on December 24, 2026 (no scheduled BLS releases for that date).*

## Key features

- **Markets workspace (`/markets`)** — Delayed quotes, 1D intraday sparklines, and interactive SVG price-history charts (`1D`, `5D`, `1M`, `3M`, `1Y`) for major U.S. index ETFs (`SPY`, `QQQ`, `IWM`, `DIA`), `GLD`, `USO`, plus `BTC/USD` and `EUR/USD` in the shared Market Flow strip.
- **Anonymous Watchlist (`/watchlist-page`)** — Visitor-scoped saved instruments isolated by an HTTP-only, `SameSite=Lax` cookie (`marketv_visitor`) persisted in PostgreSQL.
- **Economic Calendar (`/economic-calendar`)** — Official U.S. BLS release schedules and macro events with local timezone conversion, impact filters, release-window polling, and explicit stale/partial warnings.
- **Earnings Calendar (`/earnings`)** — Rolling U.S. equity earnings calendar with weekly navigation, session filters, EPS estimates, reported actuals, and calculated surprise percentages.
- **Market Sentiment (`/sentiment`)** — Transparent 0–100 risk-appetite score derived from four equally weighted indicators: S&P 500 breadth, 1-day sector breadth, VIX volatility, and S&P 500 20-session momentum.
- **Financial News (`/news-page` and right rail)** — Deduplicated headlines combining public RSS feeds (`cnbc.com`, `marketwatch.com`, `federalreserve.gov`) with optional Marketaux results, topic filtering (`macro`, `equities`, `commodities`, `banks`), and keyword-based priority labels.
- **Themes & controls** — Persistent light/dark theme toggle (`marketv-theme` in `localStorage`) and per-page pause/resume updates toggle.
- **Truthful data states** — Explicit delayed, stale, loading, empty, rate-limited, and unavailable states across every panel.

## Technology stack

- **Backend:** Python 3.12, Flask 3.1, `psycopg2-binary`, `python-dotenv`, `gunicorn`
- **Database:** Neon PostgreSQL (production) / PostgreSQL (local)
- **Frontend:** Vanilla JavaScript (modular IIFEs), semantic HTML5, CSS custom properties, inline SVG charts
- **Hosting & CI/CD:** Vercel, GitHub Actions (CI, scheduled data snapshots, cache warming, interface checks)
- **Testing:** Python `unittest` (104 tests), Node.js built-in test runner (36 tests), syntax/compilation checks, `checks/interface.cjs`

## System architecture

```mermaid
flowchart LR
    Browser["Browser<br/>(Vanilla JS, SVG Charts, Dark/Light Theme)"]
    Vercel["Vercel Serverless<br/>(Flask app.py)"]
    Neon[("Neon PostgreSQL<br/>Watchlists · Calendar Fallback<br/>Shared Cache · Analytics")]
    Twelve["Twelve Data API<br/>(Batched Quotes & History)"]
    Feeds["Public RSS & Marketaux API<br/>(Financial Headlines)"]
    GHA["GitHub Actions<br/>(Scheduled Refresh Workflows)"]
    Branches["Data Branches<br/>calendar-data · earnings-data · sentiment-data"]

    Browser -->|"Pages & /api/*"| Vercel
    Vercel <-->|"Advisory-locked cache & state"| Neon
    Vercel -->|"Credit-budgeted requests"| Twelve
    Vercel -->|"TTL-cached headlines"| Feeds
    GHA -->|"Publish validated JSON snapshots"| Branches
    Vercel -->|"Read-only HTTPS fetch"| Branches
    GHA -->|"Warm default /api/history cache"| Vercel
```

Automated data workflows commit snapshots exclusively to `calendar-data`, `earnings-data`, and `sentiment-data`. `vercel.json` disables Git-triggered deployments on those branches so snapshot updates never trigger unnecessary rebuilds.

## Data providers and flow

| Feature | Provider / Source | Refresh mechanism |
|---|---|---|
| Quotes & charts | [Twelve Data](https://twelvedata.com/) (server-side, 22 supported symbols) | On-demand via Flask with shared PostgreSQL cache and rolling credit budget |
| Market news | Public RSS (`cnbc.com`, `marketwatch.com`, `federalreserve.gov`) + optional [Marketaux](https://www.marketaux.com/) | Server-side threaded fetch with deduplication and noise filtering |
| Economic calendar | [U.S. Bureau of Labor Statistics](https://www.bls.gov/schedule/news_release/) + FRED / Economy Facts / BEA / DOL / EIA / Fed | `.github/workflows/calendar.yml` → `calendar-data` branch (DB fallback) |
| Earnings calendar | Public U.S. earnings schedule parsed by `scripts/earnings.py` | `.github/workflows/earnings.yml` → `earnings-data` branch |
| Market sentiment | Stock Analysis (breadth & sectors), Cboe (VIX), FRED (VIX & S&P 500) | `.github/workflows/sentiment.yml` → `sentiment-data` branch |

## Caching and rate-limit management

`services/market_data.py` and `services/shared_cache.py` protect Twelve Data's free-tier limits (**8 credits/minute**, **800 credits/day**) across short-lived Vercel workers:

- **Cross-worker coordination:** PostgreSQL `marketv_provider_cache` table serialized per provider using transaction-scoped advisory locks (`pg_advisory_xact_lock`).
- **Batching:** Quote and intraday history requests batch up to **8 symbols** per upstream call.
- **TTLs and fallback:**
  - Quotes: **15-minute** fresh TTL, **6-hour** stale fallback.
  - Historical and intraday series: **6-hour** fresh TTL, **24-hour** stale fallback.
  - Failed refreshes are briefly cached to prevent thundering-herd retries.
  - Rate-limited history requests return HTTP `429` with `Retry-After: 61` and `Cache-Control: no-store`.
- **Cache warming:** `.github/workflows/chart-cache.yml` warms default daily, hourly, and intraday series three times daily through the live `/api/history` endpoints without bypassing the shared budget.

## Automated updates

All scheduled updates run on **GitHub Actions** with zero ChatGPT/OpenAI or paid AI runtime dependencies:

- **Economic Calendar (`.github/workflows/calendar.yml`):** Refreshes schedules daily and polls during official BLS/macro release windows (Eastern Time), publishing validated `calendar.json` snapshots to `calendar-data`.
- **Earnings Calendar (`.github/workflows/earnings.yml`):** Refreshes weekday/weekend U.S. earnings snapshots onto `earnings-data`.
- **Market Sentiment (`.github/workflows/sentiment.yml`):** Refreshes breadth, sector, VIX, and S&P 500 momentum indicators onto `sentiment-data` and archives up to 90 days of daily scores.
- **CI (`.github/workflows/ci.yml`):** Runs Python tests, Node tests, JS syntax checks, `compileall`, and `git diff --check` on every push and pull request.
- **Interface Checks (`.github/workflows/interface.yml`):** Automated interface and accessibility verification.

## Market sentiment methodology

`services/sentiment.py` computes a transparent **0–100** MarketV Fear & Greed score from four equally weighted components (25% each), clamped to `[0, 100]`:

- **S&P 500 breadth:** `100 × (advancing + flat / 2) / total`
- **U.S. sectors (1-day):** Share of 11 sectors positive (`1.0`) or flat (`0.5`)
- **VIX volatility:** `100 − 5 × (close − 10)`
- **S&P 500 momentum (20 sessions):** `50 + 5 × percent_change`

To prevent misleading readings, the composite score automatically pauses (`null`) whenever any indicator is missing or stale (older than 36 hours or observation date older than 5 days).

## Database architecture

Schema changes are managed as numbered SQL files under `migrations/` and applied with `scripts/migrate.py` using a PostgreSQL advisory lock and a `schema_migrations` tracking table:

- `001_create_visitor_watchlist.sql` — Visitor-scoped watchlist storage keyed by anonymous cookie ID.
- `002_create_economic_calendar.sql` — Economic calendar events and provider-state fallback storage.
- `marketv_provider_cache` (auto-initialized in `services/shared_cache.py`) — Shared JSONB cache state for Twelve Data budgeting across serverless workers.
- `ops/analytics.sql` — Optional first-party metrics tables (`marketv_counts`, `marketv_daily_ids`, `marketv_timings`) and reporting views (`marketv_overview`, `marketv_usage`, `marketv_api_performance`), with `PUBLIC` privileges revoked.

## Privacy-conscious analytics

`services/analytics.py` and `static/analytics.js` collect aggregate daily page/feature counts and route latency buckets without third-party trackers:

- Never records query parameters, request bodies, IP addresses, or raw visitor IDs.
- Daily unique-visitor deduplication hashes `date:visitor_id` with SHA-256 into `marketv_daily_ids` and purges prior days on insert.
- Honors `DNT: 1`, `Sec-GPC: 1`, the `marketv_no_metrics=1` opt-out cookie, and filters bots/headless user agents.

## Accessibility and responsive design

- Semantic HTML landmarks, ARIA live regions (`aria-live="polite"`), accessible SVG chart labels, and keyboard navigation across desktop and mobile menus.
- Persistent light and dark themes with contrast-checked tokens and `prefers-reduced-motion` support.
- Responsive three-column desktop layout collapsing cleanly to mobile viewports down to 320px–390px.
- External provider text is always inserted via `textContent`, and article/source URLs are validated as HTTP(S) in `static/safe-dom.js`.

## Local installation

### Prerequisites

- Python 3.12+
- PostgreSQL (or a free-tier Neon PostgreSQL database)
- Node.js 22+ (for JavaScript tests and syntax checks)

### Windows (PowerShell)

```powershell
git clone https://github.com/JDN099/market-dashboard.git
cd market-dashboard
python -m venv C:\Users\$env:USERNAME\.venvs\marketv
C:\Users\$env:USERNAME\.venvs\marketv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt tzdata
Copy-Item .env.example .env
```

*(Windows does not ship system IANA timezone files; `tzdata` is required locally for Python's `zoneinfo` module.)*

### macOS / Linux

```bash
git clone https://github.com/JDN099/market-dashboard.git
cd market-dashboard
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

### Run locally

Apply migrations and start Flask:

```bash
python scripts/migrate.py
python app.py
```

Open `http://127.0.0.1:5000/markets`.

## Environment variables

Copy `.env.example` to `.env` (untracked) and configure values for your environment. Never commit `.env` or share credentials.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Hosted PostgreSQL connection string (SSL required by default) |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Local PostgreSQL fallback when `DATABASE_URL` is unset |
| `DB_CONNECT_TIMEOUT`, `DB_SSLMODE` | Connection timeout and SSL mode overrides |
| `TWELVE_DATA_API_KEY` | Server-side API key for quotes and price history |
| `MARKETAUX_API_KEY` | Optional API key supplementing public RSS headlines |
| `MARKETAUX_DOMAINS` | Optional comma-separated news domain filter |
| `APP_ENV`, `FLASK_DEBUG`, `LOG_LEVEL` | Runtime environment, debug flag, and log verbosity |
| `TRUST_PROXY_HEADERS`, `VISITOR_COOKIE_SECURE` | Reverse-proxy HTTPS detection and cookie security flags |

## Testing

All automated tests use fixtures and mocks and do not require live provider credentials or production database access.

```bash
# Python tests (104 tests)
python -B -m unittest discover -s tests -p "test_*.py" -v

# JavaScript tests (36 tests)
node scripts/run_javascript_tests.cjs

# Python bytecode compilation & whitespace check
python -m compileall -q app.py services scripts tests
git diff --check
```

To check JavaScript syntax across `static/`:

- **Windows PowerShell:** `Get-ChildItem static -Filter *.js | ForEach-Object { node --check $_.FullName }`
- **macOS / Linux:** `find static -name "*.js" -print0 | xargs -0 -n1 node --check`

To validate migrations against a temporary PostgreSQL schema without touching application tables:

```bash
python scripts/validate_migrations.py
```

## Deployment

MarketV deploys to **Vercel** from the `main` branch. Configure the environment variables above in Vercel Project Settings (Production/Preview).

- `calendar-data`, `earnings-data`, and `sentiment-data` have Git deployments disabled in `vercel.json`.
- `/health` performs no database or external provider calls.
- Production visitor cookies are `HttpOnly`, `SameSite=Lax`, and `Secure`.

## Technical challenges and engineering solutions

- **Rate-limit preservation across serverless workers:** Solved with `services/shared_cache.py`, which stores provider cache state and rolling credit counters in PostgreSQL JSONB guarded by `pg_advisory_xact_lock`, preventing duplicate upstream calls during concurrent cold starts.
- **Zero-cost automated data pipelines:** Economic calendar, earnings, and sentiment datasets refresh on GitHub Actions schedules and publish static JSON to dedicated branches (`vercel.json` suppresses rebuilds), keeping live page reads fast and free of quote-API credits.
- **Safe third-party rendering:** News headlines, calendar metadata, and earnings rows come from external sources; `static/safe-dom.js` enforces `textContent` rendering and HTTP(S)-only URL validation across every module.
- **Graceful degradation:** Every provider adapter falls back to cached/stale data with visible freshness badges rather than crashing or substituting fabricated numbers.

## Known limitations

- Quotes are cached for at least 15 minutes and must be treated as delayed; stale fallbacks are labeled explicitly.
- `GLD` and `USO` are ETF proxies for gold and oil, not direct spot prices or futures contracts.
- Twelve Data free-tier quotas limit how many uncached symbols can refresh per minute.
- Anonymous watchlists are scoped to a browser cookie; they do not sync across devices or browsers and are cleared if cookies are removed.
- Forecast values on the Economic Calendar are only shown when supplied by upstream sources.

## Roadmap

- Authenticated user accounts with cross-device watchlist syncing
- Expanded historical sentiment archive as daily observations accumulate
- Additional official economic-data providers behind the existing calendar interface
- Expanded visual-regression and accessibility test coverage

## Educational and financial-data disclaimer

MarketV is an educational software engineering portfolio project. Displayed data may be delayed, stale, incomplete, or unavailable. Nothing in this repository or application constitutes financial advice, investment guidance, or a solicitation to buy or sell any security.

Market data provided by [Twelve Data](https://twelvedata.com/). Economic calendar schedule data sourced from the [U.S. Bureau of Labor Statistics](https://www.bls.gov/schedule/news_release/).
