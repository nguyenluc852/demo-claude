# Hóa đơn cuối kỳ và thông báo trả phòng Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nút "Lập hóa đơn cuối" tính mọi khoản theo ngày ở khi khách trả phòng giữa tháng, và thông báo trả phòng do khách gửi kèm trang liệt kê ở CMS.

**Architecture:** Hóa đơn cuối dùng lại đường `meter_service.save` → `invoice_service.upsert_for_period` với một tham số `Proration` (ngày ở / số ngày của tháng) nhân vào tiền phòng và phí cố định; hóa đơn ghi lại `days_stayed`/`days_in_period`. Thông báo là collection `move_out_notices`, một bản ghi đang hiệu lực mỗi hợp đồng; khách thao tác qua `/tenant/move-out` (hợp đồng lấy từ `user.contract_id`), nhân viên đọc và đánh dấu đã xem qua `/move-out-notices`.

**Tech Stack:** FastAPI + Motor + Pydantic (pytest qua TestClient), React 19 + Redux Toolkit + TypeScript (Vitest), một file CSS `index.css`.

**Spec:** `docs/superpowers/specs/2026-12-05-final-invoice-move-out-design.md`

## Global Constraints

- Không hardcode chuỗi: tên field vào `Field`, route/tag/collection vào `constants.py`, thông báo vào `messages.py`; FE chữ vào `strings.ts`, endpoint vào `api.ts`, enum/route/slice vào `config.ts`. Hai phía đồng bộ trong cùng thay đổi. Test assert vào hằng số.
- Route dưới `/api/v1`; danh sách có `PaginationDep`; lỗi dùng `AppError` (không `HTTPException`); route CMS khai `StaffDep`, route khách khai `TenantDep` và lấy hợp đồng từ `user.contract_id`, không bao giờ từ request.
- Tiền làm tròn bằng `to_vnd()` ngay chỗ sinh ra; tổng = tiền phòng + tổng các dòng, mỗi thành phần đã làm tròn. Hóa đơn đã gửi/đã trả không bao giờ bị ghi đè bởi hóa đơn cuối.
- Hợp đồng đã chấm dứt thì khách chỉ xem (`contract_service.require_live`). Chấm dứt hợp đồng vẫn là bước riêng; không tự đổi trạng thái hợp đồng hay phòng.
- Frontend: chỉ organism chạm Redux; nút gửi truyền `loading`; modal truyền `busy`; bảng `table-cards` + `data-label`; không màu mới; số/tiền class `num`; `localStorage` bọc try/catch nếu dùng.
- Ngưỡng báo trước ngắn: `Limits.SHORT_NOTICE_DAYS = 30`. Định dạng ngày `YYYY-MM-DD` dùng lại hằng định dạng ngày đã có (`Business.VISIT_DATE_FORMAT`) hoặc đổi tên thành hằng dùng chung nếu hợp lý.
- Nhánh `feat/final-invoice-move-out` từ `develop`; commit tiếng Việt, không tiền tố Conventional Commits; `make check` trước commit code; không push/merge `main`.

## Review Focus

- Trả phòng đúng ngày cuối tháng (30/30, 31/31, 28/28) cho hệ số 1: hóa đơn bằng hóa đơn cả tháng. Tháng 2 dùng số ngày thực của tháng. (test Task 1)
- Hợp đồng bắt đầu và trả phòng trong cùng một tháng: ngày ở tính từ ngày bắt đầu; ngày trả trước ngày bắt đầu bị từ chối. (test Task 1)
- Kỳ đã có hóa đơn đã gửi/đã trả: lập hóa đơn cuối trả 409 và không đổi gì. (test Task 1)
- Lưu lại chỉ số kỳ đang là hóa đơn cuối (chưa chấm dứt) giữ nguyên tỷ lệ ngày ở, không quay về cả tháng. (test Task 1)
- Khách không đọc/sửa/rút thông báo của hợp đồng khác; hợp đồng đã chấm dứt thì khách bị từ chối (403); ngày ở quá khứ bị từ chối (422). (test Task 2)
- Xóa hợp đồng xóa luôn thông báo của nó. (test Task 2)
- Mở hộp thoại hóa đơn cuối rồi bấm hai lần: chỉ gửi một request. (test Task 3)

---

### Task 1: Hóa đơn cuối tính theo ngày ở (backend)

