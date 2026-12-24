# SupplyChain7VN: lỗi và giới hạn đã biết

Bối cảnh, phiên bản được audit: [PROJECT_CURRENT_STATE.md](PROJECT_CURRENT_STATE.md). `app.py` = `backend/app.py` tại `e938201`; `App.js`, `CustomerPortal.js` = `frontend/src` tại `e755bd8`.

**Loại bằng chứng**
- **[Tái hiện]**: đã chạy tái hiện trên MySQL 8.0 dùng tạm (qua API, không bấm trên trình duyệt).
- **[Đọc code]**: mới đọc code, chưa chạy.

**Schema**: "Không" nghĩa là sửa được mà không đổi CSDL. Tài liệu này nằm trong repo công khai nên không ghi các bước khai thác hay giá trị bí mật.

## 1. Nghiêm trọng (làm hỏng demo hoặc dữ liệu)

### K01. Tạo chứng từ đồng thời trả 500 [Tái hiện]
- Triệu chứng: 13/40 lần tạo đơn chạy song song từng cặp bị 500 (deadlock 1213); CPR cũng bị.
- Nguyên nhân: `next_code` (`app.py:447-460`) làm `INSERT IGNORE` rồi `UPDATE` trên `doc_sequence` trong cùng giao dịch, không retry (cơ chế khóa là suy luận từ code và mã lỗi).
- Ảnh hưởng: hai người thao tác cùng lúc là có thể lỗi.
- Hướng sửa: gộp thành một câu upsert và retry khi 1213. Phụ thuộc: kiểm thử lại trên TiDB. Schema: Không.

### K02. Một OrderID nhập tay chặn việc tạo đơn [Tái hiện]
- Triệu chứng: sau khi admin đặt mã trùng với số kế tiếp, 3 lần tạo tự động sau đó đều 400; theo cơ chế rollback thì tiếp diễn đến khi sửa DB.
- Nguyên nhân: `app.py:2521-2524` cho mã tay chung không gian với mã sinh; rollback hoàn luôn bộ đếm (`455-458`). `OrganizationID` có cùng kiểu (`916-917`) [Đọc code].
- Ảnh hưởng: đơn khách và convert CPR ngừng hoạt động.
- Hướng sửa: bỏ mã nhập tay, hoặc cấm tiền tố của mã hệ thống. Phụ thuộc: quyết định D7. Schema: Không.

### K03. Sửa đơn hàng, khách hàng, tồn kho luôn trả 400 [Tái hiện]
- Nguyên nhân: giao diện gửi lại nguyên dòng GET; backend từ chối trường lạ (`app.py:527-550`). Khách: `Email, OrganizationID` (`App.js:936,967`). Tồn: `QuantityReserved` (`App.js:769,840`). Đơn: `CustomerName, ItemCount, SourceCPRID`... (`App.js:1050-1051`). Ngoài ra nút Sửa đơn chỉ hiện ở đơn không còn Pending, loại backend vốn từ chối sửa (`App.js:1205`, `app.py:2627`).
- Ảnh hưởng: ba chức năng sửa không dùng được, cả trên production.
- Hướng sửa: chỉ gửi trường được phép, thêm test hợp đồng. Phụ thuộc: không. Schema: Không.

### K04. Không hoàn tất hay hủy đơn được từ giao diện admin; luồng trả hàng đứt [Đọc code]
- Nguyên nhân: đơn khác Pending chỉ có nút Sửa/Xóa (`App.js:1198-1207`), cả hai bị từ chối. Trả hàng cần đơn Completed (`app.py:3710-3712`), còn cổng khách lại hiện nút trên đơn Accepted (`CustomerPortal.js:386-392`).
- Ảnh hưởng: không demo được giao hàng xong và trả hàng.
- Hướng sửa: thêm hành động theo trạng thái; đặt nút trả ở đơn Completed. Phụ thuộc: K06 cho đơn nhiều dòng. Schema: Không.

