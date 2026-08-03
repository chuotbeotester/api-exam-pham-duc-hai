# 03 — Chuẩn thiết kế API

> Artifact chain: [Nghiệp vụ](01-tong-quan-nghiep-vu.md) → [Mô hình tích hợp](02-mo-hinh-tich-hop.md) → **[Thiết kế API]** → [Contract](04-api-contract.md) → [Bảo mật](05-bao-mat.md) → [Tech stack](06-tech-stack.md) → [Test & Ops](08-kiem-thu-va-van-hanh.md)

Đáp ứng pillar **3.1 API Design** và checklist M2 (Standard.md §93–105). Đây là tài liệu **quy tắc**; phần đặc tả từng endpoint nằm ở [04-api-contract.md](04-api-contract.md), bản chuẩn máy đọc là [`openapi/openapi.yaml`](openapi/openapi.yaml).

---

## 1. Nguyên tắc nền

| # | Nguyên tắc | Hệ quả thiết kế |
|---|---|---|
| 1 | **Resource-oriented** | URI là danh từ chỉ tài nguyên, không phải động từ chỉ hành động |
| 2 | **Stateless** | Server không giữ session; mọi request tự mang đủ ngữ cảnh |
| 3 | **Nhất quán hơn là tối ưu cục bộ** | Một quy ước áp cho toàn bộ API, kể cả khi có chỗ hơi thừa |
| 4 | **Contract-first** | Sửa `openapi.yaml` trước, code sau. Không có chuyện code đi trước rồi sinh spec |
| 5 | **An toàn khi retry** | Mọi thao tác ghi có tác dụng phụ đều idempotent được |
| 6 | **Lỗi đủ để gỡ rối, không lộ nội bộ** | Có `traceId` để tra cứu; không có stack trace, tên bảng, câu SQL |

---

## 2. URI và tài nguyên

### 2.1. Quy ước đặt tên

| Quy tắc | Đúng | Sai |
|---|---|---|
| Danh từ số nhiều cho collection | `/bookings` | `/booking`, `/getBookings` |
| kebab-case cho đoạn tĩnh nhiều từ | `/work-orders` | `/workOrders`, `/work_orders` |
| camelCase cho tham số path & query | `/bookings/{bookingId}` | `/bookings/{booking_id}` |
| Không nhét động từ vào URI | `POST /bookings` | `POST /createBooking` |
| Phân cấp thể hiện quan hệ sở hữu | `/stations/{stationId}/connectors` | `/connectors?station=...` khi connector luôn thuộc về station |
| Không lồng quá 2 cấp | `/stations/{id}/connectors` | `/stations/{id}/connectors/{id}/sessions/{id}` |

### 2.2. Cây tài nguyên

```
/v1
├── /stations                              GET
│   └── /{stationId}                       GET
│       ├── /connectors                    GET
│       └── /availability                  GET
├── /bookings                              GET · POST
│   └── /{bookingId}                       GET · PATCH
│       └── /cancellation                  POST
├── /sessions                              GET
│   └── /{sessionId}                       GET
├── /payments                              GET
│   └── /{paymentId}                       GET
│       └── /refunds                       POST
├── /invoices                              GET
│   └── /{invoiceId}                       GET
├── /work-orders                           GET · POST
│   └── /{workOrderId}                     GET
├── /webhooks/partners/{psp|einvoice|maintenance}   POST
└── /health                                GET
```

### 2.3. Xử lý hành động không phải CRUD

Nghiệp vụ có những thao tác không ánh xạ tự nhiên vào CRUD (hủy booking, hoàn tiền). Quy ước: **biến hành động thành tài nguyên con**, không dùng động từ trong URI.

| Hành động nghiệp vụ | Thiết kế đã chọn | Vì sao không dùng cách khác |
|---|---|---|
| Hủy booking | `POST /bookings/{id}/cancellation` | `POST /bookings/{id}/cancel` là động từ. `DELETE /bookings/{id}` sai ngữ nghĩa — booking bị hủy vẫn phải lưu để đối soát và xuất báo cáo, không hề bị xóa. |
| Hoàn tiền | `POST /payments/{id}/refunds` | Hoàn tiền là **thực thể riêng** có id, số tiền, trạng thái, và có thể có nhiều lần trên một payment — nên là collection con. |

