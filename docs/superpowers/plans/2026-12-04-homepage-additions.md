# Bổ sung trang chủ Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thêm lịch xem phòng vào form giữ chỗ, bản đồ Google Maps, tiện ích thang máy và bảng giá dịch vụ công khai trên trang chủ.

**Architecture:** Backend thêm hai trường tùy chọn vào lead và một endpoint công khai trả giá dịch vụ đang bật. Frontend thêm hai ô ngày/giờ vào `ContactForm`, một molecule `MapEmbed`, một chip tiện ích và một organism `PricingSection` đọc từ `publicSlice`.

**Tech Stack:** FastAPI + Motor + Pydantic (pytest qua TestClient), React 19 + Redux Toolkit + TypeScript (Vitest), một file CSS `index.css`.

**Spec:** `docs/superpowers/specs/2026-12-04-homepage-additions-design.md`

## Global Constraints

- Không hardcode chuỗi: BE vào `app/core/constants.py` / `messages.py`; FE chữ vào `constants/strings.ts`, đường dẫn endpoint vào `constants/api.ts`, anchor/URL cơ sở vào `constants/config.ts`. Test assert vào hằng số.
- Hai phía đồng bộ: route mới có ở cả `constants.py` (`Route`) và `api.ts`.
- Endpoint công khai chỉ nằm trong `api/v1/public.py`; danh sách phải bị chặn (dùng `Pagination.GRID_SIZE`), trả envelope `PageResponse`.
- Lỗi dùng `AppError`, không `HTTPException`. Truy cập Mongo qua `get_collection(Collection.X)` lúc gọi, field qua `Field`.
- Bảng nhiều cột: `<div className="table-scroll table-cards">`, mỗi `<td>` dữ liệu có `data-label` đúng tiêu đề cột.
- Design system: chỉ token sẵn có, không màu mới, bo góc bằng `--radius-*`, số/tiền dùng class `num` (`--font-mono`); chuyển động mới chỉ thêm vào block `prefers-reduced-motion` có sẵn.
- Chống double-click: nút gửi truyền `loading`. Chỉ organism chạm Redux.
- Nhánh `feat/homepage-additions` từ `develop`; commit tiếng Việt, không tiền tố Conventional Commits; `make check` trước commit code. Không merge vào `main`.
- Khung giờ xem phòng: `08:00`–`20:00`. `visit_date` dạng `YYYY-MM-DD`, `visit_time` dạng `HH:MM`.

## Review Focus

- Giờ mà không có ngày bị từ chối (422); ngày mà không có giờ được chấp nhận. (test Task 1)
- Giờ ngoài `08:00–20:00` hoặc sai định dạng (`25:99`, `8h`) bị từ chối. (test Task 1)
- Lead cũ trong database không có hai trường mới vẫn đọc được, không lỗi ở CMS. (test Task 1)
- Dịch vụ đã tắt (`active: false`) không bao giờ lộ ra endpoint công khai, và response không chứa `id`/`code`. (test Task 2)
- Địa chỉ có ký tự đặc biệt (`/`, `,`, dấu tiếng Việt) được mã hóa đúng trong URL bản đồ. (test Task 4)
- Không có dịch vụ nào đang bật: mục giá hiện trạng thái rỗng, không bảng trống. (test Task 5)

---

### Task 1: Lead có lịch xem phòng (backend)

**Files:**
- Modify: `backend/app/core/constants.py` (thêm `Field.VISIT_DATE`, `Field.VISIT_TIME`; `Limits.VISIT_TIME_MIN`/`VISIT_TIME_MAX` = `"08:00"`/`"20:00"`)
- Modify: `backend/app/core/messages.py` (`ErrorMessage.LEAD_VISIT_INVALID`)
- Modify: `backend/app/schemas/lead.py` (`LeadCreate`, `LeadSchema`)
- Modify: `.claude/rules/domain-invariants.md` (một gạch đầu dòng: lịch xem phòng là yêu cầu, không chốt)
- Test: `backend/tests/test_public_dashboard.py`

**Interfaces:**
- Produces: `LeadCreate.visit_date: str | None`, `LeadCreate.visit_time: str | None`; `LeadSchema.visit_date: str | None = None`, `LeadSchema.visit_time: str | None = None`. Service không đổi vì `create` đã `model_dump()` cả payload.

