"""Unit tests for Wyscout <-> Transfermarkt entity resolution (no database)."""

from datetime import date

from fse.etl.link import TmPlayer, WyPlayer, infer_team_links, normalize, resolve, tokens

D = date(1990, 1, 1)


def wy(wy_id, first, last, short=None, dob=D, teams=(1,), middle=None):
    return WyPlayer(wy_id, first, middle, last, short, dob, frozenset(teams))


def tm(tm_id, name, dob=D, clubs=(10,), first=None, last=None):
    if first is None and last is None and " " in name:
        first, last = name.split(" ", 1)
    return TmPlayer(tm_id, first, last if last is not None else name, name, dob, frozenset(clubs))


def links(result):
    return {w: t for w, (t, _) in result.links.items()}


def tiers(result):
    return {w: tier for w, (_, tier) in result.links.items()}


def test_normalize_folds_accents_special_letters_and_apostrophes():
    assert normalize("Gylfi Sigurðsson") == "gylfi sigurdsson"
    assert normalize("Jørgensen") == "jorgensen"
    assert normalize("Ömer Toprak") == "omer toprak"
    assert normalize("Groß") == "gross"
    assert normalize("N'Diaye") == "ndiaye"
    assert normalize("Guðmunds­son") == "gudmundsson"
    assert normalize(None) == ""


def test_tokens_drop_particles_and_initials():
    assert tokens("M. van der Berg", "de Jong") == {"berg", "jong"}


def test_strict_surname_on_same_birth_date():
    r = resolve([wy(1, "Lewis", "Dunk")], [tm(100, "Lewis Dunk"), tm(101, "Harry Kane")])
    assert links(r) == {1: 100}
    assert tiers(r) == {1: "strict"}


def test_mononym_links_by_any_name_token():
    r = resolve([wy(1, "Roberto Firmino", "Barbosa de Oliveira")], [tm(100, "Roberto Firmino")])
    assert tiers(r) == {1: "any_name_token"}


def test_twins_are_separated_by_first_name():
    players = [wy(1, "Sven", "Bender"), wy(2, "Lars", "Bender")]
    r = resolve(players, [tm(100, "Sven Bender"), tm(101, "Lars Bender")])
    assert links(r) == {1: 100, 2: 101}
    assert tiers(r) == {1: "first_name", 2: "first_name"}


def test_namesakes_without_distinguishing_data_go_to_review():
    r = resolve([wy(1, "Sam", "Smith", teams=())], [tm(100, "Sam Smith"), tm(101, "Sam Smith")])
    assert r.links == {}
    assert r.review[1] == ("ambiguous", (100, 101))


def _club_context():
    """Ten exact-DOB links that map Wyscout team 1 to Transfermarkt club 10."""
    wys = [wy(i, f"P{i}", f"Surname{i}", dob=date(1990, 1, i + 1)) for i in range(10)]
    tms = [tm(100 + i, f"P{i} Surname{i}", dob=date(1990, 1, i + 1)) for i in range(10)]
    return wys, tms


def test_team_link_is_majority_club_of_linked_players():
    wys, tms = _club_context()
    r = resolve(wys, tms)
    assert r.team_links == {1: (10, 10, 1.0)}


def test_fallback_surname_with_birth_date_within_a_year_at_same_club():
    wys, tms = _club_context()
    wys.append(wy(50, "Dale", "Stephens", dob=date(1989, 12, 12)))
    tms.append(tm(150, "Dale Stephens", dob=date(1989, 6, 12)))
    tms.append(tm(151, "Dale Stephens", dob=date(1989, 6, 12), clubs=(99,)))  # other club
    r = resolve(wys, tms)
    assert links(r)[50] == 150
    assert tiers(r)[50] == "club_surname_dob1y"


def test_fallback_rejects_birth_dates_more_than_a_year_apart():
    wys, tms = _club_context()
    wys.append(wy(50, "Julian", "Palmieri", dob=date(1987, 12, 17)))
    tms.append(tm(150, "Julian Palmieri", dob=date(1986, 12, 7)))
    r = resolve(wys, tms)
    assert 50 not in r.links
    assert r.review[50] == ("no_candidate", ())


def test_fallback_nickname_with_birth_date_within_a_year_at_same_club():
    wys, tms = _club_context()
    wys.append(wy(50, "Juan Pedro", "Ramírez López", short="Juanpe", dob=date(1991, 6, 30)))
    tms.append(tm(150, "Juanpe", dob=date(1991, 4, 30)))
    r = resolve(wys, tms)
    assert tiers(r)[50] == "club_name_dob1y"


def test_fallback_exact_birth_date_at_same_club_without_shared_name():
    wys, tms = _club_context()
    wys.append(wy(50, "Javier", "Hernández Balcázar", short="J. Hernández", dob=date(1988, 6, 1)))
    tms.append(tm(150, "Chicharito", dob=date(1988, 6, 1)))
    tms.append(tm(151, "Other Person", dob=date(1988, 6, 1), clubs=(99,)))  # same day, other club
    r = resolve(wys, tms)
    assert links(r)[50] == 150
    assert tiers(r)[50] == "club_dob"


def test_better_tier_keeps_a_contested_transfermarkt_player():
    wys, tms = _club_context()
    wys.append(wy(50, "Hernán", "Santana", dob=date(1990, 8, 26)))
    wys.append(wy(51, "David Simón", "Rodríguez Santana", dob=date(1989, 12, 31)))
    tms.append(tm(150, "Hernán Santana", dob=date(1990, 8, 26)))
    r = resolve(wys, tms)
    assert links(r)[50] == 150
    assert r.review[51] == ("conflict", (150,))


def test_manual_override_wins():
    wys, tms = _club_context()
    wys.append(wy(50, "Julian", "Palmieri", dob=date(1987, 12, 17)))
    tms.append(tm(150, "Julian Palmieri", dob=date(1986, 12, 7)))
    r = resolve(wys, tms, overrides={50: 150})
    assert r.links[50] == (150, "manual")


def test_club_claimed_by_two_teams_keeps_the_stronger_one():
    result = infer_team_links(
        {1: 100, 2: 101, 3: 102},
        {1: frozenset({1}), 2: frozenset({1}), 3: frozenset({2})},
        {100: frozenset({10}), 101: frozenset({10}), 102: frozenset({10})},
    )
    assert result == {1: (10, 2, 1.0)}


def test_overrides_file_skips_comments(tmp_path):
    from fse.etl.link import read_overrides

    f = tmp_path / "overrides.csv"
    f.write_text("# comment\nwy_player_id,tm_player_id,note\n25919,45237,dob 375 days apart\n")
    assert read_overrides(f) == {25919: 45237}
    assert read_overrides(tmp_path / "missing.csv") == {}
