"""Lobbying contacts from the Finnish Transparency Register (avoimuusrekisteri.fi).

Lobbyists report their contacts every half year (a "term"): which topics they
lobbied on and whom they contacted, by mail, meeting, phone and so on. Members
of Parliament are listed as named targets ("Kansanedustaja", name). The open
API at public.api.avoimuusrekisteri.fi needs no key; data is CC BY 4.0 from the
National Audit Office of Finland.

There are no meeting dates, only the half-year term in which the contact took
place. A "contact" here is one reported topic that named the member.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
from typing import Any
import unicodedata

LOBBY_API = "https://public.api.avoimuusrekisteri.fi"
TERMS_URL = f"{LOBBY_API}/open-data-term/all"
TARGETS_URL = LOBBY_API + "/open-data-target/all/{term}"
NOTIFICATIONS_URL = LOBBY_API + "/open-data-activity-notification/term/{term}"
NOTIFICATION_URL = (
    "https://www.avoimuusrekisteri.fi/ilmoitukset/toimintailmoitukset/toimintailmoitus/{}"
)
SOURCE_URL = "https://www.avoimuusrekisteri.fi/ilmoitukset/toimintailmoitukset"

MP_TITLES = {"kansanedustaja", "riksdagsledamot"}
# Contacts kept per member and term (the newest term first).
MAX_CONTACTS = 40
TOPIC_LENGTH = 200


def _norm(text: str | None) -> str:
    text = unicodedata.normalize("NFC", (text or "").strip().lower())
    return " ".join(text.replace("-", " ").split())


def _day(value: str | None) -> str | None:
    return value[:10] if value else None


@dataclass(slots=True)
class Term:
    """A half-year reporting term."""

    id: int
    start: str
    end: str
    status: str


def parse_terms(raw: str | list[dict[str, Any]]) -> list[Term]:
    """Published terms, newest first.

    A term stays open for about two months after it ends, while the reports come in.
    Until it is closed it has few or no contacts, which would look like a real zero.
    """
    items = json.loads(raw) if isinstance(raw, str) else raw
    terms = [
        Term(
            id=int(t["id"]),
            start=_day(t.get("reportingStartDate")) or "",
            end=_day(t.get("reportingEndDate")) or "",
            status=str(t.get("status") or ""),
        )
        for t in items or []
        if t.get("id") is not None and t.get("status") == "closed"
    ]
    return sorted(terms, key=lambda t: t.start, reverse=True)


@dataclass(slots=True)
class MemberLobbying:
    """The lobbying contacts of one member in one term."""

    term_id: int
    term_start: str
    term_end: str
    count: int = 0
    organisations: list[dict[str, Any]] = field(default_factory=list)
    methods: dict[str, int] = field(default_factory=dict)
    contacts: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "term_id": self.term_id,
            "term_start": self.term_start,
            "term_end": self.term_end,
            "count": self.count,
            "organisations": self.organisations,
            "methods": self.methods,
            "contacts": self.contacts,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MemberLobbying:
        return cls(**{k: data[k] for k in cls.__slots__ if k in data})  # type: ignore[attr-defined]


def _topic(topic: dict[str, Any], language: str) -> tuple[str, str | None]:
    project = topic.get("contactTopicProject") or None
    if project:
        text = project.get(language) or project.get("fi") or ""
        return text, project.get("projectId")
    text = " ".join((topic.get("contactTopicOther") or "").split())
    if len(text) > TOPIC_LENGTH:
        text = text[: TOPIC_LENGTH - 1].rstrip() + "…"
    return text, None


def member_contacts(
    term: Term,
    targets: str | list[dict[str, Any]],
    notifications: str | list[dict[str, Any]],
    names: dict[str, list[str]],
    language: str = "fi",
) -> dict[str, MemberLobbying]:
    """Contacts per member in one term.

    ``names`` maps a member's person number to the full names they may be
    listed under ("Hilkka Kemppi"); targets are matched by normalised name.
    """
    targets = json.loads(targets) if isinstance(targets, str) else targets
    notifications = json.loads(notifications) if isinstance(notifications, str) else notifications
    by_name = {_norm(n): person for person, options in names.items() for n in options if n}
    target_person: dict[int, str] = {}
    for target in targets or []:
        fi = target.get("fi") or {}
        sv = target.get("sv") or {}
        title = _norm(fi.get("title") or sv.get("title"))
        if title not in MP_TITLES:
            continue
        person = by_name.get(_norm(fi.get("name") or sv.get("name")))
        if person and target.get("id") is not None:
            target_person[int(target["id"])] = person

    result = {
        person: MemberLobbying(term_id=term.id, term_start=term.start, term_end=term.end)
        for person in names
    }
    organisations: dict[str, Counter[str]] = {p: Counter() for p in names}
    methods: dict[str, Counter[str]] = {p: Counter() for p in names}
    for notification in notifications or []:
        organisation = notification.get("companyName") or ""
        diary = notification.get("diaryNumber")
        for topic in notification.get("topics") or []:
            reached: dict[str, set[str]] = {}
            for contact in topic.get("contactedTargets") or []:
                person = target_person.get(int(contact.get("contactedTargetId") or -1))
                if person:
                    reached.setdefault(person, set()).update(contact.get("contactMethods") or [])
            if not reached:
                continue
            text, project = _topic(topic, language)
            for person, used in reached.items():
                entry = result[person]
                entry.count += 1
                organisations[person][organisation] += 1
                methods[person].update(used)
                entry.contacts.append(
                    {
                        "organisation": organisation,
                        "topic": text,
                        "project": project,
                        "methods": sorted(used),
                        "reported": _day(notification.get("activityNotificationDate")),
                        "url": NOTIFICATION_URL.format(diary) if diary else None,
                    }
                )
    for person, entry in result.items():
        entry.contacts.sort(key=lambda c: (c["reported"] or "", c["organisation"]), reverse=True)
        entry.contacts = entry.contacts[:MAX_CONTACTS]
        entry.organisations = [
            {"name": name, "count": n} for name, n in organisations[person].most_common()
        ]
        entry.methods = dict(methods[person].most_common())
    return result
