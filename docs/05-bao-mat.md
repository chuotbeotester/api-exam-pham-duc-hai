# 05 — Bảo mật & nền tảng (IdP · Gateway · AMP)

> Artifact chain: [Nghiệp vụ](01-tong-quan-nghiep-vu.md) → [Mô hình tích hợp](02-mo-hinh-tich-hop.md) → [Thiết kế API](03-thiet-ke-api.md) → [Contract](04-api-contract.md) → **[Bảo mật]** → [Tech stack](06-tech-stack.md) → [Test & Ops](08-kiem-thu-va-van-hanh.md)

Đáp ứng pillar **3.3 OAuth2 & Security** và **3.5 AMP / IdP / Gateway**, checklist M5 (Standard.md §119–125).

---

## 1. Phân vai ba thành phần

Đây là điểm khóa học nhấn mạnh nhất — ba thứ này thường bị gộp nhầm làm một.

| | **Keycloak — IdP** | **Kong — Gateway** | **AMP — Dev Portal** |
|---|---|---|---|
| **Câu hỏi trả lời** | *"Anh là ai, và được phép làm gì?"* | *"Request này có được đi vào không?"* | *"Có những API nào, dùng thế nào, ai đang dùng?"* |
| **Làm gì** | Cấp/thu hồi token, quản lý user & client, quản lý scope/role, công bố JWKS | Routing, verify JWT, rate limit, correlation-id, log truy cập, chặn payload quá lớn | Catalog API, publish OpenAPI, onboarding consumer, quản lý vòng đời & khai tử |
| **Nằm trên đường request?** | ❌ Không (chỉ lúc lấy token) | ✅ Có — mọi request đi qua | ❌ Không |
| **Không được làm** | Routing, rate limit | Cấp token, chứa logic nghiệp vụ | Can thiệp runtime |
| **Hỏng thì sao?** | Token cũ vẫn dùng được tới khi hết hạn (Kong verify offline bằng JWKS đã cache) | **Toàn bộ API ngừng phục vụ** → phải chạy tối thiểu 2 replica | Không ảnh hưởng runtime |

```mermaid
graph TB
    C["Client"]

    subgraph plane_ctrl["Control plane — ngoài đường request"]
        KC["<b>Keycloak</b> (IdP)<br/>token · user · client · scope · JWKS"]
        AMP["<b>AMP / Dev Portal</b><br/>catalog · spec · vòng đời API"]
        VA["<b>Vault</b><br/>secret · chứng chỉ"]
    end

    subgraph plane_data["Data plane — trên đường request"]
        KONG["<b>Kong Gateway</b><br/>route · verify JWT · rate limit<br/>correlation-id · audit log"]
        SVC["Domain services<br/>+ partner adapters"]
    end

    C -->|"1 · lấy token"| KC
    C -->|"2 · gọi API kèm Bearer token"| KONG
    KONG -.->|"3 · lấy & cache JWKS<br/>verify offline"| KC
    KONG -->|"4 · chuyển tiếp + header danh tính"| SVC
    SVC -.->|"đọc credential đối tác"| VA
    AMP -.->|"publish spec + chính sách"| KONG

    style KC fill:#6a2a8a,color:#fff
    style KONG fill:#1a5f8a,color:#fff
    style AMP fill:#4a4a7a,color:#fff
    style VA fill:#5a5a2a,color:#fff
```

**Điểm quan trọng về hiệu năng và độ sẵn sàng:** Kong verify chữ ký JWT **offline** bằng public key lấy từ JWKS endpoint (cache 10 phút). Nghĩa là mỗi request **không** phải gọi Keycloak. Keycloak sập thì API vẫn phục vụ được các token còn hạn — chỉ không cấp token mới.

---

## 2. Luồng OAuth2 được dùng

### 2.1. Client credentials — service-to-service

Dùng cho mọi giao tiếp máy-tới-máy: adapter gọi đối tác, service gọi service, job nền.

