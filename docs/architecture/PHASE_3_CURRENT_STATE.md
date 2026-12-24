# Phase 3: hiện trạng (audit 22/12/2026)

Nội bộ, không commit (repo công khai, có liệt kê điểm yếu chưa sửa).

## Cách audit
Đọc code tĩnh tại HEAD `2e992a2`; không chạy test trong bước này, không kết nối hệ thống ngoài. Số dòng là của `backend/app.py` (A) và `backend/db_v2/schema_v2.sql` (S). Nhận định về TiDB/MariaDB là theo hiểu biết về engine, **chưa kiểm chứng**.

## Git
- Nhánh `feat/promise-atp`, HEAD `2e992a2`; `7f8c24b` và `2e992a2` đều có trong lịch sử.
- Hơn `origin/main` 10 commit, không thiếu commit nào của nó; nhánh chưa có upstream, chưa push.
- Chưa commit: `docs/architecture/`, `docs/UI_REDESIGN_PROMPT.md`.
- `main` local chậm 5 commit so với `origin/main`. Remote: `origin` = ATishere/SupplyChain7VN.
- Container `sc7-api-check` (không do phiên này xác nhận tạo) đang ở trạng thái Exited, để nguyên.

## Kiến trúc
| Lớp | Hiện tại |
|---|---|
| Backend | Flask monolith: `app.py` (route + nghiệp vụ), `supply.py` (giữ hàng, ATP, lời hứa), `core_utils.py`, `db.py` (pool); JWT + bcrypt + rate limit |
| Database | Schema v2 (`schema_v2.sql`) + migration 001-011 (`db_v2/migrate.py`); tồn theo kho × sản phẩm, có sổ biến động |
| Frontend | CRA React 19, `App.js` chứa phần lớn màn admin, `pages/`, `components/` |
| Triển khai | Vercel + Render + TiDB (hoặc Aiven MySQL, cần chốt). Phase 0-2 **chưa** lên production |

## Đăng nhập và phân quyền
- Vai trò: admin, org_manager, org_staff, customer. `account_type` chỉ có `internal`/`customer` (S36).
- `require_jwt` (A338) chỉ xác thực, **không có cổng phân quyền toàn cục**; từng route tự kiểm tra.
- `check_account_session` (A~279-317) kiểm lại trạng thái, vai trò, tổ chức mỗi request. Không có nhánh cho loại tài khoản khác.

### Chỗ đang giả định "không phải admin = phía khách hàng"
Đây là rủi ro lớn nhất khi thêm tài khoản nhà cung cấp.

| Vị trí | Nếu thêm vai trò supplier hôm nay |
|---|---|
| A2403-2412 `GET /api/inventory` | **Lộ** tồn khả dụng từng SKU |
| A2105-2117 `GET /api/products` | **Lộ** danh mục và giá niêm yết |
| A303-314 kiểm phiên | Supplier bị khóa/xóa **vẫn dùng được** |
| A737-766 đăng nhập | Không kiểm trạng thái supplier |
| A430-433 `claims_customer_code` | Rơi về `customer_id` |
| A2834-2856, A4669, A1498-1500 | Không whitelist; hiện trả rỗng chỉ vì mã null không khớp |
| A1026-1068 tạo tài khoản | Bắt non-admin có CustomerID |
| `Accounts.js`, `App.js:1054,1897`, `AppShell.js:29` | Coi vai trò lạ như admin hoặc khách |

## Mua hàng
- **Có thật:** CRUD nhà cung cấp; PR (chặn tự duyệt, mở lại khi PO hủy); PO (`Ordered` → `Partially_Received`/`Received`/`Cancelled`, "đã gửi" là `sent_at`); GRN; ngày dự kiến theo dòng và lịch sử đổi ngày; đóng thiếu; view tỷ lệ đúng hạn.
- **Một phần:** audit log (lỗi ghi bị bỏ qua, chỉ admin xem); `lead_time_days` chưa thấy đường ghi; tạo PO không lọc nhà cung cấp đã xóa/ngừng.
- **Chưa có:** tài khoản supplier, cổng supplier, xác nhận PO, thông báo, RFQ, báo giá, phiên bản, hạn nộp, trao thầu, idempotency key.

## Giao hàng
- **Có:** bảng `sales_shipment(_item)` cho phép nhiều đợt (S390-421); giữ hàng (migration 006).
- **Một phần:** shipment chỉ được tạo lúc đơn `Completed`, mỗi kho một đợt, xuất toàn bộ (A3211-3230, 3357).
- **Chưa có:** trạng thái shipment, soạn/đóng gói/xuất, giao một phần, API và màn hình.

## Lot / Serial / Expiry và Bin
Chưa có gì: không cột, bảng hay mã nào. Tồn chỉ theo kho × sản phẩm (S236-251). Cũng chưa có chuyển kho.

## Ràng buộc schema chặn thiết kế mới
| Ràng buộc | Chặn |
|---|---|
| `role_type_chk` (S36), `user_tenant_chk` (S157) | tài khoản supplier |
| `uq_invoice_order` (S437) | hóa đơn theo từng đợt giao |
| `so_status_chk` (S361) | trạng thái giao một phần |
| PK `sales_shipment_item` (S413), `uq_gri_item` (S624) | một dòng nhiều lô trên một chứng từ |
| `uq_balance_wh_product` (S245), PK `stocktake_item` (S662) | tồn theo bin/lô |
| CHECK loại biến động (S276-288) | chuyển bin/chuyển kho |
| Reservation không có bin/lô, không tiêu thụ một phần | FEFO, giao một phần |

## Đường ghi tồn kho phải đổi hoặc test lại
Điểm ghi duy nhất `stock_change` (A606-640), được gọi từ: thêm/sửa/điều chỉnh tồn (A2416-2544), xuất và hoàn kho đơn (A3229-3244), nhận hàng (A3993), nhận hàng trả (A4925), kiểm kê (A5208). `reserved` chỉ ghi ở `supply.py:46-100`.

## Lỗi và bẫy đã thấy
1. Nếu có giao một phần, hủy đơn hiện chỉ nhả giữ hàng và hủy hóa đơn, **không hoàn phần đã xuất** (A3340-3343).
2. Hủy đơn cũ hoàn kho nhưng giữ dòng shipment, view vẫn tính là đã giao.
3. `v_so_item_fulfilment` cộng mọi shipment, nên shipment nháp sẽ bị tính đã giao.
4. Đơn nhiều dòng cùng SKU không chọn được dòng khi trả hàng (A4729-4738).
5. Tạo/sửa phiên kiểm kê và tạo/duyệt trả hàng không dùng cùng isolation và khóa sản phẩm như các đường khác.
6. `migrate.py` không có khóa hay checksum; file chạy dở không chạy lại được.
7. Token cấp cùng giây với lúc đặt lại mật khẩu vẫn còn hiệu lực.

## Việc Phase 1-2 chưa kiểm chứng, mang sang Phase 3
Chưa chạy trên TiDB; chưa bấm thử: duyệt/hoàn tất đơn, màn Tài khoản, đóng thiếu PO, phía khách doanh nghiệp, khổ điện thoại.
