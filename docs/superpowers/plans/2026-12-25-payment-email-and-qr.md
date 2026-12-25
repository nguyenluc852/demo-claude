# Email xác nhận thanh toán và mã QR — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gửi email xác nhận cho khách khi nhân viên ghi nhận thanh toán, và thêm mã QR VietQR vào khối "Thông tin chuyển khoản" của email hóa đơn.

**Architecture:** Chỉ backend + một file tĩnh. `record_payment` (đã là đường duy nhất UI dùng) ghi DB xong rồi gửi mail best-effort; `render_payment_email` nằm cạnh `render_invoice_email` trong `services/email.py`. QR là `frontend/public/payment-qr.png`, email chèn `<img>` trỏ `PUBLIC_BASE_URL` + đường dẫn hằng.

**Tech Stack:** FastAPI, Motor, httpx (Brevo), pytest; ảnh nén bằng `sips` (macOS).

**Spec:** `docs/superpowers/specs/2026-12-25-payment-email-and-qr-design.md`

## Global Constraints

- Mọi chuỗi hiển thị trong `EmailTemplate` (`app/core/messages.py`); đường dẫn/hằng trong `app/core/constants.py`; test assert vào hằng, không vào text viết thẳng.
- Mail lỗi (`EmailDeliveryError`) không được làm hỏng hay hoàn tác việc ghi thanh toán.
- Làm trên `develop` (kiểm `git branch --show-current` trước khi commit); commit tiếng Việt, kết thúc bằng dòng `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`; `make check` xanh trước commit; không push.
- Không sửa `INVOICE_BANK_LINES` (số tài khoản chờ người dùng xác nhận).

## Review Focus

- Bấm "Đã thu đủ" hai lần cùng số tiền: chỉ một mail (test ở Task 2).
- Khách không có `tenant_email`: ghi thanh toán vẫn thành công, không lỗi (Task 2).
- Nhân viên đưa số tiền về 0 sau khi đã thu: không gửi mail (Task 2).
- Trả một phần rồi trả nốt: hai mail, mail sau là "đủ" (Task 2).
- Hóa đơn có nợ kỳ trước: mail một phần/đủ không được nhầm số còn thiếu của kỳ này với `amount_due` gồm nợ cũ (Task 2 dùng `invoice_due`).

---

### Task 1: Mã QR trong email hóa đơn

**Files:**
- Create: `frontend/public/payment-qr.png`
- Modify: `backend/app/core/constants.py`, `backend/app/core/messages.py` (`EmailTemplate`), `backend/app/services/email.py` (`render_invoice_email`)
- Test: `backend/tests/test_invoice_email_qr.py`

**Interfaces:**
- Produces: `Email.PAYMENT_QR_PATH: Final = "/payment-qr.png"` (class mới `Email` trong `constants.py`); `EmailTemplate.INVOICE_QR_HINT`, `EmailTemplate.INVOICE_QR_ALT`.

- [ ] **Step 1: Lưu ảnh QR.** Chạy:
  `sips -Z 480 /private/tmp/claude-501/-Users-vnextjapan-working-demo-claude/7dd659c9-f3f8-40a6-acfa-3e034fcfda23/images/3.png --out /Users/vnextjapan/working/demo-claude/frontend/public/payment-qr.png`
  Kỳ vọng: file tồn tại, dưới 300KB (`ls -la`). Mở bằng Read để chắc QR còn rõ nét; nếu file nguồn đã mất, dừng và hỏi người dùng gửi lại ảnh.
- [ ] **Step 2: Write the failing test** `test_invoice_email_carries_the_qr`: dựng hóa đơn như `_bill`/`_send` ở `tests/test_invoice_settlement.py` (dùng `create_room`, `create_contract`, `save_reading`), `monkeypatch.setattr(invoice_module, "send_email", record)` (khuôn `_recording_mailer` ở `tests/test_contracts.py`, module là `app.services.invoice`), gọi `POST Route.INVOICE_SEND`; assert HTML đã gửi chứa `f'src="{settings.public_base_url}{Email.PAYMENT_QR_PATH}"'` và `EmailTemplate.INVOICE_QR_HINT`.
- [ ] **Step 3: Run** `cd backend && .venv/bin/pytest tests/test_invoice_email_qr.py -q` — Expected: FAIL (thiếu `Email`).
- [ ] **Step 4: Implement.** Thêm class `Email` vào `constants.py`; thêm hai chuỗi vào `EmailTemplate` (hint: "Quét mã QR bằng app ngân hàng để chuyển khoản", alt: "Mã QR chuyển khoản"). Trong `render_invoice_email` thêm vào cuối khối `_STYLE_BANK`, sau các dòng ngân hàng, một `<div style="text-align:center;margin-top:12px;">` chứa dòng hint và `<img src="{settings.public_base_url.rstrip('/')}{Email.PAYMENT_QR_PATH}" alt="..." width="200" style="display:block;margin:8px auto 0;">`. Import `settings` từ `app.core.config`. Test ở Step 2 dùng `rstrip('/')` tương ứng.
- [ ] **Step 5: Run** test trên — Expected: PASS.
- [ ] **Step 6: Commit** (`git add` đúng các file trên): "Thêm mã QR chuyển khoản vào email hóa đơn".

