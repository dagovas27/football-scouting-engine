"""S2 acceptance tests for SPADL actions against the local database.

Skipped when the database is not reachable or `fse build spadl` has not run.
Evidence: docs/data-inspection/s2-spadl.md.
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
        n = c.execute("SELECT count(*) FROM core.spadl_action").fetchone()[0]
    except psycopg.Error:
        c.close()
        pytest.skip("SPADL tables not created: run `fse db init`")
    if n == 0:
        c.close()
        pytest.skip("core.spadl_action is empty: run `fse build spadl`")
    yield c
    c.close()


def test_every_match_is_converted(conn):
    n_games, n_actions = conn.execute(
        "SELECT count(DISTINCT game_id), count(*) FROM core.spadl_action"
    ).fetchone()
    assert n_games == 1941
    assert n_actions == 2464084


def test_goals_match_official_scores(conn):
    sql = (Path(SQL_DIR) / "queries" / "spadl_goals_vs_score.sql").read_text(encoding="utf-8")
    rows = {r[0]: r[1:] for r in conn.execute(sql).fetchall()}
    team_matches, exact, share, official, spadl = rows["club leagues"]
    assert (team_matches, exact) == (3652, 3648)  # 4 goals Wyscout records on a corner or a save
    assert official - spadl == 4
    assert rows["World Cup / Euro"][2] == Decimal("1.0000")


def test_home_team_attacks_left_to_right(conn):
    rows = conn.execute(
        "WITH home AS (SELECT r.wy_id AS game_id, kv.key::integer AS team_id"
        "  FROM raw.wy_matches r, jsonb_each(r.teams_data) kv WHERE kv.value ->> 'side' = 'home')"
        " SELECT h.team_id IS NOT NULL, avg((a.start_x > 52.5)::int)"
        " FROM core.spadl_action a LEFT JOIN home h ON h.game_id = a.game_id"
        "  AND h.team_id = a.team_id WHERE a.type_id = 11 GROUP BY 1"
    ).fetchall()
    share_in_right_half = dict(rows)
    assert share_in_right_half[True] > Decimal("0.99")
    assert share_in_right_half[False] < Decimal("0.01")


def test_coordinates_inside_the_pitch(conn):
    lo_x, hi_x, lo_y, hi_y = conn.execute(
        "SELECT min(least(start_x, end_x)), max(greatest(start_x, end_x)),"
        " min(least(start_y, end_y)), max(greatest(start_y, end_y)) FROM core.spadl_action"
    ).fetchone()
    assert (lo_x, hi_x, lo_y, hi_y) == (0, 105, 0, 68)


def test_brighton_goals_2017_18(conn):
    # Brighton scored 34 league goals in 2017/18: 33 from shots plus 1 own goal by an opponent.
    shots, own_goals = conn.execute(
        "WITH b AS (SELECT wy_id FROM core.wy_team WHERE name = 'Brighton & Hove Albion'),"
        " g AS (SELECT DISTINCT match_id FROM core.player_match_minutes, b WHERE team_id = b.wy_id)"
        " SELECT count(*) FILTER (WHERE a.team_id = b.wy_id AND a.type_id IN (11, 12, 13)"
        "                          AND a.result_id = 1),"
        "        count(*) FILTER (WHERE a.team_id <> b.wy_id AND a.result_id = 3)"
        " FROM core.spadl_action a JOIN g ON g.match_id = a.game_id, b"
    ).fetchone()
    assert (shots, own_goals) == (33, 1)