**Files:**
- Modify: `backend/app/common/periods.py` (thêm `Proration`, `proration_for`)
- Modify: `backend/app/core/constants.py` (`Route.CONTRACT_FINAL_INVOICE = "/contracts/{contract_id}/final-invoice"`; `Field.DAYS_STAYED`, `Field.DAYS_IN_PERIOD`), `backend/app/core/messages.py` (`ErrorMessage.FINAL_INVOICE_DATE_INVALID`, `FINAL_INVOICE_ALREADY_ISSUED`)
- Modify: `backend/app/schemas/invoice.py` (`InvoiceSchema.days_stayed: int | None = None`, `days_in_period: int | None = None`; thêm `FinalInvoiceInput`)
- Modify: `backend/app/services/invoice.py` (`build_lines(..., ratio: float = 1.0)`, `upsert_for_period(..., proration: Proration | None = None)`), `backend/app/services/meter.py` (`save(room_id, payload, proration: Proration | None = None)` kế thừa tỷ lệ của hóa đơn kỳ đó nếu đã có)
- Create: `backend/app/services/final_invoice.py` (`final_invoice_service`)
- Modify: `backend/app/api/v1/contracts.py` (route mới), `backend/app/services/pdf.py` (ghi chú "tính theo X/Y ngày" khi có tỷ lệ; chữ nằm cùng chỗ với các nhãn PDF hiện có)
- Modify: `.claude/rules/domain-invariants.md` (một gạch đầu dòng về hóa đơn cuối)
- Test: `backend/tests/test_final_invoice.py` (mới), `backend/tests/test_invoice_render.py`

**Interfaces:**
- Produces: `Proration(days_stayed: int, days_in_period: int)` với thuộc tính `ratio: float` (frozen dataclass); `proration_for(move_out: date, contract_start: date) -> Proration` (số ngày của tháng chứa `move_out`; `days_stayed = move_out.day`, hoặc `move_out.day - contract_start.day + 1` nếu hợp đồng bắt đầu cùng tháng; `ValueError` nếu `move_out < contract_start`); `FinalInvoiceInput(move_out_date: str, electric_new: float, water_new: float)` (ngày `YYYY-MM-DD` hợp lệ, chỉ số `ge=0`); `final_invoice_service.issue(contract_id: str, payload: FinalInvoiceInput) -> InvoiceSchema`; `POST /api/v1/contracts/{contract_id}/final-invoice` (`StaffDep`, 201, `DataResponse[InvoiceSchema]`).

- [ ] **Step 1: Viết test thất bại**:
  - `tests/test_final_invoice.py`: `test_proration_for_counts_the_move_out_day` (15/6 hợp đồng từ tháng trước → `Proration(15, 30)`, `ratio == 0.5`); `test_proration_on_the_last_day_of_month_is_a_full_month` (30/6, 31/7, 28/2 năm 2027 → `ratio == 1.0`); `test_proration_uses_real_february_length` (29/2/2028 → `Proration(29, 29)`; 14/2/2027 → `Proration(14, 28)`); `test_proration_in_the_start_month_counts_from_the_start_day` (bắt đầu 10/6, trả 20/6 → `Proration(11, 30)`); `test_proration_rejects_a_date_before_the_start`.
  - HTTP (dùng `client`, `auth`, factories `create_room`, `create_contract`; đọc `test_meters_invoices.py` để biết cách dựng hợp đồng và giá): `test_final_invoice_prorates_rent_and_fixed_fees_but_not_meters`: phòng `base_price` 3.000.000, hợp đồng bắt đầu tháng trước, trả ngày 15 tháng 30 ngày, điện dùng 100 kWh × 3.500 → `room_charge == 1_500_000`; dòng phí cố định `amount == to_vnd(unit_price * quantity * 0.5)`; dòng điện `amount == 350_000` (không nhân tỷ lệ); `days_stayed == 15`, `days_in_period == 30`; `total == room_charge + sum(lines)`; hóa đơn có `status == draft`.
  - `test_final_invoice_prorates_the_electric_vehicle_fee`: hợp đồng `electric_vehicles=2`, giá 100.000 → dòng `ev_charging` có `amount == 100_000` ở tỷ lệ 0.5.
  - `test_final_invoice_replaces_the_months_draft_instead_of_adding_a_second`: đã có hóa đơn nháp cả tháng của kỳ đó (lưu chỉ số bình thường) → sau khi lập hóa đơn cuối chỉ còn một hóa đơn của kỳ, có `days_in_period`.
  - `test_final_invoice_refuses_a_period_already_sent_or_paid`: hóa đơn kỳ đó đã gửi (`POST` send) → 409 `ErrorMessage.FINAL_INVOICE_ALREADY_ISSUED`, hóa đơn không đổi.
  - `test_final_invoice_needs_a_live_contract`: hợp đồng đã chấm dứt → 404 (`METER_NO_ACTIVE_CONTRACT`); `test_final_invoice_rejects_a_date_before_the_contract_started` → 400 `FINAL_INVOICE_DATE_INVALID`; chỉ số nhỏ hơn kỳ trước → 400 như đường chỉ số thường.
  - `test_resaving_the_meter_keeps_the_final_invoice_proration`: sau khi lập hóa đơn cuối, `PUT` lưu lại chỉ số cùng kỳ qua `meter_service` → `days_in_period` vẫn 30 và `room_charge` vẫn nửa tháng.
  - `test_final_invoice_is_staff_only`: không token 401; token khách thuê 403.
  - `test_invoice_pdf_mentions_the_prorated_days` trong `test_invoice_render.py`: PDF của hóa đơn cuối chứa chuỗi tỷ lệ (so với hằng/nhãn PDF, không chữ cứng).
