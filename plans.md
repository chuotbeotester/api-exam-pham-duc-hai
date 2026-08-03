# Kế hoạch: Hiện thực phần Advanced — Java/Spring Boot · Kong · Keycloak · K8s · RabbitMQ · Observability

## Context

Giai đoạn trước đã hoàn thành **bộ tài liệu thiết kế** ([docs/](docs/) — 12 file markdown + 5 contract OpenAPI, validate sạch). Tài liệu mô tả kiến trúc nhưng **chưa có code hay artifact triển khai**; [README.md](README.md) ghi rõ *"Không có: code hiện thực"*.

Yêu cầu mới: **hiện thực hóa** 4 mục Advanced của practical-test checklist (Standard.md §84–89):

| # | Yêu cầu | Hiện trạng trong docs |
|---|---|---|
| 4 | Tích hợp domain service với **Kong** + **Keycloak** | chỉ trích lược ([docs/09 §2.1](docs/09-trien-khai.md)) |
| 5 | Triển khai lên **Kubernetes** | manifest mẫu, chưa đủ, chưa validate |
| 6 | **Message broker** | `definitions.json` trích lược |
| 7 | **Observability** (EFK và/hoặc Prometheus + Grafana) | OTel trích lược, **chưa có EFK** |

Kết quả mong muốn: repo triển khai chạy được thật trên máy có Docker + kind, kèm bộ kiểm chứng **chạy được ngay trong môi trường này**.

### Quyết định đã chốt với người dùng

| Hạng mục | Chốt | Ghi chú |
|---|---|---|
| Ngôn ngữ & framework | **Java 21 + Spring Boot 3.3** | Standard.md §155 liệt kê sẵn "Spring Boot" trong stack tham chiếu ⇒ **khớp hơn** lựa chọn NestJS hiện có trong docs |
| Build | **Maven multi-module** | `surefire` tích hợp TestNG sẵn |
| Unit / integration test | **TestNG** | thay Jest trong docs/06 |
| Test script API | **Playwright Java** (`APIRequestContext`) **thay hẳn Postman/Newman** | thay thế theo Standard.md §132, sẽ ghi rõ lý do |
| Log stack | **EFK mặc định + Loki là profile nhẹ** | docs hiện chỉ có Loki |
| Broker | **RabbitMQ** | giữ lập luận docs/06 §2 |
| Phạm vi code | **Walking skeleton** chạy trọn BW-01 + BW-02 | 5 domain service + 2 adapter + 2 mock |
| Bootstrap JDK | **Được phép** tải JDK 21 + Maven vào `~/.local` | không cần sudo |

### Ràng buộc môi trường

Máy hiện tại **không có** Java, Maven, Node, Docker, kubectl, kind, helm; **không có sudo**. Có Python 3.14 (`yaml`, `jsonschema`, `requests`), `git`, `wget`, `tar`, `jq`, `openssl`.

Đã kiểm chứng khả thi:
- **JDK 21 lấy được không cần root** — `apt-get download openjdk-21-jdk-headless` (gói có trong repo, 21.0.11) rồi `dpkg -x` giải nén vào `~/.local`.
- **Maven Central truy cập được** (HTTP 200) ⇒ tải được Maven, Spring Boot, TestNG, Playwright.

Hệ quả: **code Java sẽ được biên dịch và chạy test thật**. Nhưng Kong / Keycloak / K8s / RabbitMQ / Elasticsearch / Prometheus là container ⇒ **không khởi động được ở đây**; chúng được kiểm chứng bằng validator Python (cú pháp + đối chiếu chéo với tài liệu).

---

## Nguyên tắc thiết kế then chốt: hai Spring profile

Đây là thứ làm cho **cùng một bộ code** vừa test được không cần Docker, vừa chạy được trong container:

| Hạ tầng | Profile `lab` (mặc định, test ở đây) | Profile `container` (compose / K8s) |
|---|---|---|
| Lưu trữ | **H2** in-memory | **PostgreSQL** (schema-per-service) |
| Messaging | `InMemoryEventBus` (impl của `EventPublisher`/`EventConsumer`) | **RabbitMQ** qua Spring AMQP |
| Idempotency store | `ConcurrentHashMap` + TTL | **Redis** |
| Xác thực JWT | `LabJwtIssuer` — tự sinh khoá RS256 + phục vụ JWKS in-process | **Keycloak** (`issuer-uri`) |

`LabJwtIssuer` là điểm quan trọng: Spring Security OAuth2 Resource Server **thật sự verify chữ ký và scope** trong test, chỉ khác nguồn phát token. Nhờ vậy kiểm chứng được `401` khi thiếu token và `403` khi thiếu scope mà không cần Keycloak.

Mọi tên service, cổng, event, queue, scope, metric **lấy nguyên từ tài liệu đã có**, không đặt tên mới:

