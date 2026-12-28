# Phân quyền manager theo tòa nhà — Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task by task. Steps use checkbox syntax for tracking.

**Goal** — Bỏ đăng ký công khai, chỉ cho admin tạo manager và giới hạn manager theo danh sách tòa và quyền xem hoặc sửa của từng tòa, đồng thời áp dụng ngưỡng hiển thị bộ chọn đã chốt.

**Architecture** — Lưu quyền trên user MongoDB, tính phạm vi trong FastAPI từ tài khoản đã xác thực, rồi áp dụng vào truy vấn và thao tác theo ID. CMS dùng danh sách tòa đã lọc và quyền tương ứng để điều hướng, hiển thị và chọn đích tạo mới.

**Tech stack** — FastAPI, Pydantic, MongoDB, pytest, React, Redux Toolkit, Vitest.

**Spec** — [Thiết kế phân quyền manager theo tòa nhà](../specs/2026-12-28-manager-building-access-design.md).

## Ràng buộc chung

- Ba role là `tenant`, `manager`, `admin`. Chỉ admin được tạo manager và gán quyền theo tòa. Hai mức là `view` và `edit`.
- Với manager, bộ chọn chỉ hiện khi có từ 3 tòa. Đúng 2 tòa hiển thị dữ liệu gộp. Không có tòa thì ẩn chức năng theo tòa.
- API phân quyền trước phân trang, tổng hợp, ghi dữ liệu, tạo tài liệu hoặc gửi email. Giao diện dựa vào cùng phạm vi.
- Dùng các API và dependency hiện có. Giữ hành vi của API khách thuê, API công khai về phòng, dịch vụ, liên hệ, QR và tác vụ gửi hóa đơn theo lịch.
- Các task có thể được kiểm tra riêng. Phát hành chung sau khi hoàn tất toàn bộ kiểm tra quyền.

## Bản đồ thay đổi

| Khu vực | Đầu mối hiện có hoặc file mới |
| --- | --- |
| Tạo manager và gỡ đăng ký | `backend/app/schemas/user.py`, `backend/app/services/user.py`, `backend/app/services/auth.py`, `backend/app/api/v1/{users,auth}.py`, `backend/app/core/constants.py` |
| Chính sách và MongoDB | Mới `backend/app/common/building_access.py`, tích hợp với `backend/app/common/deps.py` và các service tòa |
| Đọc dữ liệu và tổng hợp | `backend/app/api/v1/{buildings,rooms,dashboard,contracts,meters,invoices,services,move_out,leads}.py` và các service cùng miền, gồm `service_setting.py` |
| Bản ghi chi tiết và nghiệp vụ | Cùng các router trên, thêm `backend/app/api/v1/household.py`, cùng service hợp đồng, user, phòng, điện nước và hóa đơn |
| CMS | `frontend/src/types/models.ts`, `frontend/src/App.tsx`, `frontend/src/store/slices/buildingsSlice.ts`, `frontend/src/components/organisms/AdminSidebar.tsx`, `UserManager.tsx` và các màn vận hành |
| Kiểm thử | `backend/tests/test_auth.py`, `backend/tests/test_buildings.py`, mới `backend/tests/test_manager_access.py`, test Redux và component kế bên nguồn |

## Task 1 — Chỉ cho admin tạo manager, bỏ đăng ký công khai và lưu quyền

- [ ] Viết test cho `PATCH Route.USER_DETAIL`. Admin gán A `edit` ở Tòa 1 và `view` ở Tòa 2. Kiểm tra `GET Route.AUTH_ME` với token A trả đúng hai grant. PATCH bỏ trường giữ quyền, PATCH `[]` thu hồi quyền với cùng token. Kiểm tra role khác manager không nhận grant, manager gọi PATCH bị `403`, ID sai bị `422`, tòa không tồn tại bị `404` và ID lặp bị `422`.
- [ ] Sửa fixture `admin_token` trong `backend/tests/conftest.py` để tạo admin trực tiếp trong DB test bằng `hash_password` rồi đăng nhập qua `Route.AUTH_LOGIN`. Trong `backend/tests/test_buildings.py`, dùng admin gọi `POST Route.USERS` để tạo manager, lấy ID từ `data.id` rồi đăng nhập riêng để lấy token manager.
- [ ] Trong `backend/tests/test_auth.py`, thay test tự đăng ký bằng test tạo manager. Kiểm tra người chưa đăng nhập nhận 401, tenant và manager nhận 403, email hoặc username trùng nhận 409, gửi thêm `role` hoặc `building_access` nhận 422. Đảm bảo các yêu cầu bị từ chối không tạo tài khoản. Kiểm tra admin vẫn gọi được `GET Route.AUTH_ME` bằng token hiện tại và manager mới đăng nhập được.

