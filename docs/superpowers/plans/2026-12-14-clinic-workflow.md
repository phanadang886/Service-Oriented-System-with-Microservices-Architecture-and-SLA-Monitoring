# MedBooking — Kế hoạch mở rộng phòng khám

> Triển khai theo từng chặng, kiểm thử trên Compose project riêng trước khi cập nhật bản demo.

## Kiến trúc đã chốt

Giữ Auth, Catalog, Booking, Notification. Bổ sung Billing, Clinical và Laboratory trong các chặng sau. Mỗi service sở hữu DB riêng; trao đổi bằng HTTP nội bộ hoặc sự kiện. Chưa tách Scheduling: Catalog quản lý khung giờ công bố; Booking quản lý suất đã đặt, tiếp đón và chống đặt trùng bằng PostgreSQL. Giữ web MedBooking và các API hiện có.

## Chặng 1 — Chi nhánh và tiếp đón

- [x] Catalog: danh sách/tạo chi nhánh, mỗi slot thuộc một chi nhánh, lọc theo chi nhánh và trả tên chi nhánh trong API slot. Migration gán slot cũ cho chi nhánh mặc định.
- [x] Auth: chỉ quản trị viên cấp tài khoản `RECEPTIONIST`, gắn một chi nhánh cố định. API đăng ký công khai giữ nguyên. Booking xác minh chi nhánh nhân viên từ Auth theo phiên hiện tại.
- [x] Booking: lịch mới lưu `branch_id`, tên chi nhánh và giờ hẹn từ Catalog. Lịch cũ thiếu chi nhánh vẫn đọc/hủy theo quy tắc cũ. Lễ tân xem lịch trong ngày tại chi nhánh của mình và check-in. Lịch đã check-in giữ suất và không thể hủy. Gọi lại check-in trả thời điểm cũ. Không thực hiện check-in sai ngày giờ Việt Nam, sai chi nhánh hay lịch đã hủy.
- [x] Web: lọc slot theo chi nhánh trong đặt lịch, hiển thị chi nhánh và trạng thái tiếp đón cho chủ lịch, thêm màn tiếp đón dành cho lễ tân. Giữ giao diện theo `docs/giao-dien-medbooking.md`.
- [x] Kiểm thử: phân quyền/chi nhánh, check-in lặp, đua hủy với tiếp đón, dữ liệu cũ, migrations PostgreSQL, build React và smoke qua gateway.

## Chặng sau

1. **Billing:** hóa đơn, chụp giá, BHYT mô phỏng, thanh toán/hoàn tiền idempotent và phối hợp Booking. Bổ sung hồ sơ bệnh nhân, quyền nhập dữ liệu demo và chính sách hoàn tiền trước khi khóa luồng.
2. **Clinical và Laboratory:** nhận khám, nháp, chỉ định, kết quả và kết luận; phân quyền chi nhánh và bệnh sử. Chỉ kết luận khi các chỉ định đã có kết quả.
3. **Vận hành:** API contracts, sơ đồ, metrics/SLO cho service mới, kiểm thử lỗi liên dịch vụ và số đo tải trên MedBooking.