- [ ] **Step 1: Viết test thất bại** trong `test_public_dashboard.py` (dùng `client`, `auth`, `API`, `Route.PUBLIC_LEADS`, `Route.LEADS`):
  - `test_lead_keeps_the_requested_visit_slot`: POST với `visit_date="2026-12-20"`, `visit_time="09:30"` → 201; GET `Route.LEADS` có `data[0]["visit_date"] == "2026-12-20"` và `visit_time == "09:30"`.
  - `test_lead_visit_time_needs_a_date`: chỉ `visit_time="09:30"` → 422.
  - `test_lead_accepts_a_date_without_a_time`: chỉ `visit_date` → 201.
  - `test_lead_visit_time_outside_opening_hours_is_rejected`: parametrize `"07:59"`, `"20:01"`, `"25:99"`, `"8h"` (kèm `visit_date` hợp lệ) → 422.
  - `test_lead_visit_date_must_be_a_real_date`: `"2026-13-40"` và `"20/12/2026"` → 422.
  - `test_old_lead_without_visit_fields_still_lists`: chèn trực tiếp document lead không có hai field bằng `get_collection(Collection.LEADS)` qua cùng cơ chế mà test hiện có dùng để chèn dữ liệu (đọc `conftest.py` để chọn đúng cách), rồi GET `Route.LEADS` → 200 và `visit_date is None`.
- [ ] **Step 2: Chạy** `cd backend && .venv/bin/pytest tests/test_public_dashboard.py -q -k "visit or lead"` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** hằng số, thông báo, và trong `LeadCreate`: hai field tùy chọn kèm `field_validator`/`model_validator`. Ngày hợp lệ khi `datetime.strptime(value, "%Y-%m-%d")` không lỗi; giờ hợp lệ khi khớp `HH:MM` thật và nằm trong `[Limits.VISIT_TIME_MIN, Limits.VISIT_TIME_MAX]` (so sánh chuỗi `HH:MM` là đủ). `model_validator(mode="after")`: có `visit_time` mà không có `visit_date` thì `ValueError`. Lỗi dùng `ErrorMessage.LEAD_VISIT_INVALID`. Format `"%Y-%m-%d"` đặt thành hằng trong `constants.py`.
- [ ] **Step 4: Chạy lại** pytest như Step 2 — Expected: PASS; rồi `.venv/bin/ruff check . --fix && .venv/bin/mypy app tests scripts` sạch.
- [ ] **Step 5: Ghi rule** vào `domain-invariants.md`: lịch xem phòng trên lead chỉ là yêu cầu, tư vấn viên xác nhận lại, không chống trùng giờ.
- [ ] **Step 6: Commit** `git add` các file trên; message: "Thêm ngày giờ muốn xem phòng vào yêu cầu giữ chỗ, kiểm định dạng và khung giờ mở cửa".

### Task 2: Endpoint công khai giá dịch vụ

**Files:**
- Modify: `backend/app/core/constants.py` (`Route.PUBLIC_SERVICES = "/public/services"`)
- Modify: `backend/app/schemas/service.py` (thêm `PublicServiceSchema`)
- Modify: `backend/app/services/service_setting.py` (thêm `list_public`)
- Modify: `backend/app/api/v1/public.py` (route mới)
- Test: `backend/tests/test_public_dashboard.py`

**Interfaces:**
- Produces: `PublicServiceSchema(name: str, unit_price: float, unit: str, category: str)`; `ServiceSettingService.list_public(limit: int) -> list[PublicServiceSchema]` (chỉ `active: True`, sắp theo `category` rồi `name`); `GET /api/v1/public/services` → `PageResponse[PublicServiceSchema]`.

- [ ] **Step 1: Viết test thất bại** trong `test_public_dashboard.py`:
  - `test_public_services_list_only_active_prices`: tạo hai dịch vụ qua `POST Route.SERVICES` (có `auth`), một `active=True` và một `active=False`; GET `Route.PUBLIC_SERVICES` **không** header → 200, chỉ có dịch vụ đang bật theo `name`.
  - `test_public_services_hide_internal_fields`: mỗi phần tử có đúng tập key `{"name","unit_price","unit","category"}` (không `id`, `code`, `created_at`).
  - `test_public_services_needs_no_token_but_admin_list_does`: `GET Route.SERVICES` không token → 401 (đảm bảo không lỡ mở route cũ).
- [ ] **Step 2: Chạy** `.venv/bin/pytest tests/test_public_dashboard.py -q -k public_services` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** schema, `list_public` (query `{Field.ACTIVE...}` — dùng đúng hằng nếu có, nếu chỉ có literal `"active"` ở `active_map` thì theo mẫu hiện có, không dọn lẻ), route trong `public.py` dùng `Pagination.GRID_SIZE` như `public_rooms`, `meta.total = len(rows)`.
- [ ] **Step 4: Chạy lại** pytest, `ruff`, `mypy` — Expected: sạch.
- [ ] **Step 5: Commit** các file trên; message: "Thêm endpoint công khai bảng giá dịch vụ, chỉ trả dịch vụ đang bật".

### Task 3: Frontend — lịch xem phòng trong form và CMS

