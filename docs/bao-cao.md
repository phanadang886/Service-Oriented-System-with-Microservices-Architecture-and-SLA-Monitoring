# Thiết kế hệ thống dịch vụ theo kiến trúc microservices kèm giám sát SLA

## 1. Kiến trúc hệ thống

Hệ thống dùng nghiệp vụ đặt lịch khám trực tuyến để triển khai bốn vi dịch vụ. Auth lưu tài khoản và phát JWT. Catalog quản lý khoa, bác sĩ và khung giờ, đồng thời dùng Redis làm bộ nhớ đệm. Booking phụ trách lịch hẹn. Notification đọc sự kiện đặt và hủy lịch để ghi thông báo cho bệnh nhân và bác sĩ.

Mỗi dịch vụ sở hữu một cơ sở dữ liệu PostgreSQL riêng. Các yêu cầu API từ trình duyệt đi qua Nginx. Các dịch vụ kiểm tra JWT và quyền truy cập theo nghiệp vụ. Nginx giới hạn lưu lượng theo IP và xử lý CORS. Prometheus thu thập số liệu từ các dịch vụ và exporter. Grafana đọc dữ liệu từ Prometheus và tự nạp dashboard lúc khởi động.

![Sơ đồ kiến trúc hệ thống](diagrams/kien-truc.svg)

## 2. Xử lý đặt trùng và gửi thông báo

### 2.1 Hai bệnh nhân đặt cùng khung giờ

Booking giới hạn 3 lịch khám theo yêu cầu cho mỗi khung giờ. Trong một giao dịch, Booking lấy khoá theo `slot_id`, đếm số lịch `CONFIRMED`, rồi mới ghi lịch mới nếu còn chỗ. Request đến sau chờ khoá nên không thể cùng thấy một chỗ trống. Khi đã đủ 3 lịch, API trả HTTP `409 SLOT_FULL`. Lịch đã hủy không tính vào sức chứa, nên khung giờ vẫn nhận lịch mới sau khi hủy. Revision `0007` đã bỏ chỉ mục duy nhất `uniq_active_slot` từng chỉ cho phép một lịch mỗi khung giờ.

![Sơ đồ xử lý hai bệnh nhân đặt cùng khung giờ](diagrams/dat-lich-dong-thoi.svg)

### 2.2 Gửi thông báo và khôi phục sau gián đoạn

Booking đưa sự kiện vào Redis Streams. Notification xử lý sự kiện trong tiến trình riêng, nên việc ghi thông báo không nằm trên đường xử lý yêu cầu đặt lịch. Một sự kiện hợp lệ tạo hai dòng `notifications`. Mỗi dòng tương ứng với một người nhận và được bảo vệ bởi khóa `(event_id, recipient_id)`. Thông báo bản demo được lưu trong PostgreSQL và ghi ở mức INFO, kèm tên bác sĩ, khoa và thời gian khám.

Worker hoàn tất giao dịch PostgreSQL trước khi xác nhận và xóa dòng khỏi stream. Nếu PostgreSQL tạm gián đoạn, worker để dòng ở trạng thái chờ và lấy lại bằng `XAUTOCLAIM`. Nếu worker dừng sau khi đã ghi DB, lần chạy tiếp theo gặp khóa đã tồn tại và bỏ qua thao tác tạo thông báo trùng. Dòng không đọc được hoặc sai định dạng được ghi vào `dead_letter_events` trước khi xác nhận, để worker tiếp tục xử lý các dòng khác.

![Sơ đồ xử lý thông báo với Redis Streams](diagrams/xu-ly-thong-bao.svg)

## 3. Giám sát và cam kết mức dịch vụ

| Thành phần | Mục tiêu SLO |
| --- | --- |
| Auth | Tỷ lệ thành công ≥ 99,5%, P95 < 150 ms |
| Catalog | P95 < 80 ms |
| Booking | P95 < 200 ms, tỷ lệ lỗi 5xx < 1% |
| Notification | P95 < 400 ms, độ mới thông báo ≤ 30 giây |

