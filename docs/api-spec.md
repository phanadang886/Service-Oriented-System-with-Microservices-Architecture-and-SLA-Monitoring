# Đặc tả API

> Chốt trước khi code. Cả 3 người đọc file này, không ai tự suy diễn endpoint.
> Nếu cần đổi, báo cả nhóm trước — đừng tự đổi rồi mới nói.

---

## Quy ước chung

**Base URL qua gateway:**

```
http://localhost:8080/api/{service}
```

| Service | Tiền tố | Cổng nội bộ |
|---|---|---|
| Auth | `/api/auth` | 8001 |
| Catalog | `/api/catalog` | 8002 |
| Booking | `/api/booking` | 8003 |
| Notification | `/api/notification` | 8004 |

**Kiểu dữ liệu:** JSON, UTF-8.

**Xác thực:** các endpoint yêu cầu đăng nhập cần header:

```
Authorization: Bearer <token>
```

Đăng ký, đăng nhập và các endpoint được mô tả là công khai không cần token.

**Mã lỗi chuẩn:**

| Mã | Ý nghĩa |
|---|---|
| 400 | Dữ liệu gửi lên sai định dạng |
| 401 | Chưa đăng nhập, hoặc token hết hạn |
| 403 | Đã đăng nhập nhưng không có quyền |
| 404 | Không tìm thấy |
| 409 | Xung đột dữ liệu — ví dụ khung giờ đã đủ 3 lịch |
| 422 | Dữ liệu sai định dạng (FastAPI tự trả về) |
| 500 | Lỗi server |

**Định dạng lỗi trả về — dùng chung cho mọi service:**

```json
{
  "detail": "Khung giờ này đã đủ 3 bệnh nhân khám theo yêu cầu",
  "code": "SLOT_FULL"
}
```

Trường `code` là mã ngắn gọn để frontend và test xử lý, không phải đọc chuỗi tiếng Việt.

**Phân trang — mọi endpoint trả về danh sách:**

```
?page=1&limit=20
```

Response:

```json
{
  "items": [...],
  "total": 245,
  "page": 1,
  "limit": 20
}
```

Không phân trang thì sẽ có lúc API trả 5000 bác sĩ một lệnh.

**Mã định danh request:** client gửi kèm header `X-Request-ID`, server ghi lại vào log. Nếu client không gửi thì server tự sinh. Giá trị này đi qua cả 4 service.

---

## Service 1 — Auth

Cổng 8001. Phụ trách: **người Thành**.

### POST `/api/auth/register`

```json
{
  "email": "nam@example.com",
  "password": "matkhau123",
  "full_name": "Nguyễn Văn Nam",
  "role": "PATIENT"
}
```

`role` chỉ nhận `PATIENT` hoặc `DOCTOR`. Không cho tự đặt `ADMIN`.

Response `201`:
```json
{
  "id": "uuid",
  "email": "nam@example.com",
  "full_name": "Nguyễn Văn Nam",
  "role": "PATIENT",
  "branch_id": null,
  "profile_complete": false,
  "created_at": "2026-10-11T08:00:00Z"
}
```

Lỗi `409` nếu email đã tồn tại, code `EMAIL_EXISTS`.

### POST `/api/auth/login`

```json
{
  "email": "nam@example.com",
  "password": "matkhau123"
}
```

Response `200`:
```json
{
  "access_token": "eyJhbGci...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "uuid",
    "role": "PATIENT",
    "branch_id": null,
    "profile_complete": false
  }
}
```

Lỗi `401` code `INVALID_CREDENTIALS`. Cố ý trả chung thông báo cho sai email và sai mật khẩu, không nói rõ cái nào sai — tránh lộ thông tin email nào đã đăng ký.

