"""Entity resolution Wyscout <-> Transfermarkt players and clubs (ADR-0004, decision D1).

Population: Wyscout players with minutes in the five club leagues of 2017/18.

Pass 1, exact birth date. Candidates are Transfermarkt players born the same day; tiers in order,
the first tier with any match decides:
  1. ``strict``          normalised last names are equal;
  2. ``surname_token``   the last names share a token;
  3. ``any_name_token``  any first/middle/last/short-name token is shared (mononyms, nicknames).
A tier with one candidate links. With several candidates, a unique first-name match links
(``first_name``: twins such as Lars and Sven Bender); otherwise the player is ``ambiguous``.

Pass 2, clubs. Each Wyscout team is mapped to the Transfermarkt club most of its pass-1 players
appeared for between 2017-07-01 and DECISION_DATE.

Pass 3, club fallback for players still unlinked; candidates must have played for the mapped club:
  4. ``club_disambiguated``  one of the ambiguous candidates played for the club;
  5. ``club_surname_dob1y``  last names equal or share a token, birth dates at most 366 days apart;
  6. ``club_name_dob1y``     any name token shared, birth dates at most 366 days apart (nicknames);
  7. ``club_dob``            same birth date, no shared name (Chicharito, Zanka).
The first tier with any candidate decides; several candidates there send the player to review.

A Transfermarkt player can be linked to one Wyscout player only; when two claim it, the better tier
keeps it and an equal-tier clash sends both to review. Manual overrides win over every tier.
"""

from __future__ import annotations

import csv
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import psycopg

from fse import DECISION_DATE

SEASON_START = "2017-07-01"
DOB_WINDOW_DAYS = 366
OVERRIDES_FILE = Path(__file__).resolve().parents[3] / "config" / "player_link_overrides.csv"

TIERS = (
    "manual",
    "strict",
    "surname_token",
    "any_name_token",
    "first_name",
    "club_disambiguated",
    "club_surname_dob1y",
    "club_name_dob1y",
    "club_dob",
)
_RANK = {t: i for i, t in enumerate(TIERS)}

# Letters NFKD does not decompose into ASCII.
_SPECIAL = str.maketrans(
    {
        "ß": "ss",
        "ø": "o",
        "Ø": "o",
        "ł": "l",
        "Ł": "l",
        "đ": "d",
        "Đ": "d",
        "æ": "ae",
        "Æ": "ae",
        "œ": "oe",
        "Œ": "oe",
        "þ": "th",
        "Þ": "th",
        "ð": "d",
        "Ð": "d",
        "ı": "i",
        "­": "",
    }
)
_APOSTROPHES = str.maketrans("", "", "'\u2019`\u00b4")  # N'Diaye -> ndiaye
# fmt: off
PARTICLES = frozenset({
    "de", "da", "do", "dos", "das", "del", "della", "delle", "di", "du", "van", "von", "der", "den",
    "ter", "la", "le", "el", "al", "y", "e", "junior", "jr", "filho", "neto", "sobrinho",
})
# fmt: on


def normalize(name: str | None) -> str:
    """Lower-case ASCII with accents and special letters folded; separators become spaces."""
    if not name:
        return ""
    folded = unicodedata.normalize("NFKD", name.translate(_SPECIAL).translate(_APOSTROPHES))
    ascii_only = "".join(c for c in folded if not unicodedata.combining(c))
    cleaned = "".join(c if c.isalnum() else " " for c in ascii_only.lower())
    return " ".join(cleaned.split())


def tokens(*names: str | None) -> frozenset[str]:
    """Name tokens of two or more letters, without particles such as 'de' or 'van'."""
    out = set()
    for n in names:
        out.update(t for t in normalize(n).split() if len(t) > 1 and t not in PARTICLES)
    return frozenset(out)


@dataclass(frozen=True)
class WyPlayer:
    wy_id: int
    first_name: str | None
    middle_name: str | None
    last_name: str | None
    short_name: str | None
    birth_date: date | None
    teams: frozenset[int] = frozenset()  # Wyscout club-league teams in 2017/18


@dataclass(frozen=True)
class TmPlayer:
    tm_id: int
    first_name: str | None
    last_name: str | None
    name: str
    birth_date: date | None
    clubs: frozenset[int] = frozenset()  # Transfermarkt clubs played for in 2017/18


@dataclass
class Match:
    tier: str | None = None
    tm_id: int | None = None
    candidates: tuple[int, ...] = ()  # set when the decisive tier had several candidates


@dataclass
class LinkResult:
    links: dict[int, tuple[int, str]] = field(default_factory=dict)  # wy_id -> (tm_id, tier)
    review: dict[int, tuple[str, tuple[int, ...]]] = field(default_factory=dict)
    team_links: dict[int, tuple[int, int, float]] = field(default_factory=dict)


def _surname_match(wy: WyPlayer, tm: TmPlayer) -> str | None:
    wy_last, tm_last = normalize(wy.last_name), normalize(tm.last_name or tm.name)
    if wy_last and wy_last == tm_last:
        return "strict"
    if tokens(wy.last_name) & tokens(tm.last_name or tm.name):
        return "surname_token"
    return None


