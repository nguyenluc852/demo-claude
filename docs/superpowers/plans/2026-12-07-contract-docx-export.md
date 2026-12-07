# In hợp đồng ra file Word Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nút "In hợp đồng" ở CMS tải về `.docx` sinh từ file mẫu của chủ trọ, chỉ điền vào chỗ chấm có dữ liệu.

**Architecture:** File mẫu nằm trong repo; một bộ điền làm việc trên `word/document.xml`, thay *đúng các đoạn chấm* bằng giá trị và giữ nguyên mọi thứ khác (zip entry khác copy nguyên byte). Service dựng danh sách ô (nhãn + thứ tự đoạn chấm → giá trị) từ hợp đồng, phòng, bảng giá tòa, người ở cùng và xe; route `GET /contracts/{id}/document` trả bytes.

**Tech Stack:** FastAPI, `zipfile` + `lxml`/`re` trên XML (không thêm python-docx vào runtime; python-docx chỉ cho test nếu đã có — nếu chưa có thì kiểm bằng `zipfile`), React 19.

**Spec:** `docs/superpowers/specs/2026-12-07-contract-docx-export-design.md`

## Global Constraints
- **Tuyệt đối không sửa format file mẫu**: mọi entry zip khác `word/document.xml` giữ nguyên byte; trong `document.xml` chỉ chữ trong `<w:t>` của các đoạn chấm được đổi, không đổi `<w:rPr>`, `<w:pPr>`, bảng, section.
- Chỗ nào hệ thống không có dữ liệu thì để nguyên chấm. Không bịa giá trị.
- Địa chỉ nhà trọ **sửa thẳng trong file mẫu** thành `Số nhà 1 ngách 75/8 Phú Đô, Từ Liêm, Hà Nội`, không phải hằng trong code. Cập nhật mẫu về sau = thay file, không sửa code: ô không tìm thấy nhãn thì bỏ qua, không lỗi.
- Không hardcode chuỗi (rule `no-hardcoded-strings`): route/tag/tên file/nhãn ô vào `core/constants.py`, `messages.py`; text UI vào `strings.ts`; `api.ts` khớp `constants.py`. Nhãn tìm trong mẫu (ví dụ "Giá thuê:") là dữ liệu khớp với file mẫu, đặt trong một bảng hằng ở một module (`DocxField`), không rải trong code.
- Route dưới `/api/v1`, `StaffDep`; lỗi là `AppError`; route trả bytes là ngoại lệ envelope, như PDF hóa đơn. Thêm câu ngoại lệ này vào `.claude/rules/api-contract.md`.
- Tiền định dạng `6.000.000`, ngày `dd/mm/yyyy`; số tiền bằng chữ tiếng Việt.
- Nút có `loading` chống bấm đúp (rule `async-ui-state`). Chạy `make check` trước khi coi là xong; commit tiếng Việt, kết thúc bằng dòng `Co-Authored-By`.

## Review Focus
1. Hợp đồng chưa khai xe hoặc người ở cùng: các dòng tương ứng giữ nguyên chấm, không in "None"/rỗng thừa.
2. Tên có ký tự `&`, `<`, `>` hoặc dấu tiếng Việt tổ hợp: XML vẫn hợp lệ, file mở được.
3. Số người ở cùng nhiều hơn 4 (mẫu chỉ có 4 dòng): chỉ điền 4 dòng đầu, không chèn thêm đoạn.
4. Hợp đồng ngắn hơn một tháng hoặc kết thúc không tròn tháng: số tháng làm tròn hợp lý (≥1), không 0.
5. File mẫu bị thay bằng bản thiếu một nhãn: bỏ qua ô đó, các ô còn lại vẫn điền; hợp đồng không tồn tại → 404; chưa đăng nhập → 401.

---

### Task 1: File mẫu, bộ điền XML, đổi địa chỉ trong mẫu

**Files:**
- Create: `backend/app/templates/contract_template.docx` (bản sao file `~/Downloads/HỢP ĐỒNG CHO THUÊ PHÒNG TRỌ.docx`, sau đó chỉ sửa chữ địa chỉ)
- Create: `backend/app/common/docx_fill.py`
- Test: `backend/tests/test_docx_fill.py`

