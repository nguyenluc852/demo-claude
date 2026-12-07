# Máy giặt chung và bảng giá dịch vụ ở cổng khách thuê Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hợp đồng có ô tick máy giặt chung (100.000 VNĐ/phòng/tháng), và cổng khách thuê hiện bảng giá dịch vụ áp dụng cho hợp đồng của họ.

**Architecture:** Máy giặt là dịch vụ cố định `laundry` trong bảng giá từng tòa (thêm tự động bởi `ensure_defaults`), cộng một cờ `uses_laundry` trên hợp đồng. Một hàm duy nhất quyết định "dịch vụ này có áp dụng cho hợp đồng không" và được hóa đơn, API cổng khách và hợp đồng Word cùng gọi.

**Tech Stack:** FastAPI + Motor + Pydantic, React 19 + Redux Toolkit + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-07-laundry-and-tenant-prices-design.md`

## Global Constraints
- Không hardcode chuỗi (rule `no-hardcoded-strings`): route/mã dịch vụ/tên field vào `core/constants.py`, thông báo vào `messages.py`; text UI vào `strings.ts`, đường dẫn vào `api.ts`; hai phía luôn khớp.
- Nhánh `develop`; commit tiếng Việt, không tiền tố Conventional Commits, kết thúc bằng dòng `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`; chạy `make check` trước khi coi là xong.
- Giá máy giặt mặc định **100000**, đơn vị `ServiceUnit.PER_ROOM`, loại `ServiceCategory.FIXED`.
- Hóa đơn chụp đơn giá lúc xuất: không bao giờ ghi đè hóa đơn đã phát hành (rule `domain-invariants`).
- Route khách thuê dùng `TenantDep`, hợp đồng lấy từ `user.contract_id`, không từ request; danh sách phải phân trang (`Pagination.GRID_SIZE` như `/public/services`).
- Frontend: chỉ organism chạm Redux; nút có `loading` (rule `async-ui-state`); bảng dùng `table-scroll table-cards` và mỗi `<td>` dữ liệu có `data-label` đúng tiêu đề cột (rule `design-system`).
- **Không sửa file mẫu `.docx`** và không đổi định dạng của hợp đồng Word ngoài dòng máy giặt được thêm bởi cơ chế có sẵn.

## Review Focus
1. Hợp đồng cũ trong Mongo chưa có `uses_laundry`: đọc ra `false`, hóa đơn và hợp đồng Word không đổi.
2. Bỏ tick (gửi `uses_laundry: false`) phải lưu được: `ContractUpdate` dùng `exclude_none`, `False` không được bị bỏ qua.
3. Dịch vụ `laundry` đang tắt trong Cài đặt chung nhưng hợp đồng đã tick: không có dòng hóa đơn, không có trong bảng giá khách, không có trong hợp đồng Word.
4. Khách thuộc tòa này không thấy giá của tòa khác; khách chưa có hợp đồng nhận 404 như `/tenant/me`; chưa đăng nhập 401, nhân viên gọi `/tenant/services` 403.
5. Hóa đơn cuối của hợp đồng tick máy giặt: dòng máy giặt tính theo `ngày ở / số ngày của tháng` như phí cố định khác.

---

### Task 1: Backend — cờ `uses_laundry`, dịch vụ `laundry`, quy tắc áp dụng, hóa đơn

**Files:**
- Modify: `backend/app/core/constants.py` (thêm `ServiceCode.LAUNDRY = "laundry"`, `Field.USES_LAUNDRY = "uses_laundry"`, `Route.TENANT_SERVICES = "/tenant/services"`)
- Modify: `backend/app/core/messages.py` (tên hiển thị dịch vụ mặc định nếu đang nằm trong messages; nếu tên dịch vụ mặc định viết thẳng trong `DEFAULT_SERVICES` như các dòng khác thì làm giống)
- Modify: `backend/app/services/service_setting.py` (dòng mặc định `laundry`; hàm `service_applies`)
- Modify: `backend/app/schemas/contract.py` (`uses_laundry: bool = False` ở `ContractBase`; `uses_laundry: bool | None = None` ở `ContractUpdate`)
- Modify: `backend/app/services/invoice.py` (`build_lines` nhận `uses_laundry` và dùng `service_applies`; `upsert_for_period` truyền từ hợp đồng)
- Modify: `.claude/rules/domain-invariants.md` (một gạch đầu dòng), `docs/database-schema.md` (`uses_laundry` trong `contracts`)
- Test: `backend/tests/test_laundry.py` (mới); cập nhật test hiện có nếu có chỗ đếm số dịch vụ mặc định

**Interfaces:**
- Produces:
  - `ServiceCode.LAUNDRY`, `Field.USES_LAUNDRY`, `Route.TENANT_SERVICES` (Task 2 và Task 3 dùng).
  - `def service_applies(code: str, unit: str, *, electric_vehicles: int, uses_laundry: bool) -> bool` trong `services/service_setting.py`: `False` khi `unit == ServiceUnit.PER_EV` và `electric_vehicles == 0`; `False` khi `code == ServiceCode.LAUNDRY` và không `uses_laundry`; còn lại `True`.
  - `InvoiceService.build_lines(..., electric_vehicles: int, uses_laundry: bool, ...)` (thêm tham số `uses_laundry: bool` ngay sau `electric_vehicles`).
  - Hợp đồng ở API có `uses_laundry: bool` trong request tạo/sửa và response.

- [ ] **Step 1: Write the failing tests** trong `backend/tests/test_laundry.py` (dùng `create_room`, `create_contract`, `save_reading`, `building_services`, tạo hợp đồng qua API với `uses_laundry`):
  - `test_default_laundry_service_exists_per_building`: danh sách dịch vụ của tòa có `code == ServiceCode.LAUNDRY`, `unit_price == 100_000`, `unit == ServiceUnit.PER_ROOM`, `category == ServiceCategory.FIXED`, `active`.
  - `test_invoice_has_laundry_line_only_when_ticked`: hợp đồng tick → hóa đơn có dòng `code == laundry`, `quantity == 1`, `amount == 100_000`, tổng hơn hợp đồng không tick đúng 100.000; hợp đồng không tick → không có dòng.
  - `test_untick_is_saved`: PATCH hợp đồng `uses_laundry: false` sau khi tick → đọc lại `False`.
  - `test_legacy_contract_without_field_reads_false`: chèn thẳng một document hợp đồng không có `uses_laundry` rồi đọc qua API → `False`.
  - `test_inactive_laundry_service_adds_no_line`: tắt dịch vụ `laundry` của tòa, hợp đồng tick → không có dòng.
  - `test_final_invoice_prorates_laundry`: hóa đơn cuối của hợp đồng tick, `ratio` 15/30 → `amount == 50_000`, `unit_price == 100_000`.
  - `test_service_applies_rules`: bảng chân trị của `service_applies` cho EV (0 và 2 xe), `laundry` (tick và không), một dịch vụ khác luôn `True`.

- [ ] **Step 2: Run to verify they fail** — `cd backend && .venv/bin/pytest tests/test_laundry.py -q`. Expected: FAIL (thiếu hằng, thiếu field).

- [ ] **Step 3: Implement** theo Interfaces. Dòng mặc định `laundry` thêm vào `DEFAULT_SERVICES` cùng khuôn các dòng cố định khác. Trong `build_lines`, thay điều kiện bỏ dòng PER_EV hiện có bằng `service_applies(...)` (hành vi xe điện không đổi) và bỏ qua dịch vụ cố định không áp dụng. Đọc cờ từ hợp đồng bằng `bool(contract.get(Field.USES_LAUNDRY, False))`. Ghi chú vào `domain-invariants.md`: máy giặt tính theo cờ hợp đồng, giá từ bảng giá tòa, chỉ ảnh hưởng hóa đơn tính sau.

- [ ] **Step 4: Run tests** — `.venv/bin/pytest -q` toàn bộ backend, cộng `.venv/bin/ruff check .` và `.venv/bin/mypy app tests scripts`. Expected: PASS.

- [ ] **Step 5: Commit** — `git add` các file đã nêu rồi commit "Thêm cờ máy giặt chung ở hợp đồng và dịch vụ laundry vào bảng giá, hóa đơn chỉ tính khi tick".

---

### Task 2: Backend — bảng giá cho khách thuê và dòng máy giặt ở hợp đồng Word

**Depends on:** Task 1.

**Files:**
- Modify: `backend/app/services/service_setting.py` (hàm `for_contract`)
- Modify: `backend/app/schemas/service.py` (thêm `TenantServiceSchema`)
- Modify: `backend/app/api/v1/tenant.py` (route `GET Route.TENANT_SERVICES`)
- Modify: `backend/app/services/contract_document.py` (`_extra_services` dùng `service_applies`)
- Test: `backend/tests/test_tenant_services.py` (mới), bổ sung vào `backend/tests/test_contract_document.py`

**Interfaces:**
- Consumes: `service_applies`, `Route.TENANT_SERVICES`, `Field.USES_LAUNDRY`, hợp đồng có `uses_laundry` (Task 1).
- Produces:
  - `class TenantServiceSchema(BaseModel)`: `code: str`, `name: str`, `unit_price: float`, `unit: str`, `category: str`.
  - `ServiceSettingService.for_contract(self, building_id: str, *, electric_vehicles: int, uses_laundry: bool) -> list[TenantServiceSchema]`: dịch vụ đang bật của tòa, lọc bằng `service_applies`, sắp theo `ServiceCategory.ALL` rồi theo tên.
  - `GET /api/v1/tenant/services` → `PageResponse[TenantServiceSchema]`, `meta.total` bằng số dòng trả về, `TenantDep`, hợp đồng và tòa lấy từ `user.contract_id`.

- [ ] **Step 1: Write the failing tests:**
  - `test_tenant_sees_services_that_apply`: khách hợp đồng không tick, không xe điện → danh sách có điện, nước, internet, vệ sinh, an ninh; **không** có `ev_charging`, **không** có `laundry`.
  - `test_tenant_sees_laundry_when_ticked_and_ev_when_has_vehicle`: tick + `electric_vehicles=1` → có cả `laundry` (100.000, `room`) và `ev_charging`.
  - `test_tenant_sees_updated_price`: sửa giá điện của tòa trong Cài đặt chung → API trả giá mới.
  - `test_tenant_does_not_see_other_building_prices`: hai tòa có giá điện khác nhau, khách của tòa B thấy giá tòa B.
  - `test_inactive_service_hidden`: tắt `internet` → không còn trong danh sách.
  - `test_tenant_services_auth`: không token → 401; token nhân viên → 403; khách không có `contract_id` → 404 với `ErrorMessage.TENANT_NO_CONTRACT`.
  - Trong `test_contract_document.py`: `test_laundry_line_in_word_only_when_ticked` — hợp đồng tick có đoạn `● Phí máy giặt chung: 100.000 VNĐ/phòng/tháng;` trong 5.1, hợp đồng không tick thì `_added_lines` không có dòng đó.

- [ ] **Step 2: Run to verify they fail** — `.venv/bin/pytest tests/test_tenant_services.py tests/test_contract_document.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement** theo Interfaces. Route mỏng như `my_overview`: lấy hợp đồng bằng `contract_service.get`, gọi `service_setting_service.for_contract(contract.building_id, ...)`. `building_id` của hợp đồng có thể `None` ở dữ liệu rất cũ: trả danh sách rỗng. Trong `contract_document._extra_services`, nhận thêm hợp đồng và bỏ qua dòng không áp dụng bằng `service_applies` (EV vẫn nằm trong `_TEMPLATE_SERVICES` nên không thêm trùng).

