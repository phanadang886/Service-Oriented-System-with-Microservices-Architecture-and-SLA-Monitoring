# Báo cáo tải nhánh Dong — 16/12/2026

## Phạm vi và giả định

Đây là phép đo trên stack thử riêng `medbooking-load`, không dùng dữ liệu của
stack demo. Số liệu Chợ Rẫy ngày 07/09/2026 (10.000 lượt, trong đó 8.819
ngoại trú) không công bố lượt đặt online hay phân bố theo giờ. Kịch bản cao
điểm vì vậy là giả lập: 40% ngoại trú đặt online, 25% trong số đó dồn vào 15
phút, tương đương khoảng 882 lượt; làm tròn thành **900 lượt đặt/15 phút**
(xấp xỉ 1 lượt/giây). Đây không phải số liệu tải online thực tế của Chợ Rẫy.

SLO đối chiếu: p95 Booking qua Gateway < 200 ms, HTTP 5xx < 1%, và p95 thời
gian xử lý thông báo ≤ 30 giây. HTTP 409 do hết chỗ được báo riêng, không tính
vào 5xx.

## Môi trường tái lập

- Máy Windows laptop, Docker Desktop Linux VM; Locust chạy trong
  `medbooking-load-auth-service-1`, tức cùng máy/Docker Desktop với các service,
  không phải một load-generator độc lập.
- Compose project: `medbooking-load`; Gateway `28081`, Prometheus `29091`,
  Grafana `23002`, PostgreSQL `25433`, Redis `26380`.
- Một replica cho Auth, Catalog, Booking và Notification; Booking pool 5 + 5
  overflow; các giới hạn Gateway load dùng `nginx.load.conf` (2.000 req/s,
  burst 2.000), không dùng giới hạn demo 50 req/s.
- Seed: 8 khoa, 60 bác sĩ, 6 bác sĩ khám định kỳ, 7.200 slot tổng cộng; riêng
  khám định kỳ là 6 × 12 khung/ngày × 10 ngày = 720 slot. Có 12 tài khoản mẫu,
  20 lịch mẫu (16 CONFIRMED). Pool tải có 50 tài khoản, ngày 17–18/12/2026,
  nằm trong cửa sổ 14 ngày.
- Service image ban đầu từ Dong `5b1b60c`; harness và bộ kiểm tra được cập nhật
  trong commit của báo cáo này. Các CSV trong `load/*_stats.csv` và
  `load/*_failures.csv` là bằng chứng thô.

## Kết quả Locust qua Gateway

P95 dưới đây là p95 từng API do Locust đo, không phải p95 của toàn bộ request
bao gồm đăng nhập setup.

| Bài | Nhịp thực tế | Kết quả chính | p95 API đặt | p95 hủy | Lỗi |
|---|---:|---|---:|---:|---:|
| Đọc, 10 user, 4 phút | 16,27 req/s tổng | 3.896 request, 0 lỗi | — | — | 0 |
| Đặt–hủy thường 1 req/s | 1,00/s | 300 đặt + 300 hủy | 65 ms | 33 ms | 0 |
| Đặt–hủy thường 3 req/s | 3,00/s | 897 đặt + 897 hủy | 100 ms | 47 ms | 0 |
| Đặt–hủy thường 6 req/s | 5,98/s | 1.788 đặt + 1.788 hủy | 140 ms | 76 ms | 0 |
| Đặt–hủy định kỳ 1 req/s | 1,00/s | 300 đặt + 300 hủy | 84 ms | 32 ms | 0 |
| Đặt–hủy định kỳ 3 req/s | 3,01/s | 900 đặt, 896 hủy | 140 ms | 40 ms | 1 đặt 503 |
| Đặt–hủy định kỳ 6 req/s | 5,99/s | 1.794 đặt + 1.794 hủy | 160 ms | 48 ms | 0 |
| Cao điểm Chợ Rẫy giả lập | 1,02/s | **900 đặt/15 phút** | **440 ms** | — | 3 đặt 503 |

Bài đọc có 3.896 request: doctors 1.858 (p95 10 ms), doctor slots 996 (19
ms), my appointments 682 (15 ms), auth/me 350 (15 ms); 10 login setup có p95
4,2 s và được tách khỏi baseline nghiệp vụ.