**Interfaces:**
- Produces:
  - `class DocxTemplate` — `__init__(self, data: bytes)`; `fill(self, fields: Sequence[FieldFill]) -> bytes`.
  - `@dataclass(frozen=True) class FieldFill: anchor: str; values: tuple[str | None, ...]; occurrence: int = 0` — `anchor` là chuỗi chữ nằm trước chỗ chấm trong đoạn (khớp trên text ghép của cả đoạn); `occurrence` chọn đoạn thứ n khớp anchor; `values[i]` điền vào đoạn chấm thứ i sau anchor, `None` = để nguyên.
  - `DOT_SPAN`: một đoạn chấm là chuỗi liên tiếp ≥2 ký tự thuộc `{"…", "."}` (kể cả khoảng trắng xen giữa nằm trong các run liền nhau), ngăn cách bởi chữ khác (kể cả `/`).

- [ ] **Step 1: Failing tests** (`test_docx_fill.py`, dùng chính file mẫu): `test_untouched_parts_identical` — điền một ô, mọi entry zip ≠ `word/document.xml` giống mẫu từng byte, và `document.xml` sau khi *gỡ chữ trong `<w:t>`* của các đoạn đã điền thì XML giống mẫu; `test_fills_span_across_runs` — đoạn 3.1 có chấm bị cắt thành nhiều run (`'…' '….' '../…'`): điền `("6","01","01")` ra text đoạn đúng `…từ 01/01/…` và giữ nguyên `<w:rPr>` của run đầu; `test_none_keeps_dots`; `test_missing_anchor_is_skipped` (anchor lạ không lỗi, file giống mẫu); `test_escapes_xml` (giá trị `A & B <x>` → mở lại bằng `zipfile` + `ElementTree` không lỗi, text đúng); `test_output_is_valid_docx` (mở bằng `zipfile`, `ElementTree.fromstring(document.xml)`).
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_docx_fill.py -q` → FAIL (module chưa có).
- [ ] **Step 3: Implement** `docx_fill.py`: đọc zip, parse `document.xml` bằng `lxml.etree` nếu có sẵn trong venv (nếu không, `xml.etree` nhưng **phải** bảo toàn namespace prefix và khai báo gốc — nếu không giữ được từng byte ngoài `<w:t>` thì làm bằng regex trên chuỗi XML thô). Với mỗi `<w:p>`: ghép text các `<w:t>`, tìm anchor, tìm các đoạn chấm sau anchor, ánh xạ ký tự → (run, offset); giá trị ghi vào run chứa ký tự đầu của đoạn chấm, phần chấm ở các run khác của cùng đoạn bị cắt khỏi text của run đó (run rỗng giữ nguyên thẻ). Thêm `xml:space="preserve"` vào `<w:t>` đã sửa nếu thiếu và giá trị có khoảng trắng đầu/cuối. Ghi zip lại với cùng thứ tự entry, `ZIP_DEFLATED`, entry ≠ `document.xml` chép nguyên `ZipInfo` + bytes.
- [ ] **Step 4: Đổi địa chỉ trong mẫu (một lần)**: script tạm (không commit) mở bản sao mẫu, thay chữ: `9 ngách 8/11/36/89` (Điều 1) và `số nhà 9 ngách 8/11/36/89 Phú Đô` (Phụ lục 02) thành địa chỉ mới; điền địa chỉ mới vào chấm của dòng "tại số …" đầu hợp đồng và "Địa điểm: số nhà …" của Phụ lục 01 (bỏ chữ "số nhà" thừa nếu địa chỉ đã có "Số nhà"). Chỉ sửa chữ trong `<w:t>`. Thêm test `test_template_has_new_address` (có chuỗi `1 ngách 75/8 Phú Đô`, không còn `8/11/36/89`) và `test_template_only_text_changed_vs_original` bỏ qua nếu bản gốc không có trong môi trường.
- [ ] **Step 5: Run** test → PASS. **Step 6: Commit** `Thêm file mẫu hợp đồng và bộ điền chỗ chấm giữ nguyên định dạng`.

---

### Task 2: Đọc số tiền bằng chữ tiếng Việt

**Files:**
- Modify: `backend/app/common/money.py`
- Test: `backend/tests/test_money_words.py`

**Interfaces:**
- Produces: `def to_words_vi(amount: int) -> str` — đọc số nguyên ≥ 0 thành chữ, viết hoa chữ cái đầu, thêm hậu tố " đồng" **không** (để nơi gọi ghép), ví dụ `3500000` → `"Ba triệu năm trăm nghìn"`.

- [ ] **Step 1: Failing test** với các ca: `0`→"Không", `1_000_000`→"Một triệu", `3_500_000`→"Ba triệu năm trăm nghìn", `2_050_000`→"Hai triệu không trăm năm mươi nghìn", `1_005`→"Một nghìn không trăm lẻ năm", `21`→"Hai mươi mốt", `15`→"Mười lăm", `25`→"Hai mươi lăm", `101`→"Một trăm lẻ một", `1_000_000_000`→"Một tỷ".
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** `to_words_vi` (nhóm 3 chữ số, các quy tắc lẻ/mốt/lăm/mươi). **Step 4: Run** → PASS. **Step 5: Commit** `Thêm hàm đọc số tiền bằng chữ tiếng Việt`.

---

### Task 3: Service dựng dữ liệu và route tải file

**Files:**
- Create: `backend/app/services/contract_document.py`
- Modify: `backend/app/api/v1/contracts.py`, `backend/app/core/constants.py` (`Route.CONTRACT_DOCUMENT = "/contracts/{contract_id}/document"`, `MediaType.DOCX`, tên file mẫu, bảng nhãn `DocxField`), `backend/app/core/messages.py` (mẫu tên file tải về), `.claude/rules/api-contract.md`
- Test: `backend/tests/test_contract_document.py`

**Interfaces:**
- Consumes: `DocxTemplate`, `FieldFill`, `to_words_vi`, `contract_service.get`, `household_service.list_residents/list_vehicles` (lấy toàn bộ, không bị cắt phân trang), `room_service`, `service_setting_service.active_map(building_id)`, `to_vnd`.
- Produces: `class ContractDocumentService` với `async def render(self, contract_id: str) -> bytes`, `def filename(self, contract: ContractSchema) -> str`; instance `contract_document_service`. Route `GET Route.CONTRACT_DOCUMENT` → `Response(content=bytes, media_type=MediaType.DOCX, headers={Content-Disposition: attachment})`, `StaffDep`.

Bảng ô (anchor trong mẫu → nguồn; `—` = không điền): ngày ký = hôm nay (`Hôm nay, ngày` → ngày, tháng); Bên B `Họ và tên:` (lần 1 sau "2. BÊN THUÊ") → `tenant_name`; `CMND/CCCD số:` → `tenant_id_card` (ngày/nơi cấp `—`); `Điện thoại/Zalo:` → `tenant_phone`; `Số xe máy` → số xe đã khai (0 → `—`); `Biển số xe` → các biển nối `, ` (rỗng → `—`); `Số người ở` → `occupants`; bốn dòng `Họ tên` kế tiếp → tên người ở cùng theo thứ tự thêm, tối đa 4 (`Sinh năm` `—`); `số phòng` / `tầng` → `room_number`, `floor`; `diện tích sử dụng` → `area` (bỏ `.0`, dùng dấu phẩy thập phân); `3.1. Thời hạn thuê:` → (số tháng, dd, mm, yyyy bắt đầu, dd, mm, yyyy kết thúc), số tháng = `max(1, round(ngày/30.44))`; `4.1. Giá thuê:` → giá phòng định dạng; `ằng chữ:` → `to_words_vi(giá) + " đồng"`; `4.2. Tiền đặt cọc:` → `deposit` (0 → vẫn điền `0`? — **điền khi >0, ngược lại `—`**); `● Điện:` / `● Nước:` / `● Wifi/Internet:` / `● Phí dịch vụ chung:` → đơn giá từ `active_map` theo mã dịch vụ của tòa (mã không có trong tòa → `—`); `● Phí xe điện:` → khi `electric_vehicles>0`: `"{giá} VNĐ/xe/tháng × {n} xe"`, ngược lại `—`. Mọi ô còn lại trong mẫu (số hợp đồng, Bên A, thường trú, nghề nghiệp, ngày sinh, bàn giao, hiệu lực, Phụ lục) **không có FieldFill** nên giữ nguyên chấm. Giá phòng lấy đúng field phòng/hợp đồng mà hóa đơn dùng để tính tiền phòng — đọc `services/invoice.py` để chọn đúng nguồn và ghi vào commit.

- [ ] **Step 1: Failing tests** (`test_contract_document.py`, dùng `factories.py`): `test_fills_known_fields` (tạo tòa+phòng+hợp đồng+2 người ở cùng+1 xe; tải file; text tìm thấy tên, CCCD, số phòng, `6.000.000`-kiểu giá, "Ba triệu … đồng", ngày bắt đầu/kết thúc, biển số); `test_unknown_fields_left_blank` (text vẫn chứa nhãn `Ngày sinh: ……` và Bên A để nguyên); `test_no_vehicles_no_residents_keep_dots` (Review Focus 1); `test_more_than_four_residents` (3); `test_ev_fee_only_when_positive`; `test_special_characters_in_name` (2); `test_short_contract_months_at_least_one` (4); `test_untouched_formatting_end_to_end` (so `document.xml` đã gỡ chữ `<w:t>` với mẫu); `test_requires_staff` (401/403 theo `deps`), `test_unknown_contract_404`; `test_response_headers` (`Content-Type` = `MediaType.DOCX`, `Content-Disposition` có tên file ascii); `test_missing_label_in_template_is_skipped` (5, monkeypatch bytes mẫu thiếu một nhãn).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** service + route + hằng + rule. Tên file qua helper ascii-hóa giống `pdf.py` (`_ascii`/`invoice_filename` — tái dùng, không viết cách thứ hai). Đọc file mẫu một lần lúc gọi (không cache handle lúc import).
- [ ] **Step 4: Run** `.venv/bin/pytest -q`, `.venv/bin/ruff check .`, `.venv/bin/mypy app tests scripts` → xanh.
- [ ] **Step 5: Commit** `Thêm API tải hợp đồng cho thuê dạng Word, điền từ dữ liệu hợp đồng`.

---

### Task 4: Nút "In hợp đồng" ở CMS

**Files:**
- Modify: `frontend/src/constants/api.ts` (`contractDocument: (id) => \`/contracts/${id}/document\``), `frontend/src/constants/strings.ts`, `frontend/src/api/endpoints.ts`, `frontend/src/components/organisms/ContractManager.tsx`; slice `contractsSlice.ts` nếu cách tải PDF hóa đơn đi qua slice
- Test: `frontend/src/components/organisms/ContractManager.test.tsx`

