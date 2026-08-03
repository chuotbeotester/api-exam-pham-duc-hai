# 09 — Triển khai (Advanced)

> Artifact chain: [Tech stack](06-tech-stack.md) → [Test & Ops](08-kiem-thu-va-van-hanh.md) → **[Triển khai]**

Đáp ứng phần **Advanced** của practical-test checklist (Standard.md §84–89): tích hợp Kong + Keycloak, triển khai Kubernetes, message broker, observability.

---

## 1. Ba môi trường

| Môi trường | Nền tảng | Mục đích | Dữ liệu |
|---|---|---|---|
| **Local** | Docker Compose | Phát triển hằng ngày | Dữ liệu mẫu, 4 mock đối tác |
| **Staging** | Kind (Kubernetes trong Docker) | E2E, kiểm chứng trước khi lên production | Dữ liệu mẫu, mock đối tác |
| **Production** *(mô phỏng)* | K3s / cụm managed | — | Sẽ nối đối tác thật; **không nằm trong phạm vi bài lab** |

---

## 2. Docker Compose (local)

### 2.1. Trích lược cấu hình

```yaml
# deploy/docker-compose.yml — trích lược
name: evcharge

x-service-defaults: &service-defaults
  restart: unless-stopped
  networks: [evcharge-net]
  environment: &common-env
    NODE_ENV: development
    OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318
    LOG_LEVEL: info
  depends_on:
    postgres: { condition: service_healthy }
    rabbitmq: { condition: service_healthy }
    redis:    { condition: service_healthy }

services:
  # ---------------------------------------------------------- Hạ tầng
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: evcharge
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./postgres/init-schemas.sql:/docker-entrypoint-initdb.d/10-schemas.sql:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      retries: 10
    networks: [evcharge-net]

  rabbitmq:
    image: rabbitmq:3.13-management-alpine
    environment:
      RABBITMQ_DEFAULT_USER: evcharge
      RABBITMQ_DEFAULT_PASS: ${RABBITMQ_PASSWORD}
    volumes:
      - ./rabbitmq/definitions.json:/etc/rabbitmq/definitions.json:ro
      - ./rabbitmq/rabbitmq.conf:/etc/rabbitmq/rabbitmq.conf:ro
    healthcheck:
      test: ["CMD", "rabbitmq-diagnostics", "-q", "check_running"]
      interval: 10s
      retries: 10
    ports: ["15672:15672"]
    networks: [evcharge-net]

  # ---------------------------------------------------------- Biên
  keycloak:
    image: quay.io/keycloak/keycloak:25.0
    command: start-dev --import-realm
    environment:
      KC_BOOTSTRAP_ADMIN_USERNAME: admin
      KC_BOOTSTRAP_ADMIN_PASSWORD: ${KEYCLOAK_ADMIN_PASSWORD}
      KC_HEALTH_ENABLED: "true"
    volumes:
      - ./keycloak/realm-evcharge.json:/opt/keycloak/data/import/realm.json:ro
    healthcheck:
      test: ["CMD-SHELL", "exec 3<>/dev/tcp/127.0.0.1/9000 && echo -e 'GET /health/ready HTTP/1.1\\r\\nHost: localhost\\r\\nConnection: close\\r\\n\\r\\n' >&3 && cat <&3 | grep -q '\"status\": \"UP\"'"]
      interval: 10s
      retries: 30
    ports: ["8080:8080"]
    networks: [evcharge-net]

  kong:
    image: kong:3.6-alpine
    environment:
      KONG_DATABASE: "off"                       # DB-less: cấu hình nằm trong git
      KONG_DECLARATIVE_CONFIG: /kong/kong.yaml
      KONG_PROXY_LISTEN: 0.0.0.0:8000
      KONG_ADMIN_LISTEN: 0.0.0.0:8001
      KONG_PLUGINS: bundled
      KONG_LOG_LEVEL: notice
    volumes:
      - ./kong/kong.yaml:/kong/kong.yaml:ro
    depends_on:
      keycloak: { condition: service_healthy }
    healthcheck:
      test: ["CMD", "kong", "health"]
      interval: 10s
      retries: 10
    ports: ["8000:8000", "8001:8001"]
    networks: [evcharge-net]

  # ---------------------------------------------------------- Domain service
  booking-service:
    <<: *service-defaults
    build: { context: .., dockerfile: services/booking-service/Dockerfile }
    environment:
      <<: *common-env
      SERVICE_NAME: booking-service
      DATABASE_URL: postgres://postgres:${POSTGRES_PASSWORD}@postgres:5432/evcharge?schema=booking
      GRID_ADAPTER_URL: http://grid-adapter:3011
    healthcheck:
      test: ["CMD", "node", "-e", "fetch('http://localhost:3002/health/live').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"]
      interval: 10s
      retries: 5

  # ---------------------------------------------------------- Adapter
  payment-adapter:
    <<: *service-defaults
    build: { context: .., dockerfile: adapters/payment-adapter/Dockerfile }
    environment:
      <<: *common-env
      SERVICE_NAME: payment-adapter
      PARTNER_BASE_URL: http://mock-psp:4010
      PARTNER_CLIENT_ID: evcharge-cpo
      PARTNER_CLIENT_SECRET: ${PSP_CLIENT_SECRET}      # từ .env, không có trong git
      PARTNER_WEBHOOK_SECRET: ${PSP_WEBHOOK_SECRET}
      HTTP_TIMEOUT_MS: 5000
      HTTP_MAX_RETRIES_CAPTURE: 5
      HTTP_MAX_RETRIES_AUTHORIZE: 0                    # cố ý: xem 02 §6
      CIRCUIT_ERROR_THRESHOLD: 0.5
      CIRCUIT_VOLUME_THRESHOLD: 20
      CIRCUIT_RESET_TIMEOUT_MS: 30000

  # ---------------------------------------------------------- Mock đối tác
  mock-psp:
    build: { context: .., dockerfile: mocks/mock-psp/Dockerfile }
    environment:
      WEBHOOK_TARGET: http://kong:8000/v1/webhooks/partners/psp
      WEBHOOK_SECRET: ${PSP_WEBHOOK_SECRET}
    ports: ["4010:4010"]
    networks: [evcharge-net]

  mock-einvoice:
    image: stoplight/prism:5
    command: mock -h 0.0.0.0 -p 4012 /specs/partner-einvoice.yaml
    volumes:
      - ../docs/openapi:/specs:ro     # mount thẳng contract — không có bản sao để lệch
    ports: ["4012:4012"]
    networks: [evcharge-net]

volumes:
  pgdata:

networks:
  evcharge-net:
    driver: bridge
```

