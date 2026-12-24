# Phase 3.1: Supplier Portal (nội bộ, không commit)

## Tài khoản
- `app_user.account_type='supplier'`, `role_code='supplier'`, `supplier_id` bắt buộc, `customer_id` trống.
- Admin tạo/khóa (D2). Kiểm mỗi request: tài khoản Active, nhà cung cấp Active và chưa xóa, đúng nhà cung cấp trong token.
- Vai trò `supplier` chỉ được `/api/supplier/*` và `/api/auth/me|logout|change-password`. Không kế thừa nhóm "mọi người".

## Migration 012-016
role_type_chk thêm `supplier`; thêm role; thêm cột + FK `supplier_id`; thay user_tenant_chk bằng ràng buộc ba nhánh; hai bảng chỉ thêm.
`DROP CONSTRAINT` bỏ qua lỗi "không tồn tại" (TiDB mặc định không lưu CHECK).
**Phải chạy migrate trước khi deploy code mới**, nếu không đăng nhập lỗi vì thiếu cột.

## Supplier thấy gì
- Chỉ PO của mình và đã gửi (`sent_at`) hoặc đã có hàng nhận. PO nháp/chưa gửi và PO của người khác: 404.
- Có: mã PO, ngày đặt, ngày dự kiến, trạng thái, kho nhận (tên, địa chỉ), dòng hàng, giá, VAT, phí vận chuyển, số đã nhận, phản hồi của mình và quyết định.
- Không có: ghi chú nội bộ, mã PR, người lập, lịch sử đổi ngày nội bộ, đơn khách, lời hứa, tồn kho.

## Quy tắc phản hồi
| Hành động | Điều kiện |
|---|---|
| Xác nhận | PO còn mở (đã gửi hoặc nhận một phần, chưa đóng thiếu), chưa xác nhận |
| Từ chối (bắt buộc lý do) | PO đã gửi, chưa nhận hàng, chưa trả lời lần nào |
| Đề xuất ngày (bắt buộc lý do) | PO còn mở; ngày >= hôm nay |

Đã từ chối vẫn được xác nhận lại; đã xác nhận thì không từ chối được.

## Ảnh hưởng tới ATP (D3, D4)
- Xác nhận, từ chối, đề xuất **không đổi** ngày, tồn hay lời hứa.
- Từ chối: admin thấy cảnh báo, tự hủy PO nếu cần (lúc đó mới tính lại). Trước khi hủy, PO vẫn được tính là nguồn cung.
- Đề xuất ngày: chỉ đề xuất mới nhất được quyết định. Admin duyệt thì dùng đúng luồng đổi ngày (lịch sử + tính lại lời hứa); từ chối phải ghi lý do, supplier đọc được lý do đó.
- Khóa dòng PO khi phản hồi và khi quyết định; bảng quyết định có khóa chính theo đề xuất nên không duyệt hai lần.
- "Đề xuất mới nhất" tính theo phạm vi dòng: đề xuất sau thay đề xuất trước nếu cùng dòng, hoặc một trong hai áp cho cả đơn.

## Kết quả (commit 0961941)
Backend 96; API 70 trên MySQL 8 và MariaDB 10.11; schema 39 (MySQL); giao diện 61; bấm thử luồng tạo tài khoản, xác nhận, đề xuất, duyệt trên trình duyệt.
Chưa kiểm: TiDB (chưa có image), màn hình điện thoại, từ chối đơn/đề xuất trên trình duyệt (chỉ qua test).
