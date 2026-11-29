"""C1 mutation suite material (CAD_RULES §15): hand-written known-good references E1-E7 and their mutations, run
against the PRODUCTION rule library (cadforge.rules), profile (cadforge.profiles) and tables (cadforge.tables).
Importing this package builds no geometry; call the builders.

  tables_ref  an independent hand transcription of CAD_RULES §2 profile + §12 tables, used only to cross-check
              cadforge.tables value by value (double entry: a typo in either one fails a test)
  refs        framework + E1; refs_more: E2-E7; `references()` / `mutations()` are the catalogue
  harness     run a reference / mutation through the checks and score recall / false positives
              (python -m cadforge.checks.refs.harness)
"""