- **Cổng:** station 3001 · booking 3002 · billing 3003 · maintenance 3004 · notification 3005 · webhook 3006 · grid-adapter 3011 · payment-adapter 3012 · invoice-adapter 3013 · maintenance-adapter 3014 · mock-psp 4010 · mock-evnapi 4011 · mock-einvoice 4012 · mock-maintenance 4013
- **13 event** ([docs/02 §8.2](docs/02-mo-hinh-tich-hop.md)) · **5 DLQ** · **13 scope** ([docs/05 §3.2](docs/05-bao-mat.md)) · **14 metric `evc_*`** ([docs/08 §5.3](docs/08-kiem-thu-va-van-hanh.md)) · **20 mã lỗi `EVC-*`** ([docs/03 §3.4](docs/03-thiet-ke-api.md))

---

## Cây file cần tạo

```
api-exam/
├── pom.xml                              # parent, packaging=pom, quản lý version tập trung
├── evcharge-common/                     # VIẾT TRƯỚC — mọi module phụ thuộc
│   └── src/main/java/vn/evcharge/common/
│       ├── error/       EvcError, mã EVC-*, @RestControllerAdvice, envelope {data,meta}/{error}
│       ├── web/         ApiResponse<T>, CursorPage<T>, filter correlation-id, ETag/If-Match
│       ├── idempotency/ IdempotencyStore (5 tình huống docs/03 §7.2) + @Idempotent
│       ├── resilience/  cấu hình Resilience4j theo ma trận docs/02 §6
│       ├── messaging/   EventEnvelope (docs/02 §8.3), EventPublisher/Consumer, DLQ, traceparent
│       ├── security/    resource server, HmacWebhookVerifier (raw body, so sánh hằng thời gian)
│       └── observability/ 14 metric Micrometer, logger JSON + redaction, OTel
├── booking-service/                     # SAGA ORCHESTRATOR — trọng tâm
├── billing-service/  station-service/  maintenance-service/  webhook-service/
├── grid-adapter/                        # ACL: UTC, kW dạng chuỗi "120.00", timeout 3s
├── payment-adapter/                     # ACL: exponent=0 cho VND, KHÔNG retry authorize
├── mock-psp/                            # có state: 8 bất biến + chaos knobs (docs/07 §2)
├── mock-evnapi/                         # có state: 6 bất biến, DELETE trả công suất thật
├── evcharge-tests/                      # Playwright + TestNG — kịch bản S1–S12
│   └── src/test/java/vn/evcharge/tests/
│       ├── support/ ServiceHarness (boot toàn hệ in-process), PlaywrightApi, TokenFactory
│       ├── scenario/ S01..S12
│       └── testng.xml
├── deploy/
│   ├── docker-compose.yml               # profiles: core · full · efk · loki
│   ├── .env.example                     # chỉ giá trị giả
│   ├── kong/kong.yaml                   # DB-less khai báo
│   ├── keycloak/realm-evcharge.json     # 7 client + 13 scope + user mẫu
│   ├── postgres/init-schemas.sql
│   ├── rabbitmq/{definitions.json,rabbitmq.conf}
│   ├── observability/
│   │   ├── otel-collector-config.yaml
│   │   ├── prometheus/{prometheus.yml,rules/evcharge-alerts.yml}
│   │   ├── grafana/provisioning/... + dashboards/*.json      # 5 dashboard docs/08 §5.4
│   │   ├── efk/{fluent-bit.conf,parsers.conf,es-index-template.json,kibana-objects.ndjson}
│   │   └── loki/{loki-config.yml,promtail-config.yml}
│   └── k8s/
│       ├── kind-config.yaml
│       ├── base/                        # namespace, deployment, service, hpa, pdb, networkpolicy
│       ├── overlays/{efk,loki}/
│       └── helm/evcharge/               # Chart.yaml, values*.yaml, templates/
├── tools/
│   ├── bootstrap-java.sh                # tải JDK 21 + Maven vào ~/.local
│   └── validate_deploy.py               # validator artifact triển khai (Python)
└── docs/                                # cập nhật — xem bảng bên dưới
```

---

## Nội dung chốt cho từng nhóm artifact

### Spring Boot — điểm cần khớp tài liệu
- **Health:** cấu hình Actuator `management.endpoints.web.base-path=/` + health group `live`/`ready` ⇒ URL đúng `/health/live`, `/health/ready` như [docs/08 §4](docs/08-kiem-thu-va-van-hanh.md). `/health` là controller riêng trả thêm trạng thái circuit breaker từng đối tác. **Phụ thuộc đối tác không nằm trong readiness** — đối tác hỏng không được kéo pod ra khỏi load balancer.
- **Metric:** Micrometer + registry Prometheus, expose `/actuator/prometheus`. Đăng ký đủ 14 metric `evc_*` trong `evcharge-common`.
- **Resilience4j:** `TimeLimiter` + `Retry` (exponential backoff + jitter) + `CircuitBreaker`, tham số **đúng ma trận docs/02 §6** — đặc biệt `payment-adapter.authorize` có `maxAttempts=1` (cố ý không retry).

