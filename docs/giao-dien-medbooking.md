# MedBooking — Quy ước giao diện

Nguồn thiết kế: [MedBooking trên Figma](https://www.figma.com/design/FMpeN4BkOIV8u6ixqkocsb/Untitled?node-id=0-1). Trang `01 · MedBooking — UI` quy định bố cục và trạng thái; `03 · Design notes` giải thích cách áp dụng.

Mục tiêu là giúp người dùng so sánh bác sĩ, đọc phí khám và biết chính xác lịch hẹn đã được xác nhận hay chưa.

- Dùng Inter, nền trắng ngà `--canvas`, bề mặt trắng `--surface`, chữ `--ink` và `--muted`. Teal `--primary` dành cho hành động chính, lựa chọn hiện tại và trạng thái xác nhận. Dùng lại token trong `frontend/src/styles.css`.
- Ưu tiên danh sách theo hàng với dữ liệu thẳng cột. Trên mobile, chuyển thành khối dọc, đặt phí và nút hành động sau thông tin chính.
- Dùng chung kiểu nút `.btn`, trường nhập `.field`, bộ lọc `.segmented`, thông báo `Notice`, trạng thái tải `SkeletonRows` và hộp thoại `Dialog`.
- Viết rõ từng trạng thái: đang tải, không có dữ liệu, lỗi có thể thử lại, đang xử lý và thành công. Trạng thái phải đọc được bằng chữ; màu chỉ hỗ trợ nhận biết. Xác nhận hủy ngay trên dòng lịch tương ứng.
- Khi thêm màn hình, kiểm tra ở 320, 768, 1024 và 1440 px. Kiểm tra thứ tự Tab, phím Escape trong hộp thoại và vị trí focus sau khi đóng.
- Giữ hình thức tiết chế: viền mảnh, bo góc nhẹ, không gradient, không bóng đổ đậm và không dùng ảnh chân dung hay icon trang trí thay cho thông tin.

Áp dụng các quy ước này cho màn hình mới và các luồng mở rộng. Chọn bố cục theo tác vụ, nhưng giữ nguyên hệ màu, kiểu chữ, điều khiển và cách trình bày trạng thái.
