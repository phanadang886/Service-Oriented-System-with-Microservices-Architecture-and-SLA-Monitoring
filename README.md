# SLO Monitoring — Hệ thống đặt lịch khám theo kiến trúc microservices

> Môn: Khoa học Dịch vụ
> Hướng: Backend / Platform
> Nhóm: 3 người
> Thời gian: 3–4 tuần

**Chủ đề trong bảng yêu cầu:**

> Thiết kế hệ thống dịch vụ theo kiến trúc microservices kèm giám sát SLO

**Tên tiếng Anh — dùng trong CV và khi trình bày bằng tiếng Anh:**

> Designing a Service-Oriented System with Microservices Architecture and SLO Monitoring

Nghiệp vụ "đặt lịch khám" là ví dụ triển khai, chỉ dùng để minh hoạ trong phần mở đầu.

---

## 1. Bài toán

Hệ thống đặt lịch khám bệnh trực tuyến: bệnh nhân xem bác sĩ, chọn khung giờ, đặt lịch, hủy lịch. Bác sĩ xem lịch của mình. Hệ thống gửi thông báo cho cả hai bên.

**Mục tiêu:** Triển khai hệ thống với tối thiểu 4 service, API Gateway, xác thực OAuth2/JWT và đóng gói bằng Docker. Định nghĩa SLO cho từng service và giám sát bằng Prometheus và Grafana. Dùng k6 hoặc Locust để xác định mức tải bắt đầu vi phạm SLO, báo cáo kết quả và đề xuất cách mở rộng.

**Vì sao chọn nghiệp vụ này:** nó có bài toán tranh chấp dữ liệu thật — hai bệnh nhân cùng đặt một khung giờ — để kiểm chứng khả năng bảo đảm tính đúng đắn của hệ thống. Mấy bài toán tối ưu khác trong đề không có.

Có 3 bài toán khó thật, mỗi bài gắn với 1 phần kỹ thuật cần học:

| Bài toán | Vì sao khó | Kỹ thuật dùng để giải |
|---|---|---|
| 2 người cùng đặt 1 khung giờ | Phải chặn được, không được cả hai đều thành công | Ràng buộc unique partial index ở tầng database |
| Thông báo gửi lỗi, hoặc event đến trùng | Xử lý lỗi mà không mất dữ liệu, không gửi trùng | Hàng đợi Redis, retry, xử lý idempotent |
| Báo cáo vị trí nghẽn khi tải lên | Phải đo được chứ không ước lượng | Prometheus + Grafana, kiểm thử chịu tải bằng Locust |

Chọn nghiệp vụ này vì nó có bài toán thật để giải. Khi bảo vệ đồ án, có câu chuyện để nói thay vì chỉ khoe biết lắp tool.

---

## 2. Kiến trúc

```
     [Người dùng / Swagger UI / Locust]
                    │
                    ▼  (cổng 80)
            ┌───────────────┐
            │  API Gateway  │   Nginx
            │  định tuyến + │
            │  chống spam   │
            └───────┬───────┘
    ┌─────────────────┼─────────────────┐
    ▼                 ▼                 ▼
┌───────────┐   ┌───────────┐   ┌───────────┐
│  Auth     │   │  Catalog  │   │  Booking  │
│  Service  │   │  Service  │   │  Service  │
└─────┬─────┘   └─────┬─────┘   └─────┬─────┘
      │               │               │
[Postgres Auth] [Postgres Cat] [Postgres Book]
                              đặt/hủy lịch
                                    │
                              đẩy event
                                    ▼
                              ┌──────────┐
                              │  Redis   │  hàng đợi
                              └────┬─────┘
                                   │
                                   ▼
                            ┌─────────────┐
                            │ Notification│
                            │  Service    │
                            └──────┬──────┘
                                   │
                          [Postgres Notification]

[Giám sát - chạy độc lập]:
Prometheus (đọc /metrics của 4 service) ──► Grafana
```

### Giải thích các từ

- **Vi dịch vụ (microservice)**: tách hệ thống thành nhiều chương trình nhỏ, mỗi cái một việc, chạy độc lập. Ở đây 4 chương trình.
- **API Gateway (cổng vào)**: một cửa duy nhất cho mọi request từ bên ngoài. Nó dẫn đường `/api/auth/...` về đúng service. Người dùng không thấy 4 service riêng biệt.
- **Database-per-service**: mỗi service có database riêng, không dùng chung. Service A chết thì service B không bị ảnh hưởng.
- **Hàng đợi (queue)**: danh sách chờ. Booking đẩy thông tin vào đó rồi đi tiếp việc khác, không chờ. Notification lấy ra xử lý sau.
- **Idempotent**: làm lại nhiều lần thì kết quả y hệt lần đầu, không nhân bản dữ liệu.
- **SLO**: con số hứa trước về chất lượng dịch vụ, ví dụ "95% request dưới 200ms".

---

## 3. 4 service

### Service 1 — Auth

Xử lý tài khoản và xác thực người dùng.

- Đăng ký, đăng nhập
- Mật khẩu lưu dạng băm (bcrypt), không lưu dạng gốc
- Phát token JWT sau khi đăng nhập thành công
- Database `auth_db`: bảng `users`, `roles`

### Service 2 — Catalog

Danh mục dữ liệu tĩnh, đọc nhiều ít thay đổi: khoa, bác sĩ, khung giờ, bảng giá.

- Danh sách bác sĩ, lọc theo khoa
- Khung giờ khám của bác sĩ
- Database `catalog_db`: bảng `departments`, `doctors`, `time_slots`

Phần này được cache bằng **Redis** (mục 5.2) vì cùng một danh sách bác sĩ được hỏi nhiều lần mà ít khi thay đổi.

### Service 3 — Booking

Nghiệp vụ chính: đặt lịch, hủy lịch, xem lịch đã đặt.

- Database `booking_db`: bảng `appointments` với trạng thái `PENDING` / `CONFIRMED` / `CANCELLED`
- **Chặn đặt trùng bằng ràng buộc ở tầng database** (mục 5.1)
- Đặt lịch thành công thì **đẩy event vào Redis**, không gửi thông báo ngay