**Files:**
- Modify: `frontend/src/types/models.ts` (`Lead` và `LeadInput` thêm `visit_date`, `visit_time`)
- Modify: `frontend/src/constants/strings.ts` (trong `lead`: `visitDateLabel`, `visitTimeLabel`, `visitLabel`, `visitHint`; ví dụ `visitHint` nhắc khung 8:00–20:00)
- Modify: `frontend/src/constants/config.ts` (`VISIT_TIME_MIN = '08:00'`, `VISIT_TIME_MAX = '20:00'`)
- Modify: `frontend/src/components/organisms/ContactForm.tsx`
- Modify: `frontend/src/components/organisms/LeadManager.tsx` (cột "Lịch xem phòng", có `data-label`)
- Test: `ContactForm.test.tsx`, và test của `LeadManager` nếu đã có (nếu chưa, thêm `LeadManager.test.tsx` theo mẫu `HouseholdPanel.test.tsx`)

**Interfaces:**
- Consumes: `LeadInput` gửi `visit_date: string | null`, `visit_time: string | null` (chuỗi rỗng đổi thành `null`).
- Produces: không.

- [ ] **Step 1: Viết test thất bại** trong `ContactForm.test.tsx`:
  - `it('sends the chosen visit date and time')`: nhập tên, SĐT, gõ ngày bằng `screen.getByLabelText(STRINGS.lead.visitDateLabel)` (`type="date"`) và giờ `getByLabelText(STRINGS.lead.visitTimeLabel)` (`type="time"`); sau submit, `JSON.parse(fetchMock.mock.calls[0][1].body)` có `visit_date` và `visit_time` đúng.
  - `it('sends null when no visit slot is chosen')`: body có `visit_date: null`, `visit_time: null`.
  - `it('does not offer past dates')`: ô ngày có `min` bằng ngày hôm nay (`new Date().toISOString().slice(0,10)`); ô giờ có `min`/`max` bằng `VISIT_TIME_MIN`/`VISIT_TIME_MAX`.
  - `it('disables the time field until a date is chosen')`: giờ `disabled` khi chưa có ngày.
  - `LeadManager`: lead có `visit_date`/`visit_time` hiện cả hai trong ô `data-label` = `STRINGS.lead.visitLabel`; lead cũ (`null`) hiện `STRINGS.common.unknown`.
- [ ] **Step 2: Chạy** `cd frontend && npm test -- ContactForm LeadManager` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** state `visit_date`/`visit_time` trong `EMPTY` của `ContactForm`; hai `FormField` (`type="date"`, `type="time"`) đặt trong một `<div className="field-row">` giữa email và lời nhắn; `visitHint` hiện dưới dạng chữ nhỏ muted có sẵn (dùng atom `Text` nếu có, không thêm class mới nếu tái dùng được). Đổi `''` thành `null` khi gửi như `email`. Cột ở `LeadManager` hiển thị `formatDate`-style gộp ngày giờ, rỗng thì `STRINGS.common.unknown`.
- [ ] **Step 4: Chạy lại** `npm test`, `npm run typecheck`, `npm run lint` — Expected: sạch. Kiểm test đối chiếu `columnheader` với `data-label` của LeadManager (nếu có) vẫn xanh.
- [ ] **Step 5: Commit** các file trên; message: "Form giữ chỗ có ô chọn ngày giờ xem phòng, CMS hiện lịch xem".

### Task 4: Bản đồ Google Maps

**Files:**
- Modify: `frontend/src/constants/config.ts` (`MAPS_EMBED_BASE`, `MAPS_SEARCH_BASE`)
- Create: `frontend/src/utils/maps.ts` (`mapsEmbedUrl(address: string): string`, `mapsSearchUrl(address: string): string`) và `maps.test.ts`
- Create: `frontend/src/components/molecules/MapEmbed.tsx`, `MapEmbed.test.tsx`; export trong `molecules/index.ts`
- Modify: `frontend/src/constants/strings.ts` (`home.mapTitle`, `home.mapOpenLink`)
- Modify: `frontend/src/components/organisms/ContactForm.tsx` (đặt `<MapEmbed address={STRINGS.home.contactAddress} />` trong `<aside className="contact-info">`)
- Modify: `frontend/src/index.css` (`.map-embed`)

**Interfaces:**
- Produces: `mapsEmbedUrl`/`mapsSearchUrl` — cả hai dùng `encodeURIComponent(address)`; `MapEmbed({ address }: { address: string })`.

- [ ] **Step 1: Viết test thất bại**:
  - `maps.test.ts`: với `address = 'Ngõ 8/75 Phú Đô, Từ Liêm, Hà Nội'`, `mapsEmbedUrl(address)` bắt đầu bằng `MAPS_EMBED_BASE` và chứa `encodeURIComponent(address)`; không chứa dấu cách hay dấu phẩy trần sau phần cơ sở; `mapsSearchUrl` tương tự với `MAPS_SEARCH_BASE`.
  - `MapEmbed.test.tsx`: có `iframe` với `title` = `STRINGS.home.mapTitle`, `src` = `mapsEmbedUrl(address)`, `loading="lazy"`; có link `STRINGS.home.mapOpenLink` với `href` = `mapsSearchUrl(address)`, `target="_blank"`, `rel` chứa `noopener`.
