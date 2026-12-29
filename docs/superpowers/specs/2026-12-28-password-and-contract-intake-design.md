# Đổi mật khẩu và nhận thông tin hợp đồng từ khách thuê

## Đổi mật khẩu

Admin, Manager và khách thuê đã đăng nhập có thể tự đổi mật khẩu bằng mật khẩu hiện tại, mật khẩu mới và ô xác nhận. Menu tài khoản trong CMS và trang Hồ sơ của khách thuê mở cùng một form. Mật khẩu mới dùng quy tắc chung của hệ thống và phải vừa giới hạn byte của bcrypt.

Backend xác thực mật khẩu hiện tại, cập nhật hash và tăng phiên bản xác thực trong cùng một lệnh ghi có điều kiện. Phiên bản cũ mất hiệu lực sau khi đổi, kể cả trên thiết bị khác. Giao diện đưa người dùng về trang đăng nhập sau khi thành công. Tài khoản và token trước bản phát hành dùng phiên bản 0. Công cụ đổi mật khẩu Admin hiện có cũng tăng phiên bản khi cập nhật hash.

## Khách điền thông tin hợp đồng

1. Trong màn Hợp đồng, Admin chọn phòng và địa chỉ email nhận link. CMS gửi email và hiển thị thao tác sao chép link. Phòng vẫn có thể được quản lý theo luồng hiện tại trong lúc chờ hồ sơ.
2. Khách mở link mà không cần tài khoản. Khách nhập họ tên, CCCD, ngày và nơi cấp nếu có, ngày sinh, địa chỉ, nghề nghiệp và số điện thoại. Email dùng làm địa chỉ nhận link và tài khoản sau duyệt. Nếu nhập nhầm email lúc tạo link, Admin hủy thư mời và tạo lại cho địa chỉ đúng.
3. Khách gửi thông tin. CMS đưa hồ sơ vào **Chờ duyệt** và khóa lần nộp đó. Hồ sơ chưa tạo hợp đồng, tài khoản hay thay đổi trạng thái phòng.
4. Nếu dữ liệu sai hoặc nhầm, Admin chọn **Yêu cầu nhập lại**, ghi nội dung cần sửa rồi gửi link mới. Khách gửi lại qua form. Admin thấy bản nộp mới và có thể lặp lại quy trình. Hệ thống giữ bản gần nhất và lý do yêu cầu sửa để đối chiếu. Link mới mở form trống và hiện lời nhắn, tránh hiển thị hồ sơ cũ trong một link có thể được chuyển tiếp.
5. Admin kiểm tra bản nộp mới nhất, bổ sung điều khoản như ngày thuê, tiền cọc, kỳ thanh toán và các thiết lập hợp đồng hiện có. Khi Admin xác nhận, hệ thống tạo hợp đồng và cấp tài khoản qua luồng hợp đồng hiện tại. Khách nhận email xác nhận tài khoản sau duyệt.

## Quyền, trạng thái và dữ liệu

Admin quản lý hồ sơ ở tất cả tòa. Manager quản lý hồ sơ tại các tòa được cấp quyền vận hành, gồm gửi link, yêu cầu nhập lại, duyệt và hủy. Backend giới hạn cả danh sách, chi tiết và thao tác theo tòa. Quyền chỉ xem chưa cấp quyền truy cập hồ sơ gửi qua link. Luồng nhập tay vẫn áp dụng quyền hiện tại.

Trạng thái hồ sơ là `invited → submitted → needs_revision → submitted → approving → approved`. Admin có thể hủy ở `invited`, `submitted` và `needs_revision`. Mỗi thay đổi kiểm tra trạng thái và phiên bản hồ sơ trong DB. Chỉ lần nộp mới nhất đang chờ duyệt được duyệt.

Mỗi link có hiệu lực 7 ngày, tính riêng từ lúc phát hành. Link có mã ngẫu nhiên, DB chỉ lưu giá trị băm, và mã được dùng một lần để nộp thành công. Yêu cầu sửa hoặc cấp lại link sẽ vô hiệu mã cũ. Form công khai chỉ nhận trường khách được phép điền và không trả thông tin hợp đồng khác. Email và link chỉ xuất hiện ở nơi cần gửi cho khách.

Thư mời lưu tòa và phòng, email, trạng thái, hạn dùng, lần nộp gần nhất và dữ liệu duyệt tối thiểu. Khi duyệt, backend kiểm tra lại phòng còn phù hợp, điều khoản hợp lệ và hồ sơ vẫn là bản đang chờ duyệt. Mỗi lượt duyệt có một ID hợp đồng cố định để retry và đối soát. Nếu phòng đã có hợp đồng hoặc đã đổi tòa thì trả hồ sơ về chờ duyệt cùng lỗi rõ ràng, không tạo tài khoản từ lượt duyệt thất bại. Email lỗi được báo để Admin thử gửi lại hoặc sao chép link. Việc gửi lại thông báo sau duyệt dùng luồng gửi lại xác nhận hiện có.

## Nghiệm thu

- Cả ba vai trò đổi được mật khẩu của mình. Mật khẩu hiện tại sai hoặc xác nhận sai không làm đổi dữ liệu. Token cũ mất hiệu lực.
- Link hết hạn, đã dùng hoặc đã bị thay thế không thể gửi thông tin. Hai lượt nộp đồng thời chỉ có một lượt thành công.
- Hồ sơ sai có thể nhập lại nhiều lần. Admin chỉ duyệt được bản nộp mới nhất. Trước duyệt, số hợp đồng và số tài khoản không đổi.
- Hai lượt duyệt đồng thời hoặc retry sau lỗi không tạo trùng hợp đồng hay tài khoản. Phòng đã có người thuê được xử lý theo kiểm tra nghiệp vụ hiện có.
- Manager thao tác được trong tòa có quyền vận hành. Manager ngoài phạm vi và khách thuê không gọi được API quản trị thư mời. Luồng tạo hợp đồng thủ công vẫn hoạt động.
