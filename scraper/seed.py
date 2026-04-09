from __future__ import annotations

import logging
import random
import time
from urllib.parse import urlencode

from scraper.config import Settings
from scraper.db import get_connection, init_db, seed_case
from scraper.http import build_session, fetch_text
from scraper.parsers import get_last_listing_page_number, parse_listing_page


logger = logging.getLogger(__name__)


def build_page_url(settings: Settings, page_number: int) -> str:
    if page_number <= 0:
        return settings.list_url
    return f"{settings.list_url}?{urlencode({'page': page_number})}"


def run_seed(settings: Settings, resume: bool = True) -> None:
    conn = get_connection(settings)
    init_db(conn)

    session = build_session(settings)

    logger.info("Fetching initial listing page: %s", settings.list_url)
    first_html = fetch_text(session, settings.list_url, settings.request_timeout)

    last_page = get_last_listing_page_number(first_html)
    logger.info("Detected last listing page: %s", last_page)

    total_seen = 0
    total_inserted = 0
    base_delay = 1.0 / settings.list_rate_limit

    for page_number in range(0, last_page + 1):
        page_url = build_page_url(settings, page_number)

        if page_number == 0:
            html = first_html
        else:
            # jitter: base delay + random extra 0.5-2.0s
            delay = base_delay + random.uniform(0.5, 2.0)

            # every 20 pages, take a longer break and reset the session
            if page_number % 20 == 0:
                longer_pause = random.uniform(5.0, 10.0)
                logger.info(
                    "Taking a longer break at page %s (%.1fs) and resetting session",
                    page_number,
                    longer_pause,
                )
                time.sleep(longer_pause)
                session.close()
                session = build_session(settings)
            else:
                time.sleep(delay)

            html = fetch_text(session, page_url, settings.request_timeout)

        cases = parse_listing_page(html, settings.base_url)
        logger.info("Seeding page %s -> parsed %s cases", page_number, len(cases))

        if resume and cases:
            profile_numbers = [c.profile_number for c in cases]
            placeholders = ",".join("?" * len(profile_numbers))
            cur = conn.execute(
                f"SELECT COUNT(*) FROM missing_person_cases WHERE profile_number IN ({placeholders})",
                profile_numbers,
            )
            existing_count = cur.fetchone()[0]
            if existing_count == len(cases):
                logger.info("Page %s already fully seeded, skipping upserts.", page_number)
                total_seen += len(cases)
                continue

        for case in cases:
            seed_case(
                conn,
                profile_number=case.profile_number,
                full_name=case.full_name,
                profile_url=case.profile_url,
                case_status=case.case_status,
            )
            total_inserted += 1

        total_seen += len(cases)

    logger.info(
        "Seed complete. Parsed rows=%s, upsert operations=%s",
        total_seen,
        total_inserted,
    )