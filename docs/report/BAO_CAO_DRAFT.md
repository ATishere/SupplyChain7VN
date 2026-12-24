# [TÊN ĐỀ TÀI ĐÃ ĐĂNG KÝ — ghi đúng từng ký tự]

**Nhóm:** [Mã nhóm]  **Nhóm trưởng:** [Họ tên]  **Thành viên:** [Danh sách]
**Hạn nộp:** trước ngày bảo vệ 3 ngày. File: `Group<ID> - <Tên đề tài>.pdf`

> Bản nháp theo mẫu VNU-IS. Các mục đánh dấu `[TODO]` cần nhóm bổ sung: ảnh GUI, bảng test case, số trang thật. Số liệu lấy từ mã nguồn và tài liệu trong repo tại commit `dc7754a`.

---

## Chương 1. Giới thiệu

### 1.1 Bối cảnh và đề tài
Doanh nghiệp B2B vừa và nhỏ thường quản lý tồn kho, mua hàng, bán hàng và công nợ trên nhiều file rời hoặc phần mềm không liên thông. Hệ quả là tồn kho ảo (bán hàng đã hứa nhưng kho không còn), đơn mua hàng không qua duyệt, và công nợ khó đối chiếu. ChainSync là hệ thống quản lý chuỗi cung ứng B2B nhiều vai trò: nội bộ, khách hàng, nhà cung cấp và tổ chức khách hàng.

### 1.2 Các hệ thống tương tự và giới hạn
[TODO: tra cứu và trích nguồn cho 3 hệ thống. Ứng viên để kiểm chứng: Odoo, ERPNext, SAP Business One. Với mỗi hệ thống nêu: phạm vi, mô hình triển khai, chi phí, và điểm chưa phù hợp với bài toán của nhóm, ví dụ khó cấu hình quy trình phê duyệt nhiều bước hoặc chi phí cao cho nhóm nhỏ.]

### 1.3 Động lực giải quyết
Nhóm chọn cách tiếp cận mã nguồn mở, triển khai nhẹ trên dịch vụ miễn phí, với trọng tâm là: kiểm soát tồn khả dụng khi hứa giao hàng (ATP), phê duyệt nhiều bước có ghi vết, và phân quyền mặc định từ chối.

### 1.4 Hệ thống đã triển khai
ChainSync gồm backend Flask (148 endpoint, 11 module nghiệp vụ tách riêng), frontend React 19 (27 trang nội bộ và cổng ngoài), cơ sở dữ liệu TiDB Cloud với 56 migration. Triển khai: backend trên Render, frontend trên Vercel, CI trên GitHub Actions. Chi tiết trong `docs/architecture/PROJECT_CURRENT_STATE.md`.

### 1.5 Đóng góp
1. Mô hình phân quyền mặc định từ chối, mỗi endpoint khai báo vai trò được phép (`access.py`).
2. Quy trình phê duyệt nhiều bước cho đề nghị mua và đơn mua, có phiên bản và ủy quyền (`approvals.py`).
3. Hứa giao hàng dựa trên ATP có giải thích, và CTP cho trường hợp phải sản xuất thêm (`supply.py`, `production.py`).
4. Đề xuất nhập hàng và đánh giá nhà cung cấp bằng thống kê cố định, không dùng mô hình học máy (`replenishment.py`, `supplier_stats.py`).
5. Tích hợp VNPay sandbox với xác thực chữ ký và ghi nhận thanh toán đúng một lần (`vnpay.py`).

### 1.6 Cấu trúc báo cáo
Chương 2 trình bày nền tảng. Chương 3 phân tích yêu cầu. Chương 4 thiết kế kiến trúc và cơ sở dữ liệu. Chương 5 mô tả triển khai và kiểm thử. Chương 6 kết luận.

---

## Chương 2. Nền tảng lý thuyết

