# 02 — Mô hình tích hợp & luồng xử lý

> Artifact chain: [Nghiệp vụ](01-tong-quan-nghiep-vu.md) → **[Mô hình tích hợp]** → [Thiết kế API](03-thiet-ke-api.md) → [Contract](04-api-contract.md) → [Bảo mật](05-bao-mat.md) → [Tech stack](06-tech-stack.md) → [Test & Ops](08-kiem-thu-va-van-hanh.md)

Đáp ứng pillar **3.2 System Integration** và checklist M4 (Standard.md §109–115).

---

## 1. Kiểu tích hợp được chọn

### 1.1. Quyết định: Hub-and-spoke ở biên + Event-driven ở lõi

| Ứng viên | Đánh giá | Kết luận |
|---|---|---|
| **Point-to-point** | Mỗi service tự gọi thẳng từng đối tác. 4 service × 4 đối tác = tối đa 16 kết nối, mỗi nơi tự làm auth/retry/logging → trùng lặp, khó thay đối tác. | ❌ Loại — coupling cao (trái mục tiêu SDLC "Reduced coupling"). |
| **ESB tập trung** | Một bus xử lý mọi routing + transform. Mạnh nhưng nặng, dễ thành single point of failure và "logic nghiệp vụ chui vào bus". | ❌ Loại — quá nặng cho quy mô 5 service. |
| **Hub-and-spoke (API Gateway) + adapter riêng từng đối tác** | Kong là điểm vào/ra duy nhất; mỗi đối tác có một **adapter service** đóng vai anti-corruption layer. | ✅ **Chọn** cho tương tác đồng bộ. |
| **Event-driven (broker)** | Tách rời producer/consumer, chịu tải đỉnh, hỗ trợ retry/DLQ tự nhiên. | ✅ **Chọn** cho tương tác nội bộ & các bước không chặn người dùng. |

**Kết luận:** mô hình **lai (hybrid)** — hub-and-spoke cho biên, event-driven cho lõi.

### 1.2. Anti-corruption adapter — vì sao mỗi đối tác một service riêng

Mỗi đối tác có một adapter (`grid-adapter`, `payment-adapter`, `invoice-adapter`, `maintenance-adapter`) chịu trách nhiệm:

1. **Data mapping** — dịch giữa mô hình domain nội bộ và schema riêng của đối tác (xem §5).
2. **Đóng gói resilience** — timeout/retry/circuit breaker nằm ở đây, domain service không cần biết.
3. **Cô lập thay đổi** — đối tác đổi phiên bản API ⇒ chỉ sửa adapter, domain service không đụng tới.
4. **Xác thực đầu ra** — giữ credential đối tác, ký request, kiểm HMAC webhook vào.

> Đây chính là cơ chế đạt mục tiêu **"Reduced coupling / dependency risk"** của Standard.md §17.

---

## 2. Bảng mapping EVNICT

| Nhóm EVNICT | Hệ thống đối tác | Pattern tích hợp | Đồng bộ? | Auth chiều ra | Auth chiều vào (webhook) | Adapter |
|---|---|---|---|---|---|---|
| Third party | **PSP / Ngân hàng** | Hub-and-spoke + webhook | Authorize: **sync**<br/>Capture: **async** | OAuth2 client_credentials + mTLS | HMAC-SHA256 + timestamp + IP allowlist | `payment-adapter` |
| EVN ecosystem | **EVNAPI / EVNConnect** | Hub-and-spoke | **Sync** (chặn booking) | OAuth2 client_credentials | — (không có callback) | `grid-adapter` |
| Digital infrastructure | **Hóa đơn điện tử** | Queue + webhook | **Async** | API key + mTLS | HMAC-SHA256 | `invoice-adapter` |
| Ngoài EVNICT | **Đơn vị bảo trì** | Event-driven + webhook | Dispatch: **sync**<br/>Cập nhật: **async** | OAuth2 client_credentials | HMAC-SHA256 | `maintenance-adapter` |
| Digital transformation | **EVNDXP** *(định hướng)* | Publish dữ liệu tiêu thụ | **Batch** hằng ngày | OAuth2 client_credentials | — | *(chưa triển khai)* |

---

## 3. Sơ đồ container (C4 — Level 2)

