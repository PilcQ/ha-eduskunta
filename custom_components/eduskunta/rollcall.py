"""Roll calls (nimenhuuto) of plenary sessions: who was away and why.

Every plenary session starts with a roll call. Its report (nimenhuutoraportti)
lists the members marked absent, each with a reason code, and the members who
arrived after the roll call with the time:

* ``(e)`` eduskuntatyöhön liittyvä tehtävä: a task related to parliamentary
  work, for example a committee trip,
* ``(h)`` henkilökohtainen syy: a personal reason (illness, family, holiday…),
* no code: no reason recorded (ministers are often in this group).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import html
import re
from typing import Any

PRESENT = "present"
LATE = "late"
ABSENT_DUTY = "absent_duty"
ABSENT_PERSONAL = "absent_personal"
ABSENT = "absent"
ROLL_CALL_STATES = (PRESENT, LATE, ABSENT_DUTY, ABSENT_PERSONAL, ABSENT)

_REASONS = {"e": ABSENT_DUTY, "h": ABSENT_PERSONAL}
_PARAGRAPH = re.compile(r'<p class="edk-KappaleKooste">(.*?)</p>', re.S)
_PERSON = re.compile(r'<span class="Henkilo">(.*?)(?=<span class="Henkilo">|</div>|$)', re.S)
_ID = re.compile(r"kansanedustajat/(\d+)")
_EXTRA = re.compile(r'<span class="LisatietoTeksti">(.*?)</span>', re.S)
_CODE = re.compile(r"^\(([a-zåäö])\)$")
_TIME = re.compile(r"^\((\d{1,2}[.:]\d{2})\)$")


def _text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).replace("\xa0", " ").strip()


@dataclass(slots=True)
class RollCall:
    """One roll call report."""

    doc_id: str
    day: date
    title: str
    absent: dict[str, str] = field(default_factory=dict)  # person -> state
    arrived: dict[str, str] = field(default_factory=dict)  # person -> "10.15"

    def status(self, person: str) -> str:
        if person in self.arrived:
            return LATE
        return self.absent.get(person, PRESENT)

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "day": self.day.isoformat(),
            "title": self.title,
            "absent": self.absent,
            "arrived": self.arrived,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RollCall:
        return cls(
            doc_id=data["doc_id"],
            day=date.fromisoformat(data["day"]),
            title=data.get("title", ""),
            absent=dict(data.get("absent") or {}),
            arrived=dict(data.get("arrived") or {}),
        )


def parse_roll_call(doc_id: str, day: date, title: str, page: str) -> RollCall:
    """Parse the HTML of a roll call report."""
    roll_call = RollCall(doc_id=doc_id, day=day, title=title)
    paragraphs = list(_PARAGRAPH.finditer(page))
    for index, match in enumerate(paragraphs):
        heading = _text(match.group(1)).lower()
        end = paragraphs[index + 1].start() if index + 1 < len(paragraphs) else len(page)
        block = page[match.end() : end]
        late = "ilmoittautu" in heading
        if not late and "poissa" not in heading:
            continue
        for person_html in _PERSON.findall(block):
            found = _ID.search(person_html)
            if not found:
                continue
            person = found.group(1)
            extras = [_text(x) for x in _EXTRA.findall(person_html)]
            if late:
                time = next((m.group(1) for x in extras if (m := _TIME.match(x))), "")
                roll_call.arrived[person] = time.replace(":", ".")
            else:
                code = next((m.group(1) for x in extras if (m := _CODE.match(x))), None)
                roll_call.absent[person] = _REASONS.get(code or "", ABSENT)
    return roll_call


def roll_call_summary(roll_calls: list[RollCall], person: str) -> dict[str, int]:
    """How often a member was present, late or away in the given roll calls."""
    counts = dict.fromkeys(ROLL_CALL_STATES, 0)
    for roll_call in roll_calls:
        counts[roll_call.status(person)] += 1
    return counts
