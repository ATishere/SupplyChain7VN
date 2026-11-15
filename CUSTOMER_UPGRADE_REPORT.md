# CUSTOMER UPGRADE REPORT — ChainSync (SupplyChain7VN)

Ngày: 2026-11-10 · Scope: nâng cấp Customer Portal (5 bước) trong `backend/app.py`, `backend/schema.sql`, `frontend/src/App.js` + migrate DB `chainsync`
· Kế thừa: `VIET_HOA_FINAL_REPORT.md`, `UI_REDESIGN_REPORT.md`, `SECURITY_BUSINESS_LOGIC_REPORT.md`

---

## Verify cuối

| Kiểm tra | Kết quả |
|---|---|
| `python -m py_compile backend/app.py` | PASS — `PY_COMPILE OK` |
| `npm run build` (frontend) | PASS — `Compiled successfully.`, `main.96e13c7d.js` 182.67 kB (gzip) |
| Smoke test API (19 checks) | **19/19 PASS** |
| Migration CHECK constraint `Cancelled` trên DB local | PASS |
| Dữ liệu test sau smoke | đã cleanup (không còn rác) |

---

## BƯỚC 1 — Fix lỗi tạo đơn hàng (DB constraint)

**Vấn đề:** INSERT đơn thiếu `Quantity`/`VatRate`/`VatAmount` → vi phạm `CHECK` trong MariaDB (`Quantity > 0`, `Bill >= 0`, `VatRate 0-100`), trả lỗi 500 khó chẩn đoán.

**Sửa trong `POST /api/orders`** (`backend/app.py:742`):

| Trường | Xử lý mới |
|---|---|
| `Quantity` | validate `>= 1` (parse int, lỗi → 400) |
| `Status` | customer bị **ép** `'Pending'`; admin được truyền `Pending/Accepted/Rejected/Cancelled` (`app.py:771`) |
| `InvoiceNumber` | customer → `None` (ép server-side) |
| `VatRate` | customer → `10` (ép server-side) |
| `VatAmount` | luôn tính server-side `round(Bill * VatRate / 100, 2)` — client không quyết định |
| `Bill` | dùng giá trị gửi lên (đã tính `Đơn giá × SL` ở frontend), giữ nguyên hành vi cũ |

Thêm `try/except` quanh INSERT: rollback + `app.logger.error(...)` + `print(...)` chi tiết (OrderID, CustomerID, lỗi MySQL, flush=True) → trả 500 kèm thông báo; `finally` đóng cursor/connection.

---

## BƯỚC 2 — Chọn số lượng trên Product Card

`frontend/src/App.js` (CustomerPortal):

- `loadProducts` gọi song song `/products` + `/inventory`, cộng dồn `QuantityAvailable` theo `ProductID` thành map `stock` (`App.js:767`).
- Mỗi card hiển thị tồn kho: `Còn X {đơn vị}` hoặc **`Hết hàng`** (đỏ).
- Input số lượng: mặc định **1**, `min=1`, `max=tồn kho`, disable khi hết hàng hoặc đang gửi (`App.js:1007`).
- Dòng **"Tổng tiền tạm tính"** = `UnitPrice × Quantity` định dạng `fmtVnd` (`App.js:1021`).
- Nút gửi: disable + đổi nhãn **"Hết hàng"** khi tồn = 0 (`App.js:1025`).
- `requestProduct` (`App.js:806`): chặn hết hàng / vượt tồn kho bằng toast, gửi `Quantity` + `Bill = UnitPrice × qty`.

---

## BƯỚC 3 — Badge loại khách hàng

Dưới lời chào (`App.js:954`):

- `Business` → **🏢 Tài khoản Doanh nghiệp · MST: {TaxCode || "—"}**
- `Individual` → **👤 Tài khoản Cá nhân**

---

## BƯỚC 4 — Tab "Hồ sơ cá nhân"

- Thêm tab thứ 3 `👤 Hồ sơ cá nhân` (`App.js:966`), render GlassCard tại `App.js:1105`.
- Trường hiển thị: Mã KH, Tên KH, SĐT, Địa chỉ, Loại KH (Doanh nghiệp/Cá nhân), MST.
- SĐT và Địa chỉ **cho phép sửa**; nút "Lưu thay đổi" / "Hoàn tác".
- `saveProfile` (`App.js:845`): `PUT /api/customers/<id>` với `{ContactNumber, Address}` → cập nhật state + `localStorage[CUSTOMER_KEY]`.

