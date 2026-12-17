"""A member's background: Parliament's profile plus links from Wikidata.

Parliament's profile has the birth year and place, home municipality,
profession, education and career. Wikidata adds the exact birth date, the
member's website, social media accounts and Wikipedia articles. Members are
found in Wikidata by their Finnish MP id (property P2181), all followed members
in one SPARQL query.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .model import localized

SPARQL_URL = "https://query.wikidata.org/sparql"
WIKIDATA_URL = "https://www.wikidata.org/wiki/{}"

# Social accounts: Wikidata property and the address of a profile.
SOCIAL: dict[str, tuple[str, str]] = {
    "x": ("P2002", "https://x.com/{}"),
    "instagram": ("P2003", "https://www.instagram.com/{}/"),
    "facebook": ("P2013", "https://www.facebook.com/{}"),
    "threads": ("P11892", "https://www.threads.net/@{}"),
    "bluesky": ("P12361", "https://bsky.app/profile/{}"),
    "tiktok": ("P7085", "https://www.tiktok.com/@{}"),
    "youtube": ("P2397", "https://www.youtube.com/channel/{}"),
    "linkedin": ("P6634", "https://www.linkedin.com/in/{}/"),
    "mastodon": ("P4033", ""),
}
WIKI_LANGUAGES = ("fi", "sv", "en")
DAY_PRECISION = 11


def build_query(members: list[str]) -> str:
    """One SPARQL query for the given MP ids."""
    ids = " ".join(f'"{int(m)}"' for m in members)
    social = " ".join(f"OPTIONAL {{ ?item wdt:{p} ?{k}. }}" for k, (p, _) in SOCIAL.items())
    wikis = " ".join(
        f"OPTIONAL {{ ?wiki_{lang} schema:about ?item; "
        f"schema:isPartOf <https://{lang}.wikipedia.org/>. }}"
        for lang in WIKI_LANGUAGES
    )
    return (
        "SELECT * WHERE { "
        f"VALUES ?mp {{ {ids} }} ?item wdt:P2181 ?mp. "
        "OPTIONAL { ?item p:P569/psv:P569 ?birthNode. "
        "?birthNode wikibase:timeValue ?birth; wikibase:timePrecision ?precision. } "
        "OPTIONAL { ?item wdt:P856 ?website. } "
        f"{social} {wikis} }}"
    )


def _mastodon(handle: str) -> str | None:
    user, _, host = handle.lstrip("@").partition("@")
    return f"https://{host}/@{user}" if user and host else None


def parse_wikidata(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """SPARQL JSON results to {mp id: {birth_date, website, social, wikipedia, wikidata_url}}."""
    result: dict[str, dict[str, Any]] = {}
    for row in (data.get("results") or {}).get("bindings") or []:
        value = {k: v.get("value") for k, v in row.items() if isinstance(v, dict)}
        mp = value.get("mp")
        if not mp:
            continue
        entry = result.setdefault(
            mp,
            {
                "birth_date": None,
                "website": None,
                "social": {},
                "wikipedia": {},
                "wikidata_url": None,
            },
        )
        item = (value.get("item") or "").rsplit("/", 1)[-1]
        if item and not entry["wikidata_url"]:
            entry["wikidata_url"] = WIKIDATA_URL.format(item)
        if value.get("birth") and str(value.get("precision")) == str(DAY_PRECISION):
            entry["birth_date"] = entry["birth_date"] or value["birth"][:10]
        if value.get("website") and not entry["website"]:
            entry["website"] = value["website"]
        for key, (_, url) in SOCIAL.items():
            handle = value.get(key)
            if not handle or key in entry["social"]:
                continue
            link = _mastodon(handle) if key == "mastodon" else url.format(handle)
            if link:
                entry["social"][key] = {"handle": handle, "url": link}
        for lang in WIKI_LANGUAGES:
            if value.get(f"wiki_{lang}"):
                entry["wikipedia"].setdefault(lang, value[f"wiki_{lang}"])
    return result


def age(birth_date: str | None, birth_year: int | None, today: date) -> int | None:
    """Age in whole years; from the birth year alone it may be one too many."""
    if birth_date:
        try:
            born = date.fromisoformat(birth_date)
        except ValueError:
            born = None
        if born:
            return today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return today.year - int(birth_year) if birth_year else None


def background(
    profile: dict[str, Any], wiki: dict[str, Any] | None, lang: str, today: date
) -> dict[str, Any]:
    """Everything the background sensor shows."""
    wiki = wiki or {}
    education = [
        {
            "name": localized(e.get("nimi"), lang),
            "institution": localized(e.get("oppilaitos"), lang),
            "year": e.get("vuosi"),
        }
        for e in profile.get("koulutukset") or []
        if localized(e.get("nimi"), lang)
    ]
    career_data = profile.get("tyoura") or {}
    career_rows = (
        career_data
        if isinstance(career_data, list)
        else career_data.get(lang) or career_data.get("fi") or []
    )
    career = [
        {"position": r.get("tyopaikka"), "period": r.get("aikajakso")}
        for r in career_rows
        if r.get("tyopaikka")
    ]
    wikipedia = wiki.get("wikipedia") or {}
    birth_year = profile.get("syntymavuosi")
    return {
        "age": age(wiki.get("birth_date"), birth_year, today),
        "birth_date": wiki.get("birth_date"),
        "birth_year": birth_year,
        "birthplace": profile.get("syntymapaikka"),
        "home_municipality": profile.get("kotikunta"),
        "profession": localized(profile.get("ammatti"), lang),
        "education": education,
        "career": career,
        "website": wiki.get("website"),
        "social": [{"platform": k, **v} for k, v in (wiki.get("social") or {}).items()],
        "wikipedia_url": wikipedia.get(lang) or wikipedia.get("fi") or wikipedia.get("en"),
        "wikidata_url": wiki.get("wikidata_url"),
    }