- [ ] **Step 2: Chạy** `cd backend && .venv/bin/pytest tests/test_final_invoice.py tests/test_invoice_render.py -q` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như Interfaces. `final_invoice_service.issue`: lấy hợp đồng và phòng (404 nếu không có hoặc đã chấm dứt), đổi `move_out_date` thành `date`, `proration_for(...)` (bắt `ValueError` → `BadRequestError(FINAL_INVOICE_DATE_INVALID)`), `period = format_period(move_out)`, nếu hóa đơn kỳ đó tồn tại và `status != DRAFT` → `ConflictError(FINAL_INVOICE_ALREADY_ISSUED)`, rồi gọi `meter_service.save(room_id, MeterReadingSave(period, electric_new, water_new), proration)` và đọc lại hóa đơn của kỳ. `upsert_for_period`: tiền phòng `to_vnd(base_price * ratio)`; chỉ các dòng loại `fixed` nhân `ratio` ở `amount` (đơn giá và số lượng giữ nguyên); ghi `days_stayed`/`days_in_period` (cả hai `None` khi không có `proration`). `meter.save`: khi không truyền `proration`, đọc hóa đơn hiện có của kỳ và dựng lại `Proration` từ hai field đó nếu có.
- [ ] **Step 4: Chạy lại** pytest toàn bộ, `ruff check . --fix`, `mypy app tests scripts` — Expected: sạch.
- [ ] **Step 5: Ghi rule** vào `domain-invariants.md`: hóa đơn cuối của kỳ tính mọi khoản theo ngày ở, thay hóa đơn tháng chứ không thêm cái thứ hai, không ghi đè hóa đơn đã phát hành, không tự chấm dứt hợp đồng.
- [ ] **Step 6: Commit**; message: "Thêm hóa đơn cuối kỳ tính theo số ngày ở khi khách trả phòng giữa tháng".

### Task 2: Thông báo trả phòng (backend)

**Files:**
- Modify: `backend/app/core/constants.py` (`Collection.MOVE_OUT_NOTICES = "move_out_notices"`, `Route.TENANT_MOVE_OUT = "/tenant/move-out"`, `Route.MOVE_OUT_NOTICES = "/move-out-notices"`, `Route.MOVE_OUT_NOTICE_DETAIL = "/move-out-notices/{notice_id}"`, `Tag.MOVE_OUT`, `class NoticeStatus` (`NEW="new"`, `SEEN="seen"`, `ALL`), `Field.MOVE_OUT_DATE`, `Field.REASON`, `Field.UPDATED_AT` nếu chưa có, `Limits.SHORT_NOTICE_DAYS = 30`), `backend/app/core/messages.py` (`ErrorMessage.MOVE_OUT_DATE_IN_PAST`, `MOVE_OUT_NOTICE_NOT_FOUND`)
- Create: `backend/app/schemas/move_out.py`, `backend/app/services/move_out.py` (`move_out_service`), `backend/app/api/v1/move_out.py` (`tenant_router`, `staff_router`)
- Modify: `backend/app/api/v1/router.py`, `backend/app/db/mongo.py` (index unique `contract_id`, index `building_id`), `backend/app/services/contract.py` (xóa thông báo khi xóa hợp đồng), `backend/tests/conftest.py` (dọn `move_out_notices`)
- Modify: `.claude/rules/domain-invariants.md` (gạch đầu dòng về thông báo trả phòng)
- Test: `backend/tests/test_move_out.py` (mới)

