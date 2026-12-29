# Deploy

Frontend trên Vercel, backend trên Render, database trên MongoDB Atlas.

Vercel rewrite `/api/*` sang Render, nên trình duyệt vẫn chỉ thấy **một origin** —
đúng cách `vite.config.ts` proxy lúc dev và `frontend/nginx.conf` làm trong Docker.
Không đổi gì trong code frontend: `src/api/client.ts` vẫn gọi đường dẫn tương đối.

Backend **không** đặt trên nền tảng serverless vì `app/main.py` khởi động APScheduler
trong lifespan — job gửi hoá đơn nháp hằng tháng cần một process sống lâu.

## CI/CD trên GitHub Actions

Bốn workflow trong `.github/workflows/`:

| Workflow | Kích hoạt | Làm gì |
|---|---|---|
| `ci.yml` | mọi push, mọi PR | ruff + mypy + pytest (kèm service Mongo 7), oxlint + tsc + vitest + build |
| `deploy.yml` | push vào `main`, hoặc bấm tay | gọi lại `ci.yml`, xanh mới deploy backend lên Render và frontend lên Vercel |
| `admin-ops.yml` | chỉ bấm tay | chạy `seed`, `set_admin_password`, `set_admin_email`, `reset_invoice_draft`, `set_contract_email` trên database production |
| `invoice-dispatch.yml` | 01:00 UTC ngày 5 hằng tháng, hoặc bấm tay | `POST /api/v1/invoices/dispatch` — job gửi hoá đơn nháp |

`deploy.yml` gọi `ci.yml` như reusable workflow, nên bộ kiểm tra chỉ có một định
nghĩa và **không có đường nào đưa code chưa qua test lên production**. Vì thế
`render.yaml` đặt `autoDeploy: false` và `vercel.json` tắt git deployment cho nhánh
`main` — bật lại một trong hai là mở lại đúng cái cửa đó.

### Secret cần đặt

Tất cả nằm trong **Settings → Environments → `production`** của repo (tạo environment
tên `production`, thêm required reviewers nếu muốn mỗi lần deploy phải có người duyệt).

| Tên | Loại | Lấy ở đâu |
|---|---|---|
| `RENDER_DEPLOY_HOOK_URL` | secret | Render → service → Settings → Deploy Hook |
| `VERCEL_TOKEN` | secret | Vercel → Account Settings → Tokens |
| `VERCEL_ORG_ID` | secret | `.vercel/project.json` sau khi chạy `npx vercel link` |
| `VERCEL_PROJECT_ID` | secret | cùng file trên |
| `MONGODB_URL` | secret | connection string Atlas — chỉ `admin-ops.yml` dùng |
| `SEED_ADMIN_PASSWORD` | secret | mật khẩu admin muốn đặt |
| `CRON_SECRET` | secret | tự sinh, phải trùng với `CRON_SECRET` ở dashboard Render |
| `RENDER_API_URL` | variable | `https://demo-claude-r8ml.onrender.com` (không có `/api`) |
| `RENDER_HEALTH_URL` | variable | `https://demo-claude-r8ml.onrender.com/api/v1/health` |
| `MONGODB_DB` | variable | mặc định `motel` nếu bỏ trống |
| `SEED_ADMIN_USERNAME` | variable | mặc định `admin` |
| `SEED_ADMIN_EMAIL` | variable | email của tài khoản admin |

Biến runtime của backend (`MONGODB_URL`, `BREVO_API_KEY`, `JWT_SECRET`) vẫn nằm ở dashboard
Render, không đi qua Actions — deploy hook chỉ bảo Render build lại.

### Đổi mật khẩu admin mà không lộ ra ngoài

Đây là lý do có `admin-ops.yml`: đổi secret `SEED_ADMIN_PASSWORD` trong repo, rồi
Actions → **Admin ops** → Run workflow → chọn `set-admin-password`. Connection string
Atlas và mật khẩu không bao giờ xuất hiện trong shell history, trong file, hay trong
log — GitHub che mọi secret in ra, còn các script vốn đã chỉ in tên biến.

Nếu một credential đã từng lọt ra ngoài thì **xoay nó**, đừng chỉ xoá dòng đó đi:
commit cũ vẫn còn trong lịch sử git. Xoay = đổi mật khẩu database user trên Atlas, tạo
token Vercel mới, sinh lại deploy hook của Render, rồi cập nhật secret ở đây.

## Thứ tự

Backend phải có URL trước thì mới điền được vào `vercel.json`.

### 1. MongoDB Atlas

1. Tạo một cluster free (M0).
2. Tạo database user, và trong Network Access cho phép `0.0.0.0/0` — Render không
   cấp IP tĩnh ở gói free.
3. Lấy connection string dạng `mongodb+srv://...`. Driver đọc được `+srv` vì
   `dnspython` đi kèm `email-validator` trong `requirements.txt`.