### Service 4 — Notification

Nhận event từ Redis và gửi thông báo cho bệnh nhân và bác sĩ.

- Database `notification_db`: bảng `notifications`, `dead_letter_events`
- Xử lý event đến trùng, event hỏng, gửi lỗi tạm
- Tầng gửi thông báo được **mô phỏng**: ghi log và lưu bảng, không dùng dịch vụ SMS thật (mục 5.3)

**Vì sao chọn Notification thay vì làm báo cáo tổng hợp:** với 3–4 tuần, phải dồn thời gian cho 4 service cùng phần giám sát. Báo cáo tổng hợp không thuộc 9 yêu cầu bắt buộc của đề bài. Notification học được kỹ năng xử lý lỗi thật — thứ sinh viên ít được học vì đồ án thường làm đúng một lần rồi xong.

---

## 4. Công nghệ

### 4.1 FastAPI

Chọn vì:
- Nhanh, xử lý nhiều request cùng lúc tốt
- Hỗ trợ `async/await` — khi một service chờ đọc database thì vẫn nhận request khác được, không đứng yên
- Tự sinh trang tài liệu API (Swagger UI) — khi bảo vệ, mở ra là thầy thấy hết endpoint, không cần slide riêng

### 4.2 Nginx

- Đóng vai cổng vào, dẫn đúng đường về đúng service
- Giới hạn số request từ 1 IP để chống spam

### 4.3 Redis — 2 việc khác nhau, đều dùng thật

**Việc 1: cache cho Catalog Service.**
Danh sách bác sĩ, khoa, khung giờ được cache trong Redis với thời hạn sống 5 phút. Hết hạn thì lấy lại từ database và cập nhật cache.

Điều kiện để cache đúng: khi bác sĩ thêm/xoá khung giờ thì phải xoá cache liên quan, nếu không người dùng sẽ thấy dữ liệu cũ.

**Việc 2: hàng đợi cho Booking → Notification.**
Booking đặt lịch xong đẩy event vào Redis. Notification lấy event ra xử lý.

Nếu không dùng hàng đợi, mỗi lần đặt lịch phải chờ gửi thông báo xong mới trả về. Khi bên gửi lỗi, người dùng đặt lịch cũng chậm theo.

### 4.4 PostgreSQL

4 database riêng: `auth_db`, `catalog_db`, `booking_db`, `notification_db`.

Dùng **Alembic** để quản lý cấu trúc bảng. Lý do: nếu không có migration, database chỉ tồn tại trên máy bạn — GV muốn chạy lại hệ thống thì không có cách nào tạo được bảng. Câu hỏi vấn đáp "cấu trúc bảng do ai định nghĩa?" rất hay gặp.

### 4.5 Docker & Docker Compose

- Mỗi service 1 `Dockerfile`
- 1 `docker-compose.yml` bật toàn bộ hệ thống bằng một lệnh
- Tránh lỗi "chạy được trên máy anh chứ không chạy trên máy em"

### 4.6 Prometheus + Grafana

Dùng `prometheus-fastapi-instrumentator` để mỗi service tự xuất số liệu ở `/metrics`.

**Cấu hình bucket — bắt buộc, không có thì phần SLO là đo bằng mắt:**

Mặc định Prometheus có mốc đo độ trễ thô, mốc cuối cùng là 10 giây. Với ngưỡng SLO 200ms thì các mốc đó quá thô, không biết chính xác request có nhanh hơn 200ms không.

```python
buckets = (0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0, 2.0)
```

### 4.7 Locust

`load/locustfile.py` giả lập hàng trăm đến hàng nghìn người dùng, tăng dần để tìm điểm hệ thống chậm.

Chạy đúng ba đoạn của mục 7.1 bằng script, không dùng nút Start trên giao diện Locust:

```powershell
# 1. Sinh tài khoản và khung giờ mới cho lượt đo này
.\.venv\Scripts\python.exe load/pool.py --users 200

# 2. Bật Locust ở chế độ web (script điều khiển qua REST API)
.\.venv\Scripts\python.exe -m locust -f load/locustfile.py `
  --host http://127.0.0.1:8080 --web-port 8089 --web-host 127.0.0.1

# 3. Chạy ba pha, ghi kết quả
.\.venv\Scripts\python.exe load/run_phases.py `
  --sample-seconds 30 --out load/.result.week3.json

# 4. Đọc kết quả và đối chiếu Prometheus trên cùng cửa sổ
.\.venv\Scripts\python.exe load/report.py load/.result.week3.json
.\.venv\Scripts\python.exe load/prom_report.py load/.result.week3.json
```

| Biến môi trường | Mặc định | Ý nghĩa |
|---|---|---|
| `LOAD_BASE_USERS` | 50 | Mức tải giữ trong pha 2 |
| `LOAD_PEAK_USERS` | 200 | Mức cuối của pha 3 |
| `LOAD_RAMP_SECONDS` | 120 | Thời gian tăng từ 1 lên mức cơ sở |
| `LOAD_HOLD_SECONDS` | 300 | Thời gian giữ tải (5 phút theo mục 7.1) |
| `LOAD_RAMP2_SECONDS` | 180 | Thời gian tăng từ mức cơ sở lên mức đỉnh |

`load/pool.py` tạo khung giờ trên ngày **sau ngày muộn nhất đã có**, nên mỗi lượt đo có dữ liệu ghi thật và không xoá dữ liệu demo. Mỗi người dùng ảo nhận 4 khung giờ riêng và tự huỷ sau khi đặt, nên lượt sau vẫn còn lượt ghi mới thay vì toàn `409` (lỗi mục 7.2).

Locust 2.48 nhận body form-encoded ở `/swarm`, không nhận JSON: gửi JSON vẫn trả HTTP 200 kèm `"Missing or invalid user_count or spawn_rate"`. `run_phases.py` xử lý việc này.

---

## 5. Ba bài toán khó và cách giải

### 5.1 Giới hạn sức chứa khung giờ

**Bài toán:** nhiều bệnh nhân cùng bấm đặt vào khung giờ 9:00 của bác sĩ Nam. Một khung giờ nhận **tối đa 3 lịch khám theo yêu cầu**.