**Interfaces:**
- Produces: `MoveOutInput(move_out_date: str, reason: str | None)` (`reason` tối đa `Limits.TEXT_MAX`); `MoveOutNoticeSchema(id, contract_id, room_number, building_id, tenant_name, tenant_phone, move_out_date, reason, status, short_notice: bool, created_at, updated_at)`; `move_out_service.get_for_contract(contract_id) -> MoveOutNoticeSchema | None`, `.submit(contract_id, payload) -> MoveOutNoticeSchema` (tạo hoặc sửa, về `NEW`, `short_notice` = `(move_out_date - ngày updated_at).days < Limits.SHORT_NOTICE_DAYS`), `.withdraw(contract_id) -> None`, `.list(offset, limit, building_id, status) -> tuple[list[MoveOutNoticeSchema], int]`, `.set_status(notice_id, status) -> MoveOutNoticeSchema`; `GET/PUT/DELETE /api/v1/tenant/move-out` (`TenantDep`; GET trả `DataResponse[MoveOutNoticeSchema | None]`); `GET /api/v1/move-out-notices?building_id=&status=` (`StaffDep`, `PageResponse`), `PATCH /api/v1/move-out-notices/{notice_id}` (`StaffDep`, body `{status}`).

- [ ] **Step 1: Viết test thất bại** `test_move_out.py` (tham chiếu `test_household_tenant.py` để dựng khách thuê đăng nhập và hợp đồng của họ):
  - `test_tenant_submits_and_reads_their_notice`: PUT `{move_out_date: <hôm nay + 40 ngày>, reason}` → 200, `status == NoticeStatus.NEW`, `short_notice is False`; GET trả đúng bản ghi.
  - `test_notice_under_thirty_days_is_flagged_short`: ngày +10 → `short_notice is True`, vẫn 200.
  - `test_tenant_can_edit_and_withdraw`: PUT lần hai đổi ngày (vẫn một bản ghi, trạng thái về `new` dù staff đã đánh dấu `seen`); DELETE → 204 rồi GET trả `data: null`.
  - `test_past_move_out_date_is_rejected`: ngày hôm qua → 422; chuỗi sai định dạng → 422.
  - `test_ended_contract_cannot_give_notice`: hợp đồng đã chấm dứt → 403 (`CONTRACT_NOT_EDITABLE`).
  - `test_tenant_only_reaches_their_own_notice`: hai khách hai hợp đồng; khách A không thấy/xóa được thông báo của B (không có tham số id trong route khách; xác nhận GET của A không trả bản ghi của B).
  - `test_staff_lists_notices_with_room_and_building` : bản ghi có `room_number`, `tenant_name`, `building_id`; `?building_id=` lọc đúng tòa; `?status=new` lọc; không token 401; token khách 403.
  - `test_staff_marks_a_notice_seen`: PATCH `{status: "seen"}` → 200; trạng thái lạ → 422.
  - `test_deleting_a_contract_removes_its_notice`.
- [ ] **Step 2: Chạy** `.venv/bin/pytest tests/test_move_out.py -q` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như Interfaces. `submit` dùng `update_one(..., upsert=True)` khóa theo `contract_id` (index unique chặn bản thứ hai); sao chép `room_id`/`building_id`/tên/SĐT từ hợp đồng và phòng khi ghi, `created_at` chỉ đặt lúc tạo (`$setOnInsert`), `updated_at` mỗi lần ghi. Ngày quá khứ so với ngày hiện tại bằng cùng cách dự án đang lấy "hôm nay" (`datetime.now()`), `BadRequestError`/422 theo cách schema đã làm với `visit_date`. Hợp đồng của khách lấy từ `user.contract_id`; `contract_service.require_live` trước khi ghi/xóa.
- [ ] **Step 4: Chạy lại** pytest toàn bộ, `ruff`, `mypy`, rồi `make check` ở gốc — Expected: sạch.
- [ ] **Step 5: Ghi rule** vào `domain-invariants.md`: thông báo trả phòng chỉ là thông tin, mỗi hợp đồng một bản ghi, không tự đổi hợp đồng/phòng, báo ngắn hơn 30 ngày chỉ cảnh báo.
- [ ] **Step 6: Commit**; message: "Thêm thông báo trả phòng của khách thuê và API liệt kê cho nhân viên".

