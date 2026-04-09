from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class SeedCase:
    profile_number: int
    full_name: str
    profile_url: str
    case_status: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class HydratedCase:
    profile_number: int
    fields: dict[str, Any] = field(default_factory=dict)
    raw_field_map: dict[str, Any] = field(default_factory=dict)
    raw_html: str | None = None
    image_urls: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)