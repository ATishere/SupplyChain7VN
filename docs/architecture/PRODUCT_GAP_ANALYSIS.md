# SupplyChain7VN: phân tích khoảng cách sản phẩm

Hiện trạng: [PROJECT_CURRENT_STATE.md](PROJECT_CURRENT_STATE.md). Mã K## trỏ tới [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) (nơi có bằng chứng file:dòng). Mọi mục "Thiếu" và "Nghiệm thu" là **đề xuất, chưa tồn tại**.

Ký hiệu: độ phức tạp S/M/L; giá trị Cao/TB/Thấp; MoSCoW: Must, Should, Could, Won't (đợt này).

## A. Đối tác và đầu vào đơn hàng

### 1. Onboarding tổ chức: PARTIAL · M · Cao · Must
- Hiện có: admin tạo/nâng cấp tổ chức; manager tạo staff. Bài toán: khách B2B mới dùng được ngay.
- Thiếu: cấp manager và tài khoản khách lẻ, đặt lại mật khẩu, màn đổi mật khẩu (K07, K15).
- Phụ thuộc: không. Rủi ro: cấp quyền sai tổ chức.
- Nghiệm thu: admin tạo tổ chức và manager trên giao diện; manager đăng nhập và tạo staff, không dùng SQL.

### 2. Quản lý khách hàng và nhà cung cấp: PARTIAL · S · Cao · Must
- Hiện có: CRUD, xóa mềm. Bài toán: dữ liệu đối tác đúng và được bảo vệ.
- Thiếu: sửa khách được (K03), khóa khách đã xóa (K09), giới hạn dữ liệu khách nhìn thấy (K13, K14), giá và lead time theo nhà cung cấp.
- Phụ thuộc: không. Rủi ro: mất dữ liệu tổ chức khi sửa (K15).
- Nghiệm thu: sửa không mất trường; khách đã xóa không đăng nhập được; khách không đọc được nhà cung cấp.

### 3. Báo giá và nhận đơn: PARTIAL · L · TB · Could (báo giá), Must (đơn nhiều dòng)
- Hiện có: đơn trực tiếp một dòng; CPR nhiều dòng. Báo giá: NOT IMPLEMENTED. Bài toán: chốt giá và số lượng trước khi cam kết.
- Thiếu: API chi tiết/dòng đơn (K06), ngày khách yêu cầu giao, chống gửi lặp (K12), báo giá có hiệu lực.
- Phụ thuộc: báo giá cần chính sách giá. Rủi ro: đổi hợp đồng JSON làm vỡ giao diện.
- Nghiệm thu: đơn 2+ sản phẩm hiển thị, in, xuất đúng từng dòng; gửi lặp chỉ ra một đơn.

### 4. CPR (yêu cầu mua của khách): IMPLEMENTED · S · Cao · Must (giữ ổn định)
- Hiện có: tạo, duyệt nội bộ, admin duyệt/từ chối, convert, giá chụp lúc yêu cầu. Bài toán: kênh đặt hàng B2B có kiểm soát.
- Thiếu: ngày cần hàng, thoát khỏi Approved, không kẹt Converted (K17), liên kết đơn hiển thị trong giao diện.
- Phụ thuộc: ngày yêu cầu cần migration. Rủi ro: thấp.
- Nghiệm thu: hủy đơn đã convert thì CPR xử lý lại được.

### 5. Phê duyệt trong tổ chức: IMPLEMENTED · S · TB · Should
- Hiện có: staff tạo Draft, manager gửi/hủy. Bài toán: công ty khách kiểm soát chi tiêu.
- Thiếu: thông báo đúng ("lưu nháp chờ duyệt" thay vì "đã gửi"), nút hủy đúng quyền; hạn mức duyệt (chưa cần).
- Phụ thuộc: không. Rủi ro: thấp.
- Nghiệm thu: staff không gửi thẳng được; giao diện không hiện hành động sẽ bị 403.