**Cách giải:** khoá giao dịch theo từng khung giờ rồi đếm trong cùng giao dịch.

```sql
SELECT pg_advisory_xact_lock(hashtextextended(:slot_id, 0));
SELECT count(*) FROM appointments
WHERE slot_id = :slot_id AND status = 'CONFIRMED';
```

Nếu số lịch đã xác nhận đã đạt 3, Booking trả `409 SLOT_FULL`. Ngược lại thêm dòng `CONFIRMED` và ghi event trong cùng giao dịch. Khoá tự nhả khi commit hoặc rollback.

**Vì sao không còn unique index một dòng:** revision `0007` bỏ `uniq_active_slot` để một khung giờ nhận tối đa 3 bệnh nhân. Đếm và ghi phải nằm trong cùng giao dịch có khoá; nếu đếm ngoài giao dịch, hai request song song cùng thấy còn chỗ.

| | Đếm ngoài giao dịch | Đếm trong giao dịch + khoá theo slot |
|---|---|---|
| Hai request cùng thấy còn chỗ | Có | Không, request sau chờ |
| Ai bảo vệ | Code | Database |
| Đổi sức chứa | Phải sửa nhiều nơi | Một hằng số và một câu SQL |

Demo: 50 người cùng đặt một slot thì đúng **3 người nhận `201`**, 47 người nhận `409 SLOT_FULL`, và PostgreSQL giữ đúng 3 dòng `CONFIRMED`.

Replica đang chạy migration cũ vẫn có thể trả lỗi vi phạm `uniq_active_slot`; API ánh xạ lỗi đó sang `409 SLOT_FULL` để giao diện không nhận mã lỗi khác.

### 5.2 Xử lý event lỗi, event trùng

**Bài toán:** Booking đẩy event vào hàng đợi. Notification lấy ra xử lý. Có ba chuyện có thể xảy ra:

1. Notification xử lý xong thì **chưa kịp xác nhận**, và bị khởi động lại → lấy lại event cũ, gửi 2 lần
2. Event bị hỏng (JSON sai, thiếu trường) → nếu xử lý hỏng thì hàng đợi bị chặn, không event nào chạy được nữa
3. Ghi vào database lỗi tạm (mất mạng) → không nên mất event

**Cách giải:**

| Tình huống | Xử lý |
|---|---|
| Event đến 2 lần | Bảng `notifications` có khóa chính `(event_id, recipient_id)`. Ghi bằng `INSERT ... ON CONFLICT DO NOTHING` — đến lần 2 thì bỏ qua |
| Event hỏng không đọc được | Tách ra ghi vào bảng `dead_letter_events`, không chặn cả hàng đợi |
| Ghi database lỗi tạm | Không xác nhận event. Lần sau lấy lại thử ghi lại — vì đã chốt idempotent nên ghi lại nhiều lần cũng không sao |

**Vì sao khóa là cặp `(event_id, recipient_id)` chứ không chỉ `event_id`:** một sự kiện đặt lịch gửi thông báo cho **hai người** — bệnh nhân và bác sĩ. Nếu khóa chỉ `event_id`, bản ghi của bác sĩ sẽ bị coi là trùng và bị bỏ qua. Khóa phải phân biệt được từng người nhận.

**Điểm cốt lõi:** chỉ cần xử lý thành công mới xác nhận event. Đây là nguyên tắc "at-least-once" — hệ thống đảm bảo event được xử lý ít nhất một lần, và bạn làm idempotent để xử lý nhiều lần không sinh ra kết quả sai.

Câu này dùng được khi phỏng vấn hỏi "làm sao đảm bảo không mất dữ liệu khi hệ thống chết giữa chừng?"

### 5.3 Tìm ra vị trí nghẽn khi tải lên

**Bài toán:** khi chạy thật, hệ thống chậm ở đâu?

**Cách giải:** đo trước, không ước lượng.

- Prometheus thu số liệu từ cả 4 service: độ trễ, số request, tỷ lệ lỗi
- Grafana hiển thị theo cam kết SLO
- Locust tăng tải dần cho tới khi thấy ngưỡng bị phá
- So sánh trước và sau khi mở rộng

Nếu làm xong mà thấy Catalog vẫn đạt P95 < 80ms dễ dàng thì cache Redis ở mục 4.3 có thể bỏ. Nhưng đừng bỏ trước khi đo.

---

## 6. Cam kết SLO

| Service | Chỉ số | Ngưỡng |
|---|---|---|
| Auth | Tỷ lệ thành công, P95 | ≥ 99.5%, P95 < 150ms |
| Catalog | Độ trễ P95 | P95 < 80ms |
| Booking | Độ trễ P95, tỷ lệ lỗi 5xx | P95 < 200ms, lỗi < 1% |
| Notification | Độ trễ P95, độ mới thông báo | P95 < 400ms, xử lý ≤ 30 giây |

**Giải thích:**

- **P95**: sắp xếp tất cả request theo độ trễ, lấy số thứ 95 — nghĩa là 95% request nhanh hơn mốc đó. Dùng P95 thay vì trung bình vì trung bình bị che mất bởi vài request quá chậm.
- **Lỗi 5xx**: lỗi do server (500, 502, 503). Lỗi do người dùng gửi sai (4xx) không tính.
- **Độ mới thông báo**: từ lúc đặt lịch xong, bao lâu thì thông báo được gửi. Chỉ số này riêng cho phần xử lý nền.

Dashboard Grafana gồm 6 panel:
- Độ trễ: P50 / P90 / P95 / P99, ngưỡng riêng từng service
- Lưu lượng: số request mỗi giây
- Lỗi: tỷ lệ lỗi 5xx
- Bão hòa: mức dùng CPU và RAM của từng container
- Hàng đợi: số event đang chờ trong Redis Streams
- Độ mới thông báo: P95 từ lúc đặt lịch tới lúc xử lý xong

---

## 7. Kiểm thử chịu tải

### 7.1 Kịch bản Locust — 3 đoạn

1. **Tăng tải**: từ 50 người lên dần
2. **Giữ tải**: giữ nguyên một mức trong 5 phút để quan sát ổn định
3. **Tăng tiếp**: tăng tiếp để xác định điểm gãy

