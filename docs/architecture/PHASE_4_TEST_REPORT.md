# Phase 4 — Báo cáo kiểm thử

## 4.0 (nhánh feat/phase4-planning)
| Bộ | Kết quả |
|---|---|
| Offline backend | 104 đạt |
| API trên TiDB v8.5.1 local | 120 đạt, 3 lượt liền (1 lượt trước đó trượt 4, xem giới hạn đồng hồ) |
| API trên MariaDB 10.11, MySQL 8.0 | 120 đạt, view đối soát 0, seed demo OK |
| Nâng cấp main -> 047 trên TiDB (schema main nạp với cấu hình mặc định) | đối soát 0 lệch |
| Sinh 104 tuần mô phỏng trên TiDB | 468 đơn (56 từ chối vì hết hàng), 97 PO, đối soát 0 lệch |
| Frontend | 79 đạt, build OK; bấm thử thu một phần và từ chối đơn trên TiDB local |

Chưa chạy: TiDB Cloud thật; bộ test schema (`test_db_v2.py`) ở lần này; test tải.

## Lỗi tìm được khi chạy trên TiDB (đã sửa, commit 61c0f4d)
- Thêm CHECK có OR vào bảng đã có dữ liệu bị báo vi phạm giả (migration 016, 035): nâng cấp DB đang có dữ liệu sẽ đổ.
- "pessimistic lock retry limit reached" trả 500; nay trả 409. Trên TiDB, thao tác đồng thời có thể bị mời thử lại.

## 4.4 CTP (chạy 23/12/2026)
| Bộ test | Kết quả |
|---|---|
| Backend offline | 104 đạt |
| API trên TiDB v8.5.1 local, MariaDB 10.11, MySQL 8.0 | 132 đạt mỗi bên, seed demo và view đối soát đạt trên MariaDB/MySQL |
| Frontend | 82 đạt |
| Bấm thử trên app local (TiDB) | tính CTP, tạo lệnh, hoàn thành, xem sổ kho |

Chưa thử: TiDB Cloud, tải lớn, diễn tập nâng cấp từ `main` riêng cho 048–050.

## 4.3 Đánh giá nhà cung cấp
- Backend offline 109/109; API 138/138 trên TiDB v8.5.1 (local), MariaDB 10.11, MySQL 8.0; seed demo đạt.
- Frontend 85/85 (15 bộ); build sạch.
- Bấm thử trên app local với lịch sử mua hàng tạo cho việc thử (không phải dữ liệu thật): bảng, lọc sản phẩm,
  lead time, lịch sử giá, xu hướng. Không lỗi console.
- Chưa thử: TiDB Cloud, tải lớn, bấm nút xuất CSV.
- Thay đổi hành vi: cột đúng hạn ở danh sách NCC không còn tính PO chưa gửi hoặc bị NCC từ chối.

## 4.2 Đề xuất nhập hàng
- Backend offline 114/114; API 145/145 trên MariaDB 10.11, MySQL 8.0, TiDB v8.5.1 (local); seed demo đạt.
- Frontend 88/88 (16 bộ); build sạch.
- Bấm thử trên app local với lịch sử bán tạo cho việc thử: danh sách, tạo PR, PR hiện chờ duyệt ở trang Mua hàng.
- Một lần chạy TiDB trên container vừa khởi động có nhiều test trả 401 "Mật khẩu đã được thay đổi"
  (lệch đồng hồ app/DB đã ghi ở trên); hai lần chạy lại liền sau đó đạt 145/145.
- Chưa thử: TiDB Cloud, tải lớn, diễn tập nâng cấp từ main cho migration 048-052.

## Phase 4.5 (24/12/2026)
- Offline backend 114 đạt; API 155/155 trên TiDB v8.5.1 local, MariaDB 10.11, MySQL 8.0 (seed OK).
- Frontend 93/93 (17 bộ); build thành công.
- Bấm thử trên trình duyệt (local): bật quy trình PR, tạo yêu cầu, người tạo không có nút duyệt, admin2 trả lại,
  người tạo sửa số lượng và trình lại, admin2 duyệt. Phát hiện và sửa: thẻ cũ còn nút trình lại sau khi trình.
- Chưa bấm thử: quy trình PO, ủy quyền, lịch sử (PO và ủy quyền có test tự động). Chưa thử TiDB Cloud, tải,
  diễn tập nâng cấp.
- Một lần chạy TiDB có nhiều test trả 401 "Mật khẩu đã được thay đổi" (lỗi lệch giờ app/DB đã biết từ 4.2); chạy lại đạt.

## Phase 4.6 (24/12/2026)
- Offline 118 đạt; API 162/162 trên TiDB v8.5.1 local; MariaDB 10.11 và MySQL 8.0 162/162 (seed OK).
- Frontend 97/97 (18 bộ), build thành công. Một test cũ đổi kỳ vọng: tổ chức nay có thêm nút "Thanh toán".
- Bấm thử (local, IPN giả lập bằng khóa giả): hộp thanh toán, trang quay về, danh sách giao dịch của admin.
  Không bấm chuyển sang cổng VNPay thật.
