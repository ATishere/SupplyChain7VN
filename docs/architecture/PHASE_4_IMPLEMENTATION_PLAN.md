# Phase 4 — Kế hoạch (đề xuất, chưa được duyệt)

## Thứ tự
`4.0 -> 4.3 -> 4.2 -> 4.5 -> 4.6 -> 4.1 -> 4.7`; 4.4 không xây (xem gap analysis). Giữ số hiệu của đề bài.
Lý do: làm cái có dữ liệu trước; 4.2 chạy được với baseline đơn giản; 4.1 chờ dữ liệu thật.
Mỗi sub-phase: thiết kế -> test trước -> làm -> hồi quy -> soát diff -> commit local -> báo cáo -> chờ duyệt.

## 4.0 — Nền dữ liệu và kiến trúc
Làm: view/bảng nhu cầu theo ngày; đo lead time; lý do từ chối do thiếu hàng; ghi thanh toán tay (chống ghi lặp, hủy
bằng bút toán `Void`); lệnh CLI cho tác vụ định kỳ.
Nghiệm thu: nhu cầu đối soát được với đơn; công nợ giảm đúng khi ghi thu; không thu quá số phải thu.

## 4.3 — Supplier Intelligence
Đúng hạn, trễ trung bình/trung vị, tỷ lệ đáp ứng, lịch sử giá, thời gian trả lời RFQ, theo kỳ; mỗi số kèm cỡ mẫu và
công thức; dưới 5 PO đến hạn hiển thị "chưa đủ dữ liệu" (ngưỡng đề xuất). Không tự loại NCC.
Nghiệm thu: giao nhiều đợt, giao thiếu, PO hủy, đổi ngày hẹn cho đúng số.

## 4.2 — Tối ưu tồn kho
ROP = nhu cầu trong lead time + safety stock. Vị thế tồn = on-hand - giữ - hết hạn + đang về hợp lệ - cam kết chưa giữ.
Đề xuất lưu cùng đầu vào; người dùng nhận/từ chối; nhận thì tạo PR đúng một lần. Không tự tạo PO.
Nghiệm thu: không tính trùng reservation/PO đã nhận; bấm lặp ra một PR.

## 4.5 — Workflow
Bắt đầu với PR, PO, RFQ award: bước theo vai trò + ngưỡng tiền, có phiên bản, chụp lại khi nộp. Giữ cấm tự duyệt.
Chứng từ đang chờ duyệt khi triển khai tiếp tục theo luật cũ.

## 4.6 — Thanh toán (một cổng: đề xuất VNPay sandbox)
Payment request, IPN xác minh chữ ký, idempotent, đối soát, hết hạn. Hoàn tiền chỉ sau khi đọc tài liệu chính thức.
Không khóa thật, không lưu dữ liệu thẻ.

## 4.1 — Dự báo
Cổng dữ liệu (ngưỡng ở data readiness) -> baseline -> rolling-origin backtest (WAPE, MASE, MAE) -> chỉ thêm mô hình
phức tạp khi thắng baseline. Không đủ dữ liệu thì hiển thị đúng như vậy.

## 4.7 — Kế toán và HĐĐT
Adapter + bảng outbox + đối soát. Một nhà cung cấp, chỉ sandbox. Không gọi là hóa đơn hợp pháp.

## Tiêu chí chung
Test cũ đạt, test mới trên MariaDB + MySQL (+ TiDB nếu dùng), build đạt, migration chạy lại được, phân quyền ở backend,
tài liệu khớp code. `PHASE_4_TEST_REPORT.md`, `PHASE_4_KNOWN_LIMITATIONS.md` viết khi có triển khai.

## Đã quyết (2026-12-23)
- DB: TiDB.
- Dữ liệu: tự sinh dữ liệu mô phỏng, ghi rõ là mô phỏng.
- Định nghĩa nhu cầu: theo đề xuất trong data readiness.
- 4.0 được duyệt.

## Còn cần quyết
- CTP: đã quyết xây (bản một cấp, xem PHASE_4_4_CTP_DESIGN.md).
- Cổng thanh toán và nhà cung cấp HĐĐT (trước 4.6).
