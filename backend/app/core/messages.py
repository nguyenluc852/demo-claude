"""Every human-readable string returned by the API.

Routes and services must reference these constants, never inline text.
"""

from typing import Final


class ErrorCode:
    NOT_FOUND: Final = "NOT_FOUND"
    VALIDATION_ERROR: Final = "VALIDATION_ERROR"
    CONFLICT: Final = "CONFLICT"
    INTERNAL_ERROR: Final = "INTERNAL_ERROR"
    UNAUTHORIZED: Final = "UNAUTHORIZED"
    FORBIDDEN: Final = "FORBIDDEN"
    BAD_REQUEST: Final = "BAD_REQUEST"
    EMAIL_FAILED: Final = "EMAIL_FAILED"


class ErrorMessage:
    INVALID_GRANTS: Final = "Quyền theo tòa nhà không hợp lệ"
    RECORD_CHANGED: Final = "Dữ liệu đã thay đổi, vui lòng tải lại"
    ITEM_NOT_FOUND: Final = "Item not found"
    ITEM_NAME_TAKEN: Final = "An item with this name already exists"
    VALIDATION_FAILED: Final = "Request validation failed"
    INTERNAL_ERROR: Final = "An unexpected error occurred"

    # Auth
    PASSWORD_MISMATCH: Final = "Mật khẩu xác nhận không khớp"
    PASSWORD_TOO_MANY_BYTES: Final = "Mật khẩu mới vượt quá giới hạn byte"
    CURRENT_PASSWORD_INCORRECT: Final = "Mật khẩu hiện tại không đúng"
    PASSWORD_UNCHANGED: Final = "Mật khẩu mới phải khác mật khẩu hiện tại"
    INVALID_CREDENTIALS: Final = "Email hoặc mật khẩu không đúng"
    EMAIL_TAKEN: Final = "Email này đã được đăng ký"
    USERNAME_TAKEN: Final = "Tên đăng nhập này đã tồn tại"
    NOT_AUTHENTICATED: Final = "Bạn cần đăng nhập để tiếp tục"
    INVALID_TOKEN: Final = "Phiên đăng nhập không hợp lệ hoặc đã hết hạn"
    FORBIDDEN: Final = "Bạn không có quyền thực hiện thao tác này"
    EMAIL_NOT_VERIFIED: Final = "Email chưa được xác minh. Vui lòng kiểm tra hộp thư."
    INVALID_VERIFICATION_TOKEN: Final = "Liên kết xác minh không hợp lệ hoặc đã được dùng"
    USER_NOT_FOUND: Final = "Không tìm thấy tài khoản"
    CANNOT_DELETE_SELF: Final = "Không thể xóa tài khoản đang đăng nhập"
    INVALID_CRON_SECRET: Final = "Khóa lập lịch không hợp lệ"
    EMAIL_SEND_FAILED: Final = "Không gửi được email. Vui lòng thử lại sau."

    # Rooms
    ROOM_NOT_FOUND: Final = "Không tìm thấy phòng"
    ROOM_NUMBER_TAKEN: Final = "Số phòng này đã tồn tại"
    ROOM_HAS_ACTIVE_CONTRACT: Final = "Phòng đang có hợp đồng hiệu lực, không thể xóa"
    ROOM_BUILDING_LOCKED: Final = (
        "Phòng đã từng có hợp đồng, không thể chuyển sang tòa khác"
    )

    # Buildings
    BUILDING_MANAGER_NOT_ASSIGNED: Final = (
        "Quản lý phải được phân quyền tại tòa nhà này"
    )
    BUILDING_BANK_BIN_INVALID: Final = "Mã BIN ngân hàng chưa được hỗ trợ"
    BUILDING_NOT_FOUND: Final = "Không tìm thấy tòa nhà"
    BUILDING_HAS_ROOMS: Final = "Tòa nhà còn phòng, không thể xóa"
    BUILDING_NAME_TAKEN: Final = "Tên tòa nhà đã được dùng"

    # Contracts
    CONTRACT_NOT_FOUND: Final = "Không tìm thấy hợp đồng"
    RESIDENT_NOT_FOUND: Final = "Không tìm thấy người ở cùng"
    VEHICLE_NOT_FOUND: Final = "Không tìm thấy xe"
    RESIDENT_LIMIT_REACHED: Final = "Đã đủ số người ở theo hợp đồng, không thể thêm người ở cùng"
    PLATE_TAKEN: Final = "Biển số này đã được đăng ký cho một xe khác"
    PLATE_INVALID: Final = "Biển số phải gồm 4–15 chữ cái hoặc chữ số"
    RESIDENT_OWNS_VEHICLE: Final = (
        "Người này đang đứng tên một xe, hãy đổi chủ xe hoặc xóa xe trước"
    )
    OWNER_NOT_IN_CONTRACT: Final = (
        "Chủ xe phải là người đứng tên hoặc người ở cùng của hợp đồng này"
    )
    OCCUPANTS_BELOW_RESIDENTS: Final = (
        "Số người ở không được ít hơn số người đã khai trong hợp đồng"
    )
    CONTRACT_NOT_EDITABLE: Final = "Hợp đồng đã chấm dứt, không thể thay đổi thông tin này"
    ROOM_ALREADY_OCCUPIED: Final = "Phòng này đã có hợp đồng đang hiệu lực"
    CONTRACT_END_BEFORE_START: Final = "Ngày hết hạn phải sau ngày bắt đầu"
    CONTRACT_START_IN_PAST: Final = "Ngày bắt đầu hợp đồng mới không được trước hôm nay"

    INTAKE_NOT_FOUND: Final = "Không tìm thấy hồ sơ hợp đồng"
    INTAKE_POLICY_CHANGED: Final = "Chính sách đã thay đổi. Vui lòng mở lại link và đọc bản mới."
    INTAKE_LINK_INVALID: Final = (
        "Liên kết điền hợp đồng không còn hiệu lực. Vui lòng liên hệ quản trị viên."
    )
    INTAKE_ROOM_UNAVAILABLE: Final = "Phòng không còn ở trạng thái trống"
    INTAKE_ROOM_MOVED: Final = "Phòng đã chuyển sang tòa khác kể từ khi gửi lời mời"
    INTAKE_APPROVAL_PENDING: Final = (
        "Hồ sơ đang được duyệt hoặc cần đối soát hợp đồng và tài khoản"
    )

    # Meter readings
    METER_NOT_FOUND: Final = "Không tìm thấy chỉ số của kỳ này"
    METER_BELOW_PREVIOUS: Final = "Chỉ số mới không được nhỏ hơn chỉ số cũ"
    METER_NO_ACTIVE_CONTRACT: Final = "Phòng chưa có hợp đồng hiệu lực để ghi chỉ số"

    # Invoices
    INVOICE_NOT_FOUND: Final = "Không tìm thấy hóa đơn"
    INVOICE_ALREADY_EXISTS: Final = "Hóa đơn của kỳ này đã tồn tại"
    INVOICE_NO_EMAIL: Final = "Hợp đồng chưa có email khách thuê để gửi hóa đơn"
    INVOICE_PERIOD_ISSUED: Final = (
        "Hóa đơn của kỳ này đã được gửi hoặc thanh toán, không thể lưu lại chỉ số"
    )
    INVOICE_PERIOD_OTHER_CONTRACT: Final = (
        "Kỳ này của phòng đã có hóa đơn của hợp đồng trước, "
        "không thể ghi chỉ số kỳ này cho hợp đồng hiện tại"
    )
    PAYMENT_EXCEEDS_TOTAL: Final = "Số tiền thanh toán vượt quá tổng hóa đơn"
    PAYMENT_NEGATIVE: Final = "Số tiền thanh toán không hợp lệ"
    FINAL_INVOICE_DATE_INVALID: Final = "Ngày trả phòng không được trước ngày bắt đầu hợp đồng"
    FINAL_INVOICE_DATE_FUTURE: Final = "Ngày trả phòng không được thuộc kỳ sau kỳ hiện tại"
    FINAL_INVOICE_ALREADY_ISSUED: Final = (
        "Hóa đơn của kỳ này đã được gửi hoặc thanh toán, không thể lập hóa đơn cuối"
    )
    DATE_FORMAT_INVALID: Final = "Ngày phải có dạng YYYY-MM-DD"

    # Services / master data
    SERVICE_NOT_FOUND: Final = "Không tìm thấy dịch vụ"
    SERVICE_CODE_TAKEN: Final = "Mã dịch vụ này đã tồn tại"
    SERVICE_ACTIVE_CANNOT_DELETE: Final = (
        "Dịch vụ đang áp dụng, không thể xóa. Hãy tạm ngưng dịch vụ trước rồi xóa"
    )
    SERVICE_PRICE_MISSING: Final = "Chưa cấu hình đơn giá cho dịch vụ này"

    # Leads
    LEAD_NOT_FOUND: Final = "Không tìm thấy yêu cầu tư vấn"
    LEAD_VISIT_INVALID: Final = "Lịch xem phòng không hợp lệ (giờ xem từ 08:00 đến 20:00)"

    # Tenant portal
    TENANT_NO_CONTRACT: Final = "Tài khoản của bạn chưa được gắn với hợp đồng nào"

    # Move-out notices
    MOVE_OUT_DATE_IN_PAST: Final = "Ngày dự kiến trả phòng không được ở quá khứ"
    MOVE_OUT_NOTICE_NOT_FOUND: Final = "Không tìm thấy thông báo trả phòng"


