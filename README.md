# missinginms scraper

Dockerized Python scraper for the Mississippi Repository for Missing and Unidentified Persons.

This project builds and maintains a local SQLite database of case records published by the Mississippi Repository for Missing and Unidentified Persons at Mississippi State University. The scraper collects data from the public search listing and then enriches each record by visiting the associated case detail page. The live site currently exposes paginated search results at `/missing-persons-search` and individual case pages at `/case/{profile_number}`.

The scraper is designed for repeatable local execution, conservative network behavior, and resumable data collection. It runs entirely in Docker, writes to an embedded SQLite database, and keeps raw field capture so parser changes do not destroy source fidelity when the upstream site shifts structure.

---

## Contents

- [Overview](#overview)
- [How the target site works](#how-the-target-site-works)
- [Current project status](#current-project-status)
- [Features](#features)
- [Project layout](#project-layout)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Usage](#usage)
- [Database design](#database-design)
- [Scraper workflow](#scraper-workflow)
- [Parsing behavior](#parsing-behavior)
- [Operational guidance](#operational-guidance)
- [Troubleshooting](#troubleshooting)
- [Development notes](#development-notes)
- [Roadmap](#roadmap)

---

## Overview

The project runs in two primary phases:

1. **Seed**
   - Crawl the paginated search results.
   - Extract the base row for each case.
   - Insert or update:
     - `profile_number`
     - `full_name`
     - `profile_url`
     - `case_status`

2. **Hydrate**
   - Visit each individual case page.
   - Parse labeled fields from the profile.
   - Normalize key values where possible.
   - Persist both mapped fields and raw field capture for auditability and future parser improvements.

This separation is intentional. The seed phase gives you a fast, resumable inventory of the entire corpus, while hydrate performs the slower detail-page enrichment pass.
---

## How the target site works

The public search interface is hosted at:

- `https://www.missinginms.msstate.edu/missing-persons-search`

The detail pages are hosted at:

- `https://www.missinginms.msstate.edu/case/{profile_number}`

The listing is paginated and currently exposes page query parameters such as:

- `/missing-persons-search?page=0`
- `/missing-persons-search?page=1`

The live pagination currently includes a `Last` link pointing to `page=114`, which means the scraper must enumerate multiple listing pages rather than assume a single static result set.

Each search result card currently exposes:
- an `Open Profile` link,
- a `Profile #`,
- a `Name`,
- and a `Case Status` value such as `Missing`.

Important implementation detail: the listing page is **not** table-row based. Results are rendered as repeated content cards under article-style containers, so parsers built around `<tr>` extraction will fail against the live markup.

---

## Features

- Docker-based execution with no host Python dependency beyond Docker itself.
- SQLite local database; no separate database server required.
- Bind-mounted persistence for data and logs.
- Seed phase to collect canonical case identities.
- Hydrate phase to enrich existing rows from detail pages.
- Parser normalization for names, dates, and selected structured fields.
- Raw HTML and raw field retention to reduce re-scrape pain when parsing rules change.
- Conservative rate control and retry-ready configuration model.
- CLI-based operation for easy automation via cron, systemd timers, or scheduled CI jobs.

---

## Project layout

```text
missing/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env
├── README.md
└── scraper/
    ├── __init__.py
    ├── cli.py
    ├── config.py
    ├── db.py
    ├── hydrate.py
    ├── http.py
    ├── models.py
    ├── parsers.py
    ├── schema.sql
    └── seed.py
```

### File responsibilities

| Path | Purpose |
|---|---|
| `Dockerfile` | Builds the scraper image. |
| `docker-compose.yml` | Defines the runtime service, mounts, and command overrides. |
| `.env` | Runtime configuration for URLs, DB path, retry behavior, and rate limits. |
| `requirements.txt` | Python dependencies for scraping, parsing, and SQLite interaction. |
| `scraper/cli.py` | Command-line entry point for `seed`, `hydrate`, and combined runs. |
| `scraper/config.py` | Environment loading and typed runtime configuration. |
| `scraper/db.py` | SQLite connection management and DB write helpers. |
| `scraper/http.py` | HTTP client logic, retry/backoff behavior, and request policy. |
| `scraper/models.py` | Internal data models such as `SeedCase` and `HydratedCase`. |
| `scraper/parsers.py` | HTML parsing for listing pages and case detail pages. |
| `scraper/schema.sql` | Database schema bootstrap. |
| `scraper/seed.py` | Listing enumeration and base-case insertion logic. |
| `scraper/hydrate.py` | Detail-page scraping and row enrichment logic. |

---

## Requirements

### Minimum host requirements

- Docker Engine 24.x or newer recommended.
- Docker Compose plugin (`docker compose`) available.
- Internet connectivity to `www.missinginms.msstate.edu`.
- Sufficient local disk for:
  - SQLite database,
  - optional logs,
  - and any future exported artifacts.

### Tested operating model

This project is intended to run well on:
- Linux hosts,
- WSL2,
- macOS with Docker Desktop,
- and modern Windows systems with Docker Desktop installed.

No host Python virtual environment is required if you use the Docker workflow as documented.

---

## Quick start

### 1. Clone the repository

```bash
git clone <your-repo-url> missing
cd missing
```

### 2. Create required local directories

```bash
mkdir -p data logs
```

These directories are bind-mounted into the container so that the database and logs persist across runs.

### 3. Create or review `.env`

A typical starting point:

```env
BASE_URL=https://www.missinginms.msstate.edu
LIST_PATH=/missing-persons-search
DB_PATH=/app/data/missinginms.sqlite3

REQUEST_TIMEOUT=30
MAX_RETRIES=5
BACKOFF_BASE=1.5

LIST_RATE_LIMIT=4
DETAIL_RATE_LIMIT=4
CONCURRENCY=8

USER_AGENT=missinginms-scraper/1.0 (+local research use)
```

Start conservative. The site may tolerate more, but “allowed” and “wise” are not synonyms.

### 4. Build the container image

```bash
docker compose build
```

### 5. Run the seed phase

```bash
docker compose run --rm missing python -m scraper.cli seed
```

### 6. Run hydrate

```bash
docker compose run --rm missing python -m scraper.cli hydrate
```

### 7. Run both phases in sequence

```bash
docker compose run --rm missing python -m scraper.cli seed-and-hydrate
```

If everything is wired correctly, the SQLite file will appear at:

```text
./data/missinginms.sqlite3
```

That file corresponds to the in-container path:

```text
/app/data/missinginms.sqlite3
```

---

## Configuration

Runtime behavior is controlled through `.env`.

### Core settings

| Variable | Purpose |
|---|---|
| `BASE_URL` | Root URL for the target website. |
| `LIST_PATH` | Listing endpoint path, typically `/missing-persons-search`. |
| `DB_PATH` | SQLite database path inside the container. |
| `USER_AGENT` | Identifying user agent sent with requests. |

### Request tuning

| Variable | Purpose |
|---|---|
| `REQUEST_TIMEOUT` | Per-request timeout in seconds. |
| `MAX_RETRIES` | Retry count for transient failures. |
| `BACKOFF_BASE` | Backoff multiplier for retry delays. |
| `LIST_RATE_LIMIT` | Request pacing for listing-page fetches. |
| `DETAIL_RATE_LIMIT` | Request pacing for case-page fetches. |
| `CONCURRENCY` | Maximum concurrent request workers during hydration. |

### Recommended starting values

Use conservative defaults first:

```env
REQUEST_TIMEOUT=30
MAX_RETRIES=5
BACKOFF_BASE=1.5
LIST_RATE_LIMIT=3
DETAIL_RATE_LIMIT=3
CONCURRENCY=6
```

Once you confirm stable behavior, you can tune upward carefully. The target site publicly exposes a large paginated corpus, but a scraper should still behave like a grown-up and not like a benchmark tool with unresolved childhood trauma.

---

## Usage

### Build image

```bash
docker compose build
```

### Seed listing records

```bash
docker compose run --rm missing python -m scraper.cli seed
```

What this does:
- opens the listing entry point,
- determines the last page number from pagination,
- iterates through each listing page,
- extracts unique `profile_number` values and associated identity fields,
- inserts or updates the base rows in SQLite.

### Hydrate existing records

```bash
docker compose run --rm missing python -m scraper.cli hydrate
```

What this does:
- selects existing seeded rows from the database,
- fetches each `profile_url`,
- parses labeled fields from the detail page,
- updates the DB with enriched fields, raw field maps, raw HTML, and image URLs when available.

### Run both phases

```bash
docker compose run --rm missing python -m scraper.cli seed-and-hydrate
```

This is the standard full-run command for first-time population or full refresh.

### Open a shell inside the container

```bash
docker compose run --rm missing sh
```

Useful for:
- manual module testing,
- schema inspection,
- ad hoc Python execution,
- or checking mounted file paths.

### Inspect the SQLite database manually

If `sqlite3` is installed on the host:

```bash
sqlite3 ./data/missinginms.sqlite3
```

Example queries:

```sql
.tables
.schema missing_person_cases
SELECT COUNT(*) FROM missing_person_cases;
SELECT profile_number, full_name, case_status FROM missing_person_cases LIMIT 20;
```

If you prefer running SQLite from inside the container and your image includes it:

```bash
docker compose run --rm missing sqlite3 /app/data/missinginms.sqlite3
```

---

## Database design

### Primary table

Current primary table:

- `missing_person_cases`

This table is intended to store both seeded identity fields and hydrated case metadata.

### Base seeded fields

The seed phase inserts:

- `profile_number`
- `full_name`
- `profile_url`
- `case_status`

These values are directly represented on the public listing cards.

### Hydrated fields

The hydrate phase maps case-page labels into normalized columns where possible. Current parser mappings include fields such as:

- `case_status`
- `repository_status`
- `first_name`
- `middle_name`
- `last_name`
- `general_age`
- `sex`
- `race_ancestry`
- `eye_color`
- `hair_description`
- `clothing_description`
- `scars`
- `tattoos`
- `antemortem_trauma_prior_injuries`
- `other_information_description`
- `street`
- `city`
- `county`
- `state`
- `agency_contact`
- `agency_name`
- `agency_telephone`
- `date_missing`
- `date_last_seen`
- `date_received`
- `report_mp_obtained`
- `namus_entry`
- `ncic_entered`
- `ncic_report`
- `case_circumstances`
- `case_notes`

The parser also reconstructs `full_name` from first, middle, and last name components when available.

### Raw retention strategy

The project preserves source fidelity through additional retained values such as:

- raw field map,
- raw HTML,
- image URLs,
- derived primary image URL,
- additional image URLs.

This matters because public-facing Drupal content tends to drift over time. Keeping raw capture reduces the need to re-fetch everything every time the site changes a label or class name.

### Planned related tables

These are either planned or likely next-stage expansions:

- `case_images`
- `scrape_runs`
- `fetch_failures`
- `field_audit` or parser diagnostics tables

---

## Scraper workflow

### Phase 1: seed

The seed phase begins at the public search page and inspects pagination. The live site currently shows pages beginning at `page=0` and a `Last` link that currently targets `page=114`, so enumeration cannot stop at the first page.

The parser extracts:
- profile URL,
- profile number,
- display name,
- case status.

Each result card currently presents `Profile #`, `Name`, and `Case Status` as distinct visible values on the page, making it possible to build the initial inventory without visiting every detail page first.

### Phase 2: hydrate

The hydrate phase visits `/case/{profile_number}` for each existing seeded row. The parser inspects Drupal-style `.field` blocks, reads `.field__label` and `.field__item` values, maps known labels to normalized field names, and stores unmapped raw data alongside structured values.

### Normalization behavior

Current normalization logic includes:

- whitespace normalization,
- ISO date conversion where parsing succeeds,
- full-name reconstruction,
- image URL collection,
- coordinate extraction from map text when present.

Dates are normalized to `YYYY-MM-DD` when parseable; otherwise the original string is preserved rather than discarded.

---

## Parsing behavior

### Listing parser reality

The listing parser was updated to reflect the live site structure. Search results are currently rendered as repeated card-like entries, not table rows, and links to the same profile appear multiple times within a single result card, including:
- `Open Profile`,
- profile number,
- first name,
- and last name.

That means a reliable listing parser must:
- deduplicate repeated `/case/{id}` links within a result card,
- derive the canonical profile number from the URL,
- ignore “Open Profile” text,
- and stitch together name fragments when necessary.

### Case parser reality

The case parser assumes a Drupal-style field layout and extracts data from repeated `.field` containers with label/value sub-elements. This is more resilient than scraping raw text by position and gives the project a fighting chance when the site changes presentation but keeps semantic field wrappers.

### Image extraction

The parser currently collects image URLs by inspecting `<img src>` values and keeping URLs that appear to resolve to Drupal-managed file paths such as `/files/` or derived style assets. This keeps image capture selective rather than pulling in every decorative site asset.

---

## Operational guidance

### Run order

For a first-time scrape:

```bash
docker compose build
docker compose run --rm missing python -m scraper.cli seed
docker compose run --rm missing python -m scraper.cli hydrate
```

For recurring updates:

```bash
docker compose run --rm missing python -m scraper.cli seed-and-hydrate
```

### Safe tuning strategy

Do this in order:

1. Start with low list and detail rates.
2. Confirm successful completion.
3. Check for HTTP errors, timeouts, and parser misses.
4. Increase concurrency gradually.
5. Re-run on a partial subset if you add aggressive parallelism.

### Logging

If your compose file mounts `./logs:/app/logs`, keep it. Logs are cheap, regret is expensive.

A useful next enhancement is structured JSON logging so failures can be grouped by:
- HTTP status,
- URL,
- phase,
- retry count,
- and parser outcome.

### Scheduling

Once stable, this project is well-suited for:
- `cron`,
- a systemd timer,
- or a scheduled CI pipeline on a private runner.

Example cron entry:

```cron
0 2 * * * cd /path/to/missing && docker compose run --rm missing python -m scraper.cli seed-and-hydrate >> ./logs/cron.log 2>&1
```

---

## Troubleshooting

### Build fails

Run:

```bash
docker compose build --no-cache
```

If dependency resolution fails, verify:
- network access,
- `requirements.txt`,
- and your Docker installation.

### Database file not created

Check:
- `DB_PATH` in `.env`,
- that `./data` exists,
- that the bind mount path is correct,
- and that the container user can write to the mounted directory.

### Seed returns zero rows

Likely causes:
- the listing parser is outdated,
- the site changed markup,
- requests are failing silently,
- or your scraper is still using old row-based assumptions.

Confirm the live listing still exposes `Profile #`, `Name`, and `Case Status` blocks on the search page.

### Hydrate runs but fields are sparse

Likely causes:
- case-page selectors no longer match the field structure,
- labels changed,
- the site is serving alternate markup,
- or the parser is only mapping a subset of fields.

Because raw field capture is preserved, inspect the raw field map before rewriting the whole parser. Do not debug blind like it’s 2009.

### 403 or throttling behavior

Reduce:
- `LIST_RATE_LIMIT`
- `DETAIL_RATE_LIMIT`
- `CONCURRENCY`

Then retry with backoff enabled.

Even if the site can technically tolerate high request velocity, your first duty is stable ingestion, not speedrun glory.

### Name parsing looks odd

The site may expose names as multiple links within the same result card, which can lead to partial or duplicated name capture if parser logic is too naive. The current parser intentionally ignores:
- `Open Profile`,
- bare numeric profile text,
- and known status values,
while joining remaining linked name fragments into a canonical full name.

---

## Development notes

### Parser maintenance principle

The parser is built around **semantic extraction first**, not brittle positional scraping.

That means:
- use profile URLs as the canonical case identifier,
- use visible labels for detail-page extraction,
- preserve raw capture,
- and only normalize when doing so does not destroy source information.

### Why raw retention matters

This project is scraping a public content system, not a stable API. Public content systems drift:
- labels get renamed,
- classes get shuffled,
- field wrappers change,
- and images move behind style paths.

If you do not retain raw field maps and raw HTML, every parser improvement becomes a forced re-crawl. That is bad engineering and worse operations.

### Suggested next engineering steps

- Add unit tests for:
  - listing parsing,
  - case parsing,
  - date normalization,
  - profile number extraction.
- Add a `scrape_runs` table.
- Add per-request failure tracking.
- Split images into a related table.
- Add resume/skip logic for previously hydrated rows.
- Add export commands for CSV or JSON snapshots.
- Add structured logging.

---

## Roadmap

### Completed or in progress

- [x] Dockerized runtime
- [x] Environment-driven configuration
- [x] SQLite persistence
- [x] Seed phase
- [x] Hydrate phase
- [x] Listing parser updated for live card-based markup
- [x] Case parser based on Drupal field labels
- [x] Date normalization
- [x] Raw field retention
- [x] Image URL extraction

### Next likely milestones

- [ ] `case_images` table
- [ ] `scrape_runs` table
- [ ] structured logging
- [ ] parser test fixtures
- [ ] selective re-hydration logic
- [ ] CLI export helpers
- [ ] failure retry queue
- [ ] optional diffing of changed records

---

## Example operator workflow

### First-time setup

```bash
git clone <your-repo-url> missing
cd missing
mkdir -p data logs
cp .env.example .env  # if present
docker compose build
docker compose run --rm missing python -m scraper.cli seed
docker compose run --rm missing python -m scraper.cli hydrate
```

### Regular update run

```bash
cd /path/to/missing
docker compose run --rm missing python -m scraper.cli seed-and-hydrate
```

### Verify results

```bash
sqlite3 ./data/missinginms.sqlite3 "SELECT COUNT(*) FROM missing_person_cases;"
sqlite3 ./data/missinginms.sqlite3 "SELECT profile_number, full_name, case_status FROM missing_person_cases ORDER BY profile_number DESC LIMIT 20;"
```

---

## Legal and operational note

This project is intended to collect publicly exposed data from a public website into a local research database. Operators should review the target site's terms, public access expectations, and any relevant policy constraints before large-scale or recurring scraping. The public site currently exposes searchable case listings and direct case profile URLs, which makes collection technically feasible, but technical feasibility is not the same thing as permission policy.