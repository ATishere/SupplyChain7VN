# Báo cáo nâng cấp V2

Ngày thực hiện: 15/11/2026
Phạm vi: đơn mua hàng (nhập hàng) và đánh giá nhà cung cấp.

## 1. Chức năng đã hoàn thành

| Chức năng | Vị trí | Mô tả |
|---|---|---|
| Quản lý đơn mua hàng | Menu `Nhập hàng` | Danh sách đơn mua: mã PO, nhà cung cấp, sản phẩm, số lượng, đơn giá, tổng tiền, ngày đặt, trạng thái. |
| Tạo đơn mua | Menu `Nhập hàng` | Modal chọn nhà cung cấp, sản phẩm, số lượng, đơn giá, ngày đặt. Đơn giá tự gợi ý theo giá sản phẩm. Tổng tiền được tính tự động. |
| Nhập kho | Menu `Nhập hàng` | Nút `Nhận hàng` cho đơn đang `Ordered`. Hệ thống cộng tồn kho trong transaction, ghi log `Nhập thêm` và chuyển trạng thái sang `Received`. |
| Đánh giá nhà cung cấp | Menu `Nhà cung cấp` | Hiển thị số sao và tỷ lệ đúng hạn. Form thêm/sửa cho phép chọn 1-5 sao và nhập tỷ lệ đúng hạn 0-100%. |
| Tổng quan nhập hàng | Menu `Nhập hàng` | Hiển thị tổng số đơn, số đơn chờ nhập kho và tổng giá trị đã nhập. |

## 2. Thay đổi kỹ thuật

### Database
- `supplier` thêm:
  - `Rating` INT NOT NULL DEFAULT 5, ràng buộc 1-5.
  - `OnTimeRate` DECIMAL(5,2) NOT NULL DEFAULT 100.00, ràng buộc 0-100.
- Bảng mới `purchase_orders`:
  - `POID` PK, `PRID` nullable (dùng cho V3), `SupplierID`, `ProductID`, `Quantity`, `UnitPrice`, `TotalAmount`, `Status`, `OrderDate`, `CreatedAt`.
  - Trạng thái: `Ordered`, `Received`, `Cancelled`.
  - Khóa ngoại tới `supplier`, `product`, `purchase_requisitions`.
- Seed nhà cung cấp được cập nhật để có đánh giá mẫu.

### Backend (`backend/app.py`)
- `GET /api/purchase-orders`: trả danh sách kèm tên nhà cung cấp, sản phẩm, đơn vị.
- `POST /api/purchase-orders`:
  - Body: `{ "SupplierID": "S001", "ProductID": "P001", "Quantity": 10, "UnitPrice": 1500, "OrderDate": "2026-11-15" }`
  - Có thể truyền `PRID` để tạo đơn từ yêu cầu mua đã duyệt (V3).
  - Validate nhà cung cấp/sản phẩm tồn tại, số lượng > 0, đơn giá >= 0, ngày đúng định dạng.
- `PATCH /api/purchase-orders/<poid>/receive`:
  - Khóa đơn mua và dòng tồn kho, cộng số lượng, ghi `inventory_adjustments`, đổi trạng thái `Received`.
  - Gọi lại nhiều lần an toàn: đơn đã nhận trả về thông báo, không cộng trùng.
  - Từ chối nhận đơn đã hủy.
- `POST/PUT /api/suppliers`: nhận và validate `Rating`, `OnTimeRate`.

### Frontend
- Component mới `PurchaseOrders`.
- Menu mới `Nhập hàng`.
- Trang Nhà cung cấp thêm cột đánh giá/đúng hạn, hiển thị sao và form cập nhật.
- Component `StarRating` dùng lại cho bảng nhà cung cấp.

## 3. Migration

```bash
mysql -u root -p chainsync < backend/migration_v3.sql
```

Migration tự bỏ qua cột đã tồn tại và dùng `CREATE TABLE IF NOT EXISTS`, chạy lại an toàn.

## 4. Kiểm thử

| Kiểm thử | Kết quả |
|---|---|
| `python -m py_compile backend/app.py` | Đạt |
| `npm run build` | Đạt |
| Tạo đơn mua từ API và nhận hàng | 201 / 200; tồn kho P001 tăng đúng 2, log `Nhập thêm` được tạo |
| Nhận lại cùng đơn mua | 200, không cộng tồn kho lần hai |
| Cập nhật nhà cung cấp với Rating=4, OnTimeRate=95.5 | 200, đọc lại đúng giá trị |
| Rating ngoài 1-5 hoặc OnTimeRate ngoài 0-100 | Bị từ chối 400 |
| Nhận đơn mua đã hủy | Bị từ chối 409 |

Dữ liệu kiểm thử đã được dọn khỏi database sau khi chạy.

## 5. Lưu ý

- Đơn mua hiện chưa có API hủy đơn; trạng thái `Cancelled` đã có trong schema để dành cho bước tiếp theo.
- `TotalAmount` được backend tính lại từ `Quantity * UnitPrice`, không tin số tiền client gửi.
- Khi nhận hàng, nếu sản phẩm chưa có bản ghi tồn kho, API trả 409 và yêu cầu tạo tồn kho trước.