### 2.4. Chọn HTTP method

| Method | Dùng khi | Idempotent? | Trong API này |
|---|---|---|---|
| `GET` | Đọc, không tác dụng phụ | ✅ | Mọi endpoint tra cứu |
| `POST` | Tạo tài nguyên, hoặc hành động không idempotent tự nhiên | ❌ (nên bù bằng `Idempotency-Key`) | `/bookings`, `/work-orders`, `/refunds`, `/cancellation`, webhook |
| `PATCH` | Cập nhật **một phần** | ❌ (bù bằng `If-Match`) | `PATCH /bookings/{id}` |
| `PUT` | Thay thế **toàn bộ** | ✅ | **Không dùng** — không có tài nguyên nào mà client được phép ghi đè toàn bộ |
| `DELETE` | Xóa | ✅ | **Không dùng ở API công khai**; dùng ở contract EVNAPI (`DELETE /capacity-reservations/{id}`) vì ở đó xóa đúng nghĩa là nhả tài nguyên |

> Ghi chú: `PATCH` dùng **merge semantics** đơn giản (gửi trường nào sửa trường đó), không dùng JSON Patch. Lý do: client là mobile app, merge dễ dùng hơn nhiều và không cần sức mạnh của JSON Patch.

---

## 3. Khuôn dạng phản hồi thống nhất

### 3.1. Thành công

Mọi phản hồi thành công bọc trong `data` + `meta`:

```jsonc
// Một tài nguyên
{ "data": { "bookingId": "bkg_01J8XJ9PQR", "status": "CONFIRMED" },
  "meta": { "sagaState": "COMPLETED" } }

// Danh sách
{ "data": [ { "...": "..." } ],
  "meta": { "limit": 20, "nextCursor": "eyJvIjoyMH0", "hasMore": true } }
```

**Vì sao bọc thay vì trả thẳng object:**

- Thêm được `meta` (phân trang, trạng thái saga) mà không phải trộn lẫn với trường nghiệp vụ.
- Danh sách trả về object chứ không phải mảng ở top level — tránh lỗ hổng JSON hijacking cũ và cho phép mở rộng về sau.
- Client parse theo một hình dạng duy nhất cho mọi endpoint.

### 3.2. Lỗi

```jsonc
{
  "error": {
    "code": "EVC-GRID-409-CAPACITY_UNAVAILABLE",
    "message": "Lưới điện không đủ công suất cho khung giờ đã chọn.",
    "traceId": "4bf92f3577b34da6a3ce929d0e0e4736",
    "timestamp": "2026-08-01T09:20:33Z",
    "details": [
      { "field": "slotStart", "issue": "ALTERNATIVE_AVAILABLE",
        "message": "Khung giờ thay thế: 2026-08-02T03:00:00Z" }
    ]
  }
}
```

| Trường | Vai trò | Ràng buộc |
|---|---|---|
| `code` | Khóa cho client xử lý theo nhánh | **Ổn định qua các phiên bản**. Đổi `code` là breaking change. |
| `message` | Hiển thị cho người dùng cuối | Tiếng Việt, không chứa chi tiết kỹ thuật |
| `traceId` | Tra cứu trong Jaeger + log tập trung | Luôn có, kể cả lỗi `500` |
| `timestamp` | Thời điểm lỗi (UTC) | |
| `details[]` | Danh sách vấn đề cụ thể | Mảng rỗng khi không có; **không bao giờ** `null` |

### 3.3. Cấu trúc mã lỗi

```
EVC - {MIỀN} - {HTTP} - {LÝ_DO}
 │      │        │         └── SNAKE_CASE, mô tả nguyên nhân
 │      │        └── mã HTTP tương ứng, giúp đọc log nhanh
 │      └── CMN · BOOK · PAY · GRID · INV · WKO · STN
 └── tiền tố sản phẩm
```