def _name_match(wy: WyPlayer, tm: TmPlayer) -> str | None:
    tier = _surname_match(wy, tm)
    if tier is None and tokens(wy.first_name, wy.middle_name, wy.last_name, wy.short_name) & tokens(
        tm.first_name, tm.last_name, tm.name
    ):
        tier = "any_name_token"
    return tier


def _first_name_match(wy: WyPlayer, hits: list[TmPlayer]) -> int | None:
    """The only candidate whose first name shares a token with the Wyscout first name."""
    first = tokens(wy.first_name, wy.middle_name)
    same = [tm.tm_id for tm in hits if first & tokens(tm.first_name)]
    return same[0] if len(same) == 1 else None


def match_by_dob(wy: WyPlayer, candidates: Iterable[TmPlayer]) -> Match:
    """Pass 1: apply the name tiers to the Transfermarkt players born the same day."""
    by_tier: dict[str, list[TmPlayer]] = defaultdict(list)
    for tm in candidates:
        tier = _name_match(wy, tm)
        if tier:
            by_tier[tier].append(tm)
    for tier in ("strict", "surname_token", "any_name_token"):
        hits = by_tier.get(tier)
        if hits:
            if len(hits) == 1:
                return Match(tier, hits[0].tm_id)
            chosen = _first_name_match(wy, hits)
            if chosen is not None:
                return Match("first_name", chosen)
            return Match(candidates=tuple(sorted(tm.tm_id for tm in hits)))
    return Match()


def infer_team_links(
    links: Mapping[int, int],
    wy_teams: Mapping[int, frozenset[int]],
    tm_clubs: Mapping[int, frozenset[int]],
) -> dict[int, tuple[int, int, float]]:
    """Map each Wyscout team to the Transfermarkt club most of its linked players played for.

    Returns wy_team_id -> (tm_club_id, votes, share). A club claimed by two teams keeps the
    team with more votes.
    """
    votes: dict[int, Counter[int]] = defaultdict(Counter)
    linked_per_team: Counter[int] = Counter()
    for wy_id, tm_id in links.items():
        for team in wy_teams.get(wy_id, ()):
            linked_per_team[team] += 1
            for club in tm_clubs.get(tm_id, ()):
                votes[team][club] += 1
    best: dict[int, tuple[int, int, float]] = {}
    for team, counter in votes.items():
        club, n = counter.most_common(1)[0]
        best[team] = (club, n, n / linked_per_team[team])
    by_club: dict[int, list[int]] = defaultdict(list)
    for team, (club, _, _) in best.items():
        by_club[club].append(team)
    for _club, teams in by_club.items():
        if len(teams) > 1:
            keep = max(teams, key=lambda t: best[t][1])
            for t in teams:
                if t != keep:
                    del best[t]
    return best


def match_by_club(
    wy: WyPlayer,
    previous: Match,
    pool: Iterable[TmPlayer],
    clubs: frozenset[int],
) -> Match:
    """Pass 3: fallback among Transfermarkt players who played for the mapped 2017/18 club."""
    if not clubs:
        return previous
    if previous.candidates:
        at_club = [tm.tm_id for tm in pool if tm.tm_id in previous.candidates and tm.clubs & clubs]
        if len(at_club) == 1:
            return Match("club_disambiguated", at_club[0])
        return previous
    if wy.birth_date is None:
        return Match()
    by_tier: dict[str, list[int]] = defaultdict(list)
    for tm in pool:
        if not tm.clubs & clubs or tm.birth_date is None:
            continue
        gap = abs((tm.birth_date - wy.birth_date).days)
        if gap > DOB_WINDOW_DAYS:
            continue
        name_tier = _name_match(wy, tm)
        if name_tier in ("strict", "surname_token"):
            by_tier["club_surname_dob1y"].append(tm.tm_id)
        elif name_tier == "any_name_token":
            by_tier["club_name_dob1y"].append(tm.tm_id)
        elif gap == 0:
            by_tier["club_dob"].append(tm.tm_id)
    for tier in ("club_surname_dob1y", "club_name_dob1y", "club_dob"):
        hits = by_tier.get(tier)
        if hits:
            if len(hits) == 1:
                return Match(tier, hits[0])
            return Match(candidates=tuple(sorted(hits)))
    return Match()


