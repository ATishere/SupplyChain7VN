# Phase 3: kế hoạch triển khai (chờ duyệt)

## Thứ tự
| # | Sub-phase | Lý do |
|---|---|---|
| 3.0 | Chặn mặc định và chuẩn bị | bắt buộc trước khi có tài khoản bên ngoài |
| 3.1 | Supplier Portal | nền cho RFQ |
| 3.2 | RFQ và báo giá | dùng cổng 3.1 |
| 3.3 | Multi-stage Fulfillment | tạo bước xuất kho thật cho 3.4, 3.5 |
| 3.4 | Bin (kèm bảng chi tiết tồn đã chừa sẵn lô) | đổi so với gợi ý: chiều tồn kho làm một lần |
| 3.5 | Lot, Expiry, FEFO; Serial sau cùng | dựa trên 3.3 và 3.4; khó nhất |

Gợi ý ban đầu là Lot trước Bin. Em đảo lại vì bin áp cho mọi sản phẩm còn lô chỉ cho một số, và bin kiểm chứng được bảng chi tiết tồn trước khi thêm FEFO.

Có thể dừng sau 3.2 (trọn nhánh mua) hoặc sau 3.3.

## Quy trình mỗi sub-phase
Viết test trước → làm → test liên quan → toàn bộ test backend (hai bộ DB thật chạy trên hai database sạch riêng) → test và build frontend → bấm thử luồng trên trình duyệt → soát diff và migration → commit local → báo cáo và chờ duyệt. Không push, không deploy.

## 3.0 Chặn mặc định
- Phạm vi: danh sách route cho từng loại tài khoản, từ chối mọi thứ còn lại; lọc nhà cung cấp đã xóa khi tạo PO; khóa chạy cho `migrate.py`.
- Test trước: quét `url_map` với token của một vai trò lạ, mọi route nghiệp vụ trả 403.
- Xong khi: test Phase 1-2 vẫn đạt.

## 3.1 Supplier Portal
- DB: `account_type='supplier'`, `app_user.supplier_id`, role `supplier`, nới hai CHECK; `po_supplier_response` (chỉ thêm).
- API: `/api/supplier/me`, `/purchase-orders`, `/purchase-orders/{id}/respond`, `/propose-date`; admin duyệt đề xuất ngày.
- Frontend: layout supplier, danh sách/chi tiết PO, lịch sử; phần tạo tài khoản ở màn Tài khoản.
- Test: A không thấy dữ liệu B; bị khóa mất quyền ngay; phản hồi không chứa mã đơn khách hay lời hứa.

## 3.2 RFQ
- DB: `rfq`, `rfq_item`, `rfq_invite`, `quote`, `quote_item`, `rfq_award` (UNIQUE), `idempotency_key`.
- API: tạo/phát hành/đóng/hủy RFQ; supplier xem và nộp báo giá; so sánh; trao thầu kèm lý do; tạo PO.
- Frontend: màn RFQ, bảng so sánh, form báo giá.
- Test: nhiều dòng, nhiều NCC; quá hạn; bản đã nộp không sửa; báo giá không hợp lệ không chọn được; bấm lặp ra đúng một PO; hai người trao thầu cùng lúc.

## 3.3 Fulfillment
- DB: trạng thái và lịch sử shipment; số đã tiêu thụ trên reservation; sửa `v_so_item_fulfilment` để chỉ tính shipment đã xuất.
- Trạng thái shipment: Draft → Picking → Packed → Dispatched → Delivered; Cancelled (chỉ trước Dispatched). Xuất kho và ghi sổ tại Dispatched.
- Trạng thái giao của đơn được **suy ra** từ shipment, không thêm vào `so_status_chk`.
- Sửa: hủy đơn đã giao một phần chỉ nhả phần chưa xuất.
- Test: đủ, một phần, nhiều đợt, vượt, xuất lặp, hủy đợt, đồng thời, không trừ reservation hai lần, đơn cũ.

## 3.4 Bin
- DB: `warehouse_location` (mã duy nhất trong kho; zone/aisle/rack/shelf là thuộc tính, không dựng cây), `stock_detail(warehouse, product, location, lot)`, view đối soát, loại biến động chuyển bin.
- Tích hợp: GRN, dispatch, trả hàng, điều chỉnh, kiểm kê đều qua `stock_change`.
- Test: trùng mã; vượt bin nguồn; chuyển không đổi tổng; kiểm kê đồng thời; tổng bin = tồn.

## 3.5 Lot, Expiry, Serial
- DB: `product.tracking_mode` (none/lot/serial), cờ hạn dùng, `lot`, `serial`, cột lô trên dòng GRN, shipment, biến động.
- Nghiệp vụ: nhập lô khi nhận; FEFO chọn lô lúc soạn; chặn hàng hết hạn; cảnh báo sắp hết hạn; ATP loại hàng hết hạn trước ngày giao.
- Test: serial trùng; lô thiếu; hết hạn; FEFO; truy vết; tổng theo lô khớp sổ.

## Quyết định cần anh chốt
| # | Câu hỏi | Đề xuất |
|---|---|---|
| D1 | Bản thật dùng TiDB hay Aiven MySQL? | xác nhận trước 3.0; tài liệu cũ và code nói khác nhau |
| D2 | Tài khoản supplier: nhiều người mỗi nhà cung cấp? ai tạo? | nhiều người, admin tạo |
| D3 | Xác nhận PO có quyết định PO được tính vào ATP? | không (giữ quy tắc hiện tại), hiển thị "chưa xác nhận" |
| D4 | Supplier đổi ngày giao có áp dụng ngay? | **không**, admin duyệt rồi mới đổi ngày hứa |
| D5 | RFQ có bắt buộc từ PR đã duyệt? Giấu giá đến hạn? | không bắt buộc; giấu đến hạn |
| D6 | Trao thầu: theo cả RFQ hay tách theo dòng/NCC? Người tạo RFQ được trao? | một NCC một RFQ; người khác duyệt |
| D7 | Báo giá gồm gì? | đơn giá, VAT, lead time, ngày giao, số tối thiểu, ghi chú; một loại tiền; chưa đính kèm file |
| D8 | Hóa đơn: một lần khi duyệt hay theo đợt giao? | giữ một lần khi duyệt |
| D9 | Sau khi giao một phần, phần còn lại được hủy? | được, có lý do |
| D10 | Hàng hết hạn: chặn hay cho vượt quyền? | chặn, không vượt |
| D11 | Đổi cách theo dõi khi đang có tồn? | chỉ cho bật khi tồn bằng 0; tồn cũ ghi "lô không xác định" |
| D12 | Serial có cần trong đợt này? | để cuối, có thể bỏ |
| D13 | Bin bắt buộc mọi kho? Có chuyển giữa hai kho? | bin mặc định tự tạo; chưa làm chuyển kho |
| D14 | Gửi email thông báo? | không |

## Việc nên làm trước khi bắt đầu 3.0
Kiểm nốt Phase 1-2 (bấm thử phần còn thiếu, thử migration trên TiDB nháp). Nếu không, Phase 3 sẽ xây trên phần chưa kiểm chứng và nhánh ngày càng khó gộp.

## Tài liệu giao kèm mỗi sub-phase
Sơ đồ luồng và ERD của phần đó, API, ma trận quyền, hướng dẫn migration, báo cáo test, giới hạn đã biết, kịch bản demo.