Regex kiểm tra: `^EVC-[A-Z]{3,5}-[0-9]{3}-[A-Z_]+$` — đã đưa vào `components.schemas.Error.code` để hợp đồng tự ràng buộc.

### 3.4. Danh mục mã lỗi

**Dùng chung (`CMN`)**

| Mã | HTTP | Ý nghĩa |
|---|---|---|
| `EVC-CMN-400-VALIDATION_FAILED` | 400 | Sai cú pháp hoặc tham số không hợp lệ |
| `EVC-CMN-401-UNAUTHENTICATED` | 401 | Thiếu token / token hết hạn / chữ ký sai |
| `EVC-CMN-403-INSUFFICIENT_SCOPE` | 403 | Token hợp lệ nhưng thiếu scope |
| `EVC-CMN-404-RESOURCE_NOT_FOUND` | 404 | Không tồn tại, hoặc ngoài phạm vi truy cập của token |
| `EVC-CMN-409-REQUEST_IN_PROGRESS` | 409 | Request cùng `Idempotency-Key` đang chạy |
| `EVC-CMN-412-PRECONDITION_FAILED` | 412 | `If-Match` không khớp |
| `EVC-CMN-422-IDEMPOTENCY_KEY_REUSED` | 422 | Dùng lại key với body khác |
| `EVC-CMN-429-RATE_LIMITED` | 429 | Vượt hạn mức |
| `EVC-CMN-500-INTERNAL_ERROR` | 500 | Lỗi không mong đợi |

**Theo miền nghiệp vụ**

| Mã | HTTP | Ý nghĩa | Client nên làm gì |
|---|---|---|---|
| `EVC-BOOK-409-SLOT_TAKEN` | 409 | Slot vừa bị người khác đặt | Tải lại availability, chọn slot khác |
| `EVC-BOOK-409-ALREADY_IN_PROGRESS` | 409 | Phiên sạc đã bắt đầu, không hủy được | Hiển thị thông báo, ẩn nút hủy |
| `EVC-BOOK-422-MAX_ACTIVE_BOOKINGS` | 422 | Vượt giới hạn 3 booking (BR-02) | Yêu cầu hủy bớt |
| `EVC-BOOK-422-INVALID_SLOT_DURATION` | 422 | Vi phạm BR-01 (30' – 4h, bội số 30') | Sửa lựa chọn |
| `EVC-GRID-409-CAPACITY_UNAVAILABLE` | 409 | Lưới không đủ công suất | Hiện gợi ý trong `details[]` |
| `EVC-GRID-503-UPSTREAM_UNAVAILABLE` | 503 | EVNAPI lỗi / circuit breaker mở | Thử lại sau `Retry-After` |
| `EVC-PAY-402-AUTH_DECLINED` | 402 | PSP từ chối giữ tiền | Yêu cầu đổi phương tiện thanh toán |
| `EVC-PAY-422-REFUND_EXCEEDS_CAPTURE` | 422 | Hoàn vượt số đã thu | Lỗi logic phía gọi |
| `EVC-PAY-503-UPSTREAM_UNAVAILABLE` | 503 | PSP lỗi / circuit breaker mở | Thử lại sau |
| `EVC-INV-503-UPSTREAM_UNAVAILABLE` | 503 | Đối tác hóa đơn lỗi | Hệ thống tự retry, không cần client làm gì |
| `EVC-WKO-422-SITE_NOT_COVERED` | 422 | Địa điểm ngoài hợp đồng bảo trì | Chuyển xử lý nội bộ |

**Nguyên tắc không rò rỉ thông tin:** mã lỗi và `message` không bao giờ chứa tên bảng, câu truy vấn, đường dẫn file, tên host nội bộ, hay thông tin định danh của người dùng khác. Mã lỗi phía đối tác (`INSUFFICIENT_FUNDS`, `SITE_NOT_IN_CONTRACT`) **được ánh xạ** sang mã `EVC-*` tại adapter, không bao giờ lọt thẳng ra ngoài.

