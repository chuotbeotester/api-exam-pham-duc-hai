# 01 — Tổng quan nghiệp vụ: EVCharge Hub

> Artifact chain: **[Nghiệp vụ]** → [Mô hình tích hợp](02-mo-hinh-tich-hop.md) → [Thiết kế API](03-thiet-ke-api.md) → [Contract](04-api-contract.md) → [Bảo mật](05-bao-mat.md) → [Tech stack](06-tech-stack.md) → [Test & Ops](08-kiem-thu-va-van-hanh.md)

---

## 1. Bối cảnh & phạm vi

**EVCharge Hub** là nền tảng vận hành trạm sạc xe điện của một CPO (Charge Point Operator) — đơn vị sở hữu và khai thác mạng lưới trạm sạc / thiết bị điện tử công suất.

Bài toán chính: tài xế **đặt lịch sạc trước** một khung giờ tại một trụ sạc cụ thể. Để cam kết được khung giờ đó, hệ thống phải phối hợp với ba nhóm đối tác bên ngoài:

| Nhóm | Vì sao cần |
|---|---|
| **Lưới điện (EVNAPI/EVNConnect)** | Trạm sạc DC 60–150 kW là tải lớn. Phải kiểm tra & giữ trước công suất khung giờ, tránh vượt ngưỡng công suất tuyến/trạm biến áp. |
| **Thanh toán (Bank / PSP)** | Giữ tiền (pre-authorization) khi đặt lịch để chống no-show; trừ tiền thực (capture) theo kWh sau khi sạc xong. |
| **Hóa đơn điện tử** | Phát hành hóa đơn có mã cơ quan thuế sau mỗi phiên sạc hoàn tất. |
| **Đơn vị bảo trì (nhà thầu ngoài)** | Trụ sạc hỏng phải được điều phối kỹ thuật viên, đồng thời bồi hoàn các booking đang treo trên trụ đó. |

**Ngoài phạm vi:** định danh mức cao qua VNeID; nghiệp vụ CRM/loyalty; điều độ lưới thời gian thực (chỉ dừng ở mức đặt chỗ công suất theo khung giờ).

**Lưu ý tuân thủ** (Standard.md §131): toàn bộ dữ liệu đối tác trong bài là **giả lập**. Không dùng credential thật của ngân hàng / hóa đơn điện tử / hệ thống EVN production.

---

## 2. Actor

| Actor | Loại | Tương tác |
|---|---|---|
| **Tài xế (Driver)** | Người dùng cuối, qua mobile app | Tìm trạm, đặt lịch, hủy, xem hóa đơn. Xác thực **OIDC Authorization Code + PKCE**. |
| **Vận hành viên CPO** | Người dùng nội bộ, qua back-office | Quản lý trạm, xử lý ngoại lệ, replay DLQ, theo dõi work order. |
| **Trụ sạc (Charge Point)** | Thiết bị | Nói **OCPP 1.6J** qua WebSocket với CSMS adapter: `BootNotification`, `StatusNotification`, `StartTransaction`, `MeterValues`, `StopTransaction`. |
| **PSP / Ngân hàng** | Đối tác ngoài | REST + webhook. Authorize / capture / void / refund. |
| **EVNAPI (lưới điện)** | Đối tác ngoài (hệ sinh thái EVN) | REST đồng bộ. Kiểm tra & giữ công suất theo khung giờ. |
| **Nhà cung cấp hóa đơn điện tử** | Đối tác ngoài | REST + webhook. Phát hành hóa đơn, trả mã CQT. |
| **Đơn vị bảo trì** | Đối tác ngoài | REST + webhook. Nhận work order, cập nhật tiến độ. |

---

## 3. Sơ đồ ngữ cảnh (C4 — Level 1)

