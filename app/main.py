import json, logging, os, time, uuid
from datetime import date
from fastapi import FastAPI, HTTPException, Request, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

# Fournit un traceur OpenTelemetry commun à toute l'application.
provider = TracerProvider()
if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(provider)

# Les journaux sont produits au format JSON pour faciliter leur exploitation.
logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("reservations")

# Compteurs Prometheus : nombre de requêtes, durée des réponses et refus.
REQUESTS = Counter("http_requests_total", "Requests", ["method", "path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Response time", ["path"])

app = FastAPI(title="API de réservation de terrains")
# Les réservations sont conservées uniquement en mémoire durant l'exécution.
reservations: dict[str, "Reservation"] = {}
REFUSEES = Counter("reservations_refusees_total", "Réservations refusées")


class Reservation(BaseModel):
    """Représente les données validées d'une réservation."""
    terrain: int = Field(ge=1, le=3)
    jour: date
    heure: int = Field(ge=8, le=21)
    nom: str = Field(min_length=1, max_length=50)


def creneau_pris(nouvelle: Reservation) -> bool:
    """Indique si le terrain est déjà réservé au même jour et à la même heure."""
    return any(
        (r.terrain, r.jour, r.heure) == (nouvelle.terrain, nouvelle.jour, nouvelle.heure)
        for r in reservations.values()
    )


@app.middleware("http")
async def observe(request: Request, call_next):
    """Mesure chaque requête et écrit un événement structuré dans les journaux."""
    start, status = time.perf_counter(), 500
    try:
        response = await call_next(request)
        status = response.status_code
        # Empêche l'application d'interpréter le contenu HTTP comme du HTML actif.
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    finally:
        duration = time.perf_counter() - start
        route = request.scope.get("route")
        path = route.path if route else "unmatched"
        REQUESTS.labels(request.method, path, status).inc()
        LATENCY.labels(path).observe(duration)
        log.log(logging.ERROR if status >= 500 else logging.INFO, json.dumps({
            "method": request.method, "path": request.url.path, "status": status,
            "duration_ms": round(duration * 1000, 2),
            # Identifiant de trace associé à la requête pour OpenTelemetry/Jaeger.
            "trace_id": format(trace.get_current_span().get_span_context().trace_id, "032x"),
        }))


@app.get("/health")
def health():
    """Indique si le processus API est disponible."""
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    """Expose les compteurs Prometheus au format texte attendu."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/reservations")
def lister():
    """Retourne toutes les réservations actuellement en mémoire."""
    return reservations


@app.post("/reservations", status_code=201)
def reserver(r: Reservation):
    """Crée une réservation si son créneau n'est pas déjà occupé."""
    if creneau_pris(r):
        REFUSEES.inc()
        raise HTTPException(409, "Créneau déjà réservé")
    rid = str(uuid.uuid4())
    reservations[rid] = r
    return {"id": rid}


@app.delete("/reservations/{rid}", status_code=204)
def annuler(rid: str):
    """Supprime une réservation par son identifiant unique."""
    if reservations.pop(rid, None) is None:
        raise HTTPException(404, "Réservation introuvable")


FastAPIInstrumentor.instrument_app(app)
