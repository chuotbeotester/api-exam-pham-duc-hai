# 04 — Tài liệu API & Contract

> Artifact chain: [Nghiệp vụ](01-tong-quan-nghiep-vu.md) → [Mô hình tích hợp](02-mo-hinh-tich-hop.md) → [Thiết kế API](03-thiet-ke-api.md) → **[Contract]** → [Bảo mật](05-bao-mat.md) → [Tech stack](06-tech-stack.md) → [Test & Ops](08-kiem-thu-va-van-hanh.md)

Đáp ứng pillar **3.4 OpenAPI & Docs** (Standard.md §28). Đây là **sản phẩm đầu ra chính** theo yêu cầu đề bài: *"Dự thảo thiết kế API tuân thủ các tiêu chuẩn của khóa học — Sản phẩm đầu ra: Tài liệu API"*.

---

## ⚠️ Nguồn chuẩn (normative source)

| | |
|---|---|
| **Bản chuẩn máy đọc** | [`openapi/openapi.yaml`](openapi/openapi.yaml) — **đây là nguồn duy nhất đúng** |
| **Bản nhúng trong tài liệu** | §9 của file này — bản **sao chép tự động**, chỉ để đọc |
| **Cách đồng bộ** | `python3 tools/embed-openapi.py` (chạy từ thư mục `docs/`) |

