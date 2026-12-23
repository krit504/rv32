#!/usr/bin/env bash
# vx_freeze.sh create|verify MANIFEST: hash every checker, stimulus generator, evaluation criterion and runner that a fresh campaign
# may use. `create` runs BEFORE the fresh plan is generated; `verify` runs after the campaign and fails if any file changed.
cd "$(dirname "$0")/.." || exit 97
FILES=$( { ls tb/*.sv tests/*.py tests/mutants/*.py scripts/*.sh scripts/*.py rtl/*.sv Makefile docs/CRITERIA.md docs/LOCKED.sha256 ../docs/writehammer.md 2>/dev/null; } | sort)
case "$1" in
  create) sha256sum $FILES > "$2" && echo "frozen: $(wc -l < "$2") files, manifest sha256 $(sha256sum "$2" | cut -c1-16)";;
  verify) sha256sum -c --quiet "$2" && echo "FREEZE OK: $(wc -l < "$2") files unchanged" || { echo "FREEZE VIOLATED"; exit 1; };;
  *) echo "usage: $0 create|verify MANIFEST"; exit 2;;
esac
