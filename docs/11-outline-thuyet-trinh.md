# 11 — Outline thuyết trình (~10 phút)

> Mục 7 của Capstone Integration Design Pack (Standard.md §65). Trọng số điểm gợi ý: kiến trúc 30 % · contract 25 % · bảo mật 20 % · test/ops 15 % · thuyết trình 10 %.

---

## Phân bổ thời gian

| Slide | Nội dung | Thời lượng | Dồn |
|---|---|---|---|
| 1 | Mở đầu — bài toán | 0:45 | 0:45 |
| 2 | Quy trình nghiệp vụ chính | 1:15 | 2:00 |
| 3 | Mô hình tích hợp & kiến trúc | 1:45 | 3:45 |
| 4 | Quyết định sync/async & resilience | 1:15 | 5:00 |
| 5 | Thiết kế API & contract | 1:30 | 6:30 |
| 6 | Bảo mật | 1:00 | 7:30 |
| 7 | Tech stack & mock đối tác | 1:00 | 8:30 |
| 8 | Kiểm thử & vận hành | 0:45 | 9:15 |
| 9 | Kết luận & khoảng trống | 0:45 | 10:00 |

Chừa thêm 3–5 phút cho hỏi đáp.

---

## Slide 1 — Bài toán (0:45)

**Tiêu đề:** EVCharge Hub — đặt lịch sạc xe điện tích hợp lưới điện, thanh toán và bảo trì