Chỉ làm đoạn 1 thì chưa đủ. Lúc vừa tăng tải luôn có hiện tượng "khởi động chậm" (connection chưa ấn, cache chưa đầy) — đó chưa phải giới hạn thật.

### 7.2 Lỗi phải tránh — 2 lần chạy không so sánh được

Kịch bản đặt lịch vào các khung giờ thật trong database.

- **Lần 1**: đặt hết khung giờ còn trống → tạo tải ghi thật
- **Lần 2** (để so sánh trước/sau khi mở rộng): mọi khung giờ đã có người đặt → tất cả request bị từ chối, **không còn ghi database**

Hai lần đo là hai tình huống khác nhau. Kết luận "sau khi thêm container, P95 còn 180ms" là sai về mặt phương pháp dù số ghi ra đúng.

**Cách sửa:** mỗi lần chạy phải sinh dữ liệu khung giờ mới, hoặc nạp lại dữ liệu giữa 2 lần. Ghi rõ cách làm này vào báo cáo.

### 7.3 Nói rõ giới hạn của phép đo

Máy chạy Locust cũng là máy đang chạy hệ thống. Khi biểu đồ vọt lên phải phân biệt:
- Hệ thống thật nghẽn ở đâu?
- Hay máy đo đã hết tài nguyên trước?

Nêu rõ điều này trong báo cáo. Câu này gần như chắc chắn bị hỏi khi vấn đáp.

### 7.4 Báo cáo

Chỉ ghi số đo thật sau khi chạy, không dùng số ví dụ. Nếu GV hỏi "số này lấy ở đâu" mà không trả lời được thì mất trắng cả phần giám sát.

Nội dung báo cáo: tại mức tải nào P95 vượt ngưỡng, tỷ lệ lỗi tăng bao nhiêu, nguyên nhân ở đâu.

### 7.5 Test giới hạn sức chứa khung giờ

Kịch bản riêng: 50 người cùng đặt 1 `slot_id`, kiểm tra đúng 3 booking thành công, 47 `409 SLOT_FULL` và PostgreSQL giữ đúng 3 dòng `CONFIRMED`.

Cách demo này chứng minh hệ thống **đúng**, không chỉ **nhanh**.

---

## 8. Mở rộng hệ thống

Sau khi tìm ra điểm gãy SLO, thử nghiệm:

- Chạy 3 bản container Booking: `docker compose --scale booking-service=3`
- **Phải bỏ `container_name` cố định** trong compose, vì Docker không cho nhân bản service có tên cố định
- **Không dùng** `deploy: replicas: 3` — đó là cú pháp của Docker Swarm, bản compose thường bỏ qua và không scale được gì
- Nginx chia tải với `least_conn` (đưa request tới container rảnh nhất)

Chỉ nói "hệ thống đã hồi phục về vùng đạt SLO" khi đã đo thật sau khi scale.

---

## 9. Phần bắt buộc có để hệ thống chạy ổn định

Không nằm trong đề bài, nhưng thiếu thì demo dễ hỏng giữa chừng.

### 9.1 Health check

Mỗi service có `/health` trả về "tôi còn sống". Docker Compose khai báo `healthcheck` và `depends_on: condition: service_healthy` để service sau chỉ khởi động khi service trước đã sẵn sàng.

Không có phần này, hệ thống có thể khởi động sai thứ tự và báo lỗi lúc demo.

### 9.2 Cấu hình qua biến môi trường

Chuỗi kết nối database, khóa ký JWT, cổng chạy — đọc từ biến môi trường, không viết cứng trong code.

Khóa bí mật viết cứng rồi đẩy lên Git là lỗi bảo mật bị phát hiện đầu tiên. Đây cũng là nguyên tắc "12-factor app" hay gặp trong vấn đáp.

### 9.3 Log có mã định danh request

Mỗi request sinh một mã duy nhất, ghi mã đó vào log của **tất cả** service nó đi qua. Khi có lỗi, tìm mã là biết nó đi qua đâu, mất bao lâu ở đâu.

Phân biệt rõ:
- **Metrics** (Prometheus) trả lời: *cái gì* đang hỏng
- **Log** trả lời: *tại sao* hỏng

Thiếu log thì phần giám sát chỉ mới đúng một nửa.

### 9.4 Tắt service êm ái

Khi Docker dừng container nó gửi tín hiệu dừng. FastAPI mặc định dừng ngay, có thể cắt ngang request đang xử lý dở → sinh lỗi 500 giả.

Xử lý tín hiệu này để ngập ngày làm xong request hiện tại rồi mới tắt. Nếu không, lúc chạy Locust giữa 2 lần thu đo sẽ xuất hiện lỗi không có nguyên nhân thật.

### 9.5 Kiểm thử tự động

`pytest` cho logic chính: đăng nhập, đặt lịch, giới hạn sức chứa khung giờ.

### 9.6 Giám sát cả cổng vào

Nếu giám sát 4 service mà không đo Nginx thì sẽ không thấy được timeout do Nginx đặt ra, hay hết worker. Nginx là nơi **toàn bộ** request đi qua — nếu nó là nút thắt mà không đo thì sẽ mất thời gian tìm nhầm ở service khác.

---

## 10. Phần không làm

### 10.1 Không làm phân tích dữ liệu

Đề bài không yêu cầu. Với 3–4 tuần phải dồn cho 4 service cùng phần giám sát, thêm pipeline là mất ít nhất 1 tuần.

Phần này dành cho hướng Data Engineering. Nếu sau này chuyển hướng đó, học Airflow và dbt **ngoài dự án này**, trên một dataset thật. Đừng ôm vào đồ án.

### 10.2 Giao diện — làm nhưng không tính vào phần bắt buộc

Đề bài không yêu cầu giao diện. Phần này là tự thêm, dùng để demo đẹp hơn.

**Chừa sẵn 2 thứ trong API từ tuần 1**, nếu không sẽ phải sửa lại:

