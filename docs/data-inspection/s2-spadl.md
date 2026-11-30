# S2 — SPADL conversion results

**Date:** 2026-11-27 · **Design:** [ADR-0005](../decisions/ADR-0005-spadl-conversion.md) ·
**Reproduce:** `fse build core && fse build spadl`, then `sql/queries/spadl_goals_vs_score.sql`.

## Volume

| Item | Value |
|---|---:|
| Matches converted | 1,941 of 1,941 |
| Wyscout events in | 3,251,294 |
| SPADL actions out | 2,464,084 (2,322,561 with an original event id; the rest are inserted dribbles) |
| Actions per match | min 899 · median 1,264 · max 1,813 |
| Conversion time | 332 s (single process) |

Actions by type: pass 1,641,676 · dribble 167,409 · interception 166,733 · throw-in 84,492 · cross 62,333 ·
clearance 56,737 · take-on 54,411 · foul 49,304 · short free kick 45,564 · shot 43,078 · goal kick 31,796 ·
tackle 17,022 · crossed corner 15,045 · keeper save 12,531 · crossed free kick 8,647 · short corner 4,271 ·
free-kick shot 2,209 · penalty 658 · bad touch 168.

## Goals vs official score

Goals = successful shot, penalty or free-kick shot outside the shoot-out, plus the opponent's own goals.
Official = `teamsData.score`, or `scoreET` for matches with extra time (`score` holds the 90-minute result).

| Scope | Team-matches | Exact | Share | Official goals | SPADL goals |
|---|---:|---:|---:|---:|---:|
| Club leagues | 3,652 | 3,648 | 99.89% | 4,947 | 4,943 |
| World Cup / Euro | 230 | 230 | 100.00% | 277 | 277 |

The four club-league goals missing in SPADL are source quirks; Wyscout has no shot event for them:

| Match | Team | Wyscout record of the goal |
|---|---|---|
| Chelsea – Manchester City, 0–1 (2499781) | Manchester City | Only the Chelsea goalkeeper's "Save attempt" carries the goal tag |
| Athletic Club – Deportivo, 2–3 (2565863) | Athletic Club | Goal tag on a corner (`Free Kick / Corner`) |
| Napoli – Sassuolo, 3–1 (2576063) | Napoli | Goal tag on a corner |
| Bologna – Fiorentina, 1–2 (2576181) | Bologna | Goal tag on a corner |

Brighton 2017/18: 33 goals from shots + 1 opponent own goal = 34, the club's Premier League total.

## Orientation and coordinates

Coordinates are metres on a 105 × 68 pitch, all within bounds (x 0–105, y 0–68). Standard SPADL
orientation: 99.8% of home-team shots start in the right half (mean x 89.2) and 99.7% of away-team shots
in the left half (mean x 16.2); home goal kicks start at x = 5.0 and away ones at x = 100.0.