- **Quản lý chuỗi cung ứng và ERP:** khái niệm tồn khả dụng (ATP), tồn cam kết, điểm đặt hàng lại, MRP ở mức đơn giản.
- **Quy trình mua hàng:** đề nghị mua (PR), yêu cầu báo giá (RFQ), đơn mua (PO), nhận hàng nhiều đợt.
- **Kiểm soát truy cập:** RBAC, chặn mặc định, JWT HS256 có hạn 60 phút, bcrypt cho mật khẩu.
- **Toàn vẹn dữ liệu:** ràng buộc CHECK, khóa cấp migration (`GET_LOCK`), ghi vết audit.
- **Thanh toán trực tuyến:** cổng VNPay, chữ ký HMAC-SHA512, IPN và đối soát.
- **Công nghệ:** Flask 3, flask-jwt-extended, Flask-Limiter, React 19, TiDB Cloud (tương thích MySQL 8.0), Render, Vercel.

[TODO: viết lại bằng lời của nhóm, kèm trích dẫn nguồn cho từng khái niệm.]

---

## Chương 3. Phân tích yêu cầu

### 3.1 Yêu cầu chức năng
Theo vai trò:
- **Quản trị viên:** quản lý tài khoản, nhật ký kiểm toán, sổ giao dịch thanh toán, đối soát.
- **Nhân viên nội bộ:** sản phẩm, kho, tồn, kiểm kê, đơn bán, đơn mua, đề nghị mua, đề xuất nhập, công nợ.
- **Khách hàng:** xem đơn, thanh toán trực tuyến, gửi yêu cầu mua.
- **Nhà cung cấp:** nhận RFQ, trả báo giá, xem và xác nhận đơn mua.
- **Quản lý tổ chức khách:** xem danh mục, gửi yêu cầu, quản lý thành viên tổ chức.

Các nhóm chức năng chính: xác thực và phân quyền, danh mục, tồn kho (vị trí, lô, hạn dùng, serial), bán hàng và giữ hàng, mua hàng và phê duyệt, nhà cung cấp và RFQ, sản xuất và CTP, tài chính (thu tiền, công nợ, VNPay), báo cáo và audit.

