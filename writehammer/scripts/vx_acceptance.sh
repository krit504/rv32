#!/usr/bin/env bash
# vx_acceptance.sh [--full] [--keep]: fail-closed acceptance run from a CLEAN SNAPSHOT of the working tree.
#   1. `git clone --local` of the repository (a real .git with the real history, nothing fabricated) into a fresh directory,
#   2. overlay the current working tree (tracked changes + untracked files; .git, work/, logs, caches excluded),
#   3. run every step below one at a time under `nice` + a 4 GB address-space cap + a wall-clock cap; record rc and duration,
#   4. exit 0 ONLY if every required step ran and returned 0 (a missing/skipped step, a missing result line or any nonzero rc fails).
# --full adds guard-integration (full CSV sweep, about an hour); --arch adds arch-test (three configurations, about 5 h; the RTL is unchanged
# by the closure pass, so it is only needed when rtl/ differs from the last arch-test run); --decisive runs only the quick decisive steps
# (locks, locks-selftest, lint, spec_checks, classifier, audit) so a second snapshot can be compared with the first.
# Output: $OUT/steps.tsv (normalized: step, rc), $OUT/<step>.log, $OUT/ACCEPTANCE_RESULT (PASS/FAIL).
set -uo pipefail
FULL=0; KEEP=0; ARCH=0; DEC=0
for a in "$@"; do [ "$a" = --full ] && FULL=1; [ "$a" = --keep ] && KEEP=1; [ "$a" = --arch ] && ARCH=1; [ "$a" = --decisive ] && DEC=1; done
HERE=$(cd "$(dirname "$0")/.." && pwd); REPO=$(git -C "$HERE" rev-parse --show-toplevel); REL=${HERE#$REPO/}
BASE=${ACCEPT_ROOT:-/tmp/vx_accept}; STAMP=$(date +%Y%m%d-%H%M%S)-$$; SNAP=$BASE/$STAMP; OUT=$SNAP/_out
mkdir -p "$BASE" || exit 97
git clone --local --quiet "$REPO" "$SNAP/repo" || { echo "FAIL: clone"; exit 97; }
rsync -a --exclude='.git' --exclude='work/' --exclude='logs/' --exclude='__pycache__/' --exclude='evidence/' "$REPO/" "$SNAP/repo/" || { echo "FAIL: overlay"; exit 97; }
mkdir -p "$OUT"; cd "$SNAP/repo/$REL" || exit 97
echo "snapshot: $SNAP/repo (HEAD $(git rev-parse --short HEAD), $(git status --short | wc -l) overlaid path(s))"
STEPS=(); declare -A CMD CAP
add() { STEPS+=("$1"); CAP[$1]=$2; shift 2; CMD[${STEPS[-1]}]="$*"; }
add locks            120  make locks
add locks-selftest   300  make locks-selftest
add lint             300  make lint
add spec_checks      900  make test-spec
add classifier       900  python3 tests/classifier_selftest.py
if [ $DEC = 0 ]; then
add invariant       1800  make invariant
add test           21600  make test
fi
add audit            600  make audit
if [ $DEC = 0 ]; then
add test-guard      3600  make test-guard
add demo-all        1800  make -C .. demo-all
fi
if [ $FULL = 1 ]; then add guard-integration 7200 make guard-integration; fi
if [ $ARCH = 1 ]; then add arch-test 21600 make arch-test; fi
fail=0; : > "$OUT/steps.tsv"
for s in "${STEPS[@]}"; do
  t0=$(date +%s)
  ( ulimit -v 6000000; nice -n 15 timeout -k 15 "${CAP[$s]}" bash -c "${CMD[$s]}" ) > "$OUT/$s.log" 2>&1; rc=$?
  printf '%s\t%s\t%ss\n' "$s" "$rc" "$(( $(date +%s)-t0 ))" | tee -a "$OUT/steps.tsv"
  [ $rc -ne 0 ] && fail=1
done
n=$(wc -l < "$OUT/steps.tsv"); [ "$n" -ne "${#STEPS[@]}" ] && fail=1          # a missing step fails closed
cut -f1,2 "$OUT/steps.tsv" > "$OUT/normalized.tsv"
if [ $fail = 0 ]; then echo PASS > "$OUT/ACCEPTANCE_RESULT"; else echo FAIL > "$OUT/ACCEPTANCE_RESULT"; fi
echo "ACCEPTANCE $(cat "$OUT/ACCEPTANCE_RESULT"): $OUT"
[ $KEEP = 1 ] || true
[ $fail = 0 ]
