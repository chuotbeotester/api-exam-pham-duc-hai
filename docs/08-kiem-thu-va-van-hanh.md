# 08 — Kiểm thử & vận hành

> Artifact chain: [Nghiệp vụ](01-tong-quan-nghiep-vu.md) → [Mô hình tích hợp](02-mo-hinh-tich-hop.md) → [Thiết kế API](03-thiet-ke-api.md) → [Contract](04-api-contract.md) → [Bảo mật](05-bao-mat.md) → [Tech stack](06-tech-stack.md) → **[Test & Ops]**

Đáp ứng module **M7 — Testing & Observability** (Standard.md §44) và mục 5 của Integration Design Pack.

---

## 1. Chiến lược kiểm thử

```mermaid
graph TB
    E["<b>E2E / Kịch bản tích hợp</b><br/>12 kịch bản S1–S12 · Newman + mock<br/><i>chậm, ít, giá trị cao</i>"]
    I["<b>Integration test</b><br/>Jest + Testcontainers<br/>service ↔ Postgres/Redis/RabbitMQ thật"]
    C["<b>Contract test</b><br/>Pact — consumer & provider<br/><i>chặn drift spec ↔ code</i>"]
    U["<b>Unit test</b><br/>logic nghiệp vụ, ánh xạ dữ liệu, tính tiền<br/><i>nhanh, nhiều</i>"]

    U --> C --> I --> E

    style E fill:#8a5a1a,color:#fff
    style U fill:#1a7f5a,color:#fff
```

| Tầng | Số lượng mục tiêu | Thời gian chạy | Kiểm gì |
|---|---|---|---|
| Unit | ~400 | < 30 giây | Tính tiền theo BR-03/04/05, ánh xạ dữ liệu đối tác, chuyển trạng thái, tính backoff |
| Contract | ~30 tương tác | < 1 phút | Adapter gọi đối tác đúng contract; API ta trả đúng contract |
| Integration | ~60 | < 5 phút | Truy vấn thật, publish/consume thật, DLQ thật, idempotency qua Redis thật |
| E2E | 12 kịch bản | < 8 phút | BW-01, BW-02, saga bồi hoàn, resilience |

**Chỗ tập trung công sức:** logic tiền bạc và saga bồi hoàn. Đó là nơi lỗi gây thiệt hại thật.

---

## 2. Kiểm thử API với Postman / Newman

### 2.1. Tổ chức collection

```
tests/postman/
├── EVCharge-Hub.postman_collection.json
│   ├── 00 · Auth              # lấy token cho 3 loại client
│   ├── 01 · Smoke             # health check mọi service
│   ├── 02 · Stations          # tra cứu, phân trang, lọc
│   ├── 03 · Booking Happy     # S1 — BW-01 trọn vẹn
│   ├── 04 · Booking Errors    # S2, S3, S4 — E1, E3, E4
│   ├── 05 · Idempotency       # S12 — gửi lại cùng key
│   ├── 06 · Concurrency       # ETag / If-Match / 412
│   ├── 07 · Security          # 401, 403, thiếu scope, webhook chữ ký sai
│   ├── 08 · Resilience        # S8 — circuit breaker
│   ├── 09 · Webhooks          # S9, S10 — trùng lặp, mất webhook
│   └── 10 · Maintenance       # S7 — BW-02 + bồi hoàn
├── envs/local.postman_environment.json
└── envs/ci.postman_environment.json
```

### 2.2. Chạy

```bash
# Toàn bộ
newman run tests/postman/EVCharge-Hub.postman_collection.json \
  -e tests/postman/envs/local.postman_environment.json \
  --reporters cli,junit,htmlextra \
  --reporter-junit-export reports/newman-junit.xml

# Chỉ smoke test (dùng sau khi deploy)
newman run ... --folder "01 · Smoke"

# Dừng ngay khi có lỗi (dùng trong CI)
newman run ... --bail
```

### 2.3. Ví dụ test script

Kiểm chứng idempotency — kịch bản **S12**:

