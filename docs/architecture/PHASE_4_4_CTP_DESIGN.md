# Phase 4.4 – CTP

## Khả thi
Trước 4.4 dự án không có mô hình sản xuất, nên CTP phải kèm mô hình nguồn lực: định mức, tổ máy, lệnh sản xuất.
Chủ dự án đã quyết xây. Số liệu sản xuất do người dùng nhập; chưa có dữ liệu sản xuất thật nào.

## Phạm vi
- Định mức một cấp, một công đoạn, một tổ máy cho mỗi thành phẩm. Nguyên liệu không được có định mức riêng.
- Công suất hữu hạn: phút/ngày của tổ máy, nghỉ Chủ nhật, xếp xuôi từ ngày đủ nguyên liệu.
- Không hỗ trợ sản phẩm theo dõi lô/serial.

## Cách tính
CTP = ATP của thành phẩm + phần thiếu được sản xuất. Ngày = muộn nhất giữa ngày các nguồn ATP và ngày xong lệnh.
Ngày đủ nguyên liệu = ATP từng nguyên liệu (tồn chưa giữ, PO đã gửi có ngày). Không có định mức thì không trả ngày.

## Chống hứa trùng
- Nguyên liệu có trong kho được giữ ngay (`production_reservation`, cộng vào `stock_balance.reserved`).
- Phần chưa về là một "lời đòi" trong hàng ưu tiên lời hứa, xếp theo lúc tạo lệnh.
- Lệnh đang mở là nguồn cung của thành phẩm; thiếu nguyên liệu đúng ngày bắt đầu (`MATERIAL_LATE`) hoặc quá hạn
  (`MO_OVERDUE`) thì bị loại khỏi ATP cho tới khi xếp lại lịch.
- Thứ tự khóa: lệnh → sản phẩm (kèm sản phẩm liên quan) → tổ máy.

## Trình tự tạo lệnh
```mermaid
sequenceDiagram
    participant U as Admin
    participant A as API
    participant D as CSDL
    U->>A: GET /api/ctp
    A->>D: ATP thành phẩm, ATP nguyên liệu, tải tổ máy
    A-->>U: ngày sớm nhất, nguyên liệu, lịch (chưa giữ gì)
    U->>A: POST /api/production-orders (ClientKey)
    A->>D: khóa sản phẩm, khóa tổ máy
    A->>D: ghi lệnh, tải công suất, giữ nguyên liệu, tính lại lời hứa
    A-->>U: mã lệnh, ngày xong
```
Hoàn thành: giữ nốt nguyên liệu (thiếu thì 409) → ghi sổ kho `ProductionIssue` và `ProductionReceipt`.