```mermaid
sequenceDiagram
    autonumber
    participant AD as payment-adapter
    participant KC as Keycloak
    participant KONG as Kong
    participant PSP as mock-psp

    AD->>KC: POST /token<br/>grant_type=client_credentials<br/>client_id + client_secret<br/>scope=payments.write
    KC-->>AD: access_token (JWT, TTL 5 phút)
    Note over AD: cache token, làm mới khi còn 30s

    AD->>KONG: POST /psp/v1/authorizations<br/>Authorization: Bearer <jwt>
    KONG->>KONG: verify chữ ký (JWKS)<br/>kiểm exp, aud, scope
    KONG->>PSP: chuyển tiếp
    PSP-->>AD: 201 Created
```

**Vì sao client credentials:** không có người dùng nào đứng sau lời gọi này. Dùng authorization code ở đây là sai mô hình — không có ai để mà đăng nhập.

### 2.2. Authorization Code + PKCE — ứng dụng tài xế

```mermaid
sequenceDiagram
    autonumber
    actor D as Tài xế
    participant App as Mobile app
    participant KC as Keycloak
    participant KONG as Kong
    participant BK as booking-service

    App->>App: sinh code_verifier<br/>code_challenge = S256(verifier)
    App->>KC: /auth?response_type=code<br/>&code_challenge&method=S256<br/>&scope=openid bookings.write
    KC->>D: màn hình đăng nhập
    D->>KC: nhập thông tin
    KC-->>App: authorization code (qua redirect)
    App->>KC: /token với code + code_verifier
    KC->>KC: kiểm S256(verifier) == challenge
    KC-->>App: access_token + id_token + refresh_token

    App->>KONG: GET /v1/bookings<br/>Bearer <access_token>
    KONG->>BK: + X-Driver-Id từ claim sub
    BK-->>App: chỉ booking của tài xế này
```

**Vì sao bắt buộc PKCE:** mobile app là **public client** — không giữ được `client_secret` (ai cũng dịch ngược được file APK). PKCE chặn kịch bản app độc hại chặn authorization code qua custom URL scheme rồi đổi lấy token.

**Vì sao không dùng implicit flow:** đã bị OAuth 2.1 loại bỏ — token lộ trong URL, nằm lại trong lịch sử trình duyệt và log server.

### 2.3. OIDC và định danh

`id_token` (JWT có `sub`, `email`, `name`) dùng để hiển thị hồ sơ trong app. `access_token` mới là thứ dùng để gọi API.

> **Ghi chú về VNeID:** khi nghiệp vụ cần định danh mức cao (ví dụ đăng ký gói cước doanh nghiệp, hoặc sạc bằng tài khoản định danh công dân), Keycloak được cấu hình làm **Identity Broker** với VNeID đóng vai upstream OIDC provider. Kiến trúc hiện tại đã sẵn sàng cho việc này: chỉ thêm identity provider trong realm, không phải sửa service nào. **Nằm ngoài phạm vi bài này** theo phạm vi đã chốt.

---

## 3. Cấu hình Keycloak realm

**Realm:** `evcharge`

### 3.1. Client

| Client ID | Loại | Flow | Scope được cấp |
|---|---|---|---|
| `evcharge-driver-app` | public | Authorization Code + PKCE | `openid profile stations.read bookings.read bookings.write sessions.read payments.read invoices.read` |
| `evcharge-backoffice` | confidential | Authorization Code | tất cả scope đọc + `bookings.admin workorders.write stations.write payments.write` |
| `booking-service` | confidential | client_credentials | `stations.read grid.reserve payments.write` |
| `billing-service` | confidential | client_credentials | `payments.write invoices.write bookings.read` |
| `station-service` | confidential | client_credentials | `stations.write bookings.read` |
| `maintenance-service` | confidential | client_credentials | `workorders.write stations.write` |
| `notification-service` | confidential | client_credentials | `bookings.read` |

### 3.2. Ma trận scope