```mermaid
graph TB
    subgraph clients["Client"]
        App["Mobile app<br/>tài xế"]
        BO["Back-office<br/>CPO"]
        CP["Trụ sạc<br/>OCPP 1.6J"]
    end

    subgraph edge["Biên hệ thống"]
        KONG["<b>Kong Gateway</b><br/>routing · JWT · rate limit<br/>correlation-id · WAF cơ bản"]
        KC["<b>Keycloak</b> (IdP)<br/>OAuth2 · OIDC · JWKS"]
        AMP["<b>AMP / Dev Portal</b><br/>catalog · vòng đời API"]
    end

    subgraph core["Domain services"]
        ST["station-service<br/>+ OCPP CSMS adapter"]
        BK["booking-service<br/><i>saga orchestrator</i>"]
        BL["billing-service"]
        MS["maintenance-service"]
        NT["notification-service"]
    end

    subgraph adapters["Partner adapters (ACL)"]
        GA["grid-adapter"]
        PA["payment-adapter"]
        IA["invoice-adapter"]
        MA["maintenance-adapter"]
    end

    subgraph infra["Hạ tầng"]
        MQ["RabbitMQ<br/>topic + DLX"]
        PG[("PostgreSQL<br/>schema-per-service")]
        RD[("Redis<br/>idempotency · rate limit")]
        VA["Vault<br/>secret"]
    end

    subgraph partners["Đối tác (mock trong lab)"]
        PSP["mock-psp"]
        EVN["mock-evnapi"]
        INV["mock-einvoice"]
        VEN["mock-maintenance"]
    end

    subgraph obs["Observability"]
        OT["OTel Collector"]
        PR["Prometheus"]
        GF["Grafana"]
        JG["Jaeger"]
    end

    App --> KONG
    BO --> KONG
    CP --> ST
    KONG -.->|verify JWT qua JWKS| KC
    AMP -.->|publish spec| KONG

    KONG --> ST
    KONG --> BK
    KONG --> BL
    KONG --> MS

    BK <--> MQ
    ST <--> MQ
    BL <--> MQ
    MS <--> MQ
    NT <-- MQ

    BK --> GA
    BL --> PA
    BL --> IA
    MS --> MA

    GA -->|egress qua Kong| EVN
    PA -->|egress qua Kong| PSP
    IA -->|egress qua Kong| INV
    MA -->|egress qua Kong| VEN

    PSP -.->|webhook| KONG
    INV -.->|webhook| KONG
    VEN -.->|webhook| KONG

    core --- PG
    adapters --- RD
    adapters -.-> VA
    core -.-> OT
    adapters -.-> OT
    OT --> PR
    OT --> JG
    PR --> GF

    style KONG fill:#1a5f8a,color:#fff
    style KC fill:#6a2a8a,color:#fff
    style AMP fill:#4a4a7a,color:#fff
    style MQ fill:#8a5a1a,color:#fff
```

**Phân vai rõ ràng** (yêu cầu pillar 3.5):

| Thành phần | Vai trò | Không làm gì |
|---|---|---|
| **Keycloak (IdP)** | Cấp & thu hồi token, quản lý client/scope/user, công bố JWKS | Không routing, không rate limit |
| **Kong (Gateway)** | Điểm vào/ra duy nhất: routing, verify JWT, rate limit, correlation-id, log truy cập | Không cấp token, không chứa logic nghiệp vụ |
| **AMP (Dev Portal / catalog)** | Đăng ký API, publish spec, quản lý vòng đời & onboarding consumer | Không nằm trên đường đi của request runtime |

---

## 4. Ma trận quyết định Sync / Async

Yêu cầu M4: *"Sync vs async chosen per business step with rationale"*.