### K05. Kiểm kê ghi đè biến động phát sinh trong lúc đếm [Tái hiện]
- Triệu chứng: tồn 10, đếm 9, bán 5, hoàn tất: tồn thành 9 thay vì 4. Phiếu nhập sau lúc chụp cũng bị xóa mất.
- Nguyên nhân: chênh lệch tính bằng `đếm - on_hand hiện tại` thay vì `đếm - system_qty` (`app.py:4152-4168`); cho phép hai phiên mở cùng kho.
- Ảnh hưởng: sai tồn kho âm thầm.
- Hướng sửa: tính chênh lệch theo thời điểm đếm; chặn phiên trùng. Phụ thuộc: cần chốt quy tắc "đếm so với số nào" khi có giao dịch giữa lúc chụp và lúc đếm. Schema: Không (thêm thời điểm đếm từng dòng nếu muốn chính xác: Có).

### K06. Đơn nhiều dòng hiển thị sai, không trả hàng được [Tái hiện ở API; giao diện: Đọc code]
- Triệu chứng: 2×A + 10×B hiện thành "A × 12" ở danh sách, hóa đơn, CSV; trả hàng bị 400 vì không gửi `ProductID`.
- Nguyên nhân: `GET /orders` gộp một dòng mỗi đơn (`app.py:2390-2408`); không có endpoint dòng đơn; `App.js:163-180`, `CustomerPortal.js:187-191,474`.
- Ảnh hưởng: mọi CPR từ 2 sản phẩm trở lên cho ra chứng từ sai.
- Hướng sửa: thêm API chi tiết đơn, dựng lại hóa đơn/CSV/trả hàng theo dòng. Phụ thuộc: không. Schema: Không.

## 2. Cao

### K07. Không tạo được tài khoản đầu tiên cho tổ chức hay khách hàng [Tái hiện]
- Nguyên nhân: route tạo user duy nhất chỉ dành cho org_manager và chỉ tạo org_staff (`app.py:1046,1081-1086`). Admin không tạo được manager, tài khoản khách lẻ, cũng không đặt lại mật khẩu manager.
- Ảnh hưởng: onboarding phải dùng SQL hoặc script seed.
- Hướng sửa: API và màn hình cấp tài khoản cho admin. Schema: Không.

### K08. Tài khoản seed với mật khẩu mặc định được công khai [Đọc code; auditor đã đối chiếu hash cục bộ]
- Nguyên nhân: `backend/schema.sql:319-326` chứa hash của các tài khoản seed kèm chú thích mật khẩu gốc, còn trong lịch sử git; `db_v2/migrate_v1_to_v2.sql:267-269` sao chép nguyên hash. README vẫn hướng dẫn nạp file này.
- Ảnh hưởng: nếu production chưa đổi thì ai cũng đăng nhập được. Trạng thái thật: xem mục 5.
- Hướng sửa: đổi hoặc khóa tài khoản trên DB thật ngay, bỏ dòng seed, sửa README. Schema: Không.

### K09. Khách lẻ đã xóa vẫn đăng nhập và đặt hàng [Tái hiện]
- Nguyên nhân: `delete_customer` không đụng `app_user` (`app.py:2370-2372`); login và kiểm tra phiên không xét trạng thái khách lẻ (`281-287`, `689-713`); tra mã không lọc `deleted_at` (`472-477`). Liên quan: admin vẫn tạo/duyệt đơn và convert CPR cho tổ chức đã xóa; đặt lại `Status` mở khóa người dùng của tổ chức đã xóa.
- Ảnh hưởng: hàng có thể xuất cho khách đã xóa. Người dùng tổ chức đã xóa thì bị chặn đúng.
- Hướng sửa: kiểm tra trạng thái khách ở login, phiên và đường ghi. Schema: Không.

### K10. Doanh thu, hoàn tiền, công nợ sai [Tái hiện]
- Triệu chứng: doanh thu gồm cả đơn Pending; trả hết hàng thì hoàn tiền hiện "Completed" nhưng bảng `payment` trống, hóa đơn vẫn Issued, doanh thu và `TotalSpend` không giảm.
- Nguyên nhân: `app.py:3911`, `4235-4263`, `4382-4385`.
- Hướng sửa: định nghĩa doanh thu theo trạng thái và trừ hàng trả; tách "đã duyệt hoàn" khỏi "đã trả tiền". Phụ thuộc: D4. Schema: Không cho báo cáo; Có cho bản ghi hoàn tiền.

