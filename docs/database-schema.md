# Sơ đồ cơ sở dữ liệu

MongoDB 7, driver Motor, **11 collection**. Nguồn: `backend/app/core/constants.py` (`Collection`, `Field`), các schema trong `backend/app/schemas/`, các service ghi dữ liệu và danh sách index trong `backend/app/db/mongo.py`. Tình trạng tại ngày 2026-12-07.

Mongo không có khóa ngoại và dự án không dùng transaction. Mọi liên kết dưới đây là **id lưu dạng chuỗi** do service tự giữ nhất quán (`room_id`, `contract_id`, `building_id` đều là `str` của ObjectId).

## Sơ đồ quan hệ

```mermaid
erDiagram
    BUILDINGS ||--o{ ROOMS : "có"
    BUILDINGS ||--o{ SERVICES : "bảng giá riêng"
    ROOMS ||--o{ CONTRACTS : "được thuê qua"
    ROOMS ||--o{ METER_READINGS : "ghi chỉ số"
    ROOMS ||--o{ INVOICES : "lập hóa đơn"
    ROOMS |o--o{ LEADS : "khách hỏi phòng"
    CONTRACTS ||--o{ RESIDENTS : "người ở cùng"
    CONTRACTS ||--o{ VEHICLES : "xe máy"
    CONTRACTS ||--o{ INVOICES : "tính tiền cho"
    CONTRACTS ||--o{ METER_READINGS : "kỳ thuộc hợp đồng"
    CONTRACTS ||--o| MOVE_OUT_NOTICES : "tối đa 1 thông báo"
    CONTRACTS ||--o| USERS : "tài khoản khách thuê"
    RESIDENTS |o--o{ VEHICLES : "chủ xe"

    BUILDINGS {
        ObjectId _id PK
        string name
        string address
        datetime created_at
    }
    ROOMS {
        ObjectId _id PK
        string building_id FK
        string room_number "duy nhất trong tòa"
        int floor
        string room_type "studio|1pn|2pn"
        float area
        float base_price
        string_array amenities
        string_array images
        string description
        string status "available|occupied|maintenance|overdue"
        datetime created_at
    }
    CONTRACTS {
        ObjectId _id PK
        string room_id FK
        string building_id FK "chụp từ phòng"
        string tenant_name
        string tenant_id_card
        datetime tenant_id_card_date
        string tenant_id_card_place
        datetime tenant_birth_date
        string tenant_occupation
        string tenant_address
        string tenant_phone
        string tenant_email
        datetime start_date
        datetime end_date
        float deposit
        string payment_cycle
        int occupants
        int electric_vehicles
        bool uses_laundry "thiếu = false"
        int resident_count "bộ đếm hạn mức"
        string note
        string status "active|expiring|overdue|terminated"
        datetime created_at
    }
    USERS {
        ObjectId _id PK
        string username UK
        string email UK
        string password_hash
        string role "admin|manager|tenant"
        object[] building_access "manager, một quyền cho mỗi tòa"
        bool email_verified
        string verification_token
        string phone
        string contract_id FK "chỉ khách thuê"
        datetime created_at
    }
    RESIDENTS {
        ObjectId _id PK
        string contract_id FK
        string full_name
        string id_card
        string phone
        datetime created_at
    }
    VEHICLES {
        ObjectId _id PK
        string contract_id FK
        string plate UK "đã chuẩn hóa"
        string owner_resident_id FK "null = người đứng tên"
        datetime created_at
    }
    METER_READINGS {
        ObjectId _id PK
        string room_id FK
        string contract_id FK
        string building_id FK
        string period "YYYY-MM"
        float electric_old
        float electric_new
        float water_old
        float water_new
        datetime recorded_at
    }
    INVOICES {
        ObjectId _id PK
        string room_id FK
        string contract_id FK
        string building_id FK
        string period "YYYY-MM"
        float room_charge
        array lines "bản chụp giá lúc xuất"
        float total
        float paid_amount
        string status "draft|sent|unpaid|partially_paid|paid"
        datetime due_date
        datetime sent_at
        int days_stayed "chỉ hóa đơn cuối"
        int days_in_period "chỉ hóa đơn cuối"
        datetime created_at
    }
    SERVICES {
        ObjectId _id PK
        string building_id FK
        string code "duy nhất trong tòa"
        string name
        float unit_price
        string unit "kwh|m3|room|person|month|ev"
        string category "metered|fixed"
        bool active
        datetime created_at
    }
    MOVE_OUT_NOTICES {
        ObjectId _id PK
        string contract_id FK, UK
        string room_id FK
        string room_number "chụp lúc ghi"
        string building_id FK
        string tenant_name "chụp lúc ghi"
        string tenant_phone "chụp lúc ghi"
        string move_out_date "YYYY-MM-DD"
        string reason
        string status "new|seen"
        datetime created_at
        datetime updated_at
    }
    LEADS {
        ObjectId _id PK
        string name
        string phone
        string email
        string message
        string room_id FK
        string visit_date "YYYY-MM-DD"
        string visit_time "HH:MM"
        string status "new|contacted|closed"
        datetime created_at
    }
```

`invoices.lines` là mảng nhúng, mỗi phần tử: `code`, `name`, `unit`, `unit_price`, `quantity`, `amount`, `meter_old?`, `meter_new?`.

## Chi tiết từng collection

