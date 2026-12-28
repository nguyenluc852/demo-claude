# Thiết kế phân quyền manager theo tòa nhà

## Cập nhật quy tắc gán tòa

Khi lưu quyền, admin tích chọn các tòa phụ trách. Manager có quyền xem và thực hiện các nghiệp vụ trong từng tòa đã chọn. API chấp nhận danh sách tòa có quyền `edit` và từ chối ID trùng. Bỏ chọn tất cả sẽ thu hồi quyền theo tòa.

Quyền chỉ xem đã lưu theo thiết kế ban đầu tiếp tục có hiệu lực cho đến khi admin lưu lại danh sách. Giao diện thông báo rằng thao tác lưu sẽ cấp quyền vận hành cho các tòa đang được chọn. Quy tắc này thay thế lựa chọn mức quyền cho mỗi tòa trong thiết kế ban đầu.

## Quyền

| Vai trò | Phạm vi |
| --- | --- |
| `tenant` | Cổng khách thuê và dữ liệu thuộc hợp đồng của tài khoản. |
| `manager` | Các tòa do admin gán. Mỗi tòa có quyền `view` (chỉ xem) hoặc `edit` (xem và thao tác nghiệp vụ). Danh sách gán trống đồng nghĩa không có quyền truy cập CMS theo tòa. |
| `admin` | Tất cả tòa, cài đặt tòa nhà và quản lý tài khoản, bao gồm gán quyền cho manager. |

Ví dụ, A có `edit` ở Tòa 1. B có `view` ở Tòa 2. B xem được hồ sơ và tải tài liệu của Tòa 2, nhưng mọi thao tác ghi, gửi hóa đơn hoặc ghi nhận thanh toán ở đó bị từ chối. B không thấy dữ liệu Tòa 1 trong danh sách, bộ đếm hoặc truy cập theo ID.

Quyền `edit` bao gồm tạo, cập nhật và xóa trong tòa theo các quy tắc nghiệp vụ hiện có. Việc đổi tòa của phòng thuộc admin vì thao tác này đổi phạm vi truy cập của dữ liệu. Các trang quản lý tài khoản và cấu hình tòa thuộc admin.

## Dữ liệu và API

Lưu `building_access: [{building_id, access}]` trong document user. ID tòa là chuỗi ObjectId chuẩn hóa. Mỗi tòa xuất hiện một lần. Chỉ admin được thay danh sách qua API cập nhật user. API nhận danh sách đầy đủ, bỏ trường để giữ quyền hiện có hoặc truyền `[]` để thu hồi toàn bộ. Lưu role và danh sách quyền cùng lúc. Khi tài khoản rời role manager thì xóa quyền theo tòa. Document cũ thiếu trường này được đọc như danh sách trống. Backend đọc tài khoản từ DB mỗi request như hiện tại.

API danh sách và dashboard tính phạm vi từ user đã xác thực rồi mới lọc, đếm, phân trang và tổng hợp. Khi không có tham số tòa, manager lấy hợp tất cả tòa được gán. Chỉ định tòa ngoài phạm vi trả `403`. Khi truy cập bản ghi theo ID, bản ghi ngoài phạm vi trả `404`. Bản ghi trong phạm vi với quyền chỉ xem mà gọi thao tác ghi trả `403`. Phạm vi trống cho danh sách trống và chỉ số bằng 0.

Phòng, hợp đồng, thông báo trả phòng, điện nước, hóa đơn, cư dân, xe và bảng giá phải dùng tòa của bản ghi hoặc của bản ghi cha. Liên hệ có phòng đi theo tòa hiện tại của phòng. Liên hệ không có phòng hợp lệ chỉ hiển thị cho admin. Hợp đồng và hóa đơn cũ thiếu tòa chỉ mở cho manager khi xác định được tòa từ quan hệ đáng tin cậy sau khi đối soát dữ liệu. API công khai, API khách thuê và tác vụ tự động gửi hóa đơn tiếp tục dùng quyền riêng hiện có.

## Tài khoản khách thuê

Manager xem tài khoản khách thuê liên kết với hợp đồng ở các tòa được gán. Backend lọc trước khi phân trang và chỉ tính số tài khoản trong phạm vi được phép. Manager có quyền vận hành tại tòa được cập nhật trạng thái xác nhận email và xóa tài khoản khách thuê. Việc xóa tài khoản giữ lại hợp đồng. Quyền chỉ xem chỉ mở danh sách. Admin quản lý vai trò và quyền theo tòa.

## Tạo tài khoản manager

Chỉ admin được tạo manager từ màn Quản lý người dùng. Admin nhập tên đăng nhập, email và mật khẩu. `POST /users` kiểm tra quyền admin, gán role `manager` tại backend và trả về hồ sơ với `building_access: []`. Admin tiếp tục gán tòa trên dòng tài khoản vừa tạo. Nếu bước gán quyền thất bại, tài khoản vẫn chưa có quyền theo tòa và admin có thể thử lưu quyền lại.

Gỡ trang và form đăng ký tài khoản, liên kết từ màn đăng nhập và API `POST /auth/register`. Admin ban đầu được tạo qua seed hiện có. Tài khoản khách thuê vẫn được cấp qua hợp đồng. Form liên hệ giữ chỗ trên trang chủ tiếp tục hoạt động.

## Giao diện

| Số tòa của manager | Bộ chọn | Dữ liệu CMS |
| --- | --- | --- |
| 0 | Ẩn | Ẩn menu và nội dung theo tòa, kể cả khi mở URL trực tiếp. |
| 1 | Ẩn | Tự dùng tòa được gán. |
| 2 | Ẩn | Hiển thị dữ liệu của cả hai tòa, kèm tên tòa ở nơi cần phân biệt. |
| Từ 3 | Hiện | Chọn một tòa hoặc “Tất cả” các tòa được gán. |

Khi hiển thị nhiều tòa có quyền khác nhau, thao tác sửa trên mỗi dòng dựa vào tòa của dòng đó. Tạo mới chỉ cho chọn đích có `edit`. Manager không có tòa vẫn đăng nhập được, dùng được điều hướng về trang chủ và đăng xuất. Trong lúc tải quyền hoặc khi tải lỗi, CMS không hiển thị dữ liệu theo tòa đã lưu từ phiên trước.

## Tiêu chí nghiệm thu

- API và giao diện qua đủ các trường hợp manager có 0, 1, 2 hoặc từ 3 tòa, có cùng hoặc khác mức quyền.
- Không lộ dữ liệu ngoài phạm vi qua bộ đếm, phân trang, tải file, hoặc các thao tác theo ID và bản ghi cha.
- Thu hồi quyền có hiệu lực ở request tiếp theo với token cũ. Danh sách tòa đã thu hồi và dữ liệu đã lưu trong UI được làm mới ở lần đồng bộ tiếp theo.
- Admin và khách thuê qua các test nghiệp vụ hiện có. Chỉ admin tạo được manager. Việc tạo manager giữ nguyên phiên admin. Đường dẫn đăng ký cũ không hiển thị form và API cũ không tạo được tài khoản.
