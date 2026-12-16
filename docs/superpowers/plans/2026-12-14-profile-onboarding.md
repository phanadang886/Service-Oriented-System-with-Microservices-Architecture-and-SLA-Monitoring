# MedBooking — Hoàn tất hồ sơ trước khi sử dụng

- [x] Auth lưu hồ sơ riêng tư trong `auth_db`. Đăng ký bệnh nhân/bác sĩ vẫn tạo tài khoản trước; `GET/PUT /api/auth/me/profile` đọc và ghi hồ sơ của chính người đăng nhập. Trường bắt buộc: họ tên, ngày sinh, điện thoại, giới tính, tỉnh/thành, phường/xã, địa chỉ. Email bắt buộc từ đăng ký, chỉ đọc trong hồ sơ.
- [x] Auth cấp `profile_complete` trong JWT. Các API Booking, hỏi đáp và thông báo cá nhân trả `403 PROFILE_INCOMPLETE` cho bệnh nhân/bác sĩ thiếu hồ sơ, kể cả JWT cũ không có claim. API hồ sơ và dữ liệu công khai vẫn truy cập được theo quyền hiện tại. Lễ tân và quản trị được miễn bước này.
- [x] Web đưa tài khoản thiếu hồ sơ vào màn Cá nhân, khóa điều hướng nghiệp vụ và không lưu ngày sinh, điện thoại hoặc địa chỉ vào localStorage. Dùng bộ giao diện sẵn có. Địa danh là văn bản nhập tay để không phụ thuộc danh mục bên ngoài.
- [x] Chạy hồi quy cho cả backend, frontend và luồng Docker. Dùng hồ sơ hư cấu trong kịch bản kiểm thử và đo tải.
