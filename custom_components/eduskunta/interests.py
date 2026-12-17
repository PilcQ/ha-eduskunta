"""Declarations of interest (sidonnaisuudet) from a member's profile.

The profile lists, in Finnish, Swedish and English, one row per declared item:
``{"sidonta": text, "ryhmaotsikko": heading, "vuosi": year, "ilmoitusTyyppi":
"sidonnaisuusilmoitus" | "tuloilmoitus" | "lahjailmoitus"}``. Headings without
anything to declare carry a row like "Ei ilmoitettavia sidonnaisuuksia".
"""

from __future__ import annotations

import re
from typing import Any

INTERESTS = "sidonnaisuusilmoitus"
INCOME = "tuloilmoitus"
GIFTS = "lahjailmoitus"

_NOTHING = re.compile(
    r"^(ei ilmoitettavia|inga (bindningar|inkomster)|inget att anmäla|no )", re.IGNORECASE
)
_GIFT = re.compile(
    r"Ilmoitettu:\s*(?P<reported>[\d.]+)\.\s*Antaja:\s*(?P<giver>.*?)\.\s*"
    r"Kuvaus:\s*(?P<what>.*?),\s*(?P<value>[\d\s\xa0]+(?:,\d+)?)\s*euroa",
    re.S,
)


def _value(text: str) -> float | None:
    try:
        return float(re.sub(r"[\s\xa0]", "", text).replace(",", "."))
    except ValueError:
        return None


def _rows(profile: dict[str, Any], lang: str) -> list[dict[str, Any]]:
    data = profile.get("sidonnaisuudet") or {}
    if isinstance(data, list):
        return data
    return data.get(lang) or data.get("fi") or []


def parse_interests(profile: dict[str, Any], lang: str = "fi") -> dict[str, Any]:
    """Group the declarations by heading; gifts are parsed into giver and value."""
    groups: dict[str, list[str]] = {}
    income: dict[str, list[str]] = {}
    gifts: list[dict[str, Any]] = []
    years: set[str] = set()
    # Gifts are only itemised in Finnish.
    for row in _rows(profile, "fi"):
        if row.get("ilmoitusTyyppi") == GIFTS:
            text = (row.get("sidonta") or "").strip()
            match = _GIFT.search(text)
            gifts.append(
                {
                    "year": row.get("vuosi"),
                    "giver": match.group("giver").strip() if match else None,
                    "description": match.group("what").strip() if match else text,
                    "value": _value(match.group("value")) if match else None,
                    "reported": match.group("reported") if match else None,
                }
            )
    for row in sorted(_rows(profile, lang), key=lambda r: r.get("jarjestys") or 0):
        kind = row.get("ilmoitusTyyppi")
        text = (row.get("sidonta") or "").strip()
        heading = (row.get("ryhmaotsikko") or "").strip()
        if kind not in (INTERESTS, INCOME) or not text or _NOTHING.match(text):
            continue
        years.add(str(row.get("vuosi") or ""))
        (groups if kind == INTERESTS else income).setdefault(heading, []).append(text)
    gifts.sort(key=lambda g: (g["year"] or "", g["reported"] or ""), reverse=True)
    return {
        "year": max(years - {""}, default=None),
        "interests": [{"heading": h, "items": i} for h, i in groups.items()],
        "income": [{"heading": h, "items": i} for h, i in income.items()],
        "gifts": gifts,
        "count": sum(len(i) for i in groups.values()),
    }