### K11. PO bỏ qua giá mua, lấy giá bán [Tái hiện]
- Nguyên nhân: PO từ PR luôn dùng `product.list_price`, giá gửi lên bị bỏ (`app.py:3222-3251`); PO trực tiếp mặc định cũng vậy. `supplier_product.unit_cost` không dùng. Giá trị tồn trên dashboard cũng theo giá bán.
- Ảnh hưởng: chi phí mua sai, không ghi được giá thương lượng.
- Hướng sửa: nhận giá theo dòng, mặc định từ `unit_cost`. Phụ thuộc: dữ liệu `unit_cost`. Schema: Không.

### K12. Gửi lặp tạo hai chứng từ [Tái hiện]
- Triệu chứng: đơn, CPR, PR, PO, trả hàng, kiểm kê đều nhân đôi; GRN một phần cộng kho hai lần.
- Nguyên nhân: không có idempotency key ở các POST tạo mới.
- Hướng sửa: khóa nút khi đang gửi (giảm nhẹ); idempotency key phía server. Schema: Có (cho giải pháp đầy đủ).

### K13. Mọi tài khoản khách đọc được dữ liệu nội bộ [Tái hiện]
- Nguyên nhân: GET `suppliers`, `products`, `warehouses`, `inventory` không chặn vai trò (`app.py:1604,1742,1877,2020`).
- Ảnh hưởng: lộ thông tin nhà cung cấp (gồm mã số thuế, email) và tồn từng kho.
- Hướng sửa: view rút gọn cho khách (giao diện khách đang gọi `products`, `inventory`, nên không thể chỉ trả 403). Schema: Không.

### K14. org_staff sửa được hồ sơ công ty qua đường khác [Tái hiện]
- Nguyên nhân: `PUT /customers/<id>` cho mọi tài khoản không phải admin có `customer_id` trùng sửa SĐT, địa chỉ (`app.py:2315-2334`), vượt quy tắc của `PUT /organizations`.
- Hướng sửa: chỉ cho org_manager và khách lẻ. Schema: Không.

### K15. Sửa khách hàng thiếu trường làm mất loại tổ chức và mã số thuế [Tái hiện qua API]
- Nguyên nhân: `CustomerType` vắng mặt thì mặc định `Individual`, `TaxCode` vắng thì xóa (`app.py:2327-2328`). `POST /organizations` với khách có sẵn cũng ghi đè NULL (`908-913`) [Đọc code].
- Ảnh hưởng: tổ chức biến khỏi danh sách, không tạo được CPR.
- Hướng sửa: chỉ cập nhật trường được gửi. Schema: Không.

### K16. Nút "Hoàn tất" kiểm kê bỏ số vừa nhập chưa lưu [Đọc code]
- Nguyên nhân: `App.js:1920-1928` không lưu trước khi hoàn tất; backend coi dòng trống bằng số hệ thống.
- Ảnh hưởng: mất kết quả đếm, phiên đã đóng không sửa được.
- Hướng sửa: lưu rồi mới hoàn tất, hoặc chặn và cảnh báo. Schema: Không.

## 3. Trung bình

