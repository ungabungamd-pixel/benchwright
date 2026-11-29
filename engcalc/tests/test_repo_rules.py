"""Repository rules that protect the supply chain and the Windows console:
1. the package imports ONLY the Python standard library (and itself);
2. every package source and data file is ASCII;
3. there are no dependency manifests that could pull packages in."""
from __future__ import annotations

import ast
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "engcalc")


def read(path, mode="r"):
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        return f.read()


def files(top, exts):
    for d, _, fs in os.walk(top):
        if "__pycache__" in d:
            continue
        for f in fs:
            if os.path.splitext(f)[1] in exts:
                yield os.path.join(d, f)


class RepoRules(unittest.TestCase):
    def test_stdlib_only_imports(self):
        stdlib = set(sys.stdlib_module_names) | {"__future__"}
        offenders = []
        for path in list(files(PKG, {".py"})) + list(files(os.path.join(ROOT, "tests"), {".py"})):
            tree = ast.parse(read(path), path)
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module or ""]
                for n in names:
                    top = n.split(".")[0]
                    if top not in stdlib and top not in ("engcalc", "tests"):
                        offenders.append(f"{os.path.relpath(path, ROOT)}: import {n}")
        self.assertEqual(offenders, [], "non-stdlib imports are forbidden (supply-chain rule)")

    def test_no_dynamic_import_of_third_party(self):
        # importlib.import_module is only used by the registry, on package names under our control
        for path in files(PKG, {".py"}):
            src = read(path)
            if "import_module(" in src:
                self.assertTrue(path.endswith(os.path.join("core", "registry.py")), path)

    def test_package_files_are_ascii(self):
        bad = []
        for path in files(PKG, {".py", ".json", ".md", ".txt"}):
            data = read(path, "rb")
            if any(b > 127 for b in data):
                bad.append(os.path.relpath(path, ROOT))
        self.assertEqual(bad, [])

    def test_no_dependency_manifests(self):
        for name in ("requirements.txt", "requirements-dev.txt", "Pipfile", "poetry.lock", "package.json",
                     "setup.py", "environment.yml"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, name)), name)
        pp = os.path.join(ROOT, "pyproject.toml")
        if os.path.exists(pp):
            text = read(pp)
            self.assertIn("dependencies = []", text)


if __name__ == "__main__":
    unittest.main()
