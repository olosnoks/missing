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


def get_seeded_count(conn) -> int:
    cur = conn.execute("SELECT COUNT(*) FROM missing_person_cases")
    return cur.fetchone()[0]


def run_seed(settings: Settings) -> None:
    conn = get_connection(settings)
    init_db(conn)

    already_seeded = get_seeded_count(conn)
    pages_already_done = already_seeded // 10
    start_page = pages_already_done

    if start_page > 0:
        logger.info(
            "Found %s existing rows (~%s pages already done), resuming from page %s",
            already_seeded,
            pages_already_done,
            start_page,
        )

    session = build_session(settings)

    logger.info("Fetching initial listing page to detect last page number")
    first_html = fetch_text(session, settings.list_url, settings.request_timeout)
    last_page = get_last_listing_page_number(first_html)
    logger.info("Detected last listing page: %s", last_page)

    total_seen = 0
    total_inserted = 0
    base_delay = 1.0 / settings.list_rate_limit

    for page_number in range(start_page, last_page + 1):
        page_url = build_page_url(settings, page_number)

        if page_number == 0:
            html = first_html
        else:
            delay = base_delay + random.uniform(0.5, 2.0)
            if page_number % 15 == 0:
                pause = random.uniform(8.0, 15.0)
                logger.info("Taking break at page %s (%.1fs), resetting session", page_number, pause)
                time.sleep(pause)
                session.close()
                session = build_session(settings)
            else:
                time.sleep(delay)

            html = fetch_text(session, page_url, settings.request_timeout)

        cases = parse_listing_page(html, settings.base_url)
        logger.info("Seeding page %s -> parsed %s cases", page_number, len(cases))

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

    logger.info("Seed complete. Parsed rows=%s, upsert operations=%s", total_seen, total_inserted)