| ID | Triệu chứng | Nguyên nhân | Bằng chứng | Ảnh hưởng | Hướng sửa / phụ thuộc | Schema |
|---|---|---|---|---|---|---|
| K17 | Xóa/hủy/từ chối đơn sinh từ CPR: CPR kẹt "Converted"; CPR Approved không hủy/từ chối được | `app.py:2677-2695,1509` | Tái hiện | nhu cầu bị mất | trả CPR về Approved, thêm đường hủy | Không |
| K18 | Hủy PO tạo từ PR: PR kẹt "Converted", không lập PO thay thế | `app.py:3213-3217,3608` | Tái hiện | không mua lại được | trả PR về Approved | Không |
| K19 | PO nhận một phần không đóng được | `app.py:3601-3604` | Tái hiện | PO treo mãi, sẽ thổi phồng nguồn cung của ATP | "đóng thiếu" kèm lý do | Có |
| K20 | Admin tự tạo và tự duyệt PR, lập PO, nhận hàng | `app.py:3041-3081`; seed demo cũng tạo vi phạm này | Tái hiện | không phân tách nhiệm vụ | chặn tự duyệt; cần người duyệt thứ hai (D3) | Không |
| K21 | Sản phẩm, kho, nhà cung cấp đã xóa mềm vẫn dùng được khi ghi | `app.py:472-477` | Tái hiện | chứng từ trỏ dữ liệu đã xóa | lọc `deleted_at` ở đường ghi | Không |
| K22 | Đầu vào xấu trả 500 (số quá lớn, ngày sai, mã quá dài, body là mảng); số lượng 1.9 bị cắt còn 1 | thiếu validate, `int()` | Tái hiện | lỗi khó hiểu, nhập sai âm thầm | validate chung, trả 400 | Không |
| K23 | Sai số làm tròn: 100/3 lưu 99.99; tổng hoàn từng phần vượt hóa đơn (1.16 hoàn 1.17) | `app.py:2517,2652`; `core_utils.py:62-72` | Tái hiện | lệch tiền | lưu thành tiền; dòng hoàn cuối lấy phần còn lại | Không |
| K24 | Sức chứa kho không được kiểm tra | không có kiểm tra ở đường nhập | Tái hiện | tồn vượt sức chứa | quyết định cảnh báo hay chặn | Không |
| K25 | Mật khẩu dài trên 72 byte (dễ gặp với tiếng Việt) có thể gây 500 | `core_utils.py:74-88` cho 128 ký tự; bcrypt 5 báo lỗi; phụ thuộc không ghim | hàm thư viện: đã chạy; đường qua app: Đọc code | đăng nhập/đổi mật khẩu lỗi | giới hạn theo byte; ghim phiên bản | Không |
| K26 | Sửa đơn Pending làm mất giá trị không gửi lên; đơn từ CPR đã duyệt đổi được sản phẩm/số lượng/giá | `app.py:2412,2633-2662` | Đọc code | lệch với nội dung đã duyệt | cập nhật từng phần; khóa đơn từ CPR | Không |
| K27 | GRN không có kho thì đoán theo dòng đầu rồi áp cho mọi dòng | `app.py:3398-3403` | Đọc code | nhập nhầm kho | bắt buộc chọn kho | Không |
| K28 | Tỷ lệ đúng hạn nhà cung cấp hiện 100% khi chưa có dữ liệu; PO quá hạn chưa nhận không bị tính; nhận 1 đơn vị vẫn là đúng hạn | `app.py:1597`; `schema_v2.sql:799-810` | Đọc code | đánh giá sai | sửa view và hiển thị "chưa có dữ liệu" | Có (view) |
| K29 | "Đơn gần đây"/"đơn của tôi" hiện đơn cũ nhất | `App.js:363`; `CustomerPortal.js:81` đảo thứ tự API | Đọc code | demo trông sai | bỏ đảo | Không |
| K30 | Bộ lọc sổ kho cho trả hàng và hủy đơn luôn rỗng | `utils/format.js` dùng tên loại khác `schema_v2.sql:276-278` | Đọc code | không tra cứu được | đổi đúng mã | Không |
| K31 | Hóa đơn: đơn giá lấy giá hiện tại, hai số hóa đơn, in được cho đơn chưa duyệt, nhiều nội dung gắn cứng, tổ chức thấy sai khối khách hàng | `App.js:36-44,105,131-134,171,180,1180` | Đọc code | chứng từ không tin cậy | dựng từ dữ liệu `sales_invoice`; cần K06 | Không |
| K32 | Nội dung hiển thị không đúng thực tế: đơn vị "Tấn", nhãn "Trực tiếp", "PR cho phần thiếu" thực ra lấy đủ số lượng, "Hoàn tất" PO không làm gì, "hạn mức mua hàng" ở landing, email bịa ở sidebar | `App.js:258,710,1422-1426,2338-2349`; `LandingPage.js:42`; `AppShell.js:31` | Đọc code | dễ bị bắt lỗi khi bảo vệ | sửa hoặc bỏ | Không |