| Scope | Ai được cấp | Endpoint bảo vệ |
|---|---|---|
| `stations.read` | driver-app, backoffice, booking-service | `GET /stations*` |
| `stations.write` | backoffice, station-service, maintenance-service | *(quản trị trạm)* |
| `bookings.read` | driver-app *(chỉ của mình)*, backoffice, notification-service | `GET /bookings*` |
| `bookings.write` | driver-app *(chỉ của mình)*, backoffice | `POST/PATCH /bookings*` |
| `bookings.admin` | backoffice | Bỏ giới hạn "chỉ của mình" trên `GET /bookings` |
| `sessions.read` | driver-app, backoffice | `GET /sessions*` |
| `payments.read` | driver-app, backoffice | `GET /payments*` |
| `payments.write` | backoffice, billing-service | `POST /payments/{id}/refunds` |
| `invoices.read` | driver-app, backoffice | `GET /invoices*` |
| `invoices.write` | billing-service | *(gọi đối tác hóa đơn)* |
| `workorders.read` | backoffice | `GET /work-orders*` |
| `workorders.write` | backoffice, maintenance-service | `POST /work-orders` |
| `grid.reserve` | booking-service | *(gọi EVNAPI)* |

### 3.3. Cấu hình token

| Tham số | Giá trị | Lý do |
|---|---|---|
| Access token TTL | **5 phút** | Token lộ thì cửa sổ khai thác rất hẹp. Đủ dài để không phải làm mới liên tục. |
| Refresh token TTL | **30 ngày** (driver app), **không cấp** (S2S) | S2S lấy token mới bằng credential, không cần refresh token. |
| Refresh token rotation | **Bật** | Dùng lại refresh token cũ → thu hồi cả họ token, phát hiện được token bị đánh cắp. |
| Thuật toán chữ ký | **RS256** | Bất đối xứng — Kong chỉ cần public key, không cần biết secret. **Không dùng HS256** (sẽ phải chia sẻ secret cho mọi bên verify). |
| Xoay khóa | 90 ngày, có giai đoạn chuyển tiếp | JWKS công bố nhiều khóa; token cũ vẫn verify được trong lúc chuyển. |
| Claim bắt buộc | `sub`, `aud`, `exp`, `iat`, `jti`, `scope`, `azp` | `aud` chặn token của service này bị dùng cho service khác. |

### 3.4. Phân quyền theo hàng dữ liệu

Scope trả lời "được gọi endpoint nào", **không** trả lời "được xem bản ghi nào". Hai tầng riêng biệt:

| Tầng | Ai thực thi | Kiểm gì |
|---|---|---|
| **Scope** | Kong (chặn ở biên) | Token có `bookings.read` không? Không có → `403` |
| **Quyền trên dữ liệu** | Service (trong truy vấn) | `booking.driverId == token.sub`? Không khớp → `404` |

**Vì sao trả `404` chứ không `403` khi xem booking của người khác:** trả `403` là gián tiếp xác nhận "booking này có tồn tại" — kẻ tấn công dò được id hợp lệ. `404` không tiết lộ gì.

---

## 4. Bảo mật webhook chiều vào

Đây là bề mặt tấn công lớn nhất: endpoint phải mở ra Internet, không có token của ta, và ai cũng POST vào được.

### 4.1. Bốn lớp phòng thủ

```mermaid
graph LR
    A["Request từ Internet"] --> B["1 · IP allowlist<br/><i>Kong ip-restriction</i>"]
    B --> C["2 · Rate limit<br/><i>300 req/phút/đối tác</i>"]
    C --> D["3 · Verify HMAC<br/>+ cửa sổ timestamp"]
    D --> E["4 · Chống trùng<br/><i>Event-Id trong Redis</i>"]
    E --> F["Đẩy vào queue<br/>→ trả 200 ngay"]

    B -.->|ngoài allowlist| X1["403"]
    C -.->|vượt hạn mức| X2["429"]
    D -.->|chữ ký sai / quá hạn| X3["401"]
    E -.->|đã xử lý| X4["200 + duplicate: true"]

    style X1 fill:#8a2a2a,color:#fff
    style X2 fill:#8a2a2a,color:#fff
    style X3 fill:#8a2a2a,color:#fff
    style F fill:#1a7f5a,color:#fff
```

### 4.2. Chữ ký HMAC

```
signature = HMAC-SHA256(secret, "{X-Timestamp}.{rawBody}")   → hex thường
```

| Header | Ví dụ |
|---|---|
| `X-Timestamp` | `1785574835` (Unix epoch giây) |
| `X-Signature` | `a3f5c1...` (64 ký tự hex) |

