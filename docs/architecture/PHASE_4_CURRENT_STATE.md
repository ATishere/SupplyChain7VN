# Phase 4 — Hiện trạng (audit 2026-12-23)

Chỉ đọc code và chạy truy vấn trên dữ liệu mẫu. Không truy cập production.

## Nền tảng
- `feat/promise-atp` @ `169ee37`; `main` @ `e938201` chưa có Phase 1–3. PR số 4 mở; commit `169ee37` chưa push.
- Người dùng xác nhận nghiệm thu Phase 1–3 (mức đã test local) ngày 2026-12-23. Chưa deploy, chưa migrate DB thật.
- Flask monolith (`app.py` ~7.200 dòng, `supply.py`, `bins.py`, `access.py`), React CRA, MySQL/MariaDB; migration 001–040.
- Không có tiến trình nền, hàng đợi hay lịch chạy. Không có thư viện thống kê/ML trong `requirements.txt`.
- Test tại `169ee37`: offline 100; API 109 (MariaDB 10.11, MySQL 8.0). Frontend 75, schema 39 (lần chạy ở 3.5).

## Theo từng nhóm chức năng Phase 4
| Nhóm | Đã có | Chưa có |
|---|---|---|
| Dự báo | đơn bán, trả hàng, sổ kho, PO/GRN | chuỗi nhu cầu, ghi nhận nhu cầu bị mất, mô hình, lưu phiên bản dự báo |
| Tối ưu tồn | on-hand, reserved, available, hàng đang về, ATP, lô/hạn, `product.reorder_level`, `quote_item.min_quantity` | lead time thực (`supplier_product.lead_time_days` không được đọc/ghi), safety stock, MOQ theo sản phẩm–NCC, quy cách đóng gói, ngân sách |
| Đánh giá NCC | `supply.supplier_on_time` (đủ số lượng trước hạn hẹn ban đầu), lịch sử đổi ngày, báo giá, phản hồi PO | độ trễ trung bình/trung vị, tỷ lệ đáp ứng, lỗi/từ chối khi nhận, xu hướng, màn so sánh |
| CTP | ATP giải thích được | BOM, lệnh sản xuất, nguyên liệu, công đoạn, năng lực: **không có bảng nào** |
| Workflow | chặn tự duyệt ở đơn bán, CPR, PR, trao thầu RFQ, trả hàng; `audit_log` | cấu hình bước/ngưỡng/ủy quyền, phiên bản quy trình, hạn duyệt |
| Thanh toán | bảng `payment`, `payment_method`, view `v_invoice_balance` | **không có đường ghi thanh toán nào**; cổng, webhook, đối soát, hoàn tiền |
| Kế toán / HĐĐT | hóa đơn nội bộ (1 đơn = 1 hóa đơn), MST khách/NCC | công nợ phải trả, chứng từ điều chỉnh, adapter, hóa đơn điện tử |

## Phát hiện cần xử lý (không sửa trong audit)
1. Không ghi nhận được thanh toán: công nợ phải thu luôn bằng toàn bộ hóa đơn.
2. Hai định nghĩa "giao đúng hạn": view `v_supplier_performance` (lần nhận đầu tiên) và `supply.supplier_on_time`
   (đủ hàng trước hạn). App dùng cái sau; view nên bỏ hoặc sửa để không ai đọc nhầm.
3. `v_invoice_balance` không trừ phần đóng thiếu (giới hạn đã báo từ 3.3): sai số tiền nếu thu online.
4. PO, điều chỉnh tồn, kiểm kê, đợt giao không có bước duyệt thứ hai.