### 6. Xác nhận đơn bán: PARTIAL · M · Cao · Must
- Hiện có: Accept trừ kho, lập shipment và hóa đơn; giao diện chỉ Accept/Reject. Bài toán: cam kết với khách.
- Thiếu: Processing/Completed/Cancelled trên giao diện (K04), ngày hứa giao, xác nhận một phần.
- Phụ thuộc: 7, 8 cho lời hứa. Rủi ro: đụng tồn kho và hóa đơn.
- Nghiệm thu: đi trọn Pending → Completed và hủy có hoàn kho từ giao diện.

## B. Cam kết hàng và cung ứng

### 7. ATP (Available-to-Promise): NOT IMPLEMENTED · L · Cao · Must (giai đoạn 2)
- ATP là tính năng tiêu chuẩn của ngành, không phải phát kiến mới; điểm nhắm tới là **giải thích được**. CTP không nằm trong phạm vi vì không có mô hình năng lực.
- Bài toán: giao được không, bao nhiêu, khi nào, vì sao thiếu.
- Thiếu: tính theo mốc thời gian = tồn khả dụng + PO mở theo ngày dự kiến - giữ hàng và nhu cầu; liệt kê nguồn; quy tắc cho PO quá hạn/không ngày.
- Phụ thuộc: 3 (ngày yêu cầu), 8, 11 (ngày theo dòng, đóng PO), migration. Rủi ro: cao, sai ATP là hứa sai.
- Nghiệm thu: với bộ dữ liệu cố định, trả số lượng và ngày đúng, liệt kê từng nguồn (kho, PO, số lượng); PO không chắc chắn được nêu rõ.

### 8. Giữ hàng (reservation): NOT IMPLEMENTED · L · Cao · Must (giai đoạn 2)
- Hiện có: cột `reserved` và ràng buộc trong schema, không mã nào ghi.
- Bài toán: nhiều đơn cùng tranh một lượng tồn.
- Thiếu: bảng reservation theo dòng đơn và lịch sử; giữ, tiêu thụ, nhả, hết hạn; đối soát với `reserved`.
- Phụ thuộc: id dòng đơn ổn định, migration, D1. Rủi ro: cao (đồng thời, dữ liệu đơn Pending cũ).
- Nghiệm thu: hai yêu cầu đồng thời cho đơn vị cuối chỉ một thành công; hủy đơn nhả hàng; `reserved` luôn bằng tổng bản ghi đang hiệu lực.

### 9. Yêu cầu mua (PR): PARTIAL · M · Cao · Must
- Hiện có: tạo, duyệt, chuyển thành PO. Bài toán: mua đúng phần thiếu.
- Thiếu: PR từ thiếu hụt có liên kết nguồn (dòng đơn/CPR); nút hiện tại lấy đủ số lượng (K32); chặn tự duyệt (K20); K18.
- Phụ thuộc: 7. Rủi ro: tạo PR trùng cho cùng thiếu hụt.
- Nghiệm thu: thiếu 30 sinh một PR 30 có truy vết; bấm lại không sinh trùng.

### 10. RFQ và báo giá nhà cung cấp: NOT IMPLEMENTED · L · TB · Won't
- Bài toán: so giá, lead time trước khi đặt. Thiếu: toàn bộ.
- Phụ thuộc: 9, `supplier_product`. Rủi ro: phình phạm vi.
- Nghiệm thu (khi làm): một PR gửi 2+ nhà cung cấp, chọn báo giá tạo PO đúng giá.

### 11. Đơn mua (PO): PARTIAL · M · Cao · Must
- Hiện có: tạo, gửi, theo dõi nhận; giao diện chỉ tạo một dòng. Bài toán: nguồn cung tương lai đáng tin.
- Thiếu: giá mua (K11), ngày dự kiến theo dòng và lịch sử đổi ngày, đóng thiếu (K19), hủy trên giao diện, duyệt PO.
- Phụ thuộc: migration. Rủi ro: ngày/PO treo làm ATP sai.
- Nghiệm thu: đổi ngày dự kiến có lịch sử; đóng PO thiếu thì phần còn lại rời nguồn cung.

