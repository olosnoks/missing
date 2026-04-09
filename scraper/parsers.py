from __future__ import annotations

import re
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup
from dateutil import parser as date_parser

from scraper.models import HydratedCase, SeedCase


_FIELD_MAP = {
    "Case Status": "case_status",
    "Repository Status": "repository_status",
    "First Name": "first_name",
    "Middle Name": "middle_name",
    "Last Name": "last_name",
    "General Age": "general_age",
    "Sex": "sex",
    "Race / Ancestry": "race_ancestry",
    "Eye Color": "eye_color",
    "Hair / Hair Color": "hair_description",
    "Clothing Description": "clothing_description",
    "Scars": "scars",
    "Tattoos": "tattoos",
    "Antemortem Trauma / Prior Injuries": "antemortem_trauma_prior_injuries",
    "Other Information Description": "other_information_description",
    "Street": "street",
    "City": "city",
    "County": "county",
    "State": "state",
    "Agency Contact": "agency_contact",
    "Agency Name": "agency_name",
    "Agency Telephone": "agency_telephone",
    "Date Missing/Date Last Seen": "date_missing",
    "Date Last Seen": "date_last_seen",
    "Date Received": "date_received",
    "Report MP Obtained": "report_mp_obtained",
    "NAMUS Entry": "namus_entry",
    "NCIC Entered": "ncic_entered",
    "NCIC Report": "ncic_report",
    "Case Circumstances": "case_circumstances",
    "Case Notes": "case_notes",
}


def normalize_space(value: str | None) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or None


def normalize_date(value: str | None) -> str | None:
    value = normalize_space(value)
    if not value:
        return None
    try:
        return date_parser.parse(value).date().isoformat()
    except Exception:
        return value


def extract_profile_number_from_url(url: str) -> int:
    match = re.search(r"/case/(\d+)", url)
    if not match:
        raise ValueError(f"Could not extract profile number from URL: {url}")
    return int(match.group(1))


def parse_listing_page(html: str, base_url: str) -> list[SeedCase]:
    soup = BeautifulSoup(html, "lxml")
    seen: set[int] = set()
    cases: list[SeedCase] = []

    rows = soup.select("div.views-row article.search_item.term_search_item")
    if not rows:
        rows = soup.select("article.search_item.term_search_item")

    for row in rows:
        profile_link = row.select_one('a[href*="/case/"]')
        if not profile_link:
            continue

        href = profile_link.get("href")
        if not href:
            continue

        profile_url = urljoin(base_url, href)

        try:
            profile_number = extract_profile_number_from_url(profile_url)
        except ValueError:
            continue

        if profile_number in seen:
            continue

        case_status = None
        full_name = None

        text_candidates = []
        for p in row.select("p"):
            text = normalize_space(p.get_text(" ", strip=True))
            if text:
                text_candidates.append(text)

        for text in text_candidates:
            if text == str(profile_number):
                continue

            if text in {"Missing", "Located", "Unidentified", "Closed", "Open"}:
                case_status = text
                continue

            if re.search(r"[A-Za-z]", text) and text not in {"Open Profile"}:
                full_name = text
                break

        if not full_name:
            name_links = []
            for a in row.select('a[href*="/case/"]'):
                text = normalize_space(a.get_text(" ", strip=True))
                if not text:
                    continue
                if text in {"Open Profile", str(profile_number)}:
                    continue
                if text in {"Missing", "Located", "Unidentified", "Closed", "Open"}:
                    continue
                if re.fullmatch(r"\d+", text):
                    continue
                name_links.append(text)

            if name_links:
                full_name = " ".join(name_links)

        if not full_name:
            row_text = normalize_space(row.get_text(" ", strip=True)) or ""
            match = re.search(
                rf"\b{profile_number}\b\s+([A-Za-z][A-Za-z'’.\- ]+?)\s+(Missing|Located|Unidentified|Closed|Open)\b",
                row_text,
            )
            if match:
                full_name = normalize_space(match.group(1))
                case_status = case_status or match.group(2)

        if not full_name:
            continue

        seen.add(profile_number)
        cases.append(
            SeedCase(
                profile_number=profile_number,
                full_name=full_name,
                profile_url=profile_url,
                case_status=case_status,
            )
        )

    return cases


def get_last_listing_page_number(html: str) -> int:
    soup = BeautifulSoup(html, "lxml")
    max_page = 0

    for link in soup.select('a[href*="page="]'):
        href = link.get("href", "")
        parsed = urlparse(href)
        query = parse_qs(parsed.query)

        if "page" in query:
            try:
                max_page = max(max_page, int(query["page"][0]))
            except (ValueError, TypeError):
                pass

        text = normalize_space(link.get_text(" ", strip=True))
        if text and text.isdigit():
            max_page = max(max_page, int(text))

    return max_page


def parse_case_page(html: str, profile_url: str, base_url: str) -> HydratedCase:
    soup = BeautifulSoup(html, "lxml")
    profile_number = extract_profile_number_from_url(profile_url)

    raw_field_map: dict[str, str] = {}
    fields: dict[str, object] = {}

    for field in soup.select(".field"):
        label_el = field.select_one(".field__label")
        if not label_el:
            continue

        label = normalize_space(label_el.get_text(" ", strip=True))
        if not label:
            continue

        item_els = field.select(".field__item")
        if item_els:
            value = " | ".join(
                filter(
                    None,
                    [normalize_space(item.get_text(" ", strip=True)) for item in item_els],
                )
            )
        else:
            value = normalize_space(field.get_text(" ", strip=True))

        if value is None:
            value = ""

        value = value.replace(label, "", 1).strip(" :")
        raw_field_map[label] = value

        mapped = _FIELD_MAP.get(label)
        if mapped:
            fields[mapped] = value

    first_name = normalize_space(fields.get("first_name"))
    middle_name = normalize_space(fields.get("middle_name"))
    last_name = normalize_space(fields.get("last_name"))

    full_name = " ".join([p for p in [first_name, middle_name, last_name] if p])
    if full_name:
        fields["full_name"] = full_name

    fields["date_missing"] = normalize_date(fields.get("date_missing"))
    fields["date_last_seen"] = normalize_date(fields.get("date_last_seen"))
    fields["date_received"] = normalize_date(fields.get("date_received"))

    map_value = raw_field_map.get("Map")
    if map_value:
        match = re.search(r"(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)", map_value)
        if match:
            fields["latitude"] = float(match.group(1))
            fields["longitude"] = float(match.group(2))

    image_urls: list[str] = []
    for img in soup.select("img[src]"):
        src = img.get("src")
        if not src:
            continue
        abs_url = urljoin(base_url, src)
        if "/files/" in abs_url or "/styles/" in abs_url:
            image_urls.append(abs_url)

    deduped_images = list(dict.fromkeys(image_urls))
    if deduped_images:
        fields["primary_image_url"] = deduped_images[0]
        fields["additional_image_urls"] = deduped_images[1:]

    return HydratedCase(
        profile_number=profile_number,
        fields=fields,
        raw_field_map=raw_field_map,
        raw_html=html,
        image_urls=deduped_images,
    )