```javascript
// 05 · Idempotency › Tạo booking lần 1
pm.test('Trả 202 Accepted', () => pm.response.to.have.status(202));
pm.test('Có header Location', () => pm.response.to.have.header('Location'));
pm.test('Không phải bản phát lại', () =>
  pm.expect(pm.response.headers.get('Idempotent-Replay')).to.be.oneOf([null, undefined]));

const body = pm.response.json();
pm.collectionVariables.set('bookingId', body.data.bookingId);
// Giữ nguyên key để request tiếp theo dùng lại — đây là điểm mấu chốt của bài test.
pm.collectionVariables.set('idemKey', pm.request.headers.get('Idempotency-Key'));
```

```javascript
// 05 · Idempotency › Tạo booking lần 2 (cùng key, cùng body)
pm.test('Vẫn trả 202', () => pm.response.to.have.status(202));
pm.test('Được đánh dấu là bản phát lại', () =>
  pm.expect(pm.response.headers.get('Idempotent-Replay')).to.eql('true'));
pm.test('Trả về ĐÚNG booking cũ, không tạo booking mới', () =>
  pm.expect(pm.response.json().data.bookingId)
    .to.eql(pm.collectionVariables.get('bookingId')));
```

```javascript
// 05 · Idempotency › Cùng key nhưng khác body
pm.test('Bị từ chối với 422', () => pm.response.to.have.status(422));
pm.test('Đúng mã lỗi', () =>
  pm.expect(pm.response.json().error.code).to.eql('EVC-CMN-422-IDEMPOTENCY_KEY_REUSED'));
```

Kiểm chứng saga bồi hoàn — kịch bản **S3**, phần quan trọng nhất:

```javascript
// 04 · Booking Errors › Đặt lại đúng slot vừa bị PSP từ chối
// Nếu công suất KHÔNG được trả về lưới, request này sẽ hỏng với 409 CAPACITY_UNAVAILABLE.
// Test này chính là bằng chứng bước bồi hoàn đã chạy đúng.
pm.test('Đặt lại được slot đó ⇒ công suất đã được hoàn trả', () =>
  pm.response.to.have.status(202));
pm.test('Không phải lỗi công suất', () => {
  if (pm.response.code === 409) {
    pm.expect(pm.response.json().error.code)
      .to.not.eql('EVC-GRID-409-CAPACITY_UNAVAILABLE');
  }
});
```

### 2.4. Tiêu chí thông qua

| Nhóm | Tiêu chí |
|---|---|
| Smoke | 100 % pass, `/health` trả `ok` hoặc `degraded` |
| Chức năng | 100 % pass |
| Bảo mật | Mọi request không token trả `401`; sai scope trả `403`; webhook sai chữ ký trả `401` |
| Hiệu năng | p95 endpoint đọc < 200 ms; `POST /bookings` < 1 s (chỉ tính tới lúc trả `202`) |

---

## 3. Contract testing

Mục tiêu: **chặn drift giữa spec và code** — yêu cầu của pillar 3.4 (*"avoid implementation drift"*).

### 3.1. Ba lớp kiểm soát

| Lớp | Công cụ | Chặn được gì |
|---|---|---|
| Lint spec | Spectral + validator Python | Spec sai chuẩn hoặc vi phạm quy ước dự án |
| Spec ↔ code | Pact | Code trả về khác spec |
| Spec ↔ spec | `oasdiff` | Breaking change lọt vào mà không tăng major version |
| Spec ↔ tài liệu | `tools/embed-openapi.py --check` | Bản nhúng trong `04` lệch với file `.yaml` |

### 3.2. Pact — cặp consumer/provider

| Consumer | Provider | Kiểm gì |
|---|---|---|
| `payment-adapter` | `mock-psp` | Adapter gửi `exponent: 0` cho VND; luôn có `Idempotency-Key` |
| `grid-adapter` | `mock-evnapi` | Thời gian gửi đi là UTC; `requestedKw` là chuỗi 2 chữ số thập phân |
| `invoice-adapter` | `mock-einvoice` | Bỏ hẳn `taxCode` với khách cá nhân, không gửi chuỗi rỗng |
| `maintenance-adapter` | `mock-maintenance` | Ánh xạ `severity` → `priority`; làm phẳng `geo` thành `lat`/`lng` |
| `driver-app` (giả lập) | `booking-service` | API ta trả đúng hình dạng `{data, meta}` và mô hình lỗi |

### 3.3. Kiểm tra tương thích ngược

```bash
# Trong CI, so với bản trên main
oasdiff breaking \
  --base <(git show origin/main:docs/openapi/openapi.yaml) \
  --revision docs/openapi/openapi.yaml \
  --fail-on ERR
```

