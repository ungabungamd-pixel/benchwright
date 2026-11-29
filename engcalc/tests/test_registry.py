"""Registry: discovery, duplicates, lookup, search quality (incl. 'nothing fits'), schema export."""
from __future__ import annotations

import importlib
import json
import sys
import unittest

from engcalc.core import NotFoundError, RegistrationError, Registry

from .helpers import SOLIDS, TempPackage, make_calc, template_registry

CALC_SRC = '''
from engcalc.core import calculator, Input, Output, Golden, cite

@calculator(id="{cid}", title="{title}", description="{desc}",
            inputs=[Input("x", "m", "a length", gt=0)], outputs=[Output("y", "m", "twice x")],
            formula=["y = 2 x"], assumptions=["none"], confidence="{conf}",
            citations=[cite("Fixture Book, 1st ed. (2020)", "p. 1")],
            golden=[Golden({{"x": "1 m"}}, {{"y": 2.0}}, source="hand: 2*1 = 2", kind="hand"),
                    Golden({{"x": "2 m"}}, {{"y": 4.0}}, source="hand: 2*2 = 4", kind="hand")])
def f(x):
    return {{"y": 2 * x}}
'''


def calc_src(cid, title="Fixture calc", desc="doubles a length", conf="high"):
    return CALC_SRC.format(cid=cid, title=title, desc=desc, conf=conf)


class Discovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = TempPackage({
            "fixroot/__init__.py": "",
            "fixroot/alpha/__init__.py": 'DOMAIN_INFO = {"title": "Alpha", "description": "alpha domain"}\n',
            "fixroot/alpha/one.py": calc_src("doubler", "Length doubler", "doubles a beam length"),
            "fixroot/alpha/sub/__init__.py": "",
            "fixroot/alpha/sub/two.py": calc_src("spring_doubler", "Spring doubler", "spring stiffness doubling"),
            "fixroot/alpha/tables/solids.json": json.dumps(dict(SOLIDS, id="alpha.solids")),
            "fixroot/_hidden/__init__.py": "raise RuntimeError('must not be imported')\n",
            "fixroot/broken/__init__.py": "",
            "fixroot/broken/bad.py": "import does_not_exist_xyz\n",
        })
        sys.path.insert(0, cls.pkg.dir)

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(cls.pkg.dir)
        for m in [m for m in sys.modules if m == "fixroot" or m.startswith("fixroot.")]:
            del sys.modules[m]
        cls.pkg.cleanup()

    def test_load_package_finds_nested_modules_and_tables(self):
        reg = Registry()
        added = reg.load_package("fixroot.alpha")
        self.assertEqual(sorted(added), ["alpha.doubler", "alpha.spring_doubler"])
        self.assertIn("alpha.solids", reg.tables)
        self.assertEqual(reg.domains["alpha"]["title"], "Alpha")

    def test_load_all_skips_underscore_and_records_errors(self):
        reg = Registry().load_all("fixroot", strict=False)
        self.assertIn("alpha.doubler", reg.calculators)
        self.assertIn("broken", reg.load_errors)
        self.assertNotIn("hidden", reg.domains)
        with self.assertRaises(ImportError):
            Registry().load_all("fixroot", strict=True)

    def test_reload_into_second_registry(self):
        a, b = Registry(), Registry()
        a.load_package("fixroot.alpha")
        b.load_package("fixroot.alpha")
        self.assertIs(a.calculators["alpha.doubler"], b.calculators["alpha.doubler"])