- [ ] **Step 2: Chạy** `npm test -- maps MapEmbed` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** util, molecule thuần props (không Redux) và CSS: khung bo `--radius-lg`, bóng `--shadow-md`, `aspect-ratio` hợp lý, iframe rộng 100%, không viền cứng (theo `design-system`). Ghi `referrerPolicy="no-referrer-when-downgrade"` cho iframe.
- [ ] **Step 4: Chạy** `npm test && npm run typecheck && npm run lint` — Expected: sạch. Kiểm tay (`make dev-web`, mở `/`): bản đồ hiện đúng vị trí ở khối liên hệ, link mở tab mới, ≤640px không tràn ngang.
- [ ] **Step 5: Commit** các file trên; message: "Thêm bản đồ Google Maps và link chỉ đường ở khối liên hệ".

### Task 5: Thang máy và bảng giá dịch vụ công khai

**Files:**
- Modify: `frontend/src/components/atoms/Icon.tsx` (path `elevator`, cùng nét với bộ có sẵn)
- Modify: `frontend/src/components/organisms/AmenitiesSection.tsx` (chip `extraElevator` thêm vào `EXTRAS`)
- Modify: `frontend/src/constants/api.ts` (`publicServices: '/public/services'`), `frontend/src/api/endpoints.ts` (`publicApi.services`), `frontend/src/types/models.ts` (`PublicService`)
- Modify: `frontend/src/store/slices/publicSlice.ts` (`services: PublicService[]`, thunk `fetchPublicServices`)
- Modify: `frontend/src/constants/config.ts` (`PRICING_ANCHOR = 'pricing'`), `frontend/src/constants/strings.ts` (`home.extraElevator: 'Thang máy'`, `home.pricingHeading`, `pricingBody`, `pricingEmpty`, `pricingNameLabel`, `pricingPriceLabel`, `pricingUnitLabel`)
- Create: `frontend/src/components/organisms/PricingSection.tsx`, `PricingSection.test.tsx`; export trong `organisms/index.ts`
- Modify: `frontend/src/pages/HomePage.tsx` (render `<PricingSection />` sau `<AmenitiesSection />`)
- Test: `AmenitiesSection` (tạo `AmenitiesSection.test.tsx` nếu chưa có)

**Interfaces:**
- Consumes: `GET /public/services` từ Task 2 → `{data: PublicService[], meta}`; `PublicService = { name: string; unit_price: number; unit: string; category: string }`; `serviceUnitLabel(value)` và `formatMoney(amount)` có sẵn.
- Produces: `fetchPublicServices` thunk; `state[SLICE.publicSite].services`.

- [ ] **Step 1: Viết test thất bại**:
  - `AmenitiesSection.test.tsx`: có chip với text `STRINGS.home.extraElevator`.
  - `PricingSection.test.tsx` (`renderWithStore`, `vi.stubGlobal('fetch', ...)` trả envelope thật `{ data: [...], meta }`): hiện mỗi dịch vụ với tên, `formatMoney(unit_price)` và `serviceUnitLabel(unit)`; mỗi `<td>` dữ liệu có `data-label` bằng đúng tiêu đề cột (đối chiếu `columnheader`); danh sách rỗng thì hiện `STRINGS.home.pricingEmpty` và không có `table`.
  - `publicSlice`: `fetchPublicServices.fulfilled` lưu `services`.
- [ ] **Step 2: Chạy** `npm test -- AmenitiesSection PricingSection publicSlice` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** icon, chip, endpoint, type, thunk (`state.services`), và `PricingSection`: `useEffect` dispatch `fetchPublicServices` một lần, `site-section` với `id={PRICING_ANCHOR}`, bảng `table-scroll table-cards`, số tiền class `num`. Không hiển thị `category` trên bảng nhưng dùng để nhóm: dịch vụ tính theo chỉ số (`SERVICE_CATEGORY.metered`) lên trước.
- [ ] **Step 4: Chạy** `npm test && npm run typecheck && npm run lint` rồi `make check` ở gốc repo — Expected: toàn bộ xanh.
- [ ] **Step 5: Kiểm tay** (`make dev-api`, `make dev-web`, mở `/`): có chip Thang máy; mục giá hiện đủ dịch vụ đang bật và đúng đơn vị; tắt một dịch vụ trong CMS rồi tải lại thì nó biến mất; ≤860px bảng thành card.
- [ ] **Step 6: Commit** các file trên; message: "Thêm tiện ích thang máy và mục bảng giá dịch vụ công khai trên trang chủ".
