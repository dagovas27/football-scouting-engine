"""Unit tests for the Wyscout -> SPADL mapping (no database)."""

import pytest

from fse.etl.spadl import ACTION_COLUMNS, EVENT_COLUMNS, convert_match, events_frame

HOME, AWAY, MATCH = 1, 2, 99


def event(eid, period, sec, team, player, type_id, type_name, sub_id, sub_name, pos, tags=()):
    positions = [{"x": x, "y": y} for x, y in pos]
    return (
        eid,
        MATCH,
        period,
        sec,
        team,
        player,
        type_id,
        type_name,
        sub_id,
        sub_name,
        positions,
        [{"id": t} for t in tags],
    )


# Kick-off pass, a home goal (shot tagged 101 goal / 1801 accurate), and a second-half pass.
EVENTS = [
    event(3, "2H", 1.0, AWAY, 20, 8, "Pass", 85, "Simple pass", [(50, 50), (40, 50)], [1801]),
    event(2, "1H", 20.0, HOME, 11, 10, "Shot", 100, "Shot", [(90, 50), (100, 100)], [101, 1801]),
    event(1, "1H", 2.0, HOME, 10, 8, "Pass", 85, "Simple pass", [(50, 50), (70, 40)], [1801]),
]


def test_events_frame_maps_periods_orders_events_and_keeps_columns():
    df = events_frame(EVENTS)
    assert list(df.columns) == EVENT_COLUMNS
    assert df["event_id"].tolist() == [1, 2, 3]  # period, then time
    assert df["period_id"].tolist() == [1, 1, 2]
    assert df["milliseconds"].tolist() == [2000.0, 20000.0, 1000.0]


def test_events_frame_fills_missing_sub_event_with_zero():
    rows = [event(1, "1H", 1.0, HOME, 0, 5, "Interruption", None, "", [(0, 0)])]
    assert events_frame(rows)["subtype_id"].tolist() == [0]


def test_events_frame_rejects_unknown_periods():
    with pytest.raises(ValueError, match="unknown match periods"):
        events_frame([event(1, "3H", 1.0, HOME, 10, 8, "Pass", 85, "Simple pass", [(50, 50)])])


def test_convert_match_produces_spadl_actions_in_home_orientation():
    actions = convert_match(EVENTS, HOME)
    assert list(actions.columns) == ACTION_COLUMNS
    shot = actions[actions["type_id"] == 11].iloc[0]
    assert (shot["team_id"], shot["result_id"]) == (HOME, 1)  # successful shot = goal
    assert shot["start_x"] > 52.5  # home team attacks left to right
    away_pass = actions[actions["team_id"] == AWAY].iloc[0]
    # Backward away pass (x 50 -> 40, team-relative in Wyscout) points to +x once mirrored.
    assert away_pass["end_x"] > away_pass["start_x"]
    assert actions["action_id"].tolist() == list(range(len(actions)))
