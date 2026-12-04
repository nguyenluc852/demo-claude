# Hai tòa nhà và phí xe điện Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Quản lý hai tòa nhà tách riêng (phòng, hợp đồng, chỉ số, hóa đơn, doanh thu, bảng giá) và tính phí xe điện theo hợp đồng.

**Architecture:** Collection `buildings`; `building_id` nằm trên phòng, dịch vụ và được chép sang hợp đồng, kỳ chỉ số, hóa đơn lúc tạo. Mọi truy vấn CMS nhận `building_id` tùy chọn. Hóa đơn lấy giá theo tòa của phòng; phí xe điện là một dòng cố định nhân `electric_vehicles` của hợp đồng. Frontend có một slice chọn tòa, các slice hiện có đọc nó để lọc.

**Tech Stack:** FastAPI + Motor + Pydantic (pytest qua TestClient), React 19 + Redux Toolkit + TypeScript (Vitest), một file CSS `index.css`.

**Spec:** `docs/superpowers/specs/2026-12-04-buildings-ev-design.md`

## Global Constraints

- Không hardcode chuỗi (rule `no-hardcoded-strings`): tên field vào `Field`, route vào `Route`/`api.ts`, chữ vào `messages.py`/`strings.ts`. Hai phía `constants.py` và `api.ts`/`config.ts` đồng bộ trong cùng thay đổi. Test assert vào hằng số.
- Route mới dưới `/api/v1`; danh sách có `PaginationDep` hoặc `Pagination.GRID_SIZE`; lỗi dùng `AppError`; mọi route CMS khai báo `StaffDep`/`AdminDep`.
- Mongo: `get_collection(Collection.X)` lúc gọi; index mới/đổi index đặt trong `connect()` của `app/db/mongo.py`.
- Tiền làm tròn bằng `to_vnd()` ngay chỗ sinh ra. Hóa đơn đã phát hành không bao giờ đổi vì sửa giá hay số xe điện (rule `domain-invariants`).
- Ký hợp đồng vẫn làm đúng ba việc (hợp đồng, phòng `occupied`, tài khoản khách); không thêm lỗi mới vào đường gửi email best-effort.
- Frontend: chỉ organism chạm Redux; nút gửi truyền `loading`; bảng `table-cards` + `data-label`; không màu mới; số/tiền class `num`.
- Nhánh `feat/buildings-ev` từ `develop`; commit tiếng Việt, không tiền tố Conventional Commits; `make check` trước commit code; không push/merge `main`.
- Giá trị xe điện: `Limits.EV_MAX = 20`; dịch vụ mặc định `ServiceCode.EV_CHARGING = "ev_charging"`, tên "Phí xe điện", đơn giá `100000.0`, đơn vị `ServiceUnit.PER_EV = "ev"`, loại `fixed`.

## Review Focus

- Hai phòng cùng số ở hai tòa khác nhau tạo được; cùng số trong một tòa bị từ chối (409). (test Task 2)
- Hóa đơn tòa A dùng giá của tòa A dù tòa B có giá khác cho cùng mã dịch vụ. (test Task 3)
- Chạy migration hai lần không tạo thêm tòa và không đổi dữ liệu đã gán. (test Task 1)
- Hợp đồng `electric_vehicles = 0` không có dòng phí xe điện; sửa số xe sau khi hóa đơn đã phát hành không đổi hóa đơn đó. (test Task 4)
- Dashboard tòa A không cộng doanh thu, nợ, số phòng của tòa B; không truyền `building_id` thì vẫn cộng cả hai. (test Task 5)
- Đổi tòa ở ô chọn thì danh sách đang hiện được tải lại, không giữ dữ liệu tòa cũ. (test Task 6)

---

### Task 1: Tòa nhà và migration (backend)

**Files:**
- Modify: `backend/app/core/constants.py` (`Collection.BUILDINGS`, `Route.BUILDINGS`, `Route.BUILDING_DETAIL`, `Tag.BUILDINGS`, `Field.BUILDING_ID`, `Field.NAME`, `Field.ADDRESS`, `QueryParam.BUILDING_ID = "building_id"`, `Business.DEFAULT_BUILDING_NAME = "Tòa 1"`)
- Modify: `backend/app/core/messages.py` (`ErrorMessage.BUILDING_NOT_FOUND`, `BUILDING_HAS_ROOMS`)
- Create: `backend/app/schemas/building.py` (`BuildingCreate`, `BuildingUpdate`, `BuildingSchema`), `backend/app/services/building.py` (`building_service`), `backend/app/api/v1/buildings.py`
- Modify: `backend/app/api/v1/router.py`, `backend/app/main.py` (gọi migration trong lifespan sau `connect()`), `backend/app/db/mongo.py` (index)
- Test: `backend/tests/test_buildings.py`; `backend/tests/conftest.py` (đưa `buildings` vào danh sách collection được dọn)

