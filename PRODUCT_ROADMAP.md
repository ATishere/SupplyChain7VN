# PRODUCT_ROADMAP — SupplyChain7VN / ChainSync

Xem trạng thái từng hạng mục ở [PRODUCT_GAP_ANALYSIS.md](PRODUCT_GAP_ANALYSIS.md).

**Nguyên tắc:** không bổ sung một chức năng chỉ vì ERP lớn có. Chỉ làm khi nó giải quyết một vấn đề
thật trong luồng B2B mà sản phẩm đang phục vụ. Giữ tên gọi *B2B Supply Chain Operations Platform*
(không gọi là ERP đầy đủ, không biến thành phần mềm kế toán).

**Mức ưu tiên**
- **P0** — có thể gây truy cập trái phép, sửa dữ liệu sai, mất dữ liệu, sai tồn kho hoặc sai tiền.
- **P1** — cần có trước khi vận hành thật.
- **P2** — nâng cấp theo mức rủi ro/nhu cầu.

**Mỗi phase kết thúc bằng bằng chứng:** test tự động + kiểm tra code, không chỉ bằng mô tả.

---

## Phase 0 — Stabilize Core · *phần lớn đã làm trong đợt này*

| Việc | Trạng thái |
|---|---|
| Tiền bằng Decimal ở tạo/sửa đơn, CPR→đơn, hoàn tiền | ✅ làm (còn dashboard/PO) |
| Hoàn tiền gồm VAT | ✅ |
| Hủy đơn đã duyệt có hoàn kho | ✅ |
| Trả hàng chỉ khi đơn Completed; bỏ kho mặc định `W001` | ✅ |
| Nhận PO cũ theo `LineNo`, whitelist trạng thái | ✅ |
| Xóa bản ghi bị tham chiếu → 409 thay vì 500 | ✅ |
| `ProxyFix` + cấu hình rate limit; health endpoint; sửa keep-alive | ✅ (**cần đặt `TRUST_PROXY_HOPS=1` trên Render**) |
| Test tự động (DB giả) + CI | ✅ 36 test |
| **Còn lại:** Decimal cho dashboard/PO/PR; thống nhất quy tắc làm tròn (theo dòng vs theo hóa đơn); cấu hình thuế thay VAT 10% cố định; soft-delete danh mục; **test MySQL thật** (khóa dòng, đồng thời, CHECK) | ⬜ P0 |
| **Còn lại:** quyết định đơn nhiều dòng (`order_items`) — *chỉ khi có nhu cầu nghiệp vụ* | ❓ |

## Phase 1 — Security & Governance · *một phần đã làm*

| Việc | Trạng thái |
|---|---|
| Kiểm tra tài khoản/tổ chức/vai trò mỗi request; thu hồi khi đổi mật khẩu | ✅ |
| `audit_log` + `GET /api/audit-logs` cho luồng nhạy cảm | ✅ |
| Đổi mật khẩu + chính sách mật khẩu | ✅ |
| `org_manager` chỉ quản `org_staff` | ✅ |
| Tổ chức không tạo thẳng đơn (đúng thiết kế) | ✅ |
| Bước *duyệt nội bộ CPR* của `org_manager` (đúng ma trận quyền) | ✅ |
| **P0 còn lại:** audit cho phần ghi còn lại (danh mục, PR, tạo PO) | ⬜ |
| **P1:** tách role nội bộ `sales / warehouse / procurement / approver` + bảng `role_permissions` + một decorator quyền duy nhất thay ~60 lần gọi `admin_required()` | ⬜ |
| **P1:** SoD — người tạo PR ≠ người duyệt; người tạo PO ≠ người ghi GRN; người đếm kiểm kê ≠ người duyệt chênh lệch; người duyệt hoàn tiền ≠ người nhận hàng trả | ⬜ |
| **P1:** MFA TOTP cho admin và người duyệt; refresh token + quản lý phiên | ⬜ |
| **P1 (nếu mở đăng ký công khai):** dịch vụ email → xác minh email, quên mật khẩu (token dùng một lần, lưu hash), luồng đăng ký tổ chức do admin duyệt, lời mời single-use gắn email+org+vai trò | ⬜ |
| **P2:** Passkeys, OAuth Google/Microsoft | ⬜ |
| **Cần quyết định:** Bearer token (localStorage) hay cookie HttpOnly — phụ thuộc domain triển khai và thiết kế CSRF | ❓ |