---

## 4. Mã trạng thái HTTP

| Mã | Dùng khi | Ví dụ trong API này |
|---|---|---|
| `200 OK` | Đọc thành công, hoặc ghi hoàn tất đồng bộ | `GET /bookings/{id}`, `POST /bookings/{id}/cancellation` |
| `201 Created` | Tạo xong **đồng bộ**, tài nguyên đã sẵn sàng | *(không dùng ở API này — mọi lệnh tạo đều có bước đối tác nên là `202`)* |
| `202 Accepted` | Đã nhận, xử lý còn tiếp diễn | `POST /bookings` (saga), `POST /work-orders`, `POST /refunds` |
| `204 No Content` | Thành công, không có thân phản hồi | `DELETE /capacity-reservations/{id}` (contract EVNAPI) |
| `400 Bad Request` | Sai cú pháp, kiểu dữ liệu, tham số bắt buộc | Thiếu `from` khi tra availability |
| `401 Unauthorized` | Chưa xác thực được | Không có bearer token; HMAC webhook sai |
| `403 Forbidden` | Đã xác thực nhưng không đủ quyền | Token thiếu `bookings.write` |
| `404 Not Found` | Không tồn tại **hoặc** không thuộc phạm vi token | Xem booking của tài xế khác |
| `409 Conflict` | Xung đột trạng thái | Slot bị đặt mất; hủy booking đang sạc |
| `412 Precondition Failed` | `If-Match` không khớp | Hai client cùng sửa một booking |
| `422 Unprocessable Entity` | Cú pháp đúng, vi phạm quy tắc nghiệp vụ | Vượt 3 booking đồng thời |
| `428 Precondition Required` | Thiếu `If-Match` bắt buộc | `PATCH` mà không gửi `If-Match` |
| `429 Too Many Requests` | Vượt hạn mức | Kong rate-limit |
| `500 Internal Server Error` | Lỗi không lường trước | Bug |
| `502 / 503 / 504` | Lỗi phía phụ thuộc | Circuit breaker mở (`503`), đối tác timeout (`504`) |

### 4.1. Ranh giới `400` / `404` / `409` / `422`

Đây là chỗ dễ dùng sai nhất, nên chốt rõ:

| Câu hỏi | Trả lời | Mã |
|---|---|---|
| JSON có parse được không? Kiểu dữ liệu có đúng không? | Không | `400` |
| Tài nguyên tham chiếu có tồn tại không? | Không | `404` |
| Dữ liệu có hợp lệ về **cú pháp** nhưng sai **quy tắc nghiệp vụ** không? | Có | `422` |
| Yêu cầu hợp lệ nhưng **trạng thái hiện tại** không cho phép? | Có | `409` |

Ví dụ phân biệt `422` và `409`: đặt slot 45 phút là `422` (vi phạm BR-01, sai vĩnh viễn — gửi lại y hệt vẫn hỏng). Đặt slot đã có người lấy là `409` (yêu cầu hoàn toàn hợp lệ, chỉ là trạng thái đã đổi — cùng request đó 5 phút trước sẽ thành công).

### 4.2. Vì sao `POST /bookings` trả `202` chứ không `201`

Tạo booking kích hoạt saga hai bước gọi ra đối tác ngoài (EVNAPI rồi PSP), có thể mất vài giây. Ba lựa chọn:

| Cách | Đánh giá |
|---|---|
| Giữ kết nối HTTP chờ saga xong rồi trả `201` | ❌ Chiếm kết nối, timeout tầng gateway, trải nghiệm treo |
| Trả `201` ngay rồi âm thầm hủy nếu saga hỏng | ❌ Nói dối client — `201 Created` nghĩa là tài nguyên đã sẵn sàng dùng |
| **Trả `202` + `Location`, client theo dõi trạng thái** | ✅ Trung thực về bản chất bất đồng bộ; client hiển thị "đang xử lý" |

