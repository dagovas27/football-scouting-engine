# ADR-0004 — Wyscout ↔ Transfermarkt player linking

**Status:** Accepted · **Date:** 2026-11-27

## Context

Wyscout (performance, 2017/18) and Transfermarkt (market values, transfers) share no identifiers. Every
module after S2 needs the pair: fair value, contract risk and the backtest read values, scouting filters by
value. Phase 0 (Q5) linked 96.6% of players with > 900 minutes on birth date + names; decision D1
(ADR-0001) asked for a club-based fallback, a target of ≥ 97% and a manual review list, with the detailed
design in an S2 ADR. Known hard cases: birth dates that differ between sources (Dale Stephens, 183 days),
twins with the same birth date and surname (Lars/Sven Bender), and nicknames (Chicharito, Zanka, Cote).

## Decision

**Population:** every Wyscout player with minutes in the five club leagues of 2017/18 (2,570 players).
Euro 2016 / World Cup 2018 players outside those leagues are not linked (D7).

**Name normalisation** (`fse.etl.link.normalize`): fold special letters (ß→ss, ø→o, ł→l, đ/ð→d, æ→ae,
œ→oe, þ→th, ı→i), NFKD accent stripping, apostrophes removed (N'Diaye → ndiaye), soft hyphens removed,
lower case, other separators become spaces. Tokens drop one-letter initials and particles (de, da, van,
von, del, junior, filho, neto…).

**Pass 1 — exact birth date.** Candidates are Transfermarkt players born the same day. Tiers, in order;
the first tier with any candidate decides:

1. `strict` — normalised last names are equal;
2. `surname_token` — the last names share a token;
3. `any_name_token` — any first/middle/last/short-name token is shared (mononyms, Brazilian names).

One candidate links. Several candidates link only if exactly one shares a first-name token
(`first_name`: twins, namesakes born the same day); otherwise the player waits for pass 3.

**Pass 2 — clubs.** Each Wyscout team maps to the Transfermarkt club that most of its pass-1 players
appeared for between 2017-07-01 and `DECISION_DATE` (`core.team_link`, with votes and share). A club claimed
by two teams stays with the team with more votes.

**Pass 3 — club fallback,** only among Transfermarkt players who appeared for the mapped club(s):

4. `club_disambiguated` — one of the pass-1 ambiguous candidates played for the club;
5. `club_surname_dob1y` — surname match (tier 1 or 2) and birth dates at most 366 days apart (D1);
6. `club_name_dob1y` — any name token shared and birth dates at most 366 days apart;
7. `club_dob` — same birth date, no shared name.

Tiers 6 and 7 extend D1. They exist because of nicknames that share no token with the Wyscout name
(Juanpe, Sidnei; Chicharito, Zanka, Neto, Cote). They are safe because they need the same 2017/18 club
plus a birth date within a year, or the exact one, and they still need a unique candidate.

**Uniqueness.** A Transfermarkt player links to at most one Wyscout player (`UNIQUE` constraint). When two
claim it, the better tier keeps it and the other goes to review as `conflict`; an equal-tier clash sends
both to review.

**Manual overrides.** `config/player_link_overrides.csv` (`wy_player_id,tm_player_id,note`) wins over every
tier (`manual`). Rows are added only after a manual check and with the product owner's approval.

**Outputs** (rebuilt by `fse build link` in one transaction, after `fse build core`):
`core.team_link`, `core.player_link` (tier and birth-date gap in days), `core.player_link_review`
(`no_candidate` / `ambiguous` / `conflict` with candidate ids).

**Point-in-time.** Only static attributes (names, birth date) and appearances up to `DECISION_DATE` are
used. `core.tm_player` deliberately omits current club, current value and contract expiry.

## Alternatives considered

- **Fuzzy string similarity (Jaro-Winkler, Levenshtein).** Needs a threshold to tune and a new dependency;
  token rules plus club and birth date already reach 99.9% of the > 900-minute population.
- **Linking clubs by name.** Wyscout and Transfermarkt club names differ ("Rennes" vs "Stade Rennais FC");
  voting through linked players needs no alias table and gives a measurable share (minimum 93.3%).
- **Wider birth-date window (± 400 days).** Would catch Julian Palmieri (375 days) and David Simón
  (380 days), but loosens a rule that is applied to every player; two cases go to manual review instead.

## Consequences

- S2 target met: 99.75% of players with > 900 minutes have a value as of 2018-06-30 with the automatic
  tiers alone, 99.88% with two manual links (Okazaki, Palmieri; 2026-11-30); target ≥ 97%. All 24
  Brighton players are linked. Evidence: `docs/data-inspection/s2-player-linking.md`.
- Three players under 900 minutes stay in `core.player_link_review` by decision (no analytical value);
  any of them can be linked later through the overrides file.
- Downstream code joins Wyscout to Transfermarkt only through `core.player_link`.
- `fse build link` must run after every `fse build core` (the links have no foreign keys, so a core
  rebuild does not fail, but new players would stay unlinked until the links are rebuilt).
