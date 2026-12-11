import atexit
import http.client
import json
import os
import random
import socket
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from opentelemetry.propagate import extract, inject
from opentelemetry.trace import SpanKind, Status, StatusCode

from telemetry import mark_error, read_body, respond, server_attributes, setup_tracing

provider, tracer = setup_tracing()
atexit.register(provider.shutdown)
tool_url = os.environ["TOOL_URL"]
tool_timeout = float(os.environ.get("TOOL_TIMEOUT_S", "0.5"))


class ToolUnavailable(Exception):
    pass


class ToolTimeout(Exception):
    pass


def call_tool(fault):
    target = urlsplit(tool_url)
    for attempt in range(3):
        if attempt:
            time.sleep(random.uniform(0, min(0.4, 0.1 * 2 ** (attempt - 1))))
        attributes = {"http.request.method": "POST", "url.full": tool_url}
        if attempt:
            attributes["http.request.resend_count"] = attempt
        with tracer.start_as_current_span("POST /weather", kind=SpanKind.CLIENT, attributes=attributes) as span:
            headers = {"Content-Type": "application/json"}
            inject(headers)
            connection = http.client.HTTPConnection(target.hostname, target.port, timeout=tool_timeout)
            try:
                connection.request("POST", target.path, json.dumps({"fault": fault}), headers)
                response = connection.getresponse()
                status = response.status
                body = response.read()
                span.set_attribute("http.response.status_code", status)
            except (TimeoutError, socket.timeout):
                error = ToolTimeout("Weather tool deadline exceeded")
                mark_error(span, error)
                raise error from None
            except (OSError, http.client.HTTPException):
                error = ToolUnavailable("Weather tool connection failed")
                mark_error(span, error)
                raise error from None
            finally:
                connection.close()
            if 500 <= status < 600:
                span.set_status(Status(StatusCode.ERROR, "tool returned 5xx"))
                if attempt < 2:
                    continue
                raise ToolUnavailable("Weather tool retries exhausted")
            if status != 200:
                span.set_status(Status(StatusCode.ERROR, "unexpected tool response"))
                raise ToolUnavailable("Weather tool rejected request")
            return json.loads(body)


def call_llm(query, weather, fault):
    with tracer.start_as_current_span("chat mock-weather-model", attributes={
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "mock",
        "gen_ai.request.model": "mock-weather-model",
        "gen_ai.usage.input_tokens": max(1, len(query.split())) + 12,
        "gen_ai.usage.output_tokens": 0,
    }) as span:
        try:
            if fault == "llm_error":
                raise RuntimeError("Simulated mock LLM failure")
            time.sleep(0.1)
            answer = f"Weather in {weather['location']}: {weather['temperature_c']} C, {weather['condition']}."
            span.set_attribute("gen_ai.usage.output_tokens", len(answer.split()))
            return answer
        except RuntimeError as error:
            mark_error(span, error)
            raise


class AgentHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        respond(self, 200 if self.path == "/health" else 404, {"ready": self.path == "/health"})

    def do_POST(self):
        if self.path != "/chat":
            respond(self, 404, {"error": "not found"})
            return
        context = extract({key.lower(): value for key, value in self.headers.items()})
        with tracer.start_as_current_span(
            "POST /chat", context=context, kind=SpanKind.SERVER,
            attributes=server_attributes("POST", "/chat"),
        ) as span:
            try:
                data = read_body(self)
                query, fault = data.get("query", ""), data.get("fault")
                if not isinstance(query, str) or fault not in (None, "tool_error", "tool_timeout", "llm_error"):
                    raise ValueError("Invalid chat request")
            except (ValueError, UnicodeError):
                span.set_attribute("http.response.status_code", 400)
                respond(self, 400, {"error": "invalid request"})
                return
            try:
                weather = call_tool(fault)
                answer = call_llm(query, weather, fault)
                code, body = 200, {"response": answer}
            except ToolTimeout:
                code, body = 504, {"error": "tool timeout"}
            except ToolUnavailable:
                code, body = 503, {"error": "tool unavailable"}
            except RuntimeError:
                code, body = 502, {"error": "LLM unavailable"}
            span.set_attribute("http.response.status_code", code)
            if code >= 500:
                span.set_status(Status(StatusCode.ERROR, "chat request failed"))
            respond(self, code, body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), AgentHandler).serve_forever()
