"""run_mutants.py: entry point of `make test-mutants`. Since CHG-021 it delegates to run_mutants_strict.py.

The original runner treated any nonzero child exit as CAUGHT (a compile error, signal or crash counted as a detection;
no host timeout) and never required positive pass evidence. The original is preserved at
docs/verification_extension/evidence/legacy/run_mutants.py.orig. Same mutant lists, same suite order, same
equivalence argument for C6 (C6X / C6X_control); now every outcome is classified fail-closed and per-mutant evidence is
written to $WORK_ROOT/strict_mutants (or work/strict_mutants).
Usage: python3 tests/run_mutants.py [--only NAME ...] [--exhaustive] [--timeout S] [--workers N]
"""
import sys

from run_mutants_strict import main

sys.exit(main())
