# SLO Monitoring — Báo cáo dự án

## 1. Bài toán và mục tiêu

Hệ thống cho phép bệnh nhân xem danh mục bác sĩ, chọn khung giờ, đặt và hủy lịch khám. Bài toán chính là bảo đảm mỗi khung giờ chỉ nhận tối đa ba lịch đã xác nhận, kể cả khi nhiều người đặt đồng thời. Phần giám sát xác định hệ thống đáp ứng mục tiêu chất lượng đến mức tải nào và đánh giá phương án mở rộng.

Phạm vi đề bài gồm tối thiểu bốn microservice, API Gateway, xác thực OAuth2/JWT, đóng gói Docker, SLO theo từng service, giám sát Prometheus/Grafana và kiểm thử tải bằng k6 hoặc Locust. Phần xác thực đã kiểm chứng trong dự án là đăng nhập phát JWT và dùng JWT Bearer. Xem mục 5 để biết số đo tải, điểm vi phạm SLO và giới hạn phép đo.

## 2. Kiến trúc và dữ liệu

| Thành phần | Trách nhiệm | Dữ liệu sở hữu |
|---|---|---|
| Auth | Đăng ký, đăng nhập, phát JWT, quản lý hồ sơ và phân công lễ tân | `auth_db`: `users` |
| Catalog | Quản lý chi nhánh, khoa, bác sĩ, khung giờ và hỏi đáp; cache dữ liệu danh mục trong Redis | `catalog_db`: `branches`, `departments`, `doctors`, `time_slots`, `doctor_questions` |
| Booking | Xác nhận, xem, hủy và tiếp đón lịch hẹn; đánh giá và phát sự kiện | `booking_db`: `appointments`, `appointment_ratings`, `booking_outbox` |
| Notification | Đọc Redis Streams, ghi thông báo và lưu sự kiện không xử lý được | `notification_db`: `notifications`, `dead_letter_events` |

Nginx chuyển tiếp API công khai. Booking gọi Catalog qua mạng Docker để xác minh `doctor_id` và `slot_id`. Booking gọi Auth `/api/auth/me` để lấy tên và email người đặt. Booking không truy cập cơ sở dữ liệu của hai service này. Các cuộc gọi dùng chung `X-Request-ID` để đối chiếu log.

Một instance PostgreSQL chứa bốn database logic. Cách bố trí này tiết kiệm tài nguyên trên máy demo, nhưng một sự cố PostgreSQL có thể ảnh hưởng cả bốn service. Khóa ngoại nội bộ nối khoa, bác sĩ và khung giờ trong Catalog. `doctor_id`, `slot_id` và `patient_id` trong Booking là tham chiếu theo API, không phải khóa ngoại xuyên database.

Danh mục gồm 8 khoa và 60 bác sĩ từ nguồn công khai. Giá, tài khoản, khung giờ và lịch hẹn là dữ liệu mô phỏng. Khung giờ dài 30 phút, từ 08:00–11:00 và 14:00–17:00 trong 10 ngày làm việc. Xem [nguồn dữ liệu](../data/SOURCES.md) và [sơ đồ kiến trúc](architecture.md).

## 3. Quyết định kỹ thuật

### Chống tranh chấp khi đặt lịch

Kiểm tra trước xem một slot đã được đặt hay chưa không bảo vệ được trước hai request đến đồng thời. Booking lấy khoá giao dịch theo `slot_id`, đếm lịch `CONFIRMED`, rồi ghi lịch mới nếu còn chỗ trong sức chứa 3 lịch khám theo yêu cầu. Khi đã đủ 3 lịch, API trả `409 SLOT_FULL`. Sau khi hủy, lịch cũ vẫn được lưu với trạng thái `CANCELLED`; slot có thể đặt lại. Revision `0007` đã bỏ chỉ mục `uniq_active_slot` từng chỉ cho phép một lịch mỗi slot.

### Phát sự kiện khi đặt hoặc hủy

