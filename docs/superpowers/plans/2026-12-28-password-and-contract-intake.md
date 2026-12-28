# Đổi mật khẩu và nhận thông tin hợp đồng — Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement these tasks in order. Steps use checkbox syntax for tracking.

**Goal** — Cho người dùng tự đổi mật khẩu và cho khách mới nộp hoặc nộp lại hồ sơ qua link để Admin duyệt trước khi tạo hợp đồng và tài khoản.

**Architecture** — Đổi mật khẩu mở rộng luồng xác thực hiện tại. Tiếp nhận hồ sơ dùng collection và API riêng, sau đó gọi dịch vụ hợp đồng hiện có tại bước duyệt.

**Tech stack** — FastAPI, Pydantic, MongoDB, pytest, React, Redux Toolkit và Vitest.

**Spec** — [Thiết kế đổi mật khẩu và nhận thông tin hợp đồng](../specs/2026-12-28-password-and-contract-intake-design.md).

## Ràng buộc

- Ba vai trò tự đổi mật khẩu khi đã đăng nhập và xác thực được mật khẩu hiện tại.
- Chỉ Admin phát hành link và duyệt. Hồ sơ khách gửi hoặc gửi lại chỉ tồn tại trong collection tiếp nhận.
- Link hợp lệ 7 ngày từ lần phát hành, dùng một lần để gửi, bị vô hiệu khi cấp lại hoặc yêu cầu sửa.
- Dùng DB test và mailer giả trong kiểm thử. Luồng hợp đồng thủ công tiếp tục đi qua cùng các kiểm tra nghiệp vụ.

## Phần A — Đổi mật khẩu

### Task 1 — API đổi mật khẩu và thu hồi phiên

**Files** — `backend/app/api/v1/auth.py`, `backend/app/schemas/auth.py`, `backend/app/services/auth.py`, `backend/app/common/{security,deps}.py`, `backend/app/core/{constants,messages}.py`, `backend/scripts/set_admin_password.py`, `backend/tests/test_auth.py`.

- [ ] Test `POST /auth/change-password` bằng token của từng role. Sai mật khẩu hiện tại không đổi hash, sai xác nhận hoặc vượt 72 byte UTF‑8 trả lỗi validation. Gửi đồng thời hai yêu cầu cùng mật khẩu cũ chỉ cho một yêu cầu thành công.
- [ ] Kiểm tra hai token được cấp trước khi đổi. Sau đổi, cả hai bị từ chối ở `GET /auth/me`. Đăng nhập bằng mật khẩu mới lấy token hợp lệ và mật khẩu cũ bị từ chối. Test người dùng cũ thiếu phiên bản vẫn đăng nhập và đổi mật khẩu được.
- [ ] Thêm `ChangePasswordRequest(current_password, new_password, confirm_password)`, endpoint dùng `CurrentUserDep`. Xác thực bcrypt và từ chối dùng lại mật khẩu hiện tại. Lưu hash mới bằng query so khớp `_id` và hash đã đọc, kèm `$inc: {"auth_version": 1}`. Chỉ trả thông báo thành công.
- [ ] Ghi claim `auth_version` khi tạo JWT và đối chiếu với document trong `current_user`. Thiếu claim hoặc field dùng 0, claim sai kiểu bị từ chối. Cập nhật công cụ đổi mật khẩu Admin để tăng cùng field.
- [ ] Chạy `cd backend && .venv/bin/pytest tests/test_auth.py -q`. Kiểm tra script đổi mật khẩu Admin không in mật khẩu hoặc hash.

### Task 2 — Form dùng chung cho ba vai trò

**Files** — Mới `frontend/src/components/organisms/ChangePasswordDialog.tsx`; sửa `frontend/src/components/organisms/AdminSidebar.tsx`, `frontend/src/pages/TenantProfilePage.tsx`, `frontend/src/api/endpoints.ts`, `frontend/src/constants/{api,strings}.ts`, `frontend/src/App.test.tsx`.

