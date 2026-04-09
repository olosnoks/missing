from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from scraper.config import Settings


def get_connection(settings: Settings) -> sqlite3.Connection:
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=DELETE;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db(conn: sqlite3.Connection, schema_path: Path | None = None) -> None:
    if schema_path is None:
        schema_path = Path(__file__).with_name("schema.sql")

    sql = schema_path.read_text(encoding="utf-8")
    conn.executescript(sql)
    conn.commit()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)


def seed_case(
    conn: sqlite3.Connection,
    *,
    profile_number: int,
    full_name: str,
    profile_url: str,
    case_status: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO missing_person_cases (
            profile_number,
            full_name,
            profile_url,
            case_status,
            scraped_at,
            updated_at
        )
        VALUES (
            :profile_number,
            :full_name,
            :profile_url,
            :case_status,
            CURRENT_TIMESTAMP,
            CURRENT_TIMESTAMP
        )
        ON CONFLICT(profile_number) DO UPDATE SET
            full_name = excluded.full_name,
            profile_url = excluded.profile_url,
            case_status = COALESCE(excluded.case_status, missing_person_cases.case_status),
            updated_at = CURRENT_TIMESTAMP
        """,
        {
            "profile_number": profile_number,
            "full_name": full_name,
            "profile_url": profile_url,
            "case_status": case_status,
        },
    )
    conn.commit()


def update_case_details(
    conn: sqlite3.Connection,
    *,
    profile_number: int,
    fields: dict[str, Any],
    raw_field_map: dict[str, Any] | None = None,
    raw_html: str | None = None,
) -> None:
    payload = {
        "profile_number": profile_number,
        "case_status": fields.get("case_status"),
        "repository_status": fields.get("repository_status"),
        "first_name": fields.get("first_name"),
        "middle_name": fields.get("middle_name"),
        "last_name": fields.get("last_name"),
        "full_name": fields.get("full_name"),
        "general_age": fields.get("general_age"),
        "sex": fields.get("sex"),
        "race_ancestry": fields.get("race_ancestry"),
        "eye_color": fields.get("eye_color"),
        "hair_description": fields.get("hair_description"),
        "clothing_description": fields.get("clothing_description"),
        "scars": fields.get("scars"),
        "tattoos": fields.get("tattoos"),
        "antemortem_trauma_prior_injuries": fields.get("antemortem_trauma_prior_injuries"),
        "other_information_description": fields.get("other_information_description"),
        "street": fields.get("street"),
        "city": fields.get("city"),
        "county": fields.get("county"),
        "state": fields.get("state"),
        "latitude": fields.get("latitude"),
        "longitude": fields.get("longitude"),
        "agency_contact": fields.get("agency_contact"),
        "agency_name": fields.get("agency_name"),
        "agency_telephone": fields.get("agency_telephone"),
        "date_missing": fields.get("date_missing"),
        "date_last_seen": fields.get("date_last_seen"),
        "date_received": fields.get("date_received"),
        "report_mp_obtained": fields.get("report_mp_obtained"),
        "namus_entry": fields.get("namus_entry"),
        "ncic_entered": fields.get("ncic_entered"),
        "ncic_report": fields.get("ncic_report"),
        "case_circumstances": fields.get("case_circumstances"),
        "case_notes": fields.get("case_notes"),
        "primary_image_url": fields.get("primary_image_url"),
        "additional_image_urls_json": json.dumps(fields.get("additional_image_urls", [])),
        "raw_field_json": json.dumps(raw_field_map or {}, ensure_ascii=False),
        "raw_html": raw_html,
        "profile_number_where": profile_number,
    }

    conn.execute(
        """
        UPDATE missing_person_cases
        SET
            case_status = COALESCE(:case_status, case_status),
            repository_status = :repository_status,
            first_name = :first_name,
            middle_name = :middle_name,
            last_name = :last_name,
            full_name = COALESCE(:full_name, full_name),
            general_age = :general_age,
            sex = :sex,
            race_ancestry = :race_ancestry,
            eye_color = :eye_color,
            hair_description = :hair_description,
            clothing_description = :clothing_description,
            scars = :scars,
            tattoos = :tattoos,
            antemortem_trauma_prior_injuries = :antemortem_trauma_prior_injuries,
            other_information_description = :other_information_description,
            street = :street,
            city = :city,
            county = :county,
            state = :state,
            latitude = :latitude,
            longitude = :longitude,
            agency_contact = :agency_contact,
            agency_name = :agency_name,
            agency_telephone = :agency_telephone,
            date_missing = :date_missing,
            date_last_seen = :date_last_seen,
            date_received = :date_received,
            report_mp_obtained = :report_mp_obtained,
            namus_entry = :namus_entry,
            ncic_entered = :ncic_entered,
            ncic_report = :ncic_report,
            case_circumstances = :case_circumstances,
            case_notes = :case_notes,
            primary_image_url = :primary_image_url,
            additional_image_urls_json = :additional_image_urls_json,
            raw_field_json = :raw_field_json,
            raw_html = :raw_html,
            scraped_at = CURRENT_TIMESTAMP,
            updated_at = CURRENT_TIMESTAMP
        WHERE profile_number = :profile_number_where
        """,
        payload,
    )
    conn.commit()


def replace_case_images(
    conn: sqlite3.Connection,
    profile_number: int,
    image_urls: Iterable[str],
) -> None:
    conn.execute("DELETE FROM case_images WHERE profile_number = ?", (profile_number,))
    rows = [
        (profile_number, url, "additional" if idx > 0 else "primary", idx)
        for idx, url in enumerate(dict.fromkeys(image_urls))
        if url
    ]
    if rows:
        conn.executemany(
            """
            INSERT INTO case_images (
                profile_number,
                image_url,
                image_role,
                sort_order
            ) VALUES (?, ?, ?, ?)
            """,
            rows,
        )
    conn.commit()


def get_unhydrated_cases(conn: sqlite3.Connection, limit: int | None = None) -> list[sqlite3.Row]:
    sql = """
    SELECT profile_number, profile_url, full_name
    FROM missing_person_cases
    WHERE raw_field_json IS NULL OR raw_field_json = ''
    ORDER BY profile_number ASC
    """
    params: tuple[Any, ...] = ()
    if limit is not None:
        sql += " LIMIT ?"
        params = (limit,)
    cur = conn.execute(sql, params)
    return cur.fetchall()


def get_case_by_profile_number(conn: sqlite3.Connection, profile_number: int) -> sqlite3.Row | None:
    cur = conn.execute(
        "SELECT * FROM missing_person_cases WHERE profile_number = ?",
        (profile_number,),
    )
    return cur.fetchone()


def export_to_csv(conn: sqlite3.Connection, output_path: Path) -> int:
    cur = conn.execute("""
        SELECT
            profile_number,
            full_name,
            first_name,
            middle_name,
            last_name,
            case_status,
            repository_status,
            general_age,
            sex,
            race_ancestry,
            eye_color,
            hair_description,
            clothing_description,
            scars,
            tattoos,
            antemortem_trauma_prior_injuries,
            other_information_description,
            date_missing,
            date_last_seen,
            date_received,
            street,
            city,
            county,
            state,
            latitude,
            longitude,
            agency_name,
            agency_telephone,
            agency_contact,
            report_mp_obtained,
            namus_entry,
            ncic_entered,
            ncic_report,
            case_circumstances,
            case_notes,
            primary_image_url,
            additional_image_urls_json,
            profile_url,
            scraped_at,
            updated_at
        FROM missing_person_cases
        ORDER BY last_name ASC, first_name ASC
    """)
    rows = cur.fetchall()
    headers = [desc[0] for desc in cur.description]

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            cleaned = {
                k: ("" if v is None else str(v).strip())
                for k, v in dict(row).items()
            }
            writer.writerow(cleaned)

    return len(rows)