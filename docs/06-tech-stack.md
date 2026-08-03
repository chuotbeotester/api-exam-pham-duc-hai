# 06 — Bộ công nghệ (tech stack)

> Artifact chain: [Nghiệp vụ](01-tong-quan-nghiep-vu.md) → [Mô hình tích hợp](02-mo-hinh-tich-hop.md) → [Thiết kế API](03-thiet-ke-api.md) → [Contract](04-api-contract.md) → [Bảo mật](05-bao-mat.md) → **[Tech stack]** → [Test & Ops](08-kiem-thu-va-van-hanh.md)

Đáp ứng yêu cầu đề bài mục 3: *"Xác định bộ công nghệ để triển khai tất cả các dịch vụ (bao gồm ít nhất 1 dịch vụ giả lập của đối tác)"*, và pillar **3.6 Reference stack** (Standard.md §30).

---

## 1. Bảng công nghệ tổng hợp

| Vai trò | Lựa chọn | Phương án thay thế | Vì sao chọn |
|---|---|---|---|
| **Domain service** | NestJS + TypeScript (Node 20 LTS) | Spring Boot 3 (Java 21) | Cùng ngôn ngữ với mock service và script kiểm thử → giảm chi phí chuyển ngữ cảnh. NestJS có sẵn DI, module, interceptor, và tích hợp OpenAPI tốt. |
| **CSDL nghiệp vụ** | PostgreSQL 16, **schema riêng cho từng service** | MySQL 8 | Ràng buộc dữ liệu mạnh cho nghiệp vụ tiền bạc; hỗ trợ `jsonb` để lưu payload đối tác; transaction tốt cho saga log. |
| **Cache & idempotency** | Redis 7 | Memcached | Có TTL, khóa phân tán (`SET NX PX`), cấu trúc dữ liệu phong phú. Kong cũng dùng Redis cho rate limit dùng chung. |
| **Message broker** | **RabbitMQ 3.13** | Kafka / Redpanda | Xem §2 — lý do chọn chi tiết |
| **API Gateway** | Kong 3.6 (DB-less) | Traefik, APISIX | Yêu cầu của khóa học. DB-less cho phép cấu hình nằm trong git, review và rollback được. |
| **IdP** | Keycloak 25 | Auth0, Ory Hydra | Yêu cầu của khóa học. Mã nguồn mở, hỗ trợ đầy đủ OAuth2 + OIDC, làm identity broker được (đường mở sang VNeID). |
| **Secret** | HashiCorp Vault | Sealed Secrets, SOPS | Có xoay khóa tự động và PKI để cấp chứng chỉ mTLS. |
| **Mock đối tác** | Prism (3 mock) + Express có state (1 mock PSP) | WireMock, MockServer | Xem §3 |
| **Observability — metric** | Prometheus + Grafana | VictoriaMetrics | Chuẩn thực tế; Kong có sẵn plugin `prometheus`. |
| **Observability — trace** | OpenTelemetry SDK → Collector → Jaeger | Zipkin, Tempo | OTel là chuẩn trung lập nhà cung cấp; đổi backend không phải sửa code. |
| **Observability — log** | Pino (JSON) → Promtail → Loki | EFK (Elasticsearch + Fluentd + Kibana) | Loki nhẹ hơn nhiều cho môi trường lab; truy vấn theo nhãn khớp với Prometheus. EFK là lựa chọn thay thế mà Standard.md nêu. |
| **Kiểm thử API** | Postman + Newman | Insomnia, Hurl | Yêu cầu của khóa học; Newman chạy được trong CI. |
| **Contract test** | Pact | Spring Cloud Contract | Chặn drift giữa spec và code ở cả hai phía. |
| **Test tích hợp** | Jest + Testcontainers | docker-compose thủ công | Vòng đời hạ tầng do test tự quản lý → không có test "chạy máy tôi thì được". |
| **Test tải** | k6 | Gatling, Locust | Kịch bản viết bằng JavaScript, cùng ngôn ngữ với phần còn lại. |
| **Lint contract** | Spectral | — | Yêu cầu của khóa học. |
| **Kiểm tra tương thích ngược** | `oasdiff` / `openapi-diff` | — | Tự động chặn breaking change không tăng version. |
| **Sinh tài liệu** | Redoc / Redocly CLI | Swagger UI | Trang tĩnh, đọc tốt trên mobile. Swagger UI dùng song song cho việc thử API. |
| **Container** | Docker + Docker Compose (dev) | Podman | |
| **Điều phối** | Kubernetes (Kind cục bộ / K3s) + Helm | Nomad | Yêu cầu phần Advanced. |
| **CI/CD** | GitHub Actions | GitLab CI, Jenkins | |
| **Quét secret** | gitleaks | truffleHog | Thực thi quy tắc "không secret trong repo". |