Client theo dõi bằng `GET /bookings/{id}` (poll giãn dần) hoặc chờ push notification từ event `booking.confirmed`.

---

## 5. Versioning và tương thích ngược

### 5.1. Chiến lược

**Version trong URI: `/v1/...`**

| Ứng viên | Vì sao không chọn |
|---|---|
| Header `Accept: application/vnd.evcharge.v1+json` | Đúng chuẩn REST hơn nhưng khó test bằng trình duyệt/curl, khó cấu hình route trên Kong, khó chia sẻ link tài liệu |
| Query `?version=1` | Dễ bị mất khi qua proxy/cache; không phải là một phần của định danh tài nguyên |
| **Path `/v1/`** | ✅ Rõ ràng, route được trên Kong, dán link được, mọi lập trình viên đều hiểu ngay |

### 5.2. Thay đổi được phép trong cùng một major version

| ✅ Additive — không tăng version | ❌ Breaking — phải lên `/v2` |
|---|---|
| Thêm endpoint mới | Xóa hoặc đổi tên endpoint |
| Thêm trường **tùy chọn** vào request | Thêm trường **bắt buộc** vào request |
| Thêm trường vào response | Xóa hoặc đổi tên trường trong response |
| Thêm giá trị vào enum **của response** | Thêm giá trị vào enum **của request** *(xem ghi chú)* |
| Thêm mã lỗi mới | Đổi ý nghĩa mã lỗi cũ |
| Nới lỏng ràng buộc validation | Siết chặt ràng buộc validation |
| Thêm header tùy chọn | Đổi kiểu dữ liệu của một trường |

> **Ghi chú về enum:** thêm giá trị vào enum của **response** vẫn là breaking đối với client dùng `additionalProperties: false` và match exhaustive. Vì vậy contract ghi rõ trong `description`: *client phải bỏ qua giá trị enum lạ thay vì báo lỗi*. Ngược lại, thêm giá trị vào enum của **request** thì server phải chấp nhận — đó là nới lỏng, an toàn.

### 5.3. Vòng đời và khai tử

```mermaid
graph LR
    A["v1 ACTIVE"] --> B["v1 DEPRECATED<br/>v2 ACTIVE"]
    B --> C["v1 SUNSET<br/>chỉ trả 410"]
    C --> D["v1 REMOVED"]

    style A fill:#1a7f5a,color:#fff
    style B fill:#8a5a1a,color:#fff
    style C fill:#8a2a2a,color:#fff
```

| Giai đoạn | Thời lượng tối thiểu | Hành vi |
|---|---|---|
| `DEPRECATED` | **6 tháng** | Vẫn phục vụ bình thường, nhưng mọi response có `Deprecation: true`, `Sunset: <ngày>`, `Link: <url v2>; rel="successor-version"` |
| `SUNSET` | 1 tháng | Trả `410 Gone` kèm hướng dẫn di chuyển |
| `REMOVED` | — | Route bị gỡ khỏi Kong |

**Hai major version chạy song song tối đa 2 bản** (`v1` + `v2`). Muốn ra `v3` thì `v1` phải bị gỡ trước.

### 5.4. Kiểm soát tự động

