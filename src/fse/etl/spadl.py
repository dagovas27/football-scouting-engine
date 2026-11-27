"""Wyscout events -> SPADL actions with socceraction (ADR-0005).

Events are read from ``raw.wy_events`` one match at a time, mapped to the column layout that
``socceraction.spadl.wyscout.convert_to_actions`` expects, converted, and copied into
``core.spadl_action``. The whole rebuild runs in one transaction (idempotent).
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Iterable

import pandas as pd
import psycopg

# socceraction 1.5 emits pandas/pandera deprecation warnings on import and on every conversion.
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)
from socceraction.spadl import config as spadl_config  # noqa: E402
from socceraction.spadl import wyscout as spadl_wyscout  # noqa: E402

PERIODS = {"1H": 1, "2H": 2, "E1": 3, "E2": 4, "P": 5}

EVENT_COLUMNS = [
    "event_id",
    "game_id",
    "period_id",
    "milliseconds",
    "team_id",
    "player_id",
    "type_id",
    "type_name",
    "subtype_id",
    "subtype_name",
    "positions",
    "tags",
]

ACTION_COLUMNS = [
    "game_id",
    "action_id",
    "original_event_id",
    "period_id",
    "time_seconds",
    "team_id",
    "player_id",
    "start_x",
    "start_y",
    "end_x",
    "end_y",
    "type_id",
    "result_id",
    "bodypart_id",
]

_EVENTS_SQL = """
SELECT id, match_id, match_period, event_sec, team_id, player_id,
       event_id, event_name, sub_event_id, sub_event_name, positions, tags
FROM raw.wy_events
WHERE match_id = %s
"""


def events_frame(rows: Iterable[tuple]) -> pd.DataFrame:
    """Map raw.wy_events rows to the socceraction Wyscout event layout, in match order."""
    df = pd.DataFrame(
        list(rows),
        columns=[
            "event_id",
            "game_id",
            "match_period",
            "event_sec",
            "team_id",
            "player_id",
            "type_id",
            "type_name",
            "subtype_id",
            "subtype_name",
            "positions",
            "tags",
        ],
    )
    df["period_id"] = df["match_period"].map(PERIODS)
    if df["period_id"].isna().any():
        bad = sorted(df.loc[df["period_id"].isna(), "match_period"].unique())
        raise ValueError(f"unknown match periods: {bad}")
    df["milliseconds"] = df["event_sec"] * 1000
    # Some events (e.g. "Interruption") have no sub-event; socceraction expects 0 there.
    df["subtype_id"] = pd.to_numeric(df["subtype_id"]).fillna(0).astype(int)
    df = df.sort_values(["period_id", "event_sec", "event_id"], kind="stable")
    return df[EVENT_COLUMNS].reset_index(drop=True)


def convert_match(rows: Iterable[tuple], home_team_id: int) -> pd.DataFrame:
    """SPADL actions of one match, with the columns of core.spadl_action."""
    actions = spadl_wyscout.convert_to_actions(events_frame(rows), home_team_id)
    actions["original_event_id"] = pd.to_numeric(actions["original_event_id"], errors="coerce")
    return actions[ACTION_COLUMNS]


def _records(actions: pd.DataFrame) -> Iterable[tuple]:
    for row in actions.itertuples(index=False, name=None):
        event_id = row[2]
        yield (*row[:2], None if pd.isna(event_id) else int(event_id), *row[3:])


def _load_lookups(cur: psycopg.Cursor) -> None:
    cur.execute("TRUNCATE core.spadl_actiontype, core.spadl_result, core.spadl_bodypart")
    for table, frame in (
        ("spadl_actiontype", spadl_config.actiontypes_df()),
        ("spadl_result", spadl_config.results_df()),
        ("spadl_bodypart", spadl_config.bodyparts_df()),
    ):
        cur.executemany(
            f"INSERT INTO core.{table} VALUES (%s, %s)",
            list(frame.itertuples(index=False, name=None)),
        )


def build_spadl(
    conn: psycopg.Connection, progress: Callable[[int, int], None] | None = None
) -> tuple[int, int]:
    """Rebuild core.spadl_action for every match in core.wy_match. Returns (matches, actions)."""
    matches = conn.execute(
        "SELECT r.wy_id, (SELECT kv.key::integer FROM jsonb_each(r.teams_data) kv"
        "                 WHERE kv.value ->> 'side' = 'home')"
        " FROM raw.wy_matches r JOIN core.wy_match m ON m.wy_id = r.wy_id ORDER BY r.wy_id"
    ).fetchall()
    total = 0
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("TRUNCATE core.spadl_action")
        _load_lookups(cur)
        cols = ", ".join(ACTION_COLUMNS)
        for i, (match_id, home_team_id) in enumerate(matches, start=1):
            rows = conn.execute(_EVENTS_SQL, (match_id,)).fetchall()
            actions = convert_match(rows, home_team_id)
            with cur.copy(f"COPY core.spadl_action ({cols}) FROM STDIN") as copy:
                for record in _records(actions):
                    copy.write_row(record)
            total += len(actions)
            if progress:
                progress(i, len(matches))
    return len(matches), total
