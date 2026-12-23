#!/usr/bin/env bash
# vx_run.sh LABEL CWD -- CMD...   : capped run + ledger line (ts, cwd, cmd, rc, duration, source hash, log path)
label=$1; cwd=$2; shift 3
E=$(dirname "$(readlink -f "$0")")/evidence; mkdir -p "$E/logs"
log="$E/logs/$label.log"; s=$(date +%s); ts=$(date -Is)
( cd "$cwd" && ulimit -v 4000000 && nice -n 15 "$@" ) > "$log" 2>&1; rc=$?
h=$(cd "$cwd" && find tests rtl tb -type f \( -name '*.py' -o -name '*.sv' \) 2>/dev/null | sort | xargs sha256sum 2>/dev/null | sha256sum | cut -c1-16)
printf '%s\t%s\t%s\t%s\trc=%s\t%ss\tsrc=%s\tseed=%s\t%s\n' "$ts" "$label" "$cwd" "$*" "$rc" "$(( $(date +%s)-s ))" "$h" "${SEED:-n/a}" "$log" >> "$E/RUN_LEDGER.tsv"
tail -3 "$log"; exit $rc