Pipeline CI chạy `openapi-diff` giữa `openapi.yaml` của nhánh và bản trên `main`. Phát hiện breaking change mà không tăng major version thì **fail build**. Chi tiết ở [08-kiem-thu-va-van-hanh.md](08-kiem-thu-va-van-hanh.md#3-contract-testing).

---

## 6. Stateless

| Yêu cầu | Cách hiện thực |
|---|---|
| Không có session phía server | Danh tính nằm trong JWT; không có `JSESSIONID`, không có sticky session |
| Mọi instance xử lý được mọi request | Không có state cục bộ trong tiến trình; scale ngang tùy ý |
| State chia sẻ nằm ở tầng hạ tầng | PostgreSQL (nghiệp vụ), Redis (idempotency, rate limit) — **không** trong bộ nhớ tiến trình |
| Ngữ cảnh đi kèm request | `Authorization`, `X-Request-Id`, `Idempotency-Key`, `If-Match`, `traceparent` |

**Điểm cần lưu ý:** saga đặt lịch *có* trạng thái, nhưng trạng thái đó nằm trong bảng `booking_saga_step` của PostgreSQL, không nằm trong bộ nhớ của instance đang chạy. Nhờ vậy instance chết giữa chừng thì instance khác tiếp tục được.

---

## 7. Idempotency

### 7.1. Endpoint nào bắt buộc `Idempotency-Key`

| Endpoint | Bắt buộc? | Vì sao |
|---|---|---|
| `POST /bookings` | ✅ | Giữ tiền và giữ công suất — retry mù sẽ hold hai lần |
| `POST /bookings/{id}/cancellation` | ✅ | Liên quan void/capture tiền |
| `POST /payments/{id}/refunds` | ✅ | Hoàn tiền hai lần là mất tiền thật |
| `POST /work-orders` | ✅ | Tránh điều nhiều kỹ thuật viên tới cùng một sự cố |
| `POST /webhooks/partners/*` | ❌ (dùng `Event-Id` trong payload thay thế) | Đối tác quyết định định dạng, ta không áp đặt được header |
| `GET`, `PATCH` | ❌ | `GET` vốn idempotent; `PATCH` dùng `If-Match` để bảo vệ |

### 7.2. Bảng hành vi

| Tình huống | HTTP | Ghi chú |
|---|---|---|
| Key mới | như bình thường | Lưu `{status, bodyHash, response}` vào Redis, TTL 24h |
| Key đã có, **body giống hệt** | phản hồi cũ + `Idempotent-Replay: true` | Không thực thi lại |
| Key đã có, **body khác** | `422 EVC-CMN-422-IDEMPOTENCY_KEY_REUSED` | Bảo vệ client khỏi lỗi lập trình |
| Key đang được xử lý | `409 EVC-CMN-409-REQUEST_IN_PROGRESS` + `Retry-After: 2` | Khóa phân tán trong Redis |
| Thiếu key trên endpoint bắt buộc | `400 EVC-CMN-400-VALIDATION_FAILED` | Không âm thầm bỏ qua |

`bodyHash` là SHA-256 của thân request đã chuẩn hóa (sắp xếp khóa, bỏ khoảng trắng) — nhờ vậy hai request giống nhau về ngữ nghĩa nhưng khác thứ tự trường vẫn được nhận là trùng.

### 7.3. Idempotency chiều ra

Xem [02-mo-hinh-tich-hop.md §7](02-mo-hinh-tich-hop.md#7-idempotency). Điểm mấu chốt: key được **lưu bền cùng bản ghi saga trước khi gọi lần đầu**, để sau khi service khởi động lại vẫn dùng đúng key cũ.

---

## 8. Phân trang, lọc, sắp xếp

### 8.1. Cursor-based pagination

```http
GET /v1/bookings?limit=20&cursor=eyJvIjoyMH0
```

```jsonc
{ "data": [ /* ... */ ],
  "meta": { "limit": 20, "nextCursor": "eyJvIjoyMH0", "hasMore": true } }
```

| Tham số | Kiểu | Mặc định | Trần |
|---|---|---|---|
| `limit` | integer | 20 | 100 |
| `cursor` | string mờ | — | 512 ký tự |

**Vì sao cursor thay vì offset:**

| Tiêu chí | Cursor | Offset (`page`/`size`) |
|---|---|---|
| Dữ liệu chèn thêm khi đang duyệt | Không nhảy/lặp bản ghi | Bản ghi bị lặp hoặc bị bỏ sót |
| Hiệu năng trang sâu | Ổn định | `OFFSET 100000` quét toàn bảng |
| Nhảy tới trang N bất kỳ | Không hỗ trợ | Hỗ trợ |
| Hiển thị tổng số trang | Không | Có |

API này ưu tiên danh sách cuộn vô hạn trên mobile và dữ liệu thay đổi liên tục (booking mới được tạo suốt) → cursor thắng. `cursor` là chuỗi **mờ** (base64 của `{lastId, lastSortValue}`); client không được tự sinh hay diễn giải — đây là điều kiện để đổi cách phân trang bên trong mà không phá contract.

> Đối tác PSP và đối tác bảo trì dùng offset pagination. Adapter chuyển đổi giữa hai kiểu — xem [02 §5](02-mo-hinh-tich-hop.md#5-data-mapping-đối-tác).

### 8.2. Lọc

| Kiểu | Cú pháp | Ví dụ |
|---|---|---|
| Bằng | `?field=value` | `?status=CONFIRMED` |
| Nhiều giá trị (OR) | `?field=a,b` (`explode: false`) | `?status=CONFIRMED,IN_PROGRESS` |
| Khoảng thời gian | `?from=&to=` | `?from=2026-08-01T00:00:00Z&to=2026-08-02T00:00:00Z` |
| Địa lý | `?nearLat=&nearLng=&radiusKm=` | Ba tham số phải đi cùng nhau |
| Cờ | `?overdue=true` | `GET /work-orders?overdue=true` |

Tham số lọc **không khai báo trong contract sẽ bị bỏ qua**, không báo lỗi — tránh làm hỏng client cũ khi ta gỡ một bộ lọc.

### 8.3. Sắp xếp

```http
GET /v1/bookings?sort=-createdAt
```

Tiền tố `-` là giảm dần. Chỉ chấp nhận các trường trong enum đã khai báo — chặn việc client sắp xếp theo cột chưa đánh index và làm sập truy vấn.

---

## 9. Kiểm soát đồng thời

`PATCH /bookings/{id}` dùng **optimistic locking** qua `ETag` / `If-Match`:

```mermaid
sequenceDiagram
    participant A as Client A
    participant B as Client B
    participant S as API

    A->>S: GET /bookings/bkg_1
    S-->>A: 200, ETag: "3"
    B->>S: GET /bookings/bkg_1
    S-->>B: 200, ETag: "3"

    A->>S: PATCH, If-Match: "3"
    S-->>A: 200, ETag: "4"

    B->>S: PATCH, If-Match: "3"
    S-->>B: 412 Precondition Failed
    Note over B: Tải lại, hợp nhất thay đổi, thử lại
```

`ETag` chính là trường `version` của booking. Thiếu `If-Match` → `428`, sai → `412`. Cách này chặn được kịch bản tài xế dời giờ trên app trong khi vận hành viên hủy booking đó trên back-office.

---

## 10. Header chuẩn

### 10.1. Request

| Header | Bắt buộc | Ý nghĩa |
|---|---|---|
| `Authorization: Bearer <jwt>` | ✅ (trừ `/health`, webhook) | Token OAuth2/OIDC |
| `Content-Type: application/json` | ✅ khi có body | |
| `Idempotency-Key` | ✅ trên các `POST` sinh tiền | UUID v4 |
| `If-Match` | ✅ trên `PATCH` | Giá trị `ETag` |
| `X-Request-Id` | tùy chọn | Kong tự sinh nếu thiếu |
| `traceparent` | tùy chọn | W3C Trace Context |
| `X-Signature` / `X-Timestamp` | ✅ trên webhook | HMAC-SHA256 |

### 10.2. Response

| Header | Khi nào | Ý nghĩa |
|---|---|---|
| `X-Request-Id` | luôn | Khớp với request |
| `ETag` | `GET`/`PATCH` tài nguyên đơn | Phiên bản hiện tại |
| `Location` | `202` khi tạo | URI tài nguyên mới |
| `Idempotent-Replay` | khi phát lại | `true` |
| `Retry-After` | `429`, `503`, `504`, `409` do khóa | Số giây nên chờ |
| `RateLimit-Limit` / `-Remaining` / `-Reset` | luôn (Kong chèn) | Trạng thái hạn mức |
| `Deprecation` / `Sunset` / `Link` | khi version bị deprecate | Thông tin di chuyển |
| `Cache-Control` | endpoint đọc được cache | `public, max-age=30` cho availability |

---

## 11. Quy ước kiểu dữ liệu

| Kiểu | Quy ước | Vì sao |
|---|---|---|
| **Thời gian** | ISO-8601 UTC, hậu tố `Z`: `2026-08-02T01:00:00Z` | Không bao giờ truyền giờ địa phương qua API. Quy đổi múi giờ làm ở tầng hiển thị. |
| **Tiền** | Object `{ value: integer, currency: "VND" }`, `value` là **số nguyên đồng** | Không dùng float cho tiền. VND không có đơn vị nhỏ hơn nên exponent = 0 — khác PSP quốc tế thường ×100. |
| **Định danh** | Chuỗi có tiền tố: `bkg_`, `stn_`, `cnn_`, `ses_`, `pay_`, `inv_`, `wko_`, `drv_`, `rfd_` | Nhìn id là biết loại tài nguyên; log dễ đọc; chặn được lỗi truyền nhầm id giữa các endpoint (contract có `pattern` kiểm tra). |
| **Enum** | `SCREAMING_SNAKE_CASE` | Phân biệt rõ với giá trị tự do |
| **Trường tên** | `camelCase` | Khớp với JSON/JavaScript ở phía client |
| **Boolean** | Đặt tên khẳng định: `hasMore`, `overdue` | Tránh `notDisabled` |
| **Số thập phân** | `energyKwh` làm tròn 3 chữ số | Khớp độ phân giải công tơ (Wh) |
| **Trường vắng mặt** | Dùng `null` tường minh cho "chưa có giá trị" | `gridReservationId: null` nghĩa là chưa giữ được công suất — thông tin có ý nghĩa, khác hẳn với việc bỏ trường đi |

---

## 12. Hạn mức (rate limit)

Áp tại Kong, theo `client_id` trong token (không theo IP — nhiều tài xế có thể dùng chung NAT).

| Nhóm consumer | Hạn mức | Lý do |
|---|---|---|
| Mobile app tài xế | 600 req/phút/client | Đủ rộng cho thao tác bình thường |
| Back-office CPO | 1.200 req/phút | Màn hình danh sách tải nhiều |
| Service nội bộ (S2S) | 6.000 req/phút | Lưu lượng máy-tới-máy |
| Webhook đối tác | 300 req/phút mỗi đối tác | Chặn bão retry từ phía đối tác |
| `GET /health` | không giới hạn | Probe của Kubernetes |

Vượt hạn mức → `429` + `Retry-After`. Chi tiết cấu hình plugin ở [05-bao-mat.md](05-bao-mat.md#6-chính-sách-tại-gateway).

---

## 13. Đối chiếu checklist M2 (Standard.md §97–105)

| Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|
| URI hướng tài nguyên (danh từ, phân cấp rõ) | ✅ | §2.1, §2.2 — kèm cách xử lý hành động phi CRUD ở §2.3 |
| Dùng đúng HTTP method | ✅ | §2.4 — có nêu rõ vì sao không dùng `PUT`/`DELETE` |
| Khuôn phản hồi thống nhất; mã trạng thái hợp lý | ✅ | §3.1, §4 — kèm ranh giới `400`/`404`/`409`/`422` ở §4.1 |
| Mô hình lỗi thống nhất (`code`, `message`, `details[]`), đủ gỡ rối, không lộ nhạy cảm | ✅ | §3.2, §3.3, §3.4 |
| Chiến lược versioning + ghi chú tương thích ngược | ✅ | §5 — kèm vòng đời khai tử và kiểm soát CI |
| Thiết kế stateless | ✅ | §6 |
| Idempotency cho `POST` thanh toán / phía đối tác | ✅ | §7 — cả hai chiều |
| Phân trang / lọc khi trả danh sách | ✅ | §8 — kèm lý do chọn cursor |
| OpenAPI 3.0 với `components.schemas` tái dùng và phản hồi 4xx/5xx | ✅ | [`openapi/openapi.yaml`](openapi/openapi.yaml) — xem [04](04-api-contract.md) |