class SuccessMessage:
    ITEM_CREATED: Final = "Item created"
    ITEM_DELETED: Final = "Item deleted"
    EMAIL_VERIFIED: Final = "Email đã được xác minh. Bạn có thể đăng nhập."
    PASSWORD_CHANGED: Final = "Đã đổi mật khẩu. Vui lòng đăng nhập lại."
    INTAKE_SUBMITTED: Final = "Đã gửi hồ sơ, đang chờ duyệt"
    VERIFICATION_SENT: Final = "Đã gửi lại email xác minh"
    INVOICE_SENT: Final = "Đã gửi hóa đơn tới email khách thuê"
    LEAD_RECEIVED: Final = "Đã nhận thông tin. Chúng tôi sẽ liên hệ với bạn sớm nhất."


class HealthStatus:
    OK: Final = "ok"


class EmailTemplate:
    """Subjects and body copy for outbound mail."""

    INVOICE_SUBJECT: Final = "[Nhà trọ] Hóa đơn phòng {room_number} — kỳ {period}"
    INTAKE_SUBJECT: Final = "[Nhà trọ] Điền thông tin hợp đồng"
    INTAKE_HEADING: Final = "Thông tin hợp đồng thuê phòng"
    INTAKE_INTRO: Final = "Vui lòng điền thông tin theo liên kết bên dưới."
    INTAKE_ACTION: Final = "Điền thông tin hợp đồng"
    VERIFY_SUBJECT: Final = "[Nhà trọ] Xác minh địa chỉ email của bạn"

    VERIFY_HEADING: Final = "Xác minh địa chỉ email"
    VERIFY_SUBTITLE: Final = "Một bước cuối trước khi bạn đăng nhập"
    VERIFY_INTRO: Final = (
        "Tài khoản khách thuê của bạn đã được khởi tạo. "
        "Vui lòng bấm nút bên dưới để xác minh email và đăng nhập hệ thống."
    )
    VERIFY_ACTION: Final = "Xác minh email"
    VERIFY_CREDENTIALS_NOTE: Final = (
        "Tên đăng nhập là email này, mật khẩu mặc định là số điện thoại bạn đã đăng ký."
    )

    INVOICE_HEADING: Final = "Hóa đơn tiền phòng"
    INVOICE_GREETING: Final = "Kính gửi {tenant_name},"
    INVOICE_INTRO: Final = (
        "Dưới đây là chi tiết hóa đơn phòng {room_number} cho kỳ {period}."
    )
    # The headline number is what to transfer, which is not the invoice total
    # whenever anything was already paid or carried over from an earlier period.
    INVOICE_AMOUNT_DUE_LABEL: Final = "Số tiền cần chuyển khoản"
    INVOICE_TOTAL_LABEL: Final = "Tổng hóa đơn kỳ này"
    INVOICE_PAID_LABEL: Final = "Đã thanh toán"
    INVOICE_PREVIOUS_DUE_LABEL: Final = "Còn nợ các kỳ trước"
    INVOICE_CARRY_OVER_NOTE: Final = (
        "Số tiền cần chuyển khoản đã bao gồm phần chưa thanh toán của các kỳ trước."
    )
    INVOICE_DUE_LABEL: Final = "Hạn thanh toán"
    INVOICE_BANK_HEADING: Final = "Thông tin chuyển khoản"
    # Shown to the tenant, so it belongs here rather than in the service that
    # formats it. `{room_number}` and `{period}` become the transfer reference.
    LEGACY_BANK_NAME: Final = "Vikki Digital Bank"
    LEGACY_ACCOUNT_NUMBER: Final = "880336551"
    LEGACY_ACCOUNT_HOLDER: Final = "NGUYEN GIA LONG"
    INVOICE_BANK_LINES: Final = (
        f"Ngân hàng: {LEGACY_BANK_NAME}",
        f"Số tài khoản: {LEGACY_ACCOUNT_NUMBER}",
        f"Chủ tài khoản: {LEGACY_ACCOUNT_HOLDER}",
        "Nội dung: {room_number} {period}",
    )
    INVOICE_CONFIGURED_BANK_LINES: Final = (
        "Ngân hàng: {bank_name}",
        "Số tài khoản: {account_number}",
        "Chủ tài khoản: {account_holder}",
        INVOICE_BANK_LINES[-1],
    )
    INVOICE_QR_HINT: Final = "Quét mã QR bằng app ngân hàng để chuyển khoản"
    INVOICE_QR_ALT: Final = "Mã QR chuyển khoản"

    # Sent when staff record a payment that changes what was collected.
    PAYMENT_SUBJECT_PAID: Final = (
        "[Nhà trọ] Đã nhận đủ tiền phòng {room_number} — kỳ {period}"
    )
    PAYMENT_SUBJECT_PARTIAL: Final = (
        "[Nhà trọ] Đã nhận một phần tiền phòng {room_number} — kỳ {period}"
    )
    PAYMENT_HEADING_PAID: Final = "Đã nhận đủ thanh toán"
    PAYMENT_HEADING_PARTIAL: Final = "Đã nhận một phần thanh toán"
    PAYMENT_INTRO_PAID: Final = (
        "Chúng tôi đã nhận đủ tiền hóa đơn phòng {room_number} kỳ {period}. Cảm ơn bạn."
    )
    PAYMENT_INTRO_PARTIAL: Final = (
        "Chúng tôi đã nhận một phần tiền hóa đơn phòng {room_number} kỳ {period}. "
        "Vui lòng thanh toán phần còn lại trước hạn."
    )
    PAYMENT_RECEIVED_LABEL: Final = "Đã thu"
    PAYMENT_REMAINING_LABEL: Final = "Còn thiếu của kỳ này"
    INVOICE_FOOTER: Final = (
        "Email được gửi tự động từ hệ thống quản lý nhà trọ. Vui lòng không trả lời email này."
    )

    COL_DESCRIPTION: Final = "Khoản mục"
    COL_AMOUNT: Final = "Thành tiền"
    # The PDF prints on A4 and has the width for a full six-column breakdown;
    # the email does not, so only these four are print-only.
    COL_OLD: Final = "Chỉ số cũ"
    COL_NEW: Final = "Chỉ số mới"
    COL_USAGE: Final = "Tiêu thụ"
    COL_UNIT_PRICE: Final = "Đơn giá"
    # The arithmetic behind a line, folded under its name so the table stays two
    # columns wide — a phone cannot scroll an email sideways.
    WORK_METERED: Final = "{old} → {new} · {usage} {unit} × {price}"
    WORK_FIXED: Final = "{quantity} × {price}"
    WORK_RENT: Final = "Giá thuê cố định theo hợp đồng"
    # A final invoice bills rent and fixed fees for the days stayed only.
    WORK_RENT_PRORATED: Final = "Tính theo {days_stayed}/{days_in_period} ngày ở"
    WORK_FIXED_PRORATED: Final = (
        "{quantity} × {price} × {days_stayed}/{days_in_period} ngày"
    )

    ROW_RENT: Final = "Tiền phòng"
    ROW_ELECTRICITY: Final = "Tiền điện"
    ROW_WATER: Final = "Tiền nước"

    CURRENCY_SUFFIX: Final = "đ"


