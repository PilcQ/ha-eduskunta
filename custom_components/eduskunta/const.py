"""Constants for the Eduskunta integration."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Final

DOMAIN: Final = "eduskunta"
NAME: Final = "Eduskunta"

API_BASE: Final = "https://api.eduskunta.fi/api/v1"
MATTER_URL: Final = "https://www.eduskunta.fi/asiat-ja-aanestykset/valtiopaivaasiat/{}"
MEMBER_URL: Final = "https://www.eduskunta.fi/kansanedustajat-ja-toimielimet/kansanedustajat/{}"
PHOTO_URL: Final = "https://www.eduskunta.fi/api/memberImages/{}/jpg"
ATTRIBUTION: Final = "Data: Eduskunta open data (api.eduskunta.fi)"

CONF_MEMBERS: Final = "members"
CONF_CLOSE_MARGIN: Final = "close_margin"
CONF_NOTIFY_SERVICES: Final = "notify_services"
CONF_NOTIFY_EVENTS: Final = "notify_events"
DEFAULT_CLOSE_MARGIN: Final = 10

# Current electoral term. Updated from reference data at runtime; this is the fallback.
DEFAULT_TERM_START: Final = date(2023, 4, 5)

UPDATE_INTERVAL: Final = timedelta(minutes=10)
PROFILE_INTERVAL: Final = timedelta(hours=12)
TERM_STATS_INTERVAL: Final = timedelta(hours=3)
# Plenary agendas: how often to look for a newly published one, and how far back.
AGENDA_INTERVAL: Final = timedelta(minutes=30)
AGENDA_LOOKBACK: Final = timedelta(days=120)
# Roll call reports kept for the member statistics (about a month of sessions).
ROLL_CALL_COUNT: Final = 20
# Campaign funding disclosures: elections tried newest first, refreshed weekly.
FUNDING_ELECTIONS: Final = (2027, 2023)
FUNDING_INTERVAL: Final = timedelta(days=7)
# Lobbying contacts (avoimuusrekisteri.fi): half-year terms kept, refreshed weekly.
LOBBYING_TERMS: Final = 2
LOBBYING_INTERVAL: Final = timedelta(days=7)
# Speeches are checked like agendas; initiatives and questions every few hours.
SPEECH_INTERVAL: Final = timedelta(minutes=30)
INITIATIVE_INTERVAL: Final = timedelta(hours=3)
# Committee meetings looked ahead, and the period for the most active speakers.
MEETING_DAYS: Final = 14
SPEAKER_DAYS: Final = 30
SPEAKER_INTERVAL: Final = timedelta(hours=3)
# Background links from Wikidata, refreshed weekly.
WIKIDATA_INTERVAL: Final = timedelta(days=7)
DOCUMENT_URL: Final = "https://www.eduskunta.fi/valtiopaivaasiakirjat/{}"

# Votes fetched per search page. A vote with all 199 MPs is ~75 kB.
PAGE_SIZE: Final = 25
# Newest votes checked on every update.
LATEST_COUNT: Final = 25

STORAGE_VERSION: Final = 1

# Normalised ballot values. The API says "Jaa", "Ei", "Tyhjää" and "Poissa".
YES: Final = "yes"
NO: Final = "no"
BLANK: Final = "blank"
ABSENT: Final = "absent"
BALLOTS: Final = (YES, NO, BLANK, ABSENT)
API_BALLOT: Final = {YES: "Jaa", NO: "Ei", BLANK: "Tyhjää", ABSENT: "Poissa"}
# Ballots in words, for event data that goes straight into notifications.
BALLOT_TEXT: Final = {
    "fi": {YES: "Jaa", NO: "Ei", BLANK: "Tyhjää", ABSENT: "Poissa"},
    "sv": {YES: "Ja", NO: "Nej", BLANK: "Blankt", ABSENT: "Frånvarande"},
    "en": {YES: "Yes", NO: "No", BLANK: "Blank", ABSENT: "Absent"},
}

EVENT_NEW_VOTE: Final = "eduskunta_new_vote"
EVENT_MEMBER_VOTE: Final = "eduskunta_member_vote"
EVENT_MEMBER_SPEECH: Final = "eduskunta_member_speech"
EVENT_MEMBER_INITIATIVE: Final = "eduskunta_member_initiative"
EVENT_BROADCAST_STARTED: Final = "eduskunta_broadcast_started"
EVENT_MEMBER_SPEAKING: Final = "eduskunta_member_speaking"
# While a plenary session is live, the current speaker is checked this often.
LIVE_SPEAKER_INTERVAL: Final = timedelta(seconds=45)
