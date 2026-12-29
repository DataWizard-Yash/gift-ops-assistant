#!/usr/bin/env bash
# Builds and starts everything, runs the tests and the 10 sample queries, then proves work orders survive a restart.
# Resets this project's own work orders and chat sessions first, so the transcript starts clean. Keeps the model.
set -euo pipefail
cd "$(dirname "$0")"
exec > >(tee run_all.log) 2>&1

docker info > /dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop, then try again."; exit 1; }

echo "== 1/5 Start (the first run downloads a 2.1 GB model)"
docker compose down
docker volume rm gift-ops-assistant_ops-data > /dev/null 2>&1 || true
docker compose up --build -d

echo "== 2/5 Wait for the model to load"
for i in $(seq 1 90); do
  curl -sf localhost:8000/health && break
  [ "$i" = 90 ] && { echo "The model did not load."; docker compose logs --tail 40; exit 1; }
  sleep 10
done

echo; echo "== 3/5 Tests (mocked model)"
docker compose exec -T api python -m pytest -q -p no:cacheprovider

echo "== 4/5 The 10 sample queries (real model)"
docker compose exec -T api python scripts/run_samples.py runtime/transcript.md
docker compose cp api:/app/runtime/transcript.md transcript.md

echo "== 5/5 Restart the API and list work orders again"
docker compose restart api
for i in $(seq 1 60); do curl -sf localhost:8000/work-orders && break; sleep 2; done
echo; docker stats --no-stream --format '{{.Name}}  memory {{.MemUsage}}'
docker compose logs --no-color api > model_steps.log
echo "Done. See transcript.md and run_all.log"