| # | Bước nghiệp vụ | Kiểu | Cơ chế | Lý do |
|---|---|---|---|---|
| 1 | Tra cứu trạm & khung giờ trống | **Sync** | REST `GET` | Người dùng đang chờ; dữ liệu đọc, rẻ, cache được 30s. |
| 2 | Kiểm tra & giữ công suất (EVNAPI) | **Sync** | REST `POST`, timeout 3s | **Chặn quyết định**: không giữ được công suất thì không được xác nhận booking. Không thể hứa rồi rút lại. |
| 3 | Pre-authorization (PSP) | **Sync** khởi tạo + **webhook** xác nhận | REST `POST` + callback | Cần biết ngay thẻ có hợp lệ không; nhưng PSP có thể cần 3-DS nên kết quả cuối về qua webhook. |
| 4 | Trả kết quả booking cho tài xế | **Async** với người dùng | `202 Accepted` + polling `GET /bookings/{id}` hoặc push | Saga 2 bước ngoài có thể mất vài giây; không giữ kết nối HTTP chờ. |
| 5 | Sự kiện phiên sạc (start/stop) | **Async** | OCPP → publish event | Thiết bị mạng yếu; không được để trụ sạc chờ backend. |
| 6 | Capture thanh toán | **Async** | Queue + retry + DLQ | Tài xế đã rút sạc và đi rồi. Không ai chờ. Ưu tiên **không mất giao dịch** hơn là nhanh. |
| 7 | Phát hành hóa đơn | **Async** | Queue + retry + DLQ + webhook | Hệ thống CQT hay chậm/bảo trì. Không được để lỗi hóa đơn chặn luồng tiền. |
| 8 | Điều phối bảo trì | **Async** (event) → **Sync** (dispatch) | Event → REST `POST` | Phát hiện lỗi là sự kiện; nhưng khi đã quyết định gửi thì cần biết ngay đối tác có nhận không. |
| 9 | Cập nhật tiến độ bảo trì | **Async** | Webhook | Kỹ thuật viên cập nhật rải rác trong nhiều giờ. Polling sẽ rất lãng phí. |
| 10 | Đối soát PSP cuối ngày | **Batch** | Cron + file/API | Khối lượng lớn, không cần thời gian thực, chạy giờ thấp điểm. |
| 11 | Thông báo cho tài xế | **Async** | Event → push/SMS | Không được để lỗi gateway thông báo làm hỏng giao dịch. |

### 4.1. Quyết định Webhook vs Polling vs Queue

| Kênh | Dùng cho | Lý do chọn | Phương án dự phòng |
|---|---|---|---|
| **Webhook** (đối tác → ta) | PSP xác nhận authorize, hóa đơn trả mã CQT, bảo trì cập nhật tiến độ | Độ trễ thấp, không lãng phí request. Đối tác đã hỗ trợ sẵn. | **Reconciliation job** quét mỗi 15' các giao dịch `PENDING` quá 10' và chủ động `GET` trạng thái từ đối tác — bù cho webhook bị mất. |
| **Polling** (ta → đối tác) | Chỉ dùng làm dự phòng cho webhook + đối soát cuối ngày | Không dùng làm kênh chính vì tốn kém và trễ. | — |
| **Queue** (nội bộ) | Mọi bước không chặn người dùng: capture, hóa đơn, thông báo, đồng bộ trạng thái | Cho retry, backpressure, DLQ và replay miễn phí. | DLQ + replay thủ công qua back-office. |

**Nguyên tắc:** webhook luôn đi kèm reconciliation. Không bao giờ tin rằng webhook chắc chắn đến.

---

## 5. Data mapping đối tác

Nơi diễn ra: bên trong adapter. Mọi khác biệt về tên trường, đơn vị, enum bị chặn lại ở đây.

### 5.1. Booking → EVNAPI capacity reservation

| Trường nội bộ | Trường EVNAPI | Biến đổi |
|---|---|---|
| `booking.connectorId` | `loadPointCode` | tra bảng `connector_grid_mapping` |
| `booking.slotStart` / `slotEnd` | `fromTs` / `toTs` | Local `Asia/Ho_Chi_Minh` → **UTC ISO-8601** |
| `connector.maxPowerKw` | `requestedKw` | `number` → chuỗi 2 chữ số thập phân |
| — | `requestorCode` | hằng số `CPO-EVCHARGE-01` từ config |
| `gridReservationId` ← | `reservationId` | lưu lại để bồi hoàn |

### 5.2. Booking → PSP authorization

