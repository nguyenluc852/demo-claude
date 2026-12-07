# In hợp đồng cho thuê ra file Word — thiết kế

Trạng thái: **đã duyệt** (người dùng "duyệt, lên plan đi", 2026-12-07). Các điểm đánh dấu *(quyết định của builder)* là lựa chọn của mình, cần người dùng xem lại.

## Mục đích
Chủ trọ có sẵn file mẫu `HỢP ĐỒNG CHO THUÊ PHÒNG TRỌ.docx` (hợp đồng 17 điều + 3 phụ lục, đã dùng thật). Ở CMS, từ một hợp đồng đã ký, bấm một nút để tải về file Word đã điền sẵn thông tin hệ thống đang có, rồi in và ký.

## Mục tiêu / không mục tiêu
- Mục tiêu: nút "In hợp đồng" ở CMS tải về `.docx` sinh từ file mẫu; chỉ điền vào chỗ chấm `……`. Chữ do hệ thống điền được in đậm (yêu cầu sau của người dùng); mọi chữ khác giữ nguyên.
- **Ràng buộc cứng (người dùng): tuyệt đối không sửa format file mẫu.** Chữ cố định, đoạn, font, bảng, đánh số, lề, footer, phụ lục giữ nguyên từng byte ngoài các ô được điền.
- Không làm: khách thuê tự tải hợp đồng ở cổng khách; xuất PDF; sửa nội dung điều khoản; thêm field mới (ngày sinh, nghề nghiệp, địa chỉ thường trú, nơi cấp CCCD, số hợp đồng, người đại diện và tài khoản Bên A) vào hệ thống.
- Anti-goal: file ra khác mẫu về định dạng; điền sai dữ liệu vào ô; bịa giá trị cho chỗ hệ thống không có dữ liệu.

## Quyết định (người dùng đã nói)
- **Chỗ nào hệ thống không có dữ liệu thì để nguyên chỗ chấm để viết tay**, chỉ điền phần có dữ liệu.
- **Địa chỉ đổi thành "Số nhà 1 ngách 75/8 Phú Đô, Từ Liêm, Hà Nội"**, thay chữ cứng "9 ngách 8/11/36/89 (Phú Đô)" của mẫu ở mọi chỗ mẫu nêu địa chỉ nhà trọ: Điều 1, dòng "tại số …" đầu hợp đồng, "Địa điểm" của Phụ lục 01, dòng giới thiệu Phụ lục 02. **Đây là sửa chữ một lần trực tiếp trong file mẫu (chỉ thay chữ, không đụng định dạng), không phải hằng trong code**, để sau này đổi địa chỉ chỉ cần thay file mẫu.
- **Cập nhật mẫu về sau = thay file `.docx`, không sửa code** (người dùng đang xóa tạm phần Bên A và sẽ sửa mẫu). Ô cần điền được tìm theo chữ nhãn; không tìm thấy nhãn thì bỏ qua ô đó, việc in không hỏng; test trên file mẫu đi kèm repo báo đỏ nếu mất ô nào.

## Điền gì, từ đâu
| Ô trong mẫu | Nguồn |
|---|---|
| Ngày ký (ngày/tháng/năm) | ngày in |
| Bên B: họ tên, CCCD, điện thoại, số người ở | hợp đồng (`tenant_name`, `tenant_id_card`, `tenant_phone`, `occupants`) |
| Bên B: ngày cấp và nơi cấp CCCD, ngày sinh, nghề nghiệp, địa chỉ thường trú | hợp đồng (`tenant_id_card_date`, `tenant_id_card_place`, `tenant_birth_date`, `tenant_occupation`, `tenant_address`), nhập ở form hợp đồng, đều tùy chọn |
| Số xe máy, biển số xe | danh sách xe đã khai của hợp đồng (các biển cách nhau dấu phẩy; chưa khai thì để trống) |
| Họ tên người ở cùng (4 dòng) | danh sách người ở cùng; "Sinh năm" để trống |
| Số phòng, tầng, diện tích | phòng |
| Số tháng, từ ngày, đến hết ngày | hợp đồng (`start_date`, `end_date`); số tháng làm tròn theo khoảng ngày |
| Giá thuê (số và chữ) | giá phòng của hợp đồng |
| Tiền đặt cọc | `deposit` |
| Điện, nước, wifi | bảng giá của tòa chứa phòng; wifi tính theo phòng (mặc định) thì chữ "Người" của mẫu đổi thành "Phòng" |
| Phí dịch vụ chung | phí vệ sinh & rác (`sanitation`) của bảng giá; tính theo phòng/tháng thì chữ "người" của mẫu đổi thành "phòng" |
| Phí xe điện | từ số xe điện của hợp đồng và giá dịch vụ xe điện *(số xe bằng 0 thì in đơn giá một xe, không nhân)* |
| Số tiền Phụ lục 01, danh mục tài sản | giữ nguyên chữ của mẫu |

**Để trống (không có dữ liệu):** số hợp đồng; Bên A (người đại diện, điện thoại, tài khoản); năm sinh người ở cùng; phí gửi xe; ngày bàn giao; ngày hiệu lực khác ngày ký; ngày và chỉ số công tơ ở Phụ lục 01; cột "Tình trạng khi bàn giao".

## Phương án đã cân nhắc
1. **Sửa trực tiếp `document.xml` của mẫu, thay đúng từng đoạn chữ chấm (chọn)**: giữ nguyên mọi thứ khác, không thêm thư viện nặng, kiểm chứng được bằng cách so XML.
2. Chèn placeholder `{{...}}` vào mẫu rồi dùng thư viện template: sửa chính file mẫu, trái ràng buộc cứng.
3. Dựng lại hợp đồng bằng python-docx/PDF: không giữ được định dạng của mẫu.

## Thiết kế
- File mẫu nằm trong repo (`backend/app/templates/`), không bị sửa.
- Mẫu tách chữ thành nhiều đoạn nhỏ (ví dụ `…` nằm riêng một đoạn), nên mỗi ô điền được khai báo là *nhãn + vị trí chỗ chấm*, thay đoạn chấm bằng giá trị và giữ nguyên định dạng của đoạn đó. Chỗ chấm thừa kề bên (nếu có) được xóa để dòng không bị lặp chấm.
- Backend: `GET /contracts/{id}/document` (nhân viên mới gọi được, theo `auth-and-roles`), trả bytes `.docx` — ngoại lệ không phải envelope JSON, như PDF hóa đơn; ghi vào rule `api-contract`. Dịch vụ dựng file nằm ở tầng `services/`, route mỏng. Tên file tải về do frontend đặt theo số phòng (`hop-dong-<số phòng>.docx`), giống cách tải PDF hóa đơn; header `Content-Disposition` của backend (có thêm tên khách) chỉ có tác dụng khi gọi thẳng URL.
- Tiền bằng chữ: viết một helper đọc số tiếng Việt trong `common/` (chưa có).
- Frontend: nút "In hợp đồng" ở màn chi tiết/ hàng của hợp đồng, có trạng thái `loading` chống bấm đúp; chuỗi trong `strings.ts`, đường dẫn trong `api.ts`.
- Kiểm chứng: test đối chiếu — với mọi đoạn không nằm trong danh sách ô điền, XML phải giống mẫu từng byte; mỗi ô điền có test; ô thiếu dữ liệu vẫn giữ nguyên chỗ chấm; file mở được bằng python-docx.

## Để builder quyết
Cách cắt số tháng, định dạng ngày (`dd/mm/yyyy`), định dạng tiền (`6.000.000`), tên file tải về, vị trí chính xác của nút trên giao diện.
