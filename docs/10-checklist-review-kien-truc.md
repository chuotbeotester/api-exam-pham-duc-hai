# 10 — Checklist review kiến trúc

> Mục 6 của Capstone Integration Design Pack (Standard.md §64): *"Architecture review checklist (≥10 items — Pass/Gap/N-A + remediation)"*.

Ngày review: **2026-08-01** · Phiên bản contract: **1.0.0**

---

## Cách đọc

| Ký hiệu | Nghĩa |
|---|---|
| ✅ **Pass** | Đã đáp ứng, có bằng chứng dẫn chiếu được |
| ⚠️ **Gap** | Có thiết kế nhưng chưa đầy đủ, hoặc chưa được kiểm chứng thực tế |
| ➖ **N/A** | Không áp dụng cho phạm vi bài này, có nêu lý do |

Bài này là **thiết kế + contract**, chưa hiện thực code. Vì vậy các mục về hành vi runtime được đánh giá theo tiêu chí *"thiết kế đã đầy đủ và kiểm chứng được chưa"*, không phải *"đã chạy chưa"*.

---

## A · Thiết kế API (pillar 3.1)

| # | Hạng mục | Kết quả | Bằng chứng / Khắc phục |
|---|---|---|---|
| A1 | URI hướng tài nguyên, dùng danh từ, phân cấp rõ, không quá 2 cấp | ✅ Pass | [03 §2.1–2.2](03-thiet-ke-api.md#2-uri-và-tài-nguyên). Hành động phi CRUD (hủy, hoàn tiền) được mô hình hóa thành tài nguyên con thay vì động từ — [03 §2.3](03-thiet-ke-api.md#23-xử-lý-hành-động-không-phải-crud) |
| A2 | Dùng đúng HTTP method theo ngữ nghĩa | ✅ Pass | [03 §2.4](03-thiet-ke-api.md#24-chọn-http-method), có nêu rõ lý do **không** dùng `PUT`/`DELETE` ở API công khai |
| A3 | Khuôn phản hồi thống nhất `{data, meta}` | ✅ Pass | [03 §3.1](03-thiet-ke-api.md#31-thành-công); 7 schema envelope trong contract |
| A4 | Mã trạng thái HTTP dùng đúng, có ranh giới rõ giữa 400/404/409/422 | ✅ Pass | [03 §4, §4.1](03-thiet-ke-api.md#4-mã-trạng-thái-http) |
| A5 | Mô hình lỗi thống nhất, đủ để gỡ rối, không lộ thông tin nhạy cảm | ✅ Pass | [03 §3.2–3.4](03-thiet-ke-api.md#32-lỗi) — 20 mã lỗi có cấu trúc; mã lỗi đối tác được ánh xạ, không lọt ra ngoài |
| A6 | Chiến lược versioning + quy tắc tương thích ngược | ✅ Pass | [03 §5](03-thiet-ke-api.md#5-versioning-và-tương-thích-ngược) — bảng additive/breaking, vòng đời khai tử 6 tháng, kiểm soát bằng `oasdiff` trong CI |
| A7 | Thiết kế stateless | ✅ Pass | [03 §6](03-thiet-ke-api.md#6-stateless). State của saga nằm trong bảng `booking_saga_step`, không trong bộ nhớ tiến trình |
| A8 | Idempotency cho `POST` thanh toán / phía đối tác | ✅ Pass | [03 §7](03-thiet-ke-api.md#7-idempotency) + [02 §7](02-mo-hinh-tich-hop.md#7-idempotency) — cả hai chiều, có bảng hành vi đầy đủ 5 tình huống |
| A9 | Phân trang / lọc / sắp xếp cho mọi danh sách | ✅ Pass | [03 §8](03-thiet-ke-api.md#8-phân-trang-lọc-sắp-xếp) — cursor-based, có so sánh với offset và nêu lý do chọn |
| A10 | Kiểm soát đồng thời khi có cập nhật | ✅ Pass | [03 §9](03-thiet-ke-api.md#9-kiểm-soát-đồng-thời) — `ETag`/`If-Match`, trả `412`/`428` |

---

## B · Contract & tài liệu (pillar 3.4)

| # | Hạng mục | Kết quả | Bằng chứng / Khắc phục |
|---|---|---|---|
| B1 | OpenAPI 3.0 hợp lệ, không có `$ref` gãy | ✅ Pass | Chạy `python3 tools/validate-openapi.py openapi/*.yaml` → **5/5 file, 0 lỗi** |
| B2 | `components.schemas` được tái sử dụng, không định nghĩa trùng | ✅ Pass | [04 §4](04-api-contract.md#4-schema-tái-sử-dụng) — 4 tầng schema; `ErrorResponse` được `$ref` 18 lần (thêm gián tiếp qua 11 `responses.*` dùng chung), `Money` 10 lần; toàn contract khai báo 134 phản hồi 4xx/5xx |
| B3 | Mọi operation có phản hồi 4xx **và** 5xx | ✅ Pass | Validator kiểm tự động. Ngoại lệ duy nhất: `GET /health` không có 4xx — **có chủ ý**, endpoint không auth chỉ trả `200`/`503` |
| B4 | Có `example` cho request/response chính | ✅ Pass | 27 khối `examples` đặt tên. Đây là điều kiện để Prism mock trả dữ liệu có nghĩa ([07 §4.2](07-mock-services.md#42-chọn-ví-dụ-trả-về)) |
| B5 | Có quy trình contract-first và chống drift spec ↔ code | ✅ Pass | [04 §6.1](04-api-contract.md#61-quy-trình-contract-first) + [08 §3](08-kiem-thu-va-van-hanh.md#3-contract-testing) — 4 lớp: Spectral, Pact, oasdiff, kiểm đồng bộ bản nhúng |
| B6 | Có ruleset lint riêng cho dự án | ✅ Pass | [`openapi/.spectral.yaml`](openapi/.spectral.yaml) — 6 luật riêng ngoài `spectral:oas` |
| B7 | Contract mô tả **bằng lời giải thích lý do**, không chỉ liệt kê trường | ✅ Pass | Mọi schema và operation đều có `description`; các quyết định khó (`202` thay `201`, `exponent: 0`) có ghi rõ lý do |
| B8 | Bản nhúng trong tài liệu không lệch với file chuẩn | ✅ Pass | Sinh tự động bằng `tools/embed-openapi.py`; `--check` chạy trong CI. Kết quả hiện tại: **khớp** |
| B9 | Đã chạy Spectral CLI chính thức | ⚠️ **Gap** | Môi trường lab hiện tại **không có Node.js**, nên chưa chạy được `@stoplight/spectral-cli`. **Khắc phục:** đã viết validator Python thay thế (kiểm 11 loại lỗi cấu trúc, chạy sạch); ruleset Spectral đã soạn sẵn và đưa vào bước CI ở [08 §7](08-kiem-thu-va-van-hanh.md#7-cicd) — sẽ chạy ngay khi có Node |
| B10 | Đã chạy thử Prism mock | ⚠️ **Gap** | Cùng lý do — không có Node. **Khắc phục:** contract đã có đủ `example` đặt tên (điều kiện cần để Prism hoạt động) và đã được validator kiểm cấu trúc; lệnh chạy ghi ở [07 §4.1](07-mock-services.md#41-chạy) |

---

## C · Mô hình tích hợp (pillar 3.2)

| # | Hạng mục | Kết quả | Bằng chứng / Khắc phục |
|---|---|---|---|
| C1 | Chọn kiểu tích hợp có lập luận, có so sánh phương án | ✅ Pass | [02 §1.1](02-mo-hinh-tich-hop.md#11-quyết-định-hub-and-spoke-ở-biên--event-driven-ở-lõi) — bảng 4 ứng viên, nêu rõ lý do loại P2P và ESB |
| C2 | Sync/async quyết định theo từng bước nghiệp vụ, có lý do | ✅ Pass | [02 §4](02-mo-hinh-tich-hop.md#4-ma-trận-quyết-định-sync--async) — ma trận 11 bước |
| C3 | Quyết định webhook / polling / queue có tài liệu | ✅ Pass | [02 §4.1](02-mo-hinh-tich-hop.md#41-quyết-định-webhook-vs-polling-vs-queue) — kèm nguyên tắc "webhook luôn đi kèm reconciliation" |
| C4 | Data mapping giữa mô hình nội bộ và đối tác | ✅ Pass | [02 §5](02-mo-hinh-tich-hop.md#5-data-mapping-đối-tác) — 4 bảng ánh xạ; có cảnh báo cụ thể về bẫy `exponent` của VND |
| C5 | Resilience: timeout, retry, backoff, circuit breaker | ✅ Pass | [02 §6](02-mo-hinh-tich-hop.md#6-ma-trận-resilience) — ma trận 8 tích hợp, mỗi cái có tham số riêng theo đặc thù |
| C6 | DLQ cho message lỗi và message độc | ✅ Pass | [02 §8.4](02-mo-hinh-tich-hop.md#84-chính-sách-dlq) + [09 §4](09-trien-khai.md#4-cấu-hình-message-broker) — cấu hình DLX thật |
| C7 | Giảm coupling với đối tác | ✅ Pass | [02 §1.2](02-mo-hinh-tich-hop.md#12-anti-corruption-adapter--vì-sao-mỗi-đối-tác-một-service-riêng) — anti-corruption adapter riêng cho từng đối tác; [06 §4.2](06-tech-stack.md#42-partner-adapter-anti-corruption-layer) nêu rõ vì sao là service chứ không phải thư viện |
| C8 | Có xử lý giao dịch phân tán / bồi hoàn | ✅ Pass | [01 §5](01-tong-quan-nghiep-vu.md#5-saga--bồi-hoàn-compensation) — saga orchestration, thứ tự bồi hoàn ngược, mọi bước idempotent |
| C9 | Có xử lý tình huống timeout mập mờ (không rõ đối tác đã ghi nhận hay chưa) | ✅ Pass | [02 §6](02-mo-hinh-tich-hop.md#6-ma-trận-resilience) — cố ý **không retry** `authorize`; có job đối soát dọn sau; mock có núm `partialFailure` để kiểm chứng ([07 §2.4](07-mock-services.md#24-núm-điều-khiển-sự-cố-chaos-knobs)) |
| C10 | Có xử lý sự kiện đến sai thứ tự | ✅ Pass | Contract webhook bảo trì ghi rõ quy tắc last-write-wins theo `occurredAt`; kịch bản kiểm thử `out-of-order` ở [07 §5](07-mock-services.md#5-webhook-simulator) |

---

## D · Bảo mật (pillar 3.3, 3.5)

| # | Hạng mục | Kết quả | Bằng chứng / Khắc phục |
|---|---|---|---|
| D1 | OAuth2 client credentials cho service-to-service | ✅ Pass | [05 §2.1, §3.1](05-bao-mat.md#21-client-credentials--service-to-service) — 5 service client |
| D2 | OIDC khi cần định danh người dùng | ✅ Pass | [05 §2.2](05-bao-mat.md#22-authorization-code--pkce--ứng-dụng-tài-xế) — Authorization Code + PKCE, nêu rõ vì sao bắt buộc PKCE và vì sao loại implicit flow |
| D3 | Gateway thực thi xác thực (`401` khi không token) | ✅ Pass | [05 §6](05-bao-mat.md#6-chính-sách-tại-gateway) — plugin `jwt` trên mọi route trừ webhook/health |
| D4 | Rate limit có tài liệu | ✅ Pass | [03 §12](03-thiet-ke-api.md#12-hạn-mức-rate-limit) + [05 §6.1](05-bao-mat.md#61-bảng-plugin) — theo `client_id`, không theo IP |
| D5 | Phân biệt vai trò IdP / Gateway / AMP | ✅ Pass | [05 §1](05-bao-mat.md#1-phân-vai-ba-thành-phần) — bảng so sánh + sơ đồ tách control plane / data plane |
| D6 | Secret lấy từ env/vault, không commit vào repo | ✅ Pass | [05 §7](05-bao-mat.md#7-quản-lý-secret) — danh mục 8 nhóm secret, chu kỳ xoay, gitleaks trong CI |
| D7 | Bảo mật webhook chiều vào | ✅ Pass | [05 §4](05-bao-mat.md#4-bảo-mật-webhook-chiều-vào) — 4 lớp; quy tắc HMAC nêu rõ 4 điểm dễ làm sai (raw body, so sánh hằng thời gian, timestamp trong chuỗi ký, cửa sổ replay) |
| D8 | Phân quyền theo hàng dữ liệu, không chỉ theo scope | ✅ Pass | [05 §3.4](05-bao-mat.md#34-phân-quyền-theo-hàng-dữ-liệu) — nêu rõ vì sao trả `404` thay vì `403` |
| D9 | Có mô hình mối đe dọa | ✅ Pass | [05 §9](05-bao-mat.md#9-mô-hình-mối-đe-dọa-rút-gọn) — 9 kịch bản kèm biện pháp |
| D10 | Có nhật ký kiểm toán cho thao tác nhạy cảm | ✅ Pass | [05 §8](05-bao-mat.md#8-nhật-ký-kiểm-toán-audit-log) — append-only, lưu 7 năm, `actor` luôn cụ thể |
| D11 | Không có dữ liệu/credential thật trong tài liệu | ✅ Pass | Toàn bộ dùng domain `*.example`, token `*_demo`, mã số thuế giả. Tuân thủ Standard.md §131 |
| D12 | Ràng buộc "service chỉ nhận traffic từ Gateway" được thực thi | ✅ Pass | [09 §3.3](09-trien-khai.md#33-networkpolicy--ràng-buộc-bắt-buộc) — NetworkPolicy; có nêu rõ đây là điều kiện bắt buộc, không phải tùy chọn |

---

## E · Kiểm thử & vận hành (M7)

| # | Hạng mục | Kết quả | Bằng chứng / Khắc phục |
|---|---|---|---|
| E1 | Chiến lược kiểm thử phân tầng | ✅ Pass | [08 §1](08-kiem-thu-va-van-hanh.md#1-chiến-lược-kiểm-thử) — 4 tầng có mục tiêu số lượng và thời gian |
| E2 | Bộ Postman/Newman có tổ chức | ✅ Pass | [08 §2](08-kiem-thu-va-van-hanh.md#2-kiểm-thử-api-với-postman--newman) — 11 thư mục, có test script mẫu và tiêu chí thông qua |
| E3 | Contract test chặn drift | ✅ Pass | [08 §3](08-kiem-thu-va-van-hanh.md#3-contract-testing) — Pact 5 cặp consumer/provider |
| E4 | Có kịch bản kiểm thử cho **nhánh lỗi**, không chỉ happy path | ✅ Pass | [07 §6](07-mock-services.md#6-kịch-bản-kiểm-thử-end-to-end) — 12 kịch bản, 11 trong đó là nhánh lỗi/biên |
| E5 | Health check phân biệt liveness / readiness | ✅ Pass | [08 §4](08-kiem-thu-va-van-hanh.md#4-health-check) — nêu rõ vì sao phụ thuộc đối tác **không** đưa vào readiness |
| E6 | Tracing xuyên suốt, kể cả qua message broker | ✅ Pass | [08 §5.2](08-kiem-thu-va-van-hanh.md#52-trace-phải-xuyên-qua-broker) — truyền `traceparent` trong envelope, kèm mã khôi phục context |
| E7 | Metric nghiệp vụ, không chỉ metric kỹ thuật | ✅ Pass | [08 §5.3](08-kiem-thu-va-van-hanh.md#53-metric-quan-trọng) — 7 metric nghiệp vụ + 6 metric tích hợp |
| E8 | Dashboard và cảnh báo có tài liệu | ✅ Pass | [08 §5.4–5.5](08-kiem-thu-va-van-hanh.md#54-dashboard-grafana) — 5 dashboard, 8 alert có phân mức |
| E9 | Runbook cho sự cố thường gặp | ✅ Pass | [08 §6](08-kiem-thu-va-van-hanh.md#6-runbook) — 6 tình huống, có cảnh báo cụ thể về replay DLQ thanh toán |
| E10 | Có ít nhất 1 mock service của đối tác | ✅ Pass | **4 mock + 1 webhook simulator** — [07](07-mock-services.md). Vượt yêu cầu tối thiểu |
| E11 | Mock kiểm chứng được nhánh bồi hoàn saga | ✅ Pass | [07 §2.2, §3.2](07-mock-services.md#22-bất-biến-được-thực-thi) — mock có state thực thi 8 + 6 bất biến; bài test S3 chính là bằng chứng bồi hoàn chạy đúng |
| E12 | CI có cổng chặn chất lượng | ✅ Pass | [08 §7](08-kiem-thu-va-van-hanh.md#7-cicd) — 4 cổng đầu chạy dưới 90 giây |
| E13 | Đã chạy thử Newman / test tự động | ⚠️ **Gap** | Chưa có code hiện thực nên chưa chạy được. **Khắc phục:** collection đã được thiết kế chi tiết tới mức test script; sẽ chạy ở bước hiện thực. Kiểm chứng ở giai đoạn thiết kế được thực hiện bằng validator contract và kiểm tra liên kết tài liệu (xem §Kết quả kiểm chứng) |

---

## F · Triển khai (Advanced)

| # | Hạng mục | Kết quả | Bằng chứng / Khắc phục |
|---|---|---|---|
| F1 | Tích hợp API Gateway (Kong) | ✅ Pass | [09 §2.1](09-trien-khai.md#21-trích-lược-cấu-hình) + [05 §6](05-bao-mat.md#6-chính-sách-tại-gateway) — DB-less, cấu hình trong git |
| F2 | Tích hợp IdP (Keycloak) | ✅ Pass | [09 §2.1](09-trien-khai.md#21-trích-lược-cấu-hình) realm import; [05 §3](05-bao-mat.md#3-cấu-hình-keycloak-realm) |
| F3 | Triển khai Kubernetes | ✅ Pass | [09 §3](09-trien-khai.md#3-kubernetes) — namespace, Deployment, HPA, PDB, NetworkPolicy, Helm |
| F4 | Message broker | ✅ Pass | [09 §4](09-trien-khai.md#4-cấu-hình-message-broker) — RabbitMQ topic + DLX + quorum queue + fan-out 2 nhánh |
| F5 | Observability | ✅ Pass | [09 §5](09-trien-khai.md#5-observability-trên-kubernetes) — OTel Collector với tail sampling, có nêu lý do chọn tail thay vì head sampling |
| F6 | Chiến lược phát hành và rollback | ✅ Pass | [09 §6](09-trien-khai.md#6-chiến-lược-phát-hành) — migration 3 giai đoạn expand/migrate/contract |
| F7 | Đã triển khai thực tế lên cụm | ➖ **N/A** | Bài này là **thiết kế + contract**, không bao gồm hiện thực code. Manifest và Helm chart đã soạn sẵn, sẽ áp dụng ở giai đoạn hiện thực |

---

## Kết quả kiểm chứng đã chạy

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Cấu trúc OpenAPI (5 file) | `python3 docs/tools/validate-openapi.py docs/openapi/*.yaml` | ✅ **0 lỗi**, 1 cảnh báo có chủ ý (`GET /health` không có 4xx) |
| Đồng bộ bản nhúng ↔ contract | `python3 tools/embed-openapi.py --check` | ✅ **Khớp** |
| Liên kết & anchor trong tài liệu | script kiểm tra liên kết | ✅ **10 file, 0 link gãy** |
| Cú pháp sơ đồ mermaid | kiểm tra kiểu sơ đồ và cân bằng ngoặc | ✅ **24 sơ đồ hợp lệ** |
| Nhất quán số liệu ví dụ | rà thủ công theo bảng giá [01 §7.1](01-tong-quan-nghiep-vu.md#71-tham-số-giá--nguồn-duy-nhất-cho-mọi-ví-dụ) | ✅ Mọi con số dẫn xuất được từ đơn giá 5.500 đ/kWh + VAT 8 % |

---

## Tổng kết

| Nhóm | Pass | Gap | N/A | Tổng |
|---|---|---|---|---|
| A · Thiết kế API | 10 | 0 | 0 | 10 |
| B · Contract & tài liệu | 8 | 2 | 0 | 10 |
| C · Mô hình tích hợp | 10 | 0 | 0 | 10 |
| D · Bảo mật | 12 | 0 | 0 | 12 |
| E · Kiểm thử & vận hành | 12 | 1 | 0 | 13 |
| F · Triển khai | 6 | 0 | 1 | 7 |
| **Tổng** | **58** | **3** | **1** | **62** |

### Ba khoảng trống và kế hoạch khắc phục

| # | Khoảng trống | Nguyên nhân | Khắc phục | Ưu tiên |
|---|---|---|---|---|
| B9 | Chưa chạy Spectral CLI chính thức | Môi trường lab không có Node.js | Cài Node 20 → `npx @stoplight/spectral-cli lint docs/openapi/*.yaml --ruleset docs/openapi/.spectral.yaml`. Ruleset và bước CI đã soạn sẵn. Rủi ro thấp: validator Python đã bắt các lỗi cấu trúc nghiêm trọng | Cao |
| B10 | Chưa chạy thử Prism mock | Cùng nguyên nhân | `npx @stoplight/prism-cli mock docs/openapi/partner-payment.yaml` rồi `curl` một endpoint | Cao |
| E13 | Chưa chạy Newman | Chưa có code hiện thực | Chạy ở giai đoạn hiện thực, sau khi dựng xong docker-compose | Trung bình |

**Nhận định chung:** cả ba khoảng trống đều thuộc loại *"chưa thực thi được trong môi trường hiện tại"*, không phải *"thiết kế thiếu"*. Phần thiết kế và contract đã đầy đủ; các lệnh kiểm chứng đã được ghi lại để chạy ngay khi môi trường sẵn sàng. Điểm cần lưu ý nhất khi bước sang hiện thực là mục **C9** (timeout mập mờ) và **E11** (mock kiểm chứng bồi hoàn) — đây là hai chỗ dễ làm sai nhất và cũng là hai chỗ gây thiệt hại tiền bạc thật nếu sai.