### Task 3: Frontend — nút lập hóa đơn cuối

**Files:**
- Modify: `frontend/src/types/models.ts` (`Invoice.days_stayed`, `days_in_period`; `FinalInvoiceInput`), `frontend/src/constants/api.ts` (`contractFinalInvoice`), `frontend/src/api/endpoints.ts` (`contractsApi.finalInvoice(contractId, payload)`), `frontend/src/constants/strings.ts` (`finalInvoice.*`: nút, tiêu đề, ngày trả, chỉ số điện/nước mới, nút lập, thông báo thành công, ghi chú "tính theo ngày ở", nhãn ngày ở `daysStayedOf`)
- Modify: `frontend/src/store/slices/contractsSlice.ts` (`issueFinalInvoice` thunk, trạng thái `finalSubmitting`, `finalInvoice` kết quả)
- Create: `frontend/src/components/organisms/FinalInvoiceModal.tsx` (+ `FinalInvoiceModal.test.tsx`)
- Modify: `frontend/src/components/organisms/ContractManager.tsx` (nút trên dòng của hợp đồng còn hiệu lực, mở modal), `frontend/src/components/organisms/InvoiceManager.tsx` (hiện "X/Y ngày" khi hóa đơn có `days_in_period`)
- Test: `ContractManager.test.tsx`, `InvoiceManager` (tạo test nếu chưa có), `contractsSlice` test nếu đã có

**Interfaces:**
- Consumes: `POST /contracts/{id}/final-invoice` từ Task 1 → `DataResponse<Invoice>`.
- Produces: `FinalInvoiceInput = { move_out_date: string; electric_new: number; water_new: number }`; `issueFinalInvoice({ contractId, payload })` thunk; `FinalInvoiceModal({ contract, onClose })`.

- [ ] **Step 1: Viết test thất bại**:
  - `FinalInvoiceModal.test.tsx`: gửi đúng URL (từ `API_ROUTES`) và body `{ move_out_date, electric_new, water_new }` (số, không chuỗi); thành công thì hiện thông báo kèm tổng tiền (`formatMoney`) và `X/Y ngày` lấy từ hóa đơn trả về; lỗi backend (envelope `error`) hiện đúng `message`; chỉ số bỏ trống thì không gửi; bấm nút lập hai lần liên tiếp chỉ có một lời gọi `fetch` và nút ở trạng thái `loading`; modal `busy` khi đang gửi.
  - `ContractManager.test.tsx`: dòng hợp đồng còn hiệu lực có nút `STRINGS.finalInvoice.action`; hợp đồng đã chấm dứt thì không có nút.
  - `InvoiceManager`: hóa đơn có `days_in_period: 30, days_stayed: 15` hiện chuỗi tỷ lệ; hóa đơn thường không hiện.
- [ ] **Step 2: Chạy** `cd frontend && npm test -- FinalInvoiceModal ContractManager InvoiceManager` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như trên; chữ trong `strings.ts`; ngày trả mặc định là hôm nay (dùng ngày cục bộ, không `toISOString()`); không tính tỷ lệ ở client, chỉ hiển thị giá trị backend trả về; không màu mới.
- [ ] **Step 4: Chạy** `npm test && npm run typecheck && npm run lint` — Expected: sạch.
- [ ] **Step 5: Commit**; message: "CMS có nút lập hóa đơn cuối cho khách trả phòng giữa tháng".

### Task 4: Frontend — thông báo trả phòng (khách và CMS)

