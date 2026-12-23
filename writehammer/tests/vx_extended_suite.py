"""vx_extended_suite.py: the strict mutation runner with the frozen 14-test suite PLUS the independent specification
checkers (tests/spec_checks.py, legal runs, 46 cases). Usage identical to run_mutants_strict.py:
    python3 tests/vx_extended_suite.py [--only NAMES] [--tests NAMES] [--exhaustive] [--resume] [--workers N] [--out DIR]
The original suite order, commands and contracts are untouched (run_mutants_strict.SUITE is only appended to), so
original and extended results stay separately reportable. The spec_checks test is appended last because it is the
newest; use --tests spec_checks to run it alone."""
import run_mutants_strict as R
import mutation_verdict as V

V.CONTRACTS["spec_checks"] = V.Contract("spec_checks", V._PT, 46)
R.SUITE.append(("spec_checks", ["tests/spec_checks.py"], {"SPEC_ONLY": "legal", "SPEC_LEGAL_ONLY": "1"}))

if __name__ == "__main__":
    R.main()
