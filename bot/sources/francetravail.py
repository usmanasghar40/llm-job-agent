"""France Travail 'Offres d'emploi v2' source."""

import time

import requests

from .. import config
from ..models import Offer

TOKEN_URL = (
    "https://entreprise.francetravail.fr/connexion/oauth2/access_token"
    "?realm=%2Fpartenaire"
)
OFFERS_URL = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"

_token = {"value": None, "exp": 0.0}


def _get_token() -> str:
    if _token["value"] and time.time() < _token["exp"] - 60:
        return _token["value"]
    for scope in ("api_offresdemploiv2 o2dsoffre", "api_offresdemploiv2"):
        r = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": config.FT_CLIENT_ID,
                "client_secret": config.FT_CLIENT_SECRET,
                "scope": scope,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
        if r.ok:
            j = r.json()
            _token["value"] = j["access_token"]
            _token["exp"] = time.time() + int(j.get("expires_in", 1500))
            return _token["value"]
    raise RuntimeError(f"France Travail auth failed: {r.status_code} {r.text[:200]}")


def _fetch(keyword: str, area: str):
    params = {"motsCles": keyword, "sort": 1, "range": "0-49"}
    if area == "local":
        params["commune"] = config.COMMUNE
        params["distance"] = config.RAYON_KM
    r = requests.get(
        OFFERS_URL,
        params=params,
        headers={"Authorization": f"Bearer {_get_token()}", "Accept": "application/json"},
        timeout=30,
    )
    if r.status_code == 204:
        return []
    if r.status_code == 429:
        time.sleep(30)
        return []
    r.raise_for_status()
    return r.json().get("resultats", [])


def _to_offer(raw: dict, area: str) -> Offer:
    contact = raw.get("contact") or {}
    origine = raw.get("origineOffre") or {}
    return Offer(
        source="francetravail",
        external_id=str(raw.get("id", "")),
        title=raw.get("intitule", ""),
        company=(raw.get("entreprise") or {}).get("nom", ""),
        location=(raw.get("lieuTravail") or {}).get("libelle", ""),
        contract=raw.get("typeContratLibelle", ""),
        salary=(raw.get("salaire") or {}).get("libelle", ""),
        description=raw.get("description", ""),
        url=origine.get("urlOrigine")
        or f"https://candidat.francetravail.fr/offres/recherche/detail/{raw.get('id')}",
        apply_email=contact.get("courriel", "") or "",
        posted_at=raw.get("dateCreation", ""),
        area=area,
    )


def collect():
    """Yield Offer objects for every configured search."""
    seen_ids = set()
    for keyword, area in config.SEARCHES:
        try:
            rows = _fetch(keyword, area)
        except Exception as exc:  # noqa: BLE001
            print(f"[francetravail] '{keyword}' failed: {exc}")
            continue
        for raw in rows:
            oid = str(raw.get("id", ""))
            if not oid or oid in seen_ids:
                continue
            seen_ids.add(oid)
            yield _to_offer(raw, area)
        time.sleep(1.2)
