# PRODUCT_GAP_ANALYSIS — SupplyChain7VN / ChainSync

> Định vị: **B2B Supply Chain Operations Platform** nhẹ cho SME. *Không* tuyên bố là ERP đầy đủ
> và *không* tuyên bố hơn SAP / Dynamics 365 / Odoo. Mọi so sánh với ERP lớn chỉ là đối chiếu
> năng lực công bố, chưa phải benchmark.

Cập nhật: 2026-12-21 · Phạm vi kiểm tra: `backend/app.py`, `backend/migration_*.sql`, `backend/tests/`.

## Quy ước trạng thái

| Ký hiệu | Ý nghĩa |
|---|---|
| ✅ **Có + đã test** | Có trong code và có test tự động (`backend/tests`, DB giả) |
| 🟢 **Có, chưa test tự động** | Có trong code, chưa có test (hoặc chỉ có smoke test cần DB thật) |
| 🟡 **Có nhưng lỗi / lệch thiết kế** | Có nhưng sai so với thiết kế đã chốt hoặc có lỗi đã biết |
| ⬜ **Chưa có — đề xuất** | Chưa làm, nằm trong roadmap |
| ❓ **Chưa xác minh** | Cần đọc code hoặc tài liệu gốc trước khi kết luận |
| 🚫 **Ngoài phạm vi** | Chủ động không làm |

Lưu ý: "test tự động" ở đây dùng **DB giả** (`tests/conftest.py`): kiểm tra logic và câu SQL
được phát ra, **không** kiểm tra hành vi thật của MySQL (khóa dòng, ràng buộc CHECK, đồng thời).
Test đồng thời/khóa dòng vẫn cần chạy trên MySQL thật.

## 1. Lõi nghiệp vụ

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| Organization, multi-tenant (`OrganizationID` lấy từ JWT/DB) | 🟢 | Lọc theo org ở đơn, trả hàng, CPR. **❓ chưa rà** dashboard org và các endpoint phụ |
| CPR → SO (mỗi dòng CPR → 1 Order) | 🟢 | Thiết kế có chủ đích: mỗi mặt hàng duyệt/trừ kho riêng. Xem §4 về hóa đơn |
| PR → PO → GRN, nhận hàng từng phần | 🟢 | PO không tự cộng kho, chỉ GRN. Endpoint `/receive` cũ đã sửa theo `LineNo` |
| Sổ cái kho `inventory_transactions` | 🟢 | Mọi biến động kho ghi sổ cái. Thêm loại `OrderCancel` |
| Trừ kho khi duyệt đơn (`Accepted`) | 🟢 | Khóa dòng + `UPDATE ... AND QuantityAvailable >= x` |
| Hủy đơn đã duyệt (hoàn kho) | ✅ | **Mới.** Chỉ admin; hoàn đúng kho đã xuất theo sổ cái; chặn nếu có trả hàng đang xử lý |
| Trả hàng 2 pha (Approved → Received) | ✅ | Chỉ cho đơn `Completed`; không đoán kho `W001` nữa |
| Hoàn tiền | ✅ | **Mới.** Theo `Bill + VAT`, Decimal, HALF_UP |
| Kiểm kê | 🟢 | Đã thêm audit khi hoàn tất |
| Tiền bằng `Decimal` (không float) | 🟡 | Đã áp dụng ở tạo/sửa đơn, chuyển CPR, hoàn tiền. **Còn float** ở dashboard/báo cáo và PO (chưa rà) |
| VAT cố định 10% khi chuyển CPR → đơn | 🟡 | Ghi `TODO` trong code; cần cấu hình thuế theo sản phẩm/khách |
| Sửa đơn (PUT) | 🟡 | `VatAmount` giờ do server tính; PUT vẫn cho admin nhập tay `Bill` |
| Xóa cứng supplier/product/customer/warehouse | 🟡 | Vi phạm khóa ngoại nay trả 409 rõ ràng; nhưng **vẫn xóa cứng**, chưa có soft-delete |
| Đơn nhiều dòng trong một Order (`order_items`) | ⬜ | **Chưa cần** nếu hóa đơn gộp theo `OrderID` (xem §4). Chỉ làm khi có nhu cầu nghiệp vụ thật |
| Lot / Serial / hạn dùng | ⬜ | Roadmap Phase 5 (có điều kiện) |
| Vị trí kho, picking/packing, chuyển kho | ⬜ | Chưa nằm trong phạm vi hiện tại |

