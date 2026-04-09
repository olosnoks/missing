from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
import requests
from aiolimiter import AsyncLimiter
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from scraper.config import Settings


def build_headers(settings: Settings) -> dict[str, str]:
    return {
        "User-Agent": settings.user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "keep-alive",
    }


def build_session(settings: Settings) -> requests.Session:
    retry = Retry(
        total=settings.max_retries,
        read=settings.max_retries,
        connect=settings.max_retries,
        backoff_factor=settings.backoff_base,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
        raise_on_status=False,
    )

    adapter = HTTPAdapter(max_retries=retry)

    session = requests.Session()
    session.headers.update(build_headers(settings))
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def fetch_text(session: requests.Session, url: str, timeout: int) -> str:
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.text


class AsyncHttpClient:
    def __init__(self, settings: Settings, rate_limit: int):
        self.settings = settings
        self.rate_limit = rate_limit
        self.limiter = AsyncLimiter(rate_limit, 1.0)
        self.timeout = aiohttp.ClientTimeout(total=settings.request_timeout)
        self.connector = aiohttp.TCPConnector(limit=settings.concurrency)
        self.session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> "AsyncHttpClient":
        self.session = aiohttp.ClientSession(
            timeout=self.timeout,
            connector=self.connector,
            headers=build_headers(self.settings),
        )
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self.session is not None:
            await self.session.close()

    async def get_text(self, url: str) -> str:
        if self.session is None:
            raise RuntimeError("AsyncHttpClient session is not initialized")

        last_error: Exception | None = None

        for attempt in range(1, self.settings.max_retries + 1):
            try:
                async with self.limiter:
                    async with self.session.get(url) as response:
                        if response.status in {429, 500, 502, 503, 504}:
                            text = await response.text()
                            raise aiohttp.ClientResponseError(
                                request_info=response.request_info,
                                history=response.history,
                                status=response.status,
                                message=text[:500],
                                headers=response.headers,
                            )

                        response.raise_for_status()
                        return await response.text()

            except (
                aiohttp.ClientError,
                asyncio.TimeoutError,
            ) as exc:
                last_error = exc
                if attempt >= self.settings.max_retries:
                    break
                await asyncio.sleep(self.settings.backoff_base ** attempt)

        if last_error is not None:
            raise last_error

        raise RuntimeError(f"Failed to fetch URL: {url}")


async def fetch_many(
    client: AsyncHttpClient,
    urls: list[str],
) -> list[tuple[str, str | None, Exception | None]]:
    async def worker(url: str) -> tuple[str, str | None, Exception | None]:
        try:
            html = await client.get_text(url)
            return url, html, None
        except Exception as exc:
            return url, None, exc

    tasks = [worker(url) for url in urls]
    return await asyncio.gather(*tasks)