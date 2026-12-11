import atexit
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from opentelemetry.propagate import extract
from opentelemetry.trace import SpanKind, Status, StatusCode

from telemetry import read_body, respond, server_attributes, setup_tracing

provider, tracer = setup_tracing()
atexit.register(provider.shutdown)


class ToolHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass  # Default access logging is unnecessary for this demonstration.

    def do_GET(self):
        respond(self, 200 if self.path == "/health" else 404, {"ready": self.path == "/health"})

    def do_POST(self):
        if self.path != "/weather":
            respond(self, 404, {"error": "not found"})
            return
        context = extract({key.lower(): value for key, value in self.headers.items()})
        with tracer.start_as_current_span(
            "POST /weather", context=context, kind=SpanKind.SERVER,
            attributes=server_attributes("POST", "/weather"),
        ) as span:
            try:
                data = read_body(self)
            except (ValueError, UnicodeError):
                span.set_attribute("http.response.status_code", 400)
                respond(self, 400, {"error": "invalid request"})
                return
            fault = data.get("fault")
            if fault == "tool_timeout":
                time.sleep(2.0)
            else:
                time.sleep(0.05)
            code = 500 if fault == "tool_error" else 200
            span.set_attribute("http.response.status_code", code)
            if code >= 500:
                span.set_status(Status(StatusCode.ERROR, "simulated tool failure"))
            respond(self, code, {"error": "tool unavailable"} if code == 500 else {
                "location": "Hanoi", "temperature_c": 28, "condition": "Sunny",
            })


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8001), ToolHandler).serve_forever()