**Files:**
- Modify: `frontend/src/types/models.ts` (`MoveOutNotice`, `MoveOutInput`), `frontend/src/constants/api.ts` (`tenantMoveOut`, `moveOutNotices`, `moveOutNoticeDetail`), `frontend/src/constants/config.ts` (`SLICE.moveOut`, `SLICE.moveOutNotices`, `ROUTE_PATH.adminMoveOut = '/admin/move-out'`, `NOTICE_STATUS`, `SHORT_NOTICE_DAYS`), `frontend/src/constants/strings.ts` (`moveOut.*`, `nav.moveOut`), `frontend/src/utils/labels.ts` (nhãn trạng thái thông báo), `frontend/src/api/endpoints.ts` (`moveOutApi`)
- Create: `frontend/src/store/slices/moveOutSlice.ts` (+ test) — phía khách: `fetchMoveOut`, `submitMoveOut`, `withdrawMoveOut`, `submitting`; `frontend/src/store/slices/moveOutNoticesSlice.ts` (+ test) — phía nhân viên: `fetchMoveOutNotices` (đọc `selectedBuildingId` như các slice theo tòa), `markNoticeSeen`, `pendingIds`
- Create: `frontend/src/components/organisms/MoveOutPanel.tsx` (+ test) — khối "Báo trả phòng" của khách; `frontend/src/components/organisms/MoveOutNoticeManager.tsx` (+ test); `frontend/src/pages/MoveOutNoticesPage.tsx`
- Modify: `frontend/src/store/index.ts`, `frontend/src/test/utils.tsx` (đăng ký slice), `frontend/src/App.tsx` (route nhân viên), `frontend/src/components/organisms/AdminSidebar.tsx` (liên kết), `frontend/src/components/organisms/TenantProfile.tsx` (đặt `MoveOutPanel` dưới khối người ở), `frontend/src/components/organisms/index.ts`, `frontend/src/pages/index.ts`

**Interfaces:**
- Consumes: API Task 2. `MoveOutNotice = { id; contract_id; room_number; building_id; tenant_name; tenant_phone; move_out_date; reason: string | null; status: string; short_notice: boolean; created_at; updated_at }`.
- Produces: `MoveOutPanel({ contractStatus }: { contractStatus: string })`; `MoveOutNoticeManager()`.

- [ ] **Step 1: Viết test thất bại**:
  - `MoveOutPanel.test.tsx` (`renderWithStore`, stub `fetch` trả envelope thật): chưa có thông báo thì hiện form; gửi `PUT` với `move_out_date` và `reason` (`null` khi trống); đã có thì hiện ngày đã báo và nút rút lại gọi `DELETE`; ô ngày có `min` là hôm nay (ngày cục bộ); nút gửi `loading` và chỉ một lời gọi khi bấm hai lần; hợp đồng đã chấm dứt (`CONTRACT_STATUS.terminated`) thì chỉ đọc, không có nút gửi/rút.
  - `MoveOutNoticeManager.test.tsx`: bảng có `data-label` khớp `columnheader` (test đối chiếu như các bảng khác); thông báo `short_notice: true` hiện huy hiệu cảnh báo `STRINGS.moveOut.shortNotice`; nút đánh dấu đã xem gọi `PATCH` với `{ status: 'seen' }`, nút `loading` theo `pendingIds` của đúng dòng (dòng khác không bị khóa); danh sách rỗng hiện `EmptyState`; đổi tòa ở ô chọn tòa tải lại với `?building_id=`.
  - Slice test: `fetchMoveOutNotices` gửi `building_id` khi có tòa chọn và bỏ khi chọn tất cả; `submitMoveOut.fulfilled` lưu thông báo.
  - `AdminSidebar.test.tsx`: có liên kết tới `ROUTE_PATH.adminMoveOut` cho nhân viên.
- [ ] **Step 2: Chạy** `npm test -- MoveOut AdminSidebar` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như trên; chữ trong `strings.ts`; bảng `table-scroll table-cards`; huy hiệu dùng component badge sẵn có với nhãn từ `labels.ts`; không CSS mới nếu tái dùng được.
- [ ] **Step 4: Chạy** `npm test && npm run typecheck && npm run lint` rồi `make check` ở gốc — Expected: toàn bộ xanh.
- [ ] **Step 5: Kiểm tay** (`docker compose up -d --build`, đăng nhập khách mẫu `an.nguyen@example.com` / `0912000101`): khách gửi, sửa, rút thông báo; admin thấy ở trang "Thông báo trả phòng", báo ngắn hơn 30 ngày có cảnh báo, đánh dấu đã xem; ở Hợp đồng bấm "Lập hóa đơn cuối" với ngày giữa tháng thì hóa đơn ra đúng tỷ lệ, kỳ đã gửi thì báo lỗi.
- [ ] **Step 6: Commit**; message: "Khách báo trả phòng ở cổng khách, CMS có trang liệt kê và đánh dấu đã xem".