### 12. Nhận hàng (GRN): PARTIAL · M · Cao · Should
- Hiện có: nhận một phần, chặn vượt, cộng kho qua sổ. Bài toán: tồn khớp hàng thực nhận.
- Thiếu: chống nhân đôi (K12), bắt buộc kho (K27), đảo phiếu, xem lịch sử, kiểm tra chất lượng.
- Phụ thuộc: không. Rủi ro: kiểm chứng đồng thời trên TiDB.
- Nghiệm thu: gửi lại không cộng kho hai lần; đảo phiếu tạo bút toán ngược.

## C. Kho và giao hàng

### 13. Lưu kho: PARTIAL · M · Thấp · Could
- Hiện có: kho, tồn theo kho-sản phẩm. Bài toán: biết hàng ở đâu, kho đầy chưa.
- Thiếu: kiểm tra sức chứa (K24), vị trí/bin, chuyển kho, ngưỡng tồn tối thiểu (`reorder_level`).
- Phụ thuộc: chuyển kho cần loại biến động mới. Rủi ro: thấp.
- Nghiệm thu: nhập vượt sức chứa được cảnh báo/chặn; chuyển kho giữ tổng tồn.

### 14. Biến động tồn kho: IMPLEMENTED · S · Cao · Must (sửa lỗi)
- Hiện có: sổ kho cho mọi thay đổi, điều chỉnh có lý do, kiểm kê. Bài toán: tồn truy vết được.
- Thiếu: sửa kiểm kê (K05, K16), bộ lọc sổ (K30), đối soát `v_stock_reconciliation` trong ứng dụng.
- Phụ thuộc: không. Rủi ro: sai tồn làm hỏng ATP.
- Nghiệm thu: tổng sổ bằng `on_hand` sau mọi kịch bản, kể cả bán trong lúc kiểm kê.

### 15. Soạn hàng và thực hiện đơn: PARTIAL · M · TB · Should
- Hiện có: chọn kho tự động và tách kho lúc Accept. Không có soạn/đóng gói.
- Bài toán: kho biết phải lấy gì, ở đâu.
- Thiếu: phiếu soạn, xác nhận soạn, xuất một phần, backorder.
- Phụ thuộc: D1, 8. Rủi ro: đổi thời điểm trừ kho ảnh hưởng hoàn kho khi hủy.
- Nghiệm thu: phiếu soạn theo kho; xác nhận xuất mới giảm `on_hand`.

### 16. Vận chuyển và giao hàng: PARTIAL · M · TB · Should
- Hiện có: bản ghi shipment tạo tự động, không trạng thái, không API.
- Bài toán: theo dõi giao thật, đo giao đúng hạn.
- Thiếu: trạng thái, ngày dự kiến/thực giao, mã vận đơn, lịch sử.
- Phụ thuộc: migration, 15. Rủi ro: backfill shipment cũ.
- Nghiệm thu: ghi nhận đã giao kèm ngày; so được với ngày hứa.

## D. Sau bán và tài chính

### 17. Trả hàng: PARTIAL · M · TB · Must (luồng chạy được)
- Hiện có: yêu cầu, duyệt, nhập lại kho ở API. Bài toán: xử lý trả hàng có kiểm soát.
- Thiếu: hoạt động từ giao diện (K04, K06), tổ chức tạo phiếu trên giao diện, hàng hỏng không nhập lại, hủy yêu cầu.
- Phụ thuộc: 6. Rủi ro: trả vượt trên TiDB (chưa kiểm chứng).
- Nghiệm thu: đơn Completed trả được từng dòng; không vượt số đã mua.

