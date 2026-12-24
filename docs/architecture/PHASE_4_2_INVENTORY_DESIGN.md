# Phase 4.2 — Tối ưu tồn kho: thiết kế

## Hiện trạng
Đã có: tồn/giữ/hết hạn, nguồn cung hợp lệ (ATP), PR → PO → GRN, lead time thực (4.0), `v_demand_daily`,
ngưỡng tay `product.reorder_level`. Chưa có: MOQ, quy cách đóng gói, chính sách đặt hàng, sức chứa, ngân sách,
chi phí đặt/lưu kho (nên **không tính EOQ**), dự báo (4.1 chưa làm).

## Vị thế tồn (không đếm hai lần)
    vị thế = khả dụng + đang về hợp lệ + đang đặt chưa chắc ngày - cam kết chưa giữ
- khả dụng = on_hand - đã giữ - hết hạn, chỉ kho đang hoạt động (đơn đã duyệt đã nằm trong "đã giữ").
- đang về = phần PO **chưa nhận** đã gửi, có ngày chưa quá hạn; lệnh sản xuất đúng tiến độ.
- đang đặt = PO chưa gửi hoặc chưa có ngày, và PR chưa thành PO (chống đề xuất mua lặp).
- cam kết chưa giữ = đơn Pending + nguyên liệu lệnh sản xuất chưa giữ được.
- PO quá hạn: không cộng, hiện cảnh báo để kiểm tra trước khi đặt thêm.

## Công thức (thống kê cơ bản, không phải AI)
- Nhu cầu ngày d, độ lệch σd: đơn đã duyệt/hoàn tất + nguyên liệu xuất cho sản xuất, tối đa 90 ngày, tính cả ngày 0.
- Đủ dữ liệu: lịch sử >= 28 ngày và >= 4 ngày có nhu cầu. Không đủ thì dùng ngưỡng đặt tay (ghi rõ).
- Lead time L: lịch sử nhận của NCC ưu tiên; rồi lead time khai báo; rồi lịch sử NCC khác.
- Tồn an toàn = z·sqrt(L·σd² + d²·σL²); ROP = d·L + tồn an toàn; mức đặt tới = ROP + d·chu kỳ xem xét.
- Đề xuất khi vị thế <= ROP: (mức đặt tới - vị thế), nâng lên MOQ rồi làm tròn theo quy cách.
- Ngày thiếu dự kiến: trừ d mỗi ngày từ (khả dụng - cam kết), cộng hàng đang về theo ngày, xét 365 ngày.
- Tồn dư: khả dụng > 180 ngày nhu cầu. Bán chậm: còn hàng, 90 ngày không có nhu cầu, sản phẩm đã tạo > 90 ngày.
- Vòng quay ước tính = 365·d / tồn hiện có (không phải vòng quay theo tồn bình quân).

## Quyết định
Người quản trị nhận (tạo đúng một PR chờ duyệt, người khác duyệt) hoặc bỏ qua (ghi lý do, ẩn nhắc 7 ngày).
Máy chủ tính lại dưới khóa sản phẩm trước khi tạo. Lưu đầu vào tại lúc quyết định. Không tự tạo PO.
Thành phẩm có định mức: không tạo PR, chuyển sang CTP.
