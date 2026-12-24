# Phase 3.4: vị trí trong kho (bin) (nội bộ, không commit)

## Mô hình
- `stock_balance` vẫn là tổng theo kho x sản phẩm; giữ hàng và ATP không đổi (giữ hàng theo kho, không theo bin).
- `warehouse_location`: mã duy nhất trong kho; zone/aisle/rack/shelf là thuộc tính. Mỗi kho có vị trí `DEFAULT`
  (tự tạo khi cần, mã dành riêng, không tắt được).
- `stock_detail(kho, sản phẩm, vị trí, lô)`: lô = 0 (chừa cho 3.5). Luôn: tổng chi tiết = `on_hand`
  (`v_bin_reconciliation`).
- `bin_movement`: mỗi dòng sổ kho lấy/đặt ở vị trí nào. `bin_transfer`: chứng từ chuyển, khóa chống gửi lặp.

## Quy tắc
- Mọi đổi tồn qua `stock_change`: nhập (tồn đầu, GRN, trả hàng, hoàn kho, điều chỉnh tăng) vào `DEFAULT`;
  xuất/giảm lấy `DEFAULT` trước rồi theo mã vị trí.
- Chuyển vị trí trong cùng kho: không đổi tổng, hàng đang giữ vẫn chuyển được, không vượt số ở vị trí nguồn.
  Sổ kho ghi 2 dòng `BinTransfer` (-q, +q). Gửi lại cùng `RequestKey` không chuyển lần hai; khác nội dung: 409.
- Tắt vị trí: chỉ khi trống. Không chuyển vào vị trí đã tắt.
- Quyền: chỉ admin. Khóa: dòng số dư (`FOR UPDATE`) trước, rồi chi tiết.

## Ngoài phạm vi
Kiểm kê vẫn đếm theo kho (chênh lệch phân bổ theo quy tắc trên); chưa chọn bin khi nhận/soạn hàng; chưa chuyển
giữa hai kho.

## DB (031-037)
Bảng mới, thêm `BinTransfer` vào CHECK loại biến động/tham chiếu, đổ tồn hiện có vào `DEFAULT` (chạy lại được),
view đối soát. Deploy: dừng app cũ -> `migrate.py` -> chạy app mới (app cũ ghi tồn sẽ không ghi chi tiết).

## Kết quả (2026-12-23)
- Offline 100, API 99 (MariaDB 10.11 và MySQL 8.0, view đối soát = 0), schema 39 (MySQL 8.0).
- Bấm thử: thêm A-01, chuyển 7/20, sổ kho ghi 2 dòng. Xuất kho lấy từ bin: chỉ kiểm bằng test API.
- Sửa kèm: `Modal` render ra `document.body` (lỗi có sẵn: hộp thoại cao bị cắt trên trang ngắn); chuyển vị trí
  không tính vào tổng nhập/xuất.
- Test offline thay `bins.apply` bằng hàm rỗng (DB giả); test hợp đồng loại giao dịch đọc từ migration 035.
- TiDB chưa thử; chưa thử mobile.
