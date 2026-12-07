# Máy giặt chung và bảng giá dịch vụ ở cổng khách thuê — thiết kế

Trạng thái: **đã duyệt** (người dùng "ok lên plan", 2026-12-07). Điểm đánh dấu *(quyết định của builder)* là lựa chọn của mình, cần người dùng xem lại. Hai câu hỏi cuối thiết kế được người dùng trả lời "ok" theo đề xuất: giá máy giặt sửa được trong Cài đặt chung, dịch vụ khách không dùng thì ẩn.

## Mục đích
- CMS: hợp đồng có ô tick "Sử dụng máy giặt chung". Tick thì khách trả thêm **100.000 VNĐ mỗi phòng mỗi tháng**.
- Cổng khách thuê: ở `/tenant/profile`, mục "Hợp đồng của bạn" hiện bảng giá các dịch vụ áp dụng cho hợp đồng đó, để khách biết mình đang trả những khoản nào.

## Mục tiêu / không mục tiêu
- Mục tiêu: cờ `uses_laundry` trên hợp đồng; dịch vụ cố định `laundry` trong bảng giá từng tòa; dòng hóa đơn chỉ có khi tick; bảng giá ở cổng khách; dòng máy giặt ở hợp đồng Word chỉ in khi tick.
- Không làm: khách tự tick hoặc bỏ tick (chỉ nhân viên đổi, như `occupants` và `electric_vehicles`); máy giặt tính theo lượt hay theo người; sửa hóa đơn đã lập; lịch sử giá theo hợp đồng.
- Anti-goal: dòng máy giặt xuất hiện trên hóa đơn hay hợp đồng của hợp đồng không tick; khách thấy bảng giá của tòa khác.

## Quyết định
- **Máy giặt là dịch vụ cố định trong bảng giá**, mã `laundry`, tên "Phí máy giặt chung", đơn vị `room` (theo phòng, mỗi tháng), giá mặc định 100.000. Sửa được trong Cài đặt chung của từng tòa như mọi dịch vụ. Backend tự thêm vào mọi tòa lúc khởi động qua `ensure_defaults` (đã có), không cần migration.
- **Cờ nằm trên hợp đồng**: `uses_laundry: bool`, mặc định `false`; hợp đồng cũ chưa có trường này đọc ra `false`. Chỉ nhân viên đổi.
- **Hóa đơn**: hóa đơn tính sau khi sửa mới có dòng máy giặt; hóa đơn đã lập không đổi. Hóa đơn cuối tính theo ngày ở như mọi phí cố định. Dịch vụ `laundry` đang tắt thì không có dòng dù hợp đồng đã tick.
- **Quy tắc "dịch vụ này có áp dụng cho hợp đồng không" nằm một chỗ**: dịch vụ xe điện chỉ áp dụng khi `electric_vehicles > 0`, máy giặt chỉ khi `uses_laundry`, mọi dịch vụ khác luôn áp dụng. Hóa đơn, bảng giá cổng khách và hợp đồng Word cùng dùng quy tắc này.
- **Bảng giá cổng khách** là giá hiện hành của bảng giá tòa chứa phòng, vì đó là giá hóa đơn sau này dùng; hợp đồng không lưu giá chụp lúc ký. Chỉ liệt kê dịch vụ đang bật và áp dụng cho hợp đồng; dịch vụ không dùng bị ẩn, không hiện chữ "không đăng ký".
- **Hợp đồng Word**: 5.1 đã tự thêm dòng cho dịch vụ cố định chưa có dòng riêng trong mẫu. Máy giặt đi theo đúng đường đó nhưng chỉ khi tick, và đơn vị phòng/tháng in là "VNĐ/phòng/tháng". Không sửa file mẫu.

## Phương án đã cân nhắc
1. **Dịch vụ `laundry` trong bảng giá + cờ trên hợp đồng (chọn)**: cùng khuôn với phí xe điện, giá sửa ở một chỗ, hóa đơn chụp giá như mọi dòng khác.
2. Số tiền cố định 100.000 viết trong code: nhanh nhưng đổi giá phải sửa code, lệch với nguyên tắc bảng giá là nguồn giá.
3. Lưu giá máy giặt trên từng hợp đồng: mỗi hợp đồng một giá, thêm chỗ phải nhớ cập nhật, không có nhu cầu nêu ra.

## Để builder quyết
- *(builder)* Tên route `GET /tenant/services`, dạng danh sách có phân trang theo kiểu của `/public/services`; thứ tự dòng: dịch vụ tính theo chỉ số trước, rồi theo tên.
- *(builder)* Cột của bảng ở cổng khách (tên, đơn giá, đơn vị), nhãn đơn vị lấy từ `serviceUnitLabel`.
- Vị trí ô tick trong form hợp đồng (cạnh "Dùng xe điện"), chữ hiển thị.