**Quy tắc kiểm tra — thứ tự quan trọng:**

1. `\|now − X-Timestamp\| ≤ 300 giây`, nếu không → `401`. Ngăn **replay attack**: kẻ tấn công bắt được request hợp lệ cũng chỉ dùng lại được trong 5 phút.
2. Tính lại HMAC trên **raw body chưa qua parse**. Parse rồi serialize lại sẽ đổi byte (thứ tự khóa, khoảng trắng) và chữ ký sẽ luôn sai.
3. So sánh bằng **hàm so sánh thời gian hằng định** (`crypto.timingSafeEqual`), không dùng `==`. So sánh chuỗi thông thường thoát sớm ở byte đầu khác nhau, để lộ thông tin qua thời gian phản hồi.
4. Timestamp **nằm trong chuỗi được ký**. Nếu không, kẻ tấn công đổi được timestamp mà chữ ký vẫn hợp lệ.

**Secret riêng cho từng đối tác**, lưu trong Vault, xoay 180 ngày. Lúc xoay chấp nhận song song hai secret trong 24 giờ để không rớt sự kiện.

### 4.3. Trả lời nhanh, xử lý sau

Webhook handler chỉ làm: verify → kiểm trùng → **đẩy vào queue** → trả `200`. Mục tiêu dưới 2 giây.

Xử lý nghiệp vụ nặng làm bất đồng bộ. Nếu xử lý đồng bộ, một truy vấn chậm sẽ khiến đối tác timeout và retry, tạo bão request đúng lúc hệ thống đang yếu.

---

## 5. Bảo mật chiều ra (gọi đối tác)

| Lớp | Cơ chế | Ghi chú |
|---|---|---|
| **Vận chuyển** | TLS 1.3 tối thiểu; **mTLS** với PSP và đối tác hóa đơn | Chứng chỉ client lưu trong Vault, xoay 1 năm |
| **Xác thực** | OAuth2 client_credentials (PSP, EVNAPI, bảo trì) · API key + mTLS (hóa đơn) | Mỗi đối tác một credential riêng |
| **Egress qua Kong** | Mọi lời gọi ra ngoài đi qua Kong ở chế độ forward proxy | Có một chỗ duy nhất để log, rate limit chiều ra, và ghim chứng chỉ |
| **Ghim chứng chỉ** | Ghim CA của đối tác | Chặn tấn công xen giữa bằng chứng chỉ giả |
| **Chặn dữ liệu nhạy cảm** | Không bao giờ gửi số thẻ, CCCD, dữ liệu định vị chi tiết | Chỉ gửi token thanh toán |

---

## 6. Chính sách tại Gateway

Kong chạy **DB-less** với cấu hình khai báo trong `kong.yaml` — cấu hình nằm trong git, review được, rollback được.

```yaml
# Trích lược kong.yaml — cấu hình đầy đủ ở deploy/kong/kong.yaml
_format_version: "3.0"

services:
  - name: booking-service
    url: http://booking-service:3000
    retries: 0                 # retry do adapter quản lý, không để Kong tự retry
    connect_timeout: 2000
    read_timeout: 10000
    routes:
      - name: bookings-v1
        paths: ["/v1/bookings"]
        strip_path: false
    plugins:
      - name: jwt
        config:
          claims_to_verify: ["exp", "nbf"]
          key_claim_name: iss
      - name: rate-limiting
        config:
          minute: 600
          policy: redis        # dùng chung hạn mức giữa các replica Kong
          limit_by: credential # theo client_id, không theo IP (nhiều tài xế chung NAT)
      - name: correlation-id
        config:
          header_name: X-Request-Id
          generator: uuid
          echo_downstream: true
      - name: request-size-limiting
        config:
          allowed_payload_size: 128   # KB

  # Route webhook — chính sách khác hẳn: không JWT, có IP allowlist
  - name: webhook-receiver
    url: http://webhook-service:3000
    routes:
      - name: webhooks-partners
        paths: ["/v1/webhooks/partners"]
    plugins:
      - name: ip-restriction
        config:
          allow: ["203.0.113.0/24", "198.51.100.0/24"]   # dải IP đối tác (giả lập)
      - name: rate-limiting
        config:
          minute: 300
          policy: redis
      - name: request-size-limiting
        config:
          allowed_payload_size: 64
```