class Access(unittest.TestCase):
    def setUp(self):
        self.reg = template_registry()

    def test_get_by_full_and_short_id(self):
        c = self.reg.get("template.plane_wall_conduction")
        self.assertIs(self.reg.get("plane_wall_conduction"), c)

    def test_unknown_id_suggests(self):
        with self.assertRaises(NotFoundError) as cm:
            self.reg.get("template.plane_wall_conductoin")
        self.assertIn("plane_wall_conduction", cm.exception.fix)
        with self.assertRaises(NotFoundError):
            self.reg.table("template.solid_300k")

    def test_duplicates_refused(self):
        reg = Registry()
        reg.add_calculator(make_calc())
        with self.assertRaises(RegistrationError):
            reg.add_calculator(make_calc())

    def test_unknown_table_reference_refused(self):
        pkg = TempPackage({"fixref/__init__.py": "",
                           "fixref/gamma/__init__.py": "",
                           "fixref/gamma/c.py": calc_src("t").replace(
                               'Input("x", "m", "a length", gt=0)',
                               'Input("x", "m", "a length", gt=0), Input("mat", table="gamma.nope", '
                               'description="m")').replace("def f(x):", "def f(x, mat):")})
        sys.path.insert(0, pkg.dir)
        try:
            with self.assertRaises(RegistrationError):
                Registry().load_package("fixref.gamma")
        finally:
            sys.path.remove(pkg.dir)
            for m in [m for m in sys.modules if m == "fixref" or m.startswith("fixref.")]:
                del sys.modules[m]
            pkg.cleanup()

    def test_domains_and_schemas(self):
        doms = self.reg.list_domains()
        self.assertEqual(doms[0]["domain"], "template")
        self.assertEqual(doms[0]["calculators"], 3)
        self.assertEqual(doms[0]["tables"], 2)
        schemas = self.reg.export_schemas()
        self.assertEqual(len(schemas), 3)
        json.dumps(schemas)            # serialisable
        mat = next(s for s in schemas if s["name"] == "template.wall_conduction_material")
        self.assertIn("copper_pure", mat["parameters"]["properties"]["material"]["enum"])


class Search(unittest.TestCase):
    def setUp(self):
        self.reg = template_registry()
        u = make_calc(id="guess", confidence="unverified", title="Mystery spring gizmo",
                      description="unverified gizmo")
        self.reg.add_calculator(u)

    def test_strong_match(self):
        r = self.reg.search("heat loss through a wall")
        self.assertEqual(r["match"], "strong")
        self.assertEqual(r["results"][0]["id"], "template.plane_wall_conduction")

    def test_values_and_units_in_query_do_not_dilute(self):
        r = self.reg.search("wall conduction 150 mm thick 250 K")
        self.assertEqual(r["match"], "strong")

    def test_out_of_scope_is_reported(self):
        r = self.reg.search("loan amortization payment")
        self.assertEqual(r["match"], "none")
        self.assertEqual(r["results"], [])
        self.assertIn("may not cover", r["note"])
        r = self.reg.search("sound transmission loss through a wall")
        self.assertEqual(r["match"], "weak")
        self.assertIn("weak match", r["note"])

    def test_synonyms(self):
        r = self.reg.search("air temp properties")
        self.assertEqual(r["results"][0]["id"], "template.air_properties")

    def test_exact_id_first(self):
        r = self.reg.search("air_properties")
        self.assertEqual(r["results"][0]["id"], "template.air_properties")

    def test_unverified_hidden_by_default(self):
        ids = [h["id"] for h in self.reg.search("mystery gizmo")["results"]]
        self.assertNotIn("testdom.guess", ids)
        ids = [h["id"] for h in self.reg.search("mystery gizmo", include_unverified=True)["results"]]
        self.assertIn("testdom.guess", ids)

    def test_domain_filter(self):
        self.assertEqual(self.reg.search("wall", domain="testdom")["results"], [])
        self.assertIn("unknown domain", self.reg.search("wall", domain="nope")["note"])

    def test_empty_query(self):
        self.assertEqual(self.reg.search("   ")["match"], "none")


class DefaultRegistry(unittest.TestCase):
    def test_default_registry_loads_without_errors(self):
        from engcalc.core import registry as regmod
        regmod.reset_default_registry()
        try:
            reg = regmod.default_registry()
            self.assertEqual(reg.load_errors, {})
            self.assertNotIn("template", reg.domains)     # _template is never in production
        finally:
            regmod.reset_default_registry()
        importlib.import_module("engcalc.domains")


if __name__ == "__main__":
    unittest.main()