**Interfaces:**
- Produces: `BuildingSchema(id, name, address, created_at)`; `building_service.list() -> list[BuildingSchema]` (bị chặn bởi `Pagination.GRID_SIZE`), `get(id)`, `create`, `update`, `delete` (từ chối 409 nếu còn phòng); `building_service.ensure_default() -> str` (trả id tòa mặc định, tạo nếu chưa có tòa nào và gán `building_id` cho mọi phòng/dịch vụ/hợp đồng/kỳ chỉ số/hóa đơn thiếu); `GET /api/v1/buildings` (`StaffDep`), `POST/PUT/DELETE` (`AdminDep`).

- [ ] **Step 1: Viết test thất bại** `test_buildings.py` (fixtures `client`, `auth`, và fixture admin nếu có; đọc `conftest.py` để biết cách lấy token admin so với staff):
  - `test_staff_can_list_but_not_create_buildings`: staff GET → 200; staff POST → 403; admin POST → 201 và xuất hiện trong list.
  - `test_buildings_need_a_token`: GET không token → 401.
  - `test_cannot_delete_a_building_that_still_has_rooms`: tạo tòa, chèn một phòng có `building_id` của nó qua `get_collection(Collection.ROOMS)`, DELETE → 409 với `ErrorMessage.BUILDING_HAS_ROOMS`.
  - `test_ensure_default_creates_one_building_and_adopts_old_records`: chèn phòng, dịch vụ, hợp đồng, hóa đơn không có `building_id`; gọi `building_service.ensure_default()` (trong test async dùng cơ chế sẵn có của dự án cho Motor, như các test hiện có đang làm) → có đúng một tòa tên `Business.DEFAULT_BUILDING_NAME`, mọi bản ghi trên đều có `building_id` bằng id đó.
  - `test_ensure_default_is_idempotent`: gọi hai lần → vẫn một tòa; bản ghi đã gán tòa khác không bị đổi.
- [ ] **Step 2: Chạy** `cd backend && .venv/bin/pytest tests/test_buildings.py -q` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như Interfaces. `ensure_default`: nếu `buildings` rỗng thì chèn tòa mặc định; dùng `update_many({building_id: {"$exists": False}}, {"$set": ...})` cho từng collection. `mongo.connect()`: bỏ index unique cũ `room_number_1` trên `rooms` và `code_1` trên `services` nếu tồn tại (bắt lỗi "index not found"), tạo `(building_id, room_number)` unique và `(building_id, code)` unique; thứ tự trong lifespan: `connect()` → `ensure_default()` → `ensure_defaults()` của dịch vụ (Task 3 sửa cho theo tòa).
- [ ] **Step 4: Chạy lại** pytest, `ruff check . --fix`, `mypy app tests scripts` — Expected: sạch.
- [ ] **Step 5: Commit** các file trên; message: "Thêm collection tòa nhà, API quản lý tòa và migration gán dữ liệu cũ vào tòa mặc định".

### Task 2: Phạm vi tòa cho phòng, hợp đồng, chỉ số, hóa đơn (backend)

**Files:**
- Modify: `backend/app/schemas/room.py` (`building_id` vào `RoomBase`/`RoomUpdate`/`RoomSchema`; `PublicRoomSchema.building_name: str`), `backend/app/services/room.py`, `backend/app/api/v1/rooms.py`
- Modify: `backend/app/services/contract.py`, `backend/app/api/v1/contracts.py` (chép `building_id` từ phòng khi tạo; lọc danh sách)
- Modify: `backend/app/services/meter.py`, `backend/app/api/v1/meters.py` (lọc lưới; chép khi lưu kỳ)
- Modify: `backend/app/services/invoice.py`, `backend/app/api/v1/invoices.py` (chép khi xuất; lọc danh sách)
- Modify: `backend/scripts/seed.py` (hai tòa, phòng ở cả hai; vẫn chạy lại được và vẫn không gọi `send()`)
- Modify: `backend/tests/factories.py` (`create_room` nhận `building_id`; thêm `create_building`)
- Test: `backend/tests/test_rooms.py`, `test_contracts.py`, `test_meters_invoices.py`