Dashboard có sáu biểu đồ. Độ trễ hiển thị P50, P90, P95 và P99 từ histogram HTTP, kèm P95 thời gian từ lúc Booking phát sự kiện đến khi Notification lưu thông báo. Lưu lượng hiển thị request mỗi giây của dịch vụ và gateway. Tỷ lệ lỗi tính số phản hồi HTTP 5xx trên tổng request của từng dịch vụ. Biểu đồ bão hòa hiển thị số lõi CPU đang dùng và bộ nhớ working set của các container. Hai biểu đồ còn lại theo dõi hàng đợi thông báo: `redis_queue_length` cùng tốc độ xử lý event theo kết quả, và P95 độ mới thông báo so với mốc 30 giây. Nginx exporter đọc `stub_status` qua mạng nội bộ để đo số request và kết nối, còn cAdvisor thu thập tài nguyên container. `stub_status` không cung cấp độ trễ hoặc mã trạng thái HTTP cho gateway.

Ngưỡng trên biểu đồ đặt đúng bằng bảng mục tiêu: P95 của từng service, tỷ lệ 5xx 0,5%/1%, hàng đợi 10/50 event và độ mới thông báo 10/30 giây. Nhờ vậy màu vàng hoặc đỏ là vi phạm SLO, không phải ngưỡng trang trí.

Các ngưỡng trong bảng là mục tiêu. Phần kết quả cần đưa vào số liệu Locust và Prometheus đo trên cùng cấu hình, với tập khung giờ còn trống tương đương giữa hai lần chạy. Ghi rõ số người dùng đồng thời, thông lượng, P95, tỷ lệ lỗi, tài nguyên của hệ thống và tài nguyên của máy phát tải. Dùng biểu đồ để xác định lần đầu vi phạm SLO và so sánh với lần đo sau khi mở rộng Booking.

## 4. Kiểm chứng khi tích hợp

- Bộ kiểm thử sẵn có kiểm tra đăng nhập thành công và cách Auth từ chối thông tin đăng nhập sai.
- Kiểm thử 4 yêu cầu đồng thời vào cùng một khung giờ qua Nginx: 3 HTTP `201`, 1 HTTP `409 SLOT_FULL`; PostgreSQL giữ đúng 3 dòng `CONFIRMED`. Sau khi hủy cả 3 lịch, khung giờ còn 0 dòng xác nhận và nhận được lịch mới.
- Kiểm thử Notification gửi lại cùng một sự kiện và kiểm tra mỗi người nhận chỉ có một thông báo. Kiểm thử cũng mô phỏng worker dừng trước khi ghi, DB tạm thất bại và một sự kiện JSON hỏng đứng trước sự kiện hợp lệ.
- Trong Prometheus, kiểm tra các job `auth`, `catalog`, `booking`, `notification`, `nginx` và `cadvisor` ở trang **Targets**. Trong Grafana, mở dashboard **Giám sát SLA đặt lịch khám** và tạo lưu lượng để kiểm tra các biểu đồ.

Kết quả tích hợp và số đo tải theo từng mốc nằm trong [nhật ký kiểm thử](ket-qua-kiem-thu.md). Trạng thái `UP` chỉ xác nhận Prometheus lấy được số liệu; không chứng minh hệ thống đạt SLO dưới tải.

## 5. Hồ sơ và tiếp đón theo chi nhánh

Sau đăng ký, bệnh nhân và bác sĩ phải hoàn tất hồ sơ trong Auth trước khi dùng các API nghiệp vụ. Lễ tân chỉ truy cập lịch tại chi nhánh được phân công. Booking ghi thời điểm tiếp đón và không cho hủy lịch đã check-in. Xem [kiến trúc mở rộng](architecture.md#mở-rộng-phòng-khám-theo-từng-chặng) và [kiểm thử hồ sơ bắt buộc](ket-qua-kiem-thu.md#14122026--hồ-sơ-bắt-buộc-sau-đăng-ký).

[Nguồn chỉnh sửa ba sơ đồ trong draw.io](diagrams/bao-cao.drawio) · [Kiến trúc](architecture.md) · [Hợp đồng API](api-spec.md)
