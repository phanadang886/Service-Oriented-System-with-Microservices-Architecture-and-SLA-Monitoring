# SLO Monitoring — Nhật ký kiểm thử

## 01/12/2026 — Kiểm chứng tuần 1

**Phạm vi:** build và khởi động sạch, migration, seed, luồng Auth/Catalog qua API Gateway, ràng buộc Booking và giám sát cơ bản. Đây là kết quả kiểm thử chức năng và hạ tầng.

**Môi trường:** Windows 11 Pro, Intel Core i5-1145G7 (4 nhân, 8 luồng), RAM 15,7 GiB; Docker Engine `28.4.0`, Compose `v2.39.2-desktop.1`, PostgreSQL `16.15`, Python host `3.14.0`. Docker báo 8 CPU và khoảng 7,6 GiB RAM khả dụng; file dữ liệu Docker Desktop nằm ở ổ D. Kiểm thử trên nhánh `panh`, commit nền `de825d7`, có thay đổi seed và test trong working tree.

**Dữ liệu:** danh mục 8 khoa, 60 bác sĩ từ nguồn công khai. Giá, khung giờ, tài khoản và lịch hẹn là dữ liệu mô phỏng ([nguồn và quy tắc sinh dữ liệu](../data/SOURCES.md)). Dùng Compose project riêng `slo-week1-check` với volume `slo-week1-check_pg-data` để được phép thử `--reset`. Sau khi lấy kết quả, dừng stack thử và bật lại stack chính, không reset volume chính.

### Lỗi gặp khi chạy seed

`psycopg.errors.ConnectionTimeout: connection timeout expired` trên cả `::1:5432` và `127.0.0.1:5432`. Script chạy trên Windows nên kết nối qua cổng PostgreSQL công bố ra `localhost`. `docker compose ps -a` cho thấy container PostgreSQL của dự án đang `Exited`; các container còn chạy thuộc dự án khác. Lỗi xảy ra ở bước kết nối, trước khi script chạy `TRUNCATE` hoặc ghi dữ liệu. Sau khi khởi động stack kiểm thử, xác nhận PostgreSQL `healthy` và port `5432` được công bố, seed chạy thành công với cùng cấu hình host.

### Kết quả quan sát được

| Hạng mục | Bằng chứng |
|---|---|
| Docker Compose | `docker compose config --quiet` trả mã `0`. Build và `up --wait` thành công với 10 thành phần: 4 service, Nginx, PostgreSQL, Redis, Prometheus, Grafana và frontend. Cả 4 service, PostgreSQL và Redis có health check `healthy`. |
| Database-per-service | Một instance PostgreSQL có `auth_db`, `catalog_db`, `booking_db`, `notification_db`. Alembic ở Auth: `1522999f3520`; Catalog: `ebde18d25caa`; Booking: `0002`. `notification_db` tồn tại, chưa có bảng nghiệp vụ do migration Notification chưa có. |
| Dòng 8 — Seed | Trên PostgreSQL thử nghiệm sau `--reset`: 8 khoa, 60 bác sĩ, 3.600 khung giờ, 12 tài khoản, 20 lịch hẹn (16 `CONFIRMED`, 4 `CANCELLED`). 3.600 = 60 bác sĩ × 5 ngày làm việc × 12 khung 30 phút/ngày (bản seed 5 ngày; hiện mở rộng 10 ngày, 7.200 khung). |
| Dòng 9 — Chạy lại | Lượt kiểm tra trong `--check-idempotent` in `DAT: luot 2 khong doi so ban ghi.` Một lần gọi script riêng sau đó, không `--reset`, cũng ghi `0 lich hen moi`; cả sáu số đếm giữ nguyên. Truy vấn `GROUP BY ... HAVING count(*) > 1` cho 0 nhóm trùng theo tên khoa, (khoa, tên bác sĩ), (bác sĩ, bắt đầu, kết thúc), email và `slot_id` của lịch `CONFIRMED`. |
| Booking — Chặn đặt trùng ở DB | 10 kết nối PostgreSQL đồng thời thử ghi `CONFIRMED` cho cùng một `slot_id`: **1 commit, 9 bị từ chối** với SQLSTATE `23505` từ `uniq_active_slot`; còn đúng 1 dòng `CONFIRMED` (đo trước revision `0007`, khi sức chứa còn 1). Sau khi hủy dòng đó trong giao dịch thử, ghi lịch xác nhận mới được; đọc thấy `[CANCELLED, CONFIRMED]`. Dọn dữ liệu thử, còn 0 dòng cho `slot_id` này. |
| Auth qua Gateway | Đăng ký `201`; đăng nhập đúng `200` và có bearer JWT; `/api/auth/me` có token trả `200`, cùng ID với tài khoản vừa tạo. Sai mật khẩu trả `401 INVALID_CREDENTIALS`; `/me` thiếu token trả `401 UNAUTHORIZED`. |
| Catalog qua Gateway | `departments`, `doctors`, `doctors/{id}/slots` trả `200`. Với `limit=2`, mỗi trang có 2 mục; tổng lần lượt là 8 khoa, 60 bác sĩ và 60 khung giờ của bác sĩ được chọn. Redis trả `PONG`; thấy 3 key `catalog:*` sau 3 lần đọc. |
| Health và truy cập | Gateway `/health`, Booking và Notification `/health` qua gateway, frontend `/`, Prometheus `/-/ready` và Grafana `/api/health` đều trả HTTP `200`. Grafana báo tiến trình hoạt động; chưa kiểm chứng dashboard SLO. |
| Prometheus | Với 1 replica/service: `auth`, `catalog`, `booking`, `notification` đều `UP` trên `/metrics`. Prometheus cũng scrape chính nó. |
| Scale Booking | `--scale booking-service=3` cho 3 container Booking `healthy`, Prometheus tự thấy 3 target Booking `UP` qua Docker DNS. `/api/booking/health` qua gateway vẫn trả `200`. |
| Pytest | `23 passed, 19 warnings in 69.15s` trên host. 9 test seed dùng SQLite trong bộ nhớ; kiểm chứng PostgreSQL thật được ghi riêng ở trên. Cảnh báo gồm deprecation và khoá JWT của cấu hình test ngắn. |

