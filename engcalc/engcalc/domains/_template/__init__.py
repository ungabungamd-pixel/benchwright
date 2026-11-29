"""TEMPLATE domain - copy this folder to engcalc/domains/<your_domain>/ and edit.

This package is NOT loaded into the production registry (its name starts with '_'); the test suite loads it
explicitly (tests/test_template.py) so it always stays a working example of the contract:

    _template/
        __init__.py        DOMAIN_INFO (title + description shown by the 'domains' action)
        conduction.py      calculators (any number of modules; all are imported)
        tables/*.json      lookup tables, id '<domain>.<file stem>'
"""

DOMAIN_INFO = {
    "title": "Template domain (example only)",
    "description": "Worked example of the engcalc calculator and table contract: plane-wall conduction, a "
                   "table-backed material input, and an interpolated property table.",
}
