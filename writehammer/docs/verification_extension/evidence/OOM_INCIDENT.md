# OOM incident (2026-12-19 21:43, 21:47, 2026-12-20 10:25)
journalctl: kernel OOM-killer killed `python3` (anon-rss 7.8 GB, then 9.4 GB) inside the VS Code scope (app-code-*.scope); machine has 14.8 GB.
Cause: memiface/pair_search.py (explicit-state product search, no state cap, parent map for every node) was run three times.
Mitigation: MAX_STATES cap in pair_search.py; every later command runs under `ulimit -v` (2 GB) and `nice`; campaigns use 1 worker.
Consequence: the 2026-12-19 background mutation campaigns were killed with the session; they are rerun from scratch.