1. **CORS** — cấu hình sẵn trong FastAPI. Không có thì trình duyệt chặn gọi API. Câu trả lời khi GV hỏi "vì sao cần": đây là chính sách bảo mật của trình duyệt.
2. **Phân trang** — `?page=1&limit=20`. API trả cả 5000 bác sĩ một lệnh thì giao diện không làm được gì.

**Các màn hình hiện có:**

| Màn hình | Nội dung | Người làm |
|---|---|---|
| Trang chủ | Lối tắt đặt lịch, hỏi bác sĩ, bảng giá, lịch sắp tới | Thành |
| Đăng nhập / Đăng ký (hộp thoại) | Đăng nhập, tạo tài khoản bệnh nhân hoặc bác sĩ | Thành |
| Danh sách và hồ sơ bác sĩ | Lọc theo khoa, tìm theo tên, xem hồ sơ, điểm đánh giá | Thành |
| Đặt lịch | Khám định kỳ tự xếp bác sĩ đa khoa ít lịch; khám theo yêu cầu chọn bác sĩ/khung giờ | Thành |
| Lịch của tôi | Xem, hủy lịch, trạng thái tiếp đón, gửi đánh giá | Đông |
| Bảng giá dịch vụ | Tra cứu 927 mục giá snapshot | Thành |
| Hỏi tư vấn | Hộp thư bất đồng bộ, bộ phận tư vấn hoặc bác sĩ trả lời | Thành |
| Đánh giá | Gửi điểm cho lịch đã khám, xem đánh giá công khai | Đông |
| Cá nhân | Hồ sơ bắt buộc trước khi đặt lịch | Thành |
| Tiếp đón | Lễ tân xem lịch theo chi nhánh, xác nhận check-in | Đông |
| Quản trị | Hộp yêu cầu chưa/đã xử lý, tra cứu hồ sơ bệnh nhân, phân công, phản hồi, đặt/đổi/hủy lịch hộ | Thành |

**Framework:** React + Vite. Không dùng Next.js — nó có phần render phía máy chủ và định tuyến phức tạp, nặng hơn thứ cần.

**Thiết kế MedBooking:** [Quy ước giao diện](docs/giao-dien-medbooking.md) áp dụng cho các màn hiện tại và tính năng bổ sung.

Bản web có hồ sơ bác sĩ, bảng giá dịch vụ, hộp thư hỏi đáp riêng, đánh giá lượt khám và thông tin cá nhân. Xem [kế hoạch mở rộng](docs/superpowers/plans/2026-12-14-medbooking-web.md) và [đặc tả API](docs/api-spec.md).

**Nếu kẹt thời gian, cắt theo thứ tư:** xem lịch của tôi → đặt lịch → danh sách bác sĩ. Trang đăng nhập giữ lại vì không có nó thì demo qua trình duyệt bị khó.

Demo qua Swagger UI vẫn đủ nếu không làm giao diện — FastAPI tự sinh trang tài liệu đầy đủ từ code.

---

## 11. Phân công 3 người

| | Thành | Panh | Đông |
|---|---|---|---|
| **Docker** | — | docker-compose, scale, health check, pool | — |
| **Database** | — | Alembic (tất cả DB), script seed | — |
| **Service** | Auth + Catalog + cache Redis | Booking: đặt lịch, chặn trùng, hủy | Notification + retry + idempotent |
| **Đo lường** | Nginx, rate limit, CORS | bucket Prometheus, chỉ số SLO, log mã định danh | prometheus.yml, Grafana, exporter |
| **Kiểm thử** | — | Locust, tìm điểm gãy, mở rộng | pytest, test event trùng |
| **Giao diện** | Ban đầu: đăng nhập, danh sách bác sĩ, đặt lịch; sau mở rộng trang chủ, bảng giá, hỏi bác sĩ, cá nhân, quản trị | — | Ban đầu: xem lịch của tôi; sau mở rộng đánh giá, tiếp đón |
| **Tài liệu** | README cách chạy | đoạn kết quả + mở rộng trong báo cáo | viết phần chính của báo cáo |

**Cân bằng:** cả ba người có cùng số nhóm việc chính — mỗi người một phần viết service, một phần vận hành, một phần kiểm thử. Không ai giữ cả 2 phần dễ và cả 2 phần khó.

Hai service CRUD của Thành nhẹ hơn một service tranh chấp của Panh và một service bất đồng bộ của Đông. Panh đổi lại gánh Docker cho cả nhóm.

**Vì sao gộp phần hạ tầng về một người:** hạ tầng là phần chặn tiến độ của cả nhóm — tuần 1 nếu compose không chạy được thì không ai test được gì. Chia ra sẽ tạo 3 phiên bản khác nhau rồi mất thời gian ghép, tốn hơn là dồn.

**Vì sao không chia phần Notification:** người Đông giữ trọn luồng xử lý event — đọc hàng đợi, xử lý trùng, xử lý lỗi, cho tới metrics. CV đánh giá dựa trên hiểu sâu một luồng trọn vẹn.

### Khối lượng ước lượng

Ước lượng theo 8 giờ/ngày, 5 ngày/tuần, cho người làm lần đầu:

| Người | Khoảng giờ | Phần nặng nhất | Mức rủi ro trượt |
|---|---|---|---|
| Thành | ~75h | Giao diện ban đầu 3 màn hình (~30h) | Trung bình. Người chưa viết React có thể mất 40h |
| Panh | ~67h | Không có khối nào lớn — nhiều việc nhỏ, đều phải hiểu sâu | Thấp nhất. Không có phần nào may mắn mới xong |
| Đông | ~60h | Grafana + viết báo cáo | Cao. Tuần 3 dễ trượt vì Prometheus và biểu đồ lạ |

**Rủi ro của phần hạ tầng:** tuần 1 nếu kẹt thì cả nhóm đứng yên. Làm khung compose xong trước ngày hết tuần 1, nếu không kịp thì báo ngay.

**Nếu thấy Thành kẹt:** chia một màn hình giao diện sang cho Đông. Đó là cách rẻ nhất, không đụng phần lõi.

### Chia câu hỏi khi vấn đáp

Chuẩn bị trước, đừng để đến lúc vấn đáp mới đứa nhau:

