# 00 — Mục lục & chuỗi artifact

Bộ tài liệu **Integration Design Pack** cho bài thực hành khóa học *API Design & Integration*.

**Chủ đề:** Trạm sạc xe điện / thiết bị điện tử công suất — đặt lịch sạc → lưới điện & đối tác thanh toán → đơn vị bảo trì.

---

## 1. Mục lục

| # | Tài liệu | Nội dung | Trả lời yêu cầu nào |
|---|---|---|---|
| **00** | *(file này)* | Mục lục, chuỗi artifact, cách đọc | — |
| **01** | [Tổng quan nghiệp vụ](01-tong-quan-nghiep-vu.md) | Domain, actor, BW-01/BW-02, saga & bồi hoàn, state machine, quy tắc nghiệp vụ, bảng giá | *"Xác định quy trình nghiệp vụ chính có tích hợp với Đối tác"* |
| **02** | [Mô hình tích hợp & luồng xử lý](02-mo-hinh-tich-hop.md) | Hub-and-spoke + event-driven, mapping EVNICT, ma trận sync/async, data mapping, resilience, idempotency, DLQ | *"Mô hình tích hợp, luồng xử lý"* |
| **03** | [Chuẩn thiết kế API](03-thiet-ke-api.md) | URI, method, envelope, mô hình lỗi, status code, versioning, stateless, idempotency, phân trang, ETag, rate limit | *"Dự thảo thiết kế API tuân thủ các tiêu chuẩn của khóa học"* |
| **04** | [Tài liệu API & Contract](04-api-contract.md) | Danh mục endpoint, ánh xạ endpoint ↔ nghiệp vụ, schema tái dùng, quản trị contract, **bản nhúng OpenAPI** | ⭐ *"Sản phẩm đầu ra: Tài liệu API"* |
| **05** | [Bảo mật & nền tảng](05-bao-mat.md) | Phân vai IdP/Gateway/AMP, OAuth2 + OIDC, realm Keycloak, bảo mật webhook, plugin Kong, secret, audit, mô hình đe dọa | Pillar 3.3 & 3.5 |
| **06** | [Bộ công nghệ](06-tech-stack.md) | Bảng công nghệ, lý do chọn broker, chiến lược mock, danh sách dịch vụ, cấu trúc repo | *"Xác định bộ công nghệ để triển khai tất cả các dịch vụ"* |
| **07** | [Dịch vụ giả lập đối tác](07-mock-services.md) | 4 mock + webhook simulator, bất biến, chaos knobs, dữ liệu giả lập, 12 kịch bản E2E | *"bao gồm ít nhất 1 dịch vụ giả lập của đối tác"* |
| **08** | [Kiểm thử & vận hành](08-kiem-thu-va-van-hanh.md) | Chiến lược test, Postman/Newman, contract test, health check, observability, runbook, CI/CD | Module M7 |
| **09** | [Triển khai](09-trien-khai.md) | Docker Compose, Kubernetes, Helm, NetworkPolicy, cấu hình broker, OTel, chiến lược phát hành | **Advanced** (Standard.md §84–89) |
| **10** | [Checklist review kiến trúc](10-checklist-review-kien-truc.md) | 62 hạng mục Pass/Gap/N-A + kế hoạch khắc phục + kết quả kiểm chứng đã chạy | Design Pack mục 6 |
| **11** | [Outline thuyết trình](11-outline-thuyet-trinh.md) | Kịch bản 9 slide ~10 phút, câu hỏi có thể gặp, thứ tự demo | Design Pack mục 7 |

### File contract