### Kong (`deploy/kong/kong.yaml`)
DB-less khai báo. Mỗi service một `service` + `routes` khớp **đúng path trong `openapi.yaml`**. Plugin theo [docs/05 §6.1](docs/05-bao-mat.md): `jwt` · `rate-limiting` (theo `credential`, backend Redis) · `correlation-id` · `request-size-limiting` · `ip-restriction` (chỉ route webhook) · `cors` · `prometheus` · `opentelemetry`. Route webhook **không có** `jwt` — khớp với `securityScheme: hmacSignature` trong contract.

### Keycloak (`deploy/keycloak/realm-evcharge.json`)
Realm `evcharge`, **7 client + 13 scope** đúng bảng [docs/05 §3.1–3.2](docs/05-bao-mat.md). Access token 5 phút, RS256, refresh rotation bật, `evcharge-driver-app` là public client + PKCE `S256`. Kèm 2 user giả lập.

### Kubernetes (`deploy/k8s/`)
5 namespace. Mỗi service: Deployment (3 probe, `resources`, `runAsNonRoot`, `readOnlyRootFilesystem`) + Service + HPA + PDB. **NetworkPolicy bắt buộc** — mô hình phân quyền dựa trên việc service tin header `X-Driver-Id` do Kong chèn ([docs/05 §6.2](docs/05-bao-mat.md)); thiếu policy này là bypass được toàn bộ. Overlay `efk`/`loki`. Helm chart sinh Deployment từ `.Values.services`. Image: `eclipse-temurin:21-jre-alpine` + jar.

### RabbitMQ (`deploy/rabbitmq/definitions.json`)
3 exchange (`evcharge.events` topic · `evcharge.retry` · `evcharge.dlx`) · queue nghiệp vụ `quorum` · 3 queue trễ (5s/30s/5m) qua TTL+DLX · 5 DLQ. Binding `station.fault.detected` vào **hai** queue (`q.maintenance.fault`, `q.booking.fault`) — fan-out hai nhánh BW-02.

### Observability
- **Trace:** OTel Java agent hoặc SDK; **`traceparent` truyền qua header message RabbitMQ** — thiếu bước này trace đứt tại broker.
- **Log:** JSON ra stdout (Logback + encoder JSON) có redaction → Fluent Bit → Elasticsearch → Kibana (mặc định) hoặc Promtail → Loki (profile nhẹ). Mọi dòng log mang `traceId`.
- **Alert:** đúng 8 cảnh báo [docs/08 §5.5](docs/08-kiem-thu-va-van-hanh.md).

---

## Tài liệu cần cập nhật

Hiện thực làm một số chỗ trong docs **sai đi** — không sửa thì bộ tài liệu tự mâu thuẫn:

| File | Sửa gì |
|---|---|
| [docs/06](docs/06-tech-stack.md) | §1 backend NestJS → **Spring Boot 3 / Java 21** (đảo primary ↔ alternative, viện dẫn Standard.md §155); test Jest→**TestNG**, Postman/Newman→**Playwright Java** (§132); §5 cấu trúc repo → cây Maven thật; §6 bảng thư viện (`opossum`→**Resilience4j**); §8 ngân sách RAM (JVM + EFK nặng hơn); §9 bảng đối chiếu stack tham chiếu |
| [docs/07](docs/07-mock-services.md) | 4 đoạn code TypeScript (`idempotency.ts`, `capacity.ts`, `sign.ts`, `contract-guard.ts`) → **Java**; giữ Prism cho mock-einvoice/mock-maintenance |
| [docs/08](docs/08-kiem-thu-va-van-hanh.md) | **§2 viết lại**: Postman/Newman → Playwright + TestNG (cấu trúc suite, ví dụ assertion, tiêu chí thông qua); §5.1 sơ đồ thêm nhánh EFK; §5.2 snippet OTel → Java; §7 CI: `newman` → `mvn verify` + `validate_deploy.py` |
| [docs/09](docs/09-trien-khai.md) | Thay "trích lược" bằng **dẫn chiếu file thật**; thêm mục EFK + hai overlay; thêm quy trình chạy đầy đủ |
| [docs/10](docs/10-checklist-review-kien-truc.md) | Thêm nhóm **G · Hiện thực & triển khai**; cập nhật 3 Gap cũ (B9/B10/E13) theo tình hình mới; cập nhật bảng kết quả kiểm chứng |
| [docs/00](docs/00-muc-luc-va-artifact-chain.md), [README.md](README.md) | Cây sản phẩm, phạm vi (không còn *"không có code"*), lệnh build & kiểm chứng |