- [ ] **Step 4: Run tests** — toàn bộ backend + ruff + mypy. Expected: PASS.

- [ ] **Step 5: Commit** — "Thêm API bảng giá dịch vụ cho khách thuê, dòng máy giặt ở hợp đồng Word chỉ in khi hợp đồng tick".

---

### Task 3: Frontend — ô tick ở CMS và bảng giá ở hồ sơ khách

**Can run in parallel with Tasks 1 and 2** (tests stub `fetch`; the shapes it relies on are fixed by the Interfaces of Tasks 1 and 2).

**Files:**
- Modify: `frontend/src/constants/api.ts` (`tenantServices: '/tenant/services'`), `frontend/src/constants/strings.ts`
- Modify: `frontend/src/types/models.ts` (`Contract.uses_laundry: boolean`, `ContractInput.uses_laundry?: boolean`, `TenantService`)
- Modify: `frontend/src/api/endpoints.ts` (`tenantApi.services`), `frontend/src/store/slices/tenantSlice.ts` (`services`, `fetchTenantServices`)
- Modify: `frontend/src/components/organisms/ContractManager.tsx` (ô tick), `frontend/src/components/organisms/TenantProfile.tsx` (bảng)
- Test: `ContractManager.test.tsx`, `TenantProfile.test.tsx`, `tenantSlice` test nếu slice đã có file test; cập nhật các fixture `Contract` hiện có (thêm `uses_laundry: false`)