| File | Vai trò |
|---|---|
| [`openapi/openapi.yaml`](openapi/openapi.yaml) | ⭐ **Nguồn chuẩn** — EVCharge Hub Platform API v1 |
| [`openapi/partner-payment.yaml`](openapi/partner-payment.yaml) | Contract phía PSP / ngân hàng |
| [`openapi/partner-grid.yaml`](openapi/partner-grid.yaml) | Contract phía EVNAPI (giữ công suất lưới) |
| [`openapi/partner-einvoice.yaml`](openapi/partner-einvoice.yaml) | Contract phía hóa đơn điện tử |
| [`openapi/partner-maintenance.yaml`](openapi/partner-maintenance.yaml) | Contract phía đơn vị bảo trì |
| [`openapi/.spectral.yaml`](openapi/.spectral.yaml) | Ruleset lint contract |

### Công cụ

| File | Công dụng |
|---|---|
| [`tools/validate-openapi.py`](tools/validate-openapi.py) | Validator OpenAPI 3.0 chỉ cần `pyyaml` — dùng khi môi trường không có Node |
| [`tools/embed-openapi.py`](tools/embed-openapi.py) | Đồng bộ bản nhúng trong `04` với file `.yaml` chuẩn |

---

## 2. Chuỗi artifact

Chuỗi này là yêu cầu của Standard.md §49–53: thiết kế phải **nhất quán xuyên suốt**, mỗi mắt xích lấy đầu vào từ mắt xích trước.

```mermaid
graph LR
    A["<b>01</b><br/>Nghiệp vụ<br/><i>BW-01 · BW-02 · saga</i>"]
    B["<b>02</b><br/>Mô hình tích hợp<br/><i>sync/async · resilience</i>"]
    C["<b>03</b><br/>Chuẩn API<br/><i>quy tắc thiết kế</i>"]
    D["<b>04 + openapi.yaml</b><br/>Contract<br/><i>đặc tả máy đọc</i>"]
    E["<b>05</b><br/>Bảo mật<br/><i>OAuth2 · Kong · Vault</i>"]
    F["<b>06 + 07</b><br/>Tech stack & mock"]
    G["<b>08 + 09</b><br/>Test · Ops · Triển khai"]
    H["<b>10 + 11</b><br/>Review & thuyết trình"]

    A --> B --> C --> D --> E --> F --> G --> H
    D -.->|"sinh mock từ contract"| F
    B -.->|"kịch bản lỗi cần kiểm chứng"| G
    A -.->|"quy tắc nghiệp vụ cần test"| G

    style D fill:#1a7f5a,color:#fff
    style A fill:#1a5f8a,color:#fff
```

### 2.1. Kiểm tra tính nhất quán của chuỗi

Mỗi hàng dưới đây phải khớp từ trái sang phải. Đây là bảng dùng khi review — lệch ở đâu là dấu hiệu thiết kế bị đứt đoạn.

| Khái niệm nghiệp vụ (01) | Pattern tích hợp (02) | Endpoint (04) | Bảo mật (05) | Mock (07) | Test (08) |
|---|---|---|---|---|---|
| Giữ công suất lưới | Sync, timeout 3s, CB | `POST /capacity-reservations` | client_credentials, scope `grid.reserve` | `mock-evnapi` có state | S2 |
| Giữ tiền | Sync + webhook | `POST /authorizations` | client_credentials + mTLS | `mock-psp` có state | S3, S12 |
| Bồi hoàn saga | Idempotent, retry 5 | `POST /void`, `DELETE /capacity-reservations/{id}` | cùng credential | bất biến #2 (grid), #4 (psp) | S3, S4, S7 |
| Capture theo kWh | Async, queue, DLQ | `POST /capture` | client_credentials | `tok_visa_capture_fail_demo` | S5 |
| Phát hành hóa đơn | Async, retry 24h, DLQ | `POST /invoices` | API key + mTLS | `mock-einvoice` (Prism) | S6 |
| Điều phối bảo trì | Event → sync dispatch | `POST /work-orders` | client_credentials | `mock-maintenance` (Prism) | S7 |
| Cập nhật tiến độ | Webhook, sai thứ tự | `POST /webhooks/partners/maintenance` | HMAC-SHA256 | `webhook-simulator` | S9, S10 |

---

## 3. Cách đọc theo mục đích

