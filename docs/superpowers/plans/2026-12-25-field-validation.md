# Validate ngày bắt đầu hợp đồng và chặn xóa bảng giá đang áp dụng — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Steps use checkbox (`- [ ]`).

**Goal:** Hợp đồng mới không có ngày bắt đầu trong quá khứ; dòng bảng giá đang áp dụng không xóa được.

**Architecture:** Kiểm tra nằm ở tầng service (backend là nơi chốt), frontend chỉ thêm `min` và khóa nút. Một cờ `allow_past_start` cho seed. Test đóng băng "hôm nay" qua fixture để không phụ thuộc ngày chạy.

**Tech Stack:** FastAPI, Motor, pytest; React 19, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-25-field-validation-design.md`

## Global Constraints
- Chuỗi hiển thị/lỗi vào `messages.py` / `strings.ts`; hằng vào `constants.py`; test assert vào hằng. Hai phía giữ đồng bộ.
- Lỗi ném `AppError` (không `HTTPException`); `BadRequestError` cho 400, `ConflictError` cho 409.
- Làm trên `develop` (`git branch --show-current` trước khi commit); commit tiếng Việt, kết thúc `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`; `make check` xanh; không push, không đụng `main`; không commit `ai/`, `logo.jpg`, `backend/.env.example`.
- **Sửa** hợp đồng không được kiểm ngày bắt đầu.

## Review Focus
- Sửa hợp đồng đang chạy (ngày bắt đầu ở quá khứ) vẫn thành công (Task 1).
- Ngày bắt đầu đúng hôm nay được chấp nhận; hôm qua bị 400 (Task 1).
- Seed vẫn chạy được với hợp đồng 120 ngày trước (Task 1).
- Tạm ngưng rồi xóa thành công; id không tồn tại vẫn 404 (Task 2).
- Xóa tòa vẫn xóa được bảng giá của nó dù đang bật (`delete_for_building` không đi qua kiểm tra, Task 2).

### Task 1: Ngày bắt đầu không ở quá khứ khi tạo hợp đồng

**Files:**
- Modify: `backend/app/core/messages.py` (`ErrorMessage`), `backend/app/common/periods.py` (hoặc module `common/` phù hợp), `backend/app/services/contract.py`, `backend/scripts/seed.py`, `backend/tests/conftest.py`, `.claude/rules/domain-invariants.md`
- Modify: `frontend/src/components/organisms/ContractManager.tsx`, `frontend/src/constants/strings.ts` (nếu cần chú thích), `frontend/src/components/organisms/ContractManager.test.tsx`
- Test: `backend/tests/test_contract_start_date.py`

**Interfaces:**
- Produces: `ErrorMessage.CONTRACT_START_IN_PAST`; `today_utc() -> date` trong `app/common/`; `ContractService.create(payload: ContractCreate, *, allow_past_start: bool = False) -> ContractSchema`.

- [ ] **Step 1: Test thất bại** (`test_contract_start_date.py`, fixture đặt lại `today_utc` về giá trị thật hoặc một ngày cố định biết trước bằng `monkeypatch`): `test_start_date_yesterday_is_rejected` (400, `error.message == CONTRACT_START_IN_PAST`, phòng vẫn `available`); `test_start_date_today_is_accepted`; `test_editing_a_running_contract_ignores_the_start_date` (tạo hợp đồng, dời "hôm nay" đi 60 ngày, `PATCH` đổi SĐT → 200); `test_seed_style_backdated_create_is_allowed` (gọi `contract_service.create(..., allow_past_start=True)` với ngày cũ → thành công).
- [ ] **Step 2: Chạy** `.venv/bin/pytest tests/test_contract_start_date.py -q` — FAIL.
- [ ] **Step 3: Implement** helper `today_utc`, chuỗi lỗi, và kiểm tra ở đầu `create` (trước mọi lần ghi, sau `get_document` để phòng sai vẫn 404): `start_date.date() < today_utc()` và không `allow_past_start` → `BadRequestError`. `seed.py` truyền `allow_past_start=True`. `conftest.py` thêm autouse fixture đóng băng `today_utc` (nơi `contract.py` import nó) về 2020-01-01.
- [ ] **Step 4: Chạy** toàn bộ `.venv/bin/pytest -q` — Expected: PASS (test cũ giữ ngày 2026 nhờ fixture).
- [ ] **Step 5: Frontend.** Ô `start_date` thêm `min={todayInput()}` chỉ khi đang tạo mới (không có hợp đồng đang sửa); dùng `todayInput()` từ `utils/format` thay `TODAY()` (UTC) cho giá trị mặc định lúc tạo. Test: ô có `min` hôm nay ở chế độ tạo, không có `min` ở chế độ sửa (đóng băng giờ bằng `vi.useFakeTimers`/`setSystemTime`).
- [ ] **Step 6: Tài liệu:** thêm một dòng vào `domain-invariants.md`: tạo hợp đồng từ chối ngày bắt đầu trước hôm nay (400), sửa hợp đồng không kiểm; seed nhập lùi bằng `allow_past_start`.
- [ ] **Step 7: `make check`** từ gốc — Expected: exit 0. Commit đúng file: "Chặn ngày bắt đầu hợp đồng ở quá khứ khi tạo mới".

### Task 2: Không xóa được dòng bảng giá đang áp dụng

**Files:**
- Modify: `backend/app/core/messages.py`, `backend/app/services/service_setting.py` (`delete`), `frontend/src/components/organisms/ServiceManager.tsx`, `frontend/src/constants/strings.ts`, `.claude/rules/domain-invariants.md`
- Test: `backend/tests/test_service_delete.py`, `frontend/src/components/organisms/ServiceManager.test.tsx` (tạo nếu chưa có)

**Interfaces:**
- Produces: `ErrorMessage.SERVICE_ACTIVE_CANNOT_DELETE`; `STRINGS.service.deleteBlockedHint`.

- [ ] **Step 1: Test thất bại:** `test_active_service_cannot_be_deleted` (409, dòng còn nguyên); `test_inactive_service_can_be_deleted` (PATCH `active=false` rồi DELETE → 204, `GET` không còn); `test_unknown_service_is_404`; `test_deleting_a_building_removes_its_active_prices` (xóa tòa trống có bảng giá đang bật → không còn dòng giá của tòa đó).
- [ ] **Step 2: Chạy** `.venv/bin/pytest tests/test_service_delete.py -q` — FAIL.
- [ ] **Step 3: Implement** trong `ServiceSettingService.delete`: đọc dòng (404 nếu thiếu), `active` thì `ConflictError`, ngược lại xóa như cũ. Không đổi `delete_for_building`.
- [ ] **Step 4: Frontend:** nút Xóa `disabled` khi `service.active`, kèm gợi ý `deleteBlockedHint` (cạnh nút hoặc `title`); test: dòng đang áp dụng có nút Xóa bị khóa, dòng tạm ngưng thì bấm gọi DELETE. Dùng `vi.stubGlobal('fetch', ...)` với envelope thật.
- [ ] **Step 5: Tài liệu** một dòng trong `domain-invariants.md`: dòng giá đang áp dụng không xóa được (409), phải tạm ngưng trước; xóa tòa vẫn xóa cả bảng giá.
- [ ] **Step 6: `make check`** — exit 0. Commit: "Chặn xóa dòng bảng giá đang áp dụng, phải tạm ngưng trước".

## Self-review
- Spec: ngày bắt đầu (Task 1), xóa bảng giá (Task 2). Rà các trường còn lại cố ý ngoài phạm vi.
- Tên nhất quán: `today_utc`, `allow_past_start`, `CONTRACT_START_IN_PAST`, `SERVICE_ACTIVE_CANNOT_DELETE`.
