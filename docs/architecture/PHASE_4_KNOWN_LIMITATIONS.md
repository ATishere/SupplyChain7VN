# Phase 4 — Giới hạn đã biết

## TiDB: CHECK (quan trọng, CHƯA xử lý)
`tidb_enable_check_constraint` mặc định TẮT; khi tắt, CHECK bị bỏ hẳn lúc tạo bảng. DB nạp schema lúc đó chỉ có
CHECK do migration thêm sau khi bật: diễn tập cho 20 trên 74. Trước khi migrate: `SET GLOBAL
tidb_enable_check_constraint = ON;`. `migrate.py` chưa tự kiểm biến này và chưa có công cụ bổ sung CHECK thiếu.
Kiểm (chỉ đọc):
`SELECT COUNT(*) FROM information_schema.tidb_check_constraints WHERE constraint_schema = DATABASE();`
Chưa xác nhận TiDB Cloud của dự án cho phép đặt biến này.

## 4.0
- Thu tiền là ghi tay; không có cổng thanh toán, hoàn tiền, công nợ phải trả.
- Trả hàng chưa làm giảm số phải thu (chỉ đóng thiếu làm giảm).
- Đơn đã xóa hoặc hủy không tính là nhu cầu; đơn bị từ chối trước 4.0 không có lý do.
- Nhu cầu tính theo ngày khách cần (không nhập thì ngày đặt). Số bán bị cắt khi hết hàng; chỉ ghi được phần từ chối.
- API nhu cầu, nhu cầu bị mất, lead time chưa có màn hình (dùng ở 4.1–4.3).
- `jobs.py` chưa được lên lịch ở hosting. Token thu hồi trước bản này không có hạn nên không tự dọn.
- Dữ liệu sinh bằng `seed_simulated_sales.py` là MÔ PHỎNG: kết quả dự báo trên đó chỉ chứng minh cách tính chạy đúng,
  không nói gì về độ chính xác với doanh nghiệp thật.

## Đồng hồ app và DB
`password_changed_at` lấy giờ của DB, `iat` của token lấy giờ máy chạy app. DB chạy nhanh hơn app từ 1 giây thì token
vừa cấp sau khi đổi mật khẩu bị từ chối. Thấy 1 lượt trên 7 với TiDB local (ngay sau khi container khởi động);
3 lượt chạy lại đều đạt. Chưa sửa.

## CTP (4.4)
- Định mức một cấp, một công đoạn; không có phế phẩm, ca làm, ngày lễ, máy thay thế. Chỉ nghỉ Chủ nhật.
- Lịch không tự xếp lại khi PO dời ngày: lệnh bị đánh dấu và loại khỏi ATP cho tới khi bấm "Xếp lại lịch".
- Hôm nay được tính là còn nguyên công suất, bất kể giờ nào trong ngày.
- Hoàn thành lệnh là toàn bộ số lượng; không có hoàn thành một phần.
- Duyệt đơn bán vẫn giữ theo tồn chưa giữ, không xét phần nguyên liệu lệnh sản xuất đang chờ về.
- Chưa có giá thành sản xuất.

## 4.3 Đánh giá nhà cung cấp
- Không có tỷ lệ lỗi: phiếu nhập chưa ghi số hàng bị từ chối.
- Ngưỡng cảnh báo (80%, 95%, mẫu 5) là giá trị đề xuất, cố định trong code, chưa hiệu chỉnh bằng dữ liệu thật.
- PO bị bên mua đóng thiếu hoặc hủy sau hạn vẫn tính trễ cho NCC.
- "Đã từ chối" chỉ tính phản hồi trên cổng NCC; từ chối qua điện thoại không được ghi.
- Trung bình theo dòng không trọng số theo giá trị đơn.
- Tính trên toàn bộ lịch sử mỗi lần gọi; chậm dần khi dữ liệu lớn.
- Chưa hiện cảnh báo trong màn hình RFQ/đặt hàng.

## 4.2 Đề xuất nhập hàng
- Nhu cầu là trung bình và độ lệch của tối đa 90 ngày, không xét mùa vụ, xu hướng hay khuyến mãi (chờ 4.1).
- Không tính EOQ, ngân sách, sức chứa kho: chưa có dữ liệu.
- Tính theo tổng tất cả kho, không theo từng kho; PR tạo ra không gắn kho.
- Đơn chờ duyệt được tính là cam kết dù có thể bị từ chối.
- PR từ đề xuất không gắn với dòng đơn thiếu: nút "tạo PR phần thiếu" trên đơn sau đó vẫn có thể mua thêm lần nữa.
- Nguyên liệu chỉ có lịch sử xuất sản xuất từ 4.4 trở đi.
- Danh sách tính lại toàn bộ sản phẩm mỗi lần mở; chậm khi nhiều sản phẩm.
- Người tạo PR (kể cả từ đề xuất) không tự duyệt được.

## Phase 4.5 — Phê duyệt
- Chỉ PR và PO; đơn bán, trả hàng, kiểm kê, điều chỉnh tồn chưa có quy trình nhiều bước.
- Chỉ một vai trò nội bộ `admin`: quy trình chỉ định người theo tài khoản, không theo chức danh. Bất kỳ admin nào
  cũng sửa/tắt được quy trình (có ghi audit), nên chưa tách quyền cấu hình khỏi quyền nghiệp vụ.
- Không sửa danh sách người duyệt của chứng từ đang chờ; người duyệt nghỉ hẳn thì phải hủy chứng từ và tạo lại.
- Trả lại để sửa chỉ có cho PR (PO bị từ chối là hủy), và chỉ sửa số lượng.
- Cảnh báo quá hạn chỉ hiện trên trang Phê duyệt, không gửi email/thông báo.
- Giá trị PR là ước tính theo giá mua ưu tiên hoặc giá niêm yết, nên ngưỡng tiền của PR không chính xác bằng PO.
- Ngày ủy quyền tính theo ngày của máy chủ (UTC trên Render), lệch 7 giờ so với Việt Nam.

## Phase 4.6 — VNPay (thử nghiệm)
- **Chưa chạy với sandbox thật** (chưa có mã merchant): chữ ký, IPN, querydr mới được kiểm bằng khóa giả.
- Thuật toán chữ ký của querydr không được tài liệu nói rõ; đang dùng HMAC-SHA512, cần kiểm trên sandbox.
- Chỉ sandbox; chưa có hoàn tiền, chưa hỗ trợ trả một phần.
- IPN cần backend công khai HTTPS; Render gói miễn phí ngủ có thể làm IPN quá thời gian (VNPay gửi lại tối đa 10 lần).
- Đối soát là bấm tay, không có tác vụ định kỳ.
- Giao dịch `Review` phải xử lý tay trên cổng.
- Không kiểm hạn mức tối thiểu/tối đa của cổng.
