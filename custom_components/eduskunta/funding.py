"""Election campaign funding disclosures (vaalirahoitusilmoitukset).

The National Audit Office of Finland publishes the disclosures of everyone
elected to Parliament (and of first deputies) as open CSV files at
vaalirahoitusvalvonta.fi:

* ``E_VI_eduskuntavaalit{year}.csv``: one row per candidate with the total
  costs and how the campaign was funded,
* ``RAHOITUSRIVIT_E_VI_eduskuntavaalit{year}.csv``: one row per donor of at
  least 1 500 euros (the legal threshold for naming a donor).

The files are separated by semicolons and quoted with single quotes. Rows
are matched to a member by last name and first name.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import io
from typing import Any
import unicodedata

FUNDING_BASE = (
    "https://www.vaalirahoitusvalvonta.fi/fi/index/vaalirahoitus/"
    "haetietoavaalirahoitusilmoituksista/tutkitietoaineistoja/eduskuntavaalit{year}/"
)
DECLARATIONS_FILE = "E_VI_eduskuntavaalit{year}.csv"
DONORS_FILE = "RAHOITUSRIVIT_E_VI_eduskuntavaalit{year}.csv"
REPORT_URL = (
    "https://www.vaalirahoitusvalvonta.fi/fi/index/vaalirahoitus/"
    "ilmoituksetvaaleittain/eduskuntavaalit{year}.html"
)

# Form sections of the disclosure.
SOURCES = {
    "2.1": "own_funds",
    "2.2": "loans",
    "2.3": "private_persons",
    "2.4": "companies",
    "2.5": "party",
    "2.6": "party_associations",
    "2.7": "other",
    "2.8": "mediated",
}
_TOTALS = {
    "total_costs": "Vaalikampanjan kulut yhteensa",
    "total_funding": "Vaalikampanjan rahoitus yhteensa",
    "own_funds": "2.1 Rahoitus sisaltaa omia varoja yhteensa",
    "loans": "2.2 Rahoitus sisaltaa ehdokkaan ja tukiryhman ottamia lainoja yhteensa",
    "private_persons": "2.3 Rahoitus sisaltaa yksityishenkiloilta saatua tukea yhteensa",
    "companies": "2.4 Rahoitus sisaltaa yrityksilta saatua tukea yhteensa",
    "party": "2.5 Rahoitus sisaltaa puolueelta saatua tukea yhteensa",
    "party_associations": "2.6 Rahoitus sisaltaa puolueyhdistyksilta saatua tukea yhteensa",
    "other": "2.7 Rahoitus sisaltaa muilta tahoilta saatua tukea yhteensa",
    "mediated": "2.8 Rahoitus sisaltaa valitettya tukea yhteensa",
}


def _norm(text: str | None) -> str:
    return unicodedata.normalize("NFC", (text or "").strip().lower())


def _names(text: str | None) -> set[str]:
    full = _norm(text)
    return {full, *full.replace("-", " ").split()} - {""}


def _amount(text: str | None) -> float | None:
    value = (text or "").strip().replace("\xa0", "").replace(" ", "").replace(",", ".")
    if not value:
        return None
    try:
        return round(float(value), 2)
    except ValueError:
        return None


def _rows(text: str) -> list[dict[str, str]]:
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=";", quotechar="'")
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return []
    header = [h.strip() for h in rows[0]]
    return [dict(zip(header, (c.strip() for c in row), strict=False)) for row in rows[1:]]


@dataclass(slots=True)
class Disclosure:
    """One candidate's campaign funding disclosure."""

    first_names: str
    last_name: str
    district: str
    party: str
    submitted: str
    support_group: str
    totals: dict[str, float | None]
    donors: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "first_names": self.first_names,
            "last_name": self.last_name,
            "district": self.district,
            "party": self.party,
            "submitted": self.submitted,
            "support_group": self.support_group,
            "totals": self.totals,
            "donors": self.donors,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Disclosure:
        return cls(**{k: data[k] for k in cls.__slots__ if k in data})  # type: ignore[attr-defined]


def parse_disclosures(declarations_csv: str, donors_csv: str) -> list[Disclosure]:
    """Parse both CSV files into disclosures with their named donors."""
    result: list[Disclosure] = []
    for row in _rows(declarations_csv):
        if not row.get("Sukunimi"):
            continue
        result.append(
            Disclosure(
                first_names=row.get("Etunimet", ""),
                last_name=row.get("Sukunimi", ""),
                district=row.get("Vaalipiiri/Kunta", ""),
                party=row.get("Puolue", ""),
                submitted=row.get("Muokkauspaiva") or row.get("Saapumispaiva", ""),
                support_group=row.get("Ehdokkaan mahdollisen tukiryhman nimi", ""),
                totals={key: _amount(row.get(column)) for key, column in _TOTALS.items()},
            )
        )
    index = {(_norm(d.last_name), _norm(d.first_names), _norm(d.district)): d for d in result}
    for row in _rows(donors_csv):
        key = (
            _norm(row.get("Tuen saajan Sukunimi")),
            _norm(row.get("Tuen saajan etunimet")),
            _norm(row.get("Vaalipiiri / Kunta")),
        )
        disclosure = index.get(key)
        if disclosure is None:
            continue
        person = " ".join(
            p for p in (row.get("Tukijan etunimet", ""), row.get("Tukijan sukunimi", "")) if p
        )
        disclosure.donors.append(
            {
                "name": row.get("Tukija") or person,
                "amount": _amount(row.get("Tuen maara")),
                "source": SOURCES.get(row.get("Tukilahteen lomakenumerot", ""), "other"),
            }
        )
    for disclosure in result:
        disclosure.donors.sort(key=lambda d: d["amount"] or 0, reverse=True)
    return result


def find_disclosure(
    disclosures: list[Disclosure], first_name: str, last_name: str, district: str | None = None
) -> Disclosure | None:
    """The disclosure of a member, matched by last name and one of the first names."""
    first = _norm(first_name)
    hits = [
        d
        for d in disclosures
        if _norm(d.last_name) == _norm(last_name) and first in _names(d.first_names)
    ]
    if len(hits) > 1 and district:
        hits = [d for d in hits if _norm(d.district) == _norm(district)] or hits
    return hits[0] if len(hits) == 1 else None
