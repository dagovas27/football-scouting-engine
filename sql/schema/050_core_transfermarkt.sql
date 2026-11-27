-- Core Transfermarkt entities, typed, built from raw by `fse build core`.
-- Only static player attributes are kept: current club, current value and contract expiry are later
-- snapshots that would leak the future (Phase 0, Q4). History comes from valuations and appearances.

CREATE TABLE IF NOT EXISTS core.tm_player (
    tm_id        integer PRIMARY KEY,
    first_name   text,
    last_name    text,
    name         text NOT NULL,
    birth_date   date,
    position     text,   -- Goalkeeper / Defender / Midfield / Attack / Missing
    sub_position text,
    foot         text,
    height_cm    integer
);

CREATE TABLE IF NOT EXISTS core.tm_club (
    tm_id                   integer PRIMARY KEY,
    name                    text NOT NULL,
    domestic_competition_id text
);

CREATE TABLE IF NOT EXISTS core.tm_valuation (
    player_id        integer NOT NULL,
    valued_on        date    NOT NULL,
    market_value_eur bigint  NOT NULL,
    PRIMARY KEY (player_id, valued_on)
);

CREATE TABLE IF NOT EXISTS core.tm_appearance (
    appearance_id  text    PRIMARY KEY,
    game_id        integer NOT NULL,
    player_id      integer NOT NULL,
    club_id        integer NOT NULL,
    played_on      date    NOT NULL,
    competition_id text    NOT NULL,
    minutes_played integer,
    goals          integer,
    assists        integer,
    yellow_cards   integer,
    red_cards      integer
);
CREATE INDEX IF NOT EXISTS tm_appearance_player_idx ON core.tm_appearance (player_id, played_on);

-- Entity resolution Wyscout <-> Transfermarkt, rebuilt by `fse build link` (ADR-0004).
-- No foreign keys: `fse build core` truncates the entity tables and the links are rebuilt after it.
CREATE TABLE IF NOT EXISTS core.team_link (
    wy_team_id integer PRIMARY KEY,
    tm_club_id integer NOT NULL UNIQUE,
    votes      integer NOT NULL,   -- linked players supporting this pair
    share      numeric NOT NULL    -- votes / linked players of the Wyscout team
);

CREATE TABLE IF NOT EXISTS core.player_link (
    wy_player_id  integer PRIMARY KEY,
    tm_player_id  integer NOT NULL UNIQUE,
    tier          text    NOT NULL,
    dob_diff_days integer           -- Transfermarkt minus Wyscout birth date
);

-- Players of the linking population that stay unlinked, with the reason, for manual review.
CREATE TABLE IF NOT EXISTS core.player_link_review (
    wy_player_id  integer PRIMARY KEY,
    reason        text    NOT NULL,   -- no_candidate / ambiguous / conflict
    candidates    integer[] NOT NULL DEFAULT '{}'
);