```mermaid
graph TB
    Driver["👤 Tài xế<br/><i>Mobile app</i>"]
    Ops["👤 Vận hành viên CPO<br/><i>Back-office</i>"]
    CP["⚡ Trụ sạc<br/><i>OCPP 1.6J</i>"]

    Hub["<b>EVCharge Hub</b><br/>Nền tảng đặt lịch, phiên sạc,<br/>thanh toán, bảo trì"]

    PSP["🏦 PSP / Ngân hàng<br/><i>authorize · capture · refund</i>"]
    Grid["🔌 EVNAPI / EVNConnect<br/><i>kiểm tra & giữ công suất</i>"]
    Inv["🧾 Hóa đơn điện tử<br/><i>phát hành · mã CQT</i>"]
    Maint["🔧 Đơn vị bảo trì<br/><i>work order · tiến độ</i>"]

    Driver -->|HTTPS/JSON<br/>OIDC PKCE| Hub
    Ops -->|HTTPS/JSON| Hub
    CP <-->|WebSocket OCPP| Hub

    Hub -->|REST sync| Grid
    Hub <-->|REST + webhook| PSP
    Hub <-->|REST + webhook| Inv
    Hub <-->|REST + webhook| Maint

    style Hub fill:#1a7f5a,stroke:#0d4a34,color:#fff
    style PSP fill:#8a5a1a,stroke:#5a3a10,color:#fff
    style Grid fill:#8a5a1a,stroke:#5a3a10,color:#fff
    style Inv fill:#8a5a1a,stroke:#5a3a10,color:#fff
    style Maint fill:#8a5a1a,stroke:#5a3a10,color:#fff
```

---

## 4. Quy trình nghiệp vụ chính

### BW-01 — Đặt lịch sạc → giữ công suất → giữ tiền → sạc → thanh toán → hóa đơn

Đây là **quy trình nghiệp vụ chính có tích hợp với Đối tác** theo yêu cầu Standard.md §78.

| Bước | Hoạt động | Đối tác | Kiểu gọi |
|---|---|---|---|
| 1 | Tài xế tra cứu trạm & khung giờ trống | — | — |
| 2 | Tạo booking (trạng thái `PENDING`) | — | — |
| 3 | Kiểm tra & **giữ công suất** khung giờ | EVNAPI | **Sync** REST |
| 4 | **Pre-authorization** số tiền tạm tính | PSP | **Sync** REST + **webhook** xác nhận |
| 5 | Booking → `CONFIRMED`, phát sự kiện | — | Event |
| 6 | Tài xế cắm sạc, phiên bắt đầu / kết thúc | Trụ sạc | OCPP → Event |
| 7 | **Capture** theo kWh thực | PSP | **Async** (queue + retry + DLQ) |
| 8 | **Phát hành hóa đơn** | Hóa đơn điện tử | **Async** (queue + retry + DLQ) + webhook |
| 9 | Đối soát cuối ngày | PSP | **Batch** (file/API) |

#### 4.1. Sequence — nhánh happy path

```mermaid
sequenceDiagram
    autonumber
    actor D as Tài xế
    participant GW as Kong Gateway
    participant BK as booking-service
    participant GA as grid-adapter
    participant EVN as EVNAPI (mock)
    participant BL as billing-service
    participant PA as payment-adapter
    participant PSP as PSP (mock)
    participant MQ as RabbitMQ

    D->>GW: POST /v1/bookings<br/>Idempotency-Key: uuid
    GW->>BK: (đã verify JWT, scope bookings:write)
    BK->>BK: tạo booking PENDING<br/>lưu Idempotency-Key
    BK-->>D: 202 Accepted<br/>Location: /v1/bookings/{id}

    Note over BK,PSP: Saga bước 1 — giữ công suất
    BK->>GA: reserveCapacity(stationId, slot, kW)
    GA->>EVN: POST /grid/v1/capacity-reservations<br/>timeout 3s
    EVN-->>GA: 201 { reservationId, grantedKw }
    GA-->>BK: OK

    Note over BK,PSP: Saga bước 2 — giữ tiền
    BK->>BL: authorizeHold(bookingId, amountEstimate)
    BL->>PA: authorize(...)
    PA->>PSP: POST /psp/v1/authorizations<br/>Idempotency-Key
    PSP-->>PA: 201 { authId, status: PENDING }
    PSP--)PA: webhook payment.authorized (HMAC)
    PA-->>BL: authorized
    BL-->>BK: OK

    BK->>BK: booking → CONFIRMED
    BK->>MQ: publish booking.confirmed
    MQ--)D: push notification

    Note over D,MQ: ... đến giờ hẹn ...
    D->>BK: (cắm sạc, OCPP StartTransaction)
    BK->>MQ: session.started
    D->>BK: (rút sạc, OCPP StopTransaction — 78,35 kWh)
    BK->>MQ: session.completed { kWh: 78.350 }

    MQ->>BL: consume session.completed
    BL->>BL: tính tiền thực
    BL->>PA: capture(authId, amountFinal)
    PA->>PSP: POST /psp/v1/authorizations/{id}/capture
    PSP-->>PA: 200 { captureId, status: CAPTURED }
    BL->>MQ: publish payment.captured

    MQ->>BL: consume payment.captured
    BL->>BL: gọi invoice-adapter → hóa đơn điện tử
    BL->>MQ: publish invoice.issued
```

