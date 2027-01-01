import pytest
from factory import ME, death, two_round_events, two_round_match, two_round_ticks

from tracker import parser, stats


def test_sides_are_separated():
    result = stats.analyze(two_round_match(), ME)
    ct, t = result["sides"]["CT"], result["sides"]["T"]
    assert (ct["rounds"], ct["rounds_won"], ct["kills"], ct["deaths"]) == (1, 1, 2, 0)
    assert (t["rounds"], t["rounds_won"], t["kills"], t["deaths"]) == (1, 0, 0, 1)
    assert (result["rounds_won"], result["rounds_lost"], result["result"]) == (1, 1, "draw")


def test_duels_damage_and_utility():
    ct = stats.analyze(two_round_match(), ME)["sides"]["CT"]
    assert ct["damage"] == 30 + 70 + 55 + 45
    assert ct["util_damage"] == 55
    assert (ct["headshot_kills"], ct["trade_kills"]) == (1, 1)
    # Mon coéquipier meurt au tick 200 : je suis seul contre deux.
    assert (ct["clutch2_try"], ct["clutch2_won"], ct["clutch1_try"]) == (1, 1, 0)
    assert (ct["shots"], ct["shots_hit"], ct["head_hits"]) == (4, 3, 1)
    assert (ct["he_thrown"], ct["enemies_flashed"], ct["mvps"], ct["mk2"]) == (1, 1, 1, 1)
    assert ct["weapons"]["ak47"]["kills"] == 2


def test_traded_death_counts_for_kast():
    t = stats.analyze(two_round_match(), ME)["sides"]["T"]
    assert (t["opening_deaths"], t["traded_deaths"], t["kast_rounds"], t["plants"]) == (1, 1, 1, 1)


def test_clutch_is_lost_with_the_round():
    events = two_round_events()
    events["round_end"][0]["winner"] = "T"
    match = parser.build_match("de_mirage", events, two_round_ticks)
    ct = stats.analyze(match, ME)["sides"]["CT"]
    assert (ct["clutch2_try"], ct["clutch2_won"]) == (1, 0)


def test_warmup_and_restart_are_ignored():
    events = two_round_events()
    events["begin_new_match"] = [{"tick": 50}]
    events["player_death"].insert(0, death(10, ME, "76561198000000003"))
    events["player_death"].append(death(250, ME, "76561198000000004", is_warmup_period=True))
    match = parser.build_match("de_mirage", events, two_round_ticks)
    assert stats.analyze(match, ME)["sides"]["CT"]["kills"] == 2


def test_scoreboard_and_ratios():
    result = stats.analyze(two_round_match(), ME)
    assert [p["team"] for p in result["scoreboard"]] == ["us", "us", "them", "them"]
    ratios = stats.ratios(result["sides"]["CT"])
    assert ratios["adr"] == 200 and ratios["hs_pct"] == 50 and ratios["kast_pct"] == 100
    assert ratios["rating"] > 2
    assert stats.ratios(stats.empty_counters())["rating"] == 0


def test_unknown_player():
    with pytest.raises(stats.PlayerNotFound):
        stats.analyze(two_round_match(), "76561198999999999")


def test_unreadable_demo(tmp_path):
    bad = tmp_path / "bad.dem"
    bad.write_bytes(b"pas une demo" * 100)
    with pytest.raises(parser.DemoError):
        parser.read_demo(bad)