Index được tạo tự động: `app/db/mongo.py` gọi `connect()` lúc khởi động và dựng mọi
index mà truy vấn dựa vào.

### 2. Backend trên Render

`render.yaml` ở gốc repo là blueprint. Trên Render: **New → Blueprint**, trỏ vào repo
này, rồi điền các biến `sync: false`:

| Biến | Giá trị |
|---|---|
| `MONGODB_URL` | Connection string Atlas ở bước 1 |
| `PUBLIC_BASE_URL` | Đã có sẵn trong `render.yaml`: `https://claudedom.vercel.app` |
| `CORS_ORIGINS` | Đã có sẵn trong `render.yaml` — nhớ giữ dạng mảng JSON nếu đổi |
| `BREVO_API_KEY` | API key ở brevo.com → SMTP & API → API Keys (v3). Bỏ trống nếu chưa cần gửi mail thật |
| `EMAIL_FROM` | Địa chỉ gửi, phải là sender đã verify trong Brevo (Senders, Domains & Dedicated IPs). Một địa chỉ email đã verify là đủ, không cần domain, và gửi được tới mọi người nhận (gói free 300 mail/ngày) |

Thiếu **một trong hai** biến trên thì mailer ở chế độ ghi log, và log nói rõ thiếu biến
nào. Đó là lựa chọn có chủ ý: `EMAIL_FROM` từng có default `no-reply@motel.local`, và
một bản deploy quên đặt biến trông y như đang chạy tốt trong khi Brevo từ chối mọi thư
vì sender chưa verify.

`JWT_SECRET` để Render tự sinh. **Đổi nó sau này sẽ làm mọi token hiện có hết hiệu lực.**

Bỏ trống `BREVO_API_KEY` thì `services/email.py` ghi log nội dung thay vì gửi — luồng
ký hợp đồng và gửi hoá đơn vẫn chạy được đầy đủ.

> **Đừng quay lại SMTP.** Render chặn outbound 25/465/587 ở tầng network trên gói free:
> kết nối không bị từ chối mà rơi vào hư không, nên mỗi lần gửi treo đúng 60 giây rồi
> ném `SMTPConnectTimeoutError`. Đổi port hay đổi chế độ TLS không cứu được. Đó là lý do
> mailer đi qua HTTPS.

> **Gói free ngủ sau 15 phút không có request.** Scheduler chỉ chạy khi process còn
> sống, nên job hoá đơn hằng tháng không bao giờ nổ trên gói free. Vì thế `render.yaml`
> đặt `SCHEDULER_ENABLED=false`, và workflow `invoice-dispatch.yml` gọi
> `POST /api/v1/invoices/dispatch` thay cho nó. Nâng lên Starter thì đổi
> `SCHEDULER_ENABLED` về `true` **và** tắt workflow đó — đừng chạy song song cả hai.

`CRON_SECRET` bảo vệ endpoint dispatch: sinh một chuỗi ngẫu nhiên
(`openssl rand -hex 32`), dán vào dashboard Render **và** vào GitHub Secret cùng tên.
Để trống thì endpoint từ chối mọi request, không bao giờ mở.

Kiểm tra: `curl https://<service>.onrender.com/api/v1/health` phải trả
`{"data":{"status":"ok","version":"..."}}`.

### 3. Frontend trên Vercel

`vercel.json` đã trỏ sẵn `/api/*` sang backend trên Render. Đổi backend sang host khác
thì sửa đúng một dòng `destination` ở đó — không có chỗ thứ hai.

Lần đầu phải link project từ máy bạn để lấy `VERCEL_ORG_ID` / `VERCEL_PROJECT_ID`;
sau đó mọi bản deploy đi qua `deploy.yml`.

```bash
npx vercel login      # xác thực — tự chạy, đừng để agent làm thay
npx vercel link       # ghi .vercel/project.json (đã bị .gitignore bỏ qua)
npx vercel --prod     # chỉ khi cần deploy tay
```

Rewrite thứ hai (`/:path*` → `/index.html`) là SPA fallback: thiếu nó thì F5 ở
`/admin/rooms` hay mở thẳng link xác thực email sẽ ra 404.

### 4. Nối ngược lại

`render.yaml` đã trỏ sẵn `PUBLIC_BASE_URL` và `CORS_ORIGINS` sang
`https://claudedom.vercel.app`. Đổi domain thì sửa hai dòng đó rồi deploy lại backend.

**`vercel.json` phải có mặt trên nhánh mà Vercel build**, và Root Directory của project
phải là gốc repo — không phải `frontend/`. Đặt sai chỗ thì Vercel bỏ qua file này:
trang chủ vẫn lên, nhưng `/api/*` và mọi đường dẫn con của SPA đều trả 404.

