from app.schemas.contract_intake import IntakePolicy

INTAKE_POLICY = IntakePolicy(
    version="1.0",
    title="Chính sách xử lý thông tin hồ sơ thuê nhà",
    paragraphs=[
        "An Cư Home tiếp nhận và quản lý hồ sơ. Email liên hệ: nguyenluc1232@gmail.com.",
        "An Cư Home tiếp nhận họ tên, ngày sinh, số CCCD, ngày và nơi cấp nếu có, địa chỉ, "
        "nghề nghiệp, số điện thoại và email liên kết với hồ sơ. Hệ thống ghi lại ngày giờ "
        "và phiên bản chính sách bạn đã đồng ý.",
        "An Cư Home sử dụng thông tin để xem xét hồ sơ thuê, liên hệ nếu cần sửa hoặc bổ sung "
        "thông tin và chuẩn bị hợp đồng. Sau khi hồ sơ được duyệt, An Cư Home sử dụng thông tin "
        "để lập hợp đồng và tạo tài khoản khách thuê. Nhân sự được phân quyền có thể truy cập "
        "hồ sơ để thực hiện các công việc này. Thông tin có thể được cung cấp cho cơ quan "
        "có thẩm quyền khi pháp luật yêu cầu.",
        "Hồ sơ không dẫn đến hợp đồng được lưu trong 6 tháng kể từ ngày đóng hoặc hủy hồ sơ. "
        "Hồ sơ đã ký được lưu trong thời gian thuê và 6 tháng sau khi hợp đồng kết thúc, "
        "trừ trường hợp pháp luật yêu cầu lưu lâu hơn.",
        "Bạn có thể dừng trước khi gửi hồ sơ. Sau khi gửi, bạn có thể liên hệ qua email "
        "nêu trên để yêu cầu xem, sửa, xóa hoặc hạn chế xử lý thông tin, hoặc rút lại sự đồng ý "
        "theo quy định áp dụng.",
    ],
    consent_label=(
        "Tôi đã đọc chính sách phiên bản 1.0 và tự nguyện đồng ý cho An Cư Home xử lý thông tin "
        "cá nhân của tôi để tiếp nhận, xét duyệt hồ sơ và lập hợp đồng thuê theo nội dung trên."
    ),
)
