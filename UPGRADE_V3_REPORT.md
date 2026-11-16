# Báo cáo nâng cấp V3

Ngày thực hiện: 15/11/2026
Phạm vi: quy trình mua hàng (yêu cầu mua -> duyệt -> đơn mua), trả hàng, kiểm kê kho.

## 1. Chức năng đã hoàn thành

### 1.1 Quy trình mua hàng
- Menu `Mua hàng`: danh sách yêu cầu mua (PR) với mã, sản phẩm, số lượng, người yêu cầu, ngày tạo, trạng thái.
- Tạo yêu cầu mua mới (trạng thái `Pending_Approval`).
- Duyệt hoặc từ chối yêu cầu. Chỉ yêu cầu đang chờ duyệt mới được xử lý.
- Với yêu cầu đã duyệt: nút `Tạo đơn mua` mở modal chọn nhà cung cấp, đơn giá, ngày đặt. Đơn mua được liên kết với PR qua `PRID`.
- Chặn tạo trùng: một PR đã có đơn mua `Ordered`/`Received` sẽ bị từ chối 409.

### 1.2 Trả hàng
- Khách hàng: tab `Yêu cầu trả hàng` trong Cổng khách hàng, nút `Trả hàng` trên đơn đã duyệt.
- Khách nhập số lượng và lý do; hệ thống chặn vượt số lượng đơn và chặn tổng số lượng đã yêu cầu/đã duyệt vượt quá đơn gốc.
- Admin: menu `Trả hàng`, xem toàn bộ yêu cầu và duyệt/từ chối.
- Khi duyệt: cộng lại tồn kho, ghi log `Trả hàng`, tính hoàn tiền theo công thức:

```text
RefundAmount = (Bill của đơn gốc / Quantity của đơn gốc) * Quantity trả
```

- Khách hàng chỉ thấy yêu cầu của đơn thuộc về mình; chỉ admin được duyệt/từ chối.

### 1.3 Kiểm kê kho
- Menu `Kiểm kê`: danh sách phiên kiểm kê theo kho.
- Tạo phiên: hệ thống tự thêm toàn bộ sản phẩm đang có tồn kho tại kho đó, ghi nhận số lượng hệ thống.
- Nhập số lượng thực tế cho từng sản phẩm, xem chênh lệch ngay trên bảng.
- Lưu số thực tế (hỗ trợ lưu nhiều dòng trong một request).
- Hoàn tất phiên: cập nhật tồn kho theo số thực tế, ghi log `Kiểm kê`, chuyển trạng thái `Completed`. Phiên đã hoàn tất không sửa được nữa.
- Sản phẩm chưa nhập số thực tế được coi là không thay đổi khi hoàn tất.

## 2. Thay đổi kỹ thuật

### Database
- `purchase_requisitions`: PRID, ProductID, Quantity, RequestedBy, Status (`Draft`, `Pending_Approval`, `Approved`, `Rejected`), CreatedAt.
- `purchase_orders`: thêm `PRID` nullable, liên kết PR -> PO.
- `return_orders`: ReturnID, OriginalOrderID, ProductID, Quantity, Reason, Status (`Pending`, `Approved`, `Rejected`), RefundAmount, CreatedAt.
- `stocktake_sessions`: SessionID, WarehouseID, CreatedBy, Status (`Draft`, `In_Progress`, `Completed`), CreatedAt.
- `stocktake_items`: khóa chính (SessionID, ProductID), SystemQuantity, ActualQuantity, Difference.
- `entity_id_sequence`: sinh mã PR/PO/RTN/ST/ADJ tuần tự, có khóa dòng khi cấp mã.

### Backend (`backend/app.py`)
| Method | Endpoint | Quyền |
|---|---|---|
| GET | `/api/purchase-requisitions` | Admin |
| POST | `/api/purchase-requisitions` | Admin |
| PATCH | `/api/purchase-requisitions/<prid>/status` | Admin |
| GET | `/api/purchase-orders` | Admin |
| POST | `/api/purchase-orders` | Admin (hỗ trợ `PRID`) |
| PATCH | `/api/purchase-orders/<poid>/receive` | Admin |
| GET | `/api/returns` | Admin: tất cả; Khách hàng: chỉ đơn của mình |
| POST | `/api/returns` | Admin hoặc khách hàng sở hữu đơn |
| PATCH | `/api/returns/<rid>/status` | Admin |
| GET | `/api/stocktake-sessions` | Admin |
| POST | `/api/stocktake-sessions` | Admin |
| GET | `/api/stocktake-sessions/<sid>` | Admin |
| PATCH | `/api/stocktake-sessions/<sid>/items` | Admin |
| PATCH | `/api/stocktake-sessions/<sid>/complete` | Admin |