### 5. Dữ liệu demo (tuỳ chọn)

`scripts/seed.py` chạy lại được nhiều lần. Chạy từ máy bạn, trỏ vào Atlas:

```bash
cd backend
MONGODB_URL='mongodb+srv://...' .venv/bin/python -m scripts.seed
```

Tạo một admin, tám phòng, năm hợp đồng, ba kỳ đã xuất hoá đơn. Không có dữ liệu phòng
thì trang chủ hiện trạng thái rỗng và dải toà nhà đếm ra 0.

`SEED_ADMIN_PASSWORD` bắt buộc phải có, seed từ chối chạy nếu thiếu — xem rule
`.claude/rules/secrets-from-env.md`.

### 6. Xoay thông tin đăng nhập admin trên Atlas

`seed.py` chỉ **tạo** operator, gặp tài khoản đã tồn tại thì bỏ qua, nên nó không sửa
được tài khoản có sẵn. Hai script riêng làm việc đó.

**Cách nên dùng là workflow `Admin ops`** ở mục CI/CD bên trên — không phải dán
connection string vào terminal. Phần dưới đây là đường chạy tay, giữ lại cho lúc gỡ lỗi:

```bash
cd backend

# Đổi mật khẩu
MONGODB_URL='mongodb+srv://...' \
  SEED_ADMIN_EMAIL='admin@smart.dev' \
  SEED_ADMIN_PASSWORD='<mật khẩu mới>' \
  .venv/bin/python -m scripts.set_admin_password

# Đổi email (tìm tài khoản theo SEED_ADMIN_USERNAME, mặc định "admin")
MONGODB_URL='mongodb+srv://...' \
  SEED_ADMIN_EMAIL='admin@smart.dev' \
  .venv/bin/python -m scripts.set_admin_email
```

Cả hai in ra tên database đang tác động trước khi ghi, và không in mật khẩu. Chạy lại
là vô hại: `set_admin_email` báo "already …; nothing to do" nếu email đã đúng.

Đừng dán connection string Atlas vào chỗ nào được commit — nó chỉ nên xuất hiện trong
shell của bạn và trong dashboard Render.

## Kiểm tra sau khi deploy

1. Trang chủ không hiện banner "API unreachable".
2. Lưới phòng có phòng, dải toà nhà hiện đúng số phòng.
3. Gửi form giữ chỗ → hiện thông báo thành công.
4. Đăng nhập được vào `/admin`, F5 giữa chừng không bị đá về màn hình đăng nhập.

## Phát hành quyền manager theo tòa

1. Trước khi khởi động bản mới, sao lưu database và diễn tập trên bản sao. Đối chiếu các tài khoản admin hiện hữu với người vận hành vì phiên bản cũ cho phép tự đăng ký admin. Xác nhận đăng nhập được với ít nhất một admin hợp lệ. Với hệ thống mới, xem mục seed ở trên để tạo admin đầu tiên và lưu ý seed có tạo dữ liệu mẫu.
2. Chuẩn bị danh sách email manager, ID tòa, mức quyền xem hoặc sửa. Manager cũ thiếu danh sách quyền sẽ không thấy dữ liệu theo tòa cho đến khi được cấp quyền.
3. Trên bản sao, đối chiếu `building_id` của phòng, hợp đồng, chỉ số, hóa đơn và thông báo trả phòng. Lần theo `contract_id` và `room_id` để kiểm tra tòa lịch sử. Tách riêng bản ghi thiếu quan hệ hoặc có tòa mâu thuẫn, ghi lại collection và ID để admin đối soát trước phát hành. Kiểm tra cả bước khởi tạo tòa mặc định khi khởi động. Chỉ điền tòa khi xác minh được nguồn.
4. Phát hành backend và frontend cùng đợt. Xác nhận đường dẫn đăng ký cũ không còn form và API đăng ký đã gỡ. Tại Quản lý người dùng, admin tạo manager bằng tên đăng nhập, email và mật khẩu. Gán từng tòa và lưu mức quyền. Với tài khoản đã có, chỉnh quyền trực tiếp trên dòng tài khoản. Khách thuê tiếp tục nhận tài khoản qua hợp đồng.
5. Kiểm tra manager chưa được gán tòa, một tòa tự chọn, đúng hai tòa hiển thị gộp, từ ba tòa có bộ chọn. Kiểm tra một manager có hai mức quyền khác nhau, kể cả tải tài liệu, gửi hóa đơn và thanh toán. Thu hồi quyền và dùng phiên cũ để xác nhận request kế tiếp bị giới hạn. Kiểm tra lại quyền của admin và cổng khách thuê.