Diễn giải SLO: cả luồng thường và định kỳ vẫn dưới 200 ms ở 1/3/6 req/s
trên máy này. Một phép thử phụ ở khoảng 22,8 req/s (không phải bài 6 req/s)
đã đưa p95 định kỳ lên 400 ms và sinh 503; nó được giữ như bằng chứng stress
ngoài SLO, không dùng thay cho bài 6 req/s. Bài 900 lượt cũng vượt p95 và
5xx: 3/900 = 0,33% theo Locust là 503 (dưới 1% về tỷ lệ, nhưng p95 đã fail).
Không coi 409 hết chỗ là lỗi Locust.

## Prometheus theo service

Prometheus được truy vấn trên histogram của từng service (đơn vị giây), khác
với p95 Locust qua Gateway. Ở mốc cuối mỗi bài, p95 Booking/Catalog/Auth lần
lượt xấp xỉ:

| Cửa sổ | Booking | Catalog | Auth | Freshness thông báo |
|---|---:|---:|---:|---:|
| Đọc | 47,6 ms | 47,6 ms | 49,0 ms | không có event |
| Thường 1 req/s | 66,2 ms | 47,5 ms | 47,5 ms | 0,87 s |
| Thường 3 req/s | 95,2 ms | 47,7 ms | 47,5 ms | 0,89 s |
| Thường 6 req/s | 128,7 ms | 47,8 ms | 47,8 ms | 0,89 s |
| Định kỳ 6 req/s | 149 ms | 48,2 ms | 47,5 ms | 0,87 s |
| Peak 900/15 phút | khoảng **391 ms** (có phút cuối 472 ms) | 98,8 ms | 47,5 ms | khoảng 0,91 s trong toàn cửa sổ; phút cuối không có mẫu |

Điểm nghẽn là Booking ở bài peak; Catalog/Auth vẫn thấp. Ở bài định kỳ 6
req/s đã hiệu chỉnh, Booking và notification freshness vẫn đạt SLO. Phép thử
stress phụ khoảng 22,8 req/s từng làm freshness lên 57 giây và Booking p95
446 ms; đó là dấu hiệu cần tăng replica/worker hoặc tách hàng đợi khi tải vượt
6 req/s. Với peak, histogram toàn cửa sổ có mẫu freshness khoảng 0,91 giây
nhưng phút cuối không có mẫu, nên không khẳng định freshness ổn định sau khi
tải dồn.

## Tranh suất

Hai kiểm tra được chạy để tách đúng hai semantics của sản phẩm:

1. `scripts/check_slot_contention.py`: 50 tài khoản cùng một slot thường,
   kết quả **3 HTTP 201, 47 HTTP 409 `SLOT_FULL`, 3 dòng CONFIRMED**, pass.
   Đây là công suất hiện được mã hóa là 3 bệnh nhân/slot; không phải kỳ vọng
   6 bác sĩ.
2. `scripts/check_periodic_contention.py`: 50 tài khoản cùng một
   `start_time` định kỳ, 6 bác sĩ đủ điều kiện; kết quả **6 HTTP 201, 44 HTTP
   409 `PERIODIC_SLOT_UNAVAILABLE`, 6 dòng CONFIRMED**, pass. Đây là bài khớp
   với sơ đồ “6 xác nhận, 44 hết chỗ”.

Các lần chạy ban đầu còn cho thấy nếu dùng Gateway demo (giới hạn 50 req/s,
burst 20) thì 503 xuất hiện trước Booking. Vì vậy stack load đã được áp dụng
`nginx.load.conf`; nếu tái lập phải kiểm tra `nginx -T` có `rate=2000r/s` và
`burst=2000`.

## Kết luận bảo vệ

- **Còn đạt:** đọc; đặt–hủy thường 1/3/6 req/s theo p95 Booking và 5xx trên
  máy đo; tranh suất trả đúng 201/409 và không tạo quá công suất.
- **Bắt đầu vượt:** bài peak 900 (Gateway/Booking p95 khoảng 440/391 ms, có
  3×503). Bài stress phụ 22,8 req/s cũng vượt rõ rệt; bài mục tiêu 6 req/s
  vẫn đạt.
- **Nghẽn:** Booking là service nghẽn trước ở peak; Notification chỉ bắt đầu
  tích backlog trong stress phụ trên 6 req/s. Auth/Catalog không phải nút cổ
  chai trong các cửa sổ này.
- Đây là benchmark một laptop, một replica/service và dữ liệu giả lập; không
  được diễn giải thành năng lực production hay tải online thực tế của Chợ Rẫy.
