# Hóa đơn cuối kỳ và thông báo trả phòng — thiết kế

Trạng thái: **đã duyệt** (người dùng "ok duyệt lên plan đi", 2026-12-05). Các điểm đánh dấu
*(quyết định của builder)* là lựa chọn của mình trong phần để builder quyết.

## Mục đích
Khách trả phòng giữa tháng thì chủ trọ cần lập được hóa đơn cuối tính đúng số ngày ở. Khách báo trước
(thường một tháng) qua cổng khách, và chủ trọ có một trang tập trung các thông báo đó để chuẩn bị.

## Mục tiêu / không mục tiêu
- Mục tiêu: nút "Lập hóa đơn cuối" ở CMS; thông báo trả phòng do khách gửi; trang CMS liệt kê thông báo.
- Không làm: hoàn cọc; hóa đơn đầu kỳ khi khách vào giữa tháng; email báo cho chủ trọ; tự động chấm dứt
  hợp đồng hay đổi trạng thái phòng khi có thông báo hoặc khi lập hóa đơn cuối; ép buộc báo trước 30 ngày.
- Anti-goal: hóa đơn thứ hai trong cùng một kỳ; ghi đè hóa đơn đã gửi hoặc đã trả.

## Quyết định (người dùng duyệt)
- **Hóa đơn cuối** là hóa đơn của chính kỳ chứa ngày trả phòng, thay hóa đơn cuối tháng bình thường
  (khóa duy nhất `(room_id, period)` đã có).
- **Mọi khoản tính theo ngày ở** = `ngày trả / số ngày của tháng`: tiền phòng và các phí cố định (internet,
  an ninh, vệ sinh, xe điện, phí theo người). Điện và nước theo chỉ số thực tại ngày trả. Giá lấy theo tòa.
- Ngày trả là ngày ở trọn vẹn cuối cùng (trả ngày 15 của tháng 30 ngày → 15/30).
- Nút chỉ lập hóa đơn; chấm dứt hợp đồng là bước riêng như hiện nay, làm sau khi lập hóa đơn cuối
  (chỉ số chỉ ghi được khi hợp đồng còn hiệu lực).
- Kỳ đó đã có hóa đơn đã gửi hoặc đã trả thì từ chối (409), không ghi đè hóa đơn đã phát hành.
- **Thông báo trả phòng**: mỗi hợp đồng tối đa một thông báo đang hiệu lực; khách gửi, sửa, rút lại;
  gồm ngày dự kiến trả và lý do (tùy chọn). Hợp đồng đã chấm dứt thì khách không báo được. CMS có trang
  liệt kê (tên khách, phòng, tòa, ngày báo, ngày dự kiến trả, trạng thái mới/đã xem); nhân viên đánh dấu
  đã xem. Báo ngắn hơn 30 ngày thì hiện cảnh báo cho nhân viên, không chặn.

## Phương án đã cân nhắc (hóa đơn cuối)
1. **Nút riêng lập hóa đơn cuối, chấm dứt hợp đồng tách rời (chọn)**: khớp yêu cầu "button tạo hóa đơn",
   không đụng luồng chấm dứt đang được test khóa.
2. Gộp lập hóa đơn và chấm dứt trong một thao tác: ít bước hơn nhưng đổi luồng chấm dứt và khó hoàn tác.

## Để builder quyết
- *(builder)* Hóa đơn cuối được ghi ở trạng thái nháp như mọi hóa đơn; nhân viên bấm gửi như thường lệ.
- *(builder)* Hợp đồng bắt đầu và kết thúc trong cùng một tháng: ngày ở tính từ ngày bắt đầu hợp đồng.
- *(builder)* Lưu lại chỉ số của kỳ đang là hóa đơn cuối (chưa chấm dứt) giữ nguyên tỷ lệ ngày ở, không
  tính lại thành cả tháng.
- *(builder)* Ngày dự kiến trả phòng không được ở quá khứ; không bị chặn bởi ngày hết hạn hợp đồng.
- Bố cục trang thông báo và hộp thoại, thứ tự cột, chữ hiển thị.
