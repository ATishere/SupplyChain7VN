# Thiết kế giai đoạn 1 và 2 (nội bộ, không commit)

## Quyết định áp dụng
D1 giữ hàng lúc Accept, trừ kho lúc Completed. D2 file SQL đánh số + bảng `schema_version` + script chạy. D3 chỉ admin, người tạo không tự duyệt (admin tạo được admin thứ hai). D4 không làm thanh toán, chỉ sửa nhãn. D7 bỏ mã chứng từ nhập tay. D8 ATP chỉ tính PO đã gửi, có ngày dự kiến, chưa quá hạn; nguồn bị loại vẫn liệt kê kèm lý do.

## Migration
- `backend/db_v2/migrations/NNN_ten.sql` + `backend/db_v2/migrate.py` (đọc biến DB_* như app; chạy các file chưa có trong `schema_version`; chỉ thêm, không xóa/đổi tên; mỗi ALTER một thay đổi; tương thích TiDB và MySQL 8).
- 001 tạo `schema_version`. DB mới = schema_v2.sql rồi migrate.py. App phải báo lỗi rõ (không 500 mơ hồ) nếu thiếu bảng của migration.
- Không chạy trên DB thật trong đợt này.

## Giai đoạn 2
- `sales_order.requested_date`, `customer_purchase_request.requested_date`: DATE NULL, không bắt buộc. Sửa đơn không xóa/tạo lại dòng (giữ id dòng).
- `stock_reservation(order_item_id, warehouse_id, product_id, quantity, status Active|Consumed|Released, thời điểm)`. `stock_balance.reserved` luôn bằng tổng Active. Accept: giữ (chia nhiều kho), không trừ on_hand; thiếu thì 409. Completed: tiêu thụ và ghi sổ xuất. Cancel: nhả. Đơn cũ (đã Accept trước migration, không có reservation): giữ hành vi cũ, không trừ lại khi Completed, hoàn kho khi hủy.
- Mọi đường ghi kho khác (điều chỉnh, kiểm kê, trả hàng) không được làm on_hand < reserved (409).
- `purchase_order_item.expected_date` + lịch sử đổi ngày (người, lý do); đóng PO thiếu (K19) thì phần còn lại rời nguồn cung.
- ATP theo sản phẩm: tồn khả dụng (on_hand - reserved) - số lượng đã hứa cho đơn Pending khác + PO hợp lệ theo ngày. Trả về: available_now, danh sách nguồn (kho/PO, số lượng, ngày, dùng hay bị loại và lý do), earliest_date đủ số lượng (null nếu không đủ), shortage. Chỉ admin xem chi tiết nguồn; khách chỉ thấy ngày hứa của đơn mình.
- Bản chụp lời hứa: `order_promise(order_item_id, revision, promised_date, từ kho, từ PO, sources JSON, lý do, người, thời điểm)`, chỉ thêm. PO đổi ngày/đóng thiếu/hủy thì tính lại các lời hứa phụ thuộc và ghi revision mới kèm lý do.
- Thiếu hụt -> PR: PR đúng số thiếu, liên kết dòng đơn; bấm lại không sinh trùng (trừ phần đã có PR chưa hủy/từ chối).
- K28: tỷ lệ đúng hạn nhà cung cấp tính đúng PO quá hạn, không có dữ liệu thì null.
