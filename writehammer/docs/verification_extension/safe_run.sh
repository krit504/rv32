#!/usr/bin/env bash
# Resource-capped launcher (after the OOM incident): nice 15, 4 GB virtual-memory cap per process, 1 CPU-heavy worker.
ulimit -v 4000000
exec nice -n 15 "$@"
