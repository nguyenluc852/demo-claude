# Validate ngày bắt đầu hợp đồng và chặn xóa bảng giá đang áp dụng — thiết kế

Trạng thái: **đã duyệt** (người dùng "ok lên plan đi", 2026-12-25). *(quyết định của builder)* là lựa chọn của mình, cần người dùng xem lại.

## Mục đích
- Chủ trọ không chọn nhầm ngày bắt đầu hợp đồng ở quá khứ khi ký hợp đồng mới.
- Một dòng bảng giá đang bật không bị xóa nhầm; muốn xóa phải tạm ngưng trước.

## Hiện trạng
- `ContractBase` chỉ chặn `end_date <= start_date`. Ô ngày bắt đầu/kết thúc ở `ContractManager` không có `min`.
- Form liên hệ (`ContactForm`) và báo trả phòng (`MoveOutPanel`) đã có `min={todayInput()}`.
- `DELETE /services/{id}` xóa thẳng; UI chỉ có `window.confirm`. Hóa đơn chụp lại đơn giá nên xóa không làm hỏng hóa đơn cũ.
- `contract_service.create` được gọi từ route, từ `scripts/seed.py` (hợp đồng bắt đầu 120 ngày trước) và từ rất nhiều test với ngày 2026 đã qua.

## Mục tiêu / không mục tiêu
- Mục tiêu: (1) tạo hợp đồng mới thì `start_date` không trước hôm nay; (2) dòng giá `active = true` không xóa được.
- Không làm: chặn khi **sửa** hợp đồng đã có (đổi SĐT trên hợp đồng đang chạy không được vướng ngày bắt đầu cũ); cho lùi vài ngày; chặn xóa các mã dịch vụ công thức hóa đơn đọc trực tiếp khi đã tạm ngưng; rà mọi trường còn lại của form phòng, tòa, dịch vụ (làm đợt riêng, cần quyết từng quy tắc).
- Anti-goal: test phụ thuộc ngày chạy; seed hay test cũ gãy; sửa hợp đồng cũ bị chặn.

## Quyết định
- **Ngày bắt đầu, chỉ lúc tạo.** Backend từ chối 400 `CONTRACT_START_IN_PAST` khi `start_date.date()` < hôm nay (UTC; lệch múi giờ chỉ làm kiểm tra rộng hơn một chút vào 0–7 giờ sáng giờ VN, chấp nhận). Frontend đặt `min={todayInput()}` cho ô ngày bắt đầu **chỉ ở chế độ tạo mới**; chế độ sửa không `min`.
- **Cho phép nhập lùi bằng cờ.** `contract_service.create(payload, *, allow_past_start: bool = False)`; seed truyền `True`. Route không truyền, nên người dùng không bypass được.
- **Xóa dịch vụ.** `delete` đọc dòng trước: `active` thì `ConflictError(ErrorMessage.SERVICE_ACTIVE_CANNOT_DELETE)` (409). Tạm ngưng (`active=false`, sửa qua PATCH hiện có) rồi mới xóa được. UI: nút Xóa `disabled` khi dòng đang áp dụng, kèm chú thích; lỗi 409 từ API vẫn hiện qua cơ chế lỗi sẵn có.

## Phương án đã cân nhắc
1. **Chặn ở service + cờ cho seed, test đóng băng "hôm nay" (chọn).** Backend là nơi chốt; seed không gãy; test cũ giữ nguyên ngày.
2. Chỉ chặn ở frontend: nhanh nhưng API gọi tay vẫn nhận ngày quá khứ, không khóa được bằng test.
3. Chặn trong schema `ContractCreate`: seed và mọi test factory gãy, và `ContractCreate` dùng chung nên khó tách "sửa" khỏi "tạo".

## Để builder quyết
- *(builder)* Tên helper "hôm nay" (đặt trong `common/`, ví dụ `today_utc()`), để `conftest.py` đóng băng bằng autouse fixture về một ngày rất sớm (đề xuất 2020-01-01); test mới của tính năng này đặt lại về giá trị thật.
- *(builder)* Nội dung chuỗi lỗi/chú thích tiếng Việt; đặt vào `messages.py` và `strings.ts`.
