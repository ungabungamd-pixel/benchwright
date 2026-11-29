"""Hard requirements, the scope guard and the cart planner, without the web or a model."""
from benchwright.design import carts as CT, requirements as RQ
from benchwright.design.spec import build_spec
import importlib.util
import unittest

HAVE_CAD = all(importlib.util.find_spec(m) for m in ("cadquery", "shapely", "matplotlib"))


def test_stated_requirements_keep_the_users_words():
    s, _ = build_spec("a drone that carries 300 g for 20 minutes under 400 dollars", None)
    got = {r["id"]: r["source_text"] for r in RQ.stated(s)}
    assert got["REQ-BUDGET"] == "under 400 dollars"
    assert "300 g" in got["REQ-PAYLOAD"]
    assert got["REQ-FLIGHT-TIME"] == "for 20 minutes"


def test_scope_guard_drops_features_nobody_asked_for():
    s, _ = build_spec("a drone that carries 300 g for 20 minutes", None)
    s.gps, s.source["gps"] = True, "model"
    dropped = RQ.scope_guard(s)
    assert any(d["field"] == "gps" for d in dropped)
    assert not s.gps


def test_scope_guard_keeps_what_the_request_says():
    s, _ = build_spec("a drone with GPS that carries 300 g", None)
    s.source["gps"] = "model"
    RQ.scope_guard(s)
    assert s.gps


def test_pack_sizes():
    assert CT.pack_size("prop", "HQProp 7x4x3 (2CW+2CCW)") == 4
    assert CT.pack_size("prop", "Gemfan 7040 props - set of 4") == 4
    assert CT.pack_size("screw", "M3 x 8 screws (10pcs)") == 10
    assert CT.pack_size("motor", "2806.5 1300kv motor") == 1


def test_matching_is_strict():
    servo = {"name": "MG996R metal-gear standard servo"}
    assert CT.fits("servo", {}, servo["name"], "TowerPro MG996R Servo")
    assert not CT.fits("servo", {}, servo["name"], "MG90S micro servo")
    assert CT.fits("rx", {}, "ExpressLRS 2.4 GHz receiver", "RadioMaster RP1 ExpressLRS 2.4GHz Nano Receiver")
    assert not CT.fits("rx", {}, "ExpressLRS 2.4 GHz receiver", "RadioMaster Ranger ExpressLRS 2.4GHz TX Module")


def test_choose_folds_small_orders_into_shops_already_used():
    o = lambda shop, cost: {"shop": shop, "cost": cost, "available": True}
    offers = {"motor": [o("A", 100.0), o("B", 104.0)], "esc": [o("B", 50.0)], "rx": [o("C", 14.0), o("B", 16.0)]}
    pick = CT.choose(offers, {k: {} for k in offers})
    # C saves $2 on the receiver but costs a whole extra order; A saves $4 on motors, also not worth an order
    assert {p["shop"] for p in pick.values()} == {"B"}


def test_choose_keeps_a_shop_when_it_saves_real_money():
    o = lambda shop, cost: {"shop": shop, "cost": cost, "available": True}
    offers = {"motor": [o("A", 80.0), o("B", 120.0)], "esc": [o("B", 50.0)]}
    pick = CT.choose(offers, {k: {} for k in offers})
    assert pick["motor"]["shop"] == "A"


def test_offline_plan_never_claims_a_tested_link(tmp_path):
    design = {"parts": {}, "files": {}, "bom": [
        {"ref": "motor", "name": "2806.5 1300 kv brushless motor", "qty": 4, "unit_price": 28, "mass_g": 50,
         "source": "catalog", "kind": "buy", "note": ""},
        {"ref": "hw-m3x8", "name": "M3 x 8 button head screw", "qty": 24, "unit_price": 0.06, "mass_g": 1,
         "source": "catalog", "kind": "hardware", "note": ""}]}
    res = CT.fetch(design, tmp_path, online=False)
    assert all(not s.get("url") for s in res["shops"])
    assert "no shop was searched" in (tmp_path / "carts.md").read_text()


class _Says:
    """A stand-in for a small model's requirements answer (the shapes the live 0.8B and 2B runs gave)."""
    mode = "live"

    def __init__(self, answer):
        self.answer = answer

    def ask_json(self, role, system, user, schema, *, name, images=None):
        return dict(self.answer)


CLAW = "a sleek drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars"


def test_a_claw_drone_is_not_a_racer_whatever_the_model_says():
    s, log = build_spec(CLAW, _Says({"use": "racing", "payload_g": 200, "rotors": 4}))
    assert s.use == "pickup"
    assert s.tw_target == 2.0
    assert any("racing" in n for n in log)


def test_racing_needs_racing_words():
    s, _ = build_spec("a drone that carries a 300 g camera for 20 minutes", _Says({"use": "racing", "payload_g": 300}))
    assert s.use != "racing" and s.tw_target < 4.0
    s, _ = build_spec("a 5 inch racing drone", _Says({"use": "racing"}))
    assert s.use == "racing" and s.tw_target == 4.0


def test_rotor_count_needs_the_request_to_name_one():
    s, log = build_spec(CLAW, _Says({"rotors": 6, "payload_g": 200}))
    assert s.rotors == 4
    s, _ = build_spec("a hexacopter that carries 2 kg", _Says({"rotors": 6}))
    assert s.rotors == 6


@unittest.skipUnless(HAVE_CAD, "needs CadQuery, shapely and matplotlib (pip install -e .[cad])")
def test_all_zero_weights_fall_back_to_the_rules():
    from benchwright.design import optimise as OP

    class _Zero(_Says):
        def ask_json(self, *a, **k):
            return {"cost": 0, "performance": 0, "mass": 0, "looks": 0}

    class _D:
        class spec:
            request = CLAW
    w = OP.objective_weights(_D, _Zero({}))
    assert w["source"] == "rules" and sum(w[k] for k in ("cost", "performance", "mass", "looks")) > 0
