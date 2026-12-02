# Người ở cùng và xe máy theo hợp đồng — thiết kế

Trạng thái: **đã duyệt** (2026-12-02). Màn hình tìm kiếm toàn nhà: **chưa làm** (mặc định đã đề xuất).

## Mục đích
Một phòng có thể có nhiều người và nhiều xe máy, nhưng hệ thống chỉ biết người đứng tên hợp
đồng. Cần quản lý danh sách **người ở cùng** và **xe máy** của từng phòng, gắn theo hợp đồng
của người đứng tên. Dữ liệu dùng để ghi nhận và phục vụ khai báo tạm trú; chưa dùng để tính tiền.

## Hiện trạng (đã đọc code)
- `ContractBase.occupants: int >= 1` là một con số, mặc định 1, tính cả người đứng tên.
- `services/invoice.py` nhân `occupants` vào các khoản phí `PER_PERSON` khi xuất hóa đơn.
- `contract_service.update()` không kiểm tra gì khi đổi `occupants`.
- Cổng khách thuê (`api/v1/tenant.py`) hiện chỉ đọc. Khách thuê xác định hợp đồng của mình
  qua `user.contract_id` (hàm `_contract_id`).
- Không có khái niệm xe hay người ở cùng ở code, API lẫn SRS.

## Mục tiêu
- Nhân viên (admin, manager) xem/thêm/sửa/xóa người ở cùng và xe của mọi hợp đồng, trong CMS.
- Khách thuê xem/thêm/sửa/xóa người ở cùng và xe của **hợp đồng của chính mình**, trong cổng khách thuê.
- Số người ở cùng bị chặn bởi `occupants`.

## Không mục tiêu
- Không đổi cách tính hóa đơn: tiền vẫn theo con số `occupants`, không theo độ dài danh sách.
- Không có phí gửi xe, không có đơn vị tính "theo xe".
- Người ở cùng không có tài khoản đăng nhập.
- Không có quy trình duyệt: khách nhập xong có hiệu lực ngay.
- Không làm thủ tục tạm trú online trong hệ thống.

## Anti-goal
- Khách thuê đổi được `occupants` (con số quyết định tiền) hoặc đụng vào dữ liệu của hợp đồng khác.
- Danh sách vượt hạn mức `occupants − 1` dù hai người cùng thêm một lúc.

## Quy tắc nghiệp vụ (cần thêm vào `domain-invariants`)
1. **Hạn mức:** số người ở cùng ≤ `occupants − 1` (người đứng tên chiếm 1 chỗ).
2. **Hạ `occupants`:** đổi `occupants` xuống thấp hơn `số người ở cùng + 1` bị từ chối kèm thông báo.
3. **Chỉ nhân viên đổi `occupants`.** Khách thuê không có đường nào đổi nó.
4. **Hợp đồng nào cho phép sửa:** khách thuê chỉ sửa được khi trạng thái suy ra (`derive_status`)
   thuộc nhóm đang hiệu lực (`active`, `expiring`, `overdue`); hợp đồng đã chấm dứt thì khách
   chỉ xem. Nhân viên luôn sửa được.
5. **Xóa hợp đồng** xóa luôn người ở cùng và xe của nó. **Chấm dứt hợp đồng** giữ nguyên để tra cứu.
6. **Biển số xe là duy nhất toàn nhà** (chuẩn hóa chữ hoa, bỏ khoảng trắng/dấu gạch). Trùng biển
   số của hợp đồng khác trả 409; nhân viên xóa xe cũ để giải phóng biển số.
7. **Xe có chủ xe** là một trong những người của phòng (người đứng tên hoặc một người ở cùng);
   xóa người ở cùng đang là chủ xe bị từ chối kèm thông báo (hoặc phải đổi chủ xe trước).

## Dữ liệu
Hai collection riêng, mỗi bản ghi có `contract_id` (theo hướng B đã chọn):
- `residents`: họ tên, CCCD, số điện thoại (tùy chọn), `created_at`.
- `vehicles`: biển số (đã chuẩn hóa), `owner` (tham chiếu người đứng tên hoặc một resident),
  loại xe (tùy chọn, mặc định xe máy), `created_at`.
