# Hai tòa nhà và phí xe điện — thiết kế

Trạng thái: **chưa duyệt chính thức**. Người dùng xác nhận cách hiểu rồi yêu cầu "lên plan", nên
các điểm đánh dấu *(quyết định của builder)* là lựa chọn của mình, cần người dùng xem lại.

## Mục đích
Chủ trọ có hai tòa nhà, cần quản lý riêng biệt: phòng, hợp đồng, chỉ số, hóa đơn, doanh thu và bảng
giá của tòa nào thì chỉ hiện và tính trong tòa đó. Ngoài ra hợp đồng cần chọn có dùng xe điện hay
không; có thì tính thêm phí theo số xe (ví dụ 100.000 đ/xe/tháng).

## Mục tiêu / không mục tiêu
- Mục tiêu: khái niệm tòa nhà; mọi màn hình CMS lọc theo tòa đang chọn; giá và hóa đơn tính theo tòa
  của phòng; trang chủ công khai cho khách biết phòng thuộc tòa nào; phí xe điện trên hóa đơn.
- Không làm: phân quyền từng nhân viên chỉ thấy một tòa (mọi nhân viên thấy cả hai); chuyển phòng giữa
  các tòa; số xe điện liên kết với danh sách xe máy đã khai (`Vehicle`); khách thuê tự sửa số xe điện.
- Anti-goal: số liệu hai tòa bị cộng lẫn; hóa đơn tính bằng giá của tòa kia; hóa đơn đã phát hành bị đổi.

## Hiện trạng ảnh hưởng thiết kế
- `rooms.room_number` đang unique toàn hệ thống; `services.code` unique toàn hệ thống.
- Hóa đơn lấy giá từ `service_setting_service.active_map()` (một bảng giá chung) và tính phí cố định
  qua `_fixed_quantity(unit, occupants)`.
- Dashboard, lưới chỉ số, danh sách phòng/hợp đồng/hóa đơn đều đếm toàn bộ.

## Quyết định
- **Có collection `buildings`** (`name`, `address`, `created_at`). Admin tạo/sửa; nhân viên đọc.
- **Giá riêng từng tòa** *(builder, người dùng chưa chọn rõ)*: `services` có `building_id`, unique theo
  `(building_id, code)`. Hóa đơn lấy giá theo tòa của phòng.
- **Phòng thuộc đúng một tòa**, `room_number` unique theo `(building_id, room_number)`. Không đổi tòa
  của phòng đã từng có hợp đồng *(builder)*.
- **`building_id` được chép sang hợp đồng, kỳ chỉ số và hóa đơn lúc tạo** *(builder)* để lọc và cộng
  doanh thu theo tòa mà không phải nối bảng; nó là bản chụp, không đổi theo sau.
- **Migration**: lúc khởi động, nếu chưa có tòa nào thì tạo "Tòa 1" và gán mọi bản ghi cũ vào đó;
  thay hai unique index cũ bằng index kép. Chạy lại không đổi gì thêm.
- **CMS có ô chọn tòa** (ở khung điều hướng); lựa chọn lưu ở trình duyệt, mọi danh sách và dashboard
  gửi `building_id` và tải lại khi đổi tòa.
- **Xe điện**: `electric_vehicles: int` trên hợp đồng (≥ 0, 0 là không dùng), chỉ nhân viên sửa, giống
  `occupants`. Giao diện hiện ô tích "Dùng xe điện" và ô số lượng. Dịch vụ mặc định "Phí xe điện"
  100.000 đ, đơn vị mới `ev` (mỗi xe/tháng), loại cố định; số lượng trên dòng hóa đơn bằng số xe điện
  của hợp đồng, bằng 0 thì không có dòng.
- **Trang chủ**: phòng hiển thị tên tòa; bảng giá dịch vụ công khai nhóm theo tòa.

## Phương án đã cân nhắc (phạm vi tòa)
1. **`building_id` trên từng bản ghi, lọc bằng tham số (chọn)**: một database, ít đổi code, thêm tòa
   thứ ba không tốn công.
2. Hai database/deployment riêng: tách tuyệt đối nhưng nhân đôi vận hành, mất bức tranh chung.
3. Chỉ gắn tòa vào phòng và nối bảng khi cần: ít field nhưng doanh thu theo tòa phải nối nhiều bảng.

## Để builder quyết
Tên tham số truy vấn (`building_id`), bố cục ô chọn tòa trên mobile, thứ tự cột, chữ hiển thị.
