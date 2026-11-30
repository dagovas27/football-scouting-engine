-- SPADL sanity check: goals per team and match from SPADL actions vs the official Wyscout score.
-- Goals = successful shots, penalties and free-kick shots outside the shoot-out (period 5),
-- plus own goals of the opponent. Official score = teamsData.score (90 minutes), or scoreET when the
-- match went to extra time (scoreET is the cumulative score after extra time, without the shoot-out).
-- Known differences (docs/data-inspection/s2-spadl.md): 4 club-league goals that Wyscout records on a
-- corner or a goalkeeper save instead of a shot event.
WITH official AS (
    SELECT r.wy_id AS game_id, kv.key::integer AS team_id, c.is_club_league,
           (kv.value ->> CASE WHEN r.duration = 'Regular' THEN 'score' ELSE 'scoreET' END)::integer
               AS score
    FROM raw.wy_matches r
    JOIN core.wy_competition c ON c.wy_id = r.competition_id
    CROSS JOIN LATERAL jsonb_each(r.teams_data) AS kv
),
scored AS (
    SELECT game_id, team_id, count(*) AS goals
    FROM core.spadl_action
    WHERE type_id IN (11, 12, 13) AND result_id = 1 AND period_id < 5
    GROUP BY 1, 2
),
own_goals AS (
    SELECT game_id, team_id, count(*) AS own_goals
    FROM core.spadl_action
    WHERE result_id = 3
    GROUP BY 1, 2
),
compared AS (
    SELECT o.game_id, o.team_id, o.is_club_league, o.score,
           coalesce(s.goals, 0)
           + coalesce((SELECT sum(og.own_goals) FROM own_goals og
                       WHERE og.game_id = o.game_id AND og.team_id <> o.team_id), 0) AS spadl_goals
    FROM official o
    LEFT JOIN scored s ON s.game_id = o.game_id AND s.team_id = o.team_id
)
SELECT CASE WHEN is_club_league THEN 'club leagues' ELSE 'World Cup / Euro' END AS scope,
       count(*) AS team_matches,
       count(*) FILTER (WHERE spadl_goals = score) AS exact,
       round(count(*) FILTER (WHERE spadl_goals = score)::numeric / count(*), 4) AS exact_share,
       sum(score) AS official_goals,
       sum(spadl_goals) AS spadl_goals
FROM compared
GROUP BY is_club_league
ORDER BY is_club_league DESC;