| Trường nội bộ | Trường PSP | Biến đổi |
|---|---|---|
| `booking.estimatedAmount` (VND, số nguyên) | `amount.value` | **giữ nguyên số nguyên đồng** — VND không có đơn vị nhỏ hơn (`exponent: 0`) |
| `VND` | `amount.currency` | ISO-4217 |
| `booking.bookingId` | `merchantRefId` | 1-1, dùng để đối soát |
| `driver.paymentToken` | `instrument.token` | token hóa, **không bao giờ gửi số thẻ** |
| `Idempotency-Key` | header cùng tên | UUID v4, lưu Redis TTL 24h |

> ⚠️ Bẫy thường gặp: nhiều PSP quốc tế dùng "minor unit" (×100). Với VND phải khai `exponent = 0`. Sai chỗ này là lệch 100 lần. Có test case riêng cho việc này ([08](08-kiem-thu-va-van-hanh.md)).

### 5.3. Fault → Work order đối tác bảo trì

| Trường nội bộ | Trường đối tác | Biến đổi |
|---|---|---|
| `errorCode` (OCPP enum) | `faultCategory` | bảng ánh xạ: `OverCurrentFailure→ELECTRICAL`, `GroundFailure→SAFETY`, `ConnectorLockFailure→MECHANICAL`, `OtherError→GENERAL` |
| `severity` | `priority` | `CRITICAL→P1`, `HIGH→P2`, `MEDIUM→P3`, `LOW→P4` |
| `station.geo` | `site.lat` / `site.lng` | tách object thành 2 trường phẳng |
| `slaDueAt` ← | `sla.dueAt` | đối tác quyết định theo `priority` |

### 5.4. Session → Hóa đơn điện tử

| Trường nội bộ | Trường e-invoice | Biến đổi |
|---|---|---|
| `session.energyKwh` | `items[0].quantity` | làm tròn 3 chữ số thập phân |
| `payment.amountCaptured` | `items[0].totalAmount` | đã gồm VAT |
| — | `items[0].vatRate` | hằng số `8` (%) từ config |
| `driver.taxCode` \| null | `buyer.taxCode` | null ⇒ hóa đơn cá nhân, bỏ trường |

---

## 6. Ma trận resilience

Yêu cầu M4: *"timeout, max retry, backoff, circuit breaker conditions"*.

| Tích hợp | Timeout | Retry | Backoff | Circuit breaker | Fallback | DLQ |
|---|---|---|---|---|---|---|
| **EVNAPI** giữ công suất | connect 1s / read **3s** | 2 (chỉ khi lỗi mạng, `5xx`, `429`) | exp + jitter: 200ms → 400ms | mở khi ≥50% lỗi trong 20 request cuối; half-open sau 30s, 3 request thử | Trả `503` + `Retry-After: 60`. **Không** tự cho qua — giữ công suất là ràng buộc an toàn điện. | — (đồng bộ) |
| **EVNAPI** trả công suất (bồi hoàn) | 3s | **5** | exp + jitter: 1s → 16s | không áp dụng (phải chạy bằng được) | Đẩy vào queue bồi hoàn | `booking.compensation.dlq` |
| **PSP** authorize | connect 1s / read **5s** | **0** trên đường đồng bộ | — | mở khi ≥50%/20 request; half-open 30s | Trả `503`; **không tự retry** — rủi ro giữ tiền hai lần khi timeout mập mờ. Job đối soát dọn sau. | — |
| **PSP** capture | 5s | **5** | exp + jitter: 2s → 60s | mở khi ≥60%/50 request; half-open 60s | Giữ trong queue | `billing.capture.dlq` |
| **PSP** void (bồi hoàn) | 5s | 5 | exp + jitter: 1s → 30s | không áp dụng | Queue bồi hoàn | `booking.compensation.dlq` |
| **Hóa đơn điện tử** | 10s (hệ CQT chậm) | **3**, sau đó lịch giãn 1h/6h/24h | exp: 5s → 45s | mở khi ≥70%/30 request; half-open 5 phút | Hoãn lại; **không** chặn luồng thanh toán | `invoice.issue.dlq` |
| **Đối tác bảo trì** dispatch | 5s | 3 | exp + jitter: 1s → 8s | mở khi ≥50%/20; half-open 60s | Work order giữ `DISPATCH_FAILED`, cảnh báo vận hành | `maintenance.dispatch.dlq` |
| **Webhook vào** (mọi đối tác) | xử lý ≤ 2s rồi `200` | ta không retry; đối tác tự retry | — | — | Nhận → validate HMAC → enqueue → `200` ngay. Xử lý nặng làm async. | `webhook.inbound.dlq` |