**Backend `PUT /api/customers/<cid>`** (`app.py:639`):

- Customer chỉ sửa được `ContactNumber` + `Address` **của chính mình** (whitelist field, 403 nếu khác ID).
- Field ngoài whitelist → **400** (chặn mass assignment).
- Admin giữ nguyên full update (validate `CustomerType in ('Business','Individual')`, MST/tên).
- Thêm `try/except` + rollback + log lỗi.

---

## BƯỚC 5 — Nút "Hủy đơn"

**Frontend:** cột **"Thao tác"** trong bảng đơn (`App.js:1066`); đơn `Pending` có nút `Hủy đơn` (`btn-danger`) → `window.confirm` → `PATCH /api/orders/<id>/status {Status:"Cancelled"}` (`App.js:865`); đơn khác hiển thị `—`. Badge `Cancelled` = "Đã hủy" + ghi chú "Đơn hàng đã được hủy".

**Backend `PATCH /api/orders/<oid>/status`** (`app.py:924`):

| Luật | Hành vi |
|---|---|
| Status hợp lệ | `Pending / Accepted / Rejected / Cancelled` (`app.py:940`) |
| Customer | chỉ được set `Cancelled`, chỉ trên đơn của mình (403 nếu không) (`app.py:944`) |
| Chỉ hủy đơn `Pending` | đơn khác → **409** (`app.py:971`) |
| Idempotent | set lại đúng status cũ → 200, không đổi gì |
| Concurrency | giữ row-lock `SELECT ... FOR UPDATE` |

**Schema:** `CHECK (Status IN ('Pending','Accepted','Rejected','Cancelled'))` (`schema.sql:96`).
**DB local đã migrate:** drop `CONSTRAINT_2`, thêm `orders_status_chk` (MariaDB dùng `DROP CONSTRAINT`, không dùng `DROP CHECK`).

> Lưu ý deploy: DB production (Render) cần chạy migration/`schema.sql` mới để chấp nhận `Cancelled`, nếu không PATCH hủy đơn sẽ lỗi CHECK.

---

## Smoke test (19 checks — PASS)

| # | Kịch bản | Kỳ vọng | Kết quả |
|---|---|---|---|
| 1–5 | Customer tạo đơn | Status forced `Pending`, `InvoiceNumber=null`, `VatRate=10`, `VatAmount` server-side, `CustomerID` lấy từ JWT (không tin body), `Quantity` đúng | PASS |
| 6 | Customer tự set `Status=Accepted` khi tạo | bị ép `Pending` | PASS |
| 7 | Customer gọi PATCH `Accepted` | 403 | PASS |
| 8 | Khách A hủy đơn khách B | 403 | PASS |
| 9 | Chủ đơn hủy đơn `Pending` | 200, persisted | PASS |
| 10 | Hủy lại (idempotent) | 200 | PASS |
| 11 | Hủy đơn không `Pending` | 409 | PASS |
| 12 | PUT profile của chính mình | 200 | PASS |
| 13 | PUT kèm field lạ (mass assignment) | 400 | PASS |
| 14 | PUT profile khách khác | 403 | PASS |
| 15 | Admin hủy đơn | 200 | PASS |
| 16–19 | Kiểm tra DB sau thao tác + cleanup | dữ liệu đúng, đã dọn | PASS |

Backend chạy local với DB MariaDB 10.4.32 (`127.0.0.1:3307`, db `chainsync`); frontend build CRA pass. Không thay đổi endpoint/route hiện hữu, không phá vỡ Admin portal.

---

## File thay đổi

| File | Nội dung |
|---|---|
| `backend/app.py` | `add_order` (742), `update_customer` (639), `update_order_status` (924) |
| `backend/schema.sql` | CHECK `Status` thêm `Cancelled` (dòng 96) |
| `frontend/src/App.js` | CustomerPortal: stock/qty, badge loại KH, tab + form hồ sơ, nút hủy đơn, `STATUS_VI`/badge `Cancelled`, admin filter `Cancelled` |