### 2.2. Lệnh thường dùng

```bash
cp .env.example .env               # điền giá trị giả cho lab
docker compose up -d               # ~25 container
docker compose --profile core up -d  # 12 container, cho máy yếu
npm run seed                       # 3 trạm, 12 connector, 5 tài xế
npm run smoke                      # Newman smoke test
docker compose logs -f booking-service payment-adapter
docker compose down -v             # dọn sạch kể cả volume
```

---

## 3. Kubernetes

### 3.1. Bố trí namespace

```mermaid
graph TB
    subgraph ns1["ns: evcharge-edge"]
        K["Kong<br/><i>2 replica</i>"]
        KC["Keycloak<br/><i>2 replica</i>"]
    end
    subgraph ns2["ns: evcharge-core"]
        SVC["6 domain service<br/><i>2–3 replica</i>"]
        ADP["4 adapter<br/><i>2 replica</i>"]
    end
    subgraph ns3["ns: evcharge-data"]
        PG[("PostgreSQL<br/><i>StatefulSet</i>")]
        MQ["RabbitMQ<br/><i>StatefulSet</i>"]
        RD[("Redis")]
    end
    subgraph ns4["ns: evcharge-mocks"]
        MK["4 partner mock"]
    end
    subgraph ns5["ns: observability"]
        OBS["Prometheus · Grafana<br/>Jaeger · Loki · OTel"]
    end

    K --> SVC
    SVC --> ADP
    ADP --> MK
    SVC --- PG
    SVC --- MQ
    ADP --- RD

    style K fill:#1a5f8a,color:#fff
    style KC fill:#6a2a8a,color:#fff
```