```python
def test_admin_creates_manager(client: TestClient, auth: dict[str, str]) -> None:
    payload = {"username": "manager1", "email": "manager1@example.com", "password": "secret123"}
    assert client.post(f"{API}/auth/register", json=payload).status_code == 404
    response = client.post(f"{API}{Route.USERS}", headers=auth, json=payload)
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["role"] == UserRole.MANAGER
    assert data["building_access"] == []
    assert {"access_token", "password", "password_hash"}.isdisjoint(data)
```

- [ ] Chạy `cd backend && .venv/bin/pytest tests/test_auth.py tests/test_buildings.py tests/test_manager_access.py -q`. Xác nhận test phát hiện API đăng ký còn hoạt động và thiếu API tạo manager.
- [ ] Xóa route `AUTH_REGISTER`, hằng đường dẫn và `AuthService.register`. Tạo schema `ManagerCreate` kế thừa `UserCreate` với `model_config = ConfigDict(extra="forbid")`. Trong `users.py` dùng `AdminDep` cho endpoint tạo mới. Bỏ giá trị mặc định admin của tham số role trong `create_staff` để cả seed và API phải truyền role rõ ràng. Lưu danh sách quyền rỗng cho manager mới, xử lý lỗi index trùng khi có hai yêu cầu đồng thời thành 409.

```python
@router.post(Route.USERS, response_model=DataResponse[UserSchema], status_code=201)
async def create_manager(payload: ManagerCreate, _: AdminDep) -> DataResponse[UserSchema]:
    user = await user_service.create_staff(payload, role=UserRole.MANAGER)
    return DataResponse(data=user)
```

- [ ] Thêm schema và cập nhật service theo hợp đồng sau. Kiểm tra role kết quả sau PATCH trước khi lưu. Dùng điều kiện role đã đọc trong update để không ghi grant lên role vừa bị đổi bởi request khác. Lưu role và grant trong cùng một update. Từ chối grant khác rỗng trên role khác manager. Giữ cơ chế tạo khách thuê qua hợp đồng và bootstrap admin qua seed hiện có.

```python
class BuildingGrant(BaseModel):
    building_id: str
    access: Literal["view", "edit"]

# UserSchema
building_access: list[BuildingGrant] = Field(default_factory=list)

# UserUpdate
building_access: list[BuildingGrant] | None = None
```

- [ ] Chuẩn hóa ID bằng helper hiện có, phát hiện trùng sau chuẩn hóa, kiểm tra sự tồn tại của toàn bộ tòa trước khi lưu quyền. Chạy lại lệnh test trên, lưu thay đổi thành một commit riêng.

## Task 2 — Phạm vi đọc trước phân trang và tổng hợp

- [ ] Dùng `create_building`, `create_room` và `create_contract` từ `backend/tests/factories.py` để dựng ba tòa có dữ liệu phân biệt. Kiểm tra A được gán hai tòa, Manager không được gán tòa và Admin. Với Manager A, `GET Route.ROOMS` không có tham số trả hai tòa, `meta.total` chỉ đếm trong phạm vi ngay cả khi size = 1, yêu cầu tòa thứ ba trả `403`. Kiểm tra tương tự qua `Route.BUILDINGS`, lưới phòng, dashboard tổng và doanh thu, hợp đồng, điện nước, hóa đơn, bảng giá, thông báo trả phòng và danh sách liên hệ. Thêm liên hệ không chọn phòng để kiểm tra chỉ admin nhìn thấy.
- [ ] Chạy `cd backend && .venv/bin/pytest tests/test_manager_access.py -q`. Test mới phải phát hiện kết quả ngoài phạm vi hoặc tổng sai.
- [ ] Tạo `BuildingAccess` trong `backend/app/common/building_access.py`, khởi tạo từ user lấy qua `StaffDep`. Chuyển các service đọc có người gọi nội bộ sang tham số keyword mới `allowed_building_ids: tuple[str, ...] | None = None`, giữ tham số lọc hiện có tại các entry point khác. Router tính phạm vi trước khi gọi. Dùng cùng điều kiện cho truy vấn data, count và aggregation. `None` chỉ biểu diễn toàn hệ thống, tuple rỗng luôn cho kết quả rỗng.

