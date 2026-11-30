-- S2 acceptance (D1): share of players with > 900 club-league minutes in 2017/18 that are linked to
-- Transfermarkt and have a market value as of DECISION_DATE (last valuation in the previous 365 days).
WITH population AS (
    SELECT pm.player_id, sum(pm.minutes) AS minutes, min(c.area_name) AS league
    FROM core.player_match_minutes pm
    JOIN core.wy_match m ON m.wy_id = pm.match_id
    JOIN core.wy_competition c ON c.wy_id = m.competition_id AND c.is_club_league
    GROUP BY pm.player_id
    HAVING sum(pm.minutes) > 900
),
valued AS (
    SELECT p.player_id, p.league, l.tm_player_id,
           (SELECT v.market_value_eur
            FROM core.tm_valuation v
            WHERE v.player_id = l.tm_player_id
              AND v.valued_on <= DATE '2018-06-30'
              AND v.valued_on > DATE '2018-06-30' - 365
            ORDER BY v.valued_on DESC
            LIMIT 1) AS value_2018
    FROM population p
    LEFT JOIN core.player_link l ON l.wy_player_id = p.player_id
)
SELECT coalesce(league, 'All') AS league,
       count(*) AS players,
       count(tm_player_id) AS linked,
       count(value_2018) AS with_value,
       round(count(value_2018)::numeric / count(*), 4) AS share_with_value
FROM valued
GROUP BY ROLLUP (league)
ORDER BY league IS NULL, league;