Khi khởi động, hệ thống đối chiếu tòa của hợp đồng, chỉ số, hóa đơn và thông báo trả phòng với phòng và hợp đồng liên quan. Nếu phát hiện xung đột, hệ thống lưu ID cũ vào `unverified_building_id`, đặt `building_id` thành `null` và loại dòng đó khỏi phạm vi manager. Kiểm tra cảnh báo `Unresolved building` theo collection và ID. Sau khi đối chiếu hồ sơ gốc, người vận hành cần khôi phục `building_id` chính xác, xóa dấu `unverified_building_id` tương ứng và kiểm tra lại quyền.

## Phát hành đổi mật khẩu và hồ sơ hợp đồng

Trước khi triển khai, kiểm tra dữ liệu hiện hữu có nhiều hợp đồng ở trạng thái `active`, `expiring` hoặc `overdue` cho cùng một phòng hay không. Backend tạo index `live_contract_room` khi khởi động. Nếu truy vấn sau trả kết quả, đối chiếu hợp đồng từng phòng trước khi triển khai để index có thể được tạo.

```javascript
db.contracts.aggregate([
  { $match: { status: { $in: ["active", "expiring", "overdue"] } } },
  { $group: { _id: "$room_id", contracts: { $push: "$_id" }, count: { $sum: 1 } } },
  { $match: { count: { $gt: 1 } } }
])
```

Backend tự tạo index cho collection `contract_intakes`. Tài khoản hiện có vẫn đăng nhập được với phiên bản xác thực mặc định, và mỗi lần đổi mật khẩu sẽ thu hồi các phiên cũ của tài khoản đó.

Nếu hồ sơ ở trạng thái `approving` sau khi máy chủ gặp gián đoạn, mở lại hồ sơ và thử duyệt lại. Hệ thống kiểm tra hợp đồng theo ID đã dành trước. Nếu các bản ghi vẫn chưa nhất quán, đối chiếu hồ sơ, hợp đồng, phòng và liên kết tài khoản với ID đó trước khi thao tác tiếp.

Form khách thuê yêu cầu đồng ý với chính sách An Cư Home trước khi nhận hồ sơ. CMS hiển thị từng lần đồng ý trong chi tiết hồ sơ. Khi cập nhật nội dung chính sách, đổi phiên bản trong `backend/app/core/intake_policy.py` để backend yêu cầu khách đọc bản mới trước khi gửi.

Thời hạn lưu công bố là 6 tháng kể từ ngày đóng hoặc hủy hồ sơ chưa ký, hoặc 6 tháng kể từ ngày kết thúc hợp đồng đã ký. Người vận hành đối chiếu và xử lý hồ sơ hết hạn theo quy trình lưu trữ của An Cư Home, bao gồm các trường hợp phải giữ lâu hơn. Bản phát hành này chưa có tác vụ tự động xóa dữ liệu.

## Cài đặt vận hành theo tòa

Admin mở **Tòa nhà → Cài đặt** để chọn người phụ trách, số điện thoại/Zalo, thông tin Bên A, mẫu Word và tài khoản nhận tiền. Chỉ Manager đã được gán tòa mới xuất hiện để chọn làm đầu mối của tòa. Việc chọn người phụ trách không tự cấp thêm quyền tài khoản.

Mẫu Word có hai lựa chọn đi kèm ứng dụng. Kiểm tra bản xuất thử có đúng Bên A, tòa, số phòng và các phần phụ lục trước khi dùng mẫu mới. Giữ nguyên phiên bản mẫu đã phát hành khi bổ sung mẫu về sau, để hợp đồng đã tạo có thể xuất lại theo đúng phiên bản.

Đối chiếu tên ngân hàng, mã BIN, tài khoản và chủ tài khoản của từng tòa trước khi gửi hóa đơn. Quét QR trên email test và kiểm tra bên nhận ngay trong ứng dụng ngân hàng. Thông tin nhận tiền được lưu trước lần gửi đầu tiên để lần gửi lại có cùng thông tin. Nếu chưa xác định được email đã đến hay chưa, hệ thống giữ nguyên số tiền đã gửi và cho phép thử gửi lại. Nếu nhà cung cấp xác nhận từ chối lần gửi đầu tiên, hóa đơn nháp vẫn chỉnh được. Trước khi phát hành trên môi trường thật, kiểm tra cả tòa đã có cấu hình riêng và tòa còn dùng mặc định của hệ thống.

Ứng dụng tiếp tục dùng nguyên mẫu Word đã triển khai trước đây để xuất lại hợp đồng cũ. Chỉ đặt `LEGACY_CONTRACT_TEMPLATE_PATH` khi cần dùng một bản lịch sử khác từ vùng lưu trữ riêng của backend. Cấu hình Bên A và địa chỉ tòa được lưu khi tạo hợp đồng mới. Tòa 1 mặc định dùng địa chỉ trong mẫu cũ cho đến khi Admin điền địa chỉ trong danh sách tòa nhà.