Tất cả thao tác thay đổi tồn kho đều chạy trong transaction, dùng `SELECT ... FOR UPDATE` trên đơn và dòng tồn kho liên quan.

### Frontend
- Component mới: `PurchaseRequisitions`, `Returns`, `Stocktake`.
- Menu mới: `Mua hàng`, `Trả hàng`, `Kiểm kê`.
- Cổng khách hàng: thêm tab trả hàng và modal gửi yêu cầu trả hàng.
- `Modal` hỗ trợ chế độ rộng cho bảng kiểm kê nhiều cột.
- `StatusBadge` hỗ trợ thêm các trạng thái `Ordered`, `Received`, `Draft`, `Pending_Approval`, `Approved`, `In_Progress`, `Completed`.

## 3. Migration

```bash
mysql -u root -p chainsync < backend/migration_v3.sql
```

Sau khi chạy, kiểm tra nhanh:

```sql
SHOW TABLES LIKE 'purchase_%';
SHOW TABLES LIKE 'return_orders';
SHOW TABLES LIKE 'stocktake_%';
SELECT * FROM entity_id_sequence;
```

## 4. Kiểm thử

### Luồng nghiệp vụ đầy đủ
| Bước | Kết quả |
|---|---|
| Tạo yêu cầu mua PR | 201, mã PR001 |
| Duyệt PR | 200 |
| Tạo đơn mua từ PR | 201, mã PO001 |
| Nhận hàng | 200, tồn kho tăng đúng, sinh log `Nhập thêm` |
| Điều chỉnh tồn kho | 200, sinh log `Kiểm kê` |
| Tạo yêu cầu trả hàng | 201, mã RTN001 |
| Duyệt trả hàng | 200, tồn kho tăng, hoàn tiền tính đúng |
| Tạo phiên kiểm kê | 201, mã ST001 |
| Lưu số thực tế và hoàn tất | 200 |

### Phân quyền
| Kịch bản | Kết quả |
|---|---|
| Khách hàng gọi API đơn mua | 403 |
| Khách hàng tạo yêu cầu trả cho đơn của người khác | 403 |
| Khách hàng duyệt yêu cầu trả hàng | 403 |
| Khách hàng xem danh sách trả hàng | Chỉ thấy đơn của mình |

### Trường hợp biên
| Kịch bản | Kết quả |
|---|---|
| Nhận lại đơn đã `Received` | 200, không cộng tồn kho lần hai |
| Nhận đơn đã `Cancelled` | 409 |
| Tạo đơn mua trùng cho một PR | 409 |
| Trả vượt số lượng đơn | 400 / 409 |
| Sửa phiên kiểm kê đã hoàn tất | 409 |
| Lý do điều chỉnh không hợp lệ | 400 |
| Rating nhà cung cấp ngoài 1-5 | 400 |

### Build và biên dịch
- `python -m py_compile backend/app.py backend/db.py`: đạt.
- `npm run build`: đạt, không warning.

Dữ liệu kiểm thử đã được xóa và tồn kho được khôi phục sau khi chạy.

## 5. Giới hạn hiện tại

- Nhận đơn mua nhập toàn bộ số lượng, chưa hỗ trợ nhận một phần.
- Chưa có API hủy đơn mua; trạng thái `Cancelled` đã có trong schema.
- Hoàn tiền chỉ là ghi nhận số tiền, chưa tích hợp cổng thanh toán.
- Tỷ lệ đúng hạn của nhà cung cấp đang nhập tay, chưa tự tính từ lịch sử giao hàng.
- Kiểm kê chưa hỗ trợ nhập nhiều mã vạch hoặc quét mã.