**Interfaces:**
- Consumes: `apiClient.blob(path)`; `Route.CONTRACT_DOCUMENT` ở Task 3. Cách kích hoạt tải file và theo dõi trạng thái chờ **phải giống đúng cách đang làm với PDF hóa đơn** (`InvoiceManager` + `endpoints.ts:210`): đọc đó rồi dùng lại, không viết đường tải thứ hai.
- Produces: nút `STRINGS.contracts.print` ở ô thao tác mỗi hợp đồng, `<Button loading>` khi đang tải; lỗi hiện qua cơ chế thông báo lỗi sẵn có.

- [ ] **Step 1: Failing test**: bấm nút → `fetch` được gọi với đường dẫn của `contractDocument(id)`; trong lúc chờ nút bị vô hiệu; hai lần bấm liên tiếp chỉ gọi `fetch` một lần; lỗi API hiện thông báo. Stub `fetch` trả `Blob`.
- [ ] **Step 2: Run** `npm test -- ContractManager` → FAIL. **Step 3: Implement** theo mô tả; thêm chuỗi tiếng Việt vào `strings.ts`; giữ dữ liệu `data-label` của bảng (`table-cards`) — ô nút thao tác không có `data-label`.
- [ ] **Step 4: Run** `npm test`, `npm run typecheck`, `npm run lint` → xanh.
- [ ] **Step 5: Commit** `Thêm nút In hợp đồng ở trang hợp đồng`.

---

### Cuối kế hoạch
- [ ] Chạy `make check`, rồi tự mở file tải về bằng Word/LibreOffice (hoặc `soffice --headless --convert-to pdf` nếu có) và so mắt với mẫu: cùng bố cục, chỗ có dữ liệu đã điền, chỗ khác còn chấm. Ghi kết quả vào báo cáo.