```python
# BuildingAccess.readable_ids(requested_id: str | None) -> tuple[str, ...] | None
# admin, không chọn tòa -> None
# admin, chọn tòa -> (canonical_id(requested_id),)
# manager, không chọn tòa -> tuple(self.grants)
# manager, chọn tòa -> (canonical_id(requested_id),) nếu có grant, nếu thiếu -> 403
def building_filter(ids: tuple[str, ...] | None) -> dict[str, Any]:
    return {} if ids is None else {Field.BUILDING_ID: {"$in": list(ids)}}
```

- [ ] Ở danh sách tòa dùng `_id` kiểu ObjectId thay vì `building_id` kiểu chuỗi. Ở lưới điện nước và occupancy, giới hạn truy vấn con theo tập phòng hoặc hợp đồng đã lọc. Với liên hệ, lọc theo join `room_id` → phòng trước count và phân trang cho manager. Trả kèm `building_id` đã xác định để CMS áp dụng quyền trên dòng. Với dữ liệu cũ thiếu tòa, dùng bước đối soát Task 5 để điền đúng nguồn; các bản ghi còn thiếu không thuộc kết quả manager. Chạy lại test Task 2 và các test danh sách, dashboard, bảng giá hiện có, rồi commit.

## Task 3 — Kiểm tra chi tiết, thay đổi và tác dụng phụ

- [ ] Thêm case theo mẫu sau vào `backend/tests/test_manager_access.py`. Dùng fixture chung ở Task 2 lặp theo endpoint để thử đủ GET, PATCH, POST, PUT và DELETE thật của từng tài nguyên. Với case ghi bị từ chối, assert document DB không đổi và mailer không chạy.

```python
assert client.get(room_in_scope_url, headers=viewer_headers).status_code == 200
assert client.patch(room_in_scope_url, headers=viewer_headers,
                    json={"room_number": "102"}).status_code == 403
assert client.get(room_outside_scope_url, headers=viewer_headers).status_code == 404
assert client.patch(room_outside_scope_url, headers=editor_headers,
                    json={"room_number": "102"}).status_code == 404
```

- [ ] Bổ sung test cho tải hợp đồng DOCX và hóa đơn PDF, ghi điện nước bằng `room_id`, gửi hóa đơn, thanh toán, hóa đơn tất toán, cư dân và xe theo hợp đồng, cập nhật thông báo trả phòng, liên hệ, tạo phòng và giá dịch vụ. Test thay tòa của phòng bởi manager, ID con không thuộc hợp đồng cha, và tạo hay đổi email hợp đồng bằng tài khoản nhân viên hoặc email khách đang liên kết với hợp đồng ngoài quyền ghi. Chạy `cd backend && .venv/bin/pytest tests/test_manager_access.py -q` để thấy các phản hồi chưa được chặn.
- [ ] Thêm `BuildingAccess.require_read(building_id: str | None) -> None` và `require_write(building_id: str | None) -> None`. Dùng 404 cho bản ghi hiện có ngoài phạm vi, 403 khi manager có quyền đọc và thiếu quyền ghi. Khi tạo với tòa đích do client chọn mà không có quyền ghi, trả 403 trước khi ghi. Với bản ghi theo ID, lấy tòa từ bản ghi hoặc bản ghi cha mà service thực sự sử dụng, trước khi dựng file, cập nhật hoặc gửi email. Các route cron và tenant tiếp tục dùng dependency riêng.

| Tài nguyên | Nguồn xác định tòa và điểm kiểm tra |
| --- | --- |
| Phòng và chỉ số điện nước | Tòa của phòng hoặc tài liệu lịch sử đã xác định. Check quyền ghi ở tòa đích khi tạo phòng. Đổi tòa thực tế chỉ cho admin và giữ quy tắc khóa theo lịch sử hiện tại. |
| Hợp đồng và DOCX | Tòa của hợp đồng; khi tạo lấy từ phòng. Kiểm tra quyền trước tạo hồ sơ, khai báo khách và gửi link xác nhận. |
| Cư dân và xe | Tòa của hợp đồng cha; query tài nguyên con phải giữ điều kiện hợp đồng cha. |
| Hóa đơn, PDF, email, thanh toán và tất toán | Tòa đã xác định của hóa đơn hoặc hợp đồng tương ứng với tất toán; kiểm tra trước khi thực hiện dịch vụ. |
| Thông báo trả phòng | Tòa của notice hoặc hợp đồng cha đã xác minh. |
| Bảng giá | Tòa của dòng giá; khi tạo kiểm tra tòa đích. |
| Liên hệ | Tòa hiện tại của phòng liên kết. Liên hệ không có phòng hợp lệ xử lý như bản ghi chỉ admin. |

