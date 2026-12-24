# Phase 4 — Gap analysis

| Sub-phase | Khoảng trống chính | Phụ thuộc | Cỡ | Rủi ro chính |
|---|---|---|---|---|
| 4.0 Nền dữ liệu | chuỗi nhu cầu, lead time, ghi thanh toán tay, cách chạy tác vụ định kỳ | — | vừa | định nghĩa nhu cầu sai làm hỏng 4.1, 4.2 |
| 4.3 Supplier Intelligence | chỉ số trễ, đáp ứng, giá, xu hướng, mẫu tối thiểu | dữ liệu PO/GRN sẵn có | nhỏ | ít mẫu -> kết luận sai |
| 4.2 Tối ưu tồn | safety stock, ROP, đề xuất + quyết định, tạo PR không trùng | lead time (4.0) | vừa | tính trùng nguồn cung/giữ hàng |
| 4.5 Workflow | định nghĩa có phiên bản, bước, ngưỡng, ủy quyền | các luồng duyệt hiện có | lớn | hỏng quyền đang đúng; chứng từ đang chờ duyệt |
| 4.6 Thanh toán | yêu cầu thu, IPN, đối soát, hoàn tiền | ghi thanh toán (4.0), công nợ đúng | lớn | tiền thật; callback giả/trùng |
| 4.1 Dự báo | chuỗi, baseline, backtest, lưu phiên bản | **dữ liệu lịch sử thật** | vừa–lớn | không đủ dữ liệu |
| 4.7 Kế toán/HĐĐT | adapter, mapping, retry, phát hành | tài khoản sandbox nhà cung cấp; 4.6 | lớn | pháp lý |
| 4.4 CTP | toàn bộ mảng sản xuất | BOM, năng lực thật | rất lớn | module sản xuất giả |

## CTP
Dự án hiện là thương mại (mua – lưu kho – bán). Đề xuất **không xây** CTP. Phạm vi hợp lý: giữ ATP và ghi trong tài
liệu rằng CTP cần BOM, lệnh sản xuất, lịch năng lực. Chỉ mở lại khi có doanh nghiệp sản xuất và dữ liệu thật.

## Hóa đơn điện tử
Nguồn tham khảo (trang tư vấn, **chưa đối chiếu văn bản gốc**) cho biết Nghị định 254/2026/NĐ-CP hiệu lực từ
01/7/2026, thay Nghị định 123/2020 và 70/2025:
https://thuvienphapluat.vn/phap-luat-doanh-nghiep/bai-viet/chinh-thuc-da-co-nghi-dinh-thay-the-nghi-dinh-123-va-nghi-dinh-70-ve-hoa-don-dien-tu-nghi-dinh-254-2026-nd-cp-22136.html
Phải đọc toàn văn và thông tư hướng dẫn trước khi thiết kế 4.7. Hóa đơn hiện tại là **chứng từ nội bộ**.
MISA meInvoice công bố có môi trường test cho đơn vị tích hợp (https://doc.meinvoice.vn/about); cần đăng ký. Chưa xác
nhận sandbox của Viettel S-Invoice.

## Thanh toán
VNPay có sandbox đăng ký tại https://sandbox.vnpayment.vn/devreg; chỉ IPN (server gọi server, có chữ ký) mới được
đổi trạng thái, trang quay về không được. API truy vấn và hoàn tiền: **chưa đọc tài liệu chính thức**. MoMo chưa khảo sát.
IPN cần URL công khai, nên thử local phải có đường hầm hoặc môi trường staging.

## TiDB (nếu bản thật dùng TiDB)
Tài liệu cho thấy việc thực thi CHECK phụ thuộc phiên bản và biến `tidb_enable_check_constraint`
(https://docs.pingcap.com/tidb/dev/constraints/). Schema dựa nhiều vào CHECK, nên phải xác nhận trên đúng phiên bản.
Khóa ngoại, `GET_LOCK` (migrate.py dùng) và view cũng chưa được thử.