### 18. Hóa đơn: PARTIAL · M · TB · Should
- Hiện có: tạo khi Accept, hủy khi hủy đơn; bản in dựng ở client.
- Bài toán: chứng từ đúng số liệu đã chốt.
- Thiếu: API đọc hóa đơn, in từ dữ liệu chốt (K31), hạn thanh toán, chứng từ điều chỉnh. Không phải hóa đơn điện tử theo quy định thuế.
- Phụ thuộc: 3. Rủi ro: bị hiểu nhầm là hóa đơn hợp pháp.
- Nghiệm thu: số, dòng, giá, VAT trùng dữ liệu lúc lập, không đổi khi giá sản phẩm đổi.

### 19. Thanh toán: NOT IMPLEMENTED · M · TB · Could
- Hiện có: chỉ bảng `payment`. Bài toán: biết hóa đơn đã thu chưa.
- Thiếu: ghi nhận, hủy phiếu thu, số dư. Không tích hợp cổng thanh toán.
- Phụ thuộc: 18, D4. Rủi ro: hóa đơn cũ đều hiện chưa trả.
- Nghiệm thu: thu một phần giảm dư nợ; không thu vượt.

### 20. Hoàn tiền và công nợ: PARTIAL · M · TB · Could
- Hiện có: tính số tiền hoàn và cờ trạng thái; công nợ chưa có.
- Bài toán: tiền thực hoàn khớp sổ.
- Thiếu: bản ghi hoàn tiền, tách "đã duyệt" và "đã chi" (K10, K23), công nợ trừ hàng trả.
- Phụ thuộc: 19. Rủi ro: báo sai là đã hoàn tiền.
- Nghiệm thu: không trạng thái "đã hoàn" nếu không có bản ghi chi; tổng hoàn không vượt hóa đơn.

## E. Quản trị và phân tích

### 21. Báo cáo: PARTIAL · M · TB · Should
- Hiện có: dashboard admin và tổ chức, xuất CSV đơn. Bài toán: ra quyết định từ số đúng.
- Thiếu: định nghĩa doanh thu, giá trị tồn theo giá vốn (K10, K11), bỏ nội dung sai (K29, K32).
- Phụ thuộc: 11. Rủi ro: số liệu demo bị chất vấn.
- Nghiệm thu: mỗi KPI có định nghĩa và truy được về chứng từ.

### 22. Quy trình và phê duyệt: PARTIAL · M · TB · Should
- Hiện có: máy trạng thái cứng trong code; duyệt CPR, PR, trả hàng.
- Bài toán: đúng người, đúng bước.
- Thiếu: phân tách nhiệm vụ (K20), vai trò nội bộ, đường thoát chứng từ kẹt (K17-K19). Không cần workflow engine.
- Phụ thuộc: D3. Rủi ro: demo một tài khoản sẽ bị chặn tự duyệt.
- Nghiệm thu: người tạo không tự duyệt được; không chứng từ nào kẹt vĩnh viễn.

### 23. Bảo mật và audit trail: PARTIAL · M · Cao · Must
- Hiện có: JWT, thu hồi, kiểm tra phiên mỗi request, bcrypt, rate limit, CORS, audit log ở API.
- Bài toán: chỉ đúng người thấy và làm, có dấu vết.
- Thiếu: K08, K09, K13, K14, K33-K37; màn xem audit; ghi nhận truy cập bị từ chối.
- Phụ thuộc: cấu hình dashboard. Rủi ro: cao nếu K08 còn đúng.
- Nghiệm thu: test phân quyền cho từng vai trò; không tài khoản mật khẩu mặc định.

### 24. Đánh giá nhà cung cấp: PARTIAL · S · TB · Should
- Hiện có: tỷ lệ đúng hạn từ view. Bài toán: biết nhà cung cấp nào hay trễ để hứa an toàn.
- Thiếu: tính theo số lượng, số ngày trễ, PO quá hạn (K28).
- Phụ thuộc: 11. Rủi ro: ít dữ liệu.
- Nghiệm thu: không có lịch sử hiện "chưa có dữ liệu"; PO quá hạn làm giảm điểm.

