-- Rebuild core Transfermarkt tables from raw (all-TEXT columns). Run by `fse build core`.

TRUNCATE core.tm_appearance, core.tm_valuation, core.tm_club, core.tm_player;

INSERT INTO core.tm_player (tm_id, first_name, last_name, name, birth_date, position, sub_position,
                            foot, height_cm)
SELECT player_id::integer,
       nullif(btrim(first_name), ''),
       nullif(btrim(last_name), ''),
       btrim(name),
       left(date_of_birth, 10)::date,
       position,
       sub_position,
       foot,
       nullif(height_in_cm, '')::numeric::integer
FROM raw.tm_players;

INSERT INTO core.tm_club (tm_id, name, domestic_competition_id)
SELECT club_id::integer, btrim(name), domestic_competition_id
FROM raw.tm_clubs;

INSERT INTO core.tm_valuation (player_id, valued_on, market_value_eur)
SELECT player_id::integer, date::date, market_value_in_eur::bigint
FROM raw.tm_player_valuations;

INSERT INTO core.tm_appearance (appearance_id, game_id, player_id, club_id, played_on,
                                competition_id, minutes_played, goals, assists, yellow_cards,
                                red_cards)
SELECT appearance_id, game_id::integer, player_id::integer, player_club_id::integer, date::date,
       competition_id, minutes_played::integer, goals::integer, assists::integer,
       yellow_cards::integer, red_cards::integer
FROM raw.tm_appearances;
