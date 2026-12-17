"""A member's own parliamentary work: plenary speeches, initiatives and questions.

Speeches come from search category ``puheenvuoro`` (published the same day).
Initiatives and written questions are ``valtiopaivaasia`` documents where the
member is the first signer; that nested list can only be filtered with a
``with`` expression on ``ensimmainenAllekirjoittaja.fi``.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from .const import MATTER_URL

EXCERPT_LENGTH = 240
SPEECHES_KEPT = 5
INITIATIVES_KEPT = 10

# Document types by their Finnish code, grouped for the summary.
WRITTEN_QUESTION = "KK"
GROUPS = {
    "KK": "written_questions",
    "LA": "law_initiatives",
    "TPA": "action_initiatives",
    "TAA": "budget_initiatives",
    "LTA": "budget_initiatives",
    "KAA": "debate_initiatives",
}
INITIATIVE_FIELDS = [
    "eduskuntatunnus",
    "asiakirjatyyppikoodi",
    "asiakirjatyyppinimi",
    "laadintapvm",
    "tila",
    "nimeke",
    "kokonaispaatosnimi",
    "muidenAllekirjoittajienLkm",
]


def _pick(value: Any, lang: str) -> Any:
    if isinstance(value, dict) and ("fi" in value or "sv" in value):
        picked = value.get(lang)
        return picked if picked not in (None, "", []) else value.get("fi")
    return value


def matter_url(matter: str | None) -> str | None:
    return MATTER_URL.format(quote(matter, safe="")) if matter else None


def speeches_query(person: str, since: str | None = None) -> dict[str, Any]:
    terms: list[dict[str, Any]] = [{"property": "puhuja.henkilonro", "match": str(person)}]
    if since:
        terms.append({"property": "aloitushetki", "fromDate": since, "toDate": None})
    return {"and": terms}


def initiatives_query(person: str, since: str) -> dict[str, Any]:
    return {
        "and": [
            {
                "property": "ensimmainenAllekirjoittaja.fi",
                "with": {"and": [{"property": "henkilonro", "match": str(person)}]},
            },
            {"property": "laadintapvm", "fromDate": since, "toDate": None},
        ]
    }


def parse_speech(raw: dict[str, Any], lang: str) -> dict[str, Any]:
    """One speech, reduced to what the sensor shows."""
    matter = _pick(raw.get("asia") or {}, lang) or {}
    minutes = _pick(raw.get("poytakirjanasiankohta") or {}, lang) or {}
    text = " ".join((raw.get("puheenvuoro") or "").split())
    if len(text) > EXCERPT_LENGTH:
        text = text[: EXCERPT_LENGTH - 1].rstrip() + "…"
    code = matter.get("eduskuntatunnus")
    return {
        "id": raw.get("id"),
        "start": raw.get("aloitushetki"),
        "end": raw.get("lopetushetki"),
        "type": raw.get("puheenvuorotyyppinimi"),
        "matter": code,
        "title": matter.get("nimeketeksti") or minutes.get("nimeketeksti"),
        "matter_url": matter_url(code) if code and code.endswith((" vp", " rd")) else None,
        "minutes": minutes.get("eduskuntatunnus"),
        "excerpt": text,
    }


def parse_initiative(raw: dict[str, Any], lang: str) -> dict[str, Any]:
    """One initiative or question where the member is the first signer."""
    code = _pick(raw.get("eduskuntatunnus"), "fi")
    return {
        "id": _pick(raw.get("eduskuntatunnus"), lang),
        "type": _pick(raw.get("asiakirjatyyppikoodi"), "fi"),
        "type_name": _pick(raw.get("asiakirjatyyppinimi"), lang),
        "title": _pick(raw.get("nimeke"), lang),
        "date": _pick(raw.get("laadintapvm"), "fi"),
        "status": _pick(raw.get("tila"), lang),
        "decision": _pick(raw.get("kokonaispaatosnimi"), lang),
        "cosigners": _pick(raw.get("muidenAllekirjoittajienLkm"), "fi") or 0,
        "url": matter_url(code),
    }


def summarize_initiatives(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts by kind, how many written questions were answered, and the newest items."""
    counts = dict.fromkeys(dict.fromkeys(GROUPS.values()), 0)
    counts["other"] = 0
    pending = 0
    answered = 0
    for item in items:
        counts[GROUPS.get(item.get("type") or "", "other")] += 1
        if item.get("type") == WRITTEN_QUESTION and item.get("decision"):
            answered += 1
        if item.get("status") and not item.get("decision"):
            pending += 1
    ordered = sorted(items, key=lambda i: (i.get("date") or "", i.get("id") or ""), reverse=True)
    return {
        "total": len(items),
        "counts": counts,
        "answered_questions": answered,
        "pending": pending,
        "latest": ordered[:INITIATIVES_KEPT],
    }
