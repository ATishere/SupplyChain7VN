# Phase 4 — Độ sẵn sàng dữ liệu

**Chưa biết gì về dữ liệu thật.** Số dưới đây là của `seed_b2b_demo.py`. Để đo dữ liệu thật, chạy
`phase4_data_readiness.sql` (chỉ SELECT) trên một bản sao hoặc bằng tài khoản chỉ đọc.

## Dữ liệu mẫu
| Chỉ số | Giá trị |
|---|---|
| Đơn bán | 3 (1 hoàn tất, 2 chờ) |
| Sản phẩm có đơn / chưa từng bán | 4 / 3 |
| Sản phẩm có từ 12 tuần dữ liệu trở lên | 0 |
| Liên kết NCC–sản phẩm có lead time / giá mua | 0 / 0 (trên 7) |
| Dòng PO / có ngày hẹn / đã nhận hàng | 6 / 3 / 2 |
| NCC có từ 10 PO đã nhận đủ | 0 |
| Hóa đơn / thanh toán | 1 / 0 |

Kết luận trên dữ liệu này: **không đủ để dự báo** hay xếp hạng NCC. Không sinh dữ liệu giả rồi trình bày như thật.

## Định nghĩa nhu cầu (đề xuất, cần duyệt)
- Nhu cầu = số lượng đặt của đơn đã duyệt/đang xử lý/hoàn tất, theo ngày khách cần (không có thì ngày đặt).
- Loại đơn hủy, từ chối. Đơn chờ duyệt không tính vào lịch sử.
- Trả hàng ghi riêng; chỉ trừ khi lý do cho thấy khách không thật sự cần.
- Đơn đóng thiếu: giữ số đặt (khách vẫn có nhu cầu).
- Hết hàng làm số bán thấp hơn nhu cầu; hiện đơn bị từ chối vì thiếu hàng không ghi lý do có cấu trúc.
- Không dùng số bán trong sổ kho làm nhu cầu; `BinTransfer`, điều chỉnh, hủy lô không phải nhu cầu.

## Vấn đề chất lượng phải đo trên dữ liệu thật
Đơn trùng, khoảng trống không giao dịch, đỉnh đột biến, sản phẩm mới, mùa vụ (Tết), đổi mã sản phẩm.

## Ngưỡng cho phép dự báo (đề xuất, chưa kiểm chứng)
| Phương pháp | Tối thiểu |
|---|---|
| Không dự báo, chỉ hiển thị lịch sử | dưới 26 tuần hoặc dưới 12 tuần có bán |
| Moving average, exponential smoothing | từ 26 tuần |
| Seasonal naive theo năm, SARIMA | từ 104 tuần |
| ML theo đặc trưng thời gian | chỉ khi nhiều sản phẩm đủ 104 tuần và thắng baseline khi backtest |

## Cần bổ sung trước
1. Lead time: đo từ `sent_at` đến ngày nhận đủ; cho nhập lead time khai báo khi chưa đủ mẫu.
2. Lý do từ chối/thiếu hàng có cấu trúc (nhu cầu bị mất).
3. Lịch sử bán trước khi dùng hệ thống (nếu có): nhập từ file, đánh dấu nguồn.
4. Số lượng bị từ chối khi nhận hàng (nếu muốn có tỷ lệ lỗi NCC).
