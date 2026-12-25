# Phase 3.3: giao hàng nhiều đợt (nội bộ, không commit)

## Đợt giao
Một đợt = một kho, một hay nhiều dòng của một đơn.
`Draft -> Picking -> Packed -> Dispatched -> Delivered`, đi từng bước; `Cancelled` chỉ trước `Dispatched` (bắt buộc lý do).
- Lập đợt: đơn `Accepted`/`Processing` và có giữ hàng. SL trong các đợt đang mở không vượt phần giữ ở kho đó.
  Đơn chuyển `Processing`.
- `Dispatched` là lúc DUY NHẤT trừ kho: tiêu thụ phần giữ, ghi sổ `SalesIssue`. Gọi lại không trừ lần hai.
- Mọi dòng đã xuất hết thì đơn `Completed` (nghĩa cũ: đã xuất kho).
- Trạng thái giao (chưa giao / một phần / đã xuất hết / đã giao) suy ra từ đợt, không thêm vào `so_status_chk`.
- Nút "Hoàn tất" cũ: xuất toàn bộ phần còn giữ thành đợt `Dispatched`; còn đợt đang mở thì 409.

## Giữ hàng khi xuất một phần
Tách bản ghi: giảm dòng `Active`, thêm dòng `Consumed` bằng số đã xuất. Không thêm cột "đã tiêu thụ"
(khác kế hoạch): tổng Active vẫn bằng `reserved`, view đối soát và `close_reservations` giữ nguyên.

## Hủy
- Chưa xuất gì: hủy đơn như cũ; các đợt đang mở tự hủy.
- Đã xuất một phần: không cho `Cancelled`. Dùng "Đóng phần còn lại" (D9, bắt buộc lý do):
  hủy đợt mở, nhả phần chưa xuất, đơn thành `Completed`, ghi `sales_order_closure`, tính lại lời hứa.

## Tiền (D8: một hóa đơn lúc duyệt)
Hóa đơn đã phát hành không sửa. Đóng thiếu ghi **khoản điều chỉnh giảm** (tiền hàng, VAT của phần không giao)
trong `sales_order_closure`; màn hóa đơn hiện khoản này và số còn phải thu. Doanh thu trừ khoản này.
Đơn đóng thiếu chỉ được trả tối đa số đã xuất.

## Quyền
Admin lập/chuyển/hủy đợt và đóng thiếu. Khách/tổ chức xem đợt của đơn mình (không thấy kho, phần giữ, lịch sử
nội bộ); đơn của người khác 404.

## Khóa
Luôn: khóa đơn -> khóa sản phẩm -> số dư kho. Hai người cùng xuất một đợt chỉ một người trừ kho.

## Đơn cũ
Đơn đã trừ kho lúc duyệt (không có giữ hàng) không lập được đợt; hoàn tất/hủy như trước.
Phiếu xuất có sẵn mặc định `Delivered`.

## DB (025-030)
`sales_shipment.status`, ràng buộc trạng thái, `shipped_at` cho phép trống, `shipment_event`,
`sales_order_closure`, view `v_so_item_fulfilment` chỉ tính đợt đã xuất.

## API
`GET|POST /api/orders/{id}/shipments`, `PATCH /api/shipments/{id}/status`, `POST /api/orders/{id}/close-short`.

## Kết quả (2026-12-23)
- Offline 100, API 93 (MariaDB 10.11 và MySQL 8.0, view đối soát = 0), schema 39 (MySQL 8.0).
- Bấm thử: giao 4/10, xác nhận đã giao, đóng 6 còn lại; hóa đơn còn phải thu 4.400.000; tồn 16, giữ 0.
- Giới hạn: `v_invoice_balance` chưa trừ khoản đóng thiếu (app chưa ghi thanh toán); TiDB chưa thử; chưa thử mobile.
- Phải chạy `migrate.py` (012-030) trước khi deploy.