| Collection | Vai trò | Khóa nghiệp vụ / ràng buộc |
|---|---|---|
| `buildings` | Tòa nhà. Xóa tòa thì xóa luôn bảng giá của nó. | — |
| `rooms` | Phòng, thuộc đúng một tòa. | `(building_id, room_number)` duy nhất |
| `contracts` | Hợp đồng thuê. Trạng thái hết hạn/sắp hết hạn suy ra lúc đọc từ `end_date`, chỉ `terminated` được lưu. | một phòng chỉ có một hợp đồng còn hiệu lực |
| `users` | Tài khoản đăng nhập của nhân viên và khách thuê. Khách thuê có `contract_id`, nhân viên thì `null`. | `email`, `username` duy nhất |
| `residents` | Người ở cùng (không gồm người đứng tên). | số người bị chặn bởi `contracts.occupants − 1` qua bộ đếm `resident_count` |
| `vehicles` | Xe máy đã khai của hợp đồng. | `plate` duy nhất toàn nhà |
| `meter_readings` | Chỉ số điện nước theo phòng và kỳ. | `(room_id, period)` duy nhất |
| `invoices` | Hóa đơn tháng và hóa đơn cuối kỳ. | `(room_id, period)` duy nhất, nên mỗi kỳ chỉ một hóa đơn |
| `services` | Bảng giá dịch vụ, mỗi tòa một bản. Hóa đơn chụp lại đơn giá lúc xuất. | `(building_id, code)` duy nhất |
| `move_out_notices` | Thông báo trả phòng của khách. | `contract_id` duy nhất, tối đa một thông báo mỗi hợp đồng |
| `leads` | Khách để lại liên hệ từ trang chủ. `room_id` là tùy chọn. | — |

## Index

| Collection | Index |
|---|---|
| `users` | `email` (unique), `username` (unique), `verification_token` (sparse) |
| `rooms` | `(building_id, room_number)` (unique), `status` |
| `contracts` | `room_id`, `status`, `email`, `building_id` |
| `meter_readings` | `(room_id, period)` (unique) |
| `invoices` | `(room_id, period)` (unique), `status`, `contract_id`, `building_id` |
| `residents` | `contract_id` |
| `vehicles` | `contract_id`, `plate` (unique) |
| `services` | `(building_id, code)` (unique) |
| `leads` | `created_at` |
| `move_out_notices` | `contract_id` (unique), `building_id` |

## Lưu ý khi đọc sơ đồ

- **Giá trị suy ra, không lưu:** tên người thuê, email và số phòng trên hóa đơn, số phòng trên hợp đồng và trên lead được ghép lúc đọc (`_decorate`). Riêng `move_out_notices` chụp sẵn `room_number`, `tenant_name`, `tenant_phone` lúc ghi.
- **Trường chụp sao chép (denormalize):** `building_id` được chép từ phòng sang `contracts`, `meter_readings`, `invoices`, `move_out_notices` để lọc theo tòa mà không cần nối lại về phòng.
- **Một phòng, một kỳ, một hóa đơn:** khách cũ trả phòng giữa tháng và khách mới vào cùng tháng dùng chung khóa `(room_id, period)`, nên kỳ đó thuộc đúng một hợp đồng (xem rule `domain-invariants`).
- **Ghi chú về index:** `contracts` có index trên `email`, nhưng document hợp đồng lưu địa chỉ ở trường `tenant_email`, nên index này hiện không phục vụ truy vấn nào. Chưa sửa, chỉ ghi nhận.
- **Các trường cố định trong schema Pydantic:** năm trường mới của hợp đồng (`tenant_birth_date`, `tenant_occupation`, `tenant_address`, `tenant_id_card_date`, `tenant_id_card_place`) là tùy chọn; hợp đồng cũ không có chúng. `uses_laundry` cũng vậy: hợp đồng cũ không có trường này đọc ra `false`.

## Quyền theo tòa của manager

Trong `users`, mỗi phần tử của `building_access` chứa `building_id` (chuỗi ObjectId của tòa) và `access` (`view` hoặc `edit`). Chỉ admin được gán quyền. Mỗi ID tòa xuất hiện tối đa một lần. Ví dụ một manager được sửa dữ liệu Tòa 1 và chỉ xem Tòa 2 có thể có danh sách sau.

```json
[
  {"building_id": "65a000000000000000000001", "access": "edit"},
  {"building_id": "65a000000000000000000002", "access": "view"}
]
```

Manager mới và manager cũ thiếu trường này đều bắt đầu với danh sách rỗng. Khi cập nhật tài khoản, bỏ qua trường để giữ danh sách hoặc gửi toàn bộ danh sách mới. Gửi `[]` để thu hồi mọi quyền theo tòa. Chuyển khỏi vai trò manager sẽ xóa danh sách. Admin quản trị toàn hệ thống. Khách thuê truy cập qua hợp đồng.

Truy vấn tổng hợp phải lọc theo các tòa được phép trước khi tính tổng và phân trang. Cư dân và xe theo hợp đồng cha. Liên hệ theo phòng hiện tại. Liên hệ thiếu phòng hợp lệ chỉ dành cho admin.

Khi khởi động, hệ thống đối chiếu tòa của hợp đồng, chỉ số, hóa đơn và thông báo trả phòng với phòng và hợp đồng liên quan. Nếu phát hiện xung đột, hệ thống lưu ID cũ vào `unverified_building_id`, đặt `building_id` thành `null` và loại dòng đó khỏi phạm vi manager. Kiểm tra cảnh báo `Unresolved building` theo collection và ID. Sau khi đối chiếu hồ sơ gốc, người vận hành cần khôi phục `building_id` chính xác, xóa dấu `unverified_building_id` tương ứng và kiểm tra lại quyền.