**Stack chính sau kiểm thử:** gateway HTTP `200`, 4 target ứng dụng `UP`. Đọc DB chính thấy 8 khoa, 60 bác sĩ, 3.600 khung giờ, 20 lịch hẹn và 14 user. Số `12 users` trong bảng là kết quả seed sạch ở volume thử nghiệm.

### Cách tái hiện

Chạy từ thư mục gốc, với `.env` đã cấu hình. Hai stack dùng cùng cổng host mặc định; dừng stack chính trước khi bật stack thử. Chỉ chạy `--reset` sau khi đã xác nhận `localhost:5432` đang trỏ tới PostgreSQL của project thử nghiệm.

```powershell
docker compose -p slo-week1-check config --quiet
docker compose -p slo-week1-check up --build -d --wait --wait-timeout 120
docker compose -p slo-week1-check ps
docker compose -p slo-week1-check port postgres 5432
docker volume ls --filter label=com.docker.compose.project=slo-week1-check

.\.venv\Scripts\python.exe scripts/seed.py --reset --check-idempotent
.\.venv\Scripts\python.exe scripts/seed.py
.\.venv\Scripts\python.exe -m pytest -q

docker compose -p slo-week1-check up -d --no-build --wait --scale booking-service=3
docker compose -p slo-week1-check ps booking-service
```

- Kiểm chứng các API qua `http://localhost:8080`. Đăng ký tài khoản thử mới trước khi gọi login; tài khoản seed không có mật khẩu đăng nhập dùng được. Kiểm tra target tại `http://localhost:9090/targets` và Grafana tại `http://localhost:3000/api/health`.
- Kiểm chứng migration bằng bảng `alembic_version` trong từng DB. Kiểm chứng chặn trùng trên **DB thử nghiệm** bằng nhiều giao dịch `INSERT` cùng `slot_id`, `status='CONFIRMED'`, mỗi giao dịch dùng một `id` mới. Đếm commit, lỗi `23505` và số dòng xác nhận còn lại; dọn các dòng có ID khung giờ thử sau khi đo.
- Khi chạy seed trên stack chính mà gặp lại timeout, kiểm tra `docker compose ps postgres`, khởi động bằng `docker compose up -d --wait postgres`, rồi kiểm tra `docker compose port postgres 5432`. Cần áp dụng các migration Auth, Catalog và Booking trước khi nạp dữ liệu.

### Dùng kết quả này trong báo cáo

- **Thiết kế hạ tầng:** bốn service trong bốn container, Nginx định tuyến, mỗi service sở hữu một DB logic. Dùng chung instance PostgreSQL tiết kiệm RAM khi demo nhưng tạo điểm lỗi chung ở tầng DB. ID tham chiếu giữa service là dữ liệu trao đổi nghiệp vụ; index Booking chống trùng `slot_id`, không xác thực slot tồn tại trong Catalog.
- **Tính đúng đắn:** đưa bảng seed trước/sau và thí nghiệm 10 kết nối vào phần kiểm thử. Trình bày đây là bằng chứng ở **tầng PostgreSQL**. Chưa đo kết quả HTTP `409` của API đặt lịch vì router Booking mới có health check.
- **Giám sát và mở rộng:** dùng kết quả 1 rồi 3 target Booking `UP` để chứng minh có thể scale và phát hiện replica. Muốn kết luận scale cải thiện hiệu năng phải đo cùng workload trước và sau.
- **Xác thực:** đã kiểm chứng luồng đăng nhập phát JWT và API nhận `Authorization: Bearer`. Đây là bằng chứng cho JWT; chưa kiểm chứng một luồng OAuth2 riêng.
- **Notification:** đã kiểm chứng tiến trình, health và scrape. Chưa kiểm chứng migration nghiệp vụ, luồng Redis Streams, retry hoặc chống gửi trùng vì các phần này chưa hoàn chỉnh trong mốc kiểm tra.

