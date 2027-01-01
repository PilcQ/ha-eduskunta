"""Check the real Eduskunta API still answers the way the integration expects.

Run in CI (weekly and on pushes): python scripts/live_check.py
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.eduskunta.api import EduskuntaClient
from custom_components.eduskunta.background import SPARQL_URL, build_query, parse_wikidata
from custom_components.eduskunta.broadcast import (
    BROADCAST_PAGE,
    broadcast_url,
    parse_broadcasts,
    parse_live_session,
    parse_stream_url,
)
from custom_components.eduskunta.chamber import (
    MEETING_FIELDS,
    meeting_from_doc,
    parse_agenda,
    speakers_aggregation,
    top_speakers,
)
from custom_components.eduskunta.funding import (
    DECLARATIONS_FILE,
    DONORS_FILE,
    FUNDING_BASE,
    find_disclosure,
    parse_disclosures,
)
from custom_components.eduskunta.interests import parse_interests
from custom_components.eduskunta.lobbying import (
    NOTIFICATIONS_URL,
    TARGETS_URL,
    TERMS_URL,
    member_contacts,
    parse_terms,
)
from custom_components.eduskunta.model import newest_first, summarize
from custom_components.eduskunta.rollcall import parse_roll_call
from custom_components.eduskunta.sessions import PlenarySession, session_status
from custom_components.eduskunta.work import (
    INITIATIVE_FIELDS,
    initiatives_query,
    parse_initiative,
    parse_speech,
    speeches_query,
    summarize_initiatives,
)


async def main() -> None:
    async with aiohttp.ClientSession() as session:
        client = EduskuntaClient(session)
        members = await client.async_active_members()
        assert 195 <= len(members) <= 200, f"{len(members)} active members"
        person = members[0]["id"]

        profile = await client.async_member(person)
        assert profile and profile.get("viimeisinEduskuntaryhma"), "member profile shape changed"

        term = await client.async_term_start()
        assert term and term <= date.today(), f"term start {term}"

        year = date.today().year
        raw, total = await client.async_votes(year=year, count=5)
        if not raw:
            raw, total = await client.async_votes(year=year - 1, count=5)
        assert raw, "no votes found"
        votes = newest_first(summarize(r) for r in raw)
        latest = votes[0]
        assert latest.total >= 190, f"latest vote has {latest.total} seats"
        assert len(latest.ballots) >= 190, "per-member ballots missing"
        assert latest.groups, "group abbreviations missing"
        assert any(m is not None for m in latest.majority().values()), "no group majorities"

        counts = await client.async_ballot_counts(person, term)
        assert sum(counts.values()) > 0, f"no ballots counted for {person}: {counts}"

        docs = await client.async_plenary_agendas(date.today() - timedelta(days=120))
        sessions = [x for d in docs if (x := PlenarySession.from_api(d))]
        assert sessions, "no plenary agendas found"
        status = session_status(sessions, datetime.now())
        last = status.last_session.day
        print(f"Sessions: {len(sessions)}, last {last}, on break {status.on_break}")

        reports = await client.async_roll_calls(3)
        assert reports, "no roll call reports found"
        newest = reports[0]
        page = await client.async_document_html(newest["edktunnus"])
        roll_call = parse_roll_call(
            newest["edktunnus"], date.fromisoformat(newest["laadintapvm"]), "", page
        )
        assert roll_call.absent or roll_call.arrived, "roll call report shape changed"
        print(f"Roll call {roll_call.day}: {len(roll_call.absent)} absent")

        base = FUNDING_BASE.format(year=2023)
        declarations = await client.async_external_text(base + DECLARATIONS_FILE.format(year=2023))
        donors = await client.async_external_text(base + DONORS_FILE.format(year=2023))
        disclosures = parse_disclosures(declarations or "", donors or "")
        assert len(disclosures) > 150, f"{len(disclosures)} funding disclosures"
        matched = sum(
            1
            for m in members
            if find_disclosure(disclosures, m["first_name"], m["last_name"]) is not None
        )
        assert matched >= 180, f"only {matched} members matched to a funding disclosure"
        print(f"Funding 2023: {len(disclosures)} disclosures, {matched}/{len(members)} matched")

        raw_terms = await client.async_external_text(TERMS_URL) or "[]"
        newest_terms = [(t.get("id"), t.get("status")) for t in json.loads(raw_terms)]
        print(f"Lobbying terms (id, status): {newest_terms}")
        terms = parse_terms(raw_terms)
        assert terms, "no published lobbying terms"
        lobby_term = terms[0]
        contacts = member_contacts(
            lobby_term,
            await client.async_external_text(TARGETS_URL.format(term=lobby_term.id)) or "[]",
            await client.async_external_text(
                NOTIFICATIONS_URL.format(term=lobby_term.id),
                timeout=aiohttp.ClientTimeout(total=180),
            )
            or "[]",
            {m["id"]: [f"{m['first_name']} {m['last_name']}"] for m in members},
        )
        lobbied = sum(1 for c in contacts.values() if c.count)
        assert lobbied >= 100, f"only {lobbied} members matched to lobbying contacts"
        print(
            f"Lobbying {lobby_term.start}..{lobby_term.end}: {lobbied}/{len(members)} members, "
            f"{sum(c.count for c in contacts.values())} contacts"
        )

        today = date.today()
        docs = await client.async_meeting_agendas(
            today - timedelta(days=21), today + timedelta(days=28), MEETING_FIELDS
        )
        meetings = [m for d in docs if d.get("kielikoodi") == "fi" and (m := meeting_from_doc(d))]
        committees = [m for m in meetings if not m["plenary"]]
        plenaries = [m for m in meetings if m["plenary"]]
        assert committees and plenaries, f"{len(committees)} committee, {len(plenaries)} plenary"
        agenda = parse_agenda(await client.async_document_html(plenaries[-1]["doc_id"]))
        assert agenda and agenda[0]["title"], f"plenary agenda {plenaries[-1]['id']}: {agenda}"
        committee_items = parse_agenda(await client.async_document_html(committees[-1]["doc_id"]))
        print(
            f"Meetings: {len(plenaries)} plenary, {len(committees)} committee; "
            f"{plenaries[-1]['id']} has {len(agenda)} items, "
            f"{committees[-1]['id']} ({committees[-1]['body']}) {len(committee_items)}"
        )
        speakers = top_speakers(
            await client.async_aggregate(
                "puheenvuoro", speakers_aggregation((today - timedelta(days=30)).isoformat())
            )
        )
        print(
            "Top speakers:",
            ", ".join(f"{s['name']} {s['group']} {s['count']}" for s in speakers[:5]),
        )

        # A backbencher who speaks and files questions (ministers file none).
        active = "1432" if any(m["id"] == "1432" for m in members) else person
        speeches = [
            parse_speech(r, "fi")
            for r in await client.async_search(
                "puheenvuoro", speeches_query(active), "aloitushetki", 5
            )
        ]
        speech_count = await client.async_search_count(
            "puheenvuoro", speeches_query(active, term.isoformat())
        )
        assert speeches and speech_count, f"no speeches for {active}"
        assert speeches[0]["start"] and speeches[0]["excerpt"], speeches[0]
        print(f"Speeches of {active}: {speech_count} this term, latest {speeches[0]['start']}")
        items = [
            parse_initiative(r, "fi")
            for r in await client.async_search(
                "valtiopaivaasia",
                initiatives_query(active, term.isoformat()),
                "laadintapvm",
                1000,
                INITIATIVE_FIELDS,
            )
        ]
        summary = summarize_initiatives(items)
        assert summary["total"] > 0, f"no initiatives for {active}"
        print(
            f"Initiatives of {active}: {summary['counts']}, "
            f"answered {summary['answered_questions']}"
        )

        wiki = parse_wikidata(
            await client.async_sparql(SPARQL_URL, build_query([m["id"] for m in members]))
        )
        assert len(wiki) >= 150, f"only {len(wiki)} members found in Wikidata"
        print(
            f"Wikidata: {len(wiki)}/{len(members)} members, "
            f"{sum(1 for w in wiki.values() if w['birth_date'])} birth dates, "
            f"{sum(1 for w in wiki.values() if w['website'])} websites, "
            f"{sum(1 for w in wiki.values() if w['social'])} with social accounts"
        )

        broadcasts = parse_broadcasts(await client.async_external_text(BROADCAST_PAGE) or "")
        assert len(broadcasts) >= 10, f"only {len(broadcasts)} broadcasts parsed"
        assert any(b["channel"] == "plenary" for b in broadcasts), "no plenary broadcasts"
        states = {s: sum(1 for b in broadcasts if b["state"] == s) for s in ("live", "upcoming")}
        # Watch pages of live broadcasts and recordings carry the player's HLS address.
        recording = next(
            b for b in broadcasts if b["state"] == "recording" and b["channel"] == "plenary"
        )
        watch_page = await client.async_external_text(broadcast_url(recording, "fi")) or ""
        stream = parse_stream_url(watch_page)
        session = parse_live_session(watch_page)
        assert session and session["speeches"] > 0, "no speeches on the plenary watch page"
        print(f"Session of {recording['path']}: {session['speeches']} speeches")
        assert stream and stream.endswith(".m3u8"), f"no stream address for {recording['path']}"
        print(f"Stream of {recording['path']}: {stream}")
        print(f"Broadcasts: {len(broadcasts)} listed, {states}, newest {broadcasts[0]['title']}")

        interests = parse_interests(profile, "fi")
        print(f"Interests of {person}: {interests['count']} items, {len(interests['gifts'])} gifts")

        print(f"OK: {len(members)} members, {total} votes, latest {latest.id} {latest.result}")
        print(f"Counts for {person} since {term}: {counts}")


if __name__ == "__main__":
    asyncio.run(main())
