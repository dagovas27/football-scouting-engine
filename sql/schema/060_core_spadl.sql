-- SPADL actions converted from Wyscout events by `fse build spadl` (socceraction 1.5, ADR-0005).
-- Coordinates in metres on a 105 x 68 pitch, in the standard SPADL orientation: the home team attacks
-- left to right (towards x = 105) and the away team right to left, in every period. Use
-- socceraction's `play_left_to_right` to orient every action towards the acting team's attack.

CREATE TABLE IF NOT EXISTS core.spadl_actiontype (
    type_id   smallint PRIMARY KEY,
    type_name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS core.spadl_result (
    result_id   smallint PRIMARY KEY,
    result_name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS core.spadl_bodypart (
    bodypart_id   smallint PRIMARY KEY,
    bodypart_name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS core.spadl_action (
    game_id           integer  NOT NULL,   -- Wyscout match id
    action_id         integer  NOT NULL,   -- order within the match, from 0
    original_event_id bigint,              -- Wyscout event id; NULL for inserted dribbles
    period_id         smallint NOT NULL,   -- 1, 2, 3/4 extra time, 5 shoot-out
    time_seconds      double precision NOT NULL,   -- seconds since the start of the period
    team_id           integer  NOT NULL,
    player_id         integer  NOT NULL,
    start_x           real     NOT NULL,
    start_y           real     NOT NULL,
    end_x             real     NOT NULL,
    end_y             real     NOT NULL,
    type_id           smallint NOT NULL,
    result_id         smallint NOT NULL,
    bodypart_id       smallint NOT NULL,
    PRIMARY KEY (game_id, action_id)
);
CREATE INDEX IF NOT EXISTS spadl_action_player_idx ON core.spadl_action (player_id);
