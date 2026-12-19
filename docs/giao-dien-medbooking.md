# MedBooking — Quy ước giao diện

Nguồn thiết kế: [MedBooking trên Figma](https://www.figma.com/design/FMpeN4BkOIV8u6ixqkocsb/Untitled?node-id=0-1). Trang `01 · MedBooking — UI` quy định bố cục và trạng thái; `03 · Design notes` giải thích cách áp dụng.

Mục tiêu là giúp người dùng so sánh bác sĩ, đọc phí khám và biết chính xác lịch hẹn đã được xác nhận hay chưa.

- Dùng Inter, nền trắng ngà `--canvas`, bề mặt trắng `--surface`, chữ `--ink` và `--muted`. Teal `--primary` dành cho hành động chính, lựa chọn hiện tại và trạng thái xác nhận. Dùng lại token trong `frontend/src/styles.css`.
- Ưu tiên danh sách theo hàng với dữ liệu thẳng cột. Trên mobile, chuyển thành khối dọc, đặt phí và nút hành động sau thông tin chính.
- Dùng chung kiểu nút `.btn`, trường nhập `.field`, bộ lọc `.segmented`, thông báo `Notice`, trạng thái tải `SkeletonRows` và hộp thoại `Dialog`.
- Viết rõ từng trạng thái: đang tải, không có dữ liệu, lỗi có thể thử lại, đang xử lý và thành công. Trạng thái phải đọc được bằng chữ; màu chỉ hỗ trợ nhận biết. Xác nhận hủy ngay trên dòng lịch tương ứng.
- Khi thêm màn hình, kiểm tra ở 320, 768, 1024 và 1440 px. Kiểm tra thứ tự Tab, phím Escape trong hộp thoại và vị trí focus sau khi đóng.
- Giữ hình thức tiết chế: viền mảnh, bo góc nhẹ, không gradient, không bóng đổ đậm và không dùng ảnh chân dung hay icon trang trí thay cho thông tin.
- Hộp thoại đăng nhập dùng ảnh nền mờ trang trí từ `frontend/public/img/detail-b.jpg` ở độ tương phản thấp. Nội dung nhập liệu và thông báo lỗi vẫn nằm trên bề mặt sáng, không dùng ảnh thay cho thông tin.

Áp dụng các quy ước này cho màn hình mới và các luồng mở rộng. Chọn bố cục theo tác vụ, nhưng giữ nguyên hệ màu, kiểu chữ, điều khiển và cách trình bày trạng thái.

## Mở rộng bản web

Ảnh BND Care giúp xác định các mục người dùng cần tìm. [BookingCare](https://bookingcare.vn/) là tham khảo về cách nhóm danh mục bác sĩ và phí khám. MedBooking giữ cấu trúc điều hướng web và dùng token Figma hiện có.

- **Trang chủ:** lối tắt đặt lịch, hỏi bác sĩ, bảng giá, quy trình và lịch sắp tới; người chưa đăng nhập thấy lời mời đăng nhập thay cho lịch.
- **Lễ tân (`RECEPTIONIST`):** hàng đợi yêu cầu khám, phân công bác sĩ, hộp thư bệnh viện, tra cứu bệnh nhân và tiếp đón theo chi nhánh.
- **Quản trị (`ADMIN`):** kế thừa toàn bộ quyền lễ tân, đồng thời thêm/vô hiệu hóa bệnh nhân và bác sĩ, tạo tài khoản lễ tân và xem lịch sử hoạt động.
- **Hồ sơ bác sĩ:** mở bằng tên bác sĩ trong danh sách. Hiện chức danh, chuyên khoa, mô tả khoa nếu có, phí khám, khung giờ mở gần nhất và điểm tổng hợp. Nút **Chọn lịch** mở luồng đặt lịch hiện tại. Hồ sơ thiếu thông tin chỉ hiện dữ liệu có nguồn.
- **Bảng giá:** dùng danh mục Catalog, tìm theo tên hoặc lọc theo khoa. Giá VND là phí khám minh họa của từng bác sĩ, chưa gồm xét nghiệm và thuốc.
- **Hỏi tư vấn:** hộp thư bất đồng bộ, gửi câu hỏi về lịch khám, chi phí và chuẩn bị trước buổi khám để bệnh viện tiếp nhận và phản hồi sau. Bệnh nhân có thể gửi thẳng cho bệnh viện hoặc chọn bác sĩ đang mở hộp thư; tài khoản bác sĩ liên kết hoặc quản trị viên bệnh viện trả lời trong hộp thư. Có trạng thái **Đang chờ bệnh viện phản hồi/Đã trả lời**, tự làm mới định kỳ, phân trang và tải lại. Không nhập dữ liệu sức khỏe nhạy cảm.
- **Đánh giá:** trong **Lịch của tôi**, bệnh nhân gửi một điểm từ 1 đến 5 cho lịch đã xác nhận và đã qua. Hồ sơ bác sĩ chỉ hiện trung bình và số lượt; khi rỗng ghi **Chưa có đánh giá**.
- **Cá nhân:** bệnh nhân và bác sĩ được đưa đến đây sau khi đăng nhập nếu chưa hoàn tất hồ sơ. Họ tên và email được điền sẵn; email chỉ đọc. Điền ngày sinh, điện thoại, giới tính, tỉnh/thành, phường/xã và địa chỉ để mở khóa tính năng. Tỉnh/thành và phường/xã nhập bằng văn bản. Form hai cột trên desktop, một cột trên điện thoại. Lễ tân và quản trị chỉ sửa tên hiển thị.

### Đặt lịch theo loại hình
- Chọn **Khám sức khỏe định kỳ** hoặc **Khám theo yêu cầu** trước khi nhập ngày.
- Khám định kỳ chỉ cần chi nhánh, ngày và khung giờ. Hệ thống tự chọn một bác sĩ đa khoa đang rảnh, ưu tiên người ít lịch nhất trong 2 tuần tới. Không cần chọn khoa hay bác sĩ, không tạo yêu cầu chờ admin.
- Khám theo yêu cầu hiện chuyên khoa và bác sĩ tùy chọn như trước.
- Chỉ chọn ngày trong **14 ngày** tính từ hôm nay. Dữ liệu mẫu có khung giờ cho 10 ngày làm việc.
- Khám theo yêu cầu hiện thêm **Chuyên khoa** và **Bác sĩ** (tùy chọn); nếu chưa chọn bác sĩ, danh sách bác sĩ mở theo khoa và giữ ngày đã nhập.

### Đăng ký và tài khoản nội bộ
- Giao diện đăng ký công khai chỉ tạo tài khoản bệnh nhân, không cho chọn vai trò.
- Tài khoản `DOCTOR`, `ADMIN` và `RECEPTIONIST` do quản trị viên hoặc script demo cấp; không tự đăng ký qua giao diện. `ADMIN` là vai trò quản trị đầy đủ; `RECEPTIONIST` là vai trò lễ tân kế thừa nghiệp vụ tiếp nhận cũ.

### Chi nhánh và tiếp đón

- Hộp thoại đặt lịch có bộ lọc **Chi nhánh**. Khi chưa lọc, mỗi khung giờ hiện tên chi nhánh; lịch đã đặt giữ tên tại thời điểm đặt.
- Tài khoản lễ tân mở màn **Tiếp đón** theo chi nhánh được phân công. Danh sách có bộ lọc chờ/đã tiếp đón và nút xác nhận trên từng lịch.
- **Lịch của tôi** hiển thị trạng thái **Đã tiếp đón** và bỏ thao tác hủy khi lịch đã check-in.
- **Quản trị** dùng ba mục **Chưa xử lý**, **Đã xử lý**, **Tra cứu bệnh nhân**. Mỗi yêu cầu là một thẻ thông báo có tên bệnh nhân, loại yêu cầu, thời gian và nội dung rút gọn; bấm thẻ để xem hồ sơ, phản hồi và lịch hẹn.
- Thẻ chuyển sang **Đã xử lý** khi bấm **Đã xử lý yêu cầu**, không tự chuyển khi trả lời. Cả hai mục lọc theo ngày và tên bệnh nhân.
- **Tra cứu bệnh nhân** tìm theo họ tên, email, điện thoại, ngày sinh, giới tính hoặc địa chỉ đã lưu; mở được cả bệnh nhân chưa gửi yêu cầu. Tại đây đặt, đổi hoặc hủy lịch hộ. Lịch đã tiếp đón không đổi/hủy được; lịch đã thanh toán sẽ cần bước hoàn tiền khi Billing được bổ sung.

## Dữ liệu demo hỏi bác sĩ

Sau khi nạp danh mục mẫu, chạy `python scripts/seed_demo_doctor.py` trên stack demo local. Lệnh tạo hồ sơ hư cấu **Bác sĩ MedBooking Demo** và tài khoản `DOCTOR` tương ứng. Thông tin đăng nhập nằm trong `.pytest_cache/medbooking-doctor-8080.json`, đã được Git bỏ qua. Nếu dùng project thử riêng, chỉ rõ `--gateway-port` và `--postgres-port` của cùng stack; đặt `REDIS_URL` trỏ Redis thử để xoá đúng cache.

Đăng nhập bằng tài khoản bệnh nhân riêng, gửi câu hỏi từ hồ sơ. Đổi sang tài khoản bác sĩ thử nghiệm, mở **Hỏi tư vấn** để trả lời, rồi kiểm tra lại từ tài khoản bệnh nhân. Để tạo hồ sơ thủ công, quản trị viên dùng `POST /api/catalog/doctors` với `user_id` của tài khoản `DOCTOR` thử nghiệm.