### 6.1. Bảng plugin

| Plugin | Áp cho | Cấu hình | Vì sao |
|---|---|---|---|
| `jwt` | mọi route trừ webhook & health | verify `exp`, `nbf`, `aud` | Chặn request không có token ngay tại biên → `401` |
| `rate-limiting` | tất cả | theo `credential`, backend Redis | Hạn mức dùng chung giữa các replica; theo IP sẽ phạt oan người dùng chung NAT |
| `correlation-id` | tất cả | `X-Request-Id`, echo lại | Nối log xuyên service |
| `request-size-limiting` | tất cả | 128 KB (64 KB cho webhook) | Chặn tấn công payload lớn |
| `ip-restriction` | chỉ route webhook | dải IP đối tác | Webhook là endpoint duy nhất không có JWT bảo vệ |
| `cors` | route của app | origin cụ thể, **không dùng `*`** | |
| `prometheus` | tất cả | | Xuất metric cho Grafana |
| `opentelemetry` | tất cả | xuất sang OTel Collector | Trace bắt đầu ngay tại gateway |

### 6.2. Kong chèn header danh tính vào trong

Sau khi verify, Kong bóc claim và chuyển tiếp:

```
X-Driver-Id: drv_01J8XG7B2C    ← từ claim sub
X-Client-Id: evcharge-driver-app  ← từ claim azp
X-Scopes: bookings.read bookings.write
X-Request-Id: 8f3a2b1c-...
```

Service **không tự parse JWT** — tin vào header do Kong chèn. Điều kiện để an toàn: service **chỉ nhận traffic từ Kong**, thực thi bằng NetworkPolicy trong Kubernetes (xem [09](09-trien-khai.md)). Nếu ai đó gọi thẳng vào service và tự đặt `X-Driver-Id`, cả mô hình phân quyền sụp đổ — nên đây là ràng buộc bắt buộc, không phải tùy chọn.

---

## 7. Quản lý secret

### 7.1. Nguyên tắc

| Quy tắc | Thực thi bằng |
|---|---|
| **Không secret nào trong git** | `gitleaks` chạy trong CI; pre-commit hook |
| Repo chỉ có `.env.example` với giá trị giả | Review bắt buộc |
| Runtime nạp secret từ Vault | Vault Agent Injector (K8s) hoặc biến môi trường (compose) |
| Xoay định kỳ | Credential đối tác 180 ngày · chứng chỉ mTLS 1 năm · khóa ký JWT 90 ngày |
| Secret không bao giờ vào log | Bộ lọc redaction trong logger (xem §7.3) |

### 7.2. Danh mục secret

| Secret | Lưu tại | Ai đọc | Chu kỳ xoay |
|---|---|---|---|
| `KEYCLOAK_CLIENT_SECRET_*` | Vault `secret/evcharge/idp/*` | từng service | 180 ngày |
| `PSP_CLIENT_SECRET`, `PSP_WEBHOOK_SECRET` | Vault `secret/evcharge/partners/psp` | payment-adapter | 180 ngày |
| `EVNAPI_CLIENT_SECRET` | Vault `secret/evcharge/partners/grid` | grid-adapter | 180 ngày |
| `EINVOICE_API_KEY`, `EINVOICE_WEBHOOK_SECRET` | Vault `secret/evcharge/partners/einvoice` | invoice-adapter | 180 ngày |
| `MAINTENANCE_CLIENT_SECRET`, `MAINTENANCE_WEBHOOK_SECRET` | Vault `secret/evcharge/partners/maintenance` | maintenance-adapter | 180 ngày |
| Chứng chỉ client mTLS | Vault PKI | payment-adapter, invoice-adapter | 1 năm |
| `POSTGRES_PASSWORD`, `RABBITMQ_PASSWORD` | Vault `secret/evcharge/infra/*` | mọi service | 90 ngày |

### 7.3. Redaction trong log

Danh sách khóa bị che khi ghi log, kể cả khi lồng sâu trong object:

```
authorization · cookie · set-cookie · x-api-key · x-signature
client_secret · access_token · refresh_token · id_token · password
paymentToken · instrument.token · cardNumber · cvv · taxCode
```

Ngoài ra: **body của webhook không được log nguyên vẹn** — chỉ log `eventId`, `eventType`, `occurredAt` và độ dài payload.

---

## 8. Nhật ký kiểm toán (audit log)

Ghi bất biến (append-only), lưu **7 năm** theo yêu cầu chứng từ kế toán.

| Sự kiện ghi lại | Trường |
|---|---|
| Mọi thao tác tiền (authorize, capture, void, refund) | `actor`, `action`, `bookingId`, `amount`, `partnerRef`, `traceId`, `at` |
| Chuyển trạng thái booking | `bookingId`, `from`, `to`, `reason`, `actor`, `at` |
| Điều phối / hoàn tất work order | `workOrderId`, `vendorTicketId`, `actor`, `at` |
| Replay message từ DLQ | `queue`, `messageId`, `actor`, `lý do`, `at` |
| Thay đổi cấu hình Kong / Keycloak | `actor`, `diff`, `at` |
| Truy cập dữ liệu cá nhân từ back-office | `actor`, `driverId`, `mục đích`, `at` |

`actor` là `sub` từ token (người dùng) hoặc `client_id` (service) — **không bao giờ** ghi `"system"` chung chung.

---

## 9. Mô hình mối đe dọa (rút gọn)

| Đe dọa | Kịch bản | Biện pháp |
|---|---|---|
| **Giả mạo webhook** | Kẻ tấn công POST giả `payment.captured` để được sạc miễn phí | HMAC + timestamp + IP allowlist + đối chiếu lại số tiền với PSP trước khi chốt |
| **Replay** | Bắt được webhook hợp lệ rồi gửi lại nhiều lần | Cửa sổ timestamp 5 phút + chống trùng `Event-Id` 7 ngày |
| **Token bị đánh cắp** | Access token lộ qua log hoặc thiết bị nhiễm mã độc | TTL 5 phút + refresh rotation + kiểm `aud` + redaction trong log |
| **IDOR** | Đổi `bookingId` trong URL để xem booking người khác | Kiểm quyền theo hàng dữ liệu, trả `404` để không lộ sự tồn tại |
| **Ghi tiền hai lần** | Retry mạng tạo hai lần authorize | `Idempotency-Key` bền vững + đối soát cuối ngày |
| **Cạn nguồn tài nguyên** | Đặt lịch hàng loạt để chiếm hết công suất lưới | BR-02 giới hạn 3 booking đồng thời + rate limit + pre-auth thật (chiếm tiền thật) |
| **Đối tác bị chiếm quyền** | Đối tác bị hack, gửi dữ liệu độc hại | Validate schema chặt + `additionalProperties: false` + circuit breaker + cảnh báo bất thường |
| **Rò rỉ secret** | Lập trình viên commit `.env` | `gitleaks` trong CI + pre-commit hook + xoay ngay khi phát hiện |
| **Chèn header giả** | Gọi thẳng service, tự đặt `X-Driver-Id` | NetworkPolicy: service chỉ nhận traffic từ Kong |

---

## 10. Đối chiếu checklist M5 (Standard.md §121–125)

| Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|
| OAuth2 client credentials cho service-to-service | ✅ | §2.1, §3.1 — 5 service client |
| Ghi chú OIDC khi cần định danh người dùng | ✅ | §2.2, §2.3 — Authorization Code + PKCE; nêu đường mở rộng sang VNeID |
| Gateway thực thi xác thực (`401` khi không có token); có tài liệu rate limit | ✅ | §6, §6.1 — plugin `jwt` + `rate-limiting`; hạn mức ở [03 §12](03-thiet-ke-api.md#12-hạn-mức-rate-limit) |
| Phân biệt vai trò IdP / Gateway / AMP trên sơ đồ | ✅ | §1 — bảng so sánh + sơ đồ control plane / data plane |
| Secret lấy từ env / vault, không commit | ✅ | §7 — kèm danh mục, chu kỳ xoay, và redaction log |