## 2. Xác thực, phân quyền, kiểm toán

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| Đăng nhập (admin/org theo username, khách lẻ theo mã KH) | 🟢 | Hai cổng, cùng bảng `user` |
| Chặn tài khoản `Inactive` ngay lập tức | ✅ | **Mới.** Kiểm tra DB mỗi request (trước đây chỉ kiểm lúc login) |
| Chặn tổ chức `Inactive` | ✅ | **Mới.** Login + mỗi request (403) |
| Phát hiện đổi vai trò/tổ chức sau khi cấp token | ✅ | **Mới.** 401 → buộc đăng nhập lại |
| `customer-login` kiểm tra `Status` | ✅ | **Mới** (trước đây bỏ sót) |
| Thời hạn token | 🟡 | Đặt mặc định 60 phút (`JWT_EXPIRES_MINUTES`). **Chưa có refresh token** |
| Đổi mật khẩu tự phục vụ | ✅ | **Mới.** `POST /api/auth/change-password`; thu hồi token cũ qua `PasswordChangedAt` |
| Chính sách mật khẩu | ✅ | Tối thiểu 10 ký tự + blocklist, không ép ký tự đặc biệt. Xem ghi chú NIST bên dưới |
| `org_manager` không sửa/khóa manager khác | ✅ | **Mới.** Chỉ quản `org_staff`; với chính mình chỉ sửa hồ sơ |
| Tổ chức không tạo thẳng đơn bán | ✅ | **Mới.** `POST /orders` → 403 cho `org_*`; phải qua CPR (đúng `B2B_UPGRADE_PLAN` §3.2) |
| Bước **duyệt nội bộ CPR** của `org_manager` | ✅ | **Mới.** `org_staff` tạo → `Draft`; `org_manager` duyệt nội bộ → `Submitted`; admin duyệt → `Approved` → chuyển đơn. Nhân viên chỉ hủy `Draft` của chính mình. Giao diện `OrgRequests` có nút "Duyệt nội bộ" (chưa chạy thử trên trình duyệt) |
| Tách role nội bộ (sales/warehouse/procurement/approver) | ⬜ | Hiện chỉ một role `admin` toàn quyền → chưa thể áp SoD thật |
| Phân tách nhiệm vụ (SoD) | ⬜ | Phụ thuộc tách role ở trên |
| Audit log (`audit_log`) | ✅ | **Mới.** Login/logout/đổi mật khẩu, đơn, CPR, trả hàng, PO/GRN, kho, kiểm kê, thành viên. `GET /api/audit-logs` (admin) |
| Audit cho **mọi** thao tác ghi (supplier/product/customer/warehouse CRUD, PR, tạo PO...) | ⬜ | Mới phủ các luồng nhạy cảm; xem Roadmap Phase 1 |
| MFA (TOTP) | ⬜ | Chưa làm |
| Quên mật khẩu / xác minh email / đăng ký tổ chức | ⬜ | **Chưa có dịch vụ gửi email** → là điều kiện tiên quyết |
| Token trong `localStorage` | 🟡 | Rủi ro XSS. Đổi sang cookie HttpOnly **chưa quyết định** (cần xét domain Vercel/Render, CSRF) |
| Rate limit đúng IP sau proxy | 🟡 | Đã thêm `ProxyFix` qua `TRUST_PROXY_HOPS`. **Phải đặt `=1` trên Render**, mặc định 0 |
| Rate limit nhiều worker | 🟡 | Mặc định `memory://`; cấu hình Redis qua `RATELIMIT_STORAGE_URI` |
| Độ trễ do kiểm tra tài khoản mỗi request | 🟡 | Render↔Aiven thêm ~1 truy vấn/request. Tùy chọn `ACCOUNT_CACHE_SECONDS` (mặc định 0 = chặt nhất); đánh đổi: khóa tài khoản chậm tối đa chừng đó giây. **Chưa đo độ trễ thực tế** |

