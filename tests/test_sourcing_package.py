from benchwright.design import package as PK
from benchwright.design.spec import parse_rules


def test_build_or_buy_phrases():
    assert parse_rules("a drone with an off-the-shelf board, no custom pcb").get("electronics") == "buy"
    assert parse_rules("a drone with a custom pcb").get("electronics") == "custom"
    assert parse_rules("a drone, I have no printer, send it out").get("mechanical") == "service"
    assert "electronics" not in parse_rules("a drone that carries a 300 g camera")


def test_package_slug():
    assert PK.slug("a sleek drone with a claw that picks up litter") == "sleek-drone-claw-picks-litter"
    assert PK.slug("!!!") == "design"