**Interfaces:**
- Consumes: `GET /tenant/services` → `{ data: TenantService[], meta }` với `TenantService { code, name, unit_price, unit, category }`; hợp đồng có `uses_laundry: boolean`.
- Produces: `STRINGS.contract.usesLaundryLabel` ("Sử dụng máy giặt chung"), `STRINGS.tenant.servicesHeading` ("Bảng giá dịch vụ"), tiêu đề cột và thông báo trống.

- [ ] **Step 1: Write the failing tests:**
  - `ContractManager.test.tsx`: `sends uses_laundry true when the box is ticked` (mở form sửa hợp đồng chưa tick, tick, lưu → PATCH có `uses_laundry: true`); `ticks the box for a contract that uses the laundry and sends false when unticked`; form tạo mới mặc định không tick và gửi `uses_laundry: false`.
  - `TenantProfile.test.tsx`: `lists the services that apply, with price and unit` (stub `/tenant/me` và `/tenant/services`; bảng nằm trong mục "Hợp đồng của bạn", mỗi dòng có tên, `formatMoney(unit_price)`, `serviceUnitLabel(unit)`); `shows the empty message when none`; số cột tiêu đề (`columnheader`) khớp số `data-label`.
  - Slice: `fetchTenantServices` đổ danh sách vào state, lỗi ghi `error`.

- [ ] **Step 2: Run to verify they fail** — `cd frontend && npm test -- ContractManager TenantProfile`. Expected: FAIL.

- [ ] **Step 3: Implement** theo Interfaces. Ô tick đặt cạnh "Dùng xe điện" theo đúng khuôn `usesEv` (state riêng hoặc đọc thẳng từ `form.uses_laundry`; hợp đồng mới mặc định không tick; `toForm` đọc `contract.uses_laundry`). `TenantProfile` gọi `fetchTenantServices` cùng lúc với `fetchTenantOverview`; bảng đặt trong card "Hợp đồng của bạn", dưới lưới thông tin hợp đồng, markup `table-scroll table-cards` với `data-label`.

- [ ] **Step 4: Run tests** — `npm run typecheck && npm run lint && npm test`. Expected: PASS.

- [ ] **Step 5: Commit** — "Thêm ô tick máy giặt chung ở form hợp đồng và bảng giá dịch vụ ở hồ sơ khách thuê".