## 4. Thấp và cấu hình [Đọc code]

| ID | Nội dung | Vị trí | Hướng sửa | Schema |
|---|---|---|---|---|
| K33 | TLS tới DB không xác minh chứng chỉ máy chủ | `backend/db.py` | bật verify với CA | Không |
| K34 | Rate limit theo IP, trong bộ nhớ từng tiến trình; thiếu `TRUST_PROXY_HOPS` thì dùng chung một hạn mức; `/health?deep=1` công khai, không giới hạn | `app.py:30-32,137-142,295-311` | cấu hình đúng, giới hạn theo tài khoản | Không |
| K35 | Không security header/CSP; JWT ở `localStorage`; `revoked_token` không được dọn | `app.py:116-129`; `auth/auth.js` | thêm header, đặt `expires_at` và dọn | Không |
| K36 | Phụ thuộc không ghim; CI không test frontend, không test DB thật, không quét phụ thuộc/bí mật | `requirements.txt`; `.github/workflows` | ghim và mở rộng CI | Không |
| K37 | Repo công khai chứa nhiều báo cáo bảo mật và địa chỉ backend thật; một tài liệu cũ trích một đoạn cấu hình bí mật | `SECURITY_*.md`; `keep-alive.yml` | chuyển báo cáo ra ngoài; không tái sử dụng giá trị cũ | Không |
| K38 | Một số GET không trả kết nối khi lỗi; danh sách PR/PO N+1; không phân trang | `app.py:1229-1241,2022-2028,4210-4325` | `try/finally`, phân trang | Không |
| K39 | Dark mode có khối nền cứng, hóa đơn in mất biến CSS; overlay hóa đơn không đúng chuẩn dialog; biểu đồ không có mô tả chữ | `App.js:56-89,119-139,264-292` | dùng token, bổ sung a11y | Không |

## 5. Chưa kiểm chứng (không được coi là đã xác nhận)

| Mục | Cần làm |
|---|---|
| **Production có còn dùng mật khẩu seed mặc định không** (K08) | chủ dự án kiểm tra và đổi ngay |
| TiDB: CHECK (59 ràng buộc) có được cưỡng chế không (theo hiểu biết về tài liệu TiDB, mặc định tắt) | đọc `tidb_enable_check_constraint`, `SELECT VERSION()` |
| TiDB: khóa ngoại và CASCADE (tùy phiên bản) | `tidb_enable_foreign_key`, `foreign_key_checks` |
| TiDB: snapshot lấy lúc BEGIN, đọc thường sau `FOR UPDATE` có thể thấy dữ liệu cũ, nguy cơ trả/nhận vượt (`app.py:3346-3352,3693-3741`). Trên MySQL 8.0 không tái hiện được | test đồng thời trên TiDB |
| TiDB: script migrate v1→v2 dùng `CREATE TABLE AS SELECT` (TiDB không hỗ trợ theo hiểu biết hiện có); múi giờ phiên ảnh hưởng ngày đúng hạn | thử trên cluster thử nghiệm |
| Production dùng TiDB hay Aiven, Render lấy code từ repo nào | xác nhận trên dashboard |
| Biến môi trường thật (`TRUST_PROXY_HOPS`, `CORS_ORIGINS`, `DB_SSL_DISABLED`); mật khẩu DB và khóa JWT cũ đã xoay chưa | kiểm tra dashboard |
| Deadlock khi duyệt đồng thời hai đơn khóa sản phẩm theo thứ tự ngược nhau (`app.py:2714-2722`) | đọc code thấy có thể; thử tái hiện thì **không xảy ra**, chưa đủ để loại trừ |
| Giao diện có thể chạm 429 khi chuyển trang nhanh; in hóa đơn có chạy `onload` không | thử trên trình duyệt |
| Lỗ hổng phụ thuộc | chưa chạy `npm audit`, `pip-audit` |

Đã thử và **không tái hiện được** trên MySQL 8.0: bán vượt đơn vị cuối cùng khi duyệt đồng thời, nhận hàng vượt, trả vượt, convert/nhận/hoàn tất trùng lặp đồng thời, đọc/ghi chéo tổ chức trên chứng từ.
