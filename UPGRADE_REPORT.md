# Báo cáo nâng cấp V1

Ngày thực hiện: 15/11/2026
Phạm vi: xuất CSV, lọc đơn hàng theo ngày, điều chỉnh tồn kho có ghi log.

## 1. Chức năng đã hoàn thành

| Chức năng | Vị trí | Mô tả |
|---|---|---|
| Xuất Excel (CSV) | Trang Đơn hàng | Nút `Xuất Excel` ở góc phải tiêu đề. Xuất đúng danh sách đang lọc với 6 cột: Mã đơn, Ngày, Khách hàng, Sản phẩm, Số tiền, Trạng thái. File UTF-8 có BOM để mở đúng tiếng Việt trong Excel. Tên file `don-hang-YYYY-MM-DD.csv`. |
| Lọc theo khoảng ngày | Trang Đơn hàng | Hai ô `Từ ngày` / `Đến ngày`, kết hợp được với tìm kiếm và bộ lọc trạng thái. Có nút `Xóa lọc`. |
| Điều chỉnh tồn kho | Trang Tồn kho | Nút `Điều chỉnh` trên từng dòng. Modal hiển thị tồn hiện tại, nhập số lượng mới, chọn lý do: Kiểm kê, Hàng hỏng, Nhập thêm, Xuất kho. |
| Ghi log điều chỉnh | Database | Mỗi lần điều chỉnh tạo một bản ghi trong `inventory_adjustments` (mã ADJxxx, tồn cũ, tồn mới, lý do, thời gian). |
| Cấu hình API | `frontend/src/App.js` | Bỏ hardcode URL Render. Dùng `REACT_APP_API_URL`, mặc định `http://localhost:5000/api`. |

## 2. Thay đổi kỹ thuật

### Database
- Bảng mới `inventory_adjustments`:
  - `AdjustmentID` VARCHAR(10) PK
  - `InventoryID` FK tới `inventory`
  - `OldQuantity`, `NewQuantity`, `Reason`, `CreatedAt`
- Bảng `entity_id_sequence` dùng chung để sinh mã tuần tự an toàn khi có giao dịch đồng thời.

### Backend (`backend/app.py`)
- Thêm helper `next_entity_id()`, `lock_inventory_for_product()`, `write_inventory_adjustment()`.
- Endpoint mới: `POST /api/inventory/adjust`.
  - Body: `{ "InventoryID": "I001", "NewQuantity": 120, "Reason": "Kiểm kê" }`
  - Chỉ chấp nhận 4 lý do nêu trên; số lượng phải là số nguyên không âm.
  - Khóa dòng tồn kho bằng `SELECT ... FOR UPDATE`, cập nhật và ghi log trong cùng transaction.
- Sửa helper khóa tồn kho dùng `fetchall()` để tránh lỗi MySQL connector `Unread result found` khi một sản phẩm nằm ở nhiều kho.

### Frontend
- Thêm dependency `react-csv@^2.2.2`.
- Trang Đơn hàng: thêm state lọc ngày, dữ liệu CSV, nút xuất.
- Trang Tồn kho: thêm state và modal điều chỉnh.

## 3. Migration

Database hiện có:

```bash
mysql -u root -p chainsync < backend/migration_v3.sql
```

Database mới: chạy `backend/schema.sql` (đã bao gồm toàn bộ bảng của V1-V3).

## 4. Kiểm thử

| Kiểm thử | Kết quả |
|---|---|
| `python -m py_compile backend/app.py backend/db.py` | Đạt |
| `npm run build` | Đạt, không warning |
| Gọi API điều chỉnh tồn kho với lý do hợp lệ | 200, tồn kho và log ADJ cập nhật đúng |
| Gọi API điều chỉnh với lý do không hợp lệ | 400 |
| Xuất CSV trên trình duyệt | Dữ liệu đúng danh sách đang lọc (kiểm tra qua build và props CSVLink) |

## 5. Lưu ý triển khai

- Trên môi trường production cần đặt biến `REACT_APP_API_URL` trỏ tới backend thật, sau đó build lại frontend.
- File CSV dùng dấu phẩy theo chuẩn CSV; Excel cài đặt tiếng Việt có thể cần chọn đúng delimiter khi mở. BOM đã được bật để không lỗi phông tiếng Việt.
- Đây là xuất CSV, chưa phải file `.xlsx` gốc. Nếu cần đúng định dạng Excel nhiều sheet, cần bổ sung thư viện như `xlsx` ở giai đoạn sau.
