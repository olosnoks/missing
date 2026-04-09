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

The project runs in two primary phases plus an optional export step:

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

3. **Export**
   - Export all hydrated case records to a CSV file.
   - Null values are replaced with empty strings for clean spreadsheet import.
   - Output is UTF-8 with BOM so Word and Excel render special characters correctly.

This separation is intentional. The seed phase gives you a fast, resumable inventory of the entire corpus, while hydrate performs the slower detail-page enrichment pass. Export is a one-shot operation that can be run at any time after seeding or hydrating.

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
- CSV export for use in Excel, Word, or any spreadsheet tool.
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
| `scraper/cli.py` | Command-line entry point for `seed`, `hydrate`, `export`, and combined runs. |
| `scraper/config.py` | Environment loading and typed runtime configuration. |
| `scraper/db.py` | SQLite connection management, DB write helpers, and CSV export logic. |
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
- Approximately **50 MB of RAM** allocated to the Docker container during scraping. The scraper is intentionally single-threaded and sequential during hydration so memory usage stays low and predictable.
- Sufficient local disk for:
  - SQLite database (roughly 200–400 MB fully hydrated with raw HTML retained),
  - optional logs,
  - and exported CSV artifacts.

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

Start conservative. The site may tolerate more, but "allowed" and "wise" are not synonyms.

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

### 8. Export to CSV

```bash
docker compose run --rm missing python -m scraper.cli export
```

The CSV file will be written to:

```text
./data/missing_persons.csv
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

Hydrate is resumable. If the run is interrupted, restarting it will skip already-hydrated rows and continue from where it left off.

### Run both phases

```bash
docker compose run --rm missing python -m scraper.cli seed-and-hydrate
```

This is the standard full-run command for first-time population or full refresh.

### Export to CSV

```bash
docker compose run --rm missing python -m scraper.cli export
```

What this does:
- reads all rows from `missing_person_cases`,
- replaces all NULL values with empty strings,
- strips leading and trailing whitespace from all fields,
- sorts results alphabetically by last name then first name,
- writes the output to `/app/data/missing_persons.csv` which maps to `./data/missing_persons.csv` on the host.

The CSV uses UTF-8 encoding with a byte order mark (BOM) so that Excel and Word on both Windows and macOS open it without character encoding issues.

To specify a custom output path:

```bash
docker compose run --rm missing python -m scraper.cli export --output /app/data/my_export.csv
```

#### Exported columns

| Column | Description |
|---|---|
| `profile_number` | Unique case identifier. |
| `full_name` | Reconstructed full name. |
| `first_name` | First name. |
| `middle_name` | Middle name. |
| `last_name` | Last name. |
| `case_status` | Current case status, e.g. Missing. |
| `repository_status` | Repository open/closed status. |
| `general_age` | Age category, e.g. Adult, Teen, Child. |
| `sex` | Sex of the missing person. |
| `race_ancestry` | Race or ancestry as listed. |
| `eye_color` | Eye color. |
| `hair_description` | Hair description. |
| `date_missing` | Date reported missing. |
| `date_last_seen` | Date last seen. |
| `city` | City where person went missing. |
| `county` | County where person went missing. |
| `state` | State. |
| `agency_name` | Investigating agency name. |
| `agency_telephone` | Agency contact telephone. |
| `agency_contact` | Agency contact person. |
| `case_circumstances` | Narrative circumstances of disappearance. |
| `profile_url` | Direct link to the full case profile. |

#### Importing the CSV into Excel or Word

**Excel:**
Open Excel, go to **Data → From Text/CSV**, select `missing_persons.csv`, and click Load. Excel will detect column headers automatically.

**Word:**
Open Word, go to **Insert → Table → Convert Text to Table**, or simply open the CSV file directly from File → Open and Word will prompt you to parse it as a delimited file.

**Numbers (iPad/Mac):**
Open the Files app, tap the CSV file, and Numbers will import it automatically with columns detected.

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