### Task 2: Email xác nhận thanh toán

**Files:**
- Modify: `backend/app/core/messages.py` (`EmailTemplate`), `backend/app/services/email.py`, `backend/app/services/invoice.py` (`record_payment`)
- Test: `backend/tests/test_payment_email.py`

**Interfaces:**
- Consumes: `InvoiceSettlement` (`schemas/invoice.py`), `invoice_service.settlement_for(invoice)`.
- Produces: `render_payment_email(invoice: InvoiceSchema, settlement: InvoiceSettlement) -> str` trong `services/email.py`; `EmailTemplate.PAYMENT_SUBJECT_PAID`, `PAYMENT_SUBJECT_PARTIAL` (đều có `{room_number}`, `{period}`), `PAYMENT_HEADING_PAID`, `PAYMENT_HEADING_PARTIAL`, `PAYMENT_INTRO_PAID`, `PAYMENT_INTRO_PARTIAL`, `PAYMENT_RECEIVED_LABEL`, `PAYMENT_REMAINING_LABEL`.

- [ ] **Step 1: Write the failing tests** trong `tests/test_payment_email.py` (khuôn fixture/mailer như `tests/test_invoice_settlement.py` và `_recording_mailer` của `tests/test_contracts.py`, patch `invoice_module.send_email` sau khi hóa đơn đã `_send`, để chỉ đếm mail thanh toán). Mỗi test gọi `PATCH Route.INVOICE_PAYMENT`:
  - `test_full_payment_sends_one_paid_email`: trả `total` → đúng 1 mail tới email hợp đồng, subject = `EmailTemplate.PAYMENT_SUBJECT_PAID.format(...)`.
  - `test_part_payment_email_states_what_is_left`: trả 1.000.000 → subject `PAYMENT_SUBJECT_PARTIAL`, body chứa số còn thiếu của kỳ này định dạng `f"{total-1_000_000:,.0f}"`.
  - `test_paying_the_rest_sends_a_second_paid_email`.
  - `test_same_amount_twice_sends_once`.
  - `test_zeroing_the_payment_sends_nothing`.
  - `test_refused_mail_still_records_the_payment`: mailer ném `EmailDeliveryError`; response 200, status `paid`.
  - `test_invoice_without_tenant_email_still_records_payment`: xóa `tenant_email` của hợp đồng trong `mongo_database` (cập nhật `Collection.CONTRACTS`); response 200, không mail.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_payment_email.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement `render_payment_email`** (`services/email.py`): `_shell` với heading/intro theo `invoice.status == PAID`, bảng 2 dòng (đã thu = `settlement.paid_amount`; còn thiếu của kỳ này = `settlement.invoice_due`, chỉ khi một phần), dùng `_money`, `_STYLE_TABLE/_TD/_TD_NUM`.
- [ ] **Step 4: Implement trong `record_payment`** (`services/invoice.py`): lấy `previous = invoice.paid_amount` trước khi ghi; sau `update_one` đọc lại hóa đơn mới; nếu `amount != to_vnd(previous)` và `status in (PAID, PARTIALLY_PAID)` thì gọi helper private `_notify_payment(updated)`. Helper: không có `tenant_email` → `logger.info` rồi return; ngược lại `settlement_for`, `send_email(...)` với subject theo trạng thái, bọc `try/except EmailDeliveryError` và `logger.warning`. Return hóa đơn đã đọc lại như cũ.
- [ ] **Step 5: Run** test mới và `tests/test_invoice_settlement.py tests/test_meters_invoices.py -q` — Expected: PASS (các test cũ vốn không bật Brevo nên mail chỉ ghi log).
- [ ] **Step 6: Cập nhật tài liệu:** thêm một dòng vào rule `.claude/rules/domain-invariants.md`: ghi nhận thanh toán gửi mail xác nhận best-effort, chỉ khi số tiền đã thu đổi và trạng thái là đủ/một phần.
- [ ] **Step 7: `make check`** từ thư mục gốc — Expected: exit 0.
- [ ] **Step 8: Commit** (đúng file, không `git add -A`; không commit `ai/`, `logo.jpg`): "Gửi email xác nhận cho khách khi ghi nhận thanh toán".

## Self-review

- Spec: QR (Task 1), mail thanh toán + các ràng buộc (Task 2). `set_status` cố ý không đụng.
- Tên nhất quán: `render_payment_email`, `Email.PAYMENT_QR_PATH`, `_notify_payment`.
- Tỷ lệ: hai task, mỗi task một test cycle.