**Interfaces:**
- Consumes: `building_service` từ Task 1.
- Produces: `RoomSchema.building_id: str`; `room_service.list/grid(..., building_id: str | None = None)`; các endpoint danh sách nhận `?building_id=`; hợp đồng/kỳ chỉ số/hóa đơn mới luôn có `building_id` của phòng; `create_building(client, auth, name="Toa A") -> dict[str, Any]` trong factories.

- [ ] **Step 1: Viết test thất bại**:
  - `test_same_room_number_in_two_buildings_is_allowed`: tạo hai tòa, phòng "101" ở mỗi tòa → 201 cả hai; phòng "101" thứ hai trong cùng một tòa → 409.
  - `test_room_creation_needs_an_existing_building`: `building_id` không tồn tại → 404 (`BUILDING_NOT_FOUND`).
  - `test_room_list_and_grid_filter_by_building`: `?building_id=` chỉ trả phòng tòa đó; bỏ tham số thì trả cả hai.
  - `test_room_building_cannot_change_once_it_had_a_contract`: tạo hợp đồng cho phòng rồi PUT đổi `building_id` → 409.
  - `test_contract_meter_and_invoice_carry_the_rooms_building`: ký hợp đồng, lưu đủ chỉ số → hợp đồng, kỳ chỉ số, hóa đơn đều có `building_id` của phòng (đọc qua `get_collection`).
  - `test_contract_meter_and_invoice_lists_filter_by_building`: dữ liệu ở hai tòa; mỗi danh sách chỉ trả đúng tòa khi có tham số.
  - `test_public_rooms_show_the_building_name`.
- [ ] **Step 2: Chạy** `.venv/bin/pytest tests/test_rooms.py tests/test_contracts.py tests/test_meters_invoices.py -q` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như Interfaces. Các test cũ đang tạo phòng không có tòa: cập nhật `factories.create_room` để tự tạo/dùng một tòa mặc định khi không truyền `building_id`, giữ test cũ xanh. `seed.py`: tạo hai tòa ("Tòa A", "Tòa B") bằng `find_one_and_update` theo tên, chia 8 phòng hiện có về hai tòa, giữ nguyên hành vi idempotent đã ghi trong `CLAUDE.md`.
- [ ] **Step 4: Chạy lại** pytest toàn bộ backend, `ruff`, `mypy` — Expected: sạch.
- [ ] **Step 5: Commit**; message: "Gắn phòng vào tòa nhà, chép tòa sang hợp đồng, chỉ số, hóa đơn và lọc danh sách theo tòa".

### Task 3: Bảng giá theo tòa và hóa đơn tính theo giá của tòa (backend)

**Files:**
- Modify: `backend/app/schemas/service.py` (`building_id` vào `ServiceBase`/`ServiceSchema`; `PublicServiceSchema.building_name: str`), `backend/app/services/service_setting.py`, `backend/app/api/v1/services.py`, `backend/app/api/v1/public.py`
- Modify: `backend/app/services/invoice.py` (`build_lines(..., building_id: str)` dùng giá của tòa)
- Test: `backend/tests/test_meters_invoices.py`, `backend/tests/test_public_dashboard.py`

**Interfaces:**
- Consumes: `building_service` (Task 1), `building_id` trên phòng/hóa đơn (Task 2).
- Produces: `service_setting_service.ensure_defaults()` seed bảng giá mặc định cho **từng** tòa; `service_setting_service.active_map(building_id: str)`; `service_setting_service.list(offset, limit, building_id: str | None)`; `GET /services?building_id=`; `GET /public/services` trả mỗi dòng kèm `building_name`, sắp theo tên tòa rồi `ServiceCategory.ALL` rồi tên.

- [ ] **Step 1: Viết test thất bại**:
  - `test_service_code_is_unique_per_building_not_globally`: cùng `code` ở hai tòa → 201 cả hai; trùng trong một tòa → 409.
  - `test_invoice_uses_the_price_of_the_rooms_building`: tòa A điện 3.500, tòa B điện 4.000; cùng mức dùng điện → hóa đơn mỗi tòa khác nhau đúng theo giá tòa mình.
  - `test_new_building_gets_the_default_price_list`: tạo tòa mới (admin) → `GET /services?building_id=` có đủ bảng giá mặc định (điện, nước, internet, an ninh, vệ sinh, xe điện).
  - `test_public_services_are_labelled_with_their_building`: mỗi dòng có `building_name`, không lộ `building_id`.
  - Cập nhật test công khai hiện có cho khớp tập key mới `{"building_name","name","unit_price","unit","category"}`.
