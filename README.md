# API de réservation de terrains de sport
A small REST API (FastAPI) with CI/CD, metrics, logs, tracing, security scans and Kubernetes manifests.
3 pitches, one-hour slots from 08:00 to 21:00. A slot cannot be booked twice (HTTP 409).
Reservations are kept in memory and are lost on restart.

## Run locally
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt -r requirements-dev.txt
    python -m pytest
    uvicorn app.main:app --reload --no-access-log

## Docker Compose
    docker compose up --build
API docs http://localhost:8000/docs, Prometheus :9090, Grafana :3000 (admin/admin), Jaeger :16686

In Grafana, create panels with:
- `sum by (path) (rate(http_requests_total[1m]))`
- `sum(rate(http_request_duration_seconds_sum[1m])) / sum(rate(http_request_duration_seconds_count[1m]))`
- `reservations_refusees_total`

## API examples
    curl -X POST localhost:8000/reservations -H 'Content-Type: application/json' -d '{"terrain":1,"jour":"2027-02-01","heure":18,"nom":"Sami"}'
    curl localhost:8000/reservations
    curl -X DELETE localhost:8000/reservations/<id>

## Kubernetes (kind)
    kind create cluster
    docker build -t reservation-api:local .
    kind load docker-image reservation-api:local
    kubectl apply -f k8s/
    kubectl port-forward service/reservation-api 8000:8000
Jaeger UI: `kubectl port-forward service/jaeger 16686:16686`

## CI/CD
Add repository secrets `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` before pushing to main.
The pipeline tests, runs Bandit (SAST), deploys to a temporary kind cluster, runs OWASP ZAP (DAST) and publishes the image.
Download the scan reports from the run's Artifacts.

## Image Docker
    docker run -p 8000:8000 kaissf/reservation-api:latest