### 6.1. Nguyên tắc retry

1. **Chỉ retry thao tác idempotent** hoặc thao tác có `Idempotency-Key`.
2. **Không retry `4xx`** (trừ `408`, `409` do khóa, `425`, `429`).
3. **Luôn có jitter** — chống thundering herd khi đối tác hồi phục.
4. **Tôn trọng `Retry-After`** nếu đối tác trả về; giá trị này thắng backoff nội bộ.
5. **Ngân sách retry tổng**: tổng thời gian retry của một message ≤ 15 phút mới đưa vào DLQ (trừ hóa đơn: 24h).
6. **Không retry khi timeout đọc trên thao tác tạo tiền** nếu chưa có `Idempotency-Key` được đối tác xác nhận hỗ trợ.

### 6.2. Circuit breaker — trạng thái

```mermaid
stateDiagram-v2
    [*] --> CLOSED
    CLOSED --> OPEN: tỉ lệ lỗi vượt ngưỡng<br/>trong cửa sổ trượt
    OPEN --> HALF_OPEN: sau thời gian chờ
    HALF_OPEN --> CLOSED: N request thử đều OK
    HALF_OPEN --> OPEN: có request thử thất bại
    note right of OPEN
        Fail fast — trả 503 ngay,
        không gọi đối tác.
        Bắn metric + alert.
    end note
```