- [ ] **Step 2: Chạy** `.venv/bin/pytest -q -k "service or invoice or public"` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như Interfaces. `building_service.create` gọi `service_setting_service.ensure_defaults(building_id)` sau khi tạo tòa (để tòa mới có giá ngay); `ensure_defaults()` không đối số lặp qua mọi tòa. `invoice.build_lines` nhận `building_id` thay vì đọc bảng giá chung; `upsert_for_period` lấy `building_id` từ phòng.
- [ ] **Step 4: Chạy lại** pytest toàn bộ, `ruff`, `mypy` — Expected: sạch.
- [ ] **Step 5: Commit**; message: "Bảng giá dịch vụ theo từng tòa, hóa đơn tính theo giá của tòa chứa phòng".

### Task 4: Xe điện trên hợp đồng và hóa đơn (backend)

**Files:**
- Modify: `backend/app/core/constants.py` (`ServiceUnit.PER_EV`, thêm vào `ServiceUnit.ALL`; `ServiceCode.EV_CHARGING`; `Limits.EV_MAX`; `Field.ELECTRIC_VEHICLES`)
- Modify: `backend/app/schemas/contract.py` (`electric_vehicles: int = Field(default=0, ge=0, le=Limits.EV_MAX)` ở `ContractBase`, tùy chọn ở `ContractUpdate`, có trong schema đọc), `backend/app/services/contract.py`
- Modify: `backend/app/services/service_setting.py` (thêm dịch vụ mặc định xe điện vào `DEFAULT_SERVICES`), `backend/app/services/invoice.py` (`_fixed_quantity` nhận số xe điện)
- Modify: `.claude/rules/domain-invariants.md` (một gạch đầu dòng về phí xe điện)
- Test: `backend/tests/test_contracts.py`, `backend/tests/test_meters_invoices.py`

**Interfaces:**
- Consumes: Task 3 (`build_lines` theo tòa).
- Produces: `build_lines(electric_usage, water_usage, occupants, electric_vehicles: int, meters, building_id: str)`; `_fixed_quantity(unit: str, occupants: int, electric_vehicles: int) -> float` (đơn vị `ev` trả `float(electric_vehicles)`); dòng hóa đơn có `quantity == 0` bị bỏ qua cho đơn vị `ev`.

- [ ] **Step 1: Viết test thất bại**:
  - `test_contract_defaults_to_no_electric_vehicles`: tạo hợp đồng không nêu → `electric_vehicles == 0`.
  - `test_contract_rejects_negative_or_excessive_electric_vehicles`: `-1` và `Limits.EV_MAX + 1` → 422.
  - `test_invoice_charges_per_electric_vehicle`: hợp đồng `electric_vehicles=2`, giá xe điện 100.000 → có dòng `ev_charging` với `quantity == 2`, `amount == 200000`, và tổng hóa đơn cộng dòng này.
  - `test_invoice_has_no_ev_line_without_electric_vehicles`: `electric_vehicles=0` → không có dòng `ev_charging`.
  - `test_changing_electric_vehicles_does_not_rewrite_an_issued_invoice`: phát hành hóa đơn, sửa hợp đồng thành 3 xe → hóa đơn cũ giữ nguyên; kỳ mới dùng 3.
  - `test_tenant_cannot_change_electric_vehicles`: các route tự phục vụ của khách không nhận field này (khách không có endpoint sửa hợp đồng; xác nhận bằng việc không có route nào trong `tenant.py`/`household.py` ghi `electric_vehicles`).
- [ ] **Step 2: Chạy** `.venv/bin/pytest -q -k "electric or ev_"` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như Interfaces; thay đổi `electric_vehicles` đi qua `contract_service.update` như `occupants` (không đụng `resident_count`). Bảng giá mặc định xe điện thêm vào `DEFAULT_SERVICES` nên `ensure_defaults` bù cho cả các tòa đã có (dùng `$setOnInsert`).
- [ ] **Step 4: Chạy lại** pytest toàn bộ, `ruff`, `mypy` — Expected: sạch.
- [ ] **Step 5: Commit**; message: "Hợp đồng có số xe điện, hóa đơn tính phí xe điện theo số xe".

### Task 5: Dashboard theo tòa (backend)