Tách namespace để áp NetworkPolicy và ResourceQuota riêng cho từng nhóm.

### 3.2. Manifest mẫu

```yaml
# deploy/k8s/core/booking-service.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: booking-service
  namespace: evcharge-core
spec:
  replicas: 3
  selector:
    matchLabels: { app: booking-service }
  template:
    metadata:
      labels: { app: booking-service }
      annotations:
        # Vault Agent tiêm secret vào file, không đi qua biến môi trường
        vault.hashicorp.com/agent-inject: "true"
        vault.hashicorp.com/role: booking-service
        vault.hashicorp.com/agent-inject-secret-db: secret/evcharge/infra/postgres
    spec:
      serviceAccountName: booking-service
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        fsGroup: 10001
      containers:
        - name: app
          image: ghcr.io/evcharge/booking-service:1.0.0
          ports: [{ containerPort: 3002 }]
          env:
            - name: OTEL_EXPORTER_OTLP_ENDPOINT
              value: http://otel-collector.observability:4318
            - name: OTEL_SERVICE_NAME
              value: booking-service
          resources:
            requests: { cpu: 100m, memory: 256Mi }
            limits:   { cpu: 500m, memory: 512Mi }
          livenessProbe:
            httpGet: { path: /health/live, port: 3002 }
            initialDelaySeconds: 15
            periodSeconds: 20
          readinessProbe:
            httpGet: { path: /health/ready, port: 3002 }
            initialDelaySeconds: 5
            periodSeconds: 10
          startupProbe:
            httpGet: { path: /health/live, port: 3002 }
            failureThreshold: 30
            periodSeconds: 5
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: { drop: ["ALL"] }
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: booking-service
  namespace: evcharge-core
spec:
  minAvailable: 2
  selector:
    matchLabels: { app: booking-service }
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: booking-service
  namespace: evcharge-core
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: booking-service
  minReplicas: 3
  maxReplicas: 10
  metrics:
    - type: Resource
      resource: { name: cpu, target: { type: Utilization, averageUtilization: 70 } }
```

### 3.3. NetworkPolicy — ràng buộc bắt buộc

