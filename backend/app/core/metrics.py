"""Métriques Prometheus (F-020) : requêtes, latence, erreurs, jobs, synchronisations."""
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

registry = CollectorRegistry()
REQUESTS = Counter("paytrack_http_requests_total", "Requêtes HTTP", ["method", "route", "status"], registry=registry)
LATENCY = Histogram(
    "paytrack_http_request_seconds", "Latence HTTP", ["method", "route"], registry=registry,
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10),
)
ERRORS = Counter("paytrack_http_errors_total", "Réponses 5xx", ["route"], registry=registry)
JOBS = Counter("paytrack_jobs_total", "Jobs terminés", ["type", "outcome"], registry=registry)
JOB_SECONDS = Histogram("paytrack_job_seconds", "Durée des jobs", ["type"], registry=registry)
QUEUE_DEPTH = Gauge("paytrack_queue_depth", "Jobs en attente", registry=registry)
INTEGRATION_FAILURES = Counter("paytrack_integration_failures_total", "Échecs de synchronisation", ["provider"], registry=registry)


def render() -> bytes:
    return generate_latest(registry)
