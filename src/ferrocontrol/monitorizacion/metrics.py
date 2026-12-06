"""Metricas Prometheus: del propio sistema (peticiones, latencias, errores, uso del modelo)
y del dato de la red (frescura, trenes, proporcion con retraso, anomalias)."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

LATENCY_BUCKETS = (0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        r = self.registry
        # --- sistema ---
        self.http_requests = Counter("ferro_http_requests_total", "Peticiones HTTP", ["endpoint", "status"], registry=r)
        self.http_latency = Histogram("ferro_http_request_seconds", "Latencia HTTP", ["endpoint"],
                                      buckets=LATENCY_BUCKETS, registry=r)
        self.http_errors = Counter("ferro_http_errors_total", "Respuestas 5xx", ["endpoint"], registry=r)
        self.agent_queries = Counter("ferro_agent_queries_total", "Consultas al agente", ["mode", "outcome"], registry=r)
        self.agent_latency = Histogram("ferro_agent_seconds", "Latencia del agente", buckets=LATENCY_BUCKETS, registry=r)
        self.tool_calls = Counter("ferro_agent_tool_calls_total", "Llamadas a herramientas", ["tool"], registry=r)
        self.llm_tokens = Counter("ferro_llm_tokens_total", "Tokens del modelo", ["direction"], registry=r)
        self.llm_errors = Counter("ferro_llm_errors_total", "Errores del modelo", registry=r)
        self.guardrail_blocks = Counter("ferro_guardrail_blocks_total", "Bloqueos de guardrails", ["reason"], registry=r)
        self.ingest_runs = Counter("ferro_ingest_runs_total", "Ciclos de ingesta", ["result"], registry=r)
        self.ingest_latency = Histogram("ferro_ingest_seconds", "Duracion de la ingesta", buckets=LATENCY_BUCKETS, registry=r)
        # --- dato de la red ---
        self.data_age = Gauge("ferro_data_age_seconds", "Segundos desde la ultima lectura correcta", registry=r)
        self.trains = Gauge("ferro_trains", "Trenes en circulacion", registry=r)
        self.trains_late_ratio = Gauge("ferro_trains_late_ratio", "Proporcion de trenes con retraso", registry=r)
        self.avg_delay = Gauge("ferro_avg_delay_minutes", "Retraso medio (min)", registry=r)
        self.anomalies = Gauge("ferro_anomalies", "Anomalias activas", ["severity"], registry=r)
        self.data_source = Gauge("ferro_data_source", "Fuente activa (1=live, 0.5=cache, 0=muestra)", registry=r)

    # --- atajos usados por el resto de modulos ---
    def observe_agent(self, mode: str, outcome: str, seconds: float) -> None:
        self.agent_queries.labels(mode=mode, outcome=outcome).inc()
        self.agent_latency.observe(seconds)

    def inc_tool(self, name: str) -> None:
        self.tool_calls.labels(tool=name).inc()

    def add_tokens(self, tokens_in: int, tokens_out: int) -> None:
        self.llm_tokens.labels(direction="entrada").inc(tokens_in)
        self.llm_tokens.labels(direction="salida").inc(tokens_out)

    def render(self) -> bytes:
        return generate_latest(self.registry)