| GV hỏi về | Người trả lời |
|---|---|
| Tranh chấp, transaction, tính đúng đắn | **Panh** |
| Hàng đợi, retry, event trùng, xử lý lỗi | **Đông** |
| Docker, mở rộng, cách đo SLO | **Panh** |
| API, caching, Nginx, xác thực | **Thành** |
| Grafana, biểu đồ, báo cáo số liệu | **Đông** |

Chi tiết theo tuần: xem `PHAN-CONG.xlsx`.

---

## 12. Kế hoạch 4 tuần

| Tuần | Công việc |
|---|---|
| 1 | docker-compose + Alembic + script seed + Auth + Catalog + schema Booking + prometheus.yml |
| 2 | Booking + chặn trùng + test tranh chấp + Notification + Nginx + cache Redis + khung giao diện (mock) |
| 3 | bucket Prometheus + chỉ số SLO + Locust + Notification retry/idempotent + Grafana + giao diện nối API |
| 4 | Tìm điểm gãy + mở rộng + pytest + báo cáo + giao diện + vấn đáp |

**Giao diện làm ở tuần 2–3, không đụng tuần 4.** Vì `docs/api-spec.md` đã chốt đủ đầy đủ nên dựng giao diện với dữ liệu giả được ngay ở tuần 2, không phải chờ API xong.

**Tuần 3 là tuần khó nhất** — nhiều thứ lạ lẽn cùng lúc (Prometheus query, Grafana dashboard, metrics).

Nếu 3 người đều đã quen Docker và Linux thì rút còn 3 tuần. Nếu chưa quen, cần đủ 4 tuần.

---

### 12.1 Mở rộng bản web sau mốc 4 tuần

| Hạng mục | Tiêu chí nghiệm thu |
|---|---|
| Hồ sơ bác sĩ và bảng giá | Mở từ danh sách, tra cứu theo bác sĩ/chuyên khoa, dùng cùng mức phí Catalog và luồng đặt lịch. |
| Hỏi tư vấn | Bệnh nhân gửi câu hỏi cho bộ phận tư vấn hoặc hồ sơ bác sĩ đã liên kết; người nhận trả lời trong hộp thư. |
| Đánh giá | Bệnh nhân gửi một điểm cho mỗi lịch đủ điều kiện. Hồ sơ chỉ hiển thị điểm tổng hợp. |
| Thông tin cá nhân | Bệnh nhân và bác sĩ phải điền đủ hồ sơ để sử dụng các tính năng tài khoản. Email đăng nhập chỉ đọc. |
| Kiểm thử | Chạy kiểm thử quyền truy cập, migration trên PostgreSQL và luồng web trong Docker. |

### 12.2 Mở rộng nghiệp vụ phòng khám

Xem [kế hoạch mở rộng phòng khám](docs/superpowers/plans/2026-12-14-clinic-workflow.md). Chặng 1 mở rộng Catalog, Auth và Booking để quản lý chi nhánh và tiếp đón. Đích kiến trúc gồm bảy service: Auth, Catalog, Booking, Notification, Billing, Clinical và Laboratory. Billing, Clinical và Laboratory thuộc các chặng sau. Thanh toán QR và đối soát giao dịch ngân hàng nằm trong hướng phát triển, chưa triển khai ở bản này.

Sau khi đăng ký hoặc đăng nhập, bệnh nhân và bác sĩ thiếu dữ liệu phải hoàn tất **Cá nhân**. Auth quản lý hồ sơ trong `auth_db`; người dùng sửa hồ sơ của mình, còn email đăng nhập chỉ đọc. Lễ tân và quản trị không phải điền hồ sơ mở rộng. Xem [kế hoạch hồ sơ](docs/superpowers/plans/2026-12-14-profile-onboarding.md). Dùng dữ liệu hư cấu khi chạy demo.

Sau khi cập nhật stack demo local, chạy `python scripts/seed_demo_receptionist.py` để tạo tài khoản lễ tân cho **Chi nhánh chính**. Tạo tài khoản quản trị demo bằng `python scripts/seed_demo_admin.py --gateway-port 8080 --postgres-port 5432`; thông tin đăng nhập nằm trong `.pytest_cache/medbooking-admin-8080.json`. Thông tin đăng nhập nằm trong `.pytest_cache/medbooking-reception-8080.json`. Đặt lịch mới cho ngày hiện tại, đăng nhập bằng tài khoản lễ tân và mở **Tiếp đón**. Lịch tạo trước chặng này chưa có chi nhánh nên không xuất hiện trong danh sách tiếp đón.

## 13. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Khởi động sai thứ tự, demo fail | Health check từ sớm (mục 9.1) |
| Số đo trong báo cáo không tái tạo được | Dùng Alembic + script seed, không tạo bảng tay |
| Chạy Locust 2 lần không so sánh được | Sinh dữ liệu mới mỗi lần chạy (mục 7.2) |
| Đoán nguyên nhân nghẽn mà không có số liệu | Cấu hình rõ kích thước connection pool, ghi lại giá trị đã thử |
| Không đo Nginx nên tìm nhầm chỗ nghẽn | Thêm exporter cho Nginx (mục 9.6) |
| Máy hết RAM khi chạy 3 bản container | Giảm số người ảo, hoặc chạy tuần tự từng phần |
| Ổ C đầy, Docker không khởi động được | **Cấm ghi vào ổ C.** Đã trỏ Docker sang ổ D — kiểm tra lại trước khi chạy thử |
| Hết thời gian vì làm thêm phần tự thêm | Cắt phân tích dữ liệu và giao diện (mục 10) |

---

## 14. Ghi vào CV

**Tên dự án**

> Hệ thống đặt lịch khám trực tuyến — kiến trúc vi dịch vụ và giám sát SLO

*Dự án môn Khoa học Dịch vụ — yêu cầu: thiết kế và triển khai hệ thống dịch vụ theo kiến trúc microservices kèm giám sát SLO.*

**Công nghệ**

Python, FastAPI, PostgreSQL, Redis, Nginx, Docker, Prometheus, Grafana, Locust, Alembic

**Mô tả — chỉ ghi những phần thực sự đã làm**