Lịch hẹn và event chờ gửi được ghi trong cùng giao dịch PostgreSQL. Tiến trình nền đọc `booking_outbox`, dùng `XADD` đưa JSON vào Redis Streams, sau đó xóa dòng đã xử lý. Nếu Redis lỗi trước khi hoàn tất, dòng outbox vẫn còn để thử lại. Nếu Redis nhận được event nhưng giao dịch xóa outbox không commit, cùng `event_id` có thể xuất hiện lại. Consumer cần chống xử lý trùng theo `(event_id, recipient_id)`. `doctor_user_id` có thể là `null` với bác sĩ mô phỏng chưa liên kết tài khoản. Xem [hợp đồng event](api-spec.md#nội-bộ--không-có-endpoint-xử-lý-qua-hàng-đợi).

Redis dùng AOF (`appendonly yes`, `appendfsync always`) trên volume để ghi bền trước khi relay xóa dòng chờ. Cấu hình này tăng chi phí ghi Redis. Lịch tạo trước migration `0003` có thể thiếu thông tin khung giờ và tên người nhận; API vẫn cho chủ lịch hủy.

### Khởi động, tắt và giới hạn kết nối

Docker Compose dùng health check để sắp thứ tự khởi động. Health check tiến trình không chứng minh toàn bộ nghiệp vụ hoạt động, vì vậy cần kiểm tra thêm một luồng đặt lịch thật. Entrypoint dùng `exec` để Uvicorn nhận `SIGTERM`. Uvicorn có tối đa 20 giây để đợi request đang xử lý; Compose chờ tối đa 30 giây trước khi buộc dừng container.

Giới hạn mặc định trong Compose: Auth và Catalog mỗi replica `pool_size=10`, `max_overflow=20`; Booking mỗi replica `5` và `5`. Với 1 Auth, 1 Catalog, 3 Booking, trần lý thuyết của các pool ứng dụng là `30 + 30 + 3 × 10 = 90` kết nối, chưa tính migrations và công cụ quản trị. Pool mở kết nối theo nhu cầu. Không dùng trần tính toán như số kết nối của một lần đo.

## 4. Bằng chứng thực nghiệm

**Môi trường:** Windows 11 Pro, Intel Core i5-1145G7, RAM 15,7 GiB, Docker Engine 28.4.0, Docker Compose v2.39.2-desktop.1, PostgreSQL 16.15. Các phép thử ghi dữ liệu chạy trên Compose project và volume riêng, với tài khoản thử.

| Mốc | Phép thử | Kết quả quan sát được |
|---|---|---|
| Tuần 1 | Seed và chạy lại trên PostgreSQL | 8 khoa, 60 bác sĩ, 3.600 khung giờ, 12 tài khoản, 20 lịch hẹn. Lượt chạy lại không tăng số dòng. |
| Tuần 1 | 10 kết nối PostgreSQL ghi cùng một slot | 1 commit, 9 lỗi `23505`, còn 1 dòng `CONFIRMED` (đo trước revision `0007`, khi sức chứa còn 1). Đây là kết quả ở tầng DB. |
| Tuần 1 | Prometheus và scale | 4 service được scrape. Khi chạy 3 replica Booking, Prometheus nhận đủ 3 target Booking `UP`. |
| Tuần 2 | Hai người đặt cùng slot qua Nginx | 1 HTTP `201`, 1 HTTP `409 SLOT_TAKEN` (đo trước revision `0007`, khi sức chứa còn 1). Gửi slot thuộc bác sĩ khác trả `404`. |
| Tuần 2 | Quyền xem/hủy và đặt lại | Người khác xem hoặc hủy nhận `404`. Chủ lịch hủy nhận `200 CANCELLED`; hủy lại nhận `409`. Sau khi hủy, đặt lại cùng slot nhận `201`. |
| Tuần 2 | Phát event và truy vết | Redis có `appointment.created` và `appointment.cancelled` theo thứ tự. ID `week2-6e8f63dc01-4-0` xuất hiện trong log Booking, Catalog, Auth và log relay. |
| Tuần 2 | Redis gián đoạn | Tắt Redis trong lúc đặt và hủy: HTTP `201` và `200`, PostgreSQL giữ 2 dòng outbox. Bật lại Redis: nhận đủ 2 event theo thứ tự, outbox của lịch thử còn 0 dòng. |
| Tuần 2 | Khởi động và scale | Sau khi thêm `sqlalchemy[asyncio]` để cài `greenlet`, Compose khởi động 10 container `healthy`. Booking chạy revision `0003`. Khi tăng lên 3 replica, Booking vẫn vượt qua phép thử HTTP/Redis; Prometheus thấy 3 target Booking `UP`. |
| Tuần 2 | Tắt êm khi đang xử lý request | Giữ request đọc lịch ở khóa PostgreSQL, gửi `SIGTERM` qua `docker compose stop booking-service`, rồi nhả khóa khi Uvicorn báo đang chờ. Request trả HTTP `200`, log có `Application shutdown complete.`, mã thoát container `0`. Request ID: `week2-graceful-stop-cb74dfc3`. |
| Tuần 2 | Hồi quy trên host | `26 passed, 19 warnings`. Xem phụ lục tuần 1 để biết các nhóm cảnh báo đã có trước. |

Trích log của một lượt đặt với 3 replica Booking (rút gọn đường dẫn Catalog):

```text
booking-service-3  request_id=week2-6e8f63dc01-4-0 POST /api/booking/appointments
catalog-service-1  request_id=week2-6e8f63dc01-4-0 GET /internal/booking/doctors/…/slots/…
auth-service-1     request_id=week2-6e8f63dc01-4-0 GET /api/auth/me
booking-service-2  request_id=week2-6e8f63dc01-4-0 published appointment.created
```

### Đo giới hạn connection pool

Gửi 12 request đồng thời vào `GET /api/booking/appointments/my` và giữ khóa bảng `appointments` khoảng 2,5 giây để các request cùng chờ DB. Lấy mẫu `pg_stat_activity` khoảng mỗi 75 ms theo `application_name` của Booking, rồi nhả khóa. PostgreSQL báo `max_connections=100`.

| Booking replicas | Pool size + overflow mỗi replica | Đỉnh kết nối Booking quan sát được | Đỉnh kết nối chờ khóa | HTTP 200 |
|---|---|---:|---:|---:|
| 1 | 5 + 5 | 10 | 10 | 12/12 |
| 1 | 2 + 2 | 4 | 4 | 12/12 |
| 3 | 5 + 5 | 15 | 12 | 12/12 |

Cả 3 replica đều có request chờ DB trong lần thử cuối. Giữ `5 + 5` mỗi replica để giới hạn số kết nối; phép thử này xác nhận pool áp dụng cấu hình, chưa xác định cấu hình tối ưu cho SLO.

Truy vấn dùng để lấy mẫu số kết nối Booking, gồm cả kết nối đang rảnh trong pool:

```sql
SELECT count(*) AS connections,
       count(*) FILTER (WHERE wait_event_type = 'Lock' AND query ILIKE '%appointments%') AS waiting,
       count(DISTINCT application_name) FILTER (
           WHERE wait_event_type = 'Lock' AND query ILIKE '%appointments%'
       ) AS waiting_replicas
FROM pg_stat_activity
WHERE application_name LIKE 'booking:%';
```

### Cách đối chiếu và tái hiện

Kết quả và lệnh tuần 1 nằm trong [phụ lục kiểm thử](ket-qua-kiem-thu.md). Tuần 2 dùng project Compose `slo-week2-check` và volume `slo-week2-check_pg-data`. Để tái hiện trên Windows, chạy từ thư mục gốc với `.env` và môi trường Python của dự án đã sẵn sàng:

```powershell
$env:POSTGRES_PORT = '127.0.0.1:15432'
$env:REDIS_PORT = '16379'
$env:GATEWAY_PORT = '127.0.0.1:18080'
$env:FRONTEND_PORT = '127.0.0.1:13001'
$env:PROMETHEUS_PORT = '127.0.0.1:19090'
$env:GRAFANA_PORT = '127.0.0.1:13000'
docker compose -p slo-week2-check up --build -d --wait
docker compose -p slo-week2-check port postgres 5432
```

Nạp dữ liệu vào volume thử bằng script seed. Trong phiên chạy seed, đổi host và port của `AUTH_DB_URL`, `CATALOG_DB_URL` và `BOOKING_DB_URL` sang `127.0.0.1:15432`, giữ nguyên tên DB và thông tin xác thực. Dùng `ALEMBIC_DB_HOST=127.0.0.1` và `REDIS_URL=redis://127.0.0.1:16379/0` cho tiến trình seed trên host; giữ cấu hình mạng nội bộ của Compose khi khởi động container.

```powershell
.\.venv\Scripts\python.exe scripts/check_booking.py --gateway http://127.0.0.1:18080
docker compose -p slo-week2-check logs auth-service catalog-service booking-service
```

Script tạo tài khoản và lịch thử, kiểm tra tranh chấp, quyền hủy và hai bản ghi `SENT` qua API Notification. Worker xóa event khỏi Redis sau khi xác nhận, nên đọc bản ghi đã lưu để tránh bỏ sót event đã xử lý. Đối chiếu mã request in ra với log. Phép thử SIGTERM và pool dùng khóa bảng chủ động trên DB thử; không chạy phép thử khóa trên DB chính.

Docker Desktop mất kết nối tới Linux Engine giữa hai lượt kiểm tra. Sau khi khởi động lại Docker Desktop, phép thử HTTP/Redis chạy lại thành công; các số đo Redis gián đoạn, SIGTERM và pool được lấy sau khi Engine hoạt động lại.

## 5. SLO và phương pháp đo tải

| Service | Mục tiêu thiết kế | Kết quả dưới tải (50 → 400 người dùng) |
|---|---|---|
| Auth | Thành công ≥ 99,5%; P95 < 150 ms | Đạt ở pha giữ tải (P95 49 ms, 0% lỗi). Vượt khi cold start và khi tải vượt ~100 người dùng (P95 1,8–2,0 giây). |
| Catalog | P95 < 80 ms | Đạt tới giây 340 (P95 48–66 ms). Vi phạm từ giây 360, đạt 279 ms ở cuối lượt. |
| Booking | P95 < 200 ms; 5xx < 1% | Đạt tới giây 340. Vi phạm từ giây 360; ở đỉnh P95 2.000 ms và 5xx 51%, toàn bộ là `503 DEPENDENCY_UNAVAILABLE`. |
| Notification | P95 < 400 ms; xử lý trong 30 giây từ lúc đặt | Trong pha giữ tải độ mới P95 là 0,9–4 giây, đạt. Vượt 30 giây ở hai đầu lượt khi hàng đợi còn event cũ hoặc đang tích (đỉnh 194 event). |

Số đo lấy từ lần chạy Locust ngày 03/12/2026, kịch bản 50 → 400 người dùng, tăng 120 giây, giữ 300 giây, tăng tiếp 180 giây; đối chiếu bằng Prometheus trên cùng cửa sổ. Ba service đều chạm trần một lõi CPU vì mỗi container chạy một tiến trình Uvicorn. Khi Auth và Catalog chậm, Booking hết timeout 2 giây của `httpx` và trả `503`, nên phần lớn 5xx của Booking là lan truyền từ service phụ thuộc, không phải lỗi ghi database. Tỷ lệ `409` chỉ 3 request, xác nhận dữ liệu thử không cạn khung giờ.

Điểm gãy của **máy demo** nằm quanh 100 người dùng đồng thời. Đây chưa phải điểm gãy của thiết kế: Locust chạy chung máy với hệ thống. Chi tiết và cách tái hiện ở [nhật ký kiểm thử](ket-qua-kiem-thu.md#03122026--tuần-3-bucket-hàng-đợi-dashboard-và-locust-ba-pha).

Lượt đo tuần 4 chạy lại cùng kịch bản trên stack riêng với 1 và 3 replica Booking: thông lượng 103,6 so với 102,5 req/s, P95 toàn lượt 2.400 so với 2.200 ms, tỷ lệ lỗi 4,37% so với 4,29%. Thêm replica không cải thiện rõ rệt vì Auth và Catalog vẫn chạm trần một lõi CPU, còn Booking trả `503` khi chờ hai service này quá 2 giây. Chi tiết bảng và giới hạn phép đo ở [nhật ký kiểm thử](ket-qua-kiem-thu.md#14122026--tuần-4-50-client-cùng-một-slot-và-1-với-3-replica-booking).

Prometheus lấy số liệu tại `/metrics`; Grafana dùng số liệu để hiển thị độ trễ, lưu lượng, lỗi và mức sử dụng tài nguyên. Một target `UP` chỉ cho biết Prometheus lấy được metrics. Nó không chứng minh SLO đã đạt.

Dashboard `clinic-sla` (uid `clinic-sla`) đặt cùng ngưỡng với bảng trên, nên màu vàng/đỏ trên biểu đồ là vi phạm SLO chứ không phải ngưỡng tuỳ chọn:

| Panel | Chỉ số | Vàng | Đỏ |
|---|---|---|---|
| Độ trễ HTTP | P95 theo `job` | 200 ms | 400 ms |
| Tỷ lệ lỗi 5xx | 5xx / tổng request | 0,5% | 1% |
| Hàng đợi và xử lý thông báo | `redis_queue_length` | 10 event | 50 event |
| Độ mới thông báo P95 | `notification_freshness_seconds` P95 | 10 giây | 30 giây |

Panel độ trễ dùng ngưỡng chung 200 ms và 400 ms, tức mốc chặt nhất của Booking và Notification. Muốn đọc đúng SLO riêng của Auth (150 ms) và Catalog (80 ms) thì xem đường P95 của từng `job` trong panel, không đọc màu.

Khi chạy Locust hoặc k6, tăng tải, giữ tải đủ lâu để đo ổn định, rồi tăng tiếp đến khi vượt ngưỡng. Ghi RPS thực tế, P95, tỷ lệ 5xx, tỷ lệ `409`, CPU/RAM, số kết nối DB và độ dài hàng đợi. Ghi cả phiên bản mã nguồn, cấu hình pool, số replica và bộ dữ liệu dùng để đo. So sánh 1 và 3 replica Booking bằng cùng kịch bản với dữ liệu tương đương. Không dùng các request `409` do slot cạn để đại diện cho tải ghi thành công.

Đã có: metric hàng đợi và event xử lý của Notification, dashboard Grafana sáu panel, ảnh dashboard tại thời điểm đo, lần chạy Locust ba pha, mức tải bắt đầu vi phạm SLO của từng service, phép so sánh 1 với 3 replica Booking và phép thử 50 client cùng một slot (1 HTTP `201`, 49 HTTP `409 SLOT_TAKEN`, đúng một dòng `CONFIRMED`; đo trước revision `0007`, khi sức chứa còn 1). Còn thiếu: lượt đo trên máy phát tải riêng để tách năng lực thiết kế khỏi giới hạn laptop.

## 6. Hồ sơ và tiếp đón theo chi nhánh

Auth sở hữu hồ sơ cá nhân. JWT của bệnh nhân và bác sĩ phải có `profile_complete: true` mới gọi được các API như đặt lịch, hỏi đáp và đánh giá. Lễ tân và quản trị được miễn bước hoàn tất hồ sơ. Booking xác minh chi nhánh của lễ tân qua Auth; lịch đã tiếp đón vẫn giữ suất khám và không thể bị hủy.

[Nhật ký kiểm thử](ket-qua-kiem-thu.md#14122026--hồ-sơ-bắt-buộc-sau-đăng-ký) ghi nhận 73 ca backend đạt trên stack Docker riêng. Đây là kết quả kiểm thử chức năng. Billing, Clinical và Laboratory vẫn nằm trong [kế hoạch mở rộng](superpowers/plans/2026-12-14-clinic-workflow.md).
