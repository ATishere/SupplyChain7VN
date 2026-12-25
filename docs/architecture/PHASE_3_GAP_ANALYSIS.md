# Phase 3: phân tích khoảng cách

Bằng chứng ở [PHASE_3_CURRENT_STATE.md](PHASE_3_CURRENT_STATE.md). Mọi thứ trong cột "cần" là **đề xuất, chưa tồn tại**.

## Bảng đối chiếu

| Feature | Hiện trạng | Khoảng trống | Database | Backend | Frontend | Test |
|---|---|---|---|---|---|---|
| Kiểm soát truy cập supplier | NOT IMPLEMENTED | Không có cổng chặn mặc định | account_type `supplier`, `app_user.supplier_id`, role | Chặn mặc định; supplier chỉ vào `/api/supplier/*` và auth | Layout riêng | Quét toàn bộ route với token supplier |
| Tài khoản supplier | NOT IMPLEMENTED | Tạo, khóa, đăng nhập | như trên | Admin cấp/khóa; kiểm phiên theo supplier | Màn Tài khoản | khóa thì mất quyền ngay |
| PO trên cổng supplier | PARTIAL (nội bộ có PO) | Xem, xác nhận/từ chối, đề xuất ngày, lịch sử | `po_supplier_response` | API lọc theo supplier; dùng lại luồng đổi ngày | Danh sách và chi tiết PO | A không thấy PO của B; không lộ lời hứa/khách |
| RFQ | NOT IMPLEMENTED | Toàn bộ | `rfq`, `rfq_item`, `rfq_invite` | Draft → Published → Closed → Awarded/Cancelled | Tạo RFQ, chọn NCC | nhiều dòng, nhiều NCC, chỉ thấy RFQ được mời |
| Báo giá | NOT IMPLEMENTED | Phiên bản, hạn nộp, khóa | `quote`, `quote_item` (mỗi lần nộp một phiên bản) | Nộp theo giờ server; không sửa bản đã nộp | Form báo giá | quá hạn bị từ chối |
| So sánh và trao thầu | NOT IMPLEMENTED | Lý do, người duyệt, PO một lần | `rfq_award` UNIQUE | Khóa RFQ; tạo PO từ báo giá; chặn tự duyệt | Bảng so sánh | bấm lặp không ra hai PO |
| Trạng thái shipment | PARTIAL | Soạn, đóng gói, xuất, giao, nhận | cột status + lịch sử trên `sales_shipment` | API tạo/chuyển trạng thái; **xuất kho tại Dispatch** | Màn giao hàng | không xuất hai lần |
| Giao một phần / nhiều đợt | NOT IMPLEMENTED | Số lượng theo đợt, còn lại, hủy | tiêu thụ một phần reservation | Không vượt số lượng; sửa hủy đơn | Chọn dòng và số lượng | vượt, hủy, đồng thời |
| Vị trí kho (bin) | NOT IMPLEMENTED | Danh mục và tồn theo bin | `warehouse_location`, `stock_detail` | `stock_change` nhận bin | Danh mục, chọn bin | tổng bin = tồn kho |
| Chuyển bin | NOT IMPLEMENTED | Chuyển và lịch sử | loại biến động mới | giữ nguyên tổng kho | Form chuyển | không vượt bin nguồn |
| Lot / Expiry / FEFO | NOT IMPLEMENTED | Chính sách theo sản phẩm, lô, hạn | `product.tracking`, `lot` | Nhập/xuất theo lô; FEFO; chặn hết hạn; ATP loại hàng hết hạn | Nhập lô khi GRN, cảnh báo | lô thiếu, hết hạn, FEFO |
| Serial | NOT IMPLEMENTED | Từng đơn vị | `serial` | chống trùng, truy vết | Nhập/quét serial | trùng serial |
| Truy xuất nguồn gốc | PARTIAL (sổ theo kho) | Theo lô/serial | cột lot trên biến động | API truy vết | Màn truy xuất | nhập → xuất → trả |
| Idempotency | NOT IMPLEMENTED | Gửi lặp tạo trùng | `idempotency_key` | áp cho nộp báo giá, trao thầu, dispatch, chuyển bin | gửi khóa | gửi lặp |

## Phụ thuộc giữa năm nhóm
- RFQ cần Supplier Portal (tài khoản và chặn truy cập).
- Bin và Lot dùng chung một bảng chi tiết tồn; thiết kế cùng lúc để không phải di trú hai lần.
- Cả Bin và Lot phải đi qua chứng từ xuất, nên làm sau khi Fulfillment có bước xuất kho thật.
- Nhánh mua (Portal, RFQ) và nhánh kho (Fulfillment, Bin, Lot) độc lập với nhau.

## Ảnh hưởng tới Phase 1 và 2
| Thay đổi | Chạm vào |
|---|---|
| Thêm account_type | đăng nhập, kiểm phiên, tạo tài khoản, mọi route |
| Supplier đổi ngày / xác nhận PO | ATP và lời hứa (phải gọi `supply.recompute`) |
| Xuất kho tại Dispatch | giữ hàng, hoàn tất đơn, hủy đơn, hóa đơn, trả hàng |
| Tồn theo bin/lô | nhận hàng, kiểm kê, điều chỉnh, trả hàng, đối soát |
| Hết hạn | ATP (hàng hết hạn không được tính là khả dụng) |

## Rủi ro
| Mức | Rủi ro | Giảm thiểu |
|---|---|---|
| Cao | Supplier đọc được dữ liệu nội bộ | chặn mặc định + test quét route, làm **trước** khi có tài khoản supplier |
| Cao | Supplier đẩy ngày xa làm đổi ngày hứa của khách | chốt D4 |
| Cao | Xuất kho hai lần hoặc không hoàn khi hủy giao một phần | khóa theo thứ tự cố định, test đồng thời |
| Cao | Di trú tồn sang bin/lô làm lệch số | giữ `stock_balance` là tổng, thêm bảng chi tiết + view đối soát |
| Cao | TiDB khác MySQL (CHECK mặc định không cưỡng chế, đổi khóa/CHECK, cột sinh) | thử migration trên TiDB nháp trước khi lên bản thật |
| Trung bình | `migrate.py` chạy dở | mỗi file một thay đổi; thêm khóa chạy |
| Trung bình | Phạm vi lớn so với demo | làm theo checkpoint, dừng được sau mỗi sub-phase |

## Dữ liệu cũ
- Mỗi dòng tồn hiện có vào một bin mặc định của kho và lô "không xác định" (dùng giá trị sentinel, không NULL, vì NULL không ép được duy nhất).
- Lịch sử cũ không có lô/serial và không thể dựng lại.
- Đơn Accepted/Processing cũ không có reservation đã xuất kho rồi, không được xuất lại.
