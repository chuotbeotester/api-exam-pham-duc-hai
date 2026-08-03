# 07 — Dịch vụ giả lập đối tác (mock services)

> Artifact chain: [Contract](04-api-contract.md) → [Tech stack](06-tech-stack.md) → **[Mock services]** → [Test & Ops](08-kiem-thu-va-van-hanh.md)

Đáp ứng yêu cầu đề bài: *"bao gồm ít nhất 1 dịch vụ giả lập (mock service) của đối tác"*. Bài này làm **4 mock + 1 trình phát webhook**, đủ để chạy toàn bộ BW-01 và BW-02 end-to-end mà không cần bất kỳ hệ thống ngoài nào.

---

## 1. Tổng quan

| Mock | Kiểu | Cổng | Có state? | Chaos knobs | Contract nguồn |
|---|---|---|---|---|---|
| `mock-psp` | Express + TypeScript | 4010 | ✅ | ✅ | [`partner-payment.yaml`](openapi/partner-payment.yaml) |
| `mock-evnapi` | Express + TypeScript | 4011 | ✅ | ✅ | [`partner-grid.yaml`](openapi/partner-grid.yaml) |
| `mock-einvoice` | Prism | 4012 | ❌ | ⚠️ hạn chế | [`partner-einvoice.yaml`](openapi/partner-einvoice.yaml) |
| `mock-maintenance` | Prism | 4013 | ❌ | ⚠️ hạn chế | [`partner-maintenance.yaml`](openapi/partner-maintenance.yaml) |
| `webhook-simulator` | CLI script | — | — | ✅ | — |

### 1.1. Vì sao hai loại mock

| | **Prism (sinh từ contract)** | **Express có state (viết tay)** |
|---|---|---|
| Công sức | Gần như bằng không — trỏ vào file YAML là chạy | Vài trăm dòng mỗi mock |
| Luôn khớp contract | ✅ Tự động | ⚠️ Phải tự giữ đồng bộ (có contract test kiểm) |
| Diễn được ràng buộc trạng thái | ❌ Không | ✅ Có |
| Kiểm chứng được saga bồi hoàn | ❌ Không | ✅ Có |
| Mô phỏng lỗi có kiểm soát | Hạn chế | ✅ Đầy đủ |

**Quy tắc chọn:** đối tác nào mà **hành vi có trạng thái là điểm cần kiểm chứng** thì viết mock có state. Còn lại dùng Prism.

Cụ thể: không thể kiểm chứng nhánh bồi hoàn saga nếu `DELETE /capacity-reservations/{id}` không thực sự trả lại công suất, hay nếu `void` không thực sự chuyển khoản giữ tiền sang `VOIDED`. Prism sẽ luôn trả cùng một `example` bất kể chuyện gì đã xảy ra trước đó — vô dụng cho mục đích này.

---

## 2. `mock-psp` — đối tác thanh toán

Mock quan trọng nhất: nắm giữ luồng tiền và là nơi kiểm chứng idempotency.

### 2.1. Trạng thái được mô phỏng

```mermaid
stateDiagram-v2
    [*] --> PENDING: POST /authorizations (thẻ 3-DS)
    [*] --> AUTHORIZED: POST /authorizations (thẻ thường)
    [*] --> DECLINED: thẻ trong danh sách từ chối
    PENDING --> AUTHORIZED: webhook 3-DS
    AUTHORIZED --> CAPTURED: POST /capture (toàn bộ)
    AUTHORIZED --> PARTIALLY_CAPTURED: POST /capture (một phần)
    AUTHORIZED --> VOIDED: POST /void
    AUTHORIZED --> EXPIRED: quá expiresAt
    PARTIALLY_CAPTURED --> CAPTURED: capture tiếp
    CAPTURED --> [*]
    VOIDED --> [*]
    DECLINED --> [*]
```

### 2.2. Bất biến được thực thi

Mock **từ chối** mọi thao tác vi phạm các quy tắc sau — đây chính là giá trị của việc viết tay:

| # | Bất biến | Vi phạm trả về |
|---|---|---|
| 1 | Chỉ capture được khoản đang `AUTHORIZED` hoặc `PARTIALLY_CAPTURED` | `409 AUTHORIZATION_NOT_CAPTURABLE` |
| 2 | Tổng capture ≤ số tiền đã authorize | `422 CAPTURE_EXCEEDS_AUTHORIZATION` |
| 3 | Không void được khoản đã capture toàn bộ | `409 ALREADY_CAPTURED` |
| 4 | **Void là idempotent** — void cái đã void trả `200` với trạng thái hiện tại | `200` |
| 5 | Tổng refund ≤ tổng capture | `422 REFUND_EXCEEDS_CAPTURE` |
| 6 | Cùng `Idempotency-Key` + cùng body → trả kết quả cũ, **không** tạo giao dịch mới | `200/201` + `Idempotent-Replay: true` |
| 7 | Cùng `Idempotency-Key` + khác body → từ chối | `409 IDEMPOTENCY_KEY_REUSED` |
| 8 | Khoản giữ quá `expiresAt` không capture được | `409 AUTHORIZATION_EXPIRED` |

> Bất biến số 4 và số 6 là thứ **bắt buộc phải có mock có state mới kiểm chứng được**. Không có chúng thì không chứng minh được rằng chính sách retry ở [02 §6](02-mo-hinh-tich-hop.md#6-ma-trận-resilience) là an toàn.

### 2.3. Dữ liệu giả lập — token thanh toán

Token quyết định hành vi, cho phép kiểm thử mọi nhánh mà không cần cấu hình gì:

| Token | Hành vi |
|---|---|
| `tok_visa_4242_demo` | Authorize thành công ngay → `AUTHORIZED` |
| `tok_visa_3ds_demo` | Trả `PENDING`, gửi webhook `payment.authorized` sau 3 giây |
| `tok_visa_declined_demo` | `402 INSUFFICIENT_FUNDS` — kiểm nhánh **E3** (bồi hoàn công suất) |
| `tok_visa_expired_demo` | `402 CARD_EXPIRED` |
| `tok_visa_timeout_demo` | Không phản hồi trong 30 giây — kiểm timeout và circuit breaker |
| `tok_visa_flaky_demo` | Lỗi `503` hai lần đầu rồi thành công — kiểm retry có backoff |
| `tok_visa_capture_fail_demo` | Authorize được nhưng capture luôn `500` — kiểm nhánh **E6** (DLQ) |

### 2.4. Núm điều khiển sự cố (chaos knobs)

Điều khiển qua endpoint quản trị `POST /__admin/chaos` — **không nằm trong contract đối tác**, chỉ tồn tại ở mock:

```bash
# Thêm độ trễ 4 giây cho mọi request (vượt timeout 5s? chưa — dùng để thử biên)
curl -X POST localhost:4010/__admin/chaos \
  -H 'Content-Type: application/json' \
  -d '{"latencyMs": 4000}'

# 30% request trả 503 — kiểm circuit breaker
curl -X POST localhost:4010/__admin/chaos \
  -d '{"errorRate": 0.3, "errorStatus": 503}'

# Gửi mỗi webhook 3 lần — kiểm chống trùng theo Event-Id
curl -X POST localhost:4010/__admin/chaos \
  -d '{"duplicateWebhooks": 3}'

# Không gửi webhook nữa — kiểm reconciliation job có bù được không
curl -X POST localhost:4010/__admin/chaos -d '{"dropWebhooks": true}'

# Đặt lại
curl -X DELETE localhost:4010/__admin/chaos
```

| Núm | Kiểu | Kiểm chứng điều gì |
|---|---|---|
| `latencyMs` | integer | Cấu hình timeout có đúng không |
| `errorRate` + `errorStatus` | float + integer | Ngưỡng mở circuit breaker, backoff có jitter |
| `duplicateWebhooks` | integer | Chống trùng theo `Event-Id` |
| `dropWebhooks` | boolean | Reconciliation job — kênh dự phòng cho webhook |
| `webhookDelayMs` | integer | Xử lý sự kiện đến trễ / sai thứ tự |
| `partialFailure` | boolean | Trả `500` **sau khi** đã ghi state — mô phỏng timeout mập mờ, kiểm `Idempotency-Key` |

> `partialFailure` mô phỏng tình huống khó chịu nhất trong tích hợp thanh toán: giao dịch **đã được tạo** phía đối tác nhưng ta nhận `500` và không biết điều đó. Đây chính là lý do `payment-adapter` **không retry trên `authorize`** ([02 §6](02-mo-hinh-tich-hop.md#6-ma-trận-resilience)) mà để job đối soát dọn sau.

### 2.5. Bộ khung hiện thực

```typescript
// mocks/mock-psp/src/idempotency.ts
// Middleware idempotency — trái tim của mock này.
import { createHash } from 'node:crypto';
import type { Request, Response, NextFunction } from 'express';

type Entry = { state: 'in_progress' | 'done'; bodyHash: string; status?: number; body?: unknown };
const store = new Map<string, Entry>();

const hashBody = (b: unknown) =>
  createHash('sha256').update(JSON.stringify(b ?? {})).digest('hex');

export function idempotency(req: Request, res: Response, next: NextFunction) {
  const key = req.header('Idempotency-Key');
  if (!key) {
    return res.status(400).json({ code: 'IDEMPOTENCY_KEY_REQUIRED', message: 'Missing Idempotency-Key header.' });
  }

  const bodyHash = hashBody(req.body);
  const existing = store.get(key);

  if (existing) {
    if (existing.bodyHash !== bodyHash) {
      return res.status(409).json({ code: 'IDEMPOTENCY_KEY_REUSED', message: 'Key already used with a different body.' });
    }
    if (existing.state === 'in_progress') {
      return res.status(409).set('Retry-After', '2').json({ code: 'REQUEST_IN_PROGRESS', message: 'A request with this key is being processed.' });
    }
    // Phát lại nguyên phản hồi cũ — đây là điều làm cho retry an toàn.
    return res.status(existing.status!).set('Idempotent-Replay', 'true').json(existing.body);
  }

  store.set(key, { state: 'in_progress', bodyHash });

  const originalJson = res.json.bind(res);
  res.json = (body: unknown) => {
    store.set(key, { state: 'done', bodyHash, status: res.statusCode, body });
    return originalJson(body);
  };

  next();
}
```

---

## 3. `mock-evnapi` — đối tác lưới điện

### 3.1. Mô hình công suất

Mock giữ một bảng công suất khả dụng theo **điểm đấu nối × khung giờ 30 phút**:

```typescript
// mocks/mock-evnapi/src/capacity.ts
// Trần công suất theo giờ — mô phỏng giờ cao điểm của lưới.
const HEADROOM_KW: Record<string, number> = {
  default: 250,
};

// Giờ cao điểm (UTC 10:00–13:00 ≈ 17:00–20:00 giờ Việt Nam) chỉ còn 40% công suất.
function headroomFor(loadPointCode: string, slotStartUtc: Date): number {
  const base = HEADROOM_KW[loadPointCode] ?? HEADROOM_KW.default;
  const hourUtc = slotStartUtc.getUTCHours();
  const isPeak = hourUtc >= 10 && hourUtc < 13;
  return isPeak ? base * 0.4 : base;
}
```

### 3.2. Bất biến được thực thi

| # | Bất biến | Kiểm chứng điều gì |
|---|---|---|
| 1 | Tổng công suất đã giữ trong một khung giờ ≤ trần khả dụng | Nhánh **E1** — `409 CAPACITY_NOT_AVAILABLE` |
| 2 | `DELETE` **thực sự** trả công suất về bể chung | **Nhánh bồi hoàn saga** — nếu không, đặt-hủy vài lần là hết công suất giả |
| 3 | `DELETE` là idempotent — xóa cái đã xóa vẫn `204` | Chính sách retry 5 lần cho bước bồi hoàn |
| 4 | `409` kèm `alternatives[]` gợi ý khung giờ thật sự còn chỗ | Trải nghiệm người dùng khi bị từ chối |
| 5 | Reservation tự hết hạn sau `toTs` + 15 phút | Quy tắc **BR-07** |
| 6 | Cùng `externalRef` → trả reservation cũ | Chống tạo trùng khi retry |

> Bất biến số 2 là điểm mấu chốt. Nếu mock chỉ trả `204` mà không hoàn trả công suất, bài test "đặt → PSP từ chối → bồi hoàn → đặt lại slot đó" sẽ **thất bại một cách sai lệch**, và ta sẽ tưởng saga hỏng trong khi thực ra mock hỏng.

### 3.3. Dữ liệu giả lập — điểm đấu nối

| `loadPointCode` | Trần công suất | Mục đích |
|---|---|---|
| `LP-HN-CG-0015-01` | 250 kW | Trường hợp bình thường |
| `LP-HN-CG-0015-02` | 120 kW | Chỉ vừa đủ 1 trụ — dễ tạo tình huống `409` |
| `LP-HN-LB-0007-01` | 400 kW | Trạm lớn |
| `LP-HN-XX-9999-99` | 0 kW | **Luôn** `409` — kiểm nhánh E1 một cách xác định |
| *(mã không tồn tại)* | — | `404` — kiểm ánh xạ lỗi ở adapter |

### 3.4. Chaos knobs

Giống `mock-psp`, thêm:

| Núm | Kiểm chứng |
|---|---|
| `alwaysUnavailable` | Nhánh E1 chạy được mọi lúc |
| `slowRelease` | `DELETE` chậm 10 giây — kiểm hàng đợi bồi hoàn không chặn luồng chính |
| `phantomReservation` | Trả `504` **sau khi** đã tạo reservation — mô phỏng timeout mập mờ, kiểm job dọn reservation mồ côi |

---

## 4. `mock-einvoice` và `mock-maintenance` — Prism

### 4.1. Chạy

```bash
npx @stoplight/prism-cli mock docs/openapi/partner-einvoice.yaml    -p 4012 -h 0.0.0.0
npx @stoplight/prism-cli mock docs/openapi/partner-maintenance.yaml -p 4013 -h 0.0.0.0
```

Trong `docker-compose.yml`:

```yaml
mock-einvoice:
  image: stoplight/prism:5
  command: mock -h 0.0.0.0 -p 4012 /specs/partner-einvoice.yaml
  volumes:
    - ./docs/openapi:/specs:ro     # mount thẳng contract — không có bản sao nào để lệch
  ports: ["4012:4012"]
```

### 4.2. Chọn ví dụ trả về

Prism trả về `example` khai báo trong contract. Client chọn ví dụ cụ thể bằng header:

```bash
# Lấy ví dụ "rejected" thay vì ví dụ mặc định
curl localhost:4012/invoices/bkg_01J8XJ9PQS \
  -H 'Prefer: example=rejected'

# Ép trả về mã lỗi cụ thể
curl -X POST localhost:4012/invoices \
  -H 'Prefer: code=422' \
  -H 'Idempotency-Key: 11111111-1111-4111-8111-111111111111' \
  -H 'Content-Type: application/json' -d @invoice.json
```

Đây chính là lý do mọi response quan trọng trong contract đối tác **đều có `example` đặt tên** — chúng không phải để trang trí tài liệu mà là dữ liệu điều khiển mock.

### 4.3. Giới hạn cần biết

| Giới hạn | Cách bù |
|---|---|
| Không nhớ state giữa các request | Chấp nhận — hai đối tác này không có bất biến trạng thái cần kiểm chứng |
| Không tự gửi webhook | Dùng `webhook-simulator` (§5) |
| Không mô phỏng độ trễ/lỗi ngẫu nhiên | Dùng `toxiproxy` chèn giữa adapter và mock khi cần thử resilience |

Prism có kiểm tra request **có đúng contract không** (validation proxy) — nếu adapter gửi payload sai schema, Prism trả `422` ngay. Đây là một lớp contract test miễn phí ở chiều gọi đi.

---

## 5. `webhook-simulator`

Prism không gửi webhook được, nên phần bất đồng bộ do script này đảm nhiệm. Nó cũng dùng để kiểm thử bảo mật webhook.

```bash
# Gửi webhook hợp lệ
npm run webhook -- --partner psp --event payment.authorized \
  --data '{"authId":"auth_5f2c9a1b","merchantRefId":"bkg_01J8XJ9PQR","status":"AUTHORIZED"}'

# Gửi 3 lần cùng eventId — phải chỉ xử lý 1 lần
npm run webhook -- --partner maintenance --event workorder.status_changed --repeat 3

# Chữ ký sai — phải nhận 401
npm run webhook -- --partner psp --event payment.captured --bad-signature

# Timestamp cũ 10 phút — phải nhận 401 (ngoài cửa sổ 5 phút)
npm run webhook -- --partner einvoice --event invoice.issued --timestamp-offset -600

# Gửi sai thứ tự — COMPLETED trước IN_PROGRESS
npm run webhook -- --partner maintenance --scenario out-of-order
```

Phần ký:

```typescript
// mocks/webhook-simulator/src/sign.ts
import { createHmac } from 'node:crypto';

export function sign(secret: string, timestamp: number, rawBody: string): string {
  // Timestamp phải nằm TRONG chuỗi được ký; nếu không, kẻ tấn công đổi được
  // timestamp mà chữ ký vẫn hợp lệ.
  return createHmac('sha256', secret).update(`${timestamp}.${rawBody}`).digest('hex');
}
```

---

## 6. Kịch bản kiểm thử end-to-end

Bốn mock cộng lại cho phép chạy trọn vẹn các kịch bản sau — đây là bằng chứng thiết kế tích hợp hoạt động được:

| # | Kịch bản | Cấu hình mock | Kỳ vọng |
|---|---|---|---|
| **S1** | Happy path BW-01 | mặc định, `tok_visa_4242_demo` | Booking `CONFIRMED` → sạc → `CAPTURED` → hóa đơn có `cqtCode` |
| **S2** | Lưới hết công suất (E1) | `loadPointCode: LP-HN-XX-9999-99` | `409` + `alternatives[]`; **không** gọi PSP |
| **S3** | PSP từ chối (E3) | `tok_visa_declined_demo` | Booking `REJECTED`; công suất **đã được trả lại** — kiểm bằng cách đặt lại đúng slot đó thành công |
| **S4** | Hủy muộn (E4) | mặc định, hủy trước giờ hẹn 1 tiếng | Phí hủy 125.453 đ; hoàn 501.811 đ; công suất được trả |
| **S5** | Capture lỗi (E6) | `tok_visa_capture_fail_demo` | Sau retry → `billing.capture.dlq`; booking `PAYMENT_FAILED`; phiên sạc vẫn được ghi nhận |
| **S6** | Hóa đơn bị từ chối (E7) | `Prefer: code=422` | Vào `invoice.issue.dlq`; **thanh toán không bị ảnh hưởng** |
| **S7** | Trụ hỏng khi đang có booking (E8) | `webhook-simulator` bắn fault | Work order được tạo; booking bị hủy có bồi hoàn; cả tiền và công suất đều được trả |
| **S8** | Circuit breaker | `errorRate: 0.8` trên mock-psp | Breaker mở sau ~20 request; trả `503` + `Retry-After`; half-open sau 30s |
| **S9** | Webhook trùng lặp | `duplicateWebhooks: 3` | Chỉ xử lý 1 lần; hai lần sau trả `200` với `duplicate: true` |
| **S10** | Webhook bị mất | `dropWebhooks: true` | Reconciliation job phát hiện trong 15 phút và tự đồng bộ trạng thái |
| **S11** | Timeout mập mờ | `partialFailure: true` | Không tạo giao dịch trùng; job đối soát phát hiện và dọn |
| **S12** | Retry an toàn | Gửi lại cùng `Idempotency-Key` | Nhận `Idempotent-Replay: true`; **không** tạo booking hay giao dịch thứ hai |

Cách chạy bằng Newman và tiêu chí đánh giá: [08-kiem-thu-va-van-hanh.md §2](08-kiem-thu-va-van-hanh.md#2-kiểm-thử-api-với-postman--newman).

---

## 7. Chống drift giữa mock và contract

Mock viết tay có nguy cơ lệch khỏi contract. Ba lớp phòng thủ:

| Lớp | Cách làm | Chạy khi nào |
|---|---|---|
| 1 | Mock Prism **mount thẳng file contract** — không thể lệch về mặt vật lý | Luôn luôn |
| 2 | Mock viết tay validate phản hồi của chính mình bằng schema từ contract (`ajv` + schema trích từ YAML) khi chạy ở chế độ test | Trong CI |
| 3 | Pact contract test giữa adapter (consumer) và mock (provider) | Mỗi lần push |

Lớp 2 hiện thực gọn:

```typescript
// mocks/mock-psp/src/contract-guard.ts
// Chỉ bật khi CONTRACT_GUARD=true (CI). Bắt lỗi mock trả sai schema.
import Ajv from 'ajv';
import { loadSchema } from './load-contract';

const ajv = new Ajv({ strict: false });

export function assertMatchesContract(schemaName: string, payload: unknown) {
  if (process.env.CONTRACT_GUARD !== 'true') return;
  const validate = ajv.compile(loadSchema(schemaName));
  if (!validate(payload)) {
    throw new Error(
      `mock-psp trả về dữ liệu không khớp contract ${schemaName}: ` +
        JSON.stringify(validate.errors),
    );
  }
}
```
