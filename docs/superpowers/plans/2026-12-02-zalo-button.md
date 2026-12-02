# Nút liên hệ Zalo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thêm nút Zalo nổi ở góc dưới trang chủ để mở chat với tư vấn viên.

**Architecture:** Molecule `ZaloButton` thuần props, nhận link từ hằng số. `SiteLayout` có slot tùy chọn `floating`; chỉ `HomePage` truyền vào, nên trang khách thuê không có nút. Chỉ frontend, không đụng backend.

**Tech Stack:** React 19, TypeScript, Vitest + Testing Library, một file CSS `index.css`.

**Spec:** `docs/superpowers/specs/2026-12-02-zalo-button-design.md`

## Global Constraints

- Chuỗi hiển thị chỉ trong `frontend/src/constants/strings.ts`; số/link Zalo chỉ trong `constants/config.ts`. Test assert vào hằng số, không vào text.
- Số Zalo: `818099855881` (từ `+8108099855881`, bỏ số 0 đầu theo quy ước quốc tế). Link: `https://zalo.me/818099855881`.
- Màu: nền `--orange-600`, chữ/icon `--slate-900`; không thêm màu mới; bo `--radius-pill`; bóng `--shadow-md`. Không viết hex hay `px` bo góc.
- Mọi hiệu ứng tắt trong block `@media (prefers-reduced-motion: reduce)` đã có ở cuối `index.css`; không tạo block thứ hai.
- `erasableSyntaxOnly`: không dùng `enum`. Atomic: molecule không chạm Redux.
- Nhánh `feat/zalo-contact` từ `develop`; commit tiếng Việt, không tiền tố Conventional Commits; chạy `npm test`, `npm run typecheck`, `npm run lint` trước khi commit.

## Review Focus

- `/tenant` và `/tenant/profile` dùng chung `SiteLayout`: không được hiện nút Zalo (test ở Task 2).
- Link mở tab mới phải có `rel` chứa `noopener` (test ở Task 1).
- Nút phải có tên truy cập (screen reader), không chỉ icon (test ở Task 1).
- Nút không che nội dung cuối trang trên màn hình hẹp (kiểm tay ở Task 2, ≤640px).

---

### Task 1: Hằng số, icon và molecule `ZaloButton`

**Files:**
- Modify: `frontend/src/constants/config.ts` (thêm `ZALO_PHONE`, `ZALO_URL`)
- Modify: `frontend/src/constants/strings.ts` (trong `home`: `zaloLabel: 'Chat Zalo'`, `zaloAria: 'Chat với tư vấn viên qua Zalo'`)
- Modify: `frontend/src/components/atoms/Icon.tsx` (thêm path `chat` vào `PATHS`)
- Create: `frontend/src/components/molecules/ZaloButton.tsx`, `ZaloButton.test.tsx`
- Modify: `frontend/src/components/molecules/index.ts` (export)

**Interfaces:**
- Produces: `ZALO_PHONE: '818099855881'`, `ZALO_URL: string` (từ `config.ts`); `ZaloButton(): JSX.Element` không props; `IconName` gồm `'chat'`.

- [ ] **Step 1: Viết test thất bại** `ZaloButton.test.tsx` (render thẳng bằng `render`, không cần store):
  - `it('links to the advisor Zalo chat')`: `getByRole('link', { name: STRINGS.home.zaloAria })` có `href` = `ZALO_URL`.
  - `it('opens in a new tab without leaking the opener')`: `target` = `_blank`, `rel` chứa `noopener`.
  - `it('shows the visible label')`: `getByText(STRINGS.home.zaloLabel)`.
- [ ] **Step 2: Chạy** `cd frontend && npm test -- ZaloButton` — Expected: FAIL (module chưa có).
- [ ] **Step 3: Cài đặt** hằng số, chuỗi, icon `chat` và `ZaloButton` (thẻ `<a className="zalo-fab" ...>` chứa `<Icon name="chat" />` và nhãn); export trong `molecules/index.ts`.
- [ ] **Step 4: Chạy lại** `npm test -- ZaloButton` — Expected: PASS; rồi `npm run typecheck && npm run lint` sạch.
- [ ] **Step 5: Commit** `git add` đúng các file trên; message: "Thêm nút Zalo: hằng số, icon chat và molecule ZaloButton".

### Task 2: Gắn vào trang chủ, CSS, kiểm tra

**Files:**
- Modify: `frontend/src/components/templates/SiteLayout.tsx` (prop tùy chọn `floating?: ReactNode`, render sau `{footer}`)
- Modify: `frontend/src/pages/HomePage.tsx` (truyền `floating={<ZaloButton />}`)
- Modify: `frontend/src/index.css` (`.zalo-fab`: `position: fixed`, góc dưới phải theo `--space-*` và `env(safe-area-inset-bottom)`, nền `--orange-600`, chữ `--slate-900`, `--radius-pill`, `--shadow-md`, z-index trên nội dung; hover nhẹ; thêm `.zalo-fab` vào block reduced-motion hiện có)
- Test: `frontend/src/components/templates/SiteLayout.test.tsx` (tạo mới)

**Interfaces:**
- Consumes: `ZaloButton` từ Task 1.
- Produces: `SiteLayout` nhận thêm `floating?: ReactNode`.

- [ ] **Step 1: Viết test thất bại** `SiteLayout.test.tsx`: (a) có `floating` thì nội dung đó có trong DOM; (b) không truyền `floating` thì không có phần tử nào của slot (dùng phần tử giả có `data-testid`).
- [ ] **Step 2: Chạy** `npm test -- SiteLayout` — Expected: FAIL.
- [ ] **Step 3: Cài đặt** prop `floating` trong `SiteLayout`, truyền từ `HomePage`, viết CSS như trên.
- [ ] **Step 4: Chạy** `npm test && npm run typecheck && npm run lint` — Expected: toàn bộ xanh.
- [ ] **Step 5: Kiểm tay** (`make dev-api`, `make dev-web`, mở `/`): nút hiện góc dưới phải; bấm mở `https://zalo.me/818099855881` ở tab mới; ở ≤640px không che nút gửi form liên hệ; `/tenant` không có nút; bật "Reduce motion" thì không còn hiệu ứng.
- [ ] **Step 6: Commit** các file trên; message: "Gắn nút Zalo vào trang chủ qua slot floating của SiteLayout".
