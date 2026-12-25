# Phase 3.2: RFQ và báo giá (nội bộ, không commit)

Áp dụng D5 (không bắt buộc từ PR; giấu giá đến hạn), D6 (một NCC thắng cả RFQ; người tạo không tự trao),
D7 (đơn giá, VAT, lead time, ngày giao, số tối thiểu, ghi chú; một loại tiền; không đính kèm file).

## Trạng thái RFQ
`Draft -> Published -> Closed -> Awarded`; hủy được từ Draft/Published/Closed (bắt buộc lý do).
Không có job nền: `Published` mà đã qua hạn được coi là `Closed` (tính lúc đọc và ghi).
Admin được đóng sớm (bắt buộc lý do, có audit); đóng sớm thì không ai nộp thêm, giá được mở.
Chưa có sửa RFQ: sai thì hủy và tạo lại.

## Giờ
Hạn nộp lưu UTC, so với giờ server. API nhận và trả ISO có `Z`; trình duyệt tự đổi giờ địa phương.

## Bảo mật
- Trước khi đóng, API admin chỉ trả ai đã nộp, phiên bản, giờ nộp. Không trả giá, ngày giao, ghi chú.
- NCC chỉ thấy RFQ được mời và đã phát hành; còn lại 404. Không thấy danh sách mời, giá người khác,
  ghi chú nội bộ, mã PR, người lập, lý do trao thầu, tồn kho, giá niêm yết.
- Kết quả với NCC: Open, Closed, Cancelled, Won, Lost. Mã PO chỉ hiện khi PO đã gửi cho họ.

## Báo giá
- Mỗi lần nộp là một phiên bản mới, chỉ thêm, không sửa bản cũ. Chỉ bản mới nhất có hiệu lực.
- Phải đủ mọi dòng (vì một NCC thắng cả RFQ).
- Nộp lại y hệt bản mới nhất: trả lại bản đó, không tạo phiên bản (chống bấm lặp).

## Trao thầu
Khóa dòng RFQ. Điều kiện: đã đóng; người trao khác người tạo; có lý do; báo giá là bản mới nhất;
NCC còn hoạt động; ngày giao chưa qua; số tối thiểu của mỗi dòng không vượt số cần mua;
nếu từ PR thì PR còn Approved và chưa có PO.
Tạo đúng một PO (trạng thái chưa gửi) theo giá, VAT, ngày giao của báo giá; `rfq_award` khóa chính theo RFQ.
Gọi lại với cùng báo giá trả đúng PO cũ; báo giá khác trả 409.
Sau đó PO đi theo luồng cũ: admin gửi, NCC xác nhận. PO bị hủy thì RFQ vẫn Awarded (tạo RFQ mới).

## Khác kế hoạch
Không tạo bảng `idempotency_key`: nộp báo giá và trao thầu đã chống lặp bằng chính dữ liệu.
Bảng chung sẽ thêm khi 3.3/3.4 thật sự cần.

## DB (019-024, mỗi file một bảng, chạy lại được)
`rfq`, `rfq_item`, `rfq_invite`, `quote`, `quote_item`, `rfq_award`.

## API
- Admin: `GET|POST /api/rfqs`, `GET /api/rfqs/{id}`, `POST /api/rfqs/{id}/publish|close|cancel|award`.
- NCC: `GET /api/supplier/rfqs`, `GET /api/supplier/rfqs/{id}`, `POST /api/supplier/rfqs/{id}/quotes`.

## Kết quả
Backend 96; API 85 trên MySQL 8 và MariaDB 10.11; schema 39 (MySQL); giao diện 67 (lần đầu 1 test lỗi, log bị cắt
nên không rõ test nào, chạy lại đạt đủ; sau khi vá icon chạy lại 4 bộ 24/24, build đạt).
Bấm thử: tạo, phát hành, NCC nộp, đóng sớm, admin thứ hai trao thầu, ra một PO.
Chưa kiểm: TiDB, điện thoại, hủy RFQ và lấy từ PR trên trình duyệt (chỉ qua test).
