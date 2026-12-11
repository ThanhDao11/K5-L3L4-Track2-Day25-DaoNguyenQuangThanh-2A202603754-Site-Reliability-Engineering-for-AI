"""Shared tracing and HTTP helpers; never record request bodies in telemetry."""
import json
import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode


def setup_tracing():
    # Resource, exporter and sampler read standard OTEL_* environment variables.
    # Require explicit deployment configuration instead of a hardcoded fallback.
    for key in ("OTEL_SERVICE_NAME", "OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_TRACES_SAMPLER"):
        if not os.environ.get(key):
            raise RuntimeError(f"Missing configuration: {key}")
    provider = TracerProvider(resource=Resource.create({}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return provider, trace.get_tracer("assignment.observability")


def mark_error(span, exception):
    # Exceptions created by the app carry generic messages, never user input.
    span.record_exception(exception)
    span.set_status(Status(StatusCode.ERROR, type(exception).__name__))


def read_body(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    if length < 0 or length > 65536:
        raise ValueError("Invalid body size")
    data = json.loads(handler.rfile.read(length))
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object")
    return data


def respond(handler, code, body):
    payload = json.dumps(body).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    try:
        handler.wfile.write(payload)
    except (BrokenPipeError, ConnectionResetError):
        # A deliberately slow tool may finish after the caller timed out.
        pass


def server_attributes(method, route):
    return {"http.request.method": method, "http.route": route}