### 3.2 Yêu cầu phi chức năng
| Mã | Yêu cầu | Cách đo |
|---|---|---|
| NFR-01 | Mọi endpoint nghiệp vụ trả 401/403 khi không đủ quyền | Quét `url_map` với token vai trò lạ |
| NFR-02 | Mật khẩu băm bcrypt, chính sách mật khẩu | Unit test `core_utils` |
| NFR-03 | Đăng nhập bị giới hạn 5 lần/phút | Test rate limit (có hạn chế, xem Chương 5) |
| NFR-04 | Header bảo mật và CSP | Kiểm tra header trên production (PR #5) |
| NFR-05 | Ghi nhận thay đổi nghiệp vụ vào audit log | Kiểm tra `audit_log` sau thao tác |
| NFR-06 | Toàn vẹn dữ liệu bằng CHECK và khóa migration | Test DB thật |
| NFR-07 | Triển khai không cần máy chủ riêng | Ghi nhận cấu hình Render, Vercel, TiDB |

### 3.3 Sơ đồ use case
[TODO: vẽ sơ đồ use case cho 5 tác nhân, lưu vào `docs/report/images/usecase.png`.]

### 3.4 Mô tả 10 use case quan trọng

| # | Use case | Tác nhân | Mô tả ngắn |
|---|---|---|---|
| UC01 | Đăng nhập | Mọi người dùng | Nhập tài khoản, nhận JWT, bị khóa sau nhiều lần sai |
| UC02 | Tạo đơn bán và kiểm ATP | Nhân viên | Chọn sản phẩm, hệ thống tính tồn khả dụng và hứa ngày giao |
| UC03 | Duyệt đơn và trừ kho | Nhân viên | Xác nhận đơn, giữ hàng, ghi sổ biến động kho |
| UC04 | Tạo đề nghị mua từ đề xuất nhập | Nhân viên | Từ điểm đặt hàng lại, tạo PR một lần |
| UC05 | Duyệt PR/PO nhiều bước | Quản lý | Duyệt theo chuỗi; người lập không tự duyệt; trả lại để sửa |
| UC06 | Gửi RFQ và nhận báo giá | Nhân viên, NCC | Gửi yêu cầu, NCC trả giá, so sánh |
| UC07 | Nhận hàng theo đợt, lô, serial | Thủ kho | Ghi nhận nhận hàng, kiểm hạn dùng và serial |
| UC08 | Kiểm kê kho | Thủ kho | Tạo phiên kiểm kê, nhập số thực, điều chỉnh |
| UC09 | Thanh toán đơn qua VNPay sandbox | Khách hàng | Chuyển sang cổng, nhận IPN, ghi nhận đúng một lần |
| UC10 | Xem đánh giá NCC | Quản lý | Xem tỉ lệ giao đúng hạn và điểm đánh giá theo lịch sử |

[TODO: mỗi use case cần bảng đầy đủ: tiền điều kiện, luồng chính, luồng thay thế, hậu điều kiện.]

---

## Chương 4. Thiết kế

### 4.1 Kiến trúc hệ thống
Kiến trúc ba lớp: frontend React (Vercel) gọi REST API Flask (Render) qua HTTPS, backend truy cập TiDB Cloud qua kết nối TLS có pool. Sơ đồ module: `docs/architecture/diagrams/so_do_ban_hien_tai_module.png`.

Mỗi request đi qua: CORS theo danh sách origin, rate limit, xác thực JWT, kiểm tra vai trò trong `access.py`, rồi tới handler nghiệp vụ. Handler dùng `run_transaction` hoặc `admin_transaction`.

### 4.2 Thiết kế cơ sở dữ liệu
Schema v2 gồm nhóm bảng: danh mục (sản phẩm, nhà cung cấp, khách), tồn kho (vị trí, lô, serial, biến động), bán hàng (đơn, giao hàng, trả hàng), mua hàng (PR, PO, RFQ), phê duyệt, sản xuất (CTP, lệnh sản xuất), tài chính (thanh toán, giao dịch VNPay), và hệ thống (người dùng, audit, token thu hồi, `schema_version`).

Năm mươi sáu migration được đánh số từ 001 đến 056, chạy có khóa `GET_LOCK`, ghi vào `schema_version`, và chạy lại không gây thay đổi. [TODO: vẽ ERD hoặc dùng mermaid `erDiagram`.]

### 4.3 Lý do kiến trúc đáp ứng yêu cầu phi chức năng
- **NFR-01:** chặn mặc định ở `access.py` nên endpoint mới không có khai báo vai trò thì bị từ chối.
- **NFR-02, NFR-03:** bcrypt và Flask-Limiter nằm ở tầng chung, không phụ thuộc từng endpoint.
- **NFR-06:** ràng buộc CHECK ở DB kết hợp kiểm tra ở app, nên lỗi dữ liệu bị chặn ở cả hai tầng. Cần bật `tidb_enable_check_constraint`, vì TiDB mặc định bỏ qua CHECK.
- **NFR-07:** dịch vụ miễn phí, nên giới hạn tài nguyên được ghi rõ và có tác vụ giữ máy không ngủ.

---

## Chương 5. Triển khai và kiểm thử

### 5.1 Giao diện
[TODO: chụp ít nhất 10 màn hình: đăng nhập, bảng điều khiển, đơn bán, kho, PR/PO với luồng duyệt, RFQ, CTP, đánh giá NCC, trang khách thanh toán, cổng tổ chức. Chèn vào mục này kèm chú thích.]

### 5.2 Kiểm thử chức năng
| Bộ test | Số test | Kết quả | Nguồn |
|---|---|---|---|
| Backend offline (FakeDB) | 121 | 121/121 đạt | `backend/tests` |
| Backend trên DB thật (TiDB 8.5.1) | 162 | 162/162 đạt | `db_v2/tests/test_api_v2.py` |
| Backend trên MariaDB 10.11 và MySQL 8.0 | 162 | 162/162 đạt | Cùng bộ test |
| Frontend (Jest) | 97 | 97/97 đạt | `frontend/src` |

[TODO: bảng test case chi tiết cho từng use case UC01–UC10: đầu vào, kết quả mong đợi, kết quả thực tế.]

### 5.3 Kiểm thử phi chức năng
- **Bảo mật:** kiểm tra không có lỗi SQL injection (truy vấn tham số hóa), không dùng `dangerouslySetInnerHTML`, `pip-audit` không có lỗ hổng đã biết trong backend.
- **Giới hạn tốc độ:** 5 lần đăng nhập sai đầu tiên trả 401, lần thứ 6 trả 429. [TODO: kiểm chứng giới hạn theo từng IP với hai máy khác nhau.]
- **Header bảo mật:** [TODO: ảnh chụp header sau khi PR #5 được merge.]
- **Hiệu năng:** [TODO: đo thời gian phản hồi các endpoint chính, ghi số liệu.]
- **Phụ thuộc:** `npm audit` còn cảnh báo mức cao trong toolchain CRA, chưa xử lý.

### 5.4 Thanh toán VNPay sandbox
Tích hợp đã có nhưng đang tắt mặc định. Cần thông tin merchant sandbox để bật và kiểm thử đầy đủ. [TODO: nếu có, ghi kết quả giao dịch thử.]

---

## Chương 6. Kết luận

### 6.1 Kết quả
Nhóm đã triển khai hệ thống chạy trên production với các nghiệp vụ mua, bán, kho, phê duyệt, RFQ, CTP và đánh giá nhà cung cấp, cùng bộ test tự động.

### 6.2 Hạn chế
Theo `docs/architecture/KNOWN_LIMITATIONS.md` và `PHASE_4_KNOWN_LIMITATIONS.md`:
- Giới hạn đăng nhập lưu trong bộ nhớ từng tiến trình, chưa dùng kho dùng chung.
- Tác vụ dọn token thu hồi chưa được lên lịch trên hosting.
- Mật khẩu tài khoản mẫu trên production chưa được đổi.
- Dự báo nhu cầu bằng mô hình học máy (Phase 4.1) và kế toán điện tử (Phase 4.7) chưa thực hiện.
- Cảnh báo phụ thuộc trong frontend chưa xử lý.

### 6.3 Hướng phát triển
Dự báo bằng mô hình chuỗi thời gian (Chronos-Bolt) chạy định kỳ; chuyển giới hạn đăng nhập sang kho dùng chung; hoàn thiện kế toán và hóa đơn điện tử.

---

## Tài liệu tham khảo
[TODO: liệt kê nguồn theo chuẩn của trường. Tối thiểu: tài liệu Flask, JWT, TiDB, VNPay, OWASP Top 10, OWASP LLM Top 10.]

---

## Phụ lục: việc còn lại trước khi nộp
1. Điền tên đề tài, mã nhóm, thành viên.
2. Hoàn thành khảo sát hệ thống tương tự, có nguồn.
3. Vẽ sơ đồ use case, ERD.
4. Chụp ảnh GUI và kiểm tra lại toàn bộ đường dẫn.
5. Viết bảng test case chi tiết cho UC01–UC10 và các mục phi chức năng.
6. Viết phần lý thuyết và tài liệu tham khảo bằng lời của nhóm.
7. Đối chiếu số trang với yêu cầu tối thiểu của từng chương (3, 3, 10, 4, 20, 1 trang).
8. Chuyển sang file `.docx` theo mẫu VNU-IS rồi xuất PDF.
