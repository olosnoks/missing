from __future__ import annotations

import asyncio
import logging
import random

import aiohttp

from scraper.config import Settings
from scraper.db import (
    get_connection,
    get_unhydrated_cases,
    replace_case_images,
    update_case_details,
)
from scraper.http import AsyncHttpClient
from scraper.parsers import parse_case_page


logger = logging.getLogger(__name__)


async def _hydrate_one(
    client: AsyncHttpClient,
    profile_number: int,
    profile_url: str,
    full_name: str | None,
) -> tuple[int, str, object | None, Exception | None]:
    try:
        html = await client.get_text(profile_url)
        parsed = parse_case_page(html, profile_url=profile_url, base_url=client.settings.base_url)
        logger.info("Hydrated %s (%s)", profile_number, full_name or "unknown")
        return profile_number, profile_url, parsed, None
    except Exception as exc:
        logger.error("Failed hydrating %s (%s): %s", profile_number, profile_url, exc)
        return profile_number, profile_url, None, exc


async def _run_hydrate_async(settings: Settings, limit: int | None = None) -> None:
    conn = get_connection(settings)
    rows = get_unhydrated_cases(conn, limit=limit)

    if not rows:
        logger.info("No unhydrated cases found.")
        return

    logger.info("Hydrating %s case pages", len(rows))

    success_count = 0
    error_count = 0

    async with AsyncHttpClient(settings, rate_limit=settings.detail_rate_limit) as client:
        for idx, row in enumerate(rows):
            profile_number = row["profile_number"]
            profile_url = row["profile_url"]
            full_name = row["full_name"]

            # jitter delay between every request
            if idx > 0:
                delay = random.uniform(1.0, 3.0)
                await asyncio.sleep(delay)

            # longer pause every 20 requests
            if idx > 0 and idx % 20 == 0:
                pause = random.uniform(8.0, 15.0)
                logger.info(
                    "Pausing %.1fs at case %s/%s to avoid rate limiting",
                    pause,
                    idx,
                    len(rows),
                )
                await asyncio.sleep(pause)

            profile_number, profile_url, parsed, error = await _hydrate_one(
                client,
                profile_number=profile_number,
                profile_url=profile_url,
                full_name=full_name,
            )

            if error is not None or parsed is None:
                error_count += 1
                continue

            update_case_details(
                conn,
                profile_number=profile_number,
                fields=parsed.fields,
                raw_field_map=parsed.raw_field_map,
                raw_html=parsed.raw_html,
            )

            replace_case_images(
                conn,
                profile_number=profile_number,
                image_urls=parsed.image_urls,
            )

            success_count += 1

    logger.info("Hydrate complete. success=%s error=%s", success_count, error_count)


def run_hydrate(settings: Settings, limit: int | None = None) -> None:
    asyncio.run(_run_hydrate_async(settings, limit=limit))