#### 4.2. Nhánh ngoại lệ chính của BW-01

| Mã | Tình huống | Xử lý |
|---|---|---|
| **E1** | EVNAPI báo không đủ công suất | `409 EVC-GRID-409-CAPACITY_UNAVAILABLE` + `details[]` gợi ý 3 khung giờ thay thế. Booking → `REJECTED`. Chưa gọi PSP nên không cần bồi hoàn. |
| **E2** | EVNAPI timeout / circuit breaker mở | `503 EVC-GRID-503-UPSTREAM_UNAVAILABLE`, `Retry-After`. Booking giữ `PENDING`, job nền retry tối đa 3 lần rồi → `FAILED`. |
| **E3** | PSP từ chối authorize (thẻ không đủ hạn mức) | **Bồi hoàn**: release capacity reservation ở EVNAPI. Booking → `REJECTED` với `EVC-PAY-402-AUTH_DECLINED`. |
| **E4** | Tài xế hủy trước giờ hẹn | `POST /bookings/{id}/cancellation` → void payment hold + release capacity → `CANCELLED`. Quá hạn free-cancel thì thu phí hủy (capture một phần). |
| **E5** | No-show (không cắm sạc trong 15' sau slot) | Job quét → capture phí no-show → release capacity → `NO_SHOW`. |
| **E6** | Capture thất bại sau hết retry | Message vào **DLQ** `billing.capture.dlq`. Booking → `PAYMENT_FAILED`, tạo ticket cho vận hành viên. Phiên sạc vẫn được ghi nhận. |
| **E7** | Hóa đơn điện tử lỗi / CQT từ chối | Vào DLQ `invoice.issue.dlq`, retry theo lịch, cảnh báo sau 3 lần. **Không** chặn luồng thanh toán. |
| **E8** | Trụ sạc hỏng trước giờ hẹn | Kích hoạt BW-02 + bồi hoàn đầy đủ (xem §5). |

---

### BW-02 — Sự cố trụ sạc → điều phối bảo trì (event-driven)

```mermaid
sequenceDiagram
    autonumber
    participant CP as Trụ sạc
    participant ST as station-service
    participant MQ as RabbitMQ
    participant MS as maintenance-service
    participant MA as maintenance-adapter
    participant V as Đối tác bảo trì (mock)
    participant BK as booking-service

    CP->>ST: OCPP StatusNotification<br/>status=Faulted, errorCode=OverCurrentFailure
    ST->>ST: connector → OUT_OF_SERVICE
    ST->>MQ: publish station.fault.detected

    par Nhánh bảo trì
        MQ->>MS: consume station.fault.detected
        MS->>MS: tạo work order (severity theo errorCode)
        MS->>MA: dispatch(workOrder)
        MA->>V: POST /vendor/v1/work-orders<br/>Idempotency-Key
        V-->>MA: 201 { vendorTicketId, sla: 4h }
        V--)MA: webhook ACCEPTED (HMAC + Event-Id)
        V--)MA: webhook EN_ROUTE
        V--)MA: webhook IN_PROGRESS
        V--)MA: webhook COMPLETED { rootCause, partsReplaced }
        MA->>MS: cập nhật trạng thái (idempotent theo Event-Id)
        MS->>MQ: publish workorder.completed
    and Nhánh bồi hoàn booking
        MQ->>BK: consume station.fault.detected
        BK->>BK: tìm booking CONFIRMED trên connector này
        BK->>BK: chạy compensation saga (xem §5)
        BK->>MQ: publish booking.cancelled { reason: STATION_FAULT }
    end

    MQ->>ST: consume workorder.completed
    ST->>ST: connector → AVAILABLE
    ST->>MQ: publish station.recovered
```

---

## 5. Saga & bồi hoàn (compensation)

Booking là một **orchestration saga** do `booking-service` điều phối. Mỗi bước tiến có đúng một bước lùi tương ứng, và **mọi bước lùi đều idempotent** (gọi lại nhiều lần cho cùng kết quả).

| # | Bước tiến | Bước lùi (compensation) | Idempotent nhờ |
|---|---|---|---|
| 1 | `POST /grid/v1/capacity-reservations` | `DELETE /grid/v1/capacity-reservations/{id}` | `reservationId`; xóa cái đã xóa → `204` |
| 2 | `POST /psp/v1/authorizations` | `POST /psp/v1/authorizations/{id}/void` | `authId` + `Idempotency-Key`; void cái đã void → `200` trạng thái cũ |
| 3 | `booking → CONFIRMED` | `booking → CANCELLED` + thông báo | chuyển trạng thái có điều kiện (guard) |

**Thứ tự bồi hoàn: ngược với thứ tự tiến** — void tiền trước, trả công suất sau. Lý do: giữ tiền của khách là tác động nhạy cảm nhất, phải gỡ sớm nhất.

Trạng thái saga được lưu bền (bảng `booking_saga_step`) để sau khi service restart vẫn tiếp tục được. Bước bồi hoàn thất bại sẽ vào DLQ `booking.compensation.dlq` và bắn cảnh báo — **không bao giờ nuốt lỗi im lặng**.

```mermaid
graph LR
    A[PENDING] -->|reserve capacity OK| B[CAPACITY_HELD]
    B -->|authorize OK| C[PAYMENT_HELD]
    C --> D[CONFIRMED]

    B -.->|authorize FAIL| B1[release capacity]
    C -.->|lỗi sau đó| C1[void hold]
    C1 -.-> B1
    B1 -.-> X[REJECTED / CANCELLED]

    style D fill:#1a7f5a,color:#fff
    style X fill:#8a2a2a,color:#fff
```

---

## 6. State machine

### 6.1. Booking

```mermaid
stateDiagram-v2
    [*] --> PENDING: POST /bookings
    PENDING --> CAPACITY_HELD: EVNAPI giữ công suất OK
    PENDING --> REJECTED: E1 không đủ công suất
    PENDING --> FAILED: E2 upstream lỗi sau retry

    CAPACITY_HELD --> PAYMENT_HELD: PSP authorize OK
    CAPACITY_HELD --> REJECTED: E3 authorize bị từ chối

    PAYMENT_HELD --> CONFIRMED: saga hoàn tất
    CONFIRMED --> CANCELLED: E4 tài xế hủy / E8 trạm hỏng
    CONFIRMED --> NO_SHOW: E5 quá 15' không cắm sạc
    CONFIRMED --> IN_PROGRESS: OCPP StartTransaction

    IN_PROGRESS --> COMPLETED: StopTransaction + capture OK
    IN_PROGRESS --> PAYMENT_FAILED: E6 capture lỗi hết retry

    COMPLETED --> [*]
    CANCELLED --> [*]
    REJECTED --> [*]
    NO_SHOW --> [*]
    FAILED --> [*]
    PAYMENT_FAILED --> [*]
```

### 6.2. Work order

```mermaid
stateDiagram-v2
    [*] --> CREATED: fault detected
    CREATED --> DISPATCHED: gửi đối tác thành công
    CREATED --> DISPATCH_FAILED: hết retry → DLQ
    DISPATCHED --> ACCEPTED: webhook
    ACCEPTED --> EN_ROUTE: webhook
    EN_ROUTE --> IN_PROGRESS: webhook
    IN_PROGRESS --> COMPLETED: webhook + rootCause
    IN_PROGRESS --> ESCALATED: quá SLA
    ESCALATED --> COMPLETED
    COMPLETED --> [*]
    DISPATCH_FAILED --> DISPATCHED: vận hành viên replay DLQ
```

### 6.3. Connector (trụ sạc)

`AVAILABLE ⇄ RESERVED ⇄ OCCUPIED` · bất kỳ trạng thái nào `→ OUT_OF_SERVICE` khi có fault · `OUT_OF_SERVICE → AVAILABLE` khi `workorder.completed`.

---

## 7. Quy tắc nghiệp vụ

| Mã | Quy tắc |
|---|---|
| **BR-01** | Khung giờ đặt lịch tối thiểu 30', tối đa 4 giờ, chia lô 30'. |
| **BR-02** | Một tài xế tối đa 3 booking `CONFIRMED` đồng thời. |
| **BR-03** | Số tiền pre-authorization = `công suất trụ (kW) × số giờ đặt × hệ số tải 0,8 × đơn giá × (1 + VAT) × 1,1` (đệm 10%). Hệ số tải phản ánh việc dòng sạc giảm dần khi pin gần đầy. |
| **BR-04** | Capture không bao giờ vượt số tiền đã authorize. Vượt → capture bằng đúng mức hold, phần chênh xuất hóa đơn công nợ riêng. |
| **BR-05** | Hủy trước giờ hẹn ≥ 2 giờ: miễn phí. Dưới 2 giờ: phí hủy 20% tiền hold. |
| **BR-06** | No-show sau 15': thu phí 30% và trả công suất về lưới. |
| **BR-07** | Giữ công suất chỉ có hiệu lực trong khung giờ đặt + 15' đệm hai đầu. |
| **BR-08** | Trụ ở `OUT_OF_SERVICE` không nhận booking mới. |
| **BR-09** | Hóa đơn phát hành trong vòng 24h sau `payment.captured`; quá hạn → cảnh báo vận hành. |
| **BR-10** | Mọi thao tác tiền bạc phải có `Idempotency-Key` và ghi audit log bất biến. |

---

### 7.1. Tham số giá — nguồn duy nhất cho mọi ví dụ

Mọi con số ví dụ trong bộ tài liệu và trong các file OpenAPI đều dẫn xuất từ bảng này. Sửa giá thì phải sửa đồng bộ toàn bộ.

| Tham số | Giá trị | Ghi chú |
|---|---|---|
| Đơn giá dịch vụ sạc | **5.500 đ/kWh** (chưa VAT) | cấu hình theo khung giờ trong thực tế; bài này dùng một mức |
| Thuế suất VAT | **8 %** | |
| Hệ số tải ước tính | **0,8** | dùng cho công thức BR-03 |
| Đệm pre-authorization | **1,1** | dự phòng sai lệch công tơ |

**Ví dụ xuyên suốt tài liệu** — trụ 120 kW, đặt 1 giờ:

| Đại lượng | Cách tính | Kết quả |
|---|---|---|
| Năng lượng ước tính | `120 × 1 × 0,8` | 96 kWh |
| Tiền ước tính chưa VAT | `96 × 5.500` | 528.000 đ |
| Đã VAT | `× 1,08` | 570.240 đ |
| **Số tiền hold (BR-03)** | `× 1,1` | **627.264 đ** |
| Năng lượng thực tế đo được | công tơ `1.284.500 → 1.362.850` Wh | 78,350 kWh |
| Tiền thực chưa VAT | `78,350 × 5.500` | 430.925 đ |
| VAT 8 % | | 34.474 đ |
| **Số tiền capture & hóa đơn** | | **465.399 đ** |
| Phí hủy muộn (BR-05) | `20 % × 627.264` | 125.453 đ |
| Hoàn lại khi hủy muộn | `627.264 − 125.453` | 501.811 đ |

---

## 8. Từ điển dữ liệu (rút gọn)

| Thực thể | Khóa | Trường chính |
|---|---|---|
| `Station` | `stationId` | `name`, `address`, `geo`, `operatorId`, `status` |
| `Connector` | `connectorId` | `stationId`, `type` (CCS2/CHAdeMO/AC Type 2), `maxPowerKw`, `status` |
| `Booking` | `bookingId` | `driverId`, `connectorId`, `slotStart`, `slotEnd`, `status`, `estimatedAmount`, `gridReservationId`, `paymentAuthId`, `version` (ETag) |
| `ChargingSession` | `sessionId` | `bookingId`, `startedAt`, `endedAt`, `energyKwh`, `meterStart`, `meterStop` |
| `Payment` | `paymentId` | `bookingId`, `authId`, `captureId`, `amountAuthorized`, `amountCaptured`, `currency`, `status` |
| `Invoice` | `invoiceId` | `paymentId`, `taxCode`, `cqtCode`, `pdfUrl`, `issuedAt`, `status` |
| `WorkOrder` | `workOrderId` | `connectorId`, `severity`, `errorCode`, `vendorTicketId`, `slaDueAt`, `status`, `rootCause` |

---

## 9. Đối chiếu với hệ sinh thái EVNICT

| Nhóm (Standard.md §139–144) | Đối tác trong bài | Mục tiêu tích hợp |
|---|---|---|
| Third party | **PSP / Ngân hàng** | Tự động hóa thanh toán, đối soát |
| Digital infrastructure | **Hóa đơn điện tử** | Phát hành & đồng bộ thời gian thực với hệ thống nghiệp vụ |
| EVN ecosystem | **EVNAPI / EVNConnect** | Điểm kết nối chung, chuẩn hóa trao đổi dữ liệu công suất |
| Digital transformation | **EVNDXP** *(định hướng)* | Chia sẻ dữ liệu tiêu thụ điện của mạng trạm sạc lên DXP |
| — (ngoài EVNICT) | **Đơn vị bảo trì** | Điều phối field service theo SLA |

Chi tiết bảng mapping đầy đủ kèm quyết định pattern/auth: [02-mo-hinh-tich-hop.md](02-mo-hinh-tich-hop.md#2-bảng-mapping-evnict).