| Bạn muốn | Đọc theo thứ tự |
|---|---|
| **Hiểu tổng thể** (đọc lần đầu) | 00 → 01 → 02 → 04 §1–3 → 06 |
| **Chấm điểm bài thực hành** | 10 (checklist) → 01 → 02 → 04 → 06 → 07 |
| **Bắt đầu hiện thực code** | 04 + `openapi.yaml` → 06 → 09 → 02 §6 (resilience) → 08 |
| **Review thiết kế API** | 03 → 04 → `openapi.yaml` → 10 §A, §B |
| **Review bảo mật** | 05 → 10 §D → 02 §7 (idempotency) |
| **Chuẩn bị bảo vệ** | 11 → 10 → các sơ đồ trong 01, 02 |

---

## 4. Đối chiếu với đề bài

| Yêu cầu đề bài | Đáp ứng tại |
|---|---|
| Chọn chủ đề là một miền nghiệp vụ riêng biệt | [01 §1](01-tong-quan-nghiep-vu.md#1-bối-cảnh--phạm-vi) — EVCharge Hub, vận hành trạm sạc |
| Xác định quy trình nghiệp vụ chính có tích hợp Đối tác | [01 §4](01-tong-quan-nghiep-vu.md#4-quy-trình-nghiệp-vụ-chính) — BW-01 (9 bước, 3 đối tác) và BW-02 |
| — Mô hình tích hợp, luồng xử lý | [02](02-mo-hinh-tich-hop.md) toàn bộ |
| — Dự thảo thiết kế API theo chuẩn khóa học | [03](03-thiet-ke-api.md) + [04](04-api-contract.md) |
| — **Sản phẩm đầu ra: Tài liệu API** | ⭐ [04](04-api-contract.md) + [`openapi/openapi.yaml`](openapi/openapi.yaml) và 4 contract đối tác |
| Xác định tech stack cho tất cả dịch vụ | [06](06-tech-stack.md) |
| — Tối thiểu 1 mock service của đối tác | [07](07-mock-services.md) — **4 mock + 1 webhook simulator** |
| *(Advanced)* Kong + Keycloak | [05 §6](05-bao-mat.md#6-chính-sách-tại-gateway), [09 §2.1](09-trien-khai.md#21-trích-lược-cấu-hình) |
| *(Advanced)* Kubernetes | [09 §3](09-trien-khai.md#3-kubernetes) |
| *(Advanced)* Message broker | [02 §8](02-mo-hinh-tich-hop.md#8-kiến-trúc-messaging--dlq), [09 §4](09-trien-khai.md#4-cấu-hình-message-broker) |
| *(Advanced)* Observability | [08 §5](08-kiem-thu-va-van-hanh.md#5-observability), [09 §5](09-trien-khai.md#5-observability-trên-kubernetes) |

### Đối chiếu 6 pillar (Standard.md §21–30)

| Pillar | Nội dung | Đáp ứng tại |
|---|---|---|
| **3.1** API Design | REST, URI, error model, versioning, stateless, idempotency, phân trang | [03](03-thiet-ke-api.md) — checklist đối chiếu ở [03 §13](03-thiet-ke-api.md#13-đối-chiếu-checklist-m2-standardmd-97105) |
| **3.2** System Integration | Hub-and-spoke, event-driven, data mapping, retry/timeout/CB/DLQ | [02](02-mo-hinh-tich-hop.md) — checklist ở [02 §9](02-mo-hinh-tich-hop.md#9-đối-chiếu-checklist-m4-standardmd-111115) |
| **3.3** OAuth2 & Security | client_credentials, OIDC, JWT/scope, rate limit, secret | [05](05-bao-mat.md) — checklist ở [05 §10](05-bao-mat.md#10-đối-chiếu-checklist-m5-standardmd-121125) |
| **3.4** OpenAPI & Docs | Contract-first, mock, review contract, chống drift | [04](04-api-contract.md) + [`openapi/`](openapi/) |
| **3.5** AMP / IdP / Gateway | Phân vai rõ 3 thành phần, Vault | [05 §1](05-bao-mat.md#1-phân-vai-ba-thành-phần), [05 §7](05-bao-mat.md#7-quản-lý-secret) |
| **3.6** Reference stack | Kong, Keycloak, broker, Postman/Newman, Prometheus/Grafana/Jaeger | [06](06-tech-stack.md) — đối chiếu ở [06 §9](06-tech-stack.md#9-đối-chiếu-với-stack-tham-chiếu-của-khóa-học-standardmd-148160) |

### Đối chiếu 7 mục Capstone Integration Design Pack (Standard.md §57–65)

| # | Yêu cầu | Đáp ứng tại |
|---|---|---|
| 1 | `openapi.yaml` đã review | [`openapi/openapi.yaml`](openapi/openapi.yaml) + checklist review contract [04 §6.3](04-api-contract.md#63-checklist-review-contract) |
| 2 | Sơ đồ kiến trúc (context + container) | [01 §3](01-tong-quan-nghiep-vu.md#3-sơ-đồ-ngữ-cảnh-c4--level-1) (C4-L1), [02 §3](02-mo-hinh-tich-hop.md#3-sơ-đồ-container-c4--level-2) (C4-L2) — tổng 24 sơ đồ mermaid |
| 3 | Bảng mapping EVNICT và quyết định pattern/auth | [02 §2](02-mo-hinh-tich-hop.md#2-bảng-mapping-evnict) |
| 4 | Ghi chú bảo mật & resilience | [05](05-bao-mat.md) + [02 §6](02-mo-hinh-tich-hop.md#6-ma-trận-resilience) |
| 5 | Bộ test & ops | [08](08-kiem-thu-va-van-hanh.md) + [07 §6](07-mock-services.md#6-kịch-bản-kiểm-thử-end-to-end) |
| 6 | Checklist review kiến trúc (≥10 mục) | [10](10-checklist-review-kien-truc.md) — **62 mục** |
| 7 | Thuyết trình ~10 phút | [11](11-outline-thuyet-trinh.md) |

---

## 5. Quy ước trong bộ tài liệu

| Quy ước | Nội dung |
|---|---|
| **Ngôn ngữ** | Tiếng Việt; thuật ngữ kỹ thuật giữ nguyên tiếng Anh (idempotency, circuit breaker, saga, client credentials…) |
| **Thời gian** | Mọi mốc thời gian trong API và ví dụ là **UTC** |
| **Tiền tệ** | VND, số nguyên đồng (không có đơn vị nhỏ hơn) |
| **Số liệu ví dụ** | Dẫn xuất từ bảng giá duy nhất ở [01 §7.1](01-tong-quan-nghiep-vu.md#71-tham-số-giá--nguồn-duy-nhất-cho-mọi-ví-dụ) |
| **Dữ liệu** | Toàn bộ **giả lập** — domain `*.example`, token `*_demo`, mã số thuế giả (Standard.md §131) |
| **Nguồn chuẩn contract** | File `.yaml`; bản nhúng trong `04 §9` là bản sao sinh tự động |

---

## 6. Chạy kiểm chứng

```bash
# Từ thư mục docs/ — chỉ cần Python 3 và pyyaml
python3 tools/validate-openapi.py openapi/*.yaml   # cấu trúc 5 contract
python3 tools/embed-openapi.py --check             # bản nhúng có khớp không

# Khi có Node.js
npx @stoplight/spectral-cli lint openapi/*.yaml --ruleset openapi/.spectral.yaml
npx @redocly/cli lint openapi/openapi.yaml
npx @stoplight/prism-cli mock openapi/partner-payment.yaml
```

Kết quả chạy gần nhất: [10 §Kết quả kiểm chứng đã chạy](10-checklist-review-kien-truc.md#kết-quả-kiểm-chứng-đã-chạy).