Mỗi lần đổi trạng thái breaker phát metric `circuit_breaker_state{partner="psp"}` và ghi log mức `WARN` — có alert rule tương ứng ([08](08-kiem-thu-va-van-hanh.md#5-observability)).

---

## 7. Idempotency

Yêu cầu M4: *"Idempotency combined with retry for partner callbacks"*.

### 7.1. Chiều ra (ta gọi đối tác)

```
Idempotency-Key: <UUIDv4 sinh 1 lần, gắn với bookingId, KHÔNG đổi giữa các lần retry>
```

Key được **lưu bền cùng bản ghi saga** trước khi gọi lần đầu. Nếu service crash rồi khởi động lại, lần retry vẫn dùng đúng key đó → đối tác nhận ra và trả kết quả cũ thay vì tạo giao dịch mới.

### 7.2. Chiều vào (đối tác gọi ta / client gọi ta)

| Cơ chế | Áp dụng | Lưu trữ |
|---|---|---|
| `Idempotency-Key` header | `POST /v1/bookings`, `POST /v1/payments` | Redis `idem:{route}:{key}` → `{status, bodyHash, response}`, TTL **24h** |
| `Event-Id` trong payload webhook | Mọi webhook đối tác | Redis `evt:{partner}:{eventId}` → đã xử lý, TTL **7 ngày** |

**Luật xử lý `Idempotency-Key`:**

| Tình huống | Phản hồi |
|---|---|
| Key chưa tồn tại | Xử lý bình thường, lưu kết quả |
| Key đã tồn tại, **body giống hệt** | Trả lại **nguyên response cũ** + header `Idempotent-Replay: true` |
| Key đã tồn tại, **body khác** | `422 EVC-CMN-422-IDEMPOTENCY_KEY_REUSED` |
| Key tồn tại, request trước **đang chạy** | `409 EVC-CMN-409-REQUEST_IN_PROGRESS` + `Retry-After: 2` |

**Webhook trùng lặp** (đối tác retry vì không nhận được `200`): tra `Event-Id`, đã có thì trả `200` ngay và bỏ qua — nhưng vẫn ghi log để đếm tỉ lệ trùng.

---

## 8. Kiến trúc messaging & DLQ

### 8.1. Topology

Dùng RabbitMQ với **topic exchange** + **Dead Letter Exchange** (DLX).

```mermaid
graph LR
    P["Producer"] --> EX{{"evcharge.events<br/><i>topic exchange</i>"}}

    EX -->|booking.*| Q1["q.billing.booking"]
    EX -->|session.completed| Q2["q.billing.session"]
    EX -->|payment.captured| Q3["q.invoice.issue"]
    EX -->|station.fault.detected| Q4["q.maintenance.fault"]
    EX -->|station.fault.detected| Q5["q.booking.fault"]
    EX -->|"*.*"| Q6["q.notification.all"]

    Q2 -.->|nack sau N lần| RX{{"evcharge.retry<br/><i>DLX</i>"}}
    Q3 -.-> RX
    Q4 -.-> RX

    RX --> RQ["q.retry.5s / 30s / 5m<br/><i>TTL + dead-letter về lại</i>"]
    RQ -.->|hết ngân sách retry| DLQ["q.*.dlq<br/><i>lưu vĩnh viễn</i>"]

    DLQ --> BO["Back-office<br/>xem · sửa · replay"]

    style DLQ fill:#8a2a2a,color:#fff
    style RX fill:#8a5a1a,color:#fff
```

### 8.2. Danh sách event

| Event | Producer | Consumer | Ghi chú |
|---|---|---|---|
| `booking.created` | booking-service | notification | |
| `booking.confirmed` | booking-service | notification, station | |
| `booking.cancelled` | booking-service | billing, notification, station | có `reason` |
| `session.started` | station-service | booking, notification | |
| `session.completed` | station-service | billing | kích hoạt capture |
| `payment.authorized` | billing-service | booking | |
| `payment.captured` | billing-service | invoice, notification | kích hoạt hóa đơn |
| `payment.failed` | billing-service | booking, notification | |
| `invoice.issued` | billing-service | notification | có `cqtCode` |
| `station.fault.detected` | station-service | maintenance, booking, notification | **fan-out 2 nhánh** |
| `station.recovered` | station-service | booking, notification | |
| `workorder.dispatched` / `workorder.completed` | maintenance-service | station, notification | |

### 8.3. Chuẩn message envelope

Mọi message dùng chung khung này — cho phép consumer xử lý thống nhất:

```json
{
  "eventId": "01J8XK2QW3ZR5N7P9V1M4T6H8B",
  "eventType": "session.completed",
  "eventVersion": "1.0",
  "occurredAt": "2026-08-01T09:32:11.482Z",
  "producer": "station-service",
  "traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
  "correlationId": "req-8f3a2b1c",
  "idempotencyKey": "b7c2f1a0-5d3e-4a91-8f2c-1e0d9b8a7c6d",
  "data": {
    "sessionId": "ses_01J8XK2Q",
    "bookingId": "bkg_01J8XJ9P",
    "energyKwh": 78.350,
    "startedAt": "2026-08-01T08:02:00Z",
    "endedAt": "2026-08-01T09:31:47Z"
  }
}
```

- `eventId` — ULID, dùng để chống trùng phía consumer.
- `eventVersion` — cho phép tiến hóa schema; consumer bỏ qua minor version lạ.
- `traceparent` — W3C Trace Context, nối trace xuyên qua broker (nếu không có, trace bị đứt tại broker).

### 8.4. Chính sách DLQ

| Hạng mục | Quy định |
|---|---|
| **Điều kiện vào DLQ** | Hết ngân sách retry, hoặc lỗi không thể phục hồi (schema sai, tham chiếu không tồn tại) |
| **Nội dung lưu** | Message gốc + `x-death` headers + exception cuối + `traceparent` |
| **Lưu giữ** | 30 ngày |
| **Cảnh báo** | Alert ngay khi DLQ có message đầu tiên (`rabbitmq_queue_messages{queue=~".*dlq"} > 0`) |
| **Replay** | Qua back-office: xem payload → sửa (nếu cần) → replay về queue gốc. Mọi thao tác replay đều ghi audit (ai, khi nào, vì sao). |
| **Poison message** | Message vào DLQ lần thứ 2 sẽ bị khóa, không cho replay tự động, bắt buộc điều tra thủ công |

---

## 9. Đối chiếu checklist M4 (Standard.md §111–115)

| Yêu cầu | Đáp ứng tại |
|---|---|
| Sync vs async chọn theo từng bước, có lý do | §4 — ma trận 11 bước |
| Quyết định webhook / polling / queue có tài liệu | §4.1 — kèm cơ chế reconciliation dự phòng |
| Resilience: timeout, max retry, backoff, điều kiện circuit breaker | §6 — ma trận 8 tích hợp |
| DLQ cho message lỗi / poison | §8.4 |
| Idempotency kết hợp retry cho callback đối tác | §7 — cả hai chiều |
