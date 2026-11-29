"""Sheet-metal checks (CAD_RULES §8).

Rule ids owned here: SM-BENDR-01, SM-HOLE-01, SM-HOLEEDGE-01, SM-BEND-01, SM-FLANGE-01, SM-RELIEF-01, SM-TAB-01.

NOT IMPLEMENTED in Phase 1 (no function exists): the runner records CHECK-FAIL for every applicable row, so a
part of this process is never reported clean. Pinned by cadforge/tests/checks/test_checks_framework.py."""
