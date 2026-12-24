# Phase 4.3 — Đánh giá nhà cung cấp: thiết kế

## Hiện trạng
Đã có: tỷ lệ đúng hạn mức PO (K28, trên danh sách NCC), view lead time (4.0), lịch sử đổi ngày hẹn, đóng thiếu,
phản hồi của NCC, RFQ/báo giá. Chưa có: số lượng bị từ chối khi nhận hàng, nên **không tính được tỷ lệ lỗi**.
Không cần migration; chỉ đọc dữ liệu.

## Cách tính (một định nghĩa duy nhất, `backend/supplier_stats.py`)
- Hạn của dòng PO = **ngày hẹn đầu tiên** (dời ngày không xóa được trễ).
- Bỏ qua: PO nháp; PO chưa gửi và chưa nhận gì; PO bị NCC từ chối và chưa nhận gì; PO hủy trước hạn.
- Đúng hạn (mức PO): mọi dòng nhận đủ không muộn hơn hạn. Chưa đến hạn và chưa đủ thì chưa tính.
- Ngày trễ: chỉ trên PO đã nhận đủ; mỗi PO lấy dòng trễ nhất; giao sớm tính 0. PO quá hạn chưa đủ đếm riêng.
- Tỷ lệ đáp ứng: trung bình theo dòng của min(đã nhận, đã đặt) / đã đặt, trên dòng đã đến hạn hoặc đã xong.
- Trả lời RFQ: từ lúc phát hành đến bản báo giá đầu tiên; lời mời chưa hết hạn và chưa trả lời không tính.
- Kỳ xem: N tháng gần nhất theo hạn giao (PO quá hạn còn mở luôn tính).
- Lead time và so sánh: chỉ khi lọc theo **một sản phẩm**, để không trộn hàng khác nhau.
- Lịch sử giá: đơn giá trước VAT của PO đã gửi, không hủy; báo giá chỉ hiện khi RFQ đã hết hạn nộp.

## Cảnh báo rủi ro (luật, không phải AI, không phải điểm gộp)
| Cờ | Điều kiện |
|---|---|
| OVERDUE_OPEN | còn PO quá hạn chưa nhận đủ (hiện cả khi mẫu nhỏ) |
| ON_TIME_LOW | đúng hạn < 80% |
| FILL_LOW | đáp ứng < 95% |
| REJECTIONS | NCC từ chối >= 2 PO |
| DOWNTREND | 90 ngày gần nhất kém 90 ngày trước >= 20 điểm, mỗi đoạn >= 3 PO |

Dưới 5 PO đã đánh giá: "Chưa đủ dữ liệu", không xếp mức. Đủ mẫu: 0 cờ = Thấp, 1 = Cần theo dõi, >= 2 = Cao.
Hệ thống không tự loại hay tự chọn NCC.
