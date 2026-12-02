# Người ở cùng và xe máy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Quản lý người ở cùng và xe máy theo hợp đồng, cho cả nhân viên (CMS) và khách thuê (cổng khách thuê).

**Architecture:** Hai collection `residents` và `vehicles` (có `contract_id`), một `HouseholdService` dùng chung cho hai nhóm route (nhân viên `/contracts/{id}/…`, khách `/tenant/…`). Hạn mức `occupants − 1` được giữ bằng bộ đếm `resident_count` trên hợp đồng, tăng bằng một lệnh cập nhật có điều kiện. Frontend: một organism `HouseholdPanel` dùng ở hai nơi.

**Tech Stack:** FastAPI + Motor + Pydantic (Python 3.11, mypy strict), React 19 + Redux Toolkit + TypeScript, pytest, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-02-residents-vehicles-design.md`

## Global Constraints

- `no-hardcoded-strings`: route/collection/field/giới hạn trong `backend/app/core/constants.py`, thông báo trong `backend/app/core/messages.py`; frontend: `constants/api.ts` (khớp route backend trong cùng thay đổi), `config.ts`, `strings.ts`. Test assert vào hằng số.
- `api-contract`: route dưới `/api/v1`; phản hồi `{data}`, `{data, meta}`, `{error}`; ném `AppError` (`NotFoundError`, `ConflictError`, `BadRequestError`, `ForbiddenError`), không bao giờ `HTTPException`. Danh sách dùng `PaginationDep`.
- `backend-layers`: router mỏng, logic trong service, kiểu chặt (`mypy` strict), service dùng `get_collection(Collection.X)` tại thời điểm gọi, id sai trả 404 qua `to_object_id`.
- `mongodb-access`: index mới thêm vào `_ensure_indexes` trong `app/db/mongo.py` cùng thay đổi.
- `auth-and-roles`: route CMS dùng `StaffDep`, route khách dùng `TenantDep`; khách chỉ chạm hợp đồng `user.contract_id`, không bao giờ nhận id hợp đồng từ client.
- `domain-invariants` (xem spec mục "Quy tắc nghiệp vụ"): hạn mức `occupants − 1`; hạ `occupants` thấp hơn `người ở cùng + 1` bị từ chối; chỉ nhân viên đổi `occupants`; khách chỉ sửa khi hợp đồng đang hiệu lực (`active`/`expiring`/`overdue` theo `derive_status`); xóa hợp đồng xóa người và xe trước; biển số duy nhất toàn nhà (chuẩn hóa chữ hoa, bỏ khoảng trắng/`.`/`-`, 4–15 ký tự chữ-số), trùng → 409; chủ xe là `owner_resident_id` hoặc `null` (người đứng tên); xóa người đang là chủ xe → 409. Tiền vẫn theo con số `occupants`.
- Frontend: atomic design, chỉ organism chạm Redux; mọi nút gửi request dùng `<Button loading>` (`async-ui-state`), danh sách dùng `table-cards` + `data-label` (`design-system`); chỉ token màu có sẵn; `erasableSyntaxOnly` (không `enum`).
- Nhánh `feat/residents-vehicles` từ `develop`; commit tiếng Việt, không tiền tố Conventional Commits; chạy `make check` trước khi commit code; kết thúc bằng cập nhật `.claude/rules/domain-invariants.md` và đoạn "cổng khách thuê chỉ đọc" trong `CLAUDE.md`.

## Review Focus

- Hai yêu cầu thêm người cùng lúc khi chỉ còn 1 chỗ: đúng 1 thành công (Task 1).
- Khách thuê A không đọc/sửa/xóa được người và xe của hợp đồng B, kể cả đoán id (Task 3).
- Khách thuê gửi `occupants` hoặc `contract_id` trong body vẫn không đổi được gì (Task 3).
- Hợp đồng đã chấm dứt: khách bị chặn ghi, nhân viên vẫn xóa xe để giải phóng biển số (Task 3).
- Biển số `29a1 123.45`, `29A1-12345` và `29A112345` là cùng một xe (Task 1).
- Hợp đồng cũ chưa có `resident_count` vẫn hoạt động, coi là 0 (Task 1, 2).

---

### Task 1: Dữ liệu, schema và `HouseholdService`

**Files:**
- Modify: `backend/app/core/constants.py` (`Collection.RESIDENTS`, `Collection.VEHICLES`; `Field.CONTRACT_ID` đã có, thêm `Field.RESIDENT_COUNT`, `Field.OWNER_RESIDENT_ID`, `Field.PLATE`; `Limits.PLATE_MIN=4`, `Limits.PLATE_MAX=15`; `Route.CONTRACT_RESIDENTS/…_DETAIL`, `Route.CONTRACT_VEHICLES/…_DETAIL`, `Route.TENANT_RESIDENTS/…_DETAIL`, `Route.TENANT_VEHICLES/…_DETAIL`)
- Modify: `backend/app/core/messages.py` (`ErrorMessage.RESIDENT_NOT_FOUND`, `VEHICLE_NOT_FOUND`, `RESIDENT_LIMIT_REACHED`, `PLATE_TAKEN`, `RESIDENT_OWNS_VEHICLE`, `OWNER_NOT_IN_CONTRACT`, `OCCUPANTS_BELOW_RESIDENTS`, `CONTRACT_NOT_EDITABLE`)
- Create: `backend/app/common/plates.py` (`normalize_plate(raw: str) -> str`), `backend/app/schemas/household.py`, `backend/app/services/household.py`
- Modify: `backend/app/db/mongo.py` (index `contract_id` trên cả hai collection; unique trên `vehicles.plate`)
- Modify: `backend/tests/conftest.py` (`_MANAGED_COLLECTIONS` thêm hai collection mới)
- Test: `backend/tests/test_household.py`

**Interfaces:**
- Produces: `ResidentInput(full_name, id_card, phone | None)`, `ResidentUpdate` (mọi field tùy chọn), `ResidentSchema(id, contract_id, full_name, id_card, phone, created_at)`; `VehicleInput(plate, owner_resident_id: str | None)`, `VehicleUpdate`, `VehicleSchema(id, contract_id, plate, owner_resident_id, created_at)`.
- Produces: `class HouseholdService` với `async def list_residents(contract_id: str, offset: int, limit: int) -> tuple[list[ResidentSchema], int]`, `add_resident(contract_id: str, payload: ResidentInput) -> ResidentSchema`, `update_resident(contract_id: str, resident_id: str, payload: ResidentUpdate) -> ResidentSchema`, `delete_resident(contract_id: str, resident_id: str) -> None`, và bốn hàm tương ứng cho vehicle (`list_vehicles`, `add_vehicle`, `update_vehicle`, `delete_vehicle`); singleton `household_service`. Mọi hàm kiểm tra bản ghi thuộc đúng `contract_id` (khác hợp đồng → `NotFoundError`).

- [ ] **Step 1: Viết test thất bại** trong `test_household.py` (dùng `create_room`, `create_contract` từ `tests/factories.py`, gọi trực tiếp `household_service` bằng `asyncio`/`anyio` theo cách các test service hiện có; nếu chưa có route thì test service):
  - `test_add_resident_within_cap_and_reject_beyond`: hợp đồng `occupants=2` thêm 1 người OK, người thứ hai `ConflictError(ErrorMessage.RESIDENT_LIMIT_REACHED)`.
  - `test_concurrent_adds_never_exceed_cap`: `occupants=2`, chạy 5 lần `add_resident` đồng thời bằng `asyncio.gather(..., return_exceptions=True)` → đúng 1 thành công, 4 `ConflictError`, `resident_count == 1`.
  - `test_delete_resident_frees_a_slot`: thêm, xóa, thêm lại thành công.
  - `test_legacy_contract_without_counter_counts_as_zero`: `unset` field `resident_count` trực tiếp qua `mongo_database` rồi thêm người vẫn được.
  - `test_plate_is_normalized_and_unique_building_wide`: `29a1 123.45` rồi `29A1-12345` (hợp đồng khác) → `ConflictError(ErrorMessage.PLATE_TAKEN)`.
  - `test_plate_length_and_charset_validation`: `"AB"` và `"29A1/123"` bị `ValidationError` ở schema.
  - `test_vehicle_owner_must_belong_to_same_contract`: owner là resident của hợp đồng khác → lỗi `OWNER_NOT_IN_CONTRACT`; `owner_resident_id=None` hợp lệ.
  - `test_cannot_delete_resident_who_owns_a_vehicle`: `ConflictError(ErrorMessage.RESIDENT_OWNS_VEHICLE)`.
  - `test_record_of_another_contract_is_not_found`: sửa/xóa resident bằng `contract_id` khác → `NotFoundError`.
- [ ] **Step 2: Chạy** `cd backend && .venv/bin/pytest tests/test_household.py -q` — Expected: FAIL (module chưa có).
- [ ] **Step 3: Cài đặt** các hằng số, thông báo, `normalize_plate` (chữ hoa, bỏ khoảng trắng `.` `-`), schema (field có giới hạn trong `Field(...)`, biển số validate sau chuẩn hóa), index, và `HouseholdService`. Hạn mức: một lệnh `update_one` trên `contracts` với bộ lọc `{_id, $expr: {$lt: [{$ifNull: ["$resident_count", 0]}, {$subtract: ["$occupants", 1]}]}}` và `$inc resident_count`; không khớp → `ConflictError`; chèn resident lỗi thì giảm bộ đếm lại; xóa resident giảm bộ đếm. Trùng biển số bắt `DuplicateKeyError` → `ConflictError(PLATE_TAKEN)`.
- [ ] **Step 4: Chạy lại** `.venv/bin/pytest tests/test_household.py -q && .venv/bin/ruff check . && .venv/bin/mypy app tests scripts` — Expected: PASS, sạch.
- [ ] **Step 5: Commit**: "Thêm dữ liệu và service người ở cùng, xe máy với hạn mức theo occupants".

### Task 2: Ràng buộc trên hợp đồng (hạ `occupants`, xóa hợp đồng)

**Files:**
- Modify: `backend/app/services/contract.py` (`update`, `delete`)
- Test: `backend/tests/test_contracts.py` (thêm case)

**Interfaces:**
- Consumes: `household_service` và `Field.RESIDENT_COUNT` từ Task 1.
- Produces: `contract_service.update` ném `BadRequestError(ErrorMessage.OCCUPANTS_BELOW_RESIDENTS)` khi `occupants < resident_count + 1`; `contract_service.delete` xóa vehicles rồi residents rồi hợp đồng.

- [ ] **Step 1: Viết test thất bại** trong `test_contracts.py`:
  - `test_lowering_occupants_below_residents_is_rejected` (qua `PATCH` hợp đồng; response lỗi có `ErrorCode.BAD_REQUEST` và message hằng số).
  - `test_lowering_occupants_to_exactly_fit_is_allowed`.
  - `test_deleting_a_contract_removes_its_residents_and_vehicles` (kiểm trong `mongo_database`).
  - `test_terminating_a_contract_keeps_its_residents_and_vehicles`.
- [ ] **Step 2: Chạy** `.venv/bin/pytest tests/test_contracts.py -k "occupants or residents" -q` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** guard trong `update` (đọc `resident_count` với mặc định 0; chặn bằng cập nhật có điều kiện để không đua với việc thêm người) và cascade trong `delete`.
- [ ] **Step 4: Chạy** `.venv/bin/pytest -q && .venv/bin/mypy app tests scripts` — Expected: toàn bộ PASS.
- [ ] **Step 5: Commit**: "Chặn hạ occupants thấp hơn số người đã khai và xóa kèm người, xe khi xóa hợp đồng".

### Task 3: Route cho nhân viên và khách thuê

**Files:**
- Create: `backend/app/api/v1/household.py` (router nhân viên và router khách, hoặc thêm vào `contracts.py`/`tenant.py` — builder chọn theo độ dài file)
- Modify: `backend/app/api/v1/router.py` (đăng ký nếu tạo file mới), `backend/app/core/constants.py` (`Tag`)
- Test: `backend/tests/test_household_api.py`

**Interfaces:**
- Consumes: `household_service` (Task 1).
- Produces: nhân viên: `GET|POST /contracts/{contract_id}/residents`, `PATCH|DELETE /contracts/{contract_id}/residents/{resident_id}`, tương tự `/vehicles`. Khách: `GET|POST /tenant/residents`, `PATCH|DELETE /tenant/residents/{resident_id}`, tương tự `/tenant/vehicles`. Khách chỉ ghi khi `derive_status` của hợp đồng thuộc nhóm hiệu lực, ngược lại `ForbiddenError(ErrorMessage.CONTRACT_NOT_EDITABLE)`; nhân viên không bị ràng buộc này.

- [ ] **Step 1: Viết test thất bại** (cần helper đăng nhập khách: tạo hợp đồng qua `create_contract`, đặt `email_verified` true qua `mongo_database`, `POST /auth/login` bằng email + SĐT, như `test_contracts.py` đã làm):
  - `test_staff_can_crud_residents_and_vehicles_for_any_contract`.
  - `test_tenant_manages_only_own_household` và `test_tenant_cannot_touch_another_contracts_records` (đoán id của hợp đồng B → 404).
  - `test_tenant_body_cannot_change_occupants_or_contract` (gửi `occupants`, `contract_id` thừa trong body: bỏ qua/422, `occupants` không đổi).
  - `test_tenant_blocked_on_terminated_contract_but_staff_can_delete_vehicle`.
  - `test_anonymous_and_wrong_role_are_rejected` (không token → 401; tenant gọi route nhân viên → 403; staff gọi `/tenant/…` → 403).
  - `test_lists_are_paginated_with_meta`.
- [ ] **Step 2: Chạy** `.venv/bin/pytest tests/test_household_api.py -q` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** router mỏng (validate, ủy quyền, bọc `DataResponse`/`PageResponse`), đăng ký trong `router.py`; khách lấy hợp đồng bằng `_contract_id(user.contract_id)` giống `tenant.py` (không có hợp đồng → 404 `TENANT_NO_CONTRACT`).
- [ ] **Step 4: Chạy** `make check` — Expected: lint, typecheck và toàn bộ test xanh.
- [ ] **Step 5: Commit**: "Thêm route người ở cùng và xe máy cho nhân viên và khách thuê".

### Task 4: Frontend — hợp đồng API, slice, kiểu dữ liệu

**Files:**
- Modify: `frontend/src/constants/api.ts` (route khớp Task 1–3), `frontend/src/constants/strings.ts` (chuỗi cho khối người ở cùng/xe, thông báo lỗi), `frontend/src/types/models.ts` (`Resident`, `ResidentInput`, `Vehicle`, `VehicleInput`), `frontend/src/api/endpoints.ts` (`householdApi`)
- Create: `frontend/src/store/slices/householdSlice.ts`; đăng ký trong store và `src/test/utils.tsx` (`SLICE.household`, thêm vào `constants/config.ts`)
- Test: `frontend/src/store/slices/householdSlice.test.ts`

**Interfaces:**
- Produces: `householdApi.{listResidents,addResident,updateResident,removeResident,listVehicles,addVehicle,updateVehicle,removeVehicle}(scope: HouseholdScope, ...)` với `type HouseholdScope = { kind: 'staff'; contractId: string } | { kind: 'tenant' }`; thunk cùng tên; state có `residents`, `vehicles`, `submitting`, `pendingIds: string[]`, `error`.

- [ ] **Step 1: Viết test thất bại** `householdSlice.test.ts` (stub `fetch` trả đúng envelope `{ data }`, `renderWithStore`/`makeStore`): tải danh sách theo phạm vi nhân viên gọi đúng đường dẫn nhân viên và theo phạm vi khách gọi `/tenant/…`; thêm thành công đưa bản ghi vào state; lỗi 409 từ API đặt `error` bằng message của envelope; xóa dùng `pendingIds` theo từng dòng, không khóa cả danh sách.
- [ ] **Step 2: Chạy** `cd frontend && npm test -- householdSlice` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** các file trên; đường dẫn phải khớp `Route` của backend.
- [ ] **Step 4: Chạy** `npm test && npm run typecheck && npm run lint` — Expected: xanh.
- [ ] **Step 5: Commit**: "Thêm tầng API và slice cho người ở cùng và xe máy".

### Task 5: Frontend — giao diện và tài liệu

**Files:**
- Create: `frontend/src/components/organisms/HouseholdPanel.tsx` (+ `.test.tsx`); export trong `organisms/index.ts`
- Modify: `frontend/src/components/organisms/ContractManager.tsx` (nhúng `HouseholdPanel` với `scope={{kind:'staff', contractId}}` trong màn sửa/chi tiết hợp đồng), `frontend/src/components/organisms/TenantProfile.tsx` (nhúng với `{kind:'tenant'}`), `frontend/src/index.css` (token có sẵn, mở rộng, không thêm màu)
- Modify: `.claude/rules/domain-invariants.md` (thêm các quy tắc ở Global Constraints), `CLAUDE.md` (cổng khách thuê không còn chỉ đọc hoàn toàn)

**Interfaces:**
- Consumes: slice và `HouseholdScope` từ Task 4.
- Produces: `HouseholdPanel({ scope, contractStatus, occupants }: HouseholdPanelProps)`: hai bảng `table-cards` (cột có `data-label`), hiện "còn N chỗ", nút thêm tắt khi hết chỗ hoặc (với `scope.kind === 'tenant'`) khi hợp đồng đã chấm dứt; mọi nút gửi dùng `<Button loading>`.

- [ ] **Step 1: Viết test thất bại** `HouseholdPanel.test.tsx` (stub `fetch` theo envelope): hiện đúng số chỗ còn lại (`occupants − 1 − số người`); nút thêm người bị vô hiệu khi hết chỗ; khách + hợp đồng chấm dứt thì không có nút ghi; danh sách `columnheader` khớp `data-label` của từng `td`; thêm một xe với biển số trùng hiện thông báo lỗi từ envelope; hai dòng xóa độc lập (xóa một dòng không khóa dòng kia).
- [ ] **Step 2: Chạy** `npm test -- HouseholdPanel` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** `HouseholdPanel`, nhúng vào hai nơi, CSS; cập nhật hai file tài liệu.
- [ ] **Step 4: Chạy** `make check` — Expected: xanh. Kiểm tay (`make dev-api`, `make dev-web`): nhân viên thêm người/xe trong màn hợp đồng; khách đăng nhập thấy và sửa ở `/tenant/profile`; hết chỗ thì nút thêm tắt; ≤860px bảng thành card.
- [ ] **Step 5: Commit**: "Thêm khối quản lý người ở cùng và xe máy ở CMS và cổng khách thuê".