- [ ] Test Admin, Manager và khách thuê mở được dialog. Kiểm tra ba ô kiểu password, lỗi xác nhận tại form, lỗi API hiển thị trong dialog và submit bị khóa khi đang gửi.
- [ ] Reuse `Modal`, `FormField` và `Button`. Gọi API sau khi xác nhận khớp. Khi thành công, xóa mật khẩu khỏi state, gọi `logout` và đưa về `/login`. Giữ phản hồi thành công để người dùng biết cần đăng nhập lại.
- [ ] Chạy `cd frontend && npm test -- src/App.test.tsx && npm run typecheck`.

## Phần B — Hồ sơ hợp đồng qua link

### Task 3 — Lưu hồ sơ và phát hành link

**Files** — Mới `backend/app/schemas/contract_intake.py`, `backend/app/services/contract_intake.py`, `backend/app/api/v1/contract_intake.py`, `backend/tests/test_contract_intake.py`; sửa `backend/app/core/{constants,messages}.py`, `backend/app/api/v1/router.py`, `backend/app/db/mongo.py` và `backend/tests/conftest.py`.

- [ ] Test quyền với Admin, Manager, tenant và khách vãng lai. Admin gửi được link cho phòng hợp lệ và nhận link sao chép. Các vai trò còn lại bị từ chối ở API quản trị. Trước khi duyệt, kiểm tra collection hợp đồng, user và trạng thái phòng.
- [ ] Thêm collection `contract_intakes`. Lưu id, `room_id`, `building_id`, email, `status`, `revision`, `token_digest`, `expires_at`, lần nộp, lý do và thời điểm cập nhật. Đánh index token digest với điều kiện field tồn tại và index trạng thái với thời điểm. Thêm cleanup collection vào fixture test.
- [ ] Đăng ký `POST /contract-intakes`, `GET /contract-intakes` và `GET /contract-intakes/{id}` dưới `AdminDep`. Dùng email đã chuẩn hóa và phòng hiện có, tạo mã ngẫu nhiên rồi lưu digest. Trả link gốc chỉ ở lúc cấp mới. URL dùng fragment chứa mã. Frontend nhận mã rồi gửi riêng trong header của API công khai.
- [ ] Dùng `send_email` hiện có. Khi mail lỗi, Admin vẫn nhận được link sao chép và trạng thái gửi để xử lý. Test mailer giả, mã không xuất hiện trong hồ sơ CMS trả về, và không in mã hoặc dữ liệu khách vào log.

### Task 4 — Gửi, yêu cầu nhập lại và cấp lại link

**Files** — Các file mới ở Task 3 và test `backend/tests/test_contract_intake.py`.

- [ ] Test link hợp lệ gửi được hồ sơ, hết hạn hoặc đã dùng bị từ chối, nội dung ngoài schema bị từ chối. Kiểm tra hai request đồng thời chỉ cập nhật một lần. GET công khai cho biết form có mở được và trả lời nhắn của Admin, không trả bản nộp cũ.
- [ ] `GET /public/contract-intake` nhận mã từ header. `POST /public/contract-intake` dùng schema riêng cho trường khách điền và từ chối trường lạ. Query cập nhật phải khớp digest, hạn còn hiệu lực và trạng thái `invited` hoặc `needs_revision`. Lưu bản nộp, tăng revision, đổi sang `submitted` và gỡ digest trong cùng write.
- [ ] Thêm `POST /contract-intakes/{id}/request-revision`. Admin nhập lý do, chuyển từ `submitted` sang `needs_revision`, cấp token mới và gửi link. Giữ bản nộp gần nhất để Admin đối chiếu. Endpoint cấp lại link chỉ chạy ở `invited` hoặc `needs_revision` và thay digest. Endpoint hủy chuyển sang `cancelled` và gỡ digest.
- [ ] Test hai vòng yêu cầu sửa. Link cũ đều bị từ chối, Admin thấy bản mới nhất, khách không thể đổi email hoặc điều khoản qua payload, hợp đồng và tài khoản vẫn chưa được tạo.