Đây **không phải** tùy chọn tăng cường. Mô hình phân quyền ở [05 §6.2](05-bao-mat.md#62-kong-chèn-header-danh-tính-vào-trong) dựa trên việc service tin vào header `X-Driver-Id` do Kong chèn. Nếu ai đó gọi thẳng vào service và tự đặt header đó, toàn bộ phân quyền sụp đổ.

```yaml
# deploy/k8s/core/networkpolicy.yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: domain-services-ingress
  namespace: evcharge-core
spec:
  podSelector:
    matchLabels: { tier: domain }
  policyTypes: [Ingress]
  ingress:
    # CHỈ Kong được gọi vào domain service.
    - from:
        - namespaceSelector:
            matchLabels: { name: evcharge-edge }
          podSelector:
            matchLabels: { app: kong }
      ports: [{ port: 3000, endPort: 3010, protocol: TCP }]
    # Prometheus được scrape metric.
    - from:
        - namespaceSelector:
            matchLabels: { name: observability }
      ports: [{ port: 9464, protocol: TCP }]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: adapters-egress
  namespace: evcharge-core
spec:
  podSelector:
    matchLabels: { tier: adapter }
  policyTypes: [Egress]
  egress:
    # Adapter chỉ được gọi ra mock đối tác, hạ tầng dữ liệu và DNS.
    - to: [{ namespaceSelector: { matchLabels: { name: evcharge-mocks } } }]
    - to: [{ namespaceSelector: { matchLabels: { name: evcharge-data } } }]
    - to: [{ namespaceSelector: { matchLabels: { name: kube-system } } }]
      ports: [{ port: 53, protocol: UDP }]
```

### 3.4. Cấu trúc Helm chart

```
deploy/k8s/helm/evcharge/
├── Chart.yaml
├── values.yaml                 # mặc định
├── values-staging.yaml         # replica ít, mock bật
├── values-production.yaml      # replica nhiều, mock tắt, đối tác thật
└── templates/
    ├── _helpers.tpl
    ├── deployment.yaml         # sinh cho mọi service từ .Values.services
    ├── service.yaml
    ├── hpa.yaml
    ├── pdb.yaml
    ├── networkpolicy.yaml
    └── servicemonitor.yaml
```

```yaml
# values.yaml — trích lược
global:
  imageRegistry: ghcr.io/evcharge
  imageTag: "1.0.0"
  otelEndpoint: http://otel-collector.observability:4318

services:
  booking-service:
    port: 3002
    replicas: 3
    tier: domain
    resources: { requests: { cpu: 100m, memory: 256Mi } }
  payment-adapter:
    port: 3012
    replicas: 2
    tier: adapter
    env:
      HTTP_MAX_RETRIES_AUTHORIZE: "0"     # cố ý — xem 02 §6
      CIRCUIT_ERROR_THRESHOLD: "0.5"

mocks:
  enabled: true      # đặt false ở production
```

```bash
kind create cluster --name evcharge --config deploy/k8s/kind-config.yaml
helm upgrade --install evcharge deploy/k8s/helm/evcharge \
  -f deploy/k8s/helm/evcharge/values-staging.yaml \
  --namespace evcharge-core --create-namespace
kubectl port-forward -n evcharge-edge svc/kong 8000:8000
```

---

## 4. Cấu hình message broker

```json
// deploy/rabbitmq/definitions.json — trích lược
{
  "exchanges": [
    { "name": "evcharge.events", "type": "topic", "durable": true },
    { "name": "evcharge.retry",  "type": "topic", "durable": true },
    { "name": "evcharge.dlx",    "type": "topic", "durable": true }
  ],
  "queues": [
    {
      "name": "q.billing.session",
      "durable": true,
      "arguments": {
        "x-dead-letter-exchange": "evcharge.retry",
        "x-dead-letter-routing-key": "retry.5s",
        "x-delivery-limit": 3,
        "x-queue-type": "quorum"
      }
    },
    {
      "name": "q.retry.5s",
      "durable": true,
      "arguments": {
        "x-message-ttl": 5000,
        "x-dead-letter-exchange": "evcharge.events"
      }
    },
    {
      "name": "q.billing.capture.dlq",
      "durable": true,
      "arguments": { "x-queue-type": "quorum" }
    }
  ],
  "bindings": [
    { "source": "evcharge.events", "destination": "q.billing.session",
      "routing_key": "session.completed" },
    { "source": "evcharge.events", "destination": "q.maintenance.fault",
      "routing_key": "station.fault.detected" },
    { "source": "evcharge.events", "destination": "q.booking.fault",
      "routing_key": "station.fault.detected" }
  ]
}
```

**Hai binding cuối cùng là fan-out:** một sự kiện `station.fault.detected` đi vào **hai** queue — một cho nhánh điều phối bảo trì, một cho nhánh bồi hoàn booking ([01 §BW-02](01-tong-quan-nghiep-vu.md#bw-02--sự-cố-trụ-sạc--điều-phối-bảo-trì-event-driven)). Hai nhánh xử lý độc lập, nhánh này hỏng không kéo nhánh kia.

**Dùng `quorum` queue** thay vì `classic`: dữ liệu được nhân bản, chịu được mất một node mà không mất message. Đổi lại chậm hơn một chút — chấp nhận được vì đây là sự kiện nghiệp vụ, không phải telemetry.

---

## 5. Observability trên Kubernetes

```yaml
# deploy/observability/otel-collector-config.yaml — trích lược
receivers:
  otlp:
    protocols:
      grpc: { endpoint: 0.0.0.0:4317 }
      http: { endpoint: 0.0.0.0:4318 }

processors:
  batch: { timeout: 5s, send_batch_size: 1024 }
  memory_limiter: { check_interval: 1s, limit_percentage: 80 }
  resource:
    attributes:
      - { key: deployment.environment, value: staging, action: upsert }
  # Lấy mẫu theo đuôi: giữ TOÀN BỘ trace có lỗi hoặc chậm, chỉ lấy mẫu 10% trace bình thường.
  tail_sampling:
    decision_wait: 10s
    policies:
      - name: errors
        type: status_code
        status_code: { status_codes: [ERROR] }
      - name: slow
        type: latency
        latency: { threshold_ms: 1000 }
      - name: sample-rest
        type: probabilistic
        probabilistic: { sampling_percentage: 10 }

exporters:
  prometheus: { endpoint: 0.0.0.0:8889 }
  otlp/jaeger: { endpoint: jaeger-collector:4317, tls: { insecure: true } }
  loki: { endpoint: http://loki:3100/loki/api/v1/push }

service:
  pipelines:
    traces:  { receivers: [otlp], processors: [memory_limiter, tail_sampling, resource, batch], exporters: [otlp/jaeger] }
    metrics: { receivers: [otlp], processors: [memory_limiter, resource, batch], exporters: [prometheus] }
    logs:    { receivers: [otlp], processors: [memory_limiter, resource, batch], exporters: [loki] }
```

**Vì sao lấy mẫu theo đuôi (tail sampling) chứ không theo đầu:** quyết định lấy mẫu ở đầu trace thì không biết trace đó có lỗi hay không. Tail sampling chờ trace kết thúc rồi mới quyết — giữ được **100 % trace có lỗi và trace chậm**, đúng những cái cần khi điều tra sự cố, trong khi vẫn giảm 90 % lưu lượng trace bình thường.

---

## 6. Chiến lược phát hành

| Loại thay đổi | Cách phát hành | Rollback |
|---|---|---|
| Sửa code, tương thích ngược | Rolling update, `maxUnavailable: 0` | `helm rollback` |
| Thay đổi API breaking | Chạy song song `/v1` + `/v2` trên Kong, tắt dần | Trỏ route về `v1` |
| Migration cơ sở dữ liệu | **Expand → migrate → contract** ba giai đoạn | Giai đoạn expand luôn tương thích ngược |
| Đổi cấu hình Kong | Áp `kong.yaml` mới, reload không gián đoạn | `git revert` + reload |
| Đổi realm Keycloak | Import realm mới, giữ client cũ | Import bản trước |

### 6.1. Migration theo ba giai đoạn

Ví dụ đổi tên cột `booking.amount` thành `booking.estimated_amount`:

| Giai đoạn | Việc làm | Code đang chạy |
|---|---|---|
| **Expand** | Thêm cột mới, ghi vào **cả hai** cột | Cả bản cũ và bản mới đều chạy được |
| **Migrate** | Chép dữ liệu cũ sang cột mới; triển khai code chỉ đọc cột mới | Chỉ bản mới |
| **Contract** | Xóa cột cũ, bỏ phần ghi kép | Chỉ bản mới |

Mỗi giai đoạn là một lần phát hành riêng biệt. Không bao giờ có thời điểm nào mà cột đang được dùng lại bị xóa — đó là điều kiện để rollback an toàn ở mọi bước.

---

## 7. Đối chiếu checklist Advanced (Standard.md §84–89)

| Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|
| Tích hợp domain service với API Gateway (**Kong**) | ✅ | §2.1 cấu hình Kong DB-less; [05 §6](05-bao-mat.md#6-chính-sách-tại-gateway) chính sách plugin |
| Tích hợp Identity Provider (**Keycloak**) | ✅ | §2.1 realm import; [05 §2–3](05-bao-mat.md#2-luồng-oauth2-được-dùng) luồng và cấu hình |
| Triển khai lên cụm **Kubernetes** | ✅ | §3 — namespace, manifest, HPA, PDB, NetworkPolicy, Helm |
| Dùng **message broker** | ✅ | §4 — RabbitMQ topic + DLX + quorum queue + fan-out |
| **Observability** (EFK và/hoặc Prometheus + Grafana) | ✅ | §5 — OTel Collector → Prometheus + Grafana + Jaeger + Loki; [08 §5](08-kiem-thu-va-van-hanh.md#5-observability) metric và dashboard |
