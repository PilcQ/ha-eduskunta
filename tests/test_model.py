"""Unit tests for vote summaries and statistics."""

from __future__ import annotations

from custom_components.eduskunta.model import (
    VoteSummary,
    chamber_attendance,
    member_stats,
    newest_first,
    parse_ballot,
    summarize,
)

from .conftest import make_vote

# Kilpi votes against the kok majority; the sd pair is split, so sd has no majority.
BALLOTS = {
    "1432": "no",
    "1504": "yes",
    "1500": "yes",
    "970": "no",
    "971": "yes",
    "1306": "absent",
}


def test_parse_ballot() -> None:
    assert parse_ballot({"fi": "Jaa", "sv": "Ja"}) == "yes"
    assert parse_ballot({"fi": "Tyhjää"}) == "blank"
    assert parse_ballot("Poissa") == "absent"
    assert parse_ballot({"sv": "Nej"}) == "no"
    assert parse_ballot("?") is None
    assert parse_ballot(None) is None


def test_summarize() -> None:
    vote = summarize(make_vote(133, 41, BALLOTS))
    assert vote.id == "2026-133-41"
    assert (vote.yes, vote.no, vote.blank, vote.absent, vote.total) == (3, 2, 0, 1, 6)
    assert vote.result == "3–2"
    assert vote.margin == 1
    assert vote.passed
    assert vote.matter["fi"] == "HE 280/2026 vp"
    assert vote.groups["1432"] == "kok"
    assert vote.group_names["kok"]["fi"].startswith("Kansallisen")
    # Round trip through storage.
    assert VoteSummary.from_dict(vote.to_dict()) == vote


def test_majority_and_deviation() -> None:
    vote = summarize(make_vote(133, 41, BALLOTS))
    majority = vote.majority()
    assert majority["kok"] == "yes"
    assert majority["sd"] is None  # tie
    assert "r" not in majority  # only member absent
    assert vote.deviated("1432") is True
    assert vote.deviated("1504") is False
    assert vote.deviated("970") is None  # group had no majority
    assert vote.deviated("1306") is None  # absent
    assert vote.deviated("999") is None  # not in the vote


def test_member_stats_and_chamber() -> None:
    votes = newest_first(
        [
            summarize(make_vote(133, 41, BALLOTS, when="2026-12-15T10:31:00+02:00")),
            summarize(
                make_vote(
                    133,
                    40,
                    {**BALLOTS, "1432": "yes", "1306": "yes"},
                    when="2026-12-15T10:20:00+02:00",
                )
            ),
            summarize(
                make_vote(132, 1, {**BALLOTS, "1432": "absent"}, when="2026-12-12T10:00:00+02:00")
            ),
            summarize(make_vote(131, 1, BALLOTS, cancelled=True)),
        ]
    )
    assert [v.id for v in votes] == ["2026-133-41", "2026-133-40", "2026-132-1"]
    stats = member_stats(votes, "1432")
    assert (stats.votes, stats.yes, stats.no, stats.absent) == (3, 1, 1, 1)
    assert stats.attendance == 66.7
    assert stats.comparable == 2
    assert stats.deviations == 1
    assert stats.deviation_rate == 50.0
    assert stats.last_deviation == "2026-133-41"
    assert stats.share("yes") == 33.3
    # 18 seats, 2 + 0 + 1 absent.
    assert chamber_attendance(votes) == round(100 * 15 / 18, 1)
    assert member_stats(votes, "999").attendance is None
