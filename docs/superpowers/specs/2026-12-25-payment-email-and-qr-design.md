# Email xác nhận thanh toán và mã QR trong email hóa đơn — thiết kế

Trạng thái: **đã duyệt** (người dùng "lên plan trên", 2026-12-25). Điểm đánh dấu *(quyết định của builder)* là lựa chọn của mình, cần người dùng xem lại.

## Mục đích
- Khi nhân viên ghi nhận thanh toán một hóa đơn thành công, khách thuê nhận email xác nhận để biết khoản đã thu.
- Email hóa đơn, ở khối "Thông tin chuyển khoản", có thêm mã QR VietQR để khách quét bằng app ngân hàng.

## Hiện trạng
- Chỉ có hai email: link xác thực và hóa đơn (`invoice_service.send`). Ghi nhận thanh toán không gửi gì.
- UI chỉ gọi `PATCH /invoices/{id}/payment` (`record_payment`). `PATCH /invoices/{id}` (`set_status`) không có đường gọi nào từ UI.
- `settings.public_base_url` đã có, frontend phục vụ `frontend/public/` cùng origin.

## Mục tiêu / không mục tiêu
- Mục tiêu: mail xác nhận khi `record_payment` làm trạng thái thành `paid` hoặc `partially_paid`; QR trong mail hóa đơn.
- Không làm: gắn mail vào `set_status`; QR động có sẵn số tiền và nội dung; mail khi hoàn/giảm số tiền đã thu; sửa số tài khoản ngân hàng (xem "Để người dùng xác nhận").
- Anti-goal: mail lỗi làm hỏng hoặc hoàn tác việc ghi thanh toán; bấm lặp cùng một số tiền gửi mail trùng; mail gửi khi khách chưa có email làm API trả lỗi.

## Quyết định
- **Gửi sau khi ghi DB xong.** `record_payment` ghi trước, rồi gửi; `EmailDeliveryError` bị nuốt và ghi log cảnh báo (cùng khuôn `contract_service`, rule `domain-invariants`: không có transaction để hoàn tác).
- **Chỉ gửi khi số tiền đã thu thay đổi** so với trước và trạng thái mới là `paid` hoặc `partially_paid`. Số tiền về 0, hoặc đặt lại đúng giá trị cũ thì không gửi.
- **Khách không có email**: bỏ qua, ghi log, không lỗi (khác `send()`, vốn trả 400).
- **Nội dung mail**: đã nhận đủ (`paid`) hoặc đã nhận một phần kèm số đã thu và số còn thiếu (lấy từ `settlement_for`). Dùng lại `_shell`, `_money` trong `services/email.py`; hàm mới `render_payment_email(invoice, settlement)`. Chuỗi hiển thị vào `EmailTemplate` (`messages.py`).
- **QR là ảnh tĩnh** `frontend/public/payment-qr.png` (nén từ ảnh người dùng gửi, khoảng 400px), chèn bằng `<img src="{PUBLIC_BASE_URL}/payment-qr.png">`. Mail client chặn ảnh base64 trong HTML nên phải là URL công khai. Thêm `alt`, câu hướng dẫn quét mã; các dòng ngân hàng giữ nguyên. Chạy local ảnh sẽ hỏng vì `localhost`, production ổn.

## Phương án đã cân nhắc
1. **Gửi trong `record_payment`, QR tĩnh qua URL công khai (chọn)**: ít chạm code nhất, không thêm biến môi trường hay dịch vụ ngoài.
2. QR động qua `img.vietqr.io` (có sẵn số tiền, nội dung): tiện cho khách hơn nhưng thêm phụ thuộc dịch vụ ngoài và cần mã ngân hàng, số tài khoản thật chuẩn.
3. Đính QR dạng attachment/CID: Brevo không hỗ trợ ổn định ảnh nhúng, loại.

## Để builder quyết
- *(builder)* Tên hàm, nhãn chữ trong mail, bố cục khối QR (ảnh canh giữa, rộng khoảng 200px).
- *(builder)* Cách so "số tiền thay đổi": so `paid_amount` cũ và mới sau `to_vnd`.

## Để người dùng xác nhận
- Số tài khoản trong `INVOICE_BANK_LINES` hiện là số mẫu (`0123456789`, Vietcombank). Mã QR chứa tài khoản thật, nên hai thông tin phải khớp. Chưa sửa; chờ người dùng cho ngân hàng, STK, tên chủ tài khoản thật.
- Ảnh QR gốc nằm ở `/private/tmp/claude-501/-Users-vnextjapan-working-demo-claude/7dd659c9-f3f8-40a6-acfa-3e034fcfda23/images/3.png` (tạm, có thể bị xóa).