- [ ] Kiểm tra các đường ghi có dữ liệu có thể đổi tòa. Gắn điều kiện tòa đã kiểm tra vào lệnh ghi khi chính bản ghi mang tòa; nếu ngữ cảnh thay đổi giữa lúc đọc và ghi thì từ chối, không thử lại với phạm vi rộng hơn. Với liên hệ, kiểm tra phòng hiện hành và tránh ghi nếu liên kết đã đổi. Với việc ký hợp đồng hoặc đổi email, kiểm tra và bảo vệ việc gắn lại tài khoản khách ngay trong luồng provisioning: role phải là tenant và manager phải có quyền ghi ở cả hợp đồng cũ và mới nếu tài khoản đã liên kết. Dùng cập nhật có điều kiện trên role và `contract_id` gốc để một yêu cầu đồng thời không ghi đè liên kết khác. Kiểm tra trước khi ghi hợp đồng và xử lý thất bại cạnh tranh theo luồng ghi hợp đồng để không để lại hợp đồng hoặc trạng thái phòng cập nhật dở. Test từ chối này phải xác nhận cả hợp đồng, trạng thái phòng, liên kết tài khoản và email gửi đi.
- [ ] Chạy `cd backend && .venv/bin/pytest tests/test_manager_access.py tests/test_contracts.py tests/test_contract_document.py tests/test_household.py tests/test_household_tenant.py tests/test_final_invoice.py tests/test_meters_invoices.py tests/test_invoice_dispatch.py tests/test_invoice_settlement.py tests/test_move_out.py tests/test_tenant_services.py tests/test_service_delete.py -q`, rồi commit.

## Task 4 — Gán quyền và hiển thị CMS

- [ ] Kiểm thử màn đăng nhập và URL `/register` trong `frontend/src/App.test.tsx`. Xác nhận không còn liên kết hay form tự đăng ký, đăng nhập vẫn hoạt động và form giữ chỗ vẫn có trên trang chủ. Kiểm thử `UserManager.test.tsx` cho tạo thành công, báo trùng tài khoản, khóa nút khi đang lưu và giữ phiên admin. Chạy `cd frontend && npm test -- --run src/App.test.tsx src/components/organisms/UserManager.test.tsx` trước và sau thay đổi.
- [ ] Gỡ `pages/RegisterPage.tsx`, `components/organisms/RegisterForm.tsx`, các export ở hai file `index.ts`, route trong `App.tsx` và liên kết trong `LoginForm.tsx` dưới `frontend/src`. Dọn hằng đăng ký tài khoản trong `constants/{api,config,strings}.ts`, bỏ `authApi.register` trong `api/endpoints.ts` và thunk đăng ký trong `store/slices/authSlice.ts`. Giữ xử lý phiên đăng nhập cho `login`.
- [ ] Thêm nút “Tạo manager” tại `UserManager.tsx` trong trang chỉ dành cho admin. Đổi `RegisterRequest` thành `ManagerCreate` trong `types/models.ts`. Gửi đúng ba trường qua `usersApi.createManager` và thunk `createManager` trong `store/slices/usersSlice.ts`. Sau 201, xóa mật khẩu khỏi form, tải trang đầu danh sách và cho phép gán tòa bằng PATCH trên dòng mới. Nếu tải lại lỗi, hiển thị thao tác tải lại danh sách để tránh gửi lại POST. Giữ token và thông tin admin đang đăng nhập.

