# ADR-0005 — Wyscout → SPADL conversion with socceraction

**Status:** Accepted · **Date:** 2026-11-27

## Context

S3 trains an own xG model and VAEP; S4 and S7 compute per-90 and style metrics. All of them need the
Wyscout event stream in a uniform action format. SPADL (Decroos et al., 2019) is the standard
representation for VAEP and is what `socceraction` implements, including a converter for the public
Wyscout dataset. Approved dependencies on 2026-11-27: `pandas` and `socceraction`.

## Decision

- **Library:** `socceraction` 1.5.3 (`>=1.5.3,<1.6`) with `pandas` 2.3 (`>=2.3,<2.4`). socceraction 1.5
  requires numpy < 2. Its dependency `pandera` 0.17 imports `multimethod.overload`, removed in
  multimethod 2, so `pyproject.toml` constrains `multimethod<2` (a version constraint, not a new package).
- **Input mapping:** `raw.wy_events` is read one match at a time and mapped to the layout of
  socceraction's Wyscout loader (`fse.etl.spadl.events_frame`): periods `1H/2H/E1/E2/P` → 1–5,
  `event_sec` → milliseconds, a missing sub-event id → 0, events ordered by period, time and event id.
  The socceraction file loaders are not used: they read the original JSON layout, while our source of
  truth is the database.
- **Storage:** `core.spadl_action` (one row per action, `PRIMARY KEY (game_id, action_id)`) plus the lookup
  tables `core.spadl_actiontype`, `core.spadl_result`, `core.spadl_bodypart` copied from socceraction's
  config. Names are not denormalised into the action table.
- **Orientation:** the standard SPADL convention as returned by the converter: the home team attacks left
  to right in every period, the away team right to left. Consumers call `play_left_to_right` when they
  need each action oriented towards the acting team (socceraction's VAEP features do this internally).
- **Scope:** all 1,941 matches are converted, including World Cup 2018 and Euro 2016 (needed by the
  StatsBomb xG benchmark); features and models keep excluding them (D7).
- **Rebuild:** `fse build spadl` truncates and rebuilds everything in one transaction (~5.5 minutes on the
  development laptop, single process).

## Alternatives considered

- **Own converter in SQL/Python.** Full control, but reimplements years of edge cases (duels, touches,
  offsides, keeper actions, inserted dribbles) and loses compatibility with socceraction's VAEP code.
- **Atomic-SPADL.** Useful for some analyses, but VAEP and the xG plan use standard SPADL; it can be
  derived later from `core.spadl_action` if needed.
- **Parallel conversion.** Not needed at 0.17 s per match; adds a process pool and a connection per worker.

## Consequences

- 2,464,084 actions; goals match the official score in 99.89% of club-league team-matches and 100% of
  World Cup/Euro ones. The four differences are Wyscout source quirks (goals recorded on a corner or a
  goalkeeper save without a shot event); they will be counted as missing goals in the xG training set.
  Evidence: `docs/data-inspection/s2-spadl.md`.
- numpy stays on 1.x while socceraction 1.5 is used; CatBoost and SHAP versions (S5) must be chosen to
  work with numpy 1.26 and pandas 2.3.
- `fse build spadl` depends only on `raw.wy_events`, `raw.wy_matches` and `core.wy_match`; it must run
  after `fse build core`.