- Thiết kế 4 vi dịch vụ độc lập (FastAPI + PostgreSQL riêng từng service) sau một cổng vào Nginx, xác thực JWT, cache danh mục bằng Redis, đóng gói Docker Compose.
- Xử lý tranh chấp đặt lịch tại tầng database bằng ràng buộc unique partial index, kèm kiểm thử 50 request đồng thời trên cùng một khung giờ chứng minh không xảy ra đặt trùng.
- Xây luồng xử lý bất đồng bộ bằng hàng đợi Redis, xử lý idempotent theo khóa `(event_id, recipient_id)`, cơ chế thử lại khi ghi dữ liệu lỗi và bảng dead letter cho event hỏng.
- Thiết lập Prometheus + Grafana giám sát theo cam kết SLO, dùng Locust dò tải xác định điểm gãy, thử nghiệm phương án mở rộng ngang.

**Về định hướng**

Dự án thuộc hướng **Backend / Platform**. Nếu muốn hướng Data Engineering thì cần học thêm Airflow, dbt, Spark và cách làm việc với dữ liệu lớn — dự án này chưa đủ phạm vi đó.

---

## 15. Các tài liệu khác

| File | Nội dung |
|---|---|
| `SRS.docx` | Yêu cầu hệ thống phải làm gì, đạt tiêu chuẩn gì — mở rộng của mục 5–6 |
| `HUONG-DAN-NEWBIE.docx` | Bản đồ bộ tài liệu: đọc gì trước, khi nào mở file nào + checklist trước khi nộp |
| `PHAN-CONG.xlsx` | Chia việc theo tuần, danh mục API, câu hỏi cần hỏi GV |
| `docs/api-spec.md` | Đặc tả endpoint từng service — đọc trước khi code |
| `docs/architecture.md` | Sơ đồ kiến trúc chi tiết + quyết định thiết kế |
| `docs/ghi-chu-quyet-dinh.md` | 11 quyết định kỹ thuật và lý do |
| [`docs/bao-cao-du-an.md`](docs/bao-cao-du-an.md) | Báo cáo chung: kiến trúc, quyết định kỹ thuật, số liệu thực nghiệm và SLO |
| [`docs/ket-qua-kiem-thu.md`](docs/ket-qua-kiem-thu.md) | Kết quả chạy thật, cách tái hiện và dữ liệu cần thu để viết báo cáo |
| `AGENT.md` | Context dự án cho AI hỗ trợ |

## 16. Hướng dẫn cài đặt và khởi chạy hệ thống (1 câu lệnh)

> Mục này do **Thành** phụ trách theo phân công, giúp GV hoặc thành viên mới clone dự án về là có thể chạy thử ngay.

### 16.1 Yêu cầu môi trường
* **Hệ điều hành**: Windows 10/11, Linux, hoặc macOS.
* **Docker Desktop**: Phiên bản mới nhất (đã bật WSL 2 backend trên Windows).
* **Lưu ý ổ đĩa**: Dung lượng trống tối thiểu 5 GB. Trên Windows, **bắt buộc trỏ Disk image location của Docker Desktop sang ổ D** (ví dụ `D:\DockerData`) để tránh làm tràn ổ C hệ thống.

---

### 16.2 Khởi động toàn bộ hệ thống bằng 1 câu lệnh

**Bước 1**: Tạo file cấu hình từ mẫu:
```bash
cp .env.example .env
# Trên PowerShell Windows:
Copy-Item .env.example .env
```

Thay các giá trị `<change your secret>` trong `.env` trước khi chạy. Dùng khóa JWT ngẫu nhiên ít nhất 32 byte và mật khẩu riêng cho PostgreSQL, Grafana. Dùng ký tự an toàn cho URL trong mật khẩu PostgreSQL vì Compose nhúng mật khẩu vào chuỗi kết nối.

**Bước 2**: Khởi động toàn bộ hệ sinh thái (4 microservices, Postgres, Redis, Nginx, Prometheus, Grafana):
```bash
docker compose up --build -d --wait
```

**Bước 3**: Kiểm tra trạng thái các container:
```bash
docker compose ps
```
Các container có health check phải báo `healthy`; Nginx exporter chỉ cần báo `Up`. Sau đó nạp dữ liệu mẫu theo mục 16.4 và thử luồng nghiệp vụ qua giao diện hoặc gateway.

---

### 16.3 Danh sách đường dẫn truy cập nhanh

| Thành phần | Địa chỉ truy cập | Ghi chú |
|---|---|---|
| **MedBooking** | `http://localhost:3001` | Giao diện đặt lịch, gọi API qua gateway |
| **API Gateway (Nginx)** | `http://localhost:8080/health` | Định tuyến các API `/api/*`; xem [đặc tả API](docs/api-spec.md) |
| **Prometheus** | `http://localhost:9090` | Dashboard giám sát số liệu và target scrape |
| **Grafana** | `http://localhost:3000` | Dashboard `clinic-sla`; tài khoản `admin`, mật khẩu theo `GRAFANA_ADMIN_PASSWORD` khi khởi tạo volume |

Compose không công bố cổng `8001`–`8004` của từng service. Gọi API qua cổng `8080`.

---

### 16.4 Nạp dữ liệu mẫu (seed)

Danh mục khoa và bác sĩ lấy từ nguồn công khai (xem `data/SOURCES.md`).
Giá khám, khung giờ và tài khoản thử là dữ liệu **mô phỏng**.