Phát hiện breaking change mà `info.version` chưa tăng major → **fail build**, kèm hướng dẫn: hoặc làm cho thay đổi thành additive, hoặc mở `/v2` theo quy trình ở [03 §5.3](03-thiet-ke-api.md#53-vòng-đời-và-khai-tử).

---

## 4. Health check

### 4.1. Ba loại probe

| Endpoint | Dùng cho | Kiểm gì | Hỏng thì sao |
|---|---|---|---|
| `/health/live` | Kubernetes **liveness** | Tiến trình còn sống, event loop không kẹt | Container bị khởi động lại |
| `/health/ready` | Kubernetes **readiness** | Kết nối được Postgres, Redis, RabbitMQ | Bị rút khỏi load balancer |
| `/health` | Dashboard vận hành | Đầy đủ, kèm trạng thái từng đối tác | Chỉ để quan sát |

### 4.2. Nguyên tắc: phụ thuộc đối tác **không** đưa vào readiness

```jsonc
// GET /health — service vẫn phục vụ được dù đối tác hóa đơn đang hỏng
{
  "status": "degraded",
  "version": "1.0.0",
  "checks": [
    { "name": "postgres",         "status": "up",           "latencyMs": 3 },
    { "name": "rabbitmq",         "status": "up",           "latencyMs": 5 },
    { "name": "redis",            "status": "up",           "latencyMs": 1 },
    { "name": "partner.psp",      "status": "up",           "latencyMs": 45 },
    { "name": "partner.grid",     "status": "up",           "latencyMs": 120 },
    { "name": "partner.einvoice", "status": "circuit_open", "latencyMs": null }
  ]
}
```

| Trạng thái tổng | Điều kiện | HTTP |
|---|---|---|
| `ok` | Mọi thứ `up` | `200` |
| `degraded` | Phụ thuộc **không thiết yếu** hỏng (đối tác hóa đơn, bảo trì) | `200` |
| `down` | Phụ thuộc **thiết yếu** hỏng (Postgres, RabbitMQ) | `503` |

**Vì sao đối tác không nằm trong readiness:** nếu đưa vào, đối tác hóa đơn sập sẽ khiến Kubernetes rút toàn bộ pod `billing-service` khỏi load balancer — người dùng không đặt lịch được nữa, chỉ vì một chức năng phụ hỏng. Đó là biến sự cố nhỏ của đối tác thành sự cố toàn hệ thống. Hóa đơn cứ chờ trong queue, còn dịch vụ vẫn chạy.

---

## 5. Observability

### 5.1. Ba trụ cột được nối với nhau

```mermaid
graph LR
    subgraph app["Service & adapter"]
        SDK["OpenTelemetry SDK"]
        LOG["Pino JSON logger<br/><i>có redaction</i>"]
    end

    SDK -->|trace + metric| OTEL["OTel Collector"]
    LOG -->|log có traceId| PROM2["Promtail"]

    OTEL --> PROM["Prometheus"]
    OTEL --> JAEGER["Jaeger"]
    PROM2 --> LOKI["Loki"]

    PROM --> GRAF["Grafana"]
    JAEGER --> GRAF
    LOKI --> GRAF

    GRAF -.->|"click traceId trong log<br/>→ mở thẳng trace"| JAEGER

    style GRAF fill:#8a5a1a,color:#fff
```

**Điểm mấu chốt:** mọi log đều mang `traceId`, mọi trace đều có `traceId`. Từ một dòng log lỗi trong Grafana bấm thẳng sang trace tương ứng trong Jaeger. Không có sự nối này thì ba công cụ chỉ là ba đống dữ liệu rời rạc.

### 5.2. Trace phải xuyên qua broker

Đây là chỗ hay bị bỏ sót nhất. `traceparent` được nhét vào envelope message ([02 §8.3](02-mo-hinh-tich-hop.md#83-chuẩn-message-envelope)) và consumer khôi phục lại context:

```typescript
// packages/common-messaging/src/consumer.ts
import { propagation, context, trace } from '@opentelemetry/api';

export async function handleMessage(envelope: EventEnvelope, handler: Handler) {
  // Khôi phục context từ traceparent trong message. Thiếu bước này thì trace
  // ĐỨT tại broker — nhánh async trở thành trace mồ côi, không lần ngược được.
  const parentCtx = propagation.extract(context.active(), {
    traceparent: envelope.traceparent,
  });

  const span = trace.getTracer('messaging').startSpan(
    `consume ${envelope.eventType}`,
    { attributes: { 'messaging.system': 'rabbitmq', 'evc.event_id': envelope.eventId } },
    parentCtx,
  );

  return context.with(trace.setSpan(parentCtx, span), async () => {
    try {
      await handler(envelope);
    } finally {
      span.end();
    }
  });
}
```

Nhờ vậy một trace duy nhất trải dài: `POST /bookings` → saga → gọi EVNAPI → gọi PSP → *(qua RabbitMQ)* → capture → *(qua RabbitMQ)* → phát hành hóa đơn.

### 5.3. Metric quan trọng

**Metric nghiệp vụ** — thứ người vận hành thật sự quan tâm:

| Metric | Kiểu | Nhãn | Vì sao theo dõi |
|---|---|---|---|
| `evc_bookings_total` | counter | `status` | Tỉ lệ `REJECTED`/`FAILED` tăng = có vấn đề |
| `evc_saga_duration_seconds` | histogram | `outcome` | Saga chậm dần = đối tác đang xuống sức |
| `evc_saga_compensation_total` | counter | `reason` | **Tăng đột biến = dấu hiệu sự cố nghiêm trọng** |
| `evc_payment_amount_vnd_total` | counter | `operation` | Đối chiếu với báo cáo PSP |
| `evc_grid_capacity_rejections_total` | counter | `loadPointCode` | Điểm đấu nối nào thường xuyên thiếu công suất |
| `evc_invoice_pending_age_seconds` | gauge | — | Vi phạm BR-09 (hóa đơn quá 24h) |
| `evc_workorder_sla_breach_total` | counter | `severity` | Chất lượng nhà thầu bảo trì |

**Metric tích hợp** — sức khỏe từng đối tác:

| Metric | Kiểu | Nhãn |
|---|---|---|
| `evc_partner_request_duration_seconds` | histogram | `partner`, `operation`, `status` |
| `evc_partner_retries_total` | counter | `partner`, `operation` |
| `evc_circuit_breaker_state` | gauge | `partner` (0=đóng, 1=nửa mở, 2=mở) |
| `evc_webhook_received_total` | counter | `partner`, `eventType`, `duplicate` |
| `evc_idempotent_replay_total` | counter | `endpoint` |
| `evc_dlq_messages` | gauge | `queue` |

### 5.4. Dashboard Grafana

| Dashboard | Nội dung | Ai xem |
|---|---|---|
| **Tổng quan nghiệp vụ** | Booking/giờ theo trạng thái · doanh thu · tỉ lệ hoàn tất phiên sạc · hóa đơn tồn | Quản lý |
| **Sức khỏe tích hợp** | Tỉ lệ thành công & p95 theo từng đối tác · trạng thái circuit breaker · số retry | Vận hành |
| **Saga & bồi hoàn** | Thời lượng saga · số lần bồi hoàn theo lý do · saga đang kẹt | Kỹ thuật |
| **Hàng đợi & DLQ** | Độ sâu queue · tuổi message · **số message trong DLQ** | Vận hành |
| **Cổng API** | RPS · p50/p95/p99 · tỉ lệ 4xx/5xx · số lần chạm hạn mức | Kỹ thuật |

### 5.5. Cảnh báo

| Cảnh báo | Điều kiện | Mức | Xử lý |
|---|---|---|---|
| DLQ có message | `evc_dlq_messages > 0` trong 1 phút | 🔴 P1 | Runbook §6.3 |
| Circuit breaker mở | `evc_circuit_breaker_state == 2` trong 2 phút | 🔴 P1 | Runbook §6.1 |
| Bồi hoàn tăng vọt | tăng > 10 lần/5 phút | 🔴 P1 | Runbook §6.2 |
| Saga kẹt | booking ở `PENDING` > 5 phút | 🟠 P2 | Kiểm tra saga step |
| Hóa đơn quá hạn | `evc_invoice_pending_age_seconds > 86400` | 🟠 P2 | Runbook §6.4 |
| Đối tác chậm | p95 > 2× ngưỡng trong 10 phút | 🟡 P3 | Liên hệ đối tác |
| Vi phạm SLA bảo trì | `evc_workorder_sla_breach_total` tăng | 🟡 P3 | Nhắc nhà thầu |
| Chữ ký webhook sai | > 5 lần/phút | 🟠 P2 | Nghi ngờ tấn công hoặc secret đã xoay lệch |

---

## 6. Runbook

### 6.1. Circuit breaker của đối tác đang mở

**Triệu chứng:** API trả `503` với `EVC-{PARTNER}-503-UPSTREAM_UNAVAILABLE`; metric `evc_circuit_breaker_state == 2`.

1. Xác định đối tác nào: `evc_circuit_breaker_state{partner=~".*"} == 2` trên Grafana.
2. Xem lỗi thật: `evc_partner_request_duration_seconds` phân theo `status` — là `5xx`, timeout, hay `4xx`?
3. Kiểm tra trực tiếp: `curl -sS -o /dev/null -w '%{http_code} %{time_total}\n' <partner-health-url>`
4. **Nếu đối tác thật sự hỏng:** không tự ý ép đóng breaker. Breaker đang bảo vệ hệ thống khỏi request vô ích.
   - EVNAPI hỏng → booking mới bị từ chối. Thông báo cho người dùng. Booking đã xác nhận không bị ảnh hưởng.
   - PSP hỏng → capture dồn trong queue, sẽ chạy khi hồi phục. Không mất giao dịch.
   - Hóa đơn hỏng → không ảnh hưởng gì tới người dùng.
5. **Nếu lỗi ở phía ta** (sai credential, chứng chỉ hết hạn): sửa cấu hình rồi khởi động lại adapter để đặt lại breaker.
6. Sau khi hồi phục: chạy job đối soát để dọn giao dịch mập mờ.

### 6.2. Số lần bồi hoàn tăng vọt

**Triệu chứng:** `evc_saga_compensation_total` tăng > 10 lần/5 phút.

1. Xem lý do: phân nhóm theo nhãn `reason`.
2. `reason=PAYMENT_DECLINED` tăng → nghi PSP đổi quy tắc chống gian lận. Liên hệ đối tác.
3. `reason=STATION_FAULT` tăng → kiểm tra có phải mất điện diện rộng: `evc_station_fault_total` theo `stationId`.
4. `reason=GRID_CONSTRAINT` tăng → lưới đang tiết giảm. Kiểm tra thông báo từ EVN.
5. **Kiểm tra bồi hoàn có chạy trọn không:** `q.booking.compensation.dlq` phải rỗng. Nếu không rỗng, có tiền đang bị treo của khách — **ưu tiên cao nhất**.

### 6.3. DLQ có message

**Triệu chứng:** `evc_dlq_messages{queue="..."} > 0`.

1. Mở back-office → Hàng đợi → chọn DLQ tương ứng.
2. Xem `x-death` headers và exception cuối để biết lý do.
3. Phân loại:

| Loại | Ví dụ | Xử lý |
|---|---|---|
| Lỗi tạm thời | Đối tác 503, timeout | Sửa nguyên nhân → **replay** |
| Lỗi dữ liệu | Sai mã số thuế, thiếu trường | Sửa dữ liệu nguồn → replay, hoặc bỏ qua có ghi chú |
| Lỗi lập trình | Ngoại lệ không mong đợi | Tạo ticket, giữ message, **không** replay tới khi vá xong |
| Message độc | Vào DLQ lần 2 | Điều tra thủ công, cấm replay tự động |

4. Replay: chọn message → xem payload → *(sửa nếu cần)* → Replay. Thao tác được ghi audit (ai, khi nào, vì sao).
5. **Riêng `billing.capture.dlq`:** trước khi replay phải kiểm tra ở PSP xem giao dịch đã capture chưa (`GET /authorizations/{authId}`). Replay mù có thể thu tiền hai lần.

### 6.4. Hóa đơn tồn quá 24 giờ

1. Truy vấn hóa đơn `PENDING` quá 24h.
2. Kiểm tra `evc_circuit_breaker_state{partner="einvoice"}`.
3. Tra từng cái ở đối tác: `GET /invoices/{requestId}` — có thể webhook bị mất mà hóa đơn đã phát hành.
4. Đã phát hành nhưng ta chưa biết → đồng bộ thủ công qua back-office.
5. Bị từ chối → xem `rejectionReason`, sửa dữ liệu, phát hành lại.
6. Chưa nhận được → replay từ `invoice.issue.dlq`.

### 6.5. Nghi ngờ giao dịch trùng

**Triệu chứng:** khách báo bị trừ tiền hai lần, hoặc đối soát lệch.

1. Tra theo `merchantRefId` (chính là `bookingId`) ở PSP: `GET /settlements?settlementDate=...`.
2. So với bảng `payment` nội bộ.
3. Nếu PSP có 2 giao dịch mà ta chỉ có 1 → có retry không kèm `Idempotency-Key`. **Sự cố nghiêm trọng**, cần điều tra tận gốc.
4. Hoàn tiền giao dịch thừa: `POST /payments/{id}/refunds` với `reason: DUPLICATE_CHARGE`.
5. Ghi lại vào audit log kèm bằng chứng đối soát.

### 6.6. Trụ sạc kẹt ở `OUT_OF_SERVICE`

1. Kiểm tra work order tương ứng: `GET /work-orders?stationId=...`.
2. Nếu đối tác báo `COMPLETED` mà trụ chưa về `AVAILABLE` → webhook `workorder.completed` chưa được xử lý. Kiểm tra `q.station.workorder`.
3. Nếu trụ tự phục hồi (OCPP báo `Available`) mà work order vẫn mở → hủy work order: `POST /work-orders/{id}/cancellation` với `reason: FAULT_SELF_RESOLVED`.
4. Kiểm tra các booking đang treo trên trụ này đã được bồi hoàn đủ chưa.

---

## 7. CI/CD

```mermaid
graph LR
    A["Push / PR"] --> B["gitleaks<br/><i>quét secret</i>"]
    B --> C["Spectral lint<br/>+ validator"]
    C --> D["embed --check<br/><i>đồng bộ tài liệu</i>"]
    D --> E["oasdiff<br/><i>tương thích ngược</i>"]
    E --> F["Unit test"]
    F --> G["Pact<br/><i>contract test</i>"]
    G --> H["Build image"]
    H --> I["Integration test<br/><i>Testcontainers</i>"]
    I --> J["Deploy staging"]
    J --> K["Newman E2E<br/><i>S1–S12</i>"]
    K --> L["Deploy production"]

    style B fill:#8a2a2a,color:#fff
    style L fill:#1a7f5a,color:#fff
```

Bốn cổng chặn đầu tiên chạy trong **dưới 90 giây** — phản hồi nhanh cho người viết contract.

```yaml
# .github/workflows/ci.yml — trích lược
name: CI
on: [push, pull_request]

jobs:
  contract:
    name: Cổng contract
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }   # cần lịch sử để oasdiff so với main

      - name: Quét secret
        run: docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect -s /repo --no-banner

      - name: Lint OpenAPI (Spectral)
        run: npx --yes @stoplight/spectral-cli lint docs/openapi/*.yaml --ruleset docs/openapi/.spectral.yaml --fail-severity error

      - name: Validator độc lập (không cần Node)
        run: python3 docs/tools/validate-openapi.py docs/openapi/*.yaml

      - name: Bản nhúng trong tài liệu phải khớp contract
        working-directory: docs
        run: python3 tools/embed-openapi.py --check

      - name: Kiểm tra tương thích ngược
        run: |
          git show origin/main:docs/openapi/openapi.yaml > /tmp/base.yaml || exit 0
          npx --yes oasdiff breaking --base /tmp/base.yaml \
            --revision docs/openapi/openapi.yaml --fail-on ERR
```

---

## 8. Đối chiếu yêu cầu M7 và Design Pack

| Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|
| API test | ✅ | §2 — collection 11 thư mục + tiêu chí thông qua |
| Contract test | ✅ | §3 — Pact 5 cặp + oasdiff + kiểm đồng bộ tài liệu |
| Integration test | ✅ | §1 — Jest + Testcontainers; 12 kịch bản E2E ở [07 §6](07-mock-services.md#6-kịch-bản-kiểm-thử-end-to-end) |
| Tracing | ✅ | §5.1, §5.2 — kèm cách giữ trace liên tục qua broker |
| Health check | ✅ | §4 — 3 loại probe + lý do tách phụ thuộc đối tác |
| Runbook ngắn | ✅ | §6 — 6 tình huống thường gặp |
| Metric cho dashboard | ✅ | §5.3, §5.4 — metric nghiệp vụ và metric tích hợp |
