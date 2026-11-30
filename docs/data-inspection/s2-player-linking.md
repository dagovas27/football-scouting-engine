# S2 — Player linking results (Wyscout ↔ Transfermarkt)

**Date:** 2026-11-27, manual links added 2026-11-30 · **Design:** [ADR-0004](../decisions/ADR-0004-player-linking.md) ·
**Reproduce:** `fse build core && fse build link`, then `sql/queries/link_coverage.sql`.

## Acceptance (D1: ≥ 97% of players with > 900 minutes have a linked market value)

Value = last Transfermarkt valuation on or before 2018-06-30 and within the previous 365 days.
League = the player's 2017/18 Wyscout league (alphabetically first if he played in two).

| League | Players > 900 min | Linked | With value 2018 | Share |
|---|---:|---:|---:|---:|
| England | 339 | 339 | 339 | 100.00% |
| France | 337 | 337 | 335 | 99.41% |
| Germany | 287 | 287 | 287 | 100.00% |
| Italy | 332 | 332 | 332 | 100.00% |
| Spain | 333 | 333 | 333 | 100.00% |
| **All** | **1,628** | **1,628** | **1,626** | **99.88%** |

Phase 0 (Q5) reached 96.6% linked with the name tiers only. The automatic tiers alone reach 99.75%
(1,624); two manual links (Okazaki, Palmieri, approved 2026-11-30) add the rest. Brighton: 24 of 24 players linked
(Dale Stephens through `club_surname_dob1y`, birth dates 183 days apart).

The two players > 900 minutes without a 2018 value are linked, but Transfermarkt has no valuation for
them in the 365 days before 2018-06-30: Jérémy Toulalan (1,890 minutes) and Otávio Passos Santos (1,491).

## Tiers

| Tier | All linked (2,567) | > 900 min (1,628) |
|---|---:|---:|
| strict | 1,799 | 1,122 |
| surname_token | 549 | 356 |
| any_name_token | 133 | 94 |
| club_surname_dob1y | 61 | 38 |
| first_name | 17 | 10 |
| club_dob | 4 | 4 |
| club_name_dob1y | 2 | 2 |
| manual | 2 | 2 |

All 84 links from the `first_name` and club tiers were reviewed by hand on 2026-11-27 (name and birth
date on both sides); none was wrong. A random sample of 25 `any_name_token` links was also correct.
Examples: Javier Hernández → Chicharito, Mathias Jørgensen → Zanka, José Ángel Valdés → Cote (`club_dob`);
Juanpe and Sidnei (`club_name_dob1y`); Lars/Sven Bender and Dani/Javi Castellano (`first_name`).

## Club mapping

98 of 98 Wyscout league teams map to a Transfermarkt club; 93 with 100% of their linked players agreeing,
the lowest share is Rennes → Stade Rennais FC (28 votes, 93.3%).

## Manual links (`config/player_link_overrides.csv`)

Approved by the product owner on 2026-11-30, after checking name, 2017/18 club and that no other player
holds the Transfermarkt id:

| Wyscout id | Player | League minutes | Transfermarkt id | Why the rules miss it |
|---:|---|---:|---:|---|
| 14763 | Shinji Okazaki | 1,329 | 79642 | No birth date in Transfermarkt (Leicester City in both) |
| 25919 | Julian Palmieri | 1,129 | 45237 | Birth dates 375 days apart (FC Metz in both) |

## Review list (`core.player_link_review`)

Population 2,570 = 2,567 linked + 3 in review. Left unlinked on purpose (2026-11-30): all three are below
the 900-minute threshold and add no value to the analysis.

| Wyscout id | Player | League minutes | Reason | Likely Transfermarkt id | Why the rules miss it |
|---:|---|---:|---|---:|---|
| 4936 | David Simón | 719 | conflict | 228584 | Birth dates 380 days apart; the fallback proposed Hernán Santana, who is already linked |
| 351851 | Vagner Gonçalves | 106 | no_candidate | 355367 | No Transfermarkt appearance in 2017/18; birth dates 108 days apart |
| 14764 | Julian Schieber | 54 | no_candidate | 58124 | No birth date in Transfermarkt |

Any of them can still be linked later by adding a row to `config/player_link_overrides.csv`.