Phần nhúng ở §9 được sinh bằng script, không chép tay. Sửa contract thì **luôn sửa file `.yaml`** rồi chạy lại script. Pipeline CI kiểm tra hai bản có khớp nhau không và fail build nếu lệch (xem [08 §3](08-kiem-thu-va-van-hanh.md#3-contract-testing)).

---

## 1. Bộ contract

| File | Vai trò | Ai là server | Mock chạy ở |
|---|---|---|---|
| [`openapi/openapi.yaml`](openapi/openapi.yaml) | **EVCharge Hub Platform API v1** — contract ta cung cấp ra ngoài | Ta | — |
| [`openapi/partner-payment.yaml`](openapi/partner-payment.yaml) | Contract PSP / ngân hàng | Đối tác | `localhost:4010` |
| [`openapi/partner-grid.yaml`](openapi/partner-grid.yaml) | Contract EVNAPI giữ công suất | Đối tác | `localhost:4011` |
| [`openapi/partner-einvoice.yaml`](openapi/partner-einvoice.yaml) | Contract hóa đơn điện tử | Đối tác | `localhost:4012` |
| [`openapi/partner-maintenance.yaml`](openapi/partner-maintenance.yaml) | Contract đơn vị bảo trì | Đối tác | `localhost:4013` |

**Vì sao tự soạn contract cho phía đối tác:** đối tác thật sẽ cung cấp spec của họ. Trong bài lab, việc tự viết bốn contract này phục vụ hai mục đích thực tế: (1) làm **đặc tả kỳ vọng tích hợp** để đội phát triển thống nhất trước khi có tài liệu chính thức từ đối tác, và (2) làm đầu vào trực tiếp cho mock service — mỗi file chạy được ngay bằng `prism mock`.

---

## 2. Danh mục endpoint

### 2.1. EVCharge Hub Platform API

| Method | Path | operationId | Scope | Idempotency | Mã thành công |
|---|---|---|---|---|---|
| `GET` | `/stations` | `listStations` | `stations.read` | — | `200` |
| `GET` | `/stations/{stationId}` | `getStation` | `stations.read` | — | `200` + `ETag` |
| `GET` | `/stations/{stationId}/connectors` | `listStationConnectors` | `stations.read` | — | `200` |
| `GET` | `/stations/{stationId}/availability` | `getStationAvailability` | `stations.read` | — | `200` |
| `GET` | `/bookings` | `listBookings` | `bookings.read` | — | `200` |
| `POST` | `/bookings` | `createBooking` | `bookings.write` | **bắt buộc** | `202` + `Location` |
| `GET` | `/bookings/{bookingId}` | `getBooking` | `bookings.read` | — | `200` + `ETag` |
| `PATCH` | `/bookings/{bookingId}` | `updateBooking` | `bookings.write` | `If-Match` | `200` / `202` |
| `POST` | `/bookings/{bookingId}/cancellation` | `cancelBooking` | `bookings.write` | **bắt buộc** | `200` |
| `GET` | `/sessions` | `listSessions` | `sessions.read` | — | `200` |
| `GET` | `/sessions/{sessionId}` | `getSession` | `sessions.read` | — | `200` |
| `GET` | `/payments` | `listPayments` | `payments.read` | — | `200` |
| `GET` | `/payments/{paymentId}` | `getPayment` | `payments.read` | — | `200` |
| `POST` | `/payments/{paymentId}/refunds` | `createRefund` | `payments.write` | **bắt buộc** | `202` + `Location` |
| `GET` | `/invoices` | `listInvoices` | `invoices.read` | — | `200` |
| `GET` | `/invoices/{invoiceId}` | `getInvoice` | `invoices.read` | — | `200` |
| `GET` | `/work-orders` | `listWorkOrders` | `workorders.read` | — | `200` |
| `POST` | `/work-orders` | `createWorkOrder` | `workorders.write` | **bắt buộc** | `202` + `Location` |
| `GET` | `/work-orders/{workOrderId}` | `getWorkOrder` | `workorders.read` | — | `200` |
| `POST` | `/webhooks/partners/psp` | `receivePspWebhook` | HMAC | `Event-Id` | `200` |
| `POST` | `/webhooks/partners/einvoice` | `receiveEinvoiceWebhook` | HMAC | `Event-Id` | `200` |
| `POST` | `/webhooks/partners/maintenance` | `receiveMaintenanceWebhook` | HMAC | `Event-Id` | `200` |
| `GET` | `/health` | `getHealth` | *(không auth)* | — | `200` / `503` |

### 2.2. Contract đối tác

| Đối tác | Method | Path | Vai trò trong luồng |
|---|---|---|---|
| PSP | `POST` | `/authorizations` | Saga bước 2 — giữ tiền |
| PSP | `GET` | `/authorizations/{authId}` | Reconciliation khi webhook mất |
| PSP | `POST` | `/authorizations/{authId}/capture` | Thu tiền sau phiên sạc |
| PSP | `POST` | `/authorizations/{authId}/void` | **Bồi hoàn** — nhả tiền |
| PSP | `POST` | `/captures/{captureId}/refunds` | Hoàn tiền |
| PSP | `GET` | `/settlements` | Đối soát cuối ngày |
| EVNAPI | `POST` | `/capacity-checks` | Hiển thị khung giờ trống (không giữ chỗ) |
| EVNAPI | `POST` | `/capacity-reservations` | Saga bước 1 — giữ công suất |
| EVNAPI | `GET` | `/capacity-reservations/{id}` | Reconciliation, dọn reservation mồ côi |
| EVNAPI | `DELETE` | `/capacity-reservations/{id}` | **Bồi hoàn** — trả công suất |
| E-invoice | `POST` | `/invoices` | Phát hành hóa đơn |
| E-invoice | `GET` | `/invoices/{requestId}` | Reconciliation |
| E-invoice | `POST` | `/invoices/{requestId}/cancellation` | Hủy hóa đơn khi hoàn tiền toàn bộ |
| Bảo trì | `POST` | `/work-orders` | Điều phối kỹ thuật viên |
| Bảo trì | `GET` | `/work-orders` | Reconciliation định kỳ 15' |
| Bảo trì | `GET` | `/work-orders/{id}` | Tra chi tiết |
| Bảo trì | `POST` | `/work-orders/{id}/cancellation` | Hủy khi trụ tự phục hồi |

---

## 3. Ánh xạ endpoint ↔ bước nghiệp vụ

Bảng này là mắt xích nối **[01 Nghiệp vụ]** với **[04 Contract]** — mỗi bước trong BW-01/BW-02 phải tìm được endpoint tương ứng, và ngược lại không có endpoint nào mồ côi.

| Bước | Endpoint ta cung cấp | Endpoint đối tác được gọi | Sự kiện phát ra |
|---|---|---|---|
| BW-01.1 Tra cứu | `GET /stations`, `GET /stations/{id}/availability` | `POST /capacity-checks` | — |
| BW-01.2 Tạo booking | `POST /bookings` | — | `booking.created` |
| BW-01.3 Giữ công suất | *(nội bộ saga)* | `POST /capacity-reservations` | — |
| BW-01.4 Giữ tiền | *(nội bộ saga)* | `POST /authorizations` | `payment.authorized` |
| BW-01.5 Xác nhận | `GET /bookings/{id}` (client poll) | — | `booking.confirmed` |
| BW-01.6 Phiên sạc | `GET /sessions/{id}` | — | `session.started`, `session.completed` |
| BW-01.7 Capture | `GET /payments/{id}` | `POST /authorizations/{id}/capture` | `payment.captured` |
| BW-01.8 Hóa đơn | `GET /invoices/{id}` | `POST /invoices` | `invoice.issued` |
| BW-01.9 Đối soát | *(job nền)* | `GET /settlements` | — |
| BW-01.E4 Hủy | `POST /bookings/{id}/cancellation` | `POST /authorizations/{id}/void`, `DELETE /capacity-reservations/{id}` | `booking.cancelled` |
| BW-02.1 Phát hiện lỗi | *(OCPP)* | — | `station.fault.detected` |
| BW-02.2 Điều phối | `POST /work-orders`, `GET /work-orders/{id}` | `POST /work-orders` | `workorder.dispatched` |
| BW-02.3 Cập nhật | `POST /webhooks/partners/maintenance` | — | `workorder.completed` |
| BW-02.4 Phục hồi | `GET /stations/{id}/connectors` | — | `station.recovered` |
| Hoàn tiền | `POST /payments/{id}/refunds` | `POST /captures/{id}/refunds` | — |

---

## 4. Schema tái sử dụng

`components.schemas` chia làm bốn tầng, dùng lại từ dưới lên:

```mermaid
graph BT
    L1["<b>Tầng 1 — Kiểu nguyên thủy</b><br/>Money · GeoPoint · PageMeta · ErrorDetail"]
    L2["<b>Tầng 2 — Enum</b><br/>BookingStatus · PaymentStatus · Severity<br/>ConnectorType · OcppErrorCode · SagaState"]
    L3["<b>Tầng 3 — Thực thể</b><br/>Station · Connector · Booking · ChargingSession<br/>Payment · Invoice · WorkOrder"]
    L4["<b>Tầng 4 — Envelope</b><br/>BookingResponse · BookingListResponse<br/>ErrorResponse · ..."]

    L1 --> L3
    L2 --> L3
    L1 --> L4
    L3 --> L4
```

| Thành phần tái dùng | Số lần `$ref` | Ghi chú |
|---|---|---|
| `responses.TooManyRequests` / `InternalError` | 22 mỗi cái | Gần như mọi operation |
| `parameters.RequestId` | 19 | Correlation id trên mọi endpoint |
| `responses.Unauthorized` / `Forbidden` | 19 mỗi cái | |
| `schemas.ErrorResponse` | 18 | Ngoài ra còn được dùng gián tiếp qua 11 `responses.*` dùng chung |
| `responses.BadRequest` | 14 | |
| `responses.NotFound` | 13 | |
| `schemas.Money` | 10 | Một nơi duy nhất định nghĩa "tiền là số nguyên đồng VND" |
| `parameters.Limit` / `Cursor` · `schemas.PageMeta` | 6 mỗi cái | Bảo đảm mọi danh sách phân trang giống hệt nhau |
| `parameters.IdempotencyKeyRequired` | 4 | Đúng 4 endpoint sinh tiền — khớp với bảng ở [03 §7.1](03-thiet-ke-api.md#71-endpoint-nào-bắt-buộc-idempotency-key) |

Toàn contract khai báo **134 phản hồi 4xx/5xx**, phần lớn qua `$ref` tới 11 `responses.*` dùng chung — sửa một chỗ, áp dụng toàn API.

**Nguyên tắc:** một khái niệm chỉ được định nghĩa một lần. Nếu hai schema giống nhau ≥ 80 % thì hoặc chúng thực sự là một, hoặc phải nêu rõ điểm khác biệt trong `description`.

---

## 5. Ghi chú thiết kế đáng lưu ý trong contract

| # | Điểm | Vì sao làm vậy |
|---|---|---|
| 1 | `POST /bookings` trả **`202`** chứ không `201` | Saga còn chạy; `201` sẽ là nói dối rằng tài nguyên đã sẵn sàng. Xem [03 §4.2](03-thiet-ke-api.md#42-vì-sao-post-bookings-trả-202-chứ-không-201) |
| 2 | `driverId` **không** có trong `CreateBookingRequest` | Lấy từ claim `sub` của token. Nếu để client gửi thì có thể đặt lịch hộ người khác |
| 3 | `gridReservationId`, `paymentAuthId` là `nullable` và **hiển thị ra ngoài** | Cho phép vận hành viên chẩn đoán saga đang kẹt ở bước nào mà không phải mở database |
| 4 | `meta.sagaState` trong `BookingResponse` | Cùng lý do — biến trạng thái nội bộ thành thông tin chẩn đoán có kiểm soát |
| 5 | `additionalProperties: false` trên hầu hết schema | Bắt lỗi sai chính tả tên trường ngay từ khâu validate thay vì âm thầm bỏ qua |
| 6 | `Money.currency` chỉ có một giá trị `VND` | Contract phản ánh đúng phạm vi hiện tại. Thêm ngoại tệ sau này là thay đổi additive |
| 7 | `pattern` trên mọi định danh | Chặn được lỗi truyền nhầm `stationId` vào chỗ cần `bookingId` |
| 8 | Webhook dùng `securityScheme` **riêng** (`hmacSignature`), không phải OAuth2 | Đối tác gọi vào không có token của ta. Contract phải phản ánh đúng thực tế xác thực |
| 9 | Mọi operation có đủ `4xx` **và** `5xx` | Yêu cầu checklist M2; cũng là điều kiện để sinh client SDK xử lý lỗi đầy đủ |
| 10 | `stopReason` có `null` trong enum **và** `nullable: true` | OpenAPI 3.0 cần cả hai để biểu diễn "chưa kết thúc nên chưa có lý do dừng" |

---

## 6. Quản trị contract (contract governance)

### 6.1. Quy trình contract-first

```mermaid
graph LR
    A["Sửa openapi.yaml"] --> B["Spectral lint"]
    B --> C["openapi-diff<br/>vs main"]
    C --> D{"Breaking?"}
    D -->|Có, chưa tăng major| E["❌ Fail build"]
    D -->|Không| F["Review contract<br/>≥1 approver"]
    F --> G["Merge"]
    G --> H["Publish lên AMP portal<br/>+ Redoc + Prism mock"]
    H --> I["Sinh client SDK<br/>+ Pact contract test"]
    I --> J["Mới bắt đầu code"]

    style E fill:#8a2a2a,color:#fff
    style J fill:#1a7f5a,color:#fff
```

**Chống drift giữa spec và code:** contract test bằng Pact chạy trong CI. Provider (service thật) phải thỏa mãn contract; nếu code trả về khác spec thì build fail. Xem [08 §3](08-kiem-thu-va-van-hanh.md#3-contract-testing).

### 6.2. Ruleset Spectral

Đặt tại `docs/openapi/.spectral.yaml`. Ngoài `spectral:oas` mặc định, bổ sung các luật riêng của dự án:

```yaml
extends: [[spectral:oas, all]]

rules:
  # --- Luật riêng của EVCharge Hub ---
  evc-operation-id-required:
    description: Mọi operation phải có operationId để sinh SDK và viết test.
    given: $.paths[*][get,put,post,delete,patch]
    severity: error
    then:
      field: operationId
      function: truthy

  evc-error-code-pattern:
    description: Mã lỗi phải theo cấu trúc EVC-{MIỀN}-{HTTP}-{LÝ_DO}.
    given: $.components.schemas.Error.properties.code
    severity: error
    then:
      field: pattern
      function: truthy

  evc-4xx-response-required:
    description: Operation nào cũng phải khai báo ít nhất một phản hồi 4xx.
    given: $.paths[*][get,put,post,delete,patch].responses
    severity: error
    then:
      function: schema
      functionOptions:
        schema:
          type: object
          anyOf:
            - required: ['400']
            - required: ['401']
            - required: ['404']

  evc-no-trailing-slash:
    description: Path không được kết thúc bằng dấu gạch chéo.
    given: $.paths[*]~
    severity: error
    then:
      function: pattern
      functionOptions:
        notMatch: '.+/$'

  evc-snake-case-forbidden:
    description: Tên trường dùng camelCase, không dùng snake_case.
    given: $.components.schemas[*].properties[*]~
    severity: error
    then:
      function: pattern
      functionOptions:
        notMatch: '_'

  evc-schema-description-required:
    description: Mọi schema phải có description để tài liệu sinh ra đọc được.
    given: $.components.schemas[*]
    severity: warn
    then:
      field: description
      function: truthy

  evc-example-required-on-request:
    description: Request body nên có ví dụ để mock service trả dữ liệu có nghĩa.
    given: $.paths[*][post,put,patch].requestBody.content[*]
    severity: warn
    then:
      field: examples
      function: truthy
```

### 6.3. Checklist review contract

Dùng khi review pull request sửa `openapi.yaml`:

- [ ] URI là danh từ, kebab-case, lồng tối đa 2 cấp
- [ ] HTTP method đúng ngữ nghĩa; `POST` sinh tiền có `Idempotency-Key`
- [ ] Có đủ `2xx`, `4xx`, `5xx`; mọi response có `description`
- [ ] Dùng lại `components` thay vì định nghĩa trùng
- [ ] Mọi schema và operation có `description` bằng tiếng Việt, giải thích **vì sao** chứ không chỉ **là gì**
- [ ] Có `example` cho request và response chính (điều kiện để Prism mock ra dữ liệu có nghĩa)
- [ ] Trường mới là tùy chọn (nếu không thì phải tăng major version)
- [ ] `securityScheme` khớp thực tế xác thực của endpoint
- [ ] Không có dữ liệu thật, credential thật, hay PII trong `example`
- [ ] Đã chạy `spectral lint` sạch error
- [ ] Đã chạy `python3 tools/embed-openapi.py` để đồng bộ bản nhúng ở §9

---

## 7. Tài liệu sinh ra từ contract

| Đầu ra | Công cụ | Dùng cho |
|---|---|---|
| Trang tài liệu tĩnh | `redocly build-docs openapi.yaml` | Dev portal, chia sẻ cho đối tác |
| Trang thử API tương tác | Swagger UI | Lập trình viên thử endpoint |
| Mock server | `prism mock <file>.yaml` | Frontend và đội tích hợp làm việc song song, không chờ backend |
| Client SDK | `openapi-generator` (TypeScript, Java) | Client nội bộ |
| Bộ Postman | `openapi-to-postman` | Kiểm thử tay + chạy Newman trong CI |
| Contract test | Pact (viết tay, tham chiếu spec) | Chặn drift giữa spec và code |

---

## 8. Kiểm chứng contract

Không có Node trong môi trường lab hiện tại, nên bộ tài liệu kèm sẵn một validator viết bằng Python (chỉ cần `pyyaml`):

```bash
# Từ thư mục docs/
python3 tools/validate-openapi.py openapi/*.yaml
```

Validator kiểm tra: cú pháp YAML · `$ref` nội bộ có giải được không · `operationId` thiếu hoặc trùng · path parameter chưa khai báo · operation thiếu `2xx`/`4xx` · response thiếu `description` · `securityScheme` chưa định nghĩa · `type: array` thiếu `items` · `required` trỏ tới trường không tồn tại · component khai báo mà không dùng · trường chỉ hợp lệ ở OpenAPI 3.1.

Khi có Node, dùng bộ công cụ chuẩn:

```bash
npx @stoplight/spectral-cli lint openapi/*.yaml   # lint theo ruleset §6.2
npx @redocly/cli lint openapi/openapi.yaml        # bắt $ref gãy, schema thiếu
npx @stoplight/prism-cli mock openapi/partner-payment.yaml   # thử mock đối tác
```

Kết quả chạy thực tế được ghi trong [10-checklist-review-kien-truc.md](10-checklist-review-kien-truc.md).

---

## 9. Contract đầy đủ (bản nhúng)

> **Bản sao tự động — không sửa trực tiếp tại đây.**
> Nguồn chuẩn: [`openapi/openapi.yaml`](openapi/openapi.yaml). Đồng bộ lại bằng `python3 tools/embed-openapi.py`.

<!-- BEGIN:openapi/openapi.yaml -->

```yaml
openapi: 3.0.3

info:
  title: EVCharge Hub Platform API
  version: 1.0.0
  description: |
    API của nền tảng **EVCharge Hub** (Charge Point Operator).

    Bao phủ quy trình nghiệp vụ chính **BW-01** (đặt lịch sạc → giữ công suất lưới điện →
    giữ tiền → sạc → thanh toán → hóa đơn) và **BW-02** (sự cố trụ sạc → điều phối bảo trì).

    ## Quy ước chung

    - **Base path**: mọi endpoint nằm dưới `/v1`. Xem chính sách versioning tại `docs/03-thiet-ke-api.md`.
    - **Envelope**: phản hồi thành công luôn có dạng `{ "data": ..., "meta": ... }`.
    - **Lỗi**: luôn có dạng `{ "error": { "code", "message", "traceId", "details" } }`.
    - **Idempotency**: các thao tác `POST` tạo booking / thanh toán bắt buộc có header `Idempotency-Key`.
    - **Phân trang**: cursor-based qua `limit` + `cursor`.
    - **Stateless**: server không giữ session; mọi request mang đủ ngữ cảnh qua `Authorization` và header.

    ## Xác thực

    - Client máy-tới-máy: OAuth2 **client_credentials** (Keycloak).
    - Ứng dụng tài xế: OIDC **Authorization Code + PKCE**.
    - Webhook đối tác gọi vào: **không dùng OAuth2** mà xác thực bằng chữ ký HMAC-SHA256
      trong header `X-Signature` (xem `docs/05-bao-mat.md`).

    > ⚠️ Đây là contract cho môi trường **lab/đào tạo**. Toàn bộ dữ liệu đối tác là giả lập.
  contact:
    name: EVCharge Hub — Nhóm Integration
    email: integration@evcharge.example
    url: https://portal.evcharge.example
  license:
    name: Apache-2.0
    url: https://www.apache.org/licenses/LICENSE-2.0.html

servers:
  - url: https://api.evcharge.example/v1
    description: Production (giả lập)
  - url: https://api-staging.evcharge.example/v1
    description: Staging
  - url: http://localhost:8000/v1
    description: Lab cục bộ qua Kong Gateway

tags:
  - name: Stations
    description: Tra cứu trạm sạc, trụ sạc (connector) và khung giờ trống.
  - name: Bookings
    description: Đặt lịch sạc — điều phối saga giữ công suất lưới và giữ tiền.
  - name: Sessions
    description: Phiên sạc thực tế, số liệu điện năng từ trụ sạc qua OCPP.
  - name: Payments
    description: Giao dịch thanh toán với đối tác PSP — authorize, capture, refund.
  - name: Invoices
    description: Hóa đơn điện tử phát hành qua đối tác, có mã cơ quan thuế.
  - name: WorkOrders
    description: Lệnh bảo trì gửi tới đơn vị bảo trì bên ngoài.
  - name: Webhooks
    description: Điểm nhận callback từ các đối tác. Xác thực bằng HMAC, không dùng OAuth2.
  - name: System
    description: Health check và thông tin vận hành.

security:
  - oauth2ClientCredentials: []

paths:
  # ---------------------------------------------------------------- Stations
  /stations:
    get:
      operationId: listStations
      summary: Danh sách trạm sạc
      description: |
        Trả về danh sách trạm sạc có phân trang cursor-based, hỗ trợ lọc theo thành phố,
        trạng thái, loại đầu sạc và tìm theo bán kính địa lý.
      tags: [Stations]
      security:
        - oauth2ClientCredentials: [stations.read]
        - oauth2AuthorizationCode: [stations.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/Limit'
        - $ref: '#/components/parameters/Cursor'
        - name: city
          in: query
          description: Lọc theo tỉnh/thành phố.
          required: false
          schema:
            type: string
            maxLength: 100
          example: Ha Noi
        - name: status
          in: query
          description: Lọc theo trạng thái trạm.
          required: false
          schema:
            $ref: '#/components/schemas/StationStatus'
        - name: connectorType
          in: query
          description: Chỉ lấy trạm có ít nhất một connector thuộc loại này.
          required: false
          schema:
            $ref: '#/components/schemas/ConnectorType'
        - name: nearLat
          in: query
          description: Vĩ độ tâm tìm kiếm. Phải đi kèm `nearLng` và `radiusKm`.
          required: false
          schema:
            type: number
            format: double
            minimum: -90
            maximum: 90
          example: 21.028511
        - name: nearLng
          in: query
          description: Kinh độ tâm tìm kiếm. Phải đi kèm `nearLat` và `radiusKm`.
          required: false
          schema:
            type: number
            format: double
            minimum: -180
            maximum: 180
          example: 105.804817
        - name: radiusKm
          in: query
          description: Bán kính tìm kiếm tính bằng km.
          required: false
          schema:
            type: number
            format: double
            minimum: 0.1
            maximum: 100
            default: 5
        - name: sort
          in: query
          description: Sắp xếp. Tiền tố `-` là giảm dần.
          required: false
          schema:
            type: string
            enum: [name, -name, distance, createdAt, -createdAt]
            default: name
      responses:
        '200':
          description: Danh sách trạm sạc.
          headers:
            RateLimit-Limit:
              $ref: '#/components/headers/RateLimitLimit'
            RateLimit-Remaining:
              $ref: '#/components/headers/RateLimitRemaining'
            RateLimit-Reset:
              $ref: '#/components/headers/RateLimitReset'
            X-Request-Id:
              $ref: '#/components/headers/XRequestId'
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/StationListResponse'
              examples:
                default:
                  summary: Hai trạm tại Hà Nội
                  value:
                    data:
                      - stationId: stn_01J8XH3M4K
                        name: EVCharge Cau Giay
                        address: 15 Duy Tan, Cau Giay, Ha Noi
                        city: Ha Noi
                        geo:
                          lat: 21.030653
                          lng: 105.782960
                        status: ACTIVE
                        connectorCount: 4
                        availableConnectors: 2
                        createdAt: '2026-01-15T03:00:00Z'
                      - stationId: stn_01J8XH3M5P
                        name: EVCharge Long Bien
                        address: 7 Nguyen Van Cu, Long Bien, Ha Noi
                        city: Ha Noi
                        geo:
                          lat: 21.048570
                          lng: 105.876690
                        status: ACTIVE
                        connectorCount: 6
                        availableConnectors: 6
                        createdAt: '2026-02-02T03:00:00Z'
                    meta:
                      limit: 20
                      nextCursor: eyJvIjoyMH0
                      hasMore: true
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'

  /stations/{stationId}:
    parameters:
      - $ref: '#/components/parameters/StationId'
    get:
      operationId: getStation
      summary: Chi tiết một trạm sạc
      description: Trả về thông tin đầy đủ của trạm, kèm danh sách connector.
      tags: [Stations]
      security:
        - oauth2ClientCredentials: [stations.read]
        - oauth2AuthorizationCode: [stations.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
      responses:
        '200':
          description: Chi tiết trạm sạc.
          headers:
            ETag:
              $ref: '#/components/headers/ETag'
            X-Request-Id:
              $ref: '#/components/headers/XRequestId'
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/StationDetailResponse'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /stations/{stationId}/connectors:
    parameters:
      - $ref: '#/components/parameters/StationId'
    get:
      operationId: listStationConnectors
      summary: Danh sách connector của trạm
      description: Trả về các trụ sạc (connector) thuộc trạm cùng trạng thái hiện tại.
      tags: [Stations]
      security:
        - oauth2ClientCredentials: [stations.read]
        - oauth2AuthorizationCode: [stations.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - name: status
          in: query
          description: Lọc theo trạng thái connector.
          required: false
          schema:
            $ref: '#/components/schemas/ConnectorStatus'
      responses:
        '200':
          description: Danh sách connector.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ConnectorListResponse'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /stations/{stationId}/availability:
    parameters:
      - $ref: '#/components/parameters/StationId'
    get:
      operationId: getStationAvailability
      summary: Khung giờ còn trống của trạm
      description: |
        Trả về các khung giờ 30 phút còn trống trong khoảng `from`–`to`.

        Kết quả **chỉ mang tính tham khảo**: công suất lưới điện chỉ thực sự được giữ
        khi tạo booking thành công (`POST /bookings`). Slot hiển thị trống vẫn có thể
        bị từ chối ở bước giữ công suất.
      tags: [Stations]
      security:
        - oauth2ClientCredentials: [stations.read]
        - oauth2AuthorizationCode: [stations.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - name: from
          in: query
          description: Thời điểm bắt đầu khoảng tra cứu (UTC, ISO-8601).
          required: true
          schema:
            type: string
            format: date-time
          example: '2026-08-02T00:00:00Z'
        - name: to
          in: query
          description: Thời điểm kết thúc khoảng tra cứu (UTC, ISO-8601). Tối đa 7 ngày sau `from`.
          required: true
          schema:
            type: string
            format: date-time
          example: '2026-08-03T00:00:00Z'
        - name: connectorType
          in: query
          description: Chỉ xét connector thuộc loại này.
          required: false
          schema:
            $ref: '#/components/schemas/ConnectorType'
      responses:
        '200':
          description: Danh sách khung giờ trống.
          headers:
            Cache-Control:
              description: Kết quả được cache ngắn hạn ở biên.
              schema:
                type: string
              example: 'public, max-age=30'
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/AvailabilityResponse'
              examples:
                default:
                  summary: Ba slot trống buổi sáng
                  value:
                    data:
                      stationId: stn_01J8XH3M4K
                      from: '2026-08-02T00:00:00Z'
                      to: '2026-08-03T00:00:00Z'
                      slots:
                        - connectorId: cnn_01J8XH3M4K01
                          slotStart: '2026-08-02T01:00:00Z'
                          slotEnd: '2026-08-02T01:30:00Z'
                          maxPowerKw: 120
                          estimatedPriceVnd: 285120
                        - connectorId: cnn_01J8XH3M4K01
                          slotStart: '2026-08-02T01:30:00Z'
                          slotEnd: '2026-08-02T02:00:00Z'
                          maxPowerKw: 120
                          estimatedPriceVnd: 285120
                        - connectorId: cnn_01J8XH3M4K02
                          slotStart: '2026-08-02T02:00:00Z'
                          slotEnd: '2026-08-02T02:30:00Z'
                          maxPowerKw: 60
                          estimatedPriceVnd: 142560
                    meta:
                      slotDurationMinutes: 30
                      generatedAt: '2026-08-01T09:15:00Z'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '422':
          $ref: '#/components/responses/UnprocessableEntity'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  # ---------------------------------------------------------------- Bookings
  /bookings:
    get:
      operationId: listBookings
      summary: Danh sách booking
      description: |
        Trả về booking có phân trang. Token của tài xế chỉ thấy booking của chính mình;
        token vận hành (scope `bookings.admin`) thấy toàn bộ.
      tags: [Bookings]
      security:
        - oauth2ClientCredentials: [bookings.read]
        - oauth2AuthorizationCode: [bookings.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/Limit'
        - $ref: '#/components/parameters/Cursor'
        - name: status
          in: query
          description: Lọc theo một hoặc nhiều trạng thái.
          required: false
          explode: false
          schema:
            type: array
            items:
              $ref: '#/components/schemas/BookingStatus'
          example: [CONFIRMED, IN_PROGRESS]
        - name: stationId
          in: query
          description: Lọc theo trạm.
          required: false
          schema:
            type: string
            pattern: '^stn_[0-9A-HJKMNP-TV-Z]{10}$'
        - name: driverId
          in: query
          description: Lọc theo tài xế. Bị bỏ qua với token của chính tài xế đó.
          required: false
          schema:
            type: string
            pattern: '^drv_[0-9A-HJKMNP-TV-Z]{10}$'
        - name: from
          in: query
          description: Chỉ lấy booking có `slotStart` từ thời điểm này trở đi.
          required: false
          schema:
            type: string
            format: date-time
        - name: to
          in: query
          description: Chỉ lấy booking có `slotStart` trước thời điểm này.
          required: false
          schema:
            type: string
            format: date-time
        - name: sort
          in: query
          description: Sắp xếp. Tiền tố `-` là giảm dần.
          required: false
          schema:
            type: string
            enum: [createdAt, -createdAt, slotStart, -slotStart]
            default: -createdAt
      responses:
        '200':
          description: Danh sách booking.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/BookingListResponse'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'
    post:
      operationId: createBooking
      summary: Tạo booking (khởi động saga)
      description: |
        Tạo yêu cầu đặt lịch sạc và khởi động saga hai bước với đối tác:

        1. Giữ công suất tại **EVNAPI** (đồng bộ, timeout 3s).
        2. Pre-authorization tại **PSP** (đồng bộ khởi tạo, webhook xác nhận).

        Vì saga có thể mất vài giây, endpoint trả **`202 Accepted`** ngay với booking ở
        trạng thái `PENDING`, kèm header `Location` trỏ tới tài nguyên booking. Client
        theo dõi kết quả bằng cách `GET` lại tài nguyên đó hoặc nhận push notification.

        **Bắt buộc** có header `Idempotency-Key`. Gửi lại cùng key và cùng body sẽ trả về
        đúng phản hồi cũ kèm header `Idempotent-Replay: true`, không tạo booking mới.
      tags: [Bookings]
      security:
        - oauth2ClientCredentials: [bookings.write]
        - oauth2AuthorizationCode: [bookings.write]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/IdempotencyKeyRequired'
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/CreateBookingRequest'
            examples:
              default:
                summary: Đặt 1 giờ tại trụ 120 kW
                value:
                  connectorId: cnn_01J8XH3M4K01
                  slotStart: '2026-08-02T01:00:00Z'
                  slotEnd: '2026-08-02T02:00:00Z'
                  paymentToken: tok_visa_4242_demo
                  vehiclePlate: 30K-123.45
      responses:
        '202':
          description: |
            Đã tiếp nhận. Booking ở trạng thái `PENDING`, saga đang chạy.
          headers:
            Location:
              description: URI của booking vừa tạo.
              schema:
                type: string
                format: uri-reference
              example: /v1/bookings/bkg_01J8XJ9PQR
            Idempotent-Replay:
              description: Có giá trị `true` nếu đây là phản hồi phát lại từ `Idempotency-Key` đã dùng.
              schema:
                type: boolean
            X-Request-Id:
              $ref: '#/components/headers/XRequestId'
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/BookingResponse'
              examples:
                default:
                  summary: Booking đang chờ saga
                  value:
                    data:
                      bookingId: bkg_01J8XJ9PQR
                      driverId: drv_01J8XG7B2C
                      stationId: stn_01J8XH3M4K
                      connectorId: cnn_01J8XH3M4K01
                      slotStart: '2026-08-02T01:00:00Z'
                      slotEnd: '2026-08-02T02:00:00Z'
                      status: PENDING
                      estimatedAmount:
                        value: 627264
                        currency: VND
                      gridReservationId: null
                      paymentAuthId: null
                      vehiclePlate: 30K-123.45
                      version: 1
                      createdAt: '2026-08-01T09:20:31Z'
                      updatedAt: '2026-08-01T09:20:31Z'
                    meta:
                      sagaState: AWAITING_CAPACITY
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '409':
          description: |
            Xung đột. Các trường hợp:
            - `EVC-BOOK-409-SLOT_TAKEN` — slot vừa bị người khác đặt.
            - `EVC-GRID-409-CAPACITY_UNAVAILABLE` — lưới điện không đủ công suất; `details[]` gợi ý slot thay thế.
            - `EVC-CMN-409-REQUEST_IN_PROGRESS` — request cùng `Idempotency-Key` đang được xử lý.
          headers:
            Retry-After:
              $ref: '#/components/headers/RetryAfter'
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ErrorResponse'
              examples:
                capacityUnavailable:
                  summary: Lưới không đủ công suất, gợi ý slot khác
                  value:
                    error:
                      code: EVC-GRID-409-CAPACITY_UNAVAILABLE
                      message: Lưới điện không đủ công suất cho khung giờ đã chọn.
                      traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                      timestamp: '2026-08-01T09:20:33Z'
                      details:
                        - field: slotStart
                          issue: ALTERNATIVE_AVAILABLE
                          message: 'Khung giờ thay thế: 2026-08-02T03:00:00Z'
                        - field: slotStart
                          issue: ALTERNATIVE_AVAILABLE
                          message: 'Khung giờ thay thế: 2026-08-02T05:00:00Z'
                slotTaken:
                  summary: Slot vừa bị đặt mất
                  value:
                    error:
                      code: EVC-BOOK-409-SLOT_TAKEN
                      message: Khung giờ này vừa được đặt bởi người dùng khác.
                      traceId: 7c1e8a2b9d4f0a3e5b6c7d8e9f012345
                      timestamp: '2026-08-01T09:20:33Z'
                      details: []
        '422':
          $ref: '#/components/responses/UnprocessableEntity'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'

  /bookings/{bookingId}:
    parameters:
      - $ref: '#/components/parameters/BookingId'
    get:
      operationId: getBooking
      summary: Chi tiết booking
      description: |
        Trả về trạng thái hiện tại của booking. Đây là endpoint client dùng để theo dõi
        tiến trình saga sau khi nhận `202` từ `POST /bookings`.

        Phản hồi có `ETag`; dùng lại giá trị này trong `If-Match` khi `PATCH`.
      tags: [Bookings]
      security:
        - oauth2ClientCredentials: [bookings.read]
        - oauth2AuthorizationCode: [bookings.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
      responses:
        '200':
          description: Chi tiết booking.
          headers:
            ETag:
              $ref: '#/components/headers/ETag'
            X-Request-Id:
              $ref: '#/components/headers/XRequestId'
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/BookingResponse'
              examples:
                confirmed:
                  summary: Saga hoàn tất
                  value:
                    data:
                      bookingId: bkg_01J8XJ9PQR
                      driverId: drv_01J8XG7B2C
                      stationId: stn_01J8XH3M4K
                      connectorId: cnn_01J8XH3M4K01
                      slotStart: '2026-08-02T01:00:00Z'
                      slotEnd: '2026-08-02T02:00:00Z'
                      status: CONFIRMED
                      estimatedAmount:
                        value: 627264
                        currency: VND
                      gridReservationId: grr_88213904
                      paymentAuthId: auth_5f2c9a1b
                      vehiclePlate: 30K-123.45
                      version: 3
                      createdAt: '2026-08-01T09:20:31Z'
                      updatedAt: '2026-08-01T09:20:36Z'
                    meta:
                      sagaState: COMPLETED
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'
    patch:
      operationId: updateBooking
      summary: Cập nhật booking
      description: |
        Cập nhật một phần booking. Chỉ cho phép khi booking đang ở `CONFIRMED` và chưa tới giờ hẹn.

        Bắt buộc gửi `If-Match` với `ETag` lấy từ lần `GET` gần nhất — chống mất cập nhật khi
        hai client sửa đồng thời. `ETag` không khớp sẽ trả `412`.

        Đổi khung giờ sẽ chạy lại saga: trả công suất cũ, giữ công suất mới, điều chỉnh số tiền hold.
      tags: [Bookings]
      security:
        - oauth2ClientCredentials: [bookings.write]
        - oauth2AuthorizationCode: [bookings.write]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/IfMatchRequired'
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/UpdateBookingRequest'
            examples:
              reschedule:
                summary: Dời sang khung giờ khác
                value:
                  slotStart: '2026-08-02T03:00:00Z'
                  slotEnd: '2026-08-02T04:00:00Z'
      responses:
        '200':
          description: Đã cập nhật.
          headers:
            ETag:
              $ref: '#/components/headers/ETag'
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/BookingResponse'
        '202':
          description: Đã tiếp nhận; saga tái điều phối công suất và tiền đang chạy.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/BookingResponse'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '409':
          $ref: '#/components/responses/Conflict'
        '412':
          $ref: '#/components/responses/PreconditionFailed'
        '422':
          $ref: '#/components/responses/UnprocessableEntity'
        '428':
          $ref: '#/components/responses/PreconditionRequired'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /bookings/{bookingId}/cancellation:
    parameters:
      - $ref: '#/components/parameters/BookingId'
    post:
      operationId: cancelBooking
      summary: Hủy booking
      description: |
        Hủy booking và chạy saga bồi hoàn: void tiền hold tại PSP trước, sau đó trả công suất
        về EVNAPI (thứ tự ngược với lúc tiến).

        Theo **BR-05**: hủy trước giờ hẹn từ 2 giờ trở lên thì miễn phí; dưới 2 giờ bị thu
        phí hủy bằng 20% số tiền đã hold (capture một phần thay vì void toàn bộ).

        Hủy một booking đã ở trạng thái `CANCELLED` sẽ trả `200` với trạng thái hiện tại
        (idempotent), không báo lỗi.
      tags: [Bookings]
      security:
        - oauth2ClientCredentials: [bookings.write]
        - oauth2AuthorizationCode: [bookings.write]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/IdempotencyKeyRequired'
      requestBody:
        required: false
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/CancelBookingRequest'
            examples:
              default:
                summary: Tài xế đổi kế hoạch
                value:
                  reason: DRIVER_REQUEST
                  note: Bận việc đột xuất
      responses:
        '200':
          description: Đã hủy (hoặc đã ở trạng thái hủy từ trước).
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/CancellationResponse'
              examples:
                withFee:
                  summary: Hủy muộn, có phí
                  value:
                    data:
                      bookingId: bkg_01J8XJ9PQR
                      status: CANCELLED
                      reason: DRIVER_REQUEST
                      cancellationFee:
                        value: 125453
                        currency: VND
                      refunded:
                        value: 501811
                        currency: VND
                      cancelledAt: '2026-08-02T00:10:00Z'
                    meta:
                      compensationState: COMPLETED
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '409':
          description: |
            Không thể hủy ở trạng thái hiện tại — ví dụ phiên sạc đã bắt đầu
            (`EVC-BOOK-409-ALREADY_IN_PROGRESS`).
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ErrorResponse'
        '422':
          $ref: '#/components/responses/UnprocessableEntity'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'

  # ---------------------------------------------------------------- Sessions
  /sessions:
    get:
      operationId: listSessions
      summary: Danh sách phiên sạc
      description: Trả về các phiên sạc đã và đang diễn ra, có phân trang và lọc.
      tags: [Sessions]
      security:
        - oauth2ClientCredentials: [sessions.read]
        - oauth2AuthorizationCode: [sessions.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/Limit'
        - $ref: '#/components/parameters/Cursor'
        - name: bookingId
          in: query
          description: Lọc theo booking.
          required: false
          schema:
            type: string
            pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
        - name: status
          in: query
          description: Lọc theo trạng thái phiên.
          required: false
          schema:
            $ref: '#/components/schemas/SessionStatus'
      responses:
        '200':
          description: Danh sách phiên sạc.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/SessionListResponse'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /sessions/{sessionId}:
    parameters:
      - $ref: '#/components/parameters/SessionId'
    get:
      operationId: getSession
      summary: Chi tiết phiên sạc
      description: Trả về chi tiết phiên sạc gồm chỉ số công tơ đầu/cuối và điện năng tiêu thụ.
      tags: [Sessions]
      security:
        - oauth2ClientCredentials: [sessions.read]
        - oauth2AuthorizationCode: [sessions.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
      responses:
        '200':
          description: Chi tiết phiên sạc.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/SessionResponse'
              examples:
                completed:
                  summary: Phiên đã kết thúc
                  value:
                    data:
                      sessionId: ses_01J8XK2QW3
                      bookingId: bkg_01J8XJ9PQR
                      connectorId: cnn_01J8XH3M4K01
                      status: COMPLETED
                      startedAt: '2026-08-02T01:02:00Z'
                      endedAt: '2026-08-02T01:58:47Z'
                      meterStartWh: 1284500
                      meterStopWh: 1362850
                      energyKwh: 78.350
                      stopReason: LOCAL
                    meta: {}
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  # ---------------------------------------------------------------- Payments
  /payments:
    get:
      operationId: listPayments
      summary: Danh sách giao dịch thanh toán
      description: Trả về giao dịch thanh toán có phân trang, phục vụ tra cứu và đối soát.
      tags: [Payments]
      security:
        - oauth2ClientCredentials: [payments.read]
        - oauth2AuthorizationCode: [payments.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/Limit'
        - $ref: '#/components/parameters/Cursor'
        - name: bookingId
          in: query
          description: Lọc theo booking.
          required: false
          schema:
            type: string
            pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
        - name: status
          in: query
          description: Lọc theo trạng thái thanh toán.
          required: false
          schema:
            $ref: '#/components/schemas/PaymentStatus'
      responses:
        '200':
          description: Danh sách giao dịch.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/PaymentListResponse'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /payments/{paymentId}:
    parameters:
      - $ref: '#/components/parameters/PaymentId'
    get:
      operationId: getPayment
      summary: Chi tiết giao dịch thanh toán
      description: Trả về chi tiết giao dịch, gồm số tiền đã hold, đã capture và tham chiếu phía PSP.
      tags: [Payments]
      security:
        - oauth2ClientCredentials: [payments.read]
        - oauth2AuthorizationCode: [payments.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
      responses:
        '200':
          description: Chi tiết giao dịch.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/PaymentResponse'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /payments/{paymentId}/refunds:
    parameters:
      - $ref: '#/components/parameters/PaymentId'
    post:
      operationId: createRefund
      summary: Hoàn tiền một phần hoặc toàn bộ
      description: |
        Tạo yêu cầu hoàn tiền cho giao dịch đã capture. Dùng khi xử lý khiếu nại hoặc khi
        trụ sạc gặp sự cố giữa phiên.

        Bắt buộc có `Idempotency-Key`. Tổng các lần hoàn không được vượt số tiền đã capture.
        Việc hoàn tiền được xử lý **bất đồng bộ** qua queue; kết quả cuối về qua webhook từ PSP.
      tags: [Payments]
      security:
        - oauth2ClientCredentials: [payments.write]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/IdempotencyKeyRequired'
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/CreateRefundRequest'
            examples:
              partial:
                summary: Hoàn một phần do trụ hỏng giữa phiên
                value:
                  amount:
                    value: 50000
                    currency: VND
                  reason: STATION_FAULT
                  note: Trụ ngắt giữa phiên sạc
      responses:
        '202':
          description: Đã tiếp nhận yêu cầu hoàn tiền.
          headers:
            Location:
              description: URI theo dõi trạng thái hoàn tiền.
              schema:
                type: string
                format: uri-reference
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/RefundResponse'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '409':
          $ref: '#/components/responses/Conflict'
        '422':
          description: |
            Không hợp lệ về nghiệp vụ — ví dụ `EVC-PAY-422-REFUND_EXCEEDS_CAPTURE`
            khi tổng hoàn vượt số đã thu.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ErrorResponse'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'

  # ---------------------------------------------------------------- Invoices
  /invoices:
    get:
      operationId: listInvoices
      summary: Danh sách hóa đơn điện tử
      description: Trả về hóa đơn đã phát hành qua đối tác, có phân trang và lọc.
      tags: [Invoices]
      security:
        - oauth2ClientCredentials: [invoices.read]
        - oauth2AuthorizationCode: [invoices.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/Limit'
        - $ref: '#/components/parameters/Cursor'
        - name: bookingId
          in: query
          description: Lọc theo booking.
          required: false
          schema:
            type: string
            pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
        - name: status
          in: query
          description: Lọc theo trạng thái hóa đơn.
          required: false
          schema:
            $ref: '#/components/schemas/InvoiceStatus'
      responses:
        '200':
          description: Danh sách hóa đơn.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/InvoiceListResponse'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /invoices/{invoiceId}:
    parameters:
      - $ref: '#/components/parameters/InvoiceId'
    get:
      operationId: getInvoice
      summary: Chi tiết hóa đơn điện tử
      description: |
        Trả về chi tiết hóa đơn gồm mã cơ quan thuế (`cqtCode`) và liên kết tải bản PDF.
        Hóa đơn đang chờ phát hành sẽ có `status: PENDING` và `cqtCode: null`.
      tags: [Invoices]
      security:
        - oauth2ClientCredentials: [invoices.read]
        - oauth2AuthorizationCode: [invoices.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
      responses:
        '200':
          description: Chi tiết hóa đơn.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/InvoiceResponse'
              examples:
                issued:
                  summary: Hóa đơn đã có mã CQT
                  value:
                    data:
                      invoiceId: inv_01J8XM5T7Y
                      bookingId: bkg_01J8XJ9PQR
                      paymentId: pay_01J8XL4RS6
                      serial: C26TAA
                      number: '00001284'
                      cqtCode: M1-26-ABCDE1234567890
                      totalAmount:
                        value: 627264
                        currency: VND
                      vatRate: 8
                      status: ISSUED
                      pdfUrl: https://einvoice.example/pdf/M1-26-ABCDE1234567890
                      issuedAt: '2026-08-02T02:05:12Z'
                    meta: {}
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  # -------------------------------------------------------------- WorkOrders
  /work-orders:
    get:
      operationId: listWorkOrders
      summary: Danh sách lệnh bảo trì
      description: Trả về work order gửi tới đơn vị bảo trì, có phân trang và lọc.
      tags: [WorkOrders]
      security:
        - oauth2ClientCredentials: [workorders.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/Limit'
        - $ref: '#/components/parameters/Cursor'
        - name: status
          in: query
          description: Lọc theo trạng thái work order.
          required: false
          explode: false
          schema:
            type: array
            items:
              $ref: '#/components/schemas/WorkOrderStatus'
        - name: severity
          in: query
          description: Lọc theo mức nghiêm trọng.
          required: false
          schema:
            $ref: '#/components/schemas/Severity'
        - name: stationId
          in: query
          description: Lọc theo trạm.
          required: false
          schema:
            type: string
            pattern: '^stn_[0-9A-HJKMNP-TV-Z]{10}$'
        - name: overdue
          in: query
          description: Chỉ lấy work order đã quá hạn SLA.
          required: false
          schema:
            type: boolean
      responses:
        '200':
          description: Danh sách work order.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/WorkOrderListResponse'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'
    post:
      operationId: createWorkOrder
      summary: Tạo lệnh bảo trì thủ công
      description: |
        Tạo work order do vận hành viên chủ động lập (ví dụ bảo trì định kỳ), bên cạnh
        luồng tự động sinh từ sự kiện `station.fault.detected`.

        Việc gửi tới đối tác bảo trì diễn ra **bất đồng bộ**; theo dõi qua `GET /work-orders/{id}`.
      tags: [WorkOrders]
      security:
        - oauth2ClientCredentials: [workorders.write]
      parameters:
        - $ref: '#/components/parameters/RequestId'
        - $ref: '#/components/parameters/IdempotencyKeyRequired'
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/CreateWorkOrderRequest'
            examples:
              preventive:
                summary: Bảo trì định kỳ
                value:
                  connectorId: cnn_01J8XH3M4K02
                  severity: LOW
                  errorCode: OtherError
                  description: Bảo trì định kỳ quý III, kiểm tra cáp và tiếp địa.
      responses:
        '202':
          description: Đã tiếp nhận; đang gửi tới đối tác bảo trì.
          headers:
            Location:
              description: URI của work order vừa tạo.
              schema:
                type: string
                format: uri-reference
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/WorkOrderResponse'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '409':
          $ref: '#/components/responses/Conflict'
        '422':
          $ref: '#/components/responses/UnprocessableEntity'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /work-orders/{workOrderId}:
    parameters:
      - $ref: '#/components/parameters/WorkOrderId'
    get:
      operationId: getWorkOrder
      summary: Chi tiết lệnh bảo trì
      description: Trả về work order kèm mã ticket phía đối tác, hạn SLA và lịch sử trạng thái.
      tags: [WorkOrders]
      security:
        - oauth2ClientCredentials: [workorders.read]
      parameters:
        - $ref: '#/components/parameters/RequestId'
      responses:
        '200':
          description: Chi tiết work order.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/WorkOrderResponse'
              examples:
                inProgress:
                  summary: Kỹ thuật viên đang xử lý
                  value:
                    data:
                      workOrderId: wko_01J8XN8V2Z
                      stationId: stn_01J8XH3M4K
                      connectorId: cnn_01J8XH3M4K01
                      severity: CRITICAL
                      errorCode: OverCurrentFailure
                      description: Trụ báo quá dòng, tự ngắt.
                      status: IN_PROGRESS
                      vendorTicketId: VND-2026-08-0042
                      slaDueAt: '2026-08-02T06:00:00Z'
                      rootCause: null
                      createdAt: '2026-08-02T02:00:00Z'
                      updatedAt: '2026-08-02T03:12:00Z'
                    meta:
                      history:
                        - status: CREATED
                          at: '2026-08-02T02:00:00Z'
                        - status: DISPATCHED
                          at: '2026-08-02T02:00:04Z'
                        - status: ACCEPTED
                          at: '2026-08-02T02:06:00Z'
                        - status: EN_ROUTE
                          at: '2026-08-02T02:40:00Z'
                        - status: IN_PROGRESS
                          at: '2026-08-02T03:12:00Z'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  # ---------------------------------------------------------------- Webhooks
  /webhooks/partners/psp:
    post:
      operationId: receivePspWebhook
      summary: Nhận callback từ đối tác thanh toán
      description: |
        Điểm nhận sự kiện từ PSP: `payment.authorized`, `payment.captured`, `payment.failed`,
        `refund.completed`.

        **Xác thực**: không dùng OAuth2. Request phải mang header `X-Signature` chứa
        HMAC-SHA256 của `timestamp + "." + rawBody` bằng shared secret, cùng `X-Timestamp`
        nằm trong cửa sổ ±5 phút. Chi tiết tại `docs/05-bao-mat.md`.

        **Idempotency**: `eventId` được lưu 7 ngày. Sự kiện trùng vẫn trả `200` và bị bỏ qua.

        **Hợp đồng xử lý**: endpoint chỉ xác thực rồi đẩy vào queue và trả `200` trong
        vòng 2 giây. Mọi xử lý nặng làm bất đồng bộ.
      tags: [Webhooks]
      security:
        - hmacSignature: []
      parameters:
        - $ref: '#/components/parameters/SignatureHeader'
        - $ref: '#/components/parameters/TimestampHeader'
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/PspWebhookEvent'
            examples:
              authorized:
                summary: Xác nhận giữ tiền thành công
                value:
                  eventId: evt_01J8XJA1B2C3
                  eventType: payment.authorized
                  occurredAt: '2026-08-01T09:20:35Z'
                  data:
                    authId: auth_5f2c9a1b
                    merchantRefId: bkg_01J8XJ9PQR
                    amount:
                      value: 627264
                      currency: VND
                    status: AUTHORIZED
      responses:
        '200':
          description: Đã nhận. Trả về ngay cả khi sự kiện trùng lặp.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/WebhookAck'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          description: Chữ ký HMAC không hợp lệ hoặc timestamp ngoài cửa sổ cho phép.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ErrorResponse'
        '422':
          $ref: '#/components/responses/UnprocessableEntity'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /webhooks/partners/einvoice:
    post:
      operationId: receiveEinvoiceWebhook
      summary: Nhận callback từ đối tác hóa đơn điện tử
      description: |
        Nhận kết quả phát hành hóa đơn: `invoice.issued` (kèm mã CQT) hoặc `invoice.rejected`
        (kèm lý do từ cơ quan thuế).

        Xác thực và chống trùng giống endpoint PSP.
      tags: [Webhooks]
      security:
        - hmacSignature: []
      parameters:
        - $ref: '#/components/parameters/SignatureHeader'
        - $ref: '#/components/parameters/TimestampHeader'
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/EinvoiceWebhookEvent'
            examples:
              issued:
                summary: Hóa đơn được cấp mã
                value:
                  eventId: evt_01J8XM5T8D4E
                  eventType: invoice.issued
                  occurredAt: '2026-08-02T02:05:12Z'
                  data:
                    requestId: bkg_01J8XJ9PQR
                    invoiceSerial: C26TAA
                    invoiceNumber: '00001284'
                    cqtCode: M1-26-ABCDE1234567890
                    pdfUrl: https://einvoice.example/pdf/M1-26-ABCDE1234567890
      responses:
        '200':
          description: Đã nhận.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/WebhookAck'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          description: Chữ ký HMAC không hợp lệ.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ErrorResponse'
        '422':
          $ref: '#/components/responses/UnprocessableEntity'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  /webhooks/partners/maintenance:
    post:
      operationId: receiveMaintenanceWebhook
      summary: Nhận callback từ đơn vị bảo trì
      description: |
        Nhận cập nhật tiến độ work order: `ACCEPTED`, `EN_ROUTE`, `IN_PROGRESS`,
        `COMPLETED`, `ESCALATED`.

        Sự kiện đến **không đảm bảo đúng thứ tự**. Consumer so sánh `occurredAt` và chỉ áp
        dụng bản cập nhật mới hơn bản đã ghi nhận (last-write-wins theo thời điểm sự kiện).
      tags: [Webhooks]
      security:
        - hmacSignature: []
      parameters:
        - $ref: '#/components/parameters/SignatureHeader'
        - $ref: '#/components/parameters/TimestampHeader'
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/MaintenanceWebhookEvent'
            examples:
              completed:
                summary: Hoàn tất sửa chữa
                value:
                  eventId: evt_01J8XN9W3F5G
                  eventType: workorder.status_changed
                  occurredAt: '2026-08-02T04:48:00Z'
                  data:
                    vendorTicketId: VND-2026-08-0042
                    externalRef: wko_01J8XN8V2Z
                    status: COMPLETED
                    technician: Nguyen Van A
                    rootCause: Contactor DC bị dính tiếp điểm
                    partsReplaced:
                      - DC contactor 200A
      responses:
        '200':
          description: Đã nhận.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/WebhookAck'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          description: Chữ ký HMAC không hợp lệ.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ErrorResponse'
        '422':
          $ref: '#/components/responses/UnprocessableEntity'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalError'

  # ------------------------------------------------------------------ System
  /health:
    get:
      operationId: getHealth
      summary: Health check
      description: |
        Trả về tình trạng service và các phụ thuộc. Dùng cho Kubernetes readiness probe
        và dashboard vận hành.

        Trạng thái `degraded` nghĩa là service vẫn phục vụ được nhưng có phụ thuộc
        không thiết yếu đang lỗi (ví dụ circuit breaker của đối tác hóa đơn đang mở).
      tags: [System]
      security: []
      responses:
        '200':
          description: Service hoạt động bình thường hoặc suy giảm một phần.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/HealthResponse'
              examples:
                degraded:
                  summary: Circuit breaker hóa đơn đang mở
                  value:
                    status: degraded
                    version: 1.0.0
                    checks:
                      - name: postgres
                        status: up
                        latencyMs: 3
                      - name: rabbitmq
                        status: up
                        latencyMs: 5
                      - name: redis
                        status: up
                        latencyMs: 1
                      - name: partner.einvoice
                        status: circuit_open
                        latencyMs: null
        '503':
          description: Service không sẵn sàng phục vụ.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/HealthResponse'

components:

  # ---------------------------------------------------------- Security schemes
  securitySchemes:
    oauth2ClientCredentials:
      type: oauth2
      description: |
        OAuth2 **client credentials** cho giao tiếp service-to-service. Token do Keycloak cấp.
        Kong xác thực chữ ký JWT qua JWKS trước khi chuyển tiếp request vào trong.
      flows:
        clientCredentials:
          tokenUrl: https://idp.evcharge.example/realms/evcharge/protocol/openid-connect/token
          refreshUrl: https://idp.evcharge.example/realms/evcharge/protocol/openid-connect/token
          scopes:
            stations.read: Đọc dữ liệu trạm và connector
            stations.write: Quản trị trạm và connector
            bookings.read: Đọc booking
            bookings.write: Tạo, sửa, hủy booking
            bookings.admin: Xem booking của mọi tài xế
            sessions.read: Đọc phiên sạc
            payments.read: Đọc giao dịch thanh toán
            payments.write: Tạo hoàn tiền và thao tác thanh toán
            invoices.read: Đọc hóa đơn
            invoices.write: Yêu cầu phát hành hóa đơn
            workorders.read: Đọc lệnh bảo trì
            workorders.write: Tạo và điều phối lệnh bảo trì
    oauth2AuthorizationCode:
      type: oauth2
      description: |
        OIDC **Authorization Code + PKCE** cho ứng dụng tài xế. Token chứa `sub` là `driverId`;
        các endpoint tự giới hạn phạm vi dữ liệu về đúng tài xế đó.
      flows:
        authorizationCode:
          authorizationUrl: https://idp.evcharge.example/realms/evcharge/protocol/openid-connect/auth
          tokenUrl: https://idp.evcharge.example/realms/evcharge/protocol/openid-connect/token
          refreshUrl: https://idp.evcharge.example/realms/evcharge/protocol/openid-connect/token
          scopes:
            openid: Định danh OIDC
            profile: Thông tin hồ sơ cơ bản
            stations.read: Đọc dữ liệu trạm và connector
            bookings.read: Đọc booking của chính mình
            bookings.write: Tạo, sửa, hủy booking của chính mình
            sessions.read: Đọc phiên sạc của chính mình
            payments.read: Đọc giao dịch của chính mình
            invoices.read: Đọc hóa đơn của chính mình
    hmacSignature:
      type: apiKey
      in: header
      name: X-Signature
      description: |
        Chữ ký HMAC-SHA256 dạng hex của chuỗi `{X-Timestamp}.{rawBody}` ký bằng shared secret
        cấp riêng cho từng đối tác. **Chỉ dùng cho endpoint webhook**, không dùng cho API thường.

  # ---------------------------------------------------------------- Parameters
  parameters:
    RequestId:
      name: X-Request-Id
      in: header
      required: false
      description: |
        Mã tương quan do client sinh. Nếu không gửi, Kong sẽ tự sinh. Giá trị này được
        trả lại trong phản hồi và xuất hiện trong toàn bộ log/trace của request.
      schema:
        type: string
        format: uuid
      example: 8f3a2b1c-4d5e-6f70-8192-a3b4c5d6e7f8
    IdempotencyKeyRequired:
      name: Idempotency-Key
      in: header
      required: true
      description: |
        UUID v4 do client sinh, **giữ nguyên qua mọi lần retry** của cùng một ý định nghiệp vụ.
        Kết quả được lưu 24 giờ. Gửi lại cùng key và cùng body sẽ nhận lại phản hồi cũ;
        cùng key nhưng khác body sẽ bị từ chối với `422`.
      schema:
        type: string
        format: uuid
      example: b7c2f1a0-5d3e-4a91-8f2c-1e0d9b8a7c6d
    IfMatchRequired:
      name: If-Match
      in: header
      required: true
      description: |
        Giá trị `ETag` lấy từ lần `GET` gần nhất. Dùng để kiểm soát đồng thời lạc quan
        (optimistic locking). Không khớp sẽ trả `412`; không gửi sẽ trả `428`.
      schema:
        type: string
      example: '"3"'
    Limit:
      name: limit
      in: query
      required: false
      description: Số bản ghi tối đa mỗi trang.
      schema:
        type: integer
        minimum: 1
        maximum: 100
        default: 20
    Cursor:
      name: cursor
      in: query
      required: false
      description: |
        Con trỏ trang tiếp theo, lấy từ `meta.nextCursor` của phản hồi trước.
        Giá trị là chuỗi mờ (opaque) — client không được tự sinh hay diễn giải.
      schema:
        type: string
        maxLength: 512
      example: eyJvIjoyMH0
    SignatureHeader:
      name: X-Signature
      in: header
      required: true
      description: HMAC-SHA256 hex của `{X-Timestamp}.{rawBody}`.
      schema:
        type: string
        pattern: '^[a-f0-9]{64}$'
    TimestampHeader:
      name: X-Timestamp
      in: header
      required: true
      description: Thời điểm đối tác ký request (Unix epoch giây). Phải nằm trong ±300 giây so với giờ server.
      schema:
        type: integer
        format: int64
      example: 1785574835
    StationId:
      name: stationId
      in: path
      required: true
      description: Mã trạm sạc.
      schema:
        type: string
        pattern: '^stn_[0-9A-HJKMNP-TV-Z]{10}$'
      example: stn_01J8XH3M4K
    BookingId:
      name: bookingId
      in: path
      required: true
      description: Mã booking.
      schema:
        type: string
        pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
      example: bkg_01J8XJ9PQR
    SessionId:
      name: sessionId
      in: path
      required: true
      description: Mã phiên sạc.
      schema:
        type: string
        pattern: '^ses_[0-9A-HJKMNP-TV-Z]{10}$'
      example: ses_01J8XK2QW3
    PaymentId:
      name: paymentId
      in: path
      required: true
      description: Mã giao dịch thanh toán.
      schema:
        type: string
        pattern: '^pay_[0-9A-HJKMNP-TV-Z]{10}$'
      example: pay_01J8XL4RS6
    InvoiceId:
      name: invoiceId
      in: path
      required: true
      description: Mã hóa đơn.
      schema:
        type: string
        pattern: '^inv_[0-9A-HJKMNP-TV-Z]{10}$'
      example: inv_01J8XM5T7Y
    WorkOrderId:
      name: workOrderId
      in: path
      required: true
      description: Mã lệnh bảo trì.
      schema:
        type: string
        pattern: '^wko_[0-9A-HJKMNP-TV-Z]{10}$'
      example: wko_01J8XN8V2Z

  # ------------------------------------------------------------------ Headers
  headers:
    ETag:
      description: Phiên bản hiện tại của tài nguyên, dùng cho `If-Match`.
      schema:
        type: string
      example: '"3"'
    RetryAfter:
      description: Số giây client nên chờ trước khi thử lại.
      schema:
        type: integer
        minimum: 0
      example: 60
    RateLimitLimit:
      description: Hạn mức request trong cửa sổ hiện tại.
      schema:
        type: integer
      example: 600
    RateLimitRemaining:
      description: Số request còn lại trong cửa sổ hiện tại.
      schema:
        type: integer
      example: 597
    RateLimitReset:
      description: Số giây còn lại tới khi cửa sổ hạn mức được đặt lại.
      schema:
        type: integer
      example: 42
    XRequestId:
      description: Mã tương quan của request, khớp với header cùng tên khi gửi lên.
      schema:
        type: string
      example: 8f3a2b1c-4d5e-6f70-8192-a3b4c5d6e7f8

  # ---------------------------------------------------------------- Responses
  responses:
    BadRequest:
      description: Request sai cú pháp hoặc tham số không hợp lệ.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            validation:
              summary: Thiếu tham số bắt buộc
              value:
                error:
                  code: EVC-CMN-400-VALIDATION_FAILED
                  message: Request không hợp lệ.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details:
                    - field: from
                      issue: REQUIRED
                      message: Trường bắt buộc.
    Unauthorized:
      description: Thiếu token, token hết hạn hoặc chữ ký không hợp lệ.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            missingToken:
              summary: Không có bearer token
              value:
                error:
                  code: EVC-CMN-401-UNAUTHENTICATED
                  message: Thiếu hoặc sai access token.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details: []
    Forbidden:
      description: Token hợp lệ nhưng thiếu scope hoặc không có quyền trên tài nguyên.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            missingScope:
              summary: Thiếu scope
              value:
                error:
                  code: EVC-CMN-403-INSUFFICIENT_SCOPE
                  message: Token không có scope cần thiết cho thao tác này.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details:
                    - field: scope
                      issue: MISSING
                      message: Cần scope bookings.write.
    NotFound:
      description: Tài nguyên không tồn tại hoặc không thuộc phạm vi truy cập của token.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            notFound:
              summary: Không tìm thấy booking
              value:
                error:
                  code: EVC-CMN-404-RESOURCE_NOT_FOUND
                  message: Không tìm thấy tài nguyên.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details: []
    Conflict:
      description: Trạng thái tài nguyên không cho phép thao tác này.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
    PreconditionFailed:
      description: Giá trị `If-Match` không khớp — tài nguyên đã bị thay đổi bởi request khác.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            staleEtag:
              summary: ETag cũ
              value:
                error:
                  code: EVC-CMN-412-PRECONDITION_FAILED
                  message: Tài nguyên đã thay đổi. Hãy tải lại và thử lại.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details: []
    PreconditionRequired:
      description: Thao tác này bắt buộc có header `If-Match`.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
    UnprocessableEntity:
      description: |
        Cú pháp đúng nhưng vi phạm quy tắc nghiệp vụ — ví dụ khung giờ không chia hết 30 phút,
        vượt giới hạn 3 booking đồng thời, hoặc `Idempotency-Key` bị tái sử dụng với body khác.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            idempotencyReuse:
              summary: Dùng lại Idempotency-Key với body khác
              value:
                error:
                  code: EVC-CMN-422-IDEMPOTENCY_KEY_REUSED
                  message: Idempotency-Key đã được dùng với nội dung request khác.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details: []
            businessRule:
              summary: Vượt giới hạn booking đồng thời
              value:
                error:
                  code: EVC-BOOK-422-MAX_ACTIVE_BOOKINGS
                  message: Tài xế đã đạt giới hạn 3 booking đang hoạt động.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details: []
    TooManyRequests:
      description: Vượt hạn mức request. Kong trả về header `Retry-After`.
      headers:
        Retry-After:
          $ref: '#/components/headers/RetryAfter'
        RateLimit-Limit:
          $ref: '#/components/headers/RateLimitLimit'
        RateLimit-Remaining:
          $ref: '#/components/headers/RateLimitRemaining'
        RateLimit-Reset:
          $ref: '#/components/headers/RateLimitReset'
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            rateLimited:
              summary: Vượt hạn mức
              value:
                error:
                  code: EVC-CMN-429-RATE_LIMITED
                  message: Vượt quá hạn mức request. Vui lòng thử lại sau.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details: []
    InternalError:
      description: |
        Lỗi không mong đợi phía server. Phản hồi **không bao giờ** chứa stack trace hay
        thông tin nội bộ; dùng `traceId` để tra cứu trong Jaeger/log.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            internal:
              summary: Lỗi nội bộ
              value:
                error:
                  code: EVC-CMN-500-INTERNAL_ERROR
                  message: Đã xảy ra lỗi không mong đợi. Vui lòng thử lại sau.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details: []
    ServiceUnavailable:
      description: |
        Phụ thuộc bên ngoài không sẵn sàng hoặc circuit breaker đang mở.
        Client nên thử lại sau khoảng thời gian trong `Retry-After`.
      headers:
        Retry-After:
          $ref: '#/components/headers/RetryAfter'
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'
          examples:
            circuitOpen:
              summary: Circuit breaker EVNAPI đang mở
              value:
                error:
                  code: EVC-GRID-503-UPSTREAM_UNAVAILABLE
                  message: Hệ thống lưới điện tạm thời không phản hồi. Vui lòng thử lại sau.
                  traceId: 4bf92f3577b34da6a3ce929d0e0e4736
                  timestamp: '2026-08-01T09:20:31Z'
                  details: []
    GatewayTimeout:
      description: Đối tác không phản hồi trong thời gian chờ cho phép.
      headers:
        Retry-After:
          $ref: '#/components/headers/RetryAfter'
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/ErrorResponse'

  # ------------------------------------------------------------------ Schemas
  schemas:

    # --- Kiểu dùng chung -------------------------------------------------
    Money:
      type: object
      description: |
        Số tiền. Với `VND`, `value` là **số nguyên đồng** (exponent 0) — không nhân 100.
      required: [value, currency]
      properties:
        value:
          type: integer
          format: int64
          minimum: 0
          description: Giá trị theo đơn vị nhỏ nhất của loại tiền. VND có exponent 0.
          example: 627264
        currency:
          type: string
          description: Mã tiền tệ ISO-4217.
          enum: [VND]
          example: VND
      additionalProperties: false

    GeoPoint:
      type: object
      description: Tọa độ địa lý WGS-84.
      required: [lat, lng]
      properties:
        lat:
          type: number
          format: double
          minimum: -90
          maximum: 90
          example: 21.030653
        lng:
          type: number
          format: double
          minimum: -180
          maximum: 180
          example: 105.782960
      additionalProperties: false

    PageMeta:
      type: object
      description: Thông tin phân trang cursor-based.
      required: [limit, hasMore]
      properties:
        limit:
          type: integer
          description: Số bản ghi tối đa đã yêu cầu.
          example: 20
        nextCursor:
          type: string
          nullable: true
          description: Con trỏ cho trang kế tiếp. `null` khi đã hết dữ liệu.
          example: eyJvIjoyMH0
        hasMore:
          type: boolean
          description: Còn dữ liệu ở trang sau hay không.
          example: true
      additionalProperties: false

    ErrorDetail:
      type: object
      description: Một vấn đề cụ thể trong request. Không chứa thông tin nhạy cảm.
      required: [issue, message]
      properties:
        field:
          type: string
          description: Đường dẫn tới trường gây lỗi (JSON pointer rút gọn).
          example: slotStart
        issue:
          type: string
          description: Mã vấn đề dạng máy đọc được.
          example: REQUIRED
        message:
          type: string
          description: Mô tả cho người đọc.
          example: Trường bắt buộc.
      additionalProperties: false

    Error:
      type: object
      description: Thân lỗi thống nhất cho toàn bộ API.
      required: [code, message, traceId, timestamp]
      properties:
        code:
          type: string
          description: |
            Mã lỗi có cấu trúc `EVC-{MIỀN}-{HTTP}-{LÝ_DO}`. Ổn định qua các phiên bản,
            dùng làm khóa để client xử lý theo nhánh.
          pattern: '^EVC-[A-Z]{3,5}-[0-9]{3}-[A-Z_]+$'
          example: EVC-GRID-409-CAPACITY_UNAVAILABLE
        message:
          type: string
          description: Thông điệp cho người dùng cuối. Không lộ chi tiết nội bộ.
          example: Lưới điện không đủ công suất cho khung giờ đã chọn.
        traceId:
          type: string
          description: Trace ID W3C, dùng tra cứu trong Jaeger và log tập trung.
          example: 4bf92f3577b34da6a3ce929d0e0e4736
        timestamp:
          type: string
          format: date-time
          description: Thời điểm phát sinh lỗi (UTC).
          example: '2026-08-01T09:20:31Z'
        details:
          type: array
          description: Danh sách vấn đề cụ thể. Mảng rỗng khi không có chi tiết bổ sung.
          items:
            $ref: '#/components/schemas/ErrorDetail'
      additionalProperties: false

    ErrorResponse:
      type: object
      description: Bọc ngoài thống nhất cho mọi phản hồi lỗi.
      required: [error]
      properties:
        error:
          $ref: '#/components/schemas/Error'
      additionalProperties: false

    # --- Enum ------------------------------------------------------------
    StationStatus:
      type: string
      description: Trạng thái vận hành của trạm.
      enum: [ACTIVE, INACTIVE, MAINTENANCE]
      example: ACTIVE

    ConnectorType:
      type: string
      description: Chuẩn đầu sạc.
      enum: [CCS2, CHADEMO, AC_TYPE_2, GBT]
      example: CCS2

    ConnectorStatus:
      type: string
      description: Trạng thái tức thời của connector, đồng bộ từ OCPP.
      enum: [AVAILABLE, RESERVED, OCCUPIED, OUT_OF_SERVICE, UNKNOWN]
      example: AVAILABLE

    BookingStatus:
      type: string
      description: |
        Trạng thái booking. Các trạng thái trung gian `CAPACITY_HELD` và `PAYMENT_HELD`
        phản ánh tiến độ saga với đối tác.
      enum:
        - PENDING
        - CAPACITY_HELD
        - PAYMENT_HELD
        - CONFIRMED
        - IN_PROGRESS
        - COMPLETED
        - CANCELLED
        - REJECTED
        - NO_SHOW
        - FAILED
        - PAYMENT_FAILED
      example: CONFIRMED

    SagaState:
      type: string
      description: Trạng thái nội bộ của saga đặt lịch, hiển thị trong `meta` để hỗ trợ chẩn đoán.
      enum:
        - AWAITING_CAPACITY
        - AWAITING_PAYMENT
        - COMPLETED
        - COMPENSATING
        - COMPENSATED
        - FAILED
      example: COMPLETED

    SessionStatus:
      type: string
      description: Trạng thái phiên sạc.
      enum: [ACTIVE, COMPLETED, INTERRUPTED]
      example: COMPLETED

    PaymentStatus:
      type: string
      description: Trạng thái giao dịch thanh toán tại PSP.
      enum: [PENDING, AUTHORIZED, CAPTURED, PARTIALLY_REFUNDED, REFUNDED, VOIDED, FAILED]
      example: CAPTURED

    InvoiceStatus:
      type: string
      description: Trạng thái hóa đơn điện tử.
      enum: [PENDING, ISSUED, REJECTED, CANCELLED]
      example: ISSUED

    WorkOrderStatus:
      type: string
      description: Trạng thái lệnh bảo trì.
      enum:
        - CREATED
        - DISPATCHED
        - DISPATCH_FAILED
        - ACCEPTED
        - EN_ROUTE
        - IN_PROGRESS
        - ESCALATED
        - COMPLETED
      example: IN_PROGRESS

    Severity:
      type: string
      description: Mức nghiêm trọng của sự cố, quyết định SLA phía đối tác.
      enum: [CRITICAL, HIGH, MEDIUM, LOW]
      example: CRITICAL

    OcppErrorCode:
      type: string
      description: Mã lỗi theo chuẩn OCPP 1.6J do trụ sạc báo lên.
      enum:
        - ConnectorLockFailure
        - GroundFailure
        - HighTemperature
        - InternalError
        - OverCurrentFailure
        - OverVoltage
        - PowerMeterFailure
        - ReaderFailure
        - UnderVoltage
        - OtherError
      example: OverCurrentFailure

    CancellationReason:
      type: string
      description: Lý do hủy booking.
      enum: [DRIVER_REQUEST, STATION_FAULT, GRID_CONSTRAINT, PAYMENT_FAILED, NO_SHOW, OPERATOR_ACTION]
      example: DRIVER_REQUEST

    RefundReason:
      type: string
      description: Lý do hoàn tiền.
      enum: [STATION_FAULT, SESSION_INTERRUPTED, DUPLICATE_CHARGE, CUSTOMER_COMPLAINT, OPERATOR_ACTION]
      example: STATION_FAULT

    # --- Tài nguyên: Station ---------------------------------------------
    Station:
      type: object
      description: Trạm sạc — một địa điểm vật lý chứa nhiều connector.
      required: [stationId, name, address, city, geo, status, connectorCount, availableConnectors, createdAt]
      properties:
        stationId:
          type: string
          pattern: '^stn_[0-9A-HJKMNP-TV-Z]{10}$'
          example: stn_01J8XH3M4K
        name:
          type: string
          maxLength: 200
          example: EVCharge Cau Giay
        address:
          type: string
          maxLength: 500
          example: 15 Duy Tan, Cau Giay, Ha Noi
        city:
          type: string
          maxLength: 100
          example: Ha Noi
        geo:
          $ref: '#/components/schemas/GeoPoint'
        status:
          $ref: '#/components/schemas/StationStatus'
        connectorCount:
          type: integer
          minimum: 0
          description: Tổng số connector của trạm.
          example: 4
        availableConnectors:
          type: integer
          minimum: 0
          description: Số connector đang ở trạng thái `AVAILABLE`.
          example: 2
        distanceKm:
          type: number
          format: double
          nullable: true
          description: Khoảng cách tới điểm tìm kiếm. Chỉ có khi query dùng `nearLat`/`nearLng`.
          example: 2.4
        createdAt:
          type: string
          format: date-time
          example: '2026-01-15T03:00:00Z'
      additionalProperties: false

    StationDetail:
      allOf:
        - $ref: '#/components/schemas/Station'
        - type: object
          description: Trạm sạc kèm danh sách connector.
          required: [connectors]
          properties:
            connectors:
              type: array
              description: Các connector thuộc trạm.
              items:
                $ref: '#/components/schemas/Connector'

    Connector:
      type: object
      description: Một trụ/đầu sạc cụ thể trong trạm.
      required: [connectorId, stationId, type, maxPowerKw, status, pricePerKwh]
      properties:
        connectorId:
          type: string
          pattern: '^cnn_[0-9A-HJKMNP-TV-Z]{12}$'
          example: cnn_01J8XH3M4K01
        stationId:
          type: string
          pattern: '^stn_[0-9A-HJKMNP-TV-Z]{10}$'
          example: stn_01J8XH3M4K
        type:
          $ref: '#/components/schemas/ConnectorType'
        maxPowerKw:
          type: number
          format: double
          minimum: 0
          description: Công suất tối đa (kW).
          example: 120
        status:
          $ref: '#/components/schemas/ConnectorStatus'
        pricePerKwh:
          $ref: '#/components/schemas/Money'
        lastHeartbeatAt:
          type: string
          format: date-time
          nullable: true
          description: Lần cuối trụ gửi heartbeat OCPP.
          example: '2026-08-01T09:19:58Z'
      additionalProperties: false

    AvailabilitySlot:
      type: object
      description: Một khung giờ 30 phút còn trống trên một connector.
      required: [connectorId, slotStart, slotEnd, maxPowerKw, estimatedPriceVnd]
      properties:
        connectorId:
          type: string
          pattern: '^cnn_[0-9A-HJKMNP-TV-Z]{12}$'
          example: cnn_01J8XH3M4K01
        slotStart:
          type: string
          format: date-time
          example: '2026-08-02T01:00:00Z'
        slotEnd:
          type: string
          format: date-time
          example: '2026-08-02T01:30:00Z'
        maxPowerKw:
          type: number
          format: double
          example: 120
        estimatedPriceVnd:
          type: integer
          format: int64
          description: Giá ước tính cho slot này, tính theo công suất tối đa.
          example: 285120
      additionalProperties: false

    Availability:
      type: object
      description: Kết quả tra cứu khung giờ trống.
      required: [stationId, from, to, slots]
      properties:
        stationId:
          type: string
          pattern: '^stn_[0-9A-HJKMNP-TV-Z]{10}$'
        from:
          type: string
          format: date-time
        to:
          type: string
          format: date-time
        slots:
          type: array
          items:
            $ref: '#/components/schemas/AvailabilitySlot'
      additionalProperties: false

    # --- Tài nguyên: Booking ---------------------------------------------
    Booking:
      type: object
      description: |
        Một lượt đặt lịch sạc. `gridReservationId` và `paymentAuthId` là tham chiếu tới
        tài nguyên phía đối tác, được lưu lại để phục vụ bồi hoàn khi saga thất bại.
      required:
        - bookingId
        - driverId
        - stationId
        - connectorId
        - slotStart
        - slotEnd
        - status
        - estimatedAmount
        - version
        - createdAt
        - updatedAt
      properties:
        bookingId:
          type: string
          pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
          example: bkg_01J8XJ9PQR
        driverId:
          type: string
          pattern: '^drv_[0-9A-HJKMNP-TV-Z]{10}$'
          example: drv_01J8XG7B2C
        stationId:
          type: string
          pattern: '^stn_[0-9A-HJKMNP-TV-Z]{10}$'
          example: stn_01J8XH3M4K
        connectorId:
          type: string
          pattern: '^cnn_[0-9A-HJKMNP-TV-Z]{12}$'
          example: cnn_01J8XH3M4K01
        slotStart:
          type: string
          format: date-time
          example: '2026-08-02T01:00:00Z'
        slotEnd:
          type: string
          format: date-time
          example: '2026-08-02T02:00:00Z'
        status:
          $ref: '#/components/schemas/BookingStatus'
        estimatedAmount:
          $ref: '#/components/schemas/Money'
        gridReservationId:
          type: string
          nullable: true
          description: Mã giữ công suất phía EVNAPI. `null` khi chưa giữ được.
          example: grr_88213904
        paymentAuthId:
          type: string
          nullable: true
          description: Mã pre-authorization phía PSP. `null` khi chưa giữ tiền.
          example: auth_5f2c9a1b
        vehiclePlate:
          type: string
          nullable: true
          maxLength: 20
          description: Biển số xe, phục vụ đối chiếu tại trạm.
          example: 30K-123.45
        version:
          type: integer
          minimum: 1
          description: Số phiên bản để kiểm soát đồng thời; khớp với giá trị trong `ETag`.
          example: 3
        createdAt:
          type: string
          format: date-time
          example: '2026-08-01T09:20:31Z'
        updatedAt:
          type: string
          format: date-time
          example: '2026-08-01T09:20:36Z'
      additionalProperties: false

    CreateBookingRequest:
      type: object
      description: |
        Yêu cầu đặt lịch. `driverId` **không** nằm trong body — server lấy từ claim `sub`
        của access token, tránh việc client đặt lịch hộ người khác.
      required: [connectorId, slotStart, slotEnd, paymentToken]
      properties:
        connectorId:
          type: string
          pattern: '^cnn_[0-9A-HJKMNP-TV-Z]{12}$'
          description: Connector muốn đặt.
          example: cnn_01J8XH3M4K01
        slotStart:
          type: string
          format: date-time
          description: Bắt đầu khung giờ (UTC). Phải trùng mốc chia hết 30 phút.
          example: '2026-08-02T01:00:00Z'
        slotEnd:
          type: string
          format: date-time
          description: Kết thúc khung giờ (UTC). Tối thiểu 30 phút, tối đa 4 giờ sau `slotStart`.
          example: '2026-08-02T02:00:00Z'
        paymentToken:
          type: string
          description: |
            Token phương tiện thanh toán do PSP cấp. **Không bao giờ** truyền số thẻ thật
            qua API này.
          maxLength: 200
          example: tok_visa_4242_demo
        vehiclePlate:
          type: string
          maxLength: 20
          description: Biển số xe (tùy chọn).
          example: 30K-123.45
      additionalProperties: false

    UpdateBookingRequest:
      type: object
      description: |
        Cập nhật một phần booking. Chỉ gửi trường cần đổi. Gửi object rỗng sẽ bị từ chối `400`.
      minProperties: 1
      properties:
        slotStart:
          type: string
          format: date-time
          description: Khung giờ mới. Phải gửi kèm `slotEnd`.
          example: '2026-08-02T03:00:00Z'
        slotEnd:
          type: string
          format: date-time
          description: Kết thúc khung giờ mới. Phải gửi kèm `slotStart`.
          example: '2026-08-02T04:00:00Z'
        vehiclePlate:
          type: string
          maxLength: 20
          nullable: true
          example: 30K-678.90
      additionalProperties: false

    CancelBookingRequest:
      type: object
      description: Thông tin kèm theo khi hủy booking.
      properties:
        reason:
          $ref: '#/components/schemas/CancellationReason'
        note:
          type: string
          maxLength: 500
          description: Ghi chú tự do, lưu vào audit log.
          example: Bận việc đột xuất
      additionalProperties: false

    Cancellation:
      type: object
      description: Kết quả hủy booking, gồm phí hủy và số tiền được trả lại.
      required: [bookingId, status, cancelledAt]
      properties:
        bookingId:
          type: string
          pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
        status:
          $ref: '#/components/schemas/BookingStatus'
        reason:
          $ref: '#/components/schemas/CancellationReason'
        cancellationFee:
          $ref: '#/components/schemas/Money'
        refunded:
          $ref: '#/components/schemas/Money'
        cancelledAt:
          type: string
          format: date-time
          example: '2026-08-02T00:10:00Z'
      additionalProperties: false

    # --- Tài nguyên: Session ---------------------------------------------
    ChargingSession:
      type: object
      description: Phiên sạc thực tế, số liệu lấy từ công tơ của trụ qua OCPP.
      required: [sessionId, bookingId, connectorId, status, startedAt]
      properties:
        sessionId:
          type: string
          pattern: '^ses_[0-9A-HJKMNP-TV-Z]{10}$'
          example: ses_01J8XK2QW3
        bookingId:
          type: string
          pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
          example: bkg_01J8XJ9PQR
        connectorId:
          type: string
          pattern: '^cnn_[0-9A-HJKMNP-TV-Z]{12}$'
          example: cnn_01J8XH3M4K01
        status:
          $ref: '#/components/schemas/SessionStatus'
        startedAt:
          type: string
          format: date-time
          example: '2026-08-02T01:02:00Z'
        endedAt:
          type: string
          format: date-time
          nullable: true
          example: '2026-08-02T01:58:47Z'
        meterStartWh:
          type: integer
          format: int64
          description: Chỉ số công tơ lúc bắt đầu (Wh).
          example: 1284500
        meterStopWh:
          type: integer
          format: int64
          nullable: true
          description: Chỉ số công tơ lúc kết thúc (Wh).
          example: 1362850
        energyKwh:
          type: number
          format: double
          nullable: true
          description: Điện năng tiêu thụ (kWh), làm tròn 3 chữ số thập phân.
          example: 78.350
        stopReason:
          type: string
          nullable: true
          description: Lý do kết thúc phiên theo OCPP.
          enum: [LOCAL, REMOTE, EV_DISCONNECTED, POWER_LOSS, EMERGENCY_STOP, OTHER, null]
          example: LOCAL
      additionalProperties: false

    # --- Tài nguyên: Payment ---------------------------------------------
    Payment:
      type: object
      description: Giao dịch thanh toán tương ứng một booking.
      required: [paymentId, bookingId, status, amountAuthorized, createdAt]
      properties:
        paymentId:
          type: string
          pattern: '^pay_[0-9A-HJKMNP-TV-Z]{10}$'
          example: pay_01J8XL4RS6
        bookingId:
          type: string
          pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
          example: bkg_01J8XJ9PQR
        status:
          $ref: '#/components/schemas/PaymentStatus'
        amountAuthorized:
          $ref: '#/components/schemas/Money'
        amountCaptured:
          $ref: '#/components/schemas/Money'
        amountRefunded:
          $ref: '#/components/schemas/Money'
        authId:
          type: string
          nullable: true
          description: Mã pre-authorization phía PSP.
          example: auth_5f2c9a1b
        captureId:
          type: string
          nullable: true
          description: Mã capture phía PSP.
          example: cap_9d1e4c7a
        failureCode:
          type: string
          nullable: true
          description: Mã lỗi do PSP trả về khi giao dịch thất bại.
          example: INSUFFICIENT_FUNDS
        createdAt:
          type: string
          format: date-time
          example: '2026-08-01T09:20:34Z'
        updatedAt:
          type: string
          format: date-time
          example: '2026-08-02T02:00:11Z'
      additionalProperties: false

    CreateRefundRequest:
      type: object
      description: Yêu cầu hoàn tiền cho giao dịch đã capture.
      required: [amount, reason]
      properties:
        amount:
          $ref: '#/components/schemas/Money'
        reason:
          $ref: '#/components/schemas/RefundReason'
        note:
          type: string
          maxLength: 500
          example: Trụ ngắt giữa phiên sạc
      additionalProperties: false

    Refund:
      type: object
      description: Một lượt hoàn tiền.
      required: [refundId, paymentId, amount, status, createdAt]
      properties:
        refundId:
          type: string
          pattern: '^rfd_[0-9A-HJKMNP-TV-Z]{10}$'
          example: rfd_01J8XP1Q4R
        paymentId:
          type: string
          pattern: '^pay_[0-9A-HJKMNP-TV-Z]{10}$'
          example: pay_01J8XL4RS6
        amount:
          $ref: '#/components/schemas/Money'
        reason:
          $ref: '#/components/schemas/RefundReason'
        status:
          type: string
          enum: [PENDING, COMPLETED, FAILED]
          example: PENDING
        createdAt:
          type: string
          format: date-time
          example: '2026-08-02T05:00:00Z'
      additionalProperties: false

    # --- Tài nguyên: Invoice ---------------------------------------------
    Invoice:
      type: object
      description: Hóa đơn điện tử do đối tác phát hành, có mã cơ quan thuế.
      required: [invoiceId, bookingId, paymentId, status, totalAmount]
      properties:
        invoiceId:
          type: string
          pattern: '^inv_[0-9A-HJKMNP-TV-Z]{10}$'
          example: inv_01J8XM5T7Y
        bookingId:
          type: string
          pattern: '^bkg_[0-9A-HJKMNP-TV-Z]{10}$'
          example: bkg_01J8XJ9PQR
        paymentId:
          type: string
          pattern: '^pay_[0-9A-HJKMNP-TV-Z]{10}$'
          example: pay_01J8XL4RS6
        serial:
          type: string
          nullable: true
          description: Ký hiệu hóa đơn.
          example: C26TAA
        number:
          type: string
          nullable: true
          description: Số hóa đơn.
          example: '00001284'
        cqtCode:
          type: string
          nullable: true
          description: Mã cơ quan thuế. `null` khi hóa đơn chưa được cấp mã.
          example: M1-26-ABCDE1234567890
        totalAmount:
          $ref: '#/components/schemas/Money'
        vatRate:
          type: number
          format: double
          description: Thuế suất VAT áp dụng (%).
          example: 8
        status:
          $ref: '#/components/schemas/InvoiceStatus'
        rejectionReason:
          type: string
          nullable: true
          description: Lý do cơ quan thuế từ chối, nếu có.
          example: null
        pdfUrl:
          type: string
          format: uri
          nullable: true
          description: Liên kết tải bản PDF do đối tác cung cấp.
          example: https://einvoice.example/pdf/M1-26-ABCDE1234567890
        issuedAt:
          type: string
          format: date-time
          nullable: true
          example: '2026-08-02T02:05:12Z'
      additionalProperties: false

    # --- Tài nguyên: WorkOrder -------------------------------------------
    WorkOrder:
      type: object
      description: Lệnh bảo trì gửi tới đơn vị bảo trì bên ngoài.
      required: [workOrderId, stationId, connectorId, severity, errorCode, status, createdAt]
      properties:
        workOrderId:
          type: string
          pattern: '^wko_[0-9A-HJKMNP-TV-Z]{10}$'
          example: wko_01J8XN8V2Z
        stationId:
          type: string
          pattern: '^stn_[0-9A-HJKMNP-TV-Z]{10}$'
          example: stn_01J8XH3M4K
        connectorId:
          type: string
          pattern: '^cnn_[0-9A-HJKMNP-TV-Z]{12}$'
          example: cnn_01J8XH3M4K01
        severity:
          $ref: '#/components/schemas/Severity'
        errorCode:
          $ref: '#/components/schemas/OcppErrorCode'
        description:
          type: string
          maxLength: 1000
          example: Trụ báo quá dòng, tự ngắt.
        status:
          $ref: '#/components/schemas/WorkOrderStatus'
        vendorTicketId:
          type: string
          nullable: true
          description: Mã ticket phía đối tác bảo trì. `null` khi chưa gửi được.
          example: VND-2026-08-0042
        slaDueAt:
          type: string
          format: date-time
          nullable: true
          description: Hạn xử lý theo SLA do đối tác cam kết.
          example: '2026-08-02T06:00:00Z'
        rootCause:
          type: string
          nullable: true
          description: Nguyên nhân gốc do kỹ thuật viên ghi nhận khi hoàn tất.
          example: Contactor DC bị dính tiếp điểm
        createdAt:
          type: string
          format: date-time
          example: '2026-08-02T02:00:00Z'
        updatedAt:
          type: string
          format: date-time
          example: '2026-08-02T03:12:00Z'
      additionalProperties: false

    CreateWorkOrderRequest:
      type: object
      description: Yêu cầu tạo lệnh bảo trì thủ công.
      required: [connectorId, severity, errorCode, description]
      properties:
        connectorId:
          type: string
          pattern: '^cnn_[0-9A-HJKMNP-TV-Z]{12}$'
          example: cnn_01J8XH3M4K02
        severity:
          $ref: '#/components/schemas/Severity'
        errorCode:
          $ref: '#/components/schemas/OcppErrorCode'
        description:
          type: string
          maxLength: 1000
          example: Bảo trì định kỳ quý III, kiểm tra cáp và tiếp địa.
      additionalProperties: false

    WorkOrderHistoryEntry:
      type: object
      description: Một mốc thay đổi trạng thái của work order.
      required: [status, at]
      properties:
        status:
          $ref: '#/components/schemas/WorkOrderStatus'
        at:
          type: string
          format: date-time
          example: '2026-08-02T02:06:00Z'
      additionalProperties: false

    # --- Webhook ---------------------------------------------------------
    WebhookEventBase:
      type: object
      description: Phần khung chung của mọi sự kiện webhook từ đối tác.
      required: [eventId, eventType, occurredAt, data]
      properties:
        eventId:
          type: string
          maxLength: 100
          description: Mã sự kiện duy nhất phía đối tác. Dùng để chống xử lý trùng (lưu 7 ngày).
          example: evt_01J8XJA1B2C3
        eventType:
          type: string
          maxLength: 100
          description: Loại sự kiện.
          example: payment.authorized
        occurredAt:
          type: string
          format: date-time
          description: Thời điểm sự kiện phát sinh phía đối tác. Dùng để giải quyết sự kiện đến sai thứ tự.
          example: '2026-08-01T09:20:35Z'
        data:
          type: object
          description: Nội dung sự kiện, khác nhau theo từng đối tác.
          additionalProperties: true

    PspWebhookEvent:
      allOf:
        - $ref: '#/components/schemas/WebhookEventBase'
        - type: object
          description: Sự kiện từ đối tác thanh toán.
          properties:
            eventType:
              type: string
              enum:
                - payment.authorized
                - payment.captured
                - payment.failed
                - payment.voided
                - refund.completed
              example: payment.authorized

    EinvoiceWebhookEvent:
      allOf:
        - $ref: '#/components/schemas/WebhookEventBase'
        - type: object
          description: Sự kiện từ đối tác hóa đơn điện tử.
          properties:
            eventType:
              type: string
              enum:
                - invoice.issued
                - invoice.rejected
              example: invoice.issued

    MaintenanceWebhookEvent:
      allOf:
        - $ref: '#/components/schemas/WebhookEventBase'
        - type: object
          description: Sự kiện cập nhật tiến độ từ đơn vị bảo trì.
          properties:
            eventType:
              type: string
              enum:
                - workorder.status_changed
              example: workorder.status_changed

    WebhookAck:
      type: object
      description: |
        Phản hồi xác nhận đã nhận webhook. Luôn trả `200` kể cả khi sự kiện trùng lặp,
        để đối tác không retry vô ích.
      required: [received, eventId]
      properties:
        received:
          type: boolean
          example: true
        eventId:
          type: string
          example: evt_01J8XJA1B2C3
        duplicate:
          type: boolean
          description: Có giá trị `true` nếu sự kiện này đã được xử lý trước đó.
          example: false
      additionalProperties: false

    # --- Health ----------------------------------------------------------
    HealthCheckItem:
      type: object
      description: Kết quả kiểm tra một phụ thuộc.
      required: [name, status]
      properties:
        name:
          type: string
          example: postgres
        status:
          type: string
          enum: [up, down, degraded, circuit_open]
          example: up
        latencyMs:
          type: integer
          nullable: true
          description: Độ trễ đo được. `null` khi không gọi được (ví dụ circuit breaker đang mở).
          example: 3
      additionalProperties: false

    HealthResponse:
      type: object
      description: Tình trạng tổng thể của service và các phụ thuộc.
      required: [status, version, checks]
      properties:
        status:
          type: string
          enum: [ok, degraded, down]
          example: ok
        version:
          type: string
          example: 1.0.0
        checks:
          type: array
          items:
            $ref: '#/components/schemas/HealthCheckItem'
      additionalProperties: false

    # --- Envelope phản hồi ------------------------------------------------
    StationListResponse:
      type: object
      description: Danh sách trạm sạc có phân trang.
      required: [data, meta]
      properties:
        data:
          type: array
          items:
            $ref: '#/components/schemas/Station'
        meta:
          $ref: '#/components/schemas/PageMeta'
      additionalProperties: false

    StationDetailResponse:
      type: object
      description: Chi tiết một trạm sạc.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/StationDetail'
        meta:
          type: object
          description: Trường mở rộng; hiện để trống.
          additionalProperties: true
      additionalProperties: false

    ConnectorListResponse:
      type: object
      description: Danh sách connector của một trạm.
      required: [data]
      properties:
        data:
          type: array
          items:
            $ref: '#/components/schemas/Connector'
        meta:
          type: object
          description: Trường mở rộng; hiện để trống.
          additionalProperties: true
      additionalProperties: false

    AvailabilityResponse:
      type: object
      description: Kết quả tra cứu khung giờ trống.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/Availability'
        meta:
          type: object
          description: Thông tin bổ sung về cách tính khung giờ.
          properties:
            slotDurationMinutes:
              type: integer
              example: 30
            generatedAt:
              type: string
              format: date-time
              example: '2026-08-01T09:15:00Z'
          additionalProperties: true
      additionalProperties: false

    BookingResponse:
      type: object
      description: Một booking kèm trạng thái saga.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/Booking'
        meta:
          type: object
          description: Thông tin chẩn đoán về saga.
          properties:
            sagaState:
              $ref: '#/components/schemas/SagaState'
          additionalProperties: true
      additionalProperties: false

    BookingListResponse:
      type: object
      description: Danh sách booking có phân trang.
      required: [data, meta]
      properties:
        data:
          type: array
          items:
            $ref: '#/components/schemas/Booking'
        meta:
          $ref: '#/components/schemas/PageMeta'
      additionalProperties: false

    CancellationResponse:
      type: object
      description: Kết quả hủy booking.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/Cancellation'
        meta:
          type: object
          description: Trạng thái saga bồi hoàn.
          properties:
            compensationState:
              $ref: '#/components/schemas/SagaState'
          additionalProperties: true
      additionalProperties: false

    SessionResponse:
      type: object
      description: Chi tiết một phiên sạc.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/ChargingSession'
        meta:
          type: object
          description: Trường mở rộng; hiện để trống.
          additionalProperties: true
      additionalProperties: false

    SessionListResponse:
      type: object
      description: Danh sách phiên sạc có phân trang.
      required: [data, meta]
      properties:
        data:
          type: array
          items:
            $ref: '#/components/schemas/ChargingSession'
        meta:
          $ref: '#/components/schemas/PageMeta'
      additionalProperties: false

    PaymentResponse:
      type: object
      description: Chi tiết một giao dịch thanh toán.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/Payment'
        meta:
          type: object
          description: Trường mở rộng; hiện để trống.
          additionalProperties: true
      additionalProperties: false

    PaymentListResponse:
      type: object
      description: Danh sách giao dịch thanh toán có phân trang.
      required: [data, meta]
      properties:
        data:
          type: array
          items:
            $ref: '#/components/schemas/Payment'
        meta:
          $ref: '#/components/schemas/PageMeta'
      additionalProperties: false

    RefundResponse:
      type: object
      description: Kết quả tiếp nhận yêu cầu hoàn tiền.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/Refund'
        meta:
          type: object
          description: Trường mở rộng; hiện để trống.
          additionalProperties: true
      additionalProperties: false

    InvoiceResponse:
      type: object
      description: Chi tiết một hóa đơn.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/Invoice'
        meta:
          type: object
          description: Trường mở rộng; hiện để trống.
          additionalProperties: true
      additionalProperties: false

    InvoiceListResponse:
      type: object
      description: Danh sách hóa đơn có phân trang.
      required: [data, meta]
      properties:
        data:
          type: array
          items:
            $ref: '#/components/schemas/Invoice'
        meta:
          $ref: '#/components/schemas/PageMeta'
      additionalProperties: false

    WorkOrderResponse:
      type: object
      description: Chi tiết một work order kèm lịch sử trạng thái.
      required: [data]
      properties:
        data:
          $ref: '#/components/schemas/WorkOrder'
        meta:
          type: object
          description: Lịch sử chuyển trạng thái.
          properties:
            history:
              type: array
              items:
                $ref: '#/components/schemas/WorkOrderHistoryEntry'
          additionalProperties: true
      additionalProperties: false

    WorkOrderListResponse:
      type: object
      description: Danh sách work order có phân trang.
      required: [data, meta]
      properties:
        data:
          type: array
          items:
            $ref: '#/components/schemas/WorkOrder'
        meta:
          $ref: '#/components/schemas/PageMeta'
      additionalProperties: false
```

<!-- END:openapi/openapi.yaml -->
