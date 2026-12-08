#!/bin/bash

set -e

# Gå till katalogen där scriptet ligger
cd "$(dirname "$0")"

echo "=== Hämtar senaste koden ==="
git pull --ff-only

echo "=== Aktiverar venv ==="
source venv/bin/activate

# Inaktivera venv även om något misslyckas
trap 'deactivate' EXIT

echo "=== Installerar beroenden ==="
python -m pip install -q -r requirements-test.txt

echo "=== Kör tester ==="
python -m pytest -q