**Nội dung hiển thị:** sơ đồ ngữ cảnh C4-L1 từ [01 §3](01-tong-quan-nghiep-vu.md#3-sơ-đồ-ngữ-cảnh-c4--level-1).

**Nói:**
> Bài toán: tài xế muốn đặt trước một khung giờ sạc. Nghe đơn giản, nhưng để cam kết được khung giờ đó, hệ thống phải phối hợp với **bốn đối tác ngoài** — và mỗi đối tác có một đặc tính hoàn toàn khác nhau.
>
> Lưới điện phải trả lời **ngay** vì trạm sạc DC 120 kW là tải lớn, không thể hứa rồi rút lại. Ngân hàng cần giữ tiền lúc đặt và thu tiền sau khi sạc — hai thời điểm cách nhau nhiều giờ. Hóa đơn điện tử phụ thuộc hệ thống cơ quan thuế, chậm và hay bảo trì. Đơn vị bảo trì thì cập nhật rải rác suốt nhiều giờ.
>
> Chính sự khác biệt đó là lý do bài này không thể dùng một kiểu tích hợp duy nhất.

---

## Slide 2 — Quy trình nghiệp vụ chính (1:15)

**Nội dung hiển thị:** sequence diagram BW-01 từ [01 §4.1](01-tong-quan-nghiep-vu.md#41-sequence--nhánh-happy-path).

**Nói:**
> Đây là BW-01, quy trình chính. Chín bước, chạm ba đối tác.
>
> Điểm cần chú ý: bước 3 và bước 4 tạo thành một **saga**. Giữ công suất lưới xong mới giữ tiền. Nếu ngân hàng từ chối, ta **bắt buộc** phải trả công suất về lưới — nếu không, công suất bị giữ vô ích, và tài xế khác không đặt được.
>
> Thứ tự bồi hoàn là **ngược** với thứ tự tiến: nhả tiền trước, trả công suất sau. Lý do đơn giản — giữ tiền của khách là tác động nhạy cảm nhất, phải gỡ sớm nhất.

**Câu hỏi có thể gặp:** *"Sao không dùng transaction hai pha (2PC)?"*
> Vì đối tác ngoài không tham gia được vào 2PC — ta không kiểm soát hệ thống của họ. Saga với bồi hoàn là cách duy nhất khả thi khi ranh giới giao dịch vượt ra ngoài tổ chức.

---

## Slide 3 — Mô hình tích hợp & kiến trúc (1:45)

**Nội dung hiển thị:** sơ đồ container C4-L2 từ [02 §3](02-mo-hinh-tich-hop.md#3-sơ-đồ-container-c4--level-2).

**Nói:**
> Mô hình **lai**: hub-and-spoke ở biên qua Kong, event-driven ở lõi qua RabbitMQ.
>
> Điểm thiết kế tôi muốn nhấn: **mỗi đối tác có một adapter riêng** — đây là anti-corruption layer. Nó làm ba việc: dịch dữ liệu, đóng gói resilience, và giữ credential.
>
> Có người sẽ hỏi tại sao adapter là service riêng chứ không phải thư viện dùng chung. Lý do là **circuit breaker cần state chung**. Nếu adapter là thư viện nhúng vào 5 service, ta có 5 breaker độc lập, mỗi cái phải tự học rằng đối tác đang hỏng — chậm gấp 5 lần và tốn 5 lần lượng request vô ích. Đặt thành service riêng thì một breaker quyết định cho tất cả.

**Chỉ vào sơ đồ:** phân biệt rõ ba thành phần — Keycloak cấp token, Kong chặn ở biên, AMP quản lý vòng đời API. Ba thứ này hay bị gộp nhầm làm một.

---

## Slide 4 — Sync/async & resilience (1:15)

**Nội dung hiển thị:** ma trận sync/async ([02 §4](02-mo-hinh-tich-hop.md#4-ma-trận-quyết-định-sync--async)) rút gọn còn 4 dòng + ma trận resilience rút gọn.

**Nói:**
> Nguyên tắc chọn rất đơn giản: **có ai đang chờ không, và bước này có chặn quyết định không.**
>
> Giữ công suất lưới là **sync** vì nó chặn quyết định — không giữ được thì không được xác nhận booking.
>
> Capture tiền là **async** vì tài xế đã rút sạc và đi rồi, không ai chờ. Ở đây ta ưu tiên **không mất giao dịch** hơn là nhanh — nên có retry 5 lần và DLQ.
>
> Một chi tiết tôi muốn nhấn: `authorize` là bước **duy nhất cố ý không retry**. Vì nếu timeout, ta không biết đối tác đã tạo giao dịch hay chưa — retry mù có thể giữ tiền của khách hai lần. Thà để job đối soát dọn sau còn hơn.

---

## Slide 5 — Thiết kế API & contract (1:30)

**Nội dung hiển thị:** cây tài nguyên + một ví dụ mô hình lỗi + ảnh chụp kết quả validator.

**Nói:**
> Contract-first: 5 file OpenAPI 3.0, một cho API của ta và bốn cho phía đối tác. Validator chạy sạch 0 lỗi.
>
> Ba quyết định tôi muốn giải thích:
>
> **Một** — `POST /bookings` trả **`202`** chứ không `201`. Vì saga còn đang chạy; trả `201` là nói dối rằng tài nguyên đã sẵn sàng dùng.
>
> **Hai** — hủy booking là `POST /bookings/{id}/cancellation`, không phải `DELETE /bookings/{id}`. Booking bị hủy **vẫn phải lưu** để đối soát và xuất báo cáo — nó không hề bị xóa.
>
> **Ba** — mã lỗi có cấu trúc `EVC-{MIỀN}-{HTTP}-{LÝ_DO}`, và mã lỗi của đối tác **luôn được ánh xạ** tại adapter. `INSUFFICIENT_FUNDS` của ngân hàng không bao giờ lọt thẳng ra API của ta — nếu để lọt, ta đã vô tình biến chi tiết nội bộ của đối tác thành một phần contract công khai của mình.

---

## Slide 6 — Bảo mật (1:00)

**Nội dung hiển thị:** sơ đồ control plane / data plane từ [05 §1](05-bao-mat.md#1-phân-vai-ba-thành-phần).

**Nói:**
> OAuth2 client credentials cho máy-tới-máy, OIDC Authorization Code + PKCE cho app tài xế. PKCE là **bắt buộc** vì mobile app là public client — không giữ được secret, ai cũng dịch ngược APK được.
>
> Phần tôi muốn nhấn là **webhook**. Đây là bề mặt tấn công lớn nhất: phải mở ra Internet, không có token của ta, ai cũng POST vào được. Bốn lớp phòng thủ: IP allowlist, rate limit, HMAC-SHA256 với cửa sổ timestamp 5 phút, và chống trùng theo `Event-Id`.
>
> Chi tiết dễ làm sai nhất: phải tính HMAC trên **raw body chưa qua parse**. Parse rồi serialize lại sẽ đổi byte, và chữ ký sẽ luôn sai — rất tốn thời gian để tìm ra.

---

## Slide 7 — Tech stack & mock đối tác (1:00)

**Nội dung hiển thị:** bảng tech stack rút gọn + bảng 4 mock.

**Nói:**
> Stack theo đúng tham chiếu của khóa học: Kong, Keycloak, OpenAPI, Postman/Newman, Pact, Prometheus/Grafana/Jaeger. Backend là NestJS. Broker chọn **RabbitMQ** thay vì Kafka vì yêu cầu trọng tâm ở đây là DLQ và retry có độ trễ — RabbitMQ cho hai thứ đó gần như miễn phí qua Dead Letter Exchange.
>
> Đề bài yêu cầu tối thiểu 1 mock; tôi làm **4**, và cố ý chia làm hai loại.
>
> Hai mock dùng **Prism sinh thẳng từ contract** — không thể lệch khỏi contract về mặt vật lý.
>
> Hai mock **viết tay có state**: PSP và EVNAPI. Vì sao? Vì không có mock có state thì **không kiểm chứng được nhánh bồi hoàn saga**. Nếu `DELETE /capacity-reservations` chỉ trả `204` mà không thực sự hoàn trả công suất, bài test "đặt → bị từ chối → bồi hoàn → đặt lại slot đó" sẽ pass một cách sai lệch, và ta tưởng saga đúng trong khi thực ra mock hỏng.

---

## Slide 8 — Kiểm thử & vận hành (0:45)

**Nội dung hiển thị:** bảng 12 kịch bản E2E + trace xuyên broker.

**Nói:**
> 12 kịch bản end-to-end, trong đó **11 là nhánh lỗi** — happy path chỉ có một. Đó là tỉ lệ đúng với hệ thống tích hợp: chỗ hỏng nằm ở biên, không nằm ở luồng chính.
>
> Về observability, một chi tiết hay bị bỏ sót: phải truyền `traceparent` **qua message broker**. Không làm thì trace bị đứt tại broker, và toàn bộ nhánh bất đồng bộ trở thành trace mồ côi — mất hẳn khả năng lần ngược từ hóa đơn về tới lúc đặt lịch.

---

## Slide 9 — Kết luận & khoảng trống (0:45)

**Nội dung hiển thị:** bảng tổng kết checklist review (58 Pass / 3 Gap / 1 N-A).

**Nói:**
> Tổng kết: 62 hạng mục review, 58 đạt, 3 khoảng trống, 1 không áp dụng.
>
> Ba khoảng trống đều là *"chưa thực thi được trong môi trường hiện tại"* chứ không phải *"thiết kế thiếu"*: chưa chạy được Spectral CLI và Prism vì môi trường lab không có Node.js — tôi đã viết một validator bằng Python để thay thế tạm thời, và nó chạy sạch. Chưa chạy Newman vì chưa có code hiện thực.
>
> Nếu phải chỉ ra **hai chỗ rủi ro nhất** khi bước sang hiện thực, tôi chọn: xử lý timeout mập mờ ở bước giữ tiền, và mock phải thực sự kiểm chứng được nhánh bồi hoàn. Cả hai đều gây thiệt hại tiền bạc thật nếu làm sai, và cả hai đều dễ bị bỏ qua vì happy path vẫn chạy bình thường.

---

## Câu hỏi có thể gặp

| Câu hỏi | Trả lời ngắn |
|---|---|
| *Sao chọn RabbitMQ mà không phải Kafka?* | Yêu cầu ở đây là DLQ và retry có độ trễ, không phải thông lượng cực lớn hay replay lịch sử. RabbitMQ cho hai thứ đó qua DLX gần như miễn phí. Khi bắt đầu thu telemetry `MeterValues` thời gian thực từ hàng nghìn trụ thì mới cần Kafka — lúc đó dùng cả hai, mỗi loại cho một kiểu tải. |
| *Cursor pagination không nhảy được tới trang N, có sao không?* | Không, vì giao diện là danh sách cuộn vô hạn trên mobile và dữ liệu thay đổi liên tục. Offset pagination sẽ làm bản ghi bị lặp hoặc bỏ sót khi có booking mới chèn vào giữa lúc đang duyệt. |
| *Vì sao trả `404` thay vì `403` khi xem booking của người khác?* | `403` gián tiếp xác nhận "booking này có tồn tại", cho phép kẻ tấn công dò ra id hợp lệ. `404` không tiết lộ gì. |
| *Nếu webhook bị mất thì sao?* | Mọi webhook đều có **reconciliation job** dự phòng, quét mỗi 15 phút các giao dịch treo quá 10 phút và chủ động hỏi lại đối tác. Nguyên tắc: không bao giờ tin rằng webhook chắc chắn đến. |
| *Vì sao đối tác không nằm trong readiness probe?* | Nếu đưa vào, đối tác hóa đơn sập sẽ khiến Kubernetes rút hết pod `billing-service` khỏi load balancer — người dùng không đặt lịch được nữa chỉ vì một chức năng phụ hỏng. Đó là biến sự cố nhỏ của đối tác thành sự cố toàn hệ thống. |
| *VNeID thì tích hợp thế nào?* | Keycloak làm identity broker, VNeID là upstream OIDC provider. Kiến trúc hiện tại đã sẵn sàng — chỉ thêm identity provider trong realm, không phải sửa service nào. Nằm ngoài phạm vi bài này. |
| *Hai major version chạy song song bao lâu?* | Tối thiểu 6 tháng ở trạng thái `DEPRECATED` với header `Sunset`, rồi 1 tháng trả `410`. Tối đa 2 major version cùng lúc — muốn ra `v3` thì `v1` phải gỡ trước. |

---

## Chuẩn bị demo (nếu có thời gian)

Nếu buổi bảo vệ cho phép demo, ưu tiên theo thứ tự:

1. **Mở Redoc** hiển thị contract — chứng minh contract-first có sản phẩm thật (30 giây).
2. **Chạy validator** trước mặt hội đồng: `python3 docs/tools/validate-openapi.py docs/openapi/*.yaml` (15 giây).
3. **Kịch bản S3** — đặt lịch bị PSP từ chối, rồi đặt lại đúng slot đó thành công. Đây là **bằng chứng trực quan nhất** rằng saga bồi hoàn hoạt động (60 giây).
4. **Kịch bản S12** — gửi lại cùng `Idempotency-Key`, cho xem header `Idempotent-Replay: true` và cùng một `bookingId` (30 giây).

Nếu chỉ được chọn **một**, chọn kịch bản S3 — nó thể hiện đúng thứ khó nhất của bài toán này.