### 25. Dự báo nhu cầu: NOT IMPLEMENTED · L · Thấp · Won't
- Bài toán: mua trước khi thiếu. Thiếu: toàn bộ.
- Phụ thuộc: lịch sử giao dịch đúng và đủ dài. Rủi ro: dự báo trên dữ liệu seed không có ý nghĩa.
- Nghiệm thu (khi làm): đo sai số trên dữ liệu giữ lại.

## Thứ tự triển khai đề xuất

| Giai đoạn | Nội dung (theo thứ tự) | Lý do | Đổi schema |
|---|---|---|---|
| **0. Không vỡ demo** | đồng bộ 4 commit của main vào nhánh UI (D5); K01, K02; K03 + test hợp đồng; K05, K16; K04; K06; K29, K30. Kiểm tra K08 ngay | lỗi thấy được khi trình diễn | Không |
| **1. Đúng và an toàn** | K07, K09, K13-K15; K17, K18; K10, K11, K20; K22, K25; CI chạy test DB thật; xác minh TiDB; cơ chế migration (D2) | nền bắt buộc trước ATP | chỉ bảng phiên bản |
| **2. Lời hứa đáng tin** | (a) id dòng đơn ổn định, ngày yêu cầu; (b) reservation; (c) ngày dự kiến theo dòng PO, đóng PO; (d) ATP có giải thích; (e) thiếu hụt → PR; (f) bản chụp lời hứa, cập nhật ngày hứa khi nhà cung cấp trễ (K28) | mỗi bước dựa trên bước trước | Có |
| **Hoãn** | giao hàng chi tiết, hóa đơn/thanh toán/hoàn tiền, báo giá, RFQ, vai trò chi tiết, dự báo, CTP | không chặn lõi | tùy |

## Quyết định cần chủ dự án chốt

| # | Câu hỏi | Phương án | Đề xuất |
|---|---|---|---|
| D1 | Khi nào giữ hàng, khi nào trừ kho? | (a) giữ nguyên: trừ lúc Accept; (b) giữ lúc Accept, trừ lúc xuất; (c) giữ ngay từ Pending có hết hạn | **(b)**. Pending chỉ xem ATP, không chiếm hàng. Cần đổi logic hoàn kho |
| D2 | Đổi schema thế nào khi chưa có công cụ migration? | (a) file SQL đánh số + bảng `schema_version` + script chạy nhỏ; (b) Alembic/Flyway; (c) chạy tay | **(a)**: chỉ thêm (không xóa/đổi tên), mỗi ALTER một thay đổi, sao lưu trước, thử trên bản TiDB nháp |
| D3 | Vai trò nội bộ | (a) chỉ admin; (b) thêm sales, purchasing, warehouse; (c) RBAC theo quyền | **(a) kèm quy tắc không tự duyệt** (cần 2 admin) ở giai đoạn 1; (b) sau |
| D4 | Phạm vi thanh toán/hoàn tiền | (a) không làm, đổi nhãn cho đúng; (b) ghi nhận thu/chi thủ công; (c) tích hợp cổng | **(a)** ngay, **(b)** sau giai đoạn 2; không (c) |
| D5 | Merge PR UI trước khi làm tiếp? | (a) cập nhật từ main, merge rồi làm; (b) làm tiếp trên nhánh chồng; (c) bỏ | **(a)**. Nhánh đang thiếu 4 commit của main; lỗi K03, K04 đã có sẵn trên production nên không phải do PR |
| D6 | CSDL và nguồn triển khai thật | TiDB, Aiven MySQL; repo nào cấp cho Render | xác nhận trước giai đoạn 2; nếu TiDB thì test đồng thời và CHECK/FK trên TiDB |
| D7 | Admin được nhập mã chứng từ tay? | (a) bỏ; (b) cho nhưng cấm dạng mã hệ thống | **(a)** |
| D8 | Nguồn cung nào tính vào ATP? | (a) mọi PO mở; (b) chỉ PO đã gửi, có ngày, chưa quá hạn | **(b)**, nguồn bị loại vẫn hiện kèm lý do |
