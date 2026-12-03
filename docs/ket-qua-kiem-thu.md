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
| Dòng 8 — Seed | Trên PostgreSQL thử nghiệm sau `--reset`: 8 khoa, 60 bác sĩ, 3.600 khung giờ, 12 tài khoản, 20 lịch hẹn (16 `CONFIRMED`, 4 `CANCELLED`). 3.600 = 60 bác sĩ × 5 ngày làm việc × 12 khung 30 phút/ngày. |
| Dòng 9 — Chạy lại | Lượt kiểm tra trong `--check-idempotent` in `DAT: luot 2 khong doi so ban ghi.` Một lần gọi script riêng sau đó, không `--reset`, cũng ghi `0 lich hen moi`; cả sáu số đếm giữ nguyên. Truy vấn `GROUP BY ... HAVING count(*) > 1` cho 0 nhóm trùng theo tên khoa, (khoa, tên bác sĩ), (bác sĩ, bắt đầu, kết thúc), email và `slot_id` của lịch `CONFIRMED`. |
| Booking — Chặn đặt trùng ở DB | 10 kết nối PostgreSQL đồng thời thử ghi `CONFIRMED` cho cùng một `slot_id`: **1 commit, 9 bị từ chối** với SQLSTATE `23505` từ `uniq_active_slot`; còn đúng 1 dòng `CONFIRMED`. Sau khi hủy dòng đó trong giao dịch thử, ghi lịch xác nhận mới được; đọc thấy `[CANCELLED, CONFIRMED]`. Dọn dữ liệu thử, còn 0 dòng cho `slot_id` này. |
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
