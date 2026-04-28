from coach.state import RunState, describe_delta, merge_delta


def test_merge_is_immutable():
    s = RunState(character="ironclad", hp=(50, 60))
    s2 = merge_delta(s, {"set": {"hp": [40, 60]}})
    assert s.hp == (50, 60)
    assert s2.hp == (40, 60)


def test_set_scalars():
    s = RunState()
    s2 = merge_delta(s, {"set": {"character": "necrobinder", "act": 1, "floor": 7, "gold": 84}})
    assert s2.character == "necrobinder"
    assert s2.act == 1
    assert s2.floor == 7
    assert s2.gold == 84


def test_add_and_remove_lists():
    s = RunState(deck=("Strike", "Defend"), relics=("Burning Blood",))
    s2 = merge_delta(s, {"add": {"deck": ["Bash", "Cleave"], "relics": ["Akabeko"]}})
    assert s2.deck == ("Strike", "Defend", "Bash", "Cleave")
    assert s2.relics == ("Burning Blood", "Akabeko")
    s3 = merge_delta(s2, {"remove": {"deck": ["strike"]}})  # case-insensitive
    assert s3.deck == ("Defend", "Bash", "Cleave")


def test_describe_delta_shapes_lines():
    delta = {
        "set": {"hp": [40, 60], "act": 2},
        "add": {"relics": ["Akabeko"]},
        "remove": {"deck": ["Curse"]},
    }
    lines = describe_delta(delta)
    assert "hp -> 40/60" in lines
    assert "act -> 2" in lines
    assert "+relic Akabeko" in lines
    assert "-deck Curse" in lines


def test_round_trip_dict():
    s = RunState(
        character="ironclad",
        hp=(50, 60),
        relics=("Burning Blood", "Akabeko"),
        deck=("Strike", "Defend"),
    )
    s2 = RunState.from_dict(s.to_dict())
    assert s == s2
