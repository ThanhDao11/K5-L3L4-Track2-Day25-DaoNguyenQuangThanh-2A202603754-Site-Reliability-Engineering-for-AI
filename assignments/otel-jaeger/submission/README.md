# Observability cho AI agent

Bài tập cá nhân mở rộng demo thành hai service HTTP. LLM và dữ liệu thời tiết đều giả lập; không cần API key.

## Chạy

Yêu cầu Docker Engine đang hoạt động và Docker Compose. Từ thư mục này:

```powershell
docker compose up -d --build
docker compose ps
```

- Agent: http://localhost:8000/health
- Jaeger: http://localhost:16686
- Prometheus: http://localhost:9090

Chạy checker từ `assignments/otel-jaeger/`:

```powershell
py check_assignment.py --json submission/evidence/check-result.json
```

Nếu thư mục evidence chưa tồn tại, tạo nó trước khi dùng `--json`. Không cần Python trên host để chạy hệ thống; checker dùng Python tiêu chuẩn. Images và các dependency Python trực tiếp/gián tiếp đều được pin version theo môi trường đã kiểm tra.

Dừng đúng stack bằng `docker compose down`. Trace và metrics dùng storage tạm của container; đây không phải triển khai production có lưu trữ bền vững.

## Kiến trúc

```text
Luồng request:
Client -- traceparent --> ai-agent-service:8000
                              | CLIENT span + inject(traceparent)
                              v
                         weather-tool-service:8001
                              | SERVER span + extract(traceparent)
                              v
                         Kết quả thời tiết
Agent --> mock LLM (span chat) --> response

Luồng telemetry:
Agent + Tool -- OTLP/gRPC --> OTel Collector
                                  | traces --> Jaeger --> Search / Trace
                                  | spanmetrics connector
                                  v
                           Prometheus exporter:8889
                                  ^ scrape mỗi 2 giây
                              Prometheus:9090
                                  ^ query
                           Jaeger Monitor:16686
```

`telemetry.py` dùng Resource/TracerProvider/OTLPSpanExporter đọc biến chuẩn `OTEL_*`. Compose đặt service name, endpoint Collector và sampler `parentbased_always_on`. Nếu parent không được sampled thì child cũng không được sampled. Không ghép trace ID bằng tay: SDK tạo span và propagator chuẩn inject/extract context.

Span CLIENT HTTP và SERVER tool được tạo tường minh, có method, URL/route và response status. Mỗi request `/chat` có SERVER span bên agent; mock LLM có GenAI operation/provider/model và số token mô phỏng. Số token chỉ là phép đếm minh họa, không phải tokenizer của model thật.

## API và lỗi

`POST /chat`, JSON gồm `query` dạng string và `fault` thuộc bảng dưới. Ví dụ trong PowerShell:

```powershell
Invoke-RestMethod http://localhost:8000/chat -Method Post -ContentType application/json -Body '{"query":"Weather?","fault":null}'
```

| fault | Hành vi | Agent trả |
|---|---|---:|
| null | Tool HTTP rồi mock LLM | 200 |
| tool_error | Tool trả 500 ở cả 3 lần; agent retry 2 lần | 503 |
| tool_timeout | Tool chờ 2 giây, client timeout sau 0,5 giây | 504 |
| llm_error | Tool thành công; mock LLM raise exception | 502 |

Retry chỉ cho 5xx: full jitter từ 0 đến `min(0,4; 0,1 × 2^(n−1))` giây. Các CLIENT span retry có `http.request.resend_count` 1/2; lần đầu không có attribute này. Timeout không retry; kết nối lỗi không retry. Timeout và lỗi LLM được ghi exception event và status ERROR trên đúng span. Các đường fault mô phỏng hoàn tất trong giới hạn 10 giây; đây không phải deadline tổng quát cho mọi lỗi mạng production.

Không ghi query, request body, prompt, completion hoặc header tùy ý vào span/event/log. Exception ứng dụng dùng thông điệp cố định; tool chỉ nhận tên fault, không nhận query. Do đó câu hỏi chứa PII không bị sao chép vào telemetry. Chỉ sử dụng dữ liệu giả khi thử.

## Monitor

Collector sinh calls và duration histogram theo service/span kind/status. Prometheus scrape endpoint nội bộ của Collector; Jaeger đọc backend Prometheus với normalize calls/duration để khớp tên metrics. Chạy checker tạo cả request tốt và lỗi, sau đó đợi các chu kỳ flush/scrape để Monitor có dữ liệu. Trong Jaeger chọn Monitor và service `ai-agent-service`.

## Bằng chứng và ảnh

Kết quả kiểm tra được lưu trong `evidence/check-result.json` khi chạy lệnh ở trên. Điểm gợi ý và chấm tay cần người chấm xác nhận, không cộng thành điểm tự động.

- Trace bình thường: hai service, bốn span; tool SERVER là con của agent CLIENT.

![Trace bình thường](screenshots/normal-trace.jpg)

- Trace lỗi tool: ba CLIENT/SERVER pairs, status ERROR, thể hiện hai lần retry.

![Trace lỗi và retry](screenshots/error-trace.jpg)

- Monitor: ba biểu đồ có dữ liệu; error rate 22% ở thời điểm chụp sau traffic checker.

![Monitor có dữ liệu RED](screenshots/monitor.jpg)

Cả lần kiểm tra đầu và lần kiểm tra sau khi `docker compose down` rồi dựng lại với dependency đã pin đều đạt 67/67 điểm tự động và 10/10 điểm gợi ý. Kết quả đầu lưu tại `evidence/check-result-initial.json`, kết quả sau dựng lại tại `evidence/check-result.json`. Đây là kiểm tra tạo lại container từ thư mục submission, chưa phải phép thử trên một máy clone độc lập. 23 điểm chấm tay còn lại do giảng viên quyết định; không suy ra điểm tổng 100. Trace trong ảnh là dữ liệu phiên chạy đầu, không còn trong memory store sau khi tạo lại Jaeger; bản JSON tương ứng đã lưu trong `evidence/trace-*.json`.

## Phạm vi hỗ trợ AI

Codex hỗ trợ triển khai code/cấu hình, giải thích propagation, kiểm tra bằng Docker và checker, và soạn tài liệu. Người học cần đọc lại từng thành phần, xác minh số liệu/ảnh và tự giải thích các lựa chọn khi nộp. Không dùng key thật hay dữ liệu khách hàng.

Tài liệu đối chiếu: [W3C Trace Context](https://www.w3.org/TR/trace-context/), [Jaeger SPM](https://www.jaegertracing.io/docs/2.6/architecture/spm/), [GenAI spans](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-spans/).
