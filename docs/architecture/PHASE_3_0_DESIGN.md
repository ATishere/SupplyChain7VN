# Phase 3: quyết định đã duyệt và thiết kế 3.0 (nội bộ, không commit)

## Nguyên tắc chủ dự án đã chốt (ưu tiên khi mâu thuẫn)
- Supplier đổi ngày giao chỉ là **đề xuất**: ghi nhận và cảnh báo; người có thẩm quyền duyệt mới áp dụng và tính lại ngày hứa.
- Giữ nguyên tắc reservation và sổ kho của Phase 2.
- Hủy đơn giao một phần phải tách: đã xuất, đang giữ, chưa thực hiện.
- Supplier Portal chặn mặc định, kiểm trạng thái tài khoản và sở hữu dữ liệu ở backend, không kế thừa quyền customer hay admin.
- Không đổi database production, không chuyển nền tảng khi chưa duyệt riêng. Kiểm thử MySQL/MariaDB và TiDB, ghi khác biệt.

## Quyết định D1-D14 (duyệt đề xuất mặc định)
| # | Quyết định | Chạm vào | Áp dụng ở |
|---|---|---|---|
| D1 | Xác định nền tảng thật bằng đối chiếu cấu hình; hỗ trợ cả MySQL/MariaDB và TiDB | dữ liệu | 3.0 trở đi |
| D2 | Mỗi nhà cung cấp nhiều tài khoản, admin tạo/khóa | bảo mật | 3.1 |
| D3 | Xác nhận PO không quyết định PO có vào ATP; chỉ hiển thị "chưa xác nhận" | dữ liệu | 3.1 |
| D4 | Đề xuất đổi ngày chờ duyệt | phê duyệt | 3.1 |
| D5 | RFQ không bắt buộc từ PR; giấu giá tới hạn nộp | bảo mật | 3.2 |
| D6 | Một nhà cung cấp mỗi RFQ; người tạo RFQ không tự trao thầu | phê duyệt | 3.2 |
| D7 | Báo giá: đơn giá, VAT, lead time, ngày giao, số tối thiểu, ghi chú; một loại tiền; không file đính kèm | dữ liệu | 3.2 |
| D8 | Hóa đơn một lần khi duyệt đơn | giao dịch | 3.3 |
| D9 | Phần chưa xuất được hủy kèm lý do; phần đã xuất giữ nguyên, hoàn bằng trả hàng | tồn kho | 3.3 |
| D10 | Hàng hết hạn: chặn, không vượt quyền | tồn kho | 3.5 |
| D11 | Chỉ đổi cách theo dõi khi tồn bằng 0; tồn cũ là "lô không xác định" | dữ liệu | 3.5 |
| D12 | Serial làm cuối, có thể bỏ | phạm vi | 3.5 |
| D13 | Mỗi kho có bin mặc định; chưa làm chuyển kho | tồn kho | 3.4 |
| D14 | Không gửi email | phạm vi | tất cả |

## Thiết kế 3.0
Hai lớp chặn mặc định, đều ở backend.

1. **Vai trò hợp lệ** (kiểm phiên và đăng nhập): chỉ `admin`, `org_manager`, `org_staff`, `customer`. Vai trò khác bị 403 ở mọi API cần đăng nhập, kể cả `/api/auth/*`. 3.1 thêm `supplier` cùng nhánh kiểm trạng thái riêng.
2. **Chính sách theo endpoint** (`backend/access.py`): mỗi endpoint khai báo vai trò được gọi. Endpoint không khai báo bị 403 với mọi người, kể cả admin. Test bắt buộc mọi route mới phải khai báo.

Chính sách chép đúng quyền handler đang có; các kiểm tra trong handler (sở hữu dữ liệu theo tổ chức/khách) giữ nguyên. `claims_customer_code` chỉ trả `customer_id` cho vai trò `customer`.

Không đổi schema, không đổi giao diện.

### Giới hạn
Chưa có tài khoản supplier (schema còn chặn), nên "supplier A không đọc được dữ liệu supplier B" ở 3.0 chỉ đúng vì supplier không đọc được gì. Phải kiểm lại bằng dữ liệu thật ở 3.1.