## Phase 2 — Operational Intelligence

Điều kiện: `audit_log` đủ phủ (Phase 1). Dữ liệu trước khi có audit_log sẽ không có lịch sử.

1. **Transaction Passport** — màn hình tra cứu một mã giao dịch: CPR → SO → xuất kho → trả hàng, kèm ai/khi nào/trạng thái từ-sang (từ `audit_log` + `SourceCPRID` + sổ cái). Hai bên chỉ thấy phần dữ liệu thuộc tổ chức mình.
2. **Exception Inbox** — danh sách ngoại lệ có người chịu trách nhiệm và hạn: PO quá `ExpectedDate`, CPR `Submitted` quá N ngày, trả hàng `Approved` chưa nhận, tồn dưới ngưỡng. **Cần định nghĩa ngưỡng SLA, mức nghiêm trọng, trạng thái đã xử lý** (chưa có trong schema).
3. Lịch sử trạng thái và dashboard theo dõi ngoại lệ.

## Phase 3 — Commercial Finance

1. `invoices` + `invoice_lines` (mỗi dòng trỏ `OrderID`); gọi là **chứng từ thương mại**, không thay thế hóa đơn điện tử theo luật thuế.
2. Công nợ phải thu (AR), hạn thanh toán, thanh toán từng phần.
3. Chuyển khoản thủ công: lưu số tiền, nội dung, chứng từ, người xác nhận, trạng thái đối soát.
4. Tích hợp nhà cung cấp hóa đơn điện tử *nếu triển khai thật* (**❓ xác minh văn bản hiện hành: NĐ 70/2025, TT 32/2025**).

## Phase 4 — Payment Integration

Bảng: `payment_intents`, `payment_transactions`, `payment_events`, `refunds`, `payment_reconciliations`.
Quy tắc bắt buộc: không tin `returnUrl`; xác minh chữ ký, mã đơn, số tiền, loại tiền, mã giao dịch;
webhook lặp không tạo giao dịch trùng; webhook cũ không ghi đè giao dịch đã hoàn/đối soát;
hỗ trợ thiếu/thừa/hết hạn/thất bại/hoàn tiền/thanh toán một phần; **không lưu số thẻ/CVV**.
Trạng thái thanh toán **tách khỏi** trạng thái đơn và kho. Thứ tự: payOS → (khi có nhu cầu) VNPAY/MoMo → AP.
**❓ Trước khi code:** đọc tài liệu chính thức về chữ ký webhook của từng cổng (chưa đọc trang gốc); làm rõ ai là merchant.

## Phase 5 — Mở rộng có điều kiện

Supplier Portal (thay đổi phạm vi lớn nhất), Lot/Serial, Quality, Logistics, Supplier Performance.
Chỉ làm khi có bài toán thật chứng minh cần.

---

## Tiêu chí nghiệm thu (rút gọn)

**Đã có test tự động (DB giả):** token người bị khóa bị từ chối; đổi vai trò/tổ chức buộc đăng nhập lại;
token trước lúc đổi mật khẩu bị từ chối; tổ chức không tạo đơn trực tiếp; khách không tự hủy đơn đã duyệt;
admin hủy đơn đã duyệt hoàn đúng kho; trả hàng chỉ cho đơn Completed; hoàn tiền gồm VAT; manager không chiếm
quyền manager khác; đổi mật khẩu thu hồi token; login sai/bị chặn được ghi audit.

**Chưa có — cần làm:** tenant isolation cho *mọi* endpoint (test tự động theo từng route); xuất kho và
nhận hàng đồng thời không tạo tồn âm (cần MySQL thật); webhook giả mạo/lặp (Phase 4); backup & khôi phục;
cảnh báo khi backend/DB ngừng; rollback migration cho `audit_log`/`PasswordChangedAt`.

## Việc cần chủ dự án quyết định

1. Trả hàng chỉ cho đơn Completed — chấp nhận? (đã áp dụng)
2. Có tách role nội bộ ngay (ảnh hưởng điều hướng frontend) hay giữ một `admin` trong đồ án này?
3. Bearer token hay cookie HttpOnly?
4. Có mở đăng ký công khai không (kéo theo email)?
5. Hóa đơn: chỉ chứng từ nội bộ hay tích hợp hóa đơn điện tử?
