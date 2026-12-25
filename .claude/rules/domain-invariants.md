---
name: domain-invariants
description: Các hành vi nghiệp vụ mà test đang khóa lại — hợp đồng, xác thực email, chỉ số, hóa đơn. Đổi một cái là đổi sản phẩm.
applies-to: backend/app/services/**, backend/tests/**
---

# Quy tắc nghiệp vụ không đọc ra được từ code

Đây là những hành vi mà test đang khóa lại; thay đổi chúng là thay đổi sản phẩm. Hãy
coi mọi chỉnh sửa ở đây là quyết định về sản phẩm, không phải refactor.

- **Ký hợp đồng làm ba việc**: tạo hợp đồng thuê, chuyển phòng sang `occupied`, và tạo
  tài khoản đăng nhập cho khách thuê (username = email, mật khẩu mặc định = số điện
  thoại) kèm email xác thực. **Email là best-effort, ba việc kia thì không**: mail
  hỏng chỉ ghi log, hợp đồng vẫn được tạo. Ba lần ghi đã xong trước khi gửi và không
  có transaction để hoàn tác, nên ném lỗi ở đó là báo thất bại cho việc đã thành công. Chấm dứt hoặc xóa hợp đồng thì trả phòng về `available`.
- **Hợp đồng mới không bắt đầu trước hôm nay.** Tạo hợp đồng với `start_date` trước ngày hôm nay
  (so theo ngày UTC, `today_utc()` trong `common/periods.py`) bị từ chối 400
  (`CONTRACT_START_IN_PAST`), kiểm sau khi tìm phòng và trước mọi lần ghi. **Sửa** hợp đồng không
  bao giờ kiểm ngày bắt đầu. Chỉ seed nhập lùi được, bằng `create(..., allow_past_start=True)`;
  route không truyền cờ đó. Test đóng băng "hôm nay" về 2020-01-01 bằng fixture autouse trong
  `conftest.py`.
- **Khách thuê chưa bấm link xác thực thì chưa đăng nhập được.** Tài khoản nhân viên
  được tin cậy ngay khi tạo nên bỏ qua bước này. Sửa email trên hợp đồng sẽ reset trạng
  thái xác thực và gửi link mới.
- **Lưu đủ cả hai chỉ số của một kỳ thì kỳ đó xuất hóa đơn.** Chỉ một chỉ số thì không.
  Lưu lại lần nữa sẽ tính lại chính kỳ đó chứ không tạo hóa đơn thứ hai — **nhưng chỉ khi
  hóa đơn còn `draft`**. Chỉ số nhỏ hơn chỉ số kỳ trước bị từ chối.
- **Hóa đơn đã phát hành không bao giờ bị lưu lại chỉ số ghi đè.** Hóa đơn của kỳ không còn
  là `draft` (đã gửi, chưa trả, trả một phần, trả đủ — kể cả hóa đơn cuối) thì lưu chỉ số kỳ
  đó bị từ chối 409 (`INVOICE_PERIOD_ISSUED`), kiểm **trước khi ghi bất cứ thứ gì**, kể cả chỉ
  số. `upsert_for_period` tự kiểm lần nữa. Seed bước qua những kỳ đó chứ không dừng.
- **Một kỳ của một phòng thuộc đúng một hợp đồng.** Hóa đơn của kỳ đã thuộc hợp đồng khác
  (khách cũ trả phòng giữa tháng, khách mới vào cùng tháng) thì lưu chỉ số kỳ đó bị từ chối
  409 (`INVOICE_PERIOD_OTHER_CONTRACT`) với **mọi trạng thái, kể cả nháp**, cũng trước khi ghi
  chỉ số. Hệ quả đã chấp nhận: kỳ đó không lập hóa đơn cho khách mới qua lưới chỉ số; khách
  mới bắt đầu tính từ kỳ sau.
- **Dòng hóa đơn chụp lại đơn giá tại thời điểm xuất**, nên sửa bảng giá trong Cài đặt
  chung không bao giờ ghi đè hóa đơn đã phát hành. **Mỗi tòa có bảng giá riêng** (mã dịch vụ
  duy nhất trong một tòa), hóa đơn lấy giá của tòa chứa phòng; tòa mới được bù bảng giá mặc
  định, xóa tòa xóa luôn bảng giá của nó.
- **Dòng giá đang áp dụng không xóa được.** `DELETE /services/{id}` với dòng `active` bị từ chối
  409 (`SERVICE_ACTIVE_CANNOT_DELETE`); phải tạm ngưng (`active=false`) trước rồi mới xóa. Xóa tòa
  vẫn xóa cả bảng giá của nó, kể cả dòng đang bật (`delete_for_building` không đi qua kiểm tra này).
- **Phí xe điện tính theo `electric_vehicles` của hợp đồng** (0..`Limits.EV_MAX`, mặc định 0):
  dòng `ServiceCode.EV_CHARGING`, đơn vị `ServiceUnit.PER_EV`, số lượng bằng số xe; bằng 0
  thì không có dòng. Con số này độc lập với danh sách xe máy đã khai, và như `occupants`, chỉ
  nhân viên đổi. Sửa số xe chỉ ảnh hưởng hóa đơn tính sau đó.
- **Phí máy giặt chung tính theo cờ `uses_laundry` của hợp đồng** (mặc định `false`, hợp đồng
  cũ thiếu trường đọc ra `false`): dòng `ServiceCode.LAUNDRY`, giá lấy từ bảng giá của tòa
  (mặc định 100.000, `ServiceUnit.PER_ROOM`, cố định), số lượng 1; không tick hoặc dịch vụ đang
  tắt thì không có dòng. Chỉ nhân viên đổi cờ, và chỉ ảnh hưởng hóa đơn tính sau đó. Quy tắc
  "dịch vụ có áp dụng cho hợp đồng không" (xe điện, máy giặt) nằm duy nhất ở
  `service_applies()` trong `services/service_setting.py`.
- **Gửi lại hóa đơn không bao giờ ghi đè trạng thái thanh toán.** Gửi lần đầu chuyển
  hóa đơn nháp sang `unpaid`; gửi lại một hóa đơn đã trả một phần hoặc đã trả đủ thì
  giữ nguyên trạng thái đó.
- **Ghi nhận thanh toán gửi mail xác nhận cho khách, best-effort.** Chỉ gửi khi số tiền đã
  thu (sau `to_vnd`) tăng so với lần trước và trạng thái mới là `paid` hoặc `partially_paid`; bấm
  lặp cùng số tiền, sửa giảm hay đưa về 0 thì không gửi. Gửi sau khi đã ghi DB: `EmailDeliveryError` hay hợp
  đồng không có email chỉ ghi log, thanh toán vẫn thành công. Số "còn thiếu" là `invoice_due`
  của chính kỳ đó, không gồm nợ kỳ trước. `set_status` không gửi mail.
- **Hóa đơn cuối là hóa đơn của chính kỳ chứa ngày trả phòng, tính theo ngày ở.** Tiền phòng
  và mọi phí cố định nhân `ngày ở / số ngày của tháng` (ngày trả tính là một ngày ở; hợp đồng
  bắt đầu cùng tháng thì đếm từ ngày bắt đầu); điện nước theo chỉ số thực. Ngày trả không
  được trước ngày bắt đầu hợp đồng, cũng không được thuộc kỳ sau kỳ hiện tại (400). Nó thay
  hóa đơn nháp của kỳ đó chứ không thêm cái thứ hai, kỳ đã gửi/đã trả thì từ chối (409) chứ
  không ghi đè, và **không tự chấm dứt hợp đồng** hay đổi trạng thái phòng — chấm dứt là bước
  riêng, làm sau. Khi hóa đơn cuối còn nháp, lưu lại chỉ số của kỳ đó giữ nguyên tỷ lệ
  (`days_stayed`/`days_in_period` trên hóa đơn) — chỉ kế thừa từ hóa đơn của chính hợp đồng
  đó; đã gửi thì lưu lại bị chặn như mọi hóa đơn đã phát hành.
- **Thông báo trả phòng chỉ là thông tin.** Mỗi hợp đồng tối đa một bản ghi (index unique
  `contract_id`); khách gửi, sửa, rút qua `/tenant/move-out` với hợp đồng lấy từ
  `user.contract_id`, hợp đồng đã chấm dứt thì chỉ xem. Sửa thì trạng thái về `new` dù nhân
  viên đã đánh dấu `seen`. Ngày dự kiến không được ở quá khứ nhưng có thể sau ngày hết hạn hợp
  đồng. Báo ngắn hơn `Limits.SHORT_NOTICE_DAYS` chỉ gắn cờ `short_notice`, không chặn. Thông
  báo không bao giờ tự chấm dứt hợp đồng hay đổi trạng thái phòng; xóa hợp đồng thì xóa luôn
  thông báo.
- **Cổng khách thuê không bao giờ thấy hóa đơn `draft`.** Nháp là hóa đơn chưa phát
  hành: lưu lại chỉ số sẽ tính lại chính nó, nên hiện ra là báo cho khách một con số
  còn được phép đổi. `InvoiceStatus.TENANT_VISIBLE` chốt danh sách trạng thái được
  phép; thêm trạng thái mới thì phải quyết định nó có nằm trong đó không.
- **Người ở cùng và xe máy bị chặn bởi `occupants`.** Người đứng tên chiếm một chỗ, nên một
  hợp đồng có `occupants − 1` chỗ cho người ở cùng. Giữ hạn mức bằng bộ đếm
  `resident_count` trên hợp đồng, tăng bằng một lệnh cập nhật có điều kiện trước khi chèn
  (không có transaction) — đừng đổi thành đếm rồi chèn. Hạ `occupants` thấp hơn số người đã
  khai bị từ chối trong cùng lệnh ghi. **Tiền vẫn tính theo con số `occupants`**, không theo
  độ dài danh sách. Chỉ nhân viên đổi `occupants`.
- **Khách thuê sửa được người và xe của chính hợp đồng mình, và có hiệu lực ngay (không có bước duyệt).** Hợp
  đồng lấy từ `user.contract_id`, không bao giờ từ request. Hợp đồng đã chấm dứt thì khách
  chỉ xem; nhân viên vẫn sửa được. Biển số duy nhất toàn nhà (chuẩn hóa chữ hoa, bỏ khoảng
  trắng, `.` và `-`) nên biển của hợp đồng đã chấm dứt vẫn chiếm chỗ cho tới khi nhân viên xóa
  xe. Xóa hợp đồng xóa người và xe trước; chấm dứt thì giữ lại. Chủ xe là một người ở cùng,
  hoặc `null` nghĩa là người đứng tên; người đang đứng tên một xe không xóa được.
- **Lịch xem phòng trên lead chỉ là yêu cầu, không phải lịch chốt.** `visit_date` (`YYYY-MM-DD`)
  và `visit_time` (`HH:MM`, trong khung `Limits.VISIT_TIME_MIN`–`VISIT_TIME_MAX`, tính cả hai
  đầu) đều tùy chọn, nhưng có giờ thì phải có ngày. Tư vấn viên vẫn gọi lại để xác nhận; hệ
  thống không chống trùng giờ và không tự xác nhận. Backend chỉ kiểm định dạng, không chặn ngày
  quá khứ (frontend lo bằng `min`). Lead cũ không có hai trường này đọc ra là `null`.
- **Trạng thái hợp đồng được suy ra theo thời gian lúc đọc** (`derive_status`), không
  lưu sẵn, nên "sắp hết hạn trong 30 ngày" luôn đúng tại thời điểm xem.

Số tiền được làm tròn bằng `to_vnd()` ngay tại chỗ sinh ra nó, không phải lúc hiển thị.
