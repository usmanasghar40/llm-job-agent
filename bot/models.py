"""The one shape every source normalises to."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, asdict
from typing import Optional


def _clean(s: Optional[str]) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


@dataclass
class Offer:
    source: str                 # "francetravail" | "linkedin" | "indeed" | "wttj" | ...
    external_id: str            # id within that source (or a hash of the url)
    title: str
    company: str = ""
    location: str = ""
    contract: str = ""
    salary: str = ""
    description: str = ""
    url: str = ""
    apply_email: str = ""       # if set, an application can be emailed directly
    posted_at: str = ""         # ISO string if known
    area: str = ""              # "local" | "national" | ""

    def __post_init__(self):
        for f in ("title", "company", "location", "contract", "salary",
                  "description", "url", "apply_email"):
            setattr(self, f, _clean(getattr(self, f)))

    @property
    def key(self) -> str:
        """Stable dedupe key across the whole system."""
        base = f"{self.source}:{self.external_id}" if self.external_id else self.url
        return hashlib.sha1(base.encode()).hexdigest()[:16]

    def blocked_by(self, words) -> bool:
        blob = " ".join([self.title, self.description, self.contract]).lower()
        return any(w in blob for w in words)

    def as_dict(self) -> dict:
        return asdict(self)


def id_from_url(url: str) -> str:
    return hashlib.sha1((url or "").encode()).hexdigest()[:16]