> **NIST SP 800-63B-4**: nguồn tóm tắt cho biết ≥15 ký tự khi mật khẩu là yếu tố duy nhất, ≥8 khi
> dùng cùng MFA; không ép ký tự đặc biệt, không đổi định kỳ, có blocklist. Mức 10 ký tự ở đây là
> lựa chọn trung gian vì chưa có MFA. **❓ Chưa đối chiếu văn bản NIST gốc.** NIST không phải nghĩa
> vụ pháp lý tại Việt Nam.

## 3. Hạ tầng & vận hành

**Kiến trúc triển khai:** Frontend trên **Vercel**, backend Flask trên **Render**, MySQL trên **Aiven**.

| Điểm cần lưu ý | Hệ quả |
|---|---|
| Frontend và backend khác site | Giữ Bearer token là hợp lý; chuyển cookie HttpOnly sẽ cần `SameSite=None; Secure` + CSRF. `CORS_ORIGINS` trên Render **phải chứa đúng URL Vercel** (và `REACT_APP_API_URL` trên Vercel trỏ về Render). Domain preview của Vercel đổi theo từng deploy nên không tự được phép |
| Render sau proxy | Đặt `TRUST_PROXY_HOPS=1`, nếu không rate limit gom mọi người dùng làm một |
| Render gói miễn phí tự ngủ | Keep-alive qua GitHub Actions chỉ giảm chứ không loại bỏ cold start; yêu cầu đầu sau khi ngủ có thể mất vài chục giây |
| Aiven | Backup, giới hạn số kết nối, thời gian đóng kết nối nhàn rỗi tùy gói: ❓ **chưa kiểm tra**. App tự chạy `CREATE TABLE IF NOT EXISTS audit_log` và `ALTER TABLE user ADD COLUMN` khi khởi động nên tài khoản DB cần quyền DDL; nếu thiếu chỉ ghi cảnh báo và audit/đổi mật khẩu sẽ lỗi |
| Mỗi request mở kết nối SSL mới tới Aiven | Chi phí cao hơn kết nối tái sử dụng; connection pool vẫn là việc cần làm |

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| Keep-alive Render | ✅* | **Đã sửa.** Workflow nằm sai chỗ (`backend/.github/`) nên chưa từng chạy; nay ở `.github/workflows/`, ping `/api/health`. *Chỉ xác nhận được khi push lên GitHub và xem tab Actions |
| `/api/health` | ✅ | Công khai, `?deep=1` kiểm tra DB (503 nếu lỗi) |
| Test tự động backend | 🟡 | 36 test (DB giả) + workflow `backend-tests.yml`. **Chưa có** test MySQL thật, test đồng thời, test frontend |
| Connection pool | ⬜ | Mỗi request mở kết nối mới (SSL tới Aiven) |
| Backup / restore / monitoring / error tracking | ❓ | Chưa thấy trong repo. Cần xác nhận cấu hình ở Aiven/Render |
| Migration có rollback | 🟢 | `migration_b2b_v1(_rollback).sql`. `audit_log`/`PasswordChangedAt` được tạo lúc khởi động (idempotent), **chưa có file migration riêng** |
| Tách `app.py` (3.9k dòng) / `App.js` (4.3k dòng) | ⬜ | Chưa làm; nên sau khi có đủ test |
| Tài liệu báo cáo trùng lặp (20+ file `*_REPORT.md`) | 🟡 | Người dùng đang xóa một phần trong working tree; cần quyết định giữ/gộp |

## 4. Tài chính & thanh toán (chưa có gì ngoài các cột trên `orders`)

Hiện có: `orders.InvoiceNumber`, `VatRate`, `VatAmount`, `PaymentMethod` (chuỗi tự do). **Không có**
hóa đơn, công nợ, thanh toán, đối soát.

