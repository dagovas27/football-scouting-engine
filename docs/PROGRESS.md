# Progress log

## 2026-11-18 — Phase 0 — Data inspection and scope definition
**Branch:** `docs/phase0-data-inspection` · **PR:** [#1](https://github.com/dagovas27/football-scouting-engine/pull/1) (merged)
**Done:**
- Read-only inspection of `~/Documents/data-sc/` (Wyscout, Transfermarkt, StatsBomb) answering the 10
  Phase 0 questions with numbers: `docs/data-inspection/phase0-report.md`.
- `docs/data-sources.md` (files, sizes, versions, licenses, citations) and `docs/scope.md` (hypotheses,
  module support, decisions).
- Inspection scripts kept outside the repository by request (not versioned).
**Decisions:** scope and D1–D9 approved on 2026-11-18 — [ADR-0001](decisions/ADR-0001-phase0-data-scope.md).
**Data/quality findings:**
- H1–H6 confirmed, H7 partially confirmed (WC 2018 needed only for the StatsBomb benchmark).
- Derived minutes match PlayeRank 99.0%; Brighton 2017/18 table passes sanity checks.
- Linking 90.8% (DOB + surname) / 96.6% (+ name tokens); Dale Stephens is the only unlinked Brighton player.
- Valuation coverage 99.9% / 97.0% / 90.6% at 2018 / 2020 / 2022.
- 1,152 Wyscout player names are double-escaped; `referees.json` is truncated.
- No salary or contract history (contract risk uses user inputs and pooled calibration).
**Blockers / open questions:** none (PR merged; manual updated locally with the confirmed scope).
**Next session starts with:** applying the approved scope to CLAUDE.md, then S1 infrastructure.
**Status:** done

## 2026-11-25 — S1 — Infrastructure: environment, PostgreSQL, raw load, minutes
**Branch:** `chore/s1-environment` → `chore/s1-postgres` → `feature/s1-raw-schema` → `feature/s1-minutes` (stacked) · **PR:** pending
**Done:**
- Python 3.11.5 + `uv` (ADR-0002, closes D9); `psycopg` 3.3.9, `pytest`, `ruff`.
- `docker-compose.yml` with `postgres:16.16` on `127.0.0.1:55432` (5432 and 5433 are taken by other
  local PostgreSQL servers); credentials only in the gitignored `.env`.
- Schemas `raw/core/analytics/app`, 6 Wyscout + 12 Transfermarkt raw tables, idempotent TRUNCATE + COPY
  loaders with `raw.load_log` (ADR-0003). Full load: 18 tables in 56 s; every row count equals Phase 0
  (e.g. 3,251,294 events, 656,301 valuations).
- `core.wy_*` with decoded names and `core.player_match_minutes` (53,791 rows, same as Phase 0).
- S1 acceptance: `sql/queries/brighton_minutes_2017_18.sql` returns the Phase 0 Brighton table exactly
  (24 players, 38 matches, Dunk and Ryan 3,420). 20/20 tests pass (14 unit + 6 database).
**Decisions:** ADR-0002 (Python/uv), ADR-0003 (raw layer and loading).
**Data/quality findings:**
- Derived vs PlayeRank minutes: 46,395 / 46,880 exact = 98.97% (Phase 0 reported it rounded as 99.0%),
  46,627 within 5 min.
- Idempotency verified: `fse load all` run twice in a row (82 s and 91 s) and `fse build core` twice
  leave identical row counts and no duplicate `(match_id, player_id)` keys; 20/20 tests pass afterwards.
**Blockers / open questions:**
- Resolved: a first reload attempt crashed PostgreSQL with an fsync I/O error because the Mac disk was
  full (2.1 GB free). The transaction rolled back intact; with disk space freed (39 GB) the reloads run
  cleanly, so the WAL settings in `docker-compose.yml` were left unchanged.
- Schedule: S1 closes ~1 week late.
**Next session starts with:** push the four stacked branches and open PRs (merge order: environment →
postgres → raw-schema → minutes), then S2 (Wyscout ↔ Transfermarkt linking) once approved.
**Status:** done (pending PR review)

## 2026-11-27 — S2 — Player linking and SPADL ETL
**Branch:** `feature/s2-player-linking` → `feature/s2-spadl` (stacked) · **PR:** [#6](https://github.com/dagovas27/football-scouting-engine/pull/6), [#7](https://github.com/dagovas27/football-scouting-engine/pull/7) (merged)
**Done:**
- Typed core Transfermarkt tables (`tm_player` without snapshot columns, `tm_club`, `tm_valuation`,
  `tm_appearance`) built by `fse build core`.
- `fse build link`: Wyscout ↔ Transfermarkt linking in three passes (birth date + name tiers, club mapping
  by vote, club fallback), `core.team_link`, `core.player_link`, `core.player_link_review` and a manual
  overrides file (ADR-0004).
- **S2 acceptance met:** 1,624 of 1,628 players with > 900 minutes (99.75%) have a 2018-06-30 value
  (target ≥ 97%; Phase 0 reached 96.6%). 98/98 teams mapped; all 24 Brighton players linked, including
  Dale Stephens.
- `fse build spadl`: 1,941 matches → 2,464,084 SPADL actions with socceraction 1.5.3 (ADR-0005).
- 52/52 tests pass (unit + database); `ruff` clean.
**Decisions:** [ADR-0004](decisions/ADR-0004-player-linking.md) (adds tiers `first_name`,
`club_name_dob1y`, `club_dob` to D1), [ADR-0005](decisions/ADR-0005-spadl-conversion.md). Dependencies
`pandas` 2.3.3 and `socceraction` 1.5.3 approved; `multimethod<2` constraint for pandera 0.17.
**Data/quality findings:**
- Every link from the club and first-name tiers (84) was checked by hand; no wrong link found.
- Five players stay in review (Okazaki and Schieber have no birth date in Transfermarkt; Palmieri and
  David Simón differ by > 1 year; Vagner has no 2017/18 Transfermarkt appearance).
- SPADL goals equal the official score in 99.89% of club-league team-matches and 100% of World Cup/Euro
  ones; 4 goals are recorded by Wyscout on a corner or a save without a shot event.
- Wyscout `teamsData.score` is the 90-minute score; `scoreET` holds the result after extra time.
- SPADL is stored in the standard orientation (home team attacks left to right).
**Blockers / open questions:** manual overrides resolved on 2026-11-30 (see next entry).
**Next session starts with:** S3 (own xG + VAEP) once approved.
**Status:** done

## 2026-11-30 — S2 — Manual player links
**Branch:** `fix/s2-link-overrides` · **PR:** pending
**Done:**
- Manual links approved for Shinji Okazaki (no birth date in Transfermarkt) and Julian Palmieri (birth
  dates 375 days apart); both checked by name, 2017/18 club and unused Transfermarkt id.
- Coverage: all 1,628 players with > 900 minutes linked; 1,626 (99.88%) with a 2018 value. The two
  without value (Toulalan, Otávio) have no Transfermarkt valuation in the year before 2018-06-30.
**Decisions:** David Simón (719 min), Vagner (106) and Julian Schieber (54) stay unlinked: below the
900-minute threshold, no analytical value.
**Data/quality findings:** none new.
**Blockers / open questions:** none.
**Next session starts with:** S3 (own xG + VAEP) once approved.
**Status:** done (pending PR review)