def resolve(
    wy_players: Iterable[WyPlayer],
    tm_players: Iterable[TmPlayer],
    overrides: Mapping[int, int] | None = None,
) -> LinkResult:
    """Run the three passes and return links, review list and team links."""
    wy_list = list(wy_players)
    tm_by_id = {tm.tm_id: tm for tm in tm_players}
    by_dob: dict[date, list[TmPlayer]] = defaultdict(list)
    by_club: dict[int, list[TmPlayer]] = defaultdict(list)
    for tm in tm_by_id.values():
        if tm.birth_date:
            by_dob[tm.birth_date].append(tm)
        for club in tm.clubs:
            by_club[club].append(tm)
    overrides = dict(overrides or {})

    matches: dict[int, Match] = {}
    for wy in wy_list:
        if wy.wy_id in overrides:
            matches[wy.wy_id] = Match("manual", overrides[wy.wy_id])
        elif wy.birth_date:
            matches[wy.wy_id] = match_by_dob(wy, by_dob.get(wy.birth_date, ()))
        else:
            matches[wy.wy_id] = Match()

    first_pass = {w: m.tm_id for w, m in matches.items() if m.tm_id is not None}
    team_links = infer_team_links(
        first_pass,
        {wy.wy_id: wy.teams for wy in wy_list},
        {tm_id: tm.clubs for tm_id, tm in tm_by_id.items()},
    )

    for wy in wy_list:
        m = matches[wy.wy_id]
        if m.tm_id is not None:
            continue
        clubs = frozenset(team_links[t][0] for t in wy.teams if t in team_links)
        pool = {tm.tm_id: tm for c in clubs for tm in by_club.get(c, ())}.values()
        matches[wy.wy_id] = match_by_club(wy, m, pool, clubs)

    result = LinkResult(team_links=team_links)
    claims: dict[int, list[int]] = defaultdict(list)
    for wy_id, m in matches.items():
        if m.tm_id is not None:
            claims[m.tm_id].append(wy_id)
        elif m.candidates:
            result.review[wy_id] = ("ambiguous", m.candidates)
        else:
            result.review[wy_id] = ("no_candidate", ())
    for tm_id, wy_ids in claims.items():
        ranked = sorted(wy_ids, key=lambda w: _RANK[matches[w].tier])
        best = ranked[0]
        if len(ranked) > 1 and _RANK[matches[ranked[1]].tier] == _RANK[matches[best].tier]:
            for w in ranked:
                result.review[w] = ("conflict", (tm_id,))
            continue
        result.links[best] = (tm_id, matches[best].tier)
        for w in ranked[1:]:
            result.review[w] = ("conflict", (tm_id,))
    return result


def read_overrides(path: Path = OVERRIDES_FILE) -> dict[int, int]:
    """Manual links: CSV with columns wy_player_id, tm_player_id, note."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        rows = csv.DictReader(line for line in f if not line.startswith("#"))
        return {int(r["wy_player_id"]): int(r["tm_player_id"]) for r in rows}


_WY_SQL = """
SELECT p.wy_id, p.first_name, p.middle_name, p.last_name, p.short_name, p.birth_date,
       array_agg(DISTINCT pm.team_id)
FROM core.player_match_minutes pm
JOIN core.wy_match m ON m.wy_id = pm.match_id
JOIN core.wy_competition c ON c.wy_id = m.competition_id AND c.is_club_league
JOIN core.wy_player p ON p.wy_id = pm.player_id
GROUP BY p.wy_id
"""

_TM_SQL = """
SELECT p.tm_id, p.first_name, p.last_name, p.name, p.birth_date,
       coalesce(array_agg(DISTINCT a.club_id) FILTER (WHERE a.club_id IS NOT NULL), '{}')
FROM core.tm_player p
LEFT JOIN core.tm_appearance a
       ON a.player_id = p.tm_id AND a.played_on BETWEEN %s AND %s
GROUP BY p.tm_id
"""


def build_links(conn: psycopg.Connection, overrides_path: Path = OVERRIDES_FILE) -> LinkResult:
    """Rebuild core.team_link, core.player_link and core.player_link_review in one transaction."""
    wy = [
        WyPlayer(r[0], r[1], r[2], r[3], r[4], r[5], frozenset(r[6]))
        for r in conn.execute(_WY_SQL).fetchall()
    ]
    tm = [
        TmPlayer(r[0], r[1], r[2], r[3], r[4], frozenset(r[5]))
        for r in conn.execute(_TM_SQL, (SEASON_START, DECISION_DATE)).fetchall()
    ]
    result = resolve(wy, tm, read_overrides(overrides_path))
    dob = {p.wy_id: p.birth_date for p in wy}
    tm_dob = {p.tm_id: p.birth_date for p in tm}
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("TRUNCATE core.team_link, core.player_link, core.player_link_review")
        cur.executemany(
            "INSERT INTO core.team_link VALUES (%s, %s, %s, %s)",
            [(t, c, n, round(s, 4)) for t, (c, n, s) in result.team_links.items()],
        )
        cur.executemany(
            "INSERT INTO core.player_link VALUES (%s, %s, %s, %s)",
            [
                (w, t, tier, _diff(tm_dob.get(t), dob.get(w)))
                for w, (t, tier) in result.links.items()
            ],
        )
        cur.executemany(
            "INSERT INTO core.player_link_review VALUES (%s, %s, %s)",
            [(w, reason, list(c)) for w, (reason, c) in result.review.items()],
        )
    return result


def _diff(a: date | None, b: date | None) -> int | None:
    return None if a is None or b is None else (a - b).days
