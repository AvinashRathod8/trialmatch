"""ClinicalTrials.gov API v2 client with on-disk caching (demo-day insurance)."""
import hashlib
import json
import re
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import requests

BASE = "https://clinicaltrials.gov/api/v2/studies"
CACHE = Path(__file__).parent / "cache"
CACHE.mkdir(exist_ok=True)
RADIUS_MILES = 100
FIELDS = "|".join("protocolSection." + m for m in (
    "identificationModule", "eligibilityModule", "designModule", "conditionsModule",
    "contactsLocationsModule.locations", "descriptionModule.briefSummary"))


def find_candidates(profile: dict, limit: int = 30) -> list[dict]:
    """Recruiting trials for this patient: stage-specific searches first, then general ones.

    Searches near the patient, and worldwide only if that finds too few. Trials whose age or
    sex limits rule the patient out are dropped.
    """
    terms = profile.get("search_terms") or []
    searches = [(profile["condition"], terms), (profile["broad_condition"], terms),
                (profile["condition"], []), (profile["broad_condition"], [])]
    has_place = profile.get("lat") is not None or profile.get("location")

    found: dict[str, dict] = {}
    for near in ([True, False] if has_place else [False]):
        for condition, extra in dict.fromkeys((c, tuple(e)) for c, e in searches):
            for t in _search(condition, extra, profile if near else None):
                _add_nearest_site(t, profile.get("lat"), profile.get("lon"))
                # the API also matches nearby sites that have closed; require an open one
                too_far = near and (t["distance_km"] or 0) > RADIUS_MILES * 1.61 + 10
                if _age_sex_ok(t, profile) and not too_far:
                    found.setdefault(t["nct_id"], t)
            if len(found) >= limit:
                break
        if len(found) >= 5:
            break
    return list(found.values())[:limit]


def _search(condition: str, terms=(), near: dict | None = None) -> list[dict]:
    params = {
        "query.cond": condition,
        "filter.overallStatus": "RECRUITING",
        "pageSize": 40,
        "format": "json",
        "fields": FIELDS,
    }
    phrases = [p for p in (t.replace('"', "").strip() for t in terms) if p]
    if phrases:
        params["query.term"] = " OR ".join(f'"{p}"' for p in phrases)
    if near and near.get("lat") is not None and near.get("lon") is not None:
        params["filter.geo"] = f"distance({near['lat']:.1f},{near['lon']:.1f},{RADIUS_MILES}mi)"
    elif near:
        params["query.locn"] = near["location"]

    key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
    path = CACHE / f"trials_{key}.json"
    try:
        r = requests.get(BASE, params=params, timeout=20)
        r.raise_for_status()
        data = r.json()
        path.write_text(json.dumps(data))
    except Exception:
        if not path.exists():
            raise
        data = json.loads(path.read_text())  # offline fallback
    return [_flatten(s) for s in data.get("studies", [])]


def _flatten(study: dict) -> dict:
    p = study.get("protocolSection", {})
    ident = p.get("identificationModule", {})
    elig = p.get("eligibilityModule", {})
    nct = ident.get("nctId", "")
    locs = p.get("contactsLocationsModule", {}).get("locations", [])
    return {
        "nct_id": nct,
        "title": ident.get("briefTitle", ""),
        "conditions": p.get("conditionsModule", {}).get("conditions", []),
        "phases": p.get("designModule", {}).get("phases", []),
        "summary": p.get("descriptionModule", {}).get("briefSummary", "")[:1500],
        "criteria": elig.get("eligibilityCriteria", "")[:8000],
        "min_age": elig.get("minimumAge", "N/A"),
        "max_age": elig.get("maximumAge", "N/A"),
        "sex": elig.get("sex", "ALL"),
        # only sites enrolling now; some listings give no per-site status
        "sites": [
            {"name": ", ".join(x for x in (l.get("facility"), l.get("city"), l.get("country")) if x),
             "lat": l.get("geoPoint", {}).get("lat"), "lon": l.get("geoPoint", {}).get("lon")}
            for l in locs if l.get("status", "RECRUITING") == "RECRUITING"
        ],
        "url": f"https://clinicaltrials.gov/study/{nct}",
    }


def _years(text: str) -> float | None:
    m = re.match(r"(\d+)\s*(year|month|week|day)", text.lower())
    if not m:
        return None
    return int(m[1]) / {"year": 1, "month": 12, "week": 52, "day": 365}[m[2]]


def _age_sex_ok(t: dict, profile: dict) -> bool:
    if {t["sex"], profile["sex"]} == {"MALE", "FEMALE"}:
        return False
    age = profile.get("age")
    if age is None:
        return True
    low, high = _years(t["min_age"]), _years(t["max_age"])
    return (low is None or age >= low) and (high is None or age < high + 1)


def _km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a, b, c, d = map(radians, (lat1, lon1, lat2, lon2))
    h = sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def _add_nearest_site(t: dict, lat: float | None, lon: float | None) -> None:
    sites = t.pop("sites")
    t["site_count"] = len(sites)
    t["nearest_site"] = sites[0]["name"] if sites else None
    t["distance_km"] = None
    if lat is None or lon is None:
        return
    ranked = sorted((_km(lat, lon, s["lat"], s["lon"]), s["name"])
                    for s in sites if s["lat"] is not None and s["lon"] is not None)
    if ranked:
        t["distance_km"], t["nearest_site"] = round(ranked[0][0]), ranked[0][1]
