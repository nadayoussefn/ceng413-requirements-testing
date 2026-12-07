#!/usr/bin/env bash
# Quality gate, same stages as the Week 8 lab:
#   lint -> test -> sast -> secrets -> deps -> docker  ==>  QUALITY GATE
# Run all:   ./pipeline.sh        Run one:   ./pipeline.sh test
set -u

lint()    { ruff check .; }
test()    { python -m pytest --cov=devtrack --cov-report=term-missing --cov-fail-under=80 -q; }
sast()    { bandit -q -r app.py devtrack -ll; }
secrets() {
  local report
  report="$(mktemp)"
  detect-secrets scan --all-files \
    --exclude-files '(\.venv|\.git|\.pytest_cache|\.ruff_cache|__pycache__|tests)[/\\].*' \
    --exclude-files '\.env.*' . > "$report"
  python - "$report" <<'PY'
import json, sys
results = json.load(open(sys.argv[1]))["results"]
for path, items in results.items():
    for item in items:
        print(f"{path}:{item['line_number']}  {item['type']}")
sys.exit(1 if results else 0)
PY
}
deps()    { pip-audit -r requirements.txt; }
docker()  {
  if grep -Eq '^FROM +[^ ]+:latest|^FROM +[^: ]+( |$)' Dockerfile; then
    echo "Dockerfile: base image is not pinned"; return 1; fi
  if ! grep -Eq '^USER +[^ ]+' Dockerfile; then
    echo "Dockerfile: no USER line (runs as root)"; return 1; fi
  echo "Dockerfile: pinned base image and non-root user"
}

stages=("$@")
[ ${#stages[@]} -eq 0 ] && stages=(lint test sast secrets deps docker)

failed=()
for stage in "${stages[@]}"; do
  echo "== $stage =="
  if "$stage"; then echo "-- $stage: OK"; else echo "-- $stage: FAILED"; failed+=("$stage"); fi
done

if [ ${#failed[@]} -gt 0 ]; then
  echo "QUALITY GATE: FAILED (${failed[*]})"; exit 1
fi
echo "QUALITY GATE: PASSED"
