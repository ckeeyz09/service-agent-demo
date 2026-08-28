.PHONY: install api web eval demo build serve docker clean distclean

VENV := backend/.venv
PY   := $(VENV)/bin/python

# Everything Python runs out of a project-local virtualenv. Homebrew and
# Debian-managed Pythons refuse system-wide installs (PEP 668), and
# --break-system-packages is not something to do to a laptop you are about
# to present from.

install: $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install -r backend/requirements.txt
	cd frontend && npm install
	@echo ""
	@echo "Done. Run 'make api' in one terminal and 'make web' in another."

$(VENV):
	python3 -m venv $(VENV)

api: $(VENV)
	cd backend && .venv/bin/python -m uvicorn app.main:app --reload --port 8000

web:
	cd frontend && npm run dev

eval: $(VENV)
	cd backend && .venv/bin/python -m evals.run_evals

demo:
	@echo "Run 'make api' in one terminal and 'make web' in another."
	@echo "Then open http://localhost:5173"

# Build the console into the backend so one process serves everything.
# This is what the container does, and what runs in production.
build:
	cd frontend && npm run build
	rm -rf backend/app/static
	cp -r frontend/dist backend/app/static

serve: build
	cd backend && .venv/bin/python -m uvicorn app.main:app --port 8000
	@echo "Open http://localhost:8000"

docker:
	docker build -t servicing-agent .
	docker run --rm -p 8000:8000 servicing-agent

clean:
	rm -f backend/app/cascade_demo.db
	rm -rf backend/app/static frontend/dist
	find . -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

distclean: clean
	rm -rf $(VENV) frontend/node_modules