**Files:**
- Modify: `backend/app/services/dashboard.py`, `backend/app/api/v1/dashboard.py`, `backend/app/schemas/dashboard.py` (nếu cần)
- Test: `backend/tests/test_public_dashboard.py`

**Interfaces:**
- Consumes: `building_id` trên phòng và hóa đơn (Task 2).
- Produces: `dashboard_service.summary(building_id: str | None = None)` và `.revenue(months, building_id: str | None = None)`; `GET /dashboard/summary?building_id=`, `GET /dashboard/revenue?building_id=`.

- [ ] **Step 1: Viết test thất bại**:
  - `test_summary_counts_only_the_chosen_building`: phòng/hợp đồng/hóa đơn ở hai tòa; `?building_id=A` đếm phòng, hợp đồng, hóa đơn chưa thanh toán, doanh thu tháng chỉ của A.
  - `test_summary_without_a_building_adds_both`: không tham số → tổng cả hai tòa, bằng tổng hai lần lọc.
  - `test_revenue_series_filters_by_building`: chuỗi doanh thu tòa A không chứa hóa đơn tòa B.
- [ ] **Step 2: Chạy** `.venv/bin/pytest tests/test_public_dashboard.py -q -k "summary or revenue"` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** thêm điều kiện `building_id` vào mọi truy vấn của `summary`/`revenue` (phòng và hóa đơn lọc trực tiếp; hợp đồng lọc theo `building_id` đã chép ở Task 2).
- [ ] **Step 4: Chạy lại** pytest toàn bộ, `ruff`, `mypy`, rồi `make check` ở gốc — Expected: sạch.
- [ ] **Step 5: Commit**; message: "Dashboard đếm và cộng doanh thu theo tòa nhà đang chọn".

### Task 6: Frontend — nền tảng chọn tòa

**Files:**
- Modify: `frontend/src/constants/api.ts` (`buildings`), `config.ts` (`SLICE.buildings`, `QUERY_PARAM.buildingId`, khóa lưu trình duyệt `STORAGE_KEY.building`), `strings.ts` (`buildings.*`: nhãn ô chọn, "Tất cả các tòa", tiêu đề, tên/địa chỉ)
- Modify: `frontend/src/types/models.ts` (`Building`, `building_id` trên `Room`/`Contract`/`ServicePrice`/`Invoice`, `building_name` trên `PublicRoom`/`PublicService`, `electric_vehicles` trên `Contract`/`ContractInput`), `frontend/src/api/endpoints.ts` (`buildingsApi.list/create/update/remove`; các `list`/`summary`/`revenue`/`grid` nhận `buildingId?: string`)
- Create: `frontend/src/store/slices/buildingsSlice.ts` (+ `buildingsSlice.test.ts`), `frontend/src/components/molecules/BuildingSwitcher.tsx` (+ test)
- Modify: `frontend/src/store/index.ts`, `frontend/src/components/organisms/AdminSidebar.tsx` (đặt `BuildingSwitcher`), các slice `rooms`, `contracts`, `meters`, `invoices`, `services`, `dashboard` (thunk đọc `buildingId` từ `state.buildings.selectedId`)
- Test: các test slice hiện có và `AdminSidebar.test.tsx`

**Interfaces:**
- Consumes: API backend Task 1–5.
- Produces: `state.buildings = { entities: Building[]; selectedId: string | null; status: RequestStatus; error: string | null }` (`null` = tất cả); `selectBuilding(id: string | null)` action (lưu vào `localStorage` trong try/catch, đọc lại khi khởi tạo); `fetchBuildings` thunk; `BuildingSwitcher()` là molecule thuần props `{ buildings, value, onChange }`, organism `AdminSidebar` nối với store.

- [ ] **Step 1: Viết test thất bại**:
  - `buildingsSlice.test.ts`: `fetchBuildings.fulfilled` lưu danh sách; `selectBuilding('b1')` đặt `selectedId`; trạng thái lưu hỏng (`localStorage` ném lỗi) vẫn khởi tạo được với `selectedId = null`.
  - `BuildingSwitcher.test.tsx`: có tùy chọn "Tất cả các tòa" (`STRINGS.buildings.all`) và mỗi tòa theo tên; đổi giá trị gọi `onChange` với id hoặc `null`.
  - Slice dữ liệu (ví dụ `roomsSlice`): khi `selectedId = 'b1'` thì lời gọi fetch có `?building_id=b1`; khi `null` thì không có tham số (stub `fetch`, assert vào URL dựng từ `QUERY_PARAM.buildingId`).
  - `AdminSidebar.test.tsx`: đổi tòa ở ô chọn làm dispatch tải lại danh sách đang hiện (kiểm tra `fetch` được gọi lại với tham số mới).