class PdfText:
    """Static copy rendered into the invoice PDF."""

    TITLE: Final = "HOA DON TIEN PHONG"
    ROOM_LABEL: Final = "Phong"
    PERIOD_LABEL: Final = "Ky"
    TENANT_LABEL: Final = "Khach thue"
    ISSUED_LABEL: Final = "Ngay xuat"
    TOTAL_LABEL: Final = "TONG HOA DON KY NAY"
    PAID_LABEL: Final = "DA THANH TOAN"
    PREVIOUS_DUE_LABEL: Final = "CON NO KY TRUOC"
    AMOUNT_DUE_LABEL: Final = "CAN THANH TOAN"
    # A final invoice bills rent and fixed fees for part of the month.
    PRORATION_LABEL: Final = "Tinh theo ngay o"
    PRORATION_VALUE: Final = "{days_stayed}/{days_in_period} ngay"
    FILENAME: Final = "invoice-{room_number}-{period}.pdf"


class ContractDocText:
    BANK_ACCOUNT: Final = "{account_number} - {bank_name} - {account_holder}"
    CONTACT_SEPARATION: Final = " / "
    """Text the printed contract writes into the template's blanks."""

    AMOUNT_IN_WORDS: Final = "{words} đồng"
    EV_FEE: Final = "{price} VNĐ/xe/tháng × {count} xe"
    # No electric vehicle on the contract: the price list's rate alone.
    EV_RATE: Final = "{price} VNĐ/xe/tháng"
    ROOM_UNIT_LOWER: Final = "phòng"
    # A fixed service the template has no line for gets its own line in 5.1.
    EXTRA_LABEL: Final = "● {name}: "
    EXTRA_SUFFIX: Final = " {rate};"
    RATE_PER_MONTH: Final = "VNĐ/tháng"
    RATE_PER_ROOM: Final = "VNĐ/phòng/tháng"
    RATE_PER_PERSON: Final = "VNĐ/người/tháng"
    RATE_PER_EV: Final = "VNĐ/xe/tháng"
    ROOM_UNIT: Final = "Phòng"
    DATE: Final = "{}/{}/{}"
    LIST_SEPARATOR: Final = ", "
    DECIMAL_SEPARATOR: Final = ","
    FILENAME: Final = "hop-dong-{room_number}-{tenant}.docx"
    FILENAME_FALLBACK: Final = "khach"


class MoneyWords:
    """The words `to_words_vi` reads an amount with."""

    DIGITS: Final = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín")
    # Scales of a three-digit group; past "tỷ" they repeat with "tỷ" appended.
    SCALES: Final = ("", "nghìn", "triệu")
    BILLION: Final = "tỷ"
    HUNDRED: Final = "trăm"
    TEN: Final = "mười"
    TENS: Final = "mươi"
    # A zero tens digit before a non-zero unit: "một trăm lẻ một".
    ZERO_TENS: Final = "lẻ"
    # Spoken forms a unit takes after "mươi"/"mười".
    ONE_AFTER_TENS: Final = "mốt"
    FIVE_AFTER_TENS: Final = "lăm"
