PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS missing_person_cases (
    profile_number INTEGER PRIMARY KEY,
    profile_url TEXT NOT NULL UNIQUE,

    case_status TEXT,
    repository_status TEXT,

    first_name TEXT,
    middle_name TEXT,
    last_name TEXT,
    full_name TEXT NOT NULL,

    general_age TEXT,
    sex TEXT,
    race_ancestry TEXT,
    eye_color TEXT,
    hair_description TEXT,
    clothing_description TEXT,
    scars TEXT,
    tattoos TEXT,
    antemortem_trauma_prior_injuries TEXT,
    other_information_description TEXT,

    street TEXT,
    city TEXT,
    county TEXT,
    state TEXT,
    latitude REAL,
    longitude REAL,

    agency_contact TEXT,
    agency_name TEXT,
    agency_telephone TEXT,

    date_missing TEXT,
    date_last_seen TEXT,
    date_received TEXT,

    report_mp_obtained TEXT,
    namus_entry TEXT,
    ncic_entered TEXT,
    ncic_report TEXT,

    case_circumstances TEXT,
    case_notes TEXT,

    primary_image_url TEXT,
    additional_image_urls_json TEXT,

    raw_field_json TEXT,
    raw_html TEXT,

    scraped_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS case_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_number INTEGER NOT NULL,
    image_url TEXT NOT NULL,
    image_role TEXT NOT NULL CHECK (image_role IN ('primary', 'additional')),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (profile_number) REFERENCES missing_person_cases(profile_number) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_missing_person_cases_full_name
    ON missing_person_cases(full_name);

CREATE INDEX IF NOT EXISTS idx_missing_person_cases_case_status
    ON missing_person_cases(case_status);

CREATE INDEX IF NOT EXISTS idx_missing_person_cases_city
    ON missing_person_cases(city);

CREATE INDEX IF NOT EXISTS idx_missing_person_cases_county
    ON missing_person_cases(county);

CREATE INDEX IF NOT EXISTS idx_case_images_profile_number
    ON case_images(profile_number);

CREATE INDEX IF NOT EXISTS idx_case_images_role
    ON case_images(image_role);