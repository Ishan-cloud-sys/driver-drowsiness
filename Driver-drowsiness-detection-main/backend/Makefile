PY ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)
export PYTHONPATH := src

.PHONY: install test extract evaluate train demo

install:
	$(PY) -m pip install -e ".[api,dev,tts]"

test:
	$(PY) -m pytest

extract:
	$(PY) -m fatigue extract --videos $(VIDEOS) --out data/features.csv --jobs 4

evaluate:
	$(PY) -m fatigue evaluate --features data/features.csv --subjects data/subjects.csv --outdir results --jobs 4

train:
	$(PY) -m fatigue train --features data/features.csv --out models/bundle.joblib --jobs 4

demo:
	$(PY) -m fatigue demo --outdir demo
