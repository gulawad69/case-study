PY=python3
.PHONY: setup corpus build eval eval-retrieval sweep router redteam test demo report promote rollback
setup:     ; pip install -r requirements.txt && cp -n .env.example .env || true
corpus:    ; $(PY) scripts/generate_corpus.py && $(PY) scripts/profile_corpus.py && $(PY) eval/build_golden.py
build:     ; $(PY) -m src.cli build v1 v2
sweep:     ; $(PY) -m eval.threshold_sweep --write
eval:      ; $(PY) -m eval.run_eval --versions v1,v2 --split test --write-md
eval-retrieval: ; $(PY) -m eval.run_eval --versions v1,v2 --retrieval-only
router:    ; $(PY) -m eval.router_eval --write-md
redteam:   ; $(PY) -m redteam.run_redteam
test:      ; $(PY) -m pytest tests -q
demo:      ; $(PY) demo/demo.py --pause
report:    ; $(PY) scripts/report.py
promote:   ; $(PY) -m src.cli promote v2
rollback:  ; $(PY) -m src.cli rollback --to v1