---

## Thứ tự thực hiện

0. **`api-exam/plans.md`** — lưu toàn bộ nội dung kế hoạch này thành file trong project để theo dõi và đối chiếu về sau (đây là việc làm đầu tiên ngay khi được duyệt).
1. **`tools/bootstrap-java.sh`** — tải JDK 21 (`apt-get download` + `dpkg -x`, kèm gói phụ thuộc `java-common`, `openjdk-21-jre-headless`) và Maven vào `~/.local`. Xác nhận `javac -version` + `mvn -v` chạy được **trước khi viết code**.
2. `pom.xml` parent + `evcharge-common` → `mvn -q test` xanh.
3. `mock-psp` + `mock-evnapi` (cần trước để adapter có đích gọi).
4. `grid-adapter` + `payment-adapter`.
5. `booking-service` (saga) → `billing` → `station` → `maintenance` → `webhook`.
6. `evcharge-tests` — Playwright + TestNG, kịch bản S1–S12. **Không đi tiếp khi chưa xanh.**
7. `deploy/` — compose → kong → keycloak → rabbitmq → observability → k8s → helm.
8. `tools/validate_deploy.py` + chạy toàn bộ validator.
9. Cập nhật docs theo bảng trên + `docs/tools/embed-openapi.py --check`.

---

## Verification

### Chạy được ngay tại đây

1. **Build & unit/integration test** — `mvn -q verify`
   TestNG chạy với profile `lab` (H2 + in-memory bus + `LabJwtIssuer`). Bao gồm: mô hình lỗi, idempotency 5 tình huống, backoff+jitter, ngưỡng circuit breaker, HMAC (raw body + timestamp window + so sánh hằng thời gian), ánh xạ dữ liệu đối tác (đặc biệt `exponent=0` cho VND).

2. **Kịch bản API S1–S12 bằng Playwright + TestNG** — `mvn -q -pl evcharge-tests test`
   `ServiceHarness` boot toàn bộ service in-process trên đúng cổng tài liệu; Playwright `APIRequestContext` gọi thật qua HTTP. Đặt `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1` (chỉ dùng API, không cần trình duyệt). Phải chứng minh:
   - **S3** — PSP từ chối ⇒ công suất **thực sự được trả lại** ⇒ đặt lại đúng slot đó thành công. Bằng chứng saga bồi hoàn đúng.
   - **S12** — gửi lại cùng `Idempotency-Key` ⇒ `Idempotent-Replay: true`, **cùng `bookingId`**, không tạo bản ghi thứ hai.
   - **S5** — capture lỗi hết retry ⇒ vào `billing.capture.dlq`, booking `PAYMENT_FAILED`, phiên sạc vẫn được ghi nhận.
   - **S8** — `errorRate: 0.8` ⇒ breaker mở sau ~20 request ⇒ `503` + `Retry-After`.
   - **S9** — webhook trùng ⇒ chỉ xử lý 1 lần, lần sau `duplicate: true`.
   - **Bảo mật** — không token ⇒ `401`; thiếu scope ⇒ `403`; webhook sai chữ ký ⇒ `401`.

3. **Validator artifact triển khai** — `python3 tools/validate_deploy.py`
   - Mọi YAML/JSON parse được; K8s có `apiVersion`/`kind`, `selector` khớp label `template`, đủ 3 probe, có `resources`, image pin tag, **không có secret dạng chữ thường**.
   - **Đối chiếu chéo với tài liệu và code** (phần giá trị nhất): route Kong ⊆ path `openapi.yaml` · client & scope realm Keycloak == bảng docs/05 §3 · routing key RabbitMQ ⊆ 13 event docs/02 §8.2 · metric trong alert rule ⊆ metric **code Java thật đăng ký** · tên service compose == K8s == bảng cổng docs/06 §4 · dashboard Grafana JSON hợp lệ, `datasource` uid trỏ tới datasource đã provision.

4. **Kiểm chứng cũ không được vỡ** — `python3 docs/tools/validate-openapi.py docs/openapi/*.yaml` · `cd docs && python3 tools/embed-openapi.py --check` · kiểm tra link nội bộ.

### Chỉ chạy được khi có Docker (ghi lệnh vào docs/09)

`docker compose --profile full up -d` → `kind create cluster` → `helm upgrade --install` → `mvn verify -Denv=k8s`.

### Giới hạn trung thực — ghi vào docs/10

Kong, Keycloak, Kubernetes, RabbitMQ, Elasticsearch/Kibana, Prometheus/Grafana **chưa từng được khởi động** trong môi trường này. Cái được kiểm chứng là *tính hợp lệ và nhất quán của cấu hình*, cộng với *tính đúng đắn của nghiệp vụ và bảo mật qua test Java chạy thật*. **Không được ghi là "đã triển khai thành công"**.