Index: `contract_id` trên cả hai; biển số duy nhất trên `vehicles`.

## API (dưới `/api/v1`, envelope chuẩn, danh sách có phân trang)
- Nhân viên (`StaffDep`): CRUD `/contracts/{contract_id}/residents` và `/contracts/{contract_id}/vehicles`.
- Khách thuê (`TenantDep`): CRUD `/tenant/residents` và `/tenant/vehicles`; hợp đồng lấy từ
  `user.contract_id`, khách không truyền id hợp đồng nào. Dùng chung service với nhân viên.
- Kiểm tra hạn mức phải an toàn khi hai yêu cầu đồng thời (không chỉ đếm rồi chèn).
- Mọi thông báo lỗi ở `messages.py`, route/field/collection ở `constants.py`, đồng bộ với `api.ts`.

## Giao diện
- CMS: trong màn chi tiết/sửa hợp đồng, thêm hai khối "Người ở cùng" và "Xe máy", hiện "còn N chỗ".
- Cổng khách thuê: thêm khối tương tự ở `/tenant/profile`; nút thêm tắt khi hết chỗ hoặc hợp đồng
  đã chấm dứt. Mọi nút gửi request dùng `<Button loading>` theo `async-ui-state`; bảng theo
  quy ước `table-cards` + `data-label`.
- Cập nhật `CLAUDE.md`: cổng khách thuê không còn "chỉ đọc" hoàn toàn.

## Phương án đã cân nhắc
- **A. Mảng nhúng trong hợp đồng** — ít code, nhưng khó tra biển số toàn nhà. Bị loại.
- **B. Hai collection riêng (chọn)** — tra biển số/người toàn nhà, ràng buộc duy nhất bằng index;
  đổi lại cần kiểm tra hạn mức an toàn và code nhiều hơn.
- **C. Chỉ nhân viên nhập** — rẻ nhất nhưng trái yêu cầu khách tự nhập.

## Quyết định của người viết thiết kế (đánh dấu để duyệt)
Đây là các lựa chọn đã chốt khi soát thiết kế; không phải điều người dùng nói.
- **Chủ xe:** `vehicles.owner_resident_id` là id một resident, hoặc `null` nghĩa là chính người đứng
  tên hợp đồng. Nhờ đó sửa thông tin người đứng tên không làm gãy tham chiếu.
- **Hạn mức an toàn khi đồng thời:** repo không dùng transaction, nên hợp đồng giữ thêm bộ đếm
  `resident_count`. Thêm người = tăng bộ đếm bằng một lệnh cập nhật có điều kiện
  `resident_count < occupants − 1` rồi mới chèn resident (chèn lỗi thì hoàn bộ đếm); xóa thì giảm.
  Hợp đồng cũ chưa có field này được coi là 0, không cần backfill.
- **Chốt chặn rule 2** đặt trong `contract_service.update()`, áp cho mọi đường có đổi `occupants`.
- **Biển số:** chuẩn hóa chữ hoa, bỏ khoảng trắng, dấu chấm và gạch; chấp nhận mọi chuỗi chữ-số
  4–15 ký tự (không ép định dạng biển Việt Nam, vì có biển cũ và biển nước ngoài). Trùng trả 409.
- **Biển số trùng với hợp đồng đã chấm dứt:** vẫn trùng (chỉ mục duy nhất thường). Nhân viên được
  xóa xe của hợp đồng đã chấm dứt để giải phóng biển số.
- **Quyền khách thuê:** cùng quyền với nhân viên trên dữ liệu của hợp đồng mình, kể cả xóa mục do
  nhân viên tạo. Không có nhật ký thay đổi; chỉ lưu `created_at`.
- **CCCD người ở cùng:** không ép duy nhất (không mục tiêu).
- **Khách chưa có hợp đồng:** endpoint khách thuê trả 404 `TENANT_NO_CONTRACT` như `_contract_id` hiện có.
- **Xóa hợp đồng:** xóa người và xe trước, rồi mới xóa hợp đồng; lỗi giữa chừng thì chạy lại được.

## Để builder quyết
Tên field/route cụ thể, mẫu chuẩn hóa biển số, cách đảm bảo hạn mức an toàn khi đồng thời,
bố cục giao diện, thứ tự cột.
