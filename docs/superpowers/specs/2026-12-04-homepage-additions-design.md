# Bổ sung trang chủ: bản đồ, lịch xem phòng, thang máy, giá dịch vụ — thiết kế

Trạng thái: **chưa duyệt chính thức**. Người dùng yêu cầu "tạo plan đi" nên bỏ qua vòng hỏi;
các điểm đánh dấu *(quyết định của builder)* là lựa chọn của mình, cần người dùng xem lại.

## Mục đích
Khách đang tìm phòng cần: (1) tìm được nhà trọ dễ dàng, (2) hẹn được lúc xem phòng, (3) biết nhà có
thang máy, (4) biết chi phí dịch vụ trước khi liên hệ.

## Mục tiêu / không mục tiêu
- Mục tiêu: bốn thay đổi trên trang chủ công khai, cộng cột lịch xem ở CMS để nhân viên thấy.
- Không làm: quản lý khung giờ trống, chống trùng lịch, xác nhận lịch tự động, gửi email nhắc.
- Anti-goal: trang chủ lộ dịch vụ đã tắt hoặc trường nội bộ; thêm màu nhấn mới; hardcode chuỗi.

## Quyết định
- **Lịch xem phòng là yêu cầu, không phải lịch chốt** *(quyết định của builder)*: tư vấn viên vẫn gọi lại
  xác nhận (đúng với câu "gọi lại trong ngày" hiện có). Hai trường mới đều tùy chọn.
- Lưu thành hai trường chuỗi trên lead: `visit_date` (`YYYY-MM-DD`) và `visit_time` (`HH:MM`).
  Mongo không lưu kiểu `date` thuần, và hai chuỗi tránh lệch múi giờ. Có giờ thì phải có ngày.
  Giờ nằm trong khung `08:00–20:00` (khớp "Giờ xem phòng" đang hiển thị ở khối liên hệ).
  Ngày không được ở quá khứ: kiểm ở frontend bằng `min`; backend chỉ kiểm định dạng *(builder)*.
- **Bản đồ**: nhúng iframe Google Maps dạng không cần API key (`maps?q=<địa chỉ>&output=embed`) kèm
  link "Mở Google Maps" (`maps/search/?api=1&query=<địa chỉ>`), đặt ở khối liên hệ. Địa chỉ lấy từ
  `STRINGS.home.contactAddress`, không thêm nguồn thứ hai *(builder)*.
- **Thang máy**: thêm chip nhỏ "Thang máy" vào nhóm tiện ích phụ, kèm icon mới `elevator`.
- **Giá dịch vụ công khai**: endpoint không cần đăng nhập `GET /api/v1/public/services`, chỉ trả dịch vụ
  `active`, chỉ gồm tên, đơn giá, đơn vị, loại (không `id`, `code`, `created_at`). Trang chủ có mục
  "Bảng giá dịch vụ" dạng bảng `table-cards`, đặt sau mục tiện ích.

## Phương án đã cân nhắc (lịch xem phòng)
1. **Yêu cầu có ngày giờ (chọn)**: rẻ, không đổi quy trình tư vấn.
2. Lịch hẹn chốt có khung giờ trống: cần model khung giờ, chống trùng, hủy/đổi. Để dành nếu sau này cần.

## Để builder quyết
Bố cục iframe/bản đồ trên mobile, vẽ icon thang máy cùng nét với bộ icon sẵn có, thứ tự cột bảng giá.