### Task 5 — Duyệt, tạo hợp đồng và tài khoản

**Files** — `backend/app/api/v1/contract_intake.py`, `backend/app/services/{contract_intake,contract}.py`, `backend/tests/{test_contract_intake,test_contracts}.py`.

- [ ] Test duyệt bản mới nhất tạo đúng một hợp đồng và một tài khoản khách. Thử duyệt bằng revision cũ, duyệt đồng thời, retry cùng hồ sơ sau khi API đã ghi hợp đồng, và phòng đã đổi tòa hoặc có người thuê.
- [ ] `POST /contract-intakes/{id}/approve` nhận revision và điều khoản của Admin. Kiểm tra tòa và phòng, ghép bản nộp với điều khoản thành `ContractCreate`, rồi giữ quyền duyệt bằng cập nhật có điều kiện `submitted + revision → approving`. Lưu trước ID hợp đồng dự kiến và thời điểm giữ lượt duyệt.
- [ ] Mở rộng `contract_service.create` để nhận ID hợp đồng dành sẵn ở đường duyệt. Giữ quy tắc phòng, ngày bắt đầu, cấp tài khoản và email xác nhận hiện tại. Lượt đã hoàn tất trả cùng hợp đồng. Lỗi nghiệp vụ có thể sửa trả hồ sơ về chờ duyệt. Nếu tiến trình dừng giữa các lần ghi, đối soát theo ID dành sẵn: chỉ tiếp tục đánh dấu duyệt khi hợp đồng và liên kết tài khoản đã nhất quán, giữ hồ sơ ở trạng thái cần đối soát nếu phát hiện ghi dở và không tự tạo bản thứ hai. Test cả lỗi trước ghi và lỗi giữa các bước.
- [ ] Chạy `cd backend && .venv/bin/pytest tests/test_contract_intake.py tests/test_contracts.py tests/test_auth.py -q`.

### Task 6 — CMS và trang khách điền hồ sơ

**Files** — Mới `frontend/src/pages/ContractIntakePage.tsx`, `frontend/src/components/organisms/ContractIntakeManager.tsx`; sửa `frontend/src/{App.tsx,api/endpoints.ts,types/models.ts}`, `frontend/src/constants/{api,config,strings}.ts`, `frontend/src/pages/ContractsPage.tsx` và test cạnh component.

- [ ] Thêm khối **Hồ sơ khách gửi** và nút **Gửi link điền hợp đồng** cho Admin trong màn Hợp đồng. Form gửi link chọn phòng và email. Danh sách hiển thị phòng, trạng thái và thời điểm nộp. Màn chi tiết có bản nộp gần nhất, yêu cầu nhập lại, hủy, cấp lại link và form điều khoản để duyệt.
- [ ] Thêm trang công khai đọc mã từ fragment, bỏ mã khỏi thanh địa chỉ sau khi sao chép vào bộ nhớ và gọi API bằng header. Form dùng trường dữ liệu cá nhân đã chốt. Khi gửi thành công hiển thị **Đã gửi, chờ Admin duyệt**. Khi mở link đã hết hạn, đã dùng hoặc bị thay thế, hiển thị thông báo để khách liên hệ Admin.
- [ ] Test hành trình gửi, yêu cầu sửa, gửi lại và duyệt. Test khách không đăng nhập vẫn mở form, Manager không thấy màn quản trị hồ sơ, xác nhận thành công hiển thị hợp đồng, và lỗi cấu hình phòng giữ hồ sơ có thể xử lý lại.
- [ ] Chạy `make check` và `npm --prefix frontend run build`. Diễn tập bằng DB test và email giả. Đối chiếu trạng thái hồ sơ, số hợp đồng, số tài khoản và trạng thái phòng ở từng bước.