### SLO và dữ liệu cần thu ở mốc sau

Các ngưỡng dưới đây lấy từ [README, mục 6](../README.md#6-cam-kết-slo); đây là mục tiêu thiết kế, không phải kết quả đo.

| Service | Mục tiêu | Kết quả dưới tải tại mốc này |
|---|---|---|
| Auth | Tỷ lệ thành công ≥ 99,5%; P95 < 150 ms | Chưa đo |
| Catalog | P95 < 80 ms | Chưa đo |
| Booking | P95 < 200 ms; tỷ lệ 5xx < 1% | Chưa đo |
| Notification | P95 < 400 ms; độ trễ từ đặt lịch tới xử lý ≤ 30 giây | Chưa đo |

Chưa có lần chạy k6/Locust cho workload đặt lịch hoàn chỉnh. Khi có API Booking, worker Notification và dashboard, ghi lại cho từng lần đo: commit và môi trường, phiên bản công cụ, số replica, dữ liệu test, loại API và tỷ trọng request, thời gian tăng tải/giữ tải, RPS thực tế, P95, tỷ lệ 5xx, tỷ lệ `409` và độ trễ xử lý thông báo. Lưu CSV, truy vấn PromQL và ảnh dashboard có mốc thời gian. So sánh 1 và 3 replica với cùng cách nạp lại dữ liệu, không để lần sau toàn khung giờ đã đặt. Kiểm tra rate limit Nginx, CPU/RAM, kết nối PostgreSQL và độ dài hàng đợi trước khi quy kết nút thắt. Điểm vi phạm SLO và tác động của scale vẫn để trống cho đến khi có số đo.

---

## 03/12/2026 — Tuần 3: bucket, hàng đợi, dashboard và Locust ba pha

**Phạm vi:** xác nhận bucket Prometheus tuỳ chỉnh ở cả 4 service, thêm metric độ dài hàng đợi, khớp ngưỡng dashboard với SLO, và lần chạy Locust ba pha đầu tiên có dữ liệu mới cho từng lượt.

**Môi trường:** Windows 11 Pro, Intel Core i5-1145G7 (4 nhân, 8 luồng), 15,7 GiB RAM; Docker Engine 28.4.0; Python host 3.14.0; Locust 2.48.0. Docker cấp 8 CPU và 7,6 GiB RAM. Dữ liệu Docker Desktop ở ổ D. Nhánh `panh`, commit nền `2b9c6f6` (develop).

### Đã kiểm chứng

| Hạng mục | Bằng chứng |
|---|---|
| Bucket tuỳ chỉnh | `count by (le)` trên `{auth,catalog,booking,notification}_service_http_request_duration_seconds_bucket` trả đúng 9 mốc `0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0, 2.0, +Inf` cho cả 4 job. |
| `redis_queue_length` | Gauge lấy mẫu 5 giây từ `XINFO GROUPS appointment_events`. Prometheus trả một series, giá trị `0` khớp `XLEN 0` và `lag 0` của Redis lúc rảnh. |
| Sự kiện đã xử lý | `notification_events_total{outcome}` có `sent`, `duplicate`, `dead_letter`; trong lượt đo ghi nhận khoảng 14.600 event `sent`, 0 `dead_letter`. |
| Target Prometheus | Sáu job `auth`, `catalog`, `booking`, `notification`, `nginx`, `cadvisor` đều `UP`. Hai job sau chỉ thêm được sau khi khởi động lại `prometheus` và `api-gateway`: container cũ giữ config trước đó. |
| Dashboard | `clinic-sla` tự nạp với 6 panel. Ngưỡng P95 riêng từng service, 5xx 0,5%/1%, hàng đợi 10/50, độ mới 10/30 giây. |
| Sửa giao diện | `MyAppointments.jsx` bỏ khối phân trang còn sót dùng biến chưa khai báo; luồng đặt → xem → huỷ chạy lại được trên cổng `3001`. |

### Lần chạy Locust ba pha

Kịch bản 50 → 400 người dùng: tăng 120 giây, giữ 300 giây, tăng tiếp 180 giây. Tổng 600 giây, 55.343 request. Dữ liệu tạo mới bằng `load/pool.py` trên các ngày 04/02/2027 trở đi, mỗi người dùng ảo có 4 khung giờ riêng và tự huỷ sau khi đặt. Đính chính 14/12/2026: bản ghi này trước ghi 8.933 request; file `load/.result.week3.json` cộng ra 55.343 request và 2.294 lỗi, khớp 92 request/giây × 600 giây.

Cổng vào dùng `infra/nginx/nginx.load.conf` (2000 r/s) thay cho cấu hình demo (50 r/s). Lý do: với 50 r/s, lượt chạy đầu tiên trả 84% lỗi `503` ngay ở 200 người dùng, toàn bộ do `limiting requests, excess: 20.200 by zone "api_limit"`. Đó là giới hạn của cổng chứ không phải năng lực service, nên không dùng để kết luận SLO.

| Chỉ số | Kết quả |
|---|---|
| Thông lượng | 92,0 request/giây (Locust), Nginx đếm 132 request/giây ở đỉnh |
| P95 toàn lượt (Locust) | 2.300 ms |
| Tỷ lệ lỗi | 4,15%, toàn bộ là `503 DEPENDENCY_UNAVAILABLE` của Booking; `409` chỉ 3 request |
| Hàng đợi | Đỉnh 194 event, về 0 sau khi tải giảm |
| Event gửi | ~14.600, 0 dead letter |
| CPU đỉnh | auth 1,06 lõi; catalog 1,01; booking 1,00; postgres 0,50; notification 0,25 |
| RAM đỉnh | postgres 183 MiB; booking 107 MiB; catalog 86 MiB; auth 83 MiB |

P95 theo từng pha, đo bằng Prometheus trên cùng cửa sổ:

| Pha | Auth | Catalog | Booking | 5xx Booking | Độ mới thông báo P95 |
|---|---|---|---|---|---|
| Tăng tải (0–120 s) | 284 ms | 48 ms | < 200 ms | 0% | 117 s |
| Giữ tải (120–420 s) | 49 ms | 139 ms | 345 ms | 0% | 4 s |
| Tăng tiếp (420–600 s) | 2.000 ms | 279 ms | 2.000 ms | 51,1% | 112 s |

**Điểm gãy:**

- `booking` vượt SLO 200 ms lần đầu ở giây 360, khi tải còn 50 người dùng nhưng hàng đợi outbox bắt đầu tích. Từ giây 450 (khoảng 100 người dùng) P95 nhảy lên 1,5–2,0 giây và 5xx tăng từ 0,1% lên 51%.
- `catalog` vượt SLO 80 ms lần đầu ở giây 360, đạt 279 ms ở cuối lượt. Cache Redis không giúp vì mỗi người dùng ảo gọi khung giờ của bác sĩ khác nhau.
- `auth` vượt 150 ms trong 80 giây đầu do cold start (khởi tạo connection pool, nạp module), sau đó ổn định 47–49 ms, rồi vượt lại ở giây 440 khi tổng tải vượt khoảng 100 người dùng.
- `notification` P95 độ mới vượt 30 giây ở cả hai đầu lượt: lúc bắt đầu vì event của lượt trước còn trong stream (115 giây), lúc cuối vì hàng đợi tích 194 event. Trong pha giữ tải, độ mới chỉ 0,9–4 giây.

![Dashboard clinic-sla quanh lượt đo 03/12/2026](anh/dashboard-locust-2026-12-03.png)

Bốn panel dưới cùng của ảnh là bằng chứng cho phần việc tuần 3: đường P95 của Auth và Booking vọt lên đúng lúc 5xx của Booking tăng, hàng đợi thông báo tích lên rồi rút về 0, và panel độ mới cắt qua mốc SLO 30 giây ở cuối lượt. Ảnh chụp cửa sổ 25 phút quanh thời điểm chạy, không phải ảnh minh hoạ.

**Nguyên nhân đọc được từ số liệu:** ba service đều chạm trần 1 lõi CPU (mỗi container chạy một tiến trình Uvicorn, không có worker phụ). Khi auth và catalog chậm, `booking_snapshot` gọi hai service này bằng `httpx` với timeout 2 giây, hết thời gian chờ và trả `503 DEPENDENCY_UNAVAILABLE`. Vì vậy 51% lỗi 5xx của Booking là hiệu ứng lan truyền, không phải lỗi ghi database. Tỷ lệ `409` gần như bằng 0 xác nhận dữ liệu thử không cạn khung giờ.

**Giới hạn phép đo:** Locust chạy trên cùng máy với hệ thống. Ở đỉnh, ba service cộng Prometheus, Postgres và chính Locust cùng tranh 8 luồng CPU, nên điểm gãy đo được là của **máy demo**, không phải của thiết kế. Chưa chạy lại với 3 replica Booking; so sánh trước/sau mở rộng thuộc tuần 4.

### Cách tái hiện

```powershell
# Dữ liệu mới cho lượt đo
.\.venv\Scripts\python.exe load/pool.py --users 400

# Cổng vào nới rate limit chỉ trong lúc đo
docker compose -f docker-compose.yml -f load/docker-compose.load.yml up -d --no-deps api-gateway

# Locust ở chế độ web, rồi chạy ba pha
.\.venv\Scripts\python.exe -m locust -f load/locustfile.py `
  --host http://127.0.0.1:8080 --web-port 8089 --web-host 127.0.0.1
$env:LOAD_BASE_USERS='50'; $env:LOAD_PEAK_USERS='400'
.\.venv\Scripts\python.exe load/run_phases.py --out load/.result.week3.json

# Đối chiếu Prometheus trên cùng cửa sổ
.\.venv\Scripts\python.exe load/prom_report.py load/.result.week3.json

# Trả cổng vào về cấu hình demo
docker compose up -d --no-deps api-gateway
```

`load/pool.py` chỉ thêm khung giờ trên ngày sau ngày muộn nhất đã có, không xoá dữ liệu demo. Tài khoản tải dùng hậu tố `@load.example.com`.

---

## 14/12/2026 — Tuần 4: 50 client cùng một slot và 1 với 3 replica Booking

**Phạm vi:** hai đầu ra còn lại của tuần 4 phần Panh. Thứ nhất, 50 tài khoản cùng đặt một khung giờ qua gateway. Thứ hai, so sánh lượt đo tải ba pha khi Booking chạy 1 replica và 3 replica, giữ nguyên mọi thứ khác.

**Môi trường:** cùng máy demo (Windows 11, i5-1145G7, 8 luồng cấp cho Docker). Stack đo riêng, không dùng stack demo: Compose project `slo-week4`, cổng gateway `18080`, PostgreSQL `15432`, Prometheus `19090`, Redis `16379`. Mã nguồn commit `724e0ed` cộng thay đổi chưa commit của tuần 4 (`load/scale_bench.py`, `load/contention.py`, `load/accounts.py`). Cổng vào dùng `infra/nginx/nginx.load.conf` cho cả hai lượt.

### 50 client cùng một slot

Chuẩn bị 50 tài khoản bằng `load/pool.py`, chọn một khung giờ chưa có lịch `CONFIRMED`, đăng nhập tuần tự rồi gửi 50 request đặt lịch đồng thời qua Nginx. Đăng nhập chạy trước để lỗi pool Auth không bị tính thành lỗi Booking.

| Hạng mục | Kết quả |
|---|---|
| Phản hồi | 1 HTTP `201`, 49 HTTP `409 SLOT_TAKEN` (đo trước revision `0007`, khi sức chứa còn 1) |
| PostgreSQL | đúng 1 dòng `CONFIRMED` cho `slot_id` |
| Kết luận | đạt |

Lệnh: `python scripts/check_slot_contention.py --users 50`. Script trả mã thoát `1` nếu có thêm một `201`, một mã `409` khác, một `503`/timeout, hoặc số dòng xác nhận khác 1.

### So sánh 1 và 3 replica Booking

Hai lượt dùng cùng commit, cùng kịch bản 50 → 400 người dùng (tăng 120 giây, giữ 300 giây, tăng tiếp 180 giây), cùng cổng vào và cùng cấu hình pool. Mỗi lượt chuẩn bị bộ dữ liệu mới bằng `load/pool.py --users 400` trên ngày chưa dùng.

| Chỉ số | 1 replica | 3 replica |
|---|---|---|
| Thông lượng (Locust) | 103,6 req/s | 102,5 req/s |
| P95 toàn lượt | 2.400 ms | 2.200 ms |
| Tỷ lệ lỗi | 4,37% | 4,29% |
| 5xx Booking, đỉnh pha 3 | 50,87% | 42,75% |
| P95 Booking pha giữ tải | 329 ms | 331 ms |
| P95 Catalog pha giữ tải | 106 ms | 433 ms |
| Hàng đợi Notification, đỉnh | 6 event | 10 event |
| Event đã gửi | 10.227 | 10.793 |
| CPU Booking, đỉnh (tổng) | 1,08 lõi | 1,37 lõi |
| CPU Auth / Catalog, đỉnh | 1,10 / 1,04 lõi | 1,06 / 0,99 lõi |

**Đọc kết quả:** thêm 2 replica Booking **không** cải thiện rõ rệt thông lượng hay tỷ lệ lỗi. Cả hai lượt vẫn chạm trần một lõi ở Auth và Catalog, và Booking trả `503` khi gọi hai service này quá 2 giây. Nghĩa là nút thắt nằm ở service phụ thuộc và CPU của máy đo, không ở số replica Booking. Chênh lệch P95 Catalog giữa hai lượt (106 ms so với 433 ms) lớn hơn mức cải thiện của Booking, nên không được quy cho việc scale; đó là dao động của máy chạy đồng thời Locust và toàn bộ stack.

**Giới hạn:** cả hai lượt chạy trên cùng laptop với Locust, Prometheus, PostgreSQL và 12 container. Kết quả chỉ so sánh được **trong điều kiện này**; muốn kết luận về thiết kế phải đo lại với máy phát tải riêng.

### Cách tái hiện

```powershell
# Stack đo riêng (cổng khác stack demo), ảnh service dùng lại từ stack demo
Copy-Item .env .env.week4   # rồi đổi GATEWAY_PORT=18080, POSTGRES_PORT=15432,
                            # REDIS_PORT=16379, PROMETHEUS_PORT=19090, GRAFANA_PORT=13000, FRONTEND_PORT=13001
$env:PYTHONIOENCODING='utf-8'
docker compose --env-file .env.week4 -p slo-week4 -f docker-compose.yml -f load/docker-compose.load.yml up -d --no-build --wait
python scripts/seed.py --reset            # với DB URL trỏ tới cổng 15432
python load/pool.py --users 50 --out load/.pool-contention.json --prefix contention
python scripts/check_slot_contention.py --users 50 --gateway http://127.0.0.1:18080

# Lượt đo tải
python load/pool.py --users 400 --out load/.pool.json --prefix scalerun1
python -m locust -f load/locustfile.py --host http://127.0.0.1:18080 --web-port 18089 --web-host 127.0.0.1
python load/run_phases.py --locust-url http://127.0.0.1:18089 --peak-users 400 --out load/.result.scale1.json
$env:PROMETHEUS_URL='http://127.0.0.1:19090/api/v1/'
python load/prom_report.py load/.result.scale1.json

# Lượt 3 replica
python load/scale_bench.py --project slo-week4 --replicas 3
python load/pool.py --users 400 --out load/.pool3.json --prefix scalerun3
$env:LOAD_POOL='load/.pool3.json'    # khởi động lại Locust để đọc pool mới
python load/run_phases.py --locust-url http://127.0.0.1:18089 --peak-users 400 --out load/.result.scale3.json
python load/prom_report.py load/.result.scale3.json
python load/scale_bench.py --project slo-week4 --replicas 1
```

`load/accounts.py` gán mỗi user ảo một tài khoản riêng. Trước đây user ảo chọn tài khoản ngẫu nhiên nên hai user có thể dùng chung slot và tạo ra `409` giả.

## 14/12/2026 — Kiểm tra lại nhánh `panh` trước khi demo

Chạy trên Compose project `slo-panh-fresh`, với volume riêng và gateway `127.0.0.1:28080`. Bản build giao diện tự chọn ngày có khung giờ; trên trình duyệt đã đăng ký, đặt, xem và hủy một lịch mới. Grafana nạp dashboard `clinic-sla` với sáu panel. Cả bảy target Prometheus đều `UP`.

- `pytest -q`: 58 ca đạt, không bỏ qua. Các ca tích hợp dùng PostgreSQL và Redis thật. Ca lịch bác sĩ kiểm tra quyền truy cập, phân trang, ranh giới ngày theo UTC+7 và loại email khỏi phản hồi.
- `scripts/check_booking.py --gateway http://127.0.0.1:28080`: xác nhận quyền xem/hủy, đặt lại cùng khung giờ và hai bản ghi `SENT` qua API Notification.
- 50 client cùng đặt một slot: 1 HTTP `201`, 49 `409 SLOT_TAKEN`, đúng một dòng `CONFIRMED` trong PostgreSQL (đo trước revision `0007`, khi sức chứa còn 1).
- Locust ba pha, 40 giây, từ 1 lên 4 rồi 8 người dùng: 293 request, 0 lỗi; 34 lượt đặt và 34 lượt hủy. Đây là kiểm tra luồng tải ở mức thấp; kết quả đo điểm gãy SLO vẫn ở mục tuần 4.

## 14/12/2026 — Mở rộng MedBooking bản web

- Trên Compose project `slo-panh-fresh`, PostgreSQL áp dụng revision Booking `0004` và Catalog `9c8075df38b4`. `pytest` đạt 62 ca, không bỏ qua, gồm gửi câu hỏi đồng thời, hai phản hồi cạnh tranh và chấm điểm khi lịch bị hủy.
- `node --test frontend/tests/session.test.js`: 2 ca đạt. Yêu cầu mới và phản hồi đang chờ đều bị từ chối nếu tài khoản đã đổi ở tab khác.
- Build Vite thành công. Trên trình duyệt đã thử lọc phí, mở hồ sơ, mở hộp thoại đặt lịch, gửi câu hỏi và đọc phản hồi, sửa tên hiển thị, gửi điểm và xem điểm tổng hợp.
- Các màn **Bảng giá**, **Hỏi tư vấn** và **Cá nhân** không tràn ngang ở 320, 768, 1024 và 1440 px.

## 14/12/2026 — Chặng 1 chi nhánh và tiếp đón

- PostgreSQL áp dụng Auth revision `913aebf32a05`, Catalog revisions `008fcfd8e121` và `bcc9fe051634`, cùng Booking revision `0005`.
- Kiểm thử tích hợp qua gateway xác nhận phân quyền lễ tân, lỗi chồng giờ giữa hai chi nhánh và kết quả khi tiếp đón cạnh tranh với hủy lịch theo cả hai thứ tự khóa.
- Tài khoản lễ tân demo trên stack Docker `slo-panh-fresh` xem đúng **Chi nhánh chính**.
- Đã kiểm tra trên trình duyệt: lễ tân đăng nhập, mở **Tiếp đón**, thấy lịch theo chi nhánh, xác nhận tiếp đón và tải lại vẫn thấy trạng thái `ĐÃ TIẾP ĐÓN`.
- Check-in lặp giữ nguyên thời điểm; tài khoản lễ tân chi nhánh khác không xem/nhận lịch; lịch đã tiếp đón không hủy được.

## 14/12/2026 — Hồ sơ bắt buộc sau đăng ký

- PostgreSQL áp dụng Auth revision `a3f89d5681c0`. `pytest` đạt 73 ca, không bỏ qua, trên stack Docker riêng. Backend từ chối lịch cá nhân với mã `PROFILE_INCOMPLETE` trước khi hoàn tất hồ sơ. Token nhận sau khi lưu hồ sơ giữ thời điểm hết hạn của token cũ.
- Build React thành công. Hai ca kiểm thử phiên đăng nhập đều đạt.
- Kiểm tra trên trình duyệt với dữ liệu hư cấu: đăng ký đưa người dùng thẳng đến **Cá nhân**; email đăng nhập chỉ đọc, các chức năng khác mở lại sau khi lưu đủ trường. `localStorage` không chứa điện thoại, ngày sinh hoặc địa chỉ trong dữ liệu phiên người dùng.

## 15/12/2026 — Kiểm tra hệ thống sau khi gộp nhánh `Dong` và nạp dữ liệu

- `pytest -q`: 65 ca đạt, 8 ca bỏ qua. Các ca bỏ qua cần biến môi trường trỏ stack thử (`TEST_BOOKING_*`, `TEST_NOTIFICATION_*`, `TEST_CATALOG_DB_URL`, ...), không phải lỗi.
- Nạp lại dữ liệu mẫu: 8 khoa, 60 bác sĩ, 3.600 khung giờ, 12 tài khoản seed và 20 lịch hẹn. API qua gateway trả tổng 60 bác sĩ; bảng giá tải 927 mục.
- Prometheus báo 7/7 target `up`; Grafana `/api/health` trả `database=ok`; frontend trả HTTP 200.
- Sức chứa khung giờ: 4 tài khoản đặt đồng thời cùng một slot qua gateway cho **3 HTTP 201, 1 HTTP 409 SLOT_FULL**; PostgreSQL giữ đúng 3 dòng `CONFIRMED`. Hủy cả 3 lịch đưa số dòng xác nhận về 0.
- Sửa lỗi hộp thoại đăng nhập: kéo chuột từ ô nhập ra ngoài rồi thả không còn đóng hộp thoại; chỉ đóng khi cả lúc nhấn và lúc thả đều ở ngoài khung. Hộp thoại có ảnh nền mờ từ `detail-b.jpg`.
- Cập nhật tài liệu theo revision `0007`: bỏ mô tả unique index một lịch/slot, ghi sức chứa 3 và mã lỗi `SLOT_FULL`; bổ sung đặc tả API yêu cầu khám, phân công bác sĩ và sức chứa slot.
## 15/12/2026 — Đặt lịch theo loại hình, Hỏi tư vấn và thao tác quản trị

- Giao diện đăng ký chỉ tạo bệnh nhân: form còn họ tên, email, mật khẩu; không còn ô chọn vai trò và không có `#auth-role`.
- Form đặt lịch chọn loại hình trước. **Khám tổng quát / định kỳ** ẩn chuyên khoa và bác sĩ, chỉ gửi ngày mong muốn; **Khám theo yêu cầu** hiện lại hai mục này. Gửi thử một yêu cầu tổng quát từ trình duyệt thành công và nhận mã yêu cầu.
- Đổi tên **Hỏi bác sĩ** thành **Hỏi tư vấn** ở menu, trang chủ, hộp thư, nút trong hồ sơ bác sĩ và tài liệu.
- Sửa lỗi hai hồ sơ hiện cùng lúc: mở hồ sơ bác sĩ rồi bấm ảnh tài khoản chỉ còn **Hồ sơ bệnh nhân**, không còn nội dung hồ sơ bác sĩ.
- Quản trị: tạo tài khoản demo bằng `python scripts/seed_demo_admin.py --gateway-port 8080 --postgres-port 5432`; API tìm bệnh nhân trả danh sách phân trang đúng quyền quản trị. Đặt lịch hộ và hủy lịch hộ qua API trả `CONFIRMED` rồi `CANCELLED`; hủy lặp trả `409 ALREADY_CANCELLED`. Thao tác tương tự trên màn quản trị hiển thị thông báo thành công và trạng thái mới.
- `pytest -q`: 65 ca đạt, 8 ca bỏ qua (thiếu biến môi trường stack tích hợp). Build React và Docker Compose thành công.
## 15/12/2026 — Hộp yêu cầu quản trị và tra cứu bệnh nhân

- Giao diện quản trị gom tin nhắn và yêu cầu khám vào một danh sách dạng thông báo, chia **Chưa xử lý**, **Đã xử lý**, **Tra cứu bệnh nhân**. Bỏ các tiêu đề riêng và dòng mô tả tự động cập nhật.
- Thêm trạng thái xử lý cho từng câu hỏi và yêu cầu khám; **Đã xử lý yêu cầu** chuyển thẻ sang mục tương ứng, **Mở lại yêu cầu** đưa về danh sách chờ. Đã kiểm tra chuyển và mở lại trên trình duyệt.
- Lọc theo ngày gửi và tên bệnh nhân. API trả đúng 1 câu hỏi trong ngày 15/12/2026, 0 câu hỏi ngoài khoảng và 1 câu khi lọc tên.
- Tra cứu bệnh nhân theo họ tên, email, điện thoại, ngày sinh, giới tính, tỉnh/thành, phường/xã hoặc địa chỉ. Tìm bằng số `0332192717` trả đúng hồ sơ `test@gmail.com`; mở được bệnh nhân chưa gửi yêu cầu.
- Tên người gửi được lưu khi tạo câu hỏi mới; câu hỏi cũ được điền tên từ Auth. Thẻ cũ trước đây hiện **Bệnh nhân**, nay hiện đúng tên.
- Quản trị đổi lịch hộ: API giữ nguyên bệnh nhân, đổi bác sĩ/khung giờ trong một giao dịch, kiểm tra sức chứa và ghi event `appointment.rescheduled`. Kiểm tra đặt lịch, đổi sang ngày khác rồi hủy đều thành công; giao diện hiển thị ngày mới và thông báo thành công.
- `pytest -q`: 65 ca đạt, 8 ca bỏ qua vì thiếu biến môi trường stack tích hợp. Build Docker Compose và frontend thành công.
## 15/12/2026 — Giới hạn 14 ngày, phản hồi nối tiếp và tab quản trị

- Đặt lịch, đặt hộ và đổi lịch chỉ nhận ngày trong **14 ngày**. Thử tạo khung giờ ngày 10/01/2027 rồi đặt: API trả `409 SLOT_OUT_OF_RANGE`. Ô ngày ở luồng bệnh nhân và quản trị có `min`/`max` tương ứng.
- Seed mở rộng lên **10 ngày làm việc**: chạy lại nạp 7.200 khung giờ; migration Catalog áp dụng `b2c3d4e5f6a7`.
- Thêm bảng `question_replies`; câu trả lời cũ được chuyển vào luồng. Gửi hai phản hồi liên tiếp qua API trả 3 mục (1 cũ + 2 mới), nội dung mới nhất giữ ở `answer`. Giao diện quản trị gửi phản hồi mới hiển thị ngay; bệnh nhân và bác sĩ thấy toàn bộ luồng.
- Nút **Đã xử lý yêu cầu** nằm cuối trang chi tiết. Khi bấm: gửi phản hồi đang nhập, đặt lịch hộ nếu đã chọn đủ bác sĩ/ngày/giờ, rồi đóng yêu cầu. Thử trên trình duyệt: gửi phản hồi rồi bấm nút chuyển yêu cầu sang **Đã xử lý**; **Mở lại yêu cầu** đưa về **Chưa xử lý**.
- Ba tab **Chưa xử lý**, **Đã xử lý**, **Tra cứu bệnh nhân** nằm trên thanh điều hướng; bỏ nút **Quản trị** và nút **Đăng xuất** lặp trong trang. Bấm lại đúng thẻ đang mở thì trang chi tiết đóng.
- `pytest -q`: 65 ca đạt, 8 ca bỏ qua. Build frontend và Docker Compose thành công sau khi khởi động lại Docker Desktop.
## 15/12/2026 — Khám sức khỏe định kỳ tự xếp bác sĩ

- Đánh dấu 6 bác sĩ thuộc **Khoa Khám bệnh** là bác sĩ đa khoa nhận khám định kỳ; không đánh dấu cả khoa.
- Bệnh nhân chọn chi nhánh, ngày trong 14 ngày và khung giờ. Giao diện hiển thị số bác sĩ còn rảnh, ví dụ **“08:00 · còn 5 bác sĩ”**; không cần chọn khoa, bác sĩ hay triệu chứng.
- API tự chọn bác sĩ rảnh, kiểm tra lại trong giao dịch và ưu tiên bác sĩ ít lịch xác nhận nhất trong 2 tuần; ngẫu nhiên khi bằng điểm.
- Đặt thử trả `appointment_type: "PERIODIC"` và gán bác sĩ **Lê Thụy Minh An**. Đặt lịch theo yêu cầu vào đúng khung đó trả `409 SLOT_UNAVAILABLE`.
- Bỏ tạo yêu cầu khám tổng quát mới. Yêu cầu cũ vẫn nằm trong hộp quản trị để xử lý.
- `pytest -q`: 65 ca đạt, 8 ca bỏ qua. Migration Booking `0009` và Catalog `c3d4e5f6a7b8` đã áp dụng; build Docker và frontend thành công.