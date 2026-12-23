# Root-level entry points for the pipelined-core demo (Multi_cycle). The writehammer study has its own Makefile.
SHELL := /bin/bash -o pipefail
PY ?= python3
MC := Multi_cycle
CORE := $(shell cd $(MC) && $(PY) -c "import run_demo;print(' '.join(run_demo.CORE))")

.PHONY: demo demo-matrix demo-selftest demo-lint demo-hazard demo-all
demo:            ## default config (caches on, latency 10, forwarding on): 21 checks, fails closed
	cd $(MC) && $(PY) run_demo.py
demo-matrix:     ## caches off; latency 1/3/10/100/400; forwarding on/off
	cd $(MC) && set -e; for f in 1 0; do \
	  $(PY) run_demo.py --fwd $$f --caches 0; \
	  for l in 1 3 10 100 400; do $(PY) run_demo.py --fwd $$f --latency $$l; done; done
demo-selftest:   ## negative controls: each must fail for its intended reason
	cd $(MC) && $(PY) demo_selftest.py
demo-lint:       ## verilator lint of the complete source set, both forwarding modes and caches off
	cd $(MC) && set -e; for g in "-GFORWARDING=1" "-GFORWARDING=0" "-GCACHES_ON=0"; do \
	  verilator --lint-only -Wall -Wno-EOFNEWLINE -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL $$g --top-module rv32_top_pipelined $(CORE); done
demo-hazard:     ## 25 directed hazard tests, forwarding on/off, caches off and on (runs in a scratch copy: it rewrites program.hex)
	d=$$(mktemp -d) && cp $(MC)/*.sv $(MC)/*.py $(MC)/program.hex $$d/ && cd $$d && set -e; \
	for o in "" --nofw; do $(PY) hazard_tests.py $$o --quiet | tail -1; for l in 1 3 10; do CACHES=1 LAT=$$l $(PY) hazard_tests.py $$o --quiet | tail -1; done; done; rm -rf $$d
demo-all: demo demo-matrix demo-selftest demo-lint demo-hazard