| Hạng mục | Trạng thái | Quyết định thiết kế |
|---|---|---|
| Hóa đơn nội bộ (`invoices` + `invoice_lines`) | ⬜ | Header + dòng, **mỗi dòng trỏ một `OrderID`** → không cần `order_items`. Gọi là *chứng từ thương mại*, không phải hóa đơn thuế |
| Công nợ phải thu (AR) | ⬜ | Tách hẳn AP |
| Công nợ phải trả (AP), thanh toán NCC | ⬜ | Sau AR |
| Thanh toán chuyển khoản + đối soát thủ công | ⬜ | Phase 3 |
| Cổng thanh toán (payOS → VNPAY/MoMo) | ⬜ | Phase 4. Quy tắc webhook: không tin `returnUrl`; xác minh chữ ký + số tiền + mã đơn; idempotent |
| Hóa đơn điện tử theo quy định thuế | ❓ | Văn bản hiện hành theo nguồn tư vấn: Nghị định 123/2020 sửa bởi **Nghị định 70/2025** (hiệu lực 01/06/2025); **Thông tư 32/2025/TT-BTC** thay Thông tư 78/2021. **Chưa đọc văn bản gốc.** Cần tích hợp nhà cung cấp HĐĐT nếu triển khai thật |
| Ai giữ tiền (merchant của từng doanh nghiệp vs nền tảng gom tiền) | ❓ | Có thể phát sinh yêu cầu pháp lý về trung gian thanh toán; **chưa tra cứu**, cần hỏi chuyên gia |
| Trạng thái thanh toán tách khỏi trạng thái đơn & kho | ⬜ | `Unpaid → Pending → Partially_Paid → Paid` (+ Failed/Expired/Refund_*) |

## 5. Tính năng khác biệt (giả thuyết sản phẩm, chưa chứng minh)

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| Transaction Passport (hành trình CPR → SO → xuất kho → trả hàng) | ⬜ | **Nền dữ liệu đã có từ nay:** `audit_log` ghi ai/lúc nào/từ-sang trạng thái. Dữ liệu cũ **trước** audit_log không có lịch sử → Passport chỉ đầy đủ cho giao dịch mới |
| Exception Inbox | ⬜ | Dữ liệu sẵn có: `purchase_orders.ExpectedDate` (PO trễ), mốc thời gian CPR/trả hàng. **Thiếu** ngưỡng SLA, người phụ trách, trạng thái đã xử lý |
| Supplier Portal | ⬜ | Thay đổi phạm vi lớn nhất (supplier thành người dùng). Để cuối, có điều kiện |
| Notification (email/in-app) | ⬜ | Cần dịch vụ email trước |
| Báo cáo công nợ quá hạn, hiệu suất supplier | ⬜ | Sau khi có hóa đơn/công nợ |

## 6. Ghi chú về các so sánh ERP

Các nhận định về Dynamics 365 / SAP Business Network / Odoo trong thảo luận (supplier portal,
supplier onboarding, lot/serial, đối soát ngân hàng) **chưa được đọc lại từ tài liệu gốc** trong
phiên làm việc này. Trước khi đưa vào báo cáo cuối kỳ, cần mở trang chính thức của từng sản phẩm
và ghi nguồn cho từng nhận định. Tuyên bố "hay hơn" chỉ hợp lệ sau khi đo cùng một kịch bản trên
SupplyChain7VN và một ERP tham chiếu (thời gian thao tác, số bước, thời gian onboarding).

## 7. Những thay đổi hành vi (breaking) của đợt này

1. Tài khoản `org_manager`/`org_staff` **không còn** `POST /api/orders` (403). Dùng CPR. Giao diện hiện không có nút tạo đơn cho tổ chức nên không bị ảnh hưởng.
2. **Trả hàng chỉ cho đơn `Completed`.** Trước đây cho cả `Accepted`/`Processing`.
3. Hủy đơn đã duyệt: admin được phép và tự **hoàn kho**.
4. Mọi request tra DB để xác minh tài khoản/tổ chức; token cũ của người bị khóa/đổi vai trò/đổi mật khẩu bị từ chối.
5. Thời hạn token mặc định 60 phút.
6. Hoàn tiền = (Bill + VAT) theo tỷ lệ; **số tiền hoàn lớn hơn** so với trước đây cho cùng đơn.
7. `receive_return_order` không còn mặc định kho `W001`; nếu không tìm được kho xuất gốc phải truyền `WarehouseID`.
8. Mật khẩu thành viên mới/đặt lại: tối thiểu **10** ký tự (trước: 8) và bị chặn nếu quá phổ biến.