- [ ] Thêm test với React Testing Library cho `UserManager.tsx` và `AdminSidebar.tsx`, dùng `frontend/src/test/utils.tsx`. Test lưu grant bằng một PATCH, bỏ hết bằng `[]`, và khi lưu lỗi không hiển thị quyền mới. Test 0 tòa không có menu theo tòa; 1 tòa tự chọn; 2 tòa không có switcher và request không gắn `building_id`; 3 tòa hiển thị ba lựa chọn và “Tất cả”. Test một tài khoản có cả tòa chỉ xem lẫn tòa được sửa ở cùng màn hình.
- [ ] Viết test Redux trong `frontend/src/store/slices/buildingsSlice.test.ts` cho `selectedId` cũ thuộc user khác hoặc tòa vừa bị thu hồi. Test đi URL thẳng khi 0 tòa và refetch sau khi API từ chối truy cập do quyền thay đổi. Chạy `cd frontend && npm test -- --run src/components/organisms/UserManager.test.tsx src/components/organisms/AdminSidebar.test.tsx src/store/slices/buildingsSlice.test.ts`.
- [ ] Thêm `BuildingGrant`, `User.building_access` và `UserUpdate.building_access` vào `frontend/src/types/models.ts` tương ứng schema backend. `UserManager.tsx` hiển thị danh sách tòa và quyền cho dòng manager, gửi danh sách đầy đủ bằng `updateUser` hiện có. Dùng `frontend/src/constants/strings.ts` cho nhãn “Chỉ xem” và “Xem và sửa”.
- [ ] Tải danh sách tòa một lần tại vỏ CMS trước khi mount màn hình theo tòa. Đổi trách nhiệm fetch khỏi `AdminSidebar.tsx` khi vỏ CMS đã làm việc đó. Kết hợp danh sách tòa trả về với user hiện tại. Khi 0 tòa, chặn mount màn dữ liệu theo tòa; khi 1 tòa tự chọn; khi đúng 2 tòa đặt `selectedId = null`; khi từ 3 tòa trở lên giữ lựa chọn nếu vẫn hợp lệ. Giữ bộ chọn admin như hiện tại. Khi đổi phiên, xóa lựa chọn và dữ liệu cũ của CMS hoặc dùng cache gắn theo phiên; đồng bộ lại `fetchMe` và tòa khi quay lại cửa sổ hoặc khi nhận lỗi truy cập thuộc phạm vi. Không lấy lỗi nghiệp vụ thông thường làm lý do xóa dữ liệu.
- [ ] Thêm selector `canEditBuilding(user: User | null, buildingId: string | null): boolean` cho các thao tác theo dòng và lọc tòa đích khi tạo. Ở dòng không có `building_id`, truyền từ kết quả API hoặc bản ghi cha, gồm lưới điện nước. Cập nhật `RoomManager.tsx`, `ContractManager.tsx`, `InvoiceManager.tsx`, `MeterGrid.tsx`, `ServiceManager.tsx`, `MoveOutNoticeManager.tsx` và `LeadManager.tsx`. Truyền quyền ghi từ hợp đồng cha vào `HouseholdPanel.tsx` khi component được dùng ở CMS, giữ các thao tác tự quản lý của khách thuê ở cổng tenant. Ở chế độ nhiều tòa, giữ nhãn tòa nơi phòng có thể trùng số. Chạy `cd frontend && npm test && npm run typecheck && npm run lint`, rồi commit.

## Task 5 — Đối soát dữ liệu và nghiệm thu trước triển khai

- [ ] Viết hướng dẫn phát hành trong `DEPLOY.md` và cập nhật `docs/database-schema.md`. Kiểm kê admin hiện hữu và tài khoản manager trước phát hành. Kiểm tra ít nhất một admin do người vận hành quản lý đăng nhập được. Lập danh sách gán theo email manager, ID tòa và mức quyền. Tạo bản sao dữ liệu phục vụ diễn tập ở môi trường thử nghiệm.
- [ ] Đối soát các document thiếu hoặc có `building_id` không khớp, đặc biệt hợp đồng, hóa đơn, điện nước và thông báo trả phòng. Chỉ điền khi lần được quan hệ phòng hoặc hợp đồng lịch sử và đối chiếu đúng tòa; ghi báo cáo riêng cho bản ghi mơ hồ để admin xử lý. Kiểm tra logic `ensure_default` trong `backend/app/services/building.py` cùng dữ liệu cũ trước khi deploy để giá trị mặc định không cấp nhầm quyền manager. Test fixture cũ phải có cả bản ghi xác định được tòa và bản ghi không xác định được.
- [ ] Diễn tập tạo manager qua UI admin, xác nhận manager mới có 0 tòa rồi gán quyền, kiểm tra trường hợp Manager A sửa được Tòa 1, Manager B chỉ xem Tòa 2, Manager C chưa gán tòa, một manager có đúng 2 tòa và một manager có 3 tòa. Thu hồi quyền của tài khoản đang đăng nhập rồi gọi lại danh sách, hồ sơ và download bằng token cũ. Kiểm tra tenant và cron bằng các test hiện hành.
- [ ] Chạy `make check` từ gốc repo với MongoDB test và môi trường dev đã cấu hình. Xác nhận test không dùng DB vận hành và không gửi email thật. Commit tài liệu và thay đổi kiểm thử của task. Khi phát hành, gán quyền cho manager ngay sau khi bản mới sẵn sàng và kiểm tra trên tài khoản mẫu trước khi thông báo hoàn tất.