- [ ] **Step 2: Chạy** `cd frontend && npm test -- buildings BuildingSwitcher AdminSidebar roomsSlice` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như Interfaces. Các trang CMS đã `useEffect` dispatch fetch lúc mount: thêm `selectedId` vào mảng phụ thuộc của effect để đổi tòa thì tải lại. Dashboard cũng truyền `buildingId`.
- [ ] **Step 4: Chạy** `npm test && npm run typecheck && npm run lint` — Expected: sạch.
- [ ] **Step 5: Commit**; message: "Thêm ô chọn tòa nhà ở CMS, mọi danh sách và dashboard tải lại theo tòa đang chọn".

### Task 7: Frontend — màn hình theo tòa, xe điện, trang chủ

**Files:**
- Modify: `frontend/src/components/organisms/RoomManager.tsx` (form phòng có ô chọn tòa, bắt buộc; bảng có cột "Tòa" khi đang xem tất cả; khóa ô tòa của phòng đã có hợp đồng nếu backend trả 409 thì hiện thông báo)
- Create: `frontend/src/components/organisms/BuildingManager.tsx` (+ test) và trang/route quản lý tòa cho admin (`ROUTE_PATH.adminBuildings`, mục trong `AdminSidebar` chỉ hiện với `USER_ROLE.admin`)
- Modify: `frontend/src/components/organisms/ServiceManager.tsx` (thêm dịch vụ vào tòa đang chọn; khi đang xem "tất cả" thì yêu cầu chọn tòa trước khi thêm), `ContractManager.tsx` (ô tích "Dùng xe điện" và ô số xe `electric_vehicles`; bỏ tích thì gửi 0), `utils/labels.ts` + `strings.ts` (`serviceUnit.perEv: 'xe/tháng'`)
- Modify: `frontend/src/components/organisms/RoomShowcase.tsx` (hiện tên tòa), `PricingSection.tsx` (nhóm theo `building_name`, mỗi nhóm một tiêu đề)
- Test: `ContractManager.test.tsx`, `RoomShowcase.test.tsx`, `PricingSection.test.tsx`, test của `RoomManager`/`ServiceManager` nếu đã có

**Interfaces:**
- Consumes: slice `buildings` (Task 6), `ContractInput.electric_vehicles: number`, `PublicService.building_name`, `PublicRoom.building_name`.

- [ ] **Step 1: Viết test thất bại**:
  - `ContractManager`: bỏ tích "Dùng xe điện" thì ô số xe bị khóa và gửi `electric_vehicles: 0`; tích và nhập 2 thì gửi `2`; số âm hoặc lớn hơn `EV_MAX` (hằng `config.ts`) bị chặn bằng `min`/`max`.
  - `RoomShowcase`: mỗi phòng hiện `building_name`.
  - `PricingSection`: dịch vụ của hai tòa hiện thành hai nhóm có tiêu đề là tên tòa; mỗi bảng `data-label` khớp `columnheader`; đơn vị `ev` hiện đúng nhãn `STRINGS.serviceUnit.perEv`.
  - `BuildingManager`: thêm tòa gửi đúng body; nút có `loading` khi đang gửi; nhân viên (không phải admin) không thấy nút thêm/xóa.
  - `RoomManager`: tạo phòng gửi `building_id` của ô chọn.
- [ ] **Step 2: Chạy** `npm test -- ContractManager RoomShowcase PricingSection BuildingManager RoomManager` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** như trên; chữ vào `strings.ts`; không màu mới.
- [ ] **Step 4: Chạy** `npm test && npm run typecheck && npm run lint` rồi `make check` ở gốc — Expected: toàn bộ xanh.
- [ ] **Step 5: Kiểm tay** (`docker compose up -d`, chạy `docker exec demo-claude-backend-1 python -m scripts.seed` với `SEED_ADMIN_*`): ô chọn tòa đổi được; phòng "101" tạo được ở cả hai tòa; hóa đơn tòa A và B dùng giá khác nhau; hợp đồng có xe điện ra dòng "Phí xe điện" đúng số xe; trang chủ nhóm giá theo tòa.
- [ ] **Step 6: Commit**; message: "Màn hình quản lý tòa, ô xe điện trên hợp đồng, trang chủ hiện tòa và nhóm giá theo tòa".