Chạy từ thư mục gốc sau khi PostgreSQL khởi động và migration của Auth, Catalog, Booking đã chạy.
Cài `pip install -r requirements-dev.txt` vào môi trường Python dùng để chạy script.
Nếu seed báo `ConnectionTimeout` ở `localhost:5432`, kiểm tra `docker compose ps postgres` và cổng công bố trước khi chạy lại. Xem [nhật ký kiểm thử](docs/ket-qua-kiem-thu.md#lỗi-gặp-khi-chạy-seed) để đối chiếu nguyên nhân và cách tái hiện.

**Chỉ dùng `--reset` trên DB thử nghiệm.** Cờ này xoá dữ liệu trong `users`, `departments`, `doctors`, `time_slots`, `appointments` và `booking_outbox` nếu bảng tồn tại. Cờ này không xoá sự kiện đã được đưa vào Redis Streams.

```bash
# Lần đầu hoặc nạp bổ sung; mô tả khoa được đồng bộ từ CSV
python scripts/seed.py

# Xoá dữ liệu cũ rồi nạp lại — chỉ dùng trên DB thử nghiệm
python scripts/seed.py --reset

# Kiểm chứng dòng 9: chạy thêm lượt thứ hai, không reset
python scripts/seed.py --check-idempotent
```

Kết quả mong đợi trên DB trống hoặc sau `--reset`:

| Bảng | Số dòng |
|---|---|
| `departments` | 8 |
| `doctors` | 60 |
| `time_slots` | 7200 (60 bác sĩ × 10 ngày × 12 khung) |
| `users` | 12 (1 ADMIN, 1 DOCTOR, 10 PATIENT) |
| `appointments` | 20 |

Script xoá cache `catalog:*` sau khi nạp để giao diện thấy dữ liệu mới.
Lần nạp đầu và `--reset` tạo khung giờ cho 10 ngày làm việc kế tiếp (khoảng 2 tuần).
Khi nạp lại không reset, script dùng ngày khung giờ sớm nhất đã có của các bác sĩ trong CSV làm mốc.
Khi khung giờ demo đã qua, dùng `python scripts/seed.py --start-date YYYY-MM-DD` trên DB demo để nạp đợt mới. Chọn ngày trong tương lai. Lệnh bổ sung khung giờ và lịch hẹn mẫu, giữ dữ liệu đã có.
`--check-idempotent` dùng cùng lịch khung giờ cho hai lượt, so sánh số dòng rồi hoàn tác lượt kiểm tra.
Khi số dòng không đổi, script in `DAT: luot 2 khong doi so ban ghi.`
Nếu số dòng thay đổi, script in bảng bị ảnh hưởng và trả mã lỗi `1`.
Khi đo tải, dùng `load/pool.py` để tạo bộ dữ liệu riêng cho từng lượt thay vì reset dữ liệu demo.

Ba DB lưu bằng ba giao dịch riêng. Nếu có lỗi lúc commit, script báo DB nào đã lưu thành công. Kiểm tra lại dữ liệu trước khi chạy tiếp.

---

### 16.5 Hướng dẫn kiểm tra nhanh luồng Auth & Catalog

#### 1. Đăng ký và Đăng nhập (Auth Service)
* **Đăng ký tài khoản bệnh nhân**:
  * Gửi `POST /api/auth/register` với body:
    ```json
    {
      "email": "benhnhan@example.com",
      "password": "matkhau123",
      "full_name": "Nguyễn Văn Nam",
      "role": "PATIENT"
    }
    ```
  * Nhận kết quả `201 Created` kèm thông tin người dùng (mật khẩu đã được mã hóa bcrypt an toàn).
* **Đăng nhập lấy JWT Token**:
  * Gửi `POST /api/auth/login` với email và password vừa tạo.
  * Nhận token `access_token` có hiệu lực trong 3600 giây (1 giờ).
  * Gửi header `Authorization: Bearer <token>` khi gọi các API yêu cầu xác thực.
* **Hoàn tất hồ sơ trước khi đặt lịch**: trên web, điền đủ mục **Cá nhân**. Nếu gọi API, gửi `PUT /api/auth/me/profile` theo [đặc tả hồ sơ](docs/api-spec.md#get-put-apiauthmeprofile) rồi dùng `session.access_token` trong phản hồi. Token chưa hoàn tất hồ sơ nhận `403 PROFILE_INCOMPLETE` khi gọi API đặt lịch.

#### 2. Xem danh mục và tìm kiếm (Catalog Service)
* **Lấy danh sách khoa**: Gọi `GET /api/catalog/departments?page=1&limit=20`.
* **Lấy danh sách bác sĩ & lọc theo khoa**: Gọi `GET /api/catalog/doctors?department_id=<id_khoa>&page=1&limit=20`.
* **Tìm kiếm bác sĩ theo tên**: Gọi `GET /api/catalog/doctors?q=Minh`.
* **Xem khung giờ khám còn trống**: Gọi `GET /api/catalog/doctors/{id}/slots`.

Trên stack thử đã nạp dữ liệu, chạy `python scripts/check_booking.py --gateway http://localhost:18080` để kiểm tra đặt, hủy, đặt lại và bản ghi thông báo. Dùng địa chỉ gateway của stack thử vì lệnh tạo tài khoản và lịch hẹn.

Mục **Hỏi tư vấn** nhận câu hỏi cho bộ phận tư vấn hoặc hồ sơ có `user_id` liên kết với tài khoản `DOCTOR`. Để demo, dùng hồ sơ và tài khoản thử nghiệm, không dùng danh tính bác sĩ thật. Xem [cách chuẩn bị tài khoản trả lời](docs/giao-dien-medbooking.md#dữ-liệu-demo-hỏi-bác-sĩ).

---

### 16.6 Các lỗi thường gặp và cách khắc phục

1. **Lỗi `docker : The term 'docker' is not recognized`**:
   * *Nguyên nhân*: Chưa bật hoặc chưa cài Docker Desktop.
   * *Khắc phục*: Cài Docker Desktop, bật ứng dụng cho đến khi góc trái hiện `Engine running`.
2. **Lỗi `permission denied while trying to connect to docker_engine`**:
   * *Nguyên nhân*: Docker Desktop chưa mở hoặc Windows chưa cập nhật quyền người dùng.
   * *Khắc phục*: Mở ứng dụng Docker Desktop, hoặc restart máy tính một lần nếu mới cài đặt.
3. **Lỗi cổng `8080` đã được dùng**:
   * *Khắc phục*: Đổi `GATEWAY_PORT` trong `.env` rồi chạy lại Compose. Dùng cổng mới khi gọi trực tiếp gateway.
4. **Cách dừng và dọn dẹp hệ thống**:
   * Dừng tạm thời (giữ dữ liệu DB): `docker compose down`
   * Chỉ trên project thử nghiệm: `docker compose down -v` xóa volume PostgreSQL, Redis, Prometheus và Grafana của project đó.