**Lưu ý demo:** giao diện đăng ký chỉ tạo `PATIENT`; API đăng ký vẫn nhận `DOCTOR` cho kịch bản demo. Để nhận câu hỏi hoặc xem lịch bác sĩ, tài khoản phải hoàn tất hồ sơ và được liên kết với hồ sơ bác sĩ trong Catalog. Xem [cách tạo bác sĩ demo](giao-dien-medbooking.md#dữ-liệu-demo-hỏi-bác-sĩ). Các vai trò `ADMIN` và `RECEPTIONIST` không được cấp qua đăng ký công khai.

### GET `/api/auth/me`

Response `200`: giống hình người dùng ở `register`.

### PATCH `/api/auth/me`

Thay đổi tên hiển thị của tài khoản đang đăng nhập: `{ "full_name": "Nguyễn Văn Nam" }`. Tên được bỏ khoảng trắng đầu/cuối và phải dài 2–255 ký tự. Không chấp nhận trường khác. Trả `200` cùng cấu trúc với `GET /me`.

### GET, PUT `/api/auth/me/profile`

- `GET` đọc hồ sơ riêng tư của chính tài khoản đang đăng nhập. Trường chưa có trả `null`; email đăng nhập dùng lại từ tài khoản. Phản hồi có `Cache-Control: no-store`.
- `PUT` dành cho `PATIENT` và `DOCTOR`. Gửi đủ `full_name`, `date_of_birth` (`YYYY-MM-DD`), `phone` (số di động Việt Nam, nhận `0` hoặc `+84`), `gender` (`MALE`, `FEMALE`, `OTHER`, `PREFER_NOT_TO_SAY`), `province`, `ward`, `address`. Không gửi email, vai trò hoặc mã người dùng.
- Trả `200` với `{profile, session}`. `session` có cùng cấu trúc với đăng nhập: JWT mới giữ thời hạn cũ và mang `profile_complete: true`. JWT không chứa các trường hồ sơ mới. `GET /me` và đăng nhập cũng trả trạng thái hoàn tất nhưng không trả các trường riêng tư mới.
- Lịch cá nhân, đặt/hủy lịch, lịch bác sĩ, đánh giá, hỏi đáp và thông báo cá nhân trả `403 PROFILE_INCOMPLETE` nếu JWT bệnh nhân hoặc bác sĩ chưa có `profile_complete: true`. API công khai vẫn đọc được. Lễ tân và quản trị dùng hồ sơ tài khoản đã được cấp, không bị chặn bởi bước này.

### Mô hình vai trò nhân viên

`RECEPTIONIST` là vai trò lễ tân thay cho nhóm thao tác quản trị nghiệp vụ trước đây: tiếp nhận, tra cứu bệnh nhân, xem yêu cầu khám thông thường, phân công bác sĩ, xử lý câu hỏi và thực hiện đặt/hủy lịch hộ trong phạm vi chi nhánh khi phù hợp. `ADMIN` kế thừa toàn bộ quyền nghiệp vụ của lễ tân và có thêm quyền quản trị dữ liệu toàn hệ thống.

Các quyền chỉ dành cho `ADMIN` gồm tạo/vô hiệu hóa bệnh nhân, thêm/vô hiệu hóa hồ sơ bác sĩ, tạo tài khoản lễ tân và xem nhật ký hoạt động. Vô hiệu hóa là thao tác mềm (`is_active=false`) để giữ lịch sử khám, thông báo và audit; tài khoản/hồ sơ bị vô hiệu hóa không xuất hiện trong danh sách công khai và không đăng nhập được.

### GET `/api/auth/admin/patients`

`ADMIN` và `RECEPTIONIST` được tra cứu tài khoản bệnh nhân theo `q` (khớp một phần họ tên, email, điện thoại, giới tính, tỉnh/thành, phường/xã, địa chỉ hoặc ngày sinh), phân trang `page`, `limit` (tối đa 100). Trả `{items, total, page, limit}`; mỗi mục có `id`, `email`, `full_name`. Dùng cho màn đặt và hủy lịch hộ.

`GET /api/auth/admin/patients/{patient_id}` trả hồ sơ đầy đủ các trường đã lưu: họ tên, email, ngày sinh, điện thoại, giới tính, tỉnh/thành, phường/xã, địa chỉ. Chỉ tài khoản `PATIENT`; sai mã trả `404 PATIENT_NOT_FOUND`.

### POST, DELETE `/api/auth/admin/patients`

Chỉ `ADMIN`. `POST /api/auth/admin/patients` nhận `email`, `password`, `full_name` để tạo tài khoản bệnh nhân và ghi audit `CREATE_PATIENT`. `DELETE /api/auth/admin/patients/{patient_id}` vô hiệu hóa mềm tài khoản, ghi `DEACTIVATE_PATIENT` và trả `{id, active:false}`. Email trùng trả `409 EMAIL_EXISTS`.

### POST `/api/auth/receptionists`

Chỉ `ADMIN` được cấp tài khoản `RECEPTIONIST` bằng `email`, `password`, `full_name` và `branch_id` (UUID chi nhánh). Auth xác minh chi nhánh qua Catalog. Trả `201` với hồ sơ tài khoản, `404 BRANCH_NOT_FOUND` nếu chi nhánh không tồn tại, `409 EMAIL_EXISTS` nếu trùng email hoặc `503 DEPENDENCY_UNAVAILABLE` nếu không xác minh được. Đăng ký công khai không cấp vai trò lễ tân. Đăng nhập và `/me` trả `branch_id` của lễ tân; các vai trò khác nhận `null`.

### GET `/api/auth/admin/audit-logs`

Chỉ `ADMIN`. Trả nhật ký thao tác phân trang theo thời gian mới nhất, gồm `actor_id`, `actor_role`, `action`, `target_type`, `target_id`, `details` và `created_at`. Nhật ký được ghi khi tạo/vô hiệu hóa bệnh nhân, thêm/vô hiệu hóa bác sĩ, tạo tài khoản lễ tân và các thao tác quản trị liên dịch vụ.

---

## Service 2 — Catalog

Cổng 8002. Phụ trách: **người Thành**. Đọc nhiều, có cache Redis.

### GET `/api/catalog/branches`, GET `/api/catalog/branches/{branch_id}`

API công khai. Danh sách phân trang; chi tiết trả `id`, `name` và `address` (có thể `null`). Mã chi nhánh không tồn tại trả `404 BRANCH_NOT_FOUND`.

### POST `/api/catalog/branches`

Chỉ `ADMIN`. Nhận `name` và `address` tùy chọn. Trả `201`; tên đã có trả `409 BRANCH_EXISTS`.

### GET `/api/catalog/departments`

```json
{
  "items": [
    { "id": "uuid", "name": "Nội", "description": "Khoa Nội trưởng" }
  ],
  "total": 8, "page": 1, "limit": 20
}
```

### GET `/api/catalog/doctors`

Tham số lọc:

| Tham số | Kiểu | Ý nghĩa |
|---|---|---|
| `department_id` | uuid | Lọc theo khoa |
| `q` | string | Tìm theo tên |
| `accepts_questions` | bool | `true`: chỉ hiện hồ sơ đang hoạt động liên kết với tài khoản `DOCTOR` đã xác nhận qua Auth |
| `page`, `limit` | int | Phân trang |

```json
{
  "items": [
    {
      "id": "uuid",
      "full_name": "BS. Trần Minh Nam",
      "title": "Tiến sĩ",
      "department": { "id": "uuid", "name": "Nội" },
      "price": 300000
    }
  ],
  "total": 62, "page": 1, "limit": 20
}
```

**Cache:** kết quả cache trong Redis 5 phút. Khi `POST`/`DELETE` bác sĩ hoặc khung giờ, phải xoá cache liên quan — không xoá thì người dùng thấy dữ liệu cũ tối đa 5 phút.

### GET `/api/catalog/doctors/{doctor_id}`

Trả thông tin công khai của hồ sơ đang hoạt động, với cấu trúc từng mục của danh sách bác sĩ và hai trường bổ sung: `department_description` (string hoặc `null`), `accepts_questions` (bool). Không trả `user_id`. Hồ sơ thiếu hoặc ngừng hoạt động trả `404 DOCTOR_NOT_FOUND`.

Catalog xác minh liên kết qua `POST /internal/catalog/doctor-accounts` trong mạng Docker. Auth chỉ trả tập ID ứng với tài khoản `DOCTOR`; endpoint không được công bố qua gateway. Nếu Auth chưa sẵn sàng, hồ sơ vẫn đọc được với `accepts_questions: false`; danh sách lọc hỏi đáp và thao tác gửi mới trả `503 DEPENDENCY_UNAVAILABLE`.

### GET `/api/catalog/doctors/{doctor_id}/slots`

Trả các khung giờ công bố, kèm `branch` (`id`, `name`, `address`). Dùng `branch_id` để lọc theo chi nhánh.

```json
{
  "items": [
    {
      "id": "uuid",
      "doctor_id": "uuid",
      "start_time": "2026-10-12T09:00:00Z",
      "end_time": "2026-10-12T09:30:00Z",
      "is_available": true
    }
  ],
  "total": 8, "page": 1, "limit": 20
}
```

**Lưu ý thiết kế:** `is_available` ở đây là **gợi ý**, không phải cam kết. Khung giờ có thể còn trống lúc này nhưng người khác đặt mất 1 giây sau. Chỉ `booking` mới quyết định thật. Nói rõ điều này trong tài liệu API để không ai hiểu nhầm.

### POST `/api/catalog/doctors` (chỉ ADMIN)

Chỉ `ADMIN`. Tạo hồ sơ bác sĩ mới; hồ sơ được đưa vào danh sách hoạt động ngay sau khi tạo. `DELETE /api/catalog/admin/doctors/{doctor_id}` cũng chỉ dành cho `ADMIN` và vô hiệu hóa mềm hồ sơ, ghi audit `DEACTIVATE_DOCTOR`.

```json
{
  "full_name": "BS. Lê Thị Hồng",
  "title": "Thạc sĩ",
  "department_id": "uuid",
  "price": 250000
}
```

### POST `/api/catalog/doctors/{doctor_id}/slots` (chỉ ADMIN)

```json
{
  "start_time": "2026-10-12T09:00:00Z",
  "end_time": "2026-10-12T09:30:00Z"
}
```

Lỗi `409` nếu khung giờ chồng lấn, code `SLOT_OVERLAP`.
Có thể truyền `branch_id`; nếu bỏ qua, slot thuộc **Chi nhánh chính**. Một bác sĩ không thể mở hai ca chồng giờ ở hai chi nhánh.

### GET, POST `/api/catalog/questions`

`RECEPTIONIST` có cùng quyền hộp thư bệnh viện với `ADMIN` để tiếp nhận, đọc và phản hồi bất đồng bộ; `ADMIN` vẫn có quyền quản trị toàn hệ thống.

Phản hồi hộp thư có `Cache-Control: no-store` và không chứa ID tài khoản người gửi hoặc người nhận.

- `GET` dùng JWT `PATIENT`, `DOCTOR`, `ADMIN` hoặc `RECEPTIONIST`; trả `{items, total, page, limit}` (mặc định trang 1, 20 mục; tối đa 100 mục). Bệnh nhân chỉ đọc câu của mình. Bác sĩ chỉ đọc câu gửi tới tài khoản đang liên kết với hồ sơ. Lễ tân và quản trị viên xem hộp thư bệnh viện để tiếp nhận và phản hồi sau. Mỗi mục có `id`, `doctor_id`, `doctor_name`, `question`, `answer` (hoặc `null`), `status` (`PENDING` hoặc `ANSWERED`), `created_at`, `answered_at` (hoặc `null`).
- `POST` chỉ dành cho `PATIENT`: `{ "id": "uuid", "doctor_id": "uuid hoặc null", "question": "Cần chuẩn bị gì trước buổi khám?" }`. `doctor_id` có thể bỏ qua/để `null` để gửi thẳng vào hộp thư bệnh viện; nếu chỉ định bác sĩ thì hồ sơ đó phải đang mở hộp thư hỏi đáp. Đây là thao tác tiếp nhận bất đồng bộ: API lưu câu hỏi và trả về trạng thái `PENDING`; bệnh viện/bác sĩ phản hồi sau qua hộp thư. `id` do web tạo cho lần gửi; câu hỏi sau khi cắt khoảng trắng phải dài 5–1.000 ký tự. Lần đầu trả `201`, gửi lại cùng ID và nội dung trả `200`. Đổi nội dung hoặc dùng ID đã thuộc lượt gửi khác trả `409 QUESTION_ID_REUSED`. Hồ sơ không tồn tại trả `404`; hồ sơ chưa liên kết trả `409 QUESTIONS_UNAVAILABLE`.

### GET `/api/catalog/admin/questions`, PUT `/api/catalog/admin/questions/{question_id}/resolve`

Các endpoint này dành cho `ADMIN` và `RECEPTIONIST`; lễ tân có thể tiếp nhận, phản hồi và đánh dấu xử lý câu hỏi.

`ADMIN` và `RECEPTIONIST`. `GET` trả mọi câu hỏi (không giới hạn người nhận), lọc `q` theo tên người gửi hoặc nội dung, `date_from`/`date_to` theo ngày gửi (UTC+7), `resolved=true|false`, phân trang. Mỗi mục có `patient_id`, `patient_name`, `resolved_at`.

`PUT .../resolve` nhận `{ "resolved": true }` để chuyển sang **Đã xử lý**, `false` để mở lại. Trả câu hỏi đã cập nhật.

`POST /api/catalog/questions/{question_id}/replies` nhận `{ "body": "..." }` (2–1.000 ký tự) cho phép gửi **nhiều phản hồi**. `DOCTOR` phải là người nhận câu hỏi; `ADMIN` trả lời được mọi câu. Mỗi câu trả lời lưu riêng trong `replies`; trường `answer` giữ nội dung mới nhất để tương thích.

### PUT `/api/catalog/questions/{question_id}/answer`

`DOCTOR` được liên kết với hồ sơ nhận câu hỏi, hoặc `ADMIN`/`RECEPTIONIST` của bệnh viện có thể trả lời. Body `{ "answer": "Mang mã lịch hẹn." }`, dài 2–1.000 ký tự sau khi bỏ khoảng trắng đầu/cuối. Trả `200` với mục đã cập nhật và chuyển trạng thái sang `ANSWERED`; gửi lại cùng nội dung trả cùng kết quả. Câu hỏi không thuộc bác sĩ này trả `404 QUESTION_NOT_FOUND`. Đổi câu đã trả lời trả `409 QUESTION_ALREADY_ANSWERED`.

### POST, GET `/api/catalog/patient-requests`

`POST` chỉ dành cho `PATIENT` đã hoàn tất hồ sơ. Body `{ "patient_name": "Nguyễn Văn Nam", "patient_profile_id": "uuid hoặc null", "symptoms": "Đau đầu ba ngày", "consultation_type": "NORMAL", "department_id": "uuid hoặc null", "preferred_date": "2027-01-10" }`. `patient_name` dài 2–255 ký tự, `symptoms` dài 2–2.000 ký tự. Trả `201` với yêu cầu ở trạng thái `PENDING`. `GET` trả các yêu cầu `NORMAL` của chính người gọi, phân trang `page`, `limit` (tối đa 100).

### GET `/api/catalog/admin/requests`, PUT `/api/catalog/admin/requests/{request_id}/assign`

Các endpoint này dành cho `ADMIN` và `RECEPTIONIST`. Lễ tân xử lý hàng đợi yêu cầu khám; `ADMIN` có thêm quyền quản lý dữ liệu và không bị giới hạn chi nhánh ở các màn tiếp đón.

`ADMIN` và `RECEPTIONIST` của bệnh viện. `GET` trả toàn bộ yêu cầu `NORMAL`, lọc `status=PENDING` hoặc `status=ASSIGNED`, `q` theo tên bệnh nhân, `date_from`/`date_to` theo ngày gửi (UTC+7), `resolved=true|false`, phân trang.

`PUT /api/catalog/admin/requests/{request_id}/resolve` nhận `{ "resolved": true }` để chuyển yêu cầu sang **Đã xử lý**, hoặc `false` để mở lại. Phản hồi có `resolved_at`, `resolved_by`. `PUT` nhận `{ "doctor_id": "uuid" }`, gán bác sĩ đang hoạt động và chuyển trạng thái sang `ASSIGNED`; bác sĩ hoặc yêu cầu không tồn tại trả `404`. Mỗi mục gồm người bệnh, triệu chứng, khoa, ngày mong muốn, bác sĩ được gán, trạng thái và mốc thời gian.

---

## Service 3 — Booking

Cổng 8003. Phụ trách: **người Panh**. Nghiệp vụ chính, có xử lý tranh chấp.

### GET `/api/booking/periodic/slots`, POST `/api/booking/periodic/appointments`

Dành cho `PATIENT` đã hoàn tất hồ sơ. `GET` nhận `date` (trong 14 ngày) và `branch_id` tùy chọn; trả các `start_time` còn ít nhất một bác sĩ đa khoa rảnh, kèm `available`. Bác sĩ đủ điều kiện do Catalog đánh dấu `is_general_practice`.

`POST` nhận `{ "start_time": "...", "branch_id": "uuid hoặc null" }`. Booking chọn ngẫu nhiên trong nhóm bác sĩ rảnh ở giờ đó, ưu tiên người ít lịch xác nhận nhất trong 14 ngày tới; kiểm tra lại từng khung trong giao dịch. Không còn bác sĩ rảnh trả `409 PERIODIC_SLOT_UNAVAILABLE`. Lịch tạo có `appointment_type: "PERIODIC"`. Mỗi khung của một bác sĩ chỉ nhận một lịch định kỳ; lịch theo yêu cầu không được đặt vào khung đã có lịch định kỳ.

### POST `/api/booking/appointments`

```json
{
  "doctor_id": "uuid",
  "slot_id": "uuid",
  "note": "Khám tái"
}
```

`PATIENT` và `DOCTOR` đặt cho chính mình. `ADMIN` đặt hộ bằng cách thêm `patient_id`; bỏ trống trường này trả `422 PATIENT_REQUIRED`, còn người không phải quản trị gửi `patient_id` trả `403 FORBIDDEN`.

Chỉ nhận khung giờ trong **14 ngày** tính từ hôm nay theo giờ Việt Nam; xa hơn trả `409 SLOT_OUT_OF_RANGE`. Áp dụng cho cả đặt lịch, đặt hộ, khám định kỳ và đổi lịch.

Response `201`:
```json
{
  "id": "uuid",
  "doctor_id": "uuid",
  "slot": {
    "id": "uuid",
    "start_time": "2026-10-12T09:00:00Z"
  },
  "status": "CONFIRMED",
  "created_at": "2026-10-11T08:00:00Z"
}
```

**Xử lý tranh chấp — phần quan trọng nhất của service này:**

Thứ tự xử lý:
1. Kiểm tra người dùng đã đăng nhập với vai trò `PATIENT` hoặc `DOCTOR` và đã hoàn tất hồ sơ
2. Kiểm tra khung giờ có tồn tại, chưa qua thời gian
3. Khoá giao dịch theo `slot_id`, đếm lịch `CONFIRMED` trong cùng giao dịch
4. Nếu đã đủ 3 lịch → trả `409 SLOT_FULL`; ngược lại thêm dòng `CONFIRMED`

Mỗi khung giờ nhận tối đa **3 lịch khám theo yêu cầu**. Khoá và phép đếm nằm trong cùng giao dịch; đếm ngoài giao dịch sẽ có cửa sổ hai request cùng thấy còn chỗ.

Booking lưu lịch và event vào cùng một giao dịch. Tiến trình nền đưa event từ `booking_outbox` vào Redis Streams, kể cả khi Notification chưa chạy. Nếu Redis tạm ngừng, lịch vẫn được ghi và event chờ gửi trong PostgreSQL.

### GET `/api/booking/appointments/my`

Danh sách lịch của người đang đăng nhập. Có phân trang. Lọc theo trạng thái nếu cần.

### GET `/api/booking/appointments/{appointment_id}`

Lỗi `404` nếu không tồn tại hoặc không thuộc về người đang đăng nhập — cả hai trả chung `404`, không phân biệt, tránh lộ việc lịch đó có tồn tại.

### PATCH `/api/booking/appointments/{appointment_id}/cancel`

```json
{ "reason": "Không thể đến" }
```

Chỉ người sở hữu lịch mới được hủy. Body và `reason` có thể bỏ trống. Chuyển trạng thái sang `CANCELLED`, ghi event trong cùng giao dịch. Lịch không tồn tại hoặc không thuộc người gọi đều trả `404`.

Lỗi `409` code `ALREADY_CANCELLED` nếu đã hủy rồi.
Lịch đã tiếp đón trả `409 ALREADY_CHECKED_IN`. Lịch có thông tin chi nhánh trả `branch` (`id`, `name`) và `checked_in_at`. Lịch cũ thiếu chi nhánh trả `branch: null`.

### GET `/api/booking/reception/appointments`

`RECEPTIONIST` chỉ thấy lịch thuộc chi nhánh được cấp; `ADMIN` dùng cùng màn hình nhưng xem được mọi chi nhánh.

`RECEPTIONIST` và `ADMIN`. Với lễ tân, chi nhánh lấy từ Auth theo tài khoản đang đăng nhập; ADMIN xem mọi chi nhánh. Trả lịch đã xác nhận trong ngày theo UTC+7, phân trang; lọc `status=EXPECTED` hoặc `status=CHECKED_IN`. Mỗi mục có mã lịch, mã chi nhánh, giờ hẹn, giờ tiếp đón, tên bác sĩ và tên bệnh nhân nếu có. Không trả email hoặc ghi chú khám. Lịch cũ chưa gắn chi nhánh không xuất hiện.

### PUT `/api/booking/reception/appointments/{appointment_id}/check-in`

`RECEPTIONIST` đúng chi nhánh hoặc `ADMIN`. Nhận lịch `CONFIRMED` vào ngày khám theo UTC+7. Trả `200` với mục lịch và `checked_in_at`; gửi lại trả cùng thời điểm, kể cả đã qua ngày. Sai chi nhánh trả `404`; lịch chưa đủ điều kiện trả `409 CHECK_IN_NOT_ELIGIBLE`. Check-in giữ trạng thái `CONFIRMED` và không giải phóng suất.

### GET `/api/booking/doctors/{doctor_id}/schedule`

Chỉ tài khoản `DOCTOR` được liên kết với hồ sơ đang hoạt động mới xem được lịch.
Vai trò khác nhận `403`. Hồ sơ không tồn tại, chưa liên kết hoặc thuộc bác sĩ khác đều trả `404 DOCTOR_NOT_FOUND`.
Khi tạo hồ sơ qua `POST /api/catalog/doctors`, quản trị viên đặt `user_id` bằng UUID tài khoản `DOCTOR` trong Auth.

`date_from` là ngày bắt đầu (`YYYY-MM-DD`, mặc định hôm nay theo giờ Việt Nam), `days` là số ngày (1–31, mặc định 7). API trả các lịch `CONFIRMED` theo giờ khám tăng dần, phân trang theo lịch hẹn (`page=1`, `limit=20`, tối đa 100), rồi nhóm các lịch trên trang theo ngày Việt Nam (UTC+7). `total` đếm lịch hẹn trong khoảng ngày, không đếm nhóm ngày. Một ngày có thể xuất hiện ở hai trang.

```json
{
  "items": [{"date": "2027-02-02", "appointments": [{
    "id": "uuid", "slot": {"id": "uuid", "start_time": "2027-02-02T02:00:00Z"},
    "status": "CONFIRMED", "patient_name": "Nguyễn Văn Nam", "note": null
  }]}],
  "total": 1, "page": 1, "limit": 20
}
```

`patient_name` có thể là `null` với lịch cũ chưa lưu tên. API không trả email bệnh nhân.

### PATCH `/api/booking/appointments/{appointment_id}/reschedule`

Chá»‰ tÃ i khoáº£n `PATIENT` sá»Ÿ há»¯u lá»‹ch má»›i Ä‘Æ°á»£c Ä‘á»•i lá»‹ch. Nháº­n `{ "doctor_id": "uuid", "slot_id": "uuid" }`; lá»‹ch pháº£i cÃ²n `CONFIRMED`, chÆ°a `check-in` vÃ  khung giá» má»›i pháº£i cÃ²n sá»©c chá»©a. HÃ ng rÃ o 14 ngÃ y vÃ  kiá»ƒm tra trÃ¹ng khung giá» Ä‘Æ°á»£c Ã¡p dá»¥ng nhÆ° khi Ä‘áº·t lá»‹ch. Tráº£ `409 ALREADY_CHECKED_IN` náº¿u lá»‹ch Ä‘Ã£ tiáº¿p Ä‘Ã³n, `409 SLOT_FULL` hoáº·c `409 SLOT_UNAVAILABLE` náº¿u khÃ´ng cÃ²n chá»—. Ghi event `appointment.rescheduled` sau khi cáº­p nháº­t thÃ nh cÃ´ng.

### GET `/api/booking/admin/appointments`, PATCH `/api/booking/admin/appointments/{appointment_id}/cancel`, PATCH `/api/booking/admin/appointments/{appointment_id}/reschedule`

`ADMIN` và `RECEPTIONIST` đều có thể đặt/hủy/điều chỉnh lịch hộ theo nghiệp vụ tiếp nhận; quyền quản trị dữ liệu khác vẫn chỉ dành cho `ADMIN`.

`ADMIN` và `RECEPTIONIST`. `GET` lọc theo `patient_id`, `status`, phân trang; mỗi mục dùng cấu trúc lịch hẹn công khai kèm `checked_in_at`. `PATCH .../cancel` nhận `{ "reason": "..." }` tùy chọn; lịch đã hủy trả `409 ALREADY_CANCELLED`, lịch đã tiếp đón trả `409 ALREADY_CHECKED_IN`. Hủy ghi event `appointment.cancelled` như luồng của chủ lịch.

`PATCH .../reschedule` nhận `{ "doctor_id": "uuid", "slot_id": "uuid" }`. Giữ nguyên bệnh nhân, đổi bác sĩ/khung giờ trong một giao dịch, kiểm tra sức chứa 3 lịch của khung giờ mới. Lịch đã hủy hoặc đã tiếp đón trả `409`; khung giờ mới đầy trả `409 SLOT_FULL`. Ghi event `appointment.rescheduled` để thông báo cho người bệnh.

### GET `/api/booking/slots/capacity`

API công khai. Nhận một hoặc nhiều `slot_id` (1–100). Trả cho mỗi khung giờ `{ "slot_id": "uuid", "confirmed_count": 2, "remaining": 1, "is_full": false }`. Sức chứa là 3 lịch `CONFIRMED` mỗi khung giờ; `remaining` không âm và `is_full` đúng khi đã đủ 3.

### GET, PUT `/api/booking/appointments/{appointment_id}/rating`

Chỉ chủ lịch với vai trò `PATIENT`. `GET` trả `{ "score": null }` khi chưa chấm; `PUT` nhận `{ "score": 5 }` với số nguyên từ 1 đến 5. Chỉ nhận lịch `CONFIRMED` có thời gian khám đã qua. Không đủ điều kiện trả `409 RATING_NOT_ELIGIBLE`; không sở hữu lịch trả `404`. Gửi lại cùng điểm trả `200`; đổi điểm đã gửi trả `409 RATING_ALREADY_SUBMITTED`.

### GET `/api/booking/doctors/{doctor_id}/ratings`

Trả thống kê công khai `{ "average": 4.5, "count": 2 }`. Khi chưa có lượt đánh giá đủ điều kiện, trả `{ "average": null, "count": 0 }`. Không trả danh tính hoặc mã lịch hẹn.

---

## Service 4 — Notification

Cổng 8004. Phụ trách: **người Đông**.

Service này **nhận event qua hàng đợi**, không nhận endpoint tạo dữ liệu. Các endpoint dưới chỉ phục vụ **kiểm tra kết quả gửi thông báo**.

### GET `/api/notification/logs`

Danh sách thông báo đã gửi, để kiểm chứng trong lúc demo và test.

Người dùng chỉ thấy thông báo của chính mình. ADMIN thấy thông báo của mọi người nhận.

Tham số: `page`, `limit`, `event_type`

```json
{
  "items": [
    {
      "event_id": "uuid",
      "event_type": "appointment.created",
      "recipient_role": "PATIENT",
      "recipient_id": "uuid",
      "channel": "log",
      "status": "SENT",
      "attempts": 1,
      "created_at": "2026-10-11T08:00:00Z",
      "sent_at": "2026-10-11T08:00:02Z"
    }
  ],
  "total": 342, "page": 1, "limit": 20
}
```

`status` nhận: `SENT`, `FAILED`.

### GET `/api/notification/queue-health` (chỉ ADMIN)

Trạng thái hàng đợi — dùng cho giám sát.

```json
{
  "events_in_queue": 0,
  "events_processed_last_hour": 342,
  "dead_letter_count": 2,
  "oldest_event_age_seconds": 0,
  "last_successful_run": "2026-10-11T08:00:02Z",
  "status": "healthy"
}
```

`status` nhận: `healthy`, `delayed` (hàng đợi tích tụ > 2 phút), `failing` (có event rơi vào dead letter).

### DELETE `/api/notification/logs/{event_id}` (chỉ ADMIN)

Trả về `204` và ẩn các thông báo của sự kiện khỏi danh sách. Khóa chống ghi trùng được giữ để Redis giao lại sự kiện cũng không tạo thông báo mới.

---

## Nội bộ — không có endpoint, xử lý qua hàng đợi

**Event nhận từ Redis:**

Tên stream lấy từ `BOOKING_EVENTS_STREAM` (mặc định `appointment_events`). Mỗi entry dùng trường `event` chứa JSON dưới đây. Relay giữ nguyên `event_id` nếu phải gửi lại.

```json
{
  "event_id": "uuid",
  "event_type": "appointment.created",
  "occurred_at": "2026-10-11T08:00:00Z",
  "request_id": "mã X-Request-ID của thao tác",
  "payload": {
    "appointment_id": "uuid",
    "patient_id": "uuid",
    "patient_name": "Nguyễn Văn Nam",
    "patient_email": "nam@example.com",
    "doctor_id": "uuid",
    "doctor_name": "BS. Trần Minh Nam",
    "department_name": "Nội",
    "slot_id": "uuid",
    "start_time": "2026-10-12T09:00:00Z",
    "status": "CONFIRMED",
    "price": 300000,
    "doctor_user_id": null
  }
}
```

| `event_type` | Khi nào phát ra | Gửi cho ai |
|---|---|---|
| `appointment.created` | Đặt lịch thành công | Bệnh nhân + bác sĩ |
| `appointment.cancelled` | Hủy lịch | Bệnh nhân + bác sĩ |
| `appointment.rescheduled` | Quản trị đổi lịch hộ | Bệnh nhân + bác sĩ |

**Payload mang sẵn tên và email** để Notification không phải gọi sang service khác lấy lại. Đây là tranh chấp giữa tính độc lập của service và độ trễ.
`patient_email` là email người đặt. `doctor_id` là ID danh mục; `doctor_user_id` là ID của tài khoản bác sĩ nếu đã liên kết, hoặc `null` với bác sĩ seed chưa có tài khoản. Event hủy có thêm `cancel_reason` (có thể `null`). Event đổi lịch mang `start_time`, `doctor_name` và `department_name` mới.

Booking gửi đối tượng trên dưới dạng JSON trong trường `event` của dòng Redis Stream. Khi hồ sơ bác sĩ có tài khoản Auth riêng, đặt UUID tài khoản trong `payload.doctor_user_id` để bác sĩ đăng nhập và xem được thông báo của mình. Trường `doctor_id` vẫn là UUID hồ sơ bác sĩ.

**Quy tắc bắt buộc khi xử lý event:**

| Quy tắc | Cách làm |
|---|---|
| Event đến trùng | Bảng `notifications` có khóa `event_id` + `recipient_id`. Ghi bằng `INSERT ... ON CONFLICT DO NOTHING` |
| Event hỏng không parse được | Ghi vào bảng `dead_letter_events`, không chặn hàng đợi |
| Gửi thông báo lỗi tạm | **Không** xoá event khỏi hàng đợi. Để lần sau lấy lại thử |
| Xử lý xong | Mới xoá event khỏi hàng đợi |

**Vì sao có 2 bản ghi cho 1 event:** một event `appointment.created` gửi cho cả bệnh nhân lẫn bác sĩ. Khóa `event_id` đơn thuần sẽ chặn nhầm bản ghi thứ hai. Khóa phải là cặp `(event_id, recipient_id)`.

**Tầng gửi thông báo:** không tích hợp nhà cung cấp SMS thật. Gửi bằng cách ghi log mức `INFO` và lưu vào bảng `notifications`. Kịch bản Locust kiểm tra bảng này.

---

## Định dạng token

Payload JWT chứa:

| Trường | Nội dung |
|---|---|
| `sub` | id người dùng (uuid) |
| `id` | bản sao của `sub` để tương thích |
| `role` | `PATIENT`, `DOCTOR`, `ADMIN` hoặc `RECEPTIONIST` |
| `email` | email đăng nhập |
| `profile_complete` | trạng thái hoàn tất hồ sơ; lễ tân và quản trị được miễn |
| `exp` | thời điểm hết hạn; khi lưu hồ sơ, token mới giữ thời hạn cũ |

Khóa ký đọc từ biến môi trường, không viết trong code.

---

## Thứ tự làm

Làm theo thứ tự này vì sau làm trước sẽ phải sửa:

1. **Auth** — vì mọi service khác đều cần xác thực
2. **Catalog** — vì Booking cần kiểm tra slot có tồn tại không
3. **Booking** — phần tranh chấp, khó nhất trong 3 API service
4. **Notification** — chỉ bắt đầu khi Booking đã đẩy event ổn định
5. Gộp qua gateway, kiểm tra toàn bộ chạy được

**Hạ tầng phải xong trước tuần 2:** docker-compose, Alembic cho cả 4 database, script tạo dữ liệu giả. Không có ba thứ này thì không service nào test được.

---

## Phạm vi phụ trách của người Panh

Ngoài Booking Service, người Panh giữ toàn bộ phần hạ tầng dưới đây. Những phần này ảnh hưởng đến cả 4 service nên phải thống nhất trước khi ai code:

| Hạng mục | Nội dung cần chốt |
|---|---|
| **docker-compose.yml** | 8 container: nginx, 4 service, postgres, redis, prometheus, grafana. Không khai báo `container_name` cho service cần scale |
| **Alembic** | 4 database riêng: `auth_db`, `catalog_db`, `booking_db`, `notification_db`. Mỗi service có thư mục migration riêng |
| **Script seed** | Khoa, bác sĩ, khung giờ, lịch hẹn giả. Có tham số `--reset` để nạp lại |
| **Biến môi trường** | Tên biến cho chuỗi kết nối database, khóa ký JWT, cổng chạy. Không viết cứng trong code |
| **Health check** | Mẫu `/health` để cả 4 service copy, khai báo `depends_on: service_healthy` |
| **Mã định danh request** | Header `X-Request-ID`, middleware ghi vào log, xuyên qua cả 4 service |
| **Cấu hình kết nối database** | `pool_size`, `max_overflow` — ghi rõ số đã chọn và số đã thử |

**Thứ tự ưu tiên trong tuần 1:** compose → Alembic → seed. Ba cái này chặn cả nhóm, làm xong người khác mới test được.

---

## Còn phải chốt

Các mục dưới đây chưa chốt, cần nhóm thống nhất:

| Câu hỏi | Vì sao cần chốt |
|---|---|
| Có cần API thanh toán không, hay bỏ? | Nếu có thì thêm nghiệp vụ, ảnh hưởng timeline |
| Bác sĩ có cần duyệt lịch không, hay đặt là xong? | Ảnh hưởng trạng thái `PENDING` / `CONFIRMED` |
| Token hết hạn 1 giờ có cần làm mới không? | Nếu có thì thêm endpoint refresh token |
| Giá khám có cố định không, hay đổi theo khung giờ? | Ảnh hưởng bảng Catalog |

Với timeline 3–4 tuần, khuyến nghị **bỏ thanh toán** và **đặt là xong** — bỏ bớt nghiệp vụ để kịp đúng hạn.
