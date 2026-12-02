# Nút liên hệ Zalo trên trang chủ — thiết kế

Trạng thái: **đã duyệt** (2026-12-02).

## Mục đích
Người đang tìm phòng muốn hỏi nhanh tư vấn viên mà không phải điền form rồi chờ gọi lại.
Một nút Zalo cố định ở góc dưới trang chủ mở thẳng cuộc trò chuyện Zalo với tư vấn viên.

## Mục tiêu / không mục tiêu
- Mục tiêu: một nút nổi chỉ ở trang chủ, bấm mở Zalo với số của tư vấn viên.
- Không làm: chat bot tự trả lời; hộp chat tự xây trong trang (cần hộp thư cho nhân viên và
  server luôn thức, mà Render gói free ngủ sau 15 phút); thay form "Đăng ký giữ chỗ".
- Anti-goal: thêm màu nhấn thứ ba (xanh Zalo) làm vỡ `design-system`.

## Ràng buộc
- `no-hardcoded-strings`: chữ hiển thị vào `strings.ts`, số và link Zalo vào `config.ts`.
- `frontend-architecture`: nút là molecule, không chạm Redux, nhận dữ liệu qua props/hằng.
- `design-system`: chỉ dùng token màu có sẵn (nền `--orange-600`, chữ/icon `--slate-900`),
  bo `--radius-pill`, bóng `--shadow-md`; mọi hiệu ứng tắt trong block
  `prefers-reduced-motion` có sẵn.
- `SiteLayout` cũng được `/tenant` và `/tenant/profile` dùng, nên nút KHÔNG gắn cứng vào
  layout: chỉ trang chủ truyền vào.

## Phương án đã cân nhắc
1. **Nút Zalo nổi (chọn)**: rẻ, không cần backend, chạy được khi server ngủ, thông báo nằm
   trên app Zalo của tư vấn viên.
2. Widget Zalo OA chính thức: cần đăng ký OA, nhúng script bên thứ ba, màu xanh Zalo.
   Để dành nếu sau này có OA.
3. Chat tự xây (WebSocket + hộp thư CMS): đắt, hỏng khi Render ngủ. Loại.

## Quyết định
- Link: `https://zalo.me/<số>`, mở tab mới (`target="_blank"`, `rel="noopener noreferrer"`).
- Số: người dùng đưa `+8108099855881`. **Quyết định của builder, cần người dùng xác nhận**:
  đây là số Nhật `+81 80 9985 5881` viết thừa số 0 đầu; Zalo cần dạng quốc tế bỏ 0 nên
  dùng `818099855881`.
- Nhãn hiển thị "Chat Zalo", `aria-label` rõ nghĩa. Góc dưới phải, chừa safe-area trên điện
  thoại và không che nút cuối trang.
- Icon mới `chat` (bong bóng thoại) trong `Icon.tsx`, vẽ cùng nét với bộ có sẵn.

## Để builder quyết
Kích thước chính xác, khoảng cách tới mép, hiệu ứng hover (nhỏ, tắt khi reduced-motion).