---

## 2. Chọn message broker: RabbitMQ

| Tiêu chí | RabbitMQ | Kafka |
|---|---|---|
| **DLQ** | Có sẵn qua Dead Letter Exchange, khai báo bằng cấu hình | Phải tự viết consumer đẩy sang topic lỗi |
| **Retry có độ trễ** | Có sẵn qua TTL + DLX (queue trễ 5s/30s/5m) | Phải tự cài hoặc dùng thư viện ngoài |
| **Định tuyến** | Topic exchange với wildcard — hợp với `station.fault.detected` fan-out 2 nhánh | Partition theo khóa; định tuyến phức tạp phải làm ở consumer |
| **Thông lượng** | Hàng chục nghìn msg/s — thừa cho quy mô này | Hàng triệu msg/s |
| **Lưu lại lịch sử & replay** | Hạn chế | Điểm mạnh — replay từ offset bất kỳ |
| **Vận hành** | Nhẹ, một container là chạy | Cần ZooKeeper/KRaft, tinh chỉnh nhiều hơn |

**Kết luận:** yêu cầu trọng tâm của bài này là **DLQ và retry có kiểm soát** ([02 §8.4](02-mo-hinh-tich-hop.md#84-chính-sách-dlq)) chứ không phải thông lượng cực lớn hay replay lịch sử. RabbitMQ cho hai thứ đó gần như miễn phí về công sức. Quy mô một CPO cỡ vài nghìn phiên sạc mỗi ngày còn cách rất xa giới hạn của RabbitMQ.

**Khi nào nên đổi sang Kafka:** khi bắt đầu thu thập `MeterValues` theo thời gian thực từ hàng nghìn trụ sạc (mỗi trụ vài bản ghi/giây) để phân tích. Lúc đó dữ liệu telemetry đi Kafka, còn sự kiện nghiệp vụ vẫn ở RabbitMQ — hai loại tải rất khác nhau.

---

## 3. Chiến lược mock đối tác

Yêu cầu đề bài là **tối thiểu 1 mock**; bài này làm **4** — mỗi đối tác một mock, để chạy được toàn bộ luồng end-to-end mà không phụ thuộc hệ thống ngoài nào.

| Mock | Công nghệ | Cổng | Vì sao |
|---|---|---|---|
| `mock-psp` | **Express + TypeScript, có state** | 4010 | Cần **state thật**: authorize rồi mới capture được, capture không vượt hold, void là idempotent, tổng refund không vượt capture. Mock tĩnh không diễn được các ràng buộc này. Đây cũng là mock cần các "núm chaos" để thử resilience. |
| `mock-evnapi` | **Express + TypeScript, có state** | 4011 | Cần theo dõi công suất còn lại theo khung giờ để `409` khi hết chỗ, và để `DELETE` thật sự trả lại công suất — nếu không thì không kiểm chứng được nhánh bồi hoàn của saga. |
| `mock-einvoice` | **Prism** (từ `partner-einvoice.yaml`) | 4012 | Luồng đơn giản, chủ yếu là gửi đi rồi nhận webhook. Prism trả về đúng `example` trong contract là đủ. |
| `mock-maintenance` | **Prism** (từ `partner-maintenance.yaml`) | 4013 | Tương tự; phần thú vị nằm ở webhook, do một script riêng bắn ra. |

Ngoài ra có `webhook-simulator` — script phát webhook có ký HMAC hợp lệ để kiểm thử các nhánh bất đồng bộ. Chi tiết toàn bộ ở [07-mock-services.md](07-mock-services.md).

**Nguyên tắc:** mock được sinh từ **chính file OpenAPI của đối tác**, không phải viết tay độc lập. Contract đổi thì mock đổi theo ngay — không có chuyện mock và contract nói hai chuyện khác nhau.

---

## 4. Danh sách dịch vụ

### 4.1. Domain service

| Service | Cổng | Trách nhiệm | CSDL | Publish | Consume |
|---|---|---|---|---|---|
| `station-service` | 3001 | Trạm, connector, trạng thái; **CSMS adapter OCPP 1.6J** (WebSocket) | `station` | `session.started`, `session.completed`, `station.fault.detected`, `station.recovered` | `booking.confirmed`, `workorder.completed` |
| `booking-service` | 3002 | Đặt lịch, khung giờ, **saga orchestrator** | `booking` | `booking.created`, `booking.confirmed`, `booking.cancelled` | `session.*`, `payment.*`, `station.fault.detected` |
| `billing-service` | 3003 | Bảng giá, điều phối thanh toán, yêu cầu hóa đơn | `billing` | `payment.authorized`, `payment.captured`, `payment.failed`, `invoice.issued` | `session.completed`, `booking.cancelled` |
| `maintenance-service` | 3004 | Fault → work order, theo dõi SLA | `maintenance` | `workorder.dispatched`, `workorder.completed` | `station.fault.detected` |
| `notification-service` | 3005 | Push, SMS, email | `notification` | — | tất cả (fan-out) |
| `webhook-service` | 3006 | Nhận webhook đối tác: verify HMAC → chống trùng → enqueue | *(chỉ Redis)* | `partner.event.received` | — |

### 4.2. Partner adapter (anti-corruption layer)

| Adapter | Cổng | Gọi đối tác nào | Đóng gói gì |
|---|---|---|---|
| `grid-adapter` | 3011 | EVNAPI (4011) | timeout 3s · retry 2 · circuit breaker · quy đổi múi giờ · kW dạng chuỗi thập phân |
| `payment-adapter` | 3012 | PSP (4010) | timeout 5s · **không retry trên authorize** · retry 5 trên capture · `exponent: 0` cho VND |
| `invoice-adapter` | 3013 | E-invoice (4012) | timeout 10s · retry theo lịch giãn 24h · bỏ `taxCode` với khách cá nhân |
| `maintenance-adapter` | 3014 | Bảo trì (4013) | timeout 5s · retry 3 · ánh xạ OCPP errorCode → faultCategory · làm phẳng `geo` |

**Vì sao adapter là service riêng chứ không phải thư viện dùng chung:** circuit breaker cần **state chung cho toàn bộ lưu lượng** tới một đối tác. Nếu adapter là thư viện nhúng vào 5 service, sẽ có 5 breaker độc lập, mỗi cái phải tự học rằng đối tác đang hỏng — chậm gấp 5 lần và tốn 5 lần lượng request vô ích. Đặt thành service riêng thì một breaker duy nhất quyết định cho tất cả.

### 4.3. Hạ tầng

| Thành phần | Cổng | Ghi chú |
|---|---|---|
| Kong Gateway | 8000 (proxy), 8001 (admin) | DB-less |
| Keycloak | 8080 | Realm `evcharge` nạp từ file JSON |
| PostgreSQL | 5432 | Schema riêng từng service |
| Redis | 6379 | Idempotency, rate limit, khóa phân tán |
| RabbitMQ | 5672, 15672 (UI) | Topic exchange + DLX |
| Vault | 8200 | Chế độ dev khi chạy cục bộ |
| OTel Collector | 4317 (gRPC), 4318 (HTTP) | |
| Prometheus | 9090 | |
| Grafana | 3000 | Dashboard nạp sẵn |
| Jaeger | 16686 | |
| Loki | 3100 | |

---

## 5. Cấu trúc repository

```
evcharge-hub/
├── docs/                          # bộ tài liệu này
│   ├── openapi/                   # contract (nguồn chuẩn)
│   └── tools/                     # script nhúng & validate contract
├── services/
│   ├── station-service/
│   ├── booking-service/
│   ├── billing-service/
│   ├── maintenance-service/
│   ├── notification-service/
│   └── webhook-service/
├── adapters/
│   ├── grid-adapter/
│   ├── payment-adapter/
│   ├── invoice-adapter/
│   └── maintenance-adapter/
├── mocks/
│   ├── mock-psp/                  # Express có state + chaos knobs
│   ├── mock-evnapi/               # Express có state
│   ├── mock-einvoice/             # Prism (dùng contract)
│   ├── mock-maintenance/          # Prism (dùng contract)
│   └── webhook-simulator/         # bắn webhook có ký HMAC
├── packages/                      # thư viện dùng chung
│   ├── common-errors/             # mô hình lỗi EVC-*, middleware
│   ├── common-http/               # HTTP client có retry/timeout/breaker
│   ├── common-observability/      # thiết lập OTel, logger có redaction
│   └── common-messaging/          # publisher/consumer, envelope, DLQ
├── deploy/
│   ├── docker-compose.yml
│   ├── kong/kong.yaml
│   ├── keycloak/realm-evcharge.json
│   ├── k8s/                       # manifest & Helm chart
│   └── observability/             # cấu hình Prometheus, Grafana, OTel
├── tests/
│   ├── postman/                   # collection + environment
│   ├── pact/                      # contract test
│   ├── integration/               # Jest + Testcontainers
│   └── k6/                        # kịch bản test tải
├── .github/workflows/ci.yml
├── .env.example                   # chỉ giá trị giả
└── package.json                   # npm workspaces
```

**Monorepo với npm workspaces.** Lý do: contract, service, adapter và mock phải thay đổi **cùng một commit** khi API đổi. Chia thành nhiều repo sẽ dẫn tới cảnh contract đã sửa mà mock chưa theo kịp — đúng thứ mà quy trình contract-first muốn tránh.

---

## 6. Thư viện dùng chung

| Package | Nội dung chính | Vì sao tách riêng |
|---|---|---|
| `common-errors` | Lớp lỗi `EvcError`, bảng mã lỗi, exception filter của NestJS | Bảo đảm mọi service trả **đúng một** hình dạng lỗi. Không có chỗ nào tự chế mô hình lỗi riêng. |
| `common-http` | Client bọc timeout + retry + backoff có jitter + circuit breaker (`opossum`) | Chính sách resilience nằm một chỗ, khớp với ma trận ở [02 §6](02-mo-hinh-tich-hop.md#6-ma-trận-resilience). Sửa chính sách không phải sửa 10 nơi. |
| `common-observability` | Khởi tạo OTel, logger Pino có redaction, middleware correlation-id | Bảo đảm **mọi** service phát trace và log cùng định dạng — điều kiện để trace xuyên suốt hoạt động được. |
| `common-messaging` | Publisher/consumer RabbitMQ, envelope chuẩn, cấu hình DLX, truyền `traceparent` qua broker | Không truyền `traceparent` qua broker thì trace bị **đứt tại broker** — mất hẳn khả năng lần theo luồng bất đồng bộ. |

---

## 7. Sơ đồ triển khai — Docker Compose

```mermaid
graph TB
    subgraph net["Mạng Docker: evcharge-net"]
        subgraph edge["Biên"]
            KONG["kong :8000"]
            KC["keycloak :8080"]
        end
        subgraph svc["Domain services :3001-3006"]
            S1["station"]
            S2["booking"]
            S3["billing"]
            S4["maintenance"]
            S5["notification"]
            S6["webhook"]
        end
        subgraph adp["Adapters :3011-3014"]
            A1["grid"]
            A2["payment"]
            A3["invoice"]
            A4["maintenance"]
        end
        subgraph mk["Partner mocks :4010-4013"]
            M1["mock-psp<br/><i>có state</i>"]
            M2["mock-evnapi<br/><i>có state</i>"]
            M3["mock-einvoice<br/><i>Prism</i>"]
            M4["mock-maintenance<br/><i>Prism</i>"]
        end
        subgraph inf["Hạ tầng"]
            PG[("postgres :5432")]
            RD[("redis :6379")]
            MQ["rabbitmq :5672"]
            VA["vault :8200"]
        end
        subgraph obs["Observability"]
            OT["otel-collector"]
            PR["prometheus :9090"]
            GF["grafana :3000"]
            JG["jaeger :16686"]
            LK["loki :3100"]
        end
    end

    KONG --> svc
    KONG -.-> KC
    svc --> adp
    adp --> mk
    mk -.->|webhook| KONG
    svc --- PG
    svc --- MQ
    adp --- RD
    adp -.-> VA
    svc -.-> OT
    adp -.-> OT
    OT --> PR
    OT --> JG
    OT --> LK
    PR --> GF
    LK --> GF

    style KONG fill:#1a5f8a,color:#fff
    style KC fill:#6a2a8a,color:#fff
    style MQ fill:#8a5a1a,color:#fff
```

### 7.1. Khởi động

```bash
cp .env.example .env          # điền giá trị giả cho môi trường lab
docker compose up -d          # ~25 container
npm run seed                  # nạp dữ liệu mẫu: 3 trạm, 12 connector, 5 tài xế
npm run smoke                 # Newman chạy bộ smoke test
```

Thứ tự phụ thuộc khai báo bằng `depends_on` + healthcheck: hạ tầng → Keycloak → Kong → mock → adapter → domain service.

---

## 8. Ngân sách tài nguyên (lab)

| Nhóm | Container | RAM | Ghi chú |
|---|---|---|---|
| Hạ tầng | 4 | ~1,5 GB | PostgreSQL, Redis, RabbitMQ, Vault |
| Biên | 2 | ~1,2 GB | Keycloak chiếm phần lớn |
| Domain service | 6 | ~1,2 GB | ~200 MB mỗi Node service |
| Adapter | 4 | ~0,8 GB | |
| Mock | 4 | ~0,5 GB | |
| Observability | 5 | ~1,5 GB | |
| **Tổng** | **25** | **~6,7 GB** | Máy phát triển cần tối thiểu **8 GB** RAM trống |

Với máy yếu hơn, có profile `docker compose --profile core up` chạy 12 container (bỏ observability và 2 mock Prism).

---

## 9. Đối chiếu với stack tham chiếu của khóa học (Standard.md §148–160)

| Vai trò | Khóa học đề xuất | Bài này dùng | Có thay thế không |
|---|---|---|---|
| Spec & docs | OpenAPI 3.0, Swagger Editor, Redoc | ✅ giống + Spectral, oasdiff | Không |
| Gateway & policy | Kong | ✅ Kong 3.6 DB-less | Không |
| IdP | Keycloak | ✅ Keycloak 25 | Không |
| Backend mẫu | Spring Boot / Node.js | ✅ **NestJS (Node.js)** | Không |
| Message broker | Kafka hoặc RabbitMQ | ✅ **RabbitMQ** (có nêu lý do ở §2) | Không |
| Test API | Postman, Newman | ✅ giống | Không |
| Contract test | Pact | ✅ Pact | Không |
| Observability | Prometheus, Grafana, OTel/Jaeger | ✅ giống + **Loki thay EFK** | **Có** — xem ghi chú |
| Secret | Vault hoặc env var | ✅ Vault (+ `.env` khi chạy cục bộ) | Không |

> **Ghi chú về thay thế:** Standard.md §132 cho phép thay thế miễn giữ nguyên kết quả học tập. Dùng Loki thay cho EFK vì cùng đạt mục tiêu "log tập trung, truy vấn được, tương quan với trace" nhưng nhẹ hơn khoảng 2 GB RAM — đáng kể trên máy phát triển. Cách nạp log và truy vấn giống nhau về bản chất; muốn dùng EFK thì chỉ đổi thành phần thu thập, không ảnh hưởng service nào.
