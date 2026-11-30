"""S2 acceptance tests for player linking against the local database.

Skipped when the database is not reachable or the links are not built
(`fse build core` then `fse build link`). Evidence: docs/data-inspection/s2-player-linking.md.
"""

from decimal import Decimal
from pathlib import Path

import pytest

from fse.db import SQL_DIR

psycopg = pytest.importorskip("psycopg")

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def conn():
    from fse.db import connect

    try:
        c = connect()
    except psycopg.OperationalError as exc:
        pytest.skip(f"database not reachable: {exc}")
    try:
        n = c.execute("SELECT count(*) FROM core.player_link").fetchone()[0]
    except psycopg.Error:
        c.close()
        pytest.skip("link tables not created: run `fse db init`")
    if n == 0:
        c.close()
        pytest.skip("core.player_link is empty: run `fse build core` and `fse build link`")
    yield c
    c.close()


def test_coverage_meets_d1_target(conn):
    sql = (Path(SQL_DIR) / "queries" / "link_coverage.sql").read_text(encoding="utf-8")
    rows = {r[0]: r[1:] for r in conn.execute(sql).fetchall()}
    players, linked, with_value, share = rows["All"]
    assert (players, linked, with_value) == (1628, 1628, 1626)
    assert share >= Decimal("0.97")


def test_every_brighton_player_is_linked(conn):
    unlinked = conn.execute(
        "SELECT count(DISTINCT pm.player_id) FROM core.player_match_minutes pm"
        " JOIN core.wy_team t ON t.wy_id = pm.team_id AND t.name = 'Brighton & Hove Albion'"
        " LEFT JOIN core.player_link l ON l.wy_player_id = pm.player_id"
        " WHERE l.wy_player_id IS NULL"
    ).fetchone()[0]
    assert unlinked == 0


@pytest.mark.parametrize(
    ("wy_id", "tm_id", "tier"),
    [
        (8086, 49755, "club_surname_dob1y"),  # Dale Stephens: birth dates 183 days apart
        (14781, 30059, "first_name"),  # Lars Bender (twin, same club in 2017/18)
        (14803, 29993, "first_name"),  # Sven Bender
        (7941, 50935, "club_dob"),  # Javier Hernández = "Chicharito"
        (14763, 79642, "manual"),  # Shinji Okazaki: no birth date in Transfermarkt
        (25919, 45237, "manual"),  # Julian Palmieri: birth dates 375 days apart
    ],
)
def test_known_hard_cases(conn, wy_id, tm_id, tier):
    row = conn.execute(
        "SELECT tm_player_id, tier FROM core.player_link WHERE wy_player_id = %s", (wy_id,)
    ).fetchone()
    assert tuple(row) == (tm_id, tier)


def test_every_league_team_maps_to_one_club(conn):
    n, low = conn.execute(
        "SELECT count(*), count(*) FILTER (WHERE share < 0.9) FROM core.team_link"
    ).fetchone()
    assert (n, low) == (98, 0)


def test_population_is_fully_accounted_for(conn):
    linked = conn.execute("SELECT count(*) FROM core.player_link").fetchone()[0]
    review = conn.execute("SELECT count(*) FROM core.player_link_review").fetchone()[0]
    population = conn.execute(
        "SELECT count(DISTINCT pm.player_id) FROM core.player_match_minutes pm"
        " JOIN core.wy_match m ON m.wy_id = pm.match_id"
        " JOIN core.wy_competition c ON c.wy_id = m.competition_id AND c.is_club_league"
    ).fetchone()[0]
    assert linked + review == population
