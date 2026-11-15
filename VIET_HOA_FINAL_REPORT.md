# VIET_HOA FINAL REPORT — ChainSync (SupplyChain7VN)

Ngày: 2026-10-12 · Scope: Việt hóa `frontend/src/App.js` + `backend/schema.sql` + database `chainsync` thật
· Kế thừa: `UI_REDESIGN_REPORT.md`, `P2_FIX_REPORT.md`

---

## Verify cuối

| Kiểm tra | Kết quả |
|---|---|
| `python -m py_compile backend/app.py` | PASS (`PY_COMPILE OK`) |
| `npm run build` (frontend) | PASS — `Compiled successfully.`, **0 warning** |
| Parse JSX qua `@babel/parser` | PASS |
| Grep mojibake trong `App.js` (7 mẫu regex) | **0** |
| Grep chuỗi tiếng Anh UI trong `App.js` | **0** |
| Mojibake trong DB `chainsync` (mọi ô text, 7 bảng) | **0** |
| Dữ liệu mẫu tiếng Anh trong `schema.sql` / DB | **0** |
| `Bill = Đơn giá × Số lượng` (6/6 đơn hàng) | **6/6 OK** |
| BOM `App.js` | đã xóa (trước: có) |
| Kèm dòng `CRLF` `App.js` | giữ nguyên 1835 |

---

## BƯỚC 1 — Mojibake tiếng Việt

### 1.1 `frontend/src/App.js` — không còn chuỗi mojibake thật
Quét 7 mẫu: `U+FFFD`, byte C1 (`U+0080–009F`), `Ã/Â + byte continuation`, chuỗi kiểu `Viá»‡t`/`Phan mem`/`C·Hi`, combining mark lạc đề (`U+0300–0303`).

→ **0 kết quả.** Các chuỗi bị báo nhầm ở lần quét trước đều là tiếng Việt chuẩn:
- `MÃ KHÁCH HÀNG`, `MÃ SỐ THUẾ`, `THUẾ` — `Ã` = U+00C3 (tiếng Việt), không phải mojibake.
- `·` (U+00B7) là middle dot hợp lệ.

### 1.2 Database — **phát hiện mojibake thật** (đã sửa ở BƯỚC 5)
Bảng `product` và `orders` trong DB thật bị double-encoding UTF-8 (đọc nhầm cp437):

| Cột | Giá trị cũ (hỏng) | Giá trị mới |
|---|---|---|
| `product.Unit` | `C├íi` | `Cái` / `Chiếc` / `Bao` / `Thùng` / `Bộ` / `Cây` / `Cuộn` |
| `product.Origin` | `Viß╗çt Nam` | `Việt Nam`, `Nhật Bản`, `Hàn Quốc` |
| `orders.PaymentMethod` | `Tiß╗ün mß║Àt` | `Tiền mặt`, `Chuyển khoản`, `Ví điện tử` |

> Lỗi này **không** sửa được bằng cách sửa file — phải ghi đè dữ liệu trong DB.

---

## BƯỚC 2 — Category của form Sản phẩm

Chuẩn hóa **giá trị trong DB** sang tiếng Việt để khớp giao diện; giữ lại key EN làm legacy map cho dữ liệu cũ.

| Vị trí | Trước | Sau |
|---|---|---|
| `const blank.Category` (Products) | `"Machinery"` | `"Máy móc"` |
| Dropdown `DANH MỤC` | `Object.entries(CAT_VI)` (value = key EN) | `{CATS.map(c => <option value={c}>{c}</option>)}` → lưu thẳng giá trị VI |
| `catGrad` (Products + CustomerPortal) | hard-code 4 key EN, **undef khi Category tiếng Việt** | `const catGrad = CAT_GRAD` (module-level, có đủ 4 key VI + 4 key EN cũ) |
| Dashboard `pieData` | group theo `x.Category` → EN/VI trùng lặp thành 2 lát | group theo `catVi(x.Category)` → gộp về 4 lát tiếng Việt |

```js
const CATS = ["Máy móc", "Nguyên liệu", "Bao bì", "Linh kiện"];
const CAT_VI = { Machinery:"Máy móc", "Raw Materials":"Nguyên liệu", Components:"Linh kiện", Packaging:"Bao bì" };  // legacy map — GIỮ
const catVi  = (c) => CAT_VI[c] || c || "—";
const CAT_GRAD = { /* 4 key VI + 4 key EN */ };
```

Giá trị trong DB đã đổi: `Machinery→Máy móc`, `Raw Materials→Nguyên liệu`, `Packaging→Bao bì`, `Components→Linh kiện`.

---

## BƯỚC 3 — Chuỗi tiếng Anh còn sót

| # | Dòng | Trước | Sau |
|---|---|---|---|
| 1 | 197 | `title='Nothing here'` | `title='Không có dữ liệu'` |
| 2 | 197 | `actionLabel='Add one'` | `actionLabel='Thêm mới'` |
| 3 | 315 | `Invoice — {order.OrderID}` | `Hóa đơn — {order.OrderID}` |
| 4 | 341 | `>INVOICE<` | `>HÓA ĐƠN<` |
| 5 | 583 | `…CHUỖI CUNG ỨNG Platform` | `© 2026 SupplyChain7VN · Nền tảng QUẢN LÝ CHUỖI CUNG ỨNG` |
| 6 | 1701 | `💡 Bill auto-filled from unit price × số lượng — adjust below if needed.` | `💡 Tự động tính từ đơn giá × số lượng — chỉnh lại bên dưới nếu cần.` |
| 7 | 504 | `…tất cả trong một dashboard duy nhất.` | `…tất cả trong một bảng điều khiển duy nhất.` |
| 8 | 568 | `Vào Dashboard →` | `Vào bảng tổng quan →` |
| 9 | 915 | `Không tải được dữ liệu dashboard.` | `Không tải được dữ liệu tổng quan.` |

Các mục khác trong checklist **đã được Việt hóa từ trước** (verify lại = 0): `No … yet`, `Live`, `utilized`, `Capacity`, `Stock`, `View Invoice`, `Search by name or ID`, `in catalog`, `registered`, `across all orders`, `left`, mọi `EmptyState`.

---

## BƯỚC 4 — `backend/schema.sql` (dữ liệu mẫu)

| Bảng | Thay đổi |
|---|---|
| `supplier` | Tên công ty Việt, ĐT VN, KCN Việt Nam; thêm **`TaxCode`** + **`Email`** (`*@supplychain7vn.vn`, UNIQUE) |
| `product` | Tên + **`Category` tiếng Việt**; thêm **`Unit`**, **`Origin`**; `P005` đổi NCC `S001→S002` (thép không thuộc Nông nghiệp Xanh) |
| `warehouse` | Tên/địa điểm VN + **`ProvinceCode`** = `HCM/HN/HP/DN` |
| `customer` | Tên/địa chỉ VN, **`TaxCode`**, **`CustomerType`** (`Business` ×3, `Individual` ×2) |
| `orders` | `OrderDate` → **2026**; thêm **`InvoiceNumber`** (`HD-ORD00x`), **`VatRate/VatAmount`**, **`PaymentMethod`** (Tiếng Việt); **`Quantity`** sửa cho khớp `Bill = Đơn giá × SL` |
| `inventory`, `user` | **Không đổi** |

Chi tiết `orders` (giá trị `Status` giữ nguyên 3 nhánh hợp lệ của `CHECK`):

| Order | Ngày | SL | Đơn giá | Bill | Status |
|---|---|---|---|---|---|
| ORD001 | 2026-01-15 | 5 | 12 500 | 62 500 | Accepted |
| ORD002 | 2026-01-20 | 20 | 850 | 17 000 | Accepted |
| ORD003 | 2026-01-22 | 10 | 3 200 | 32 000 | Pending |
| ORD004 | 2026-01-23 | 100 | 45 | 4 500 | Rejected |
| ORD005 | 2026-01-25 | 50 | 320 | 16 000 | Accepted |
| ORD006 | 2026-01-28 | 30 | 180 | 5 400 | Pending |

> SL cũ (5/20/10/**14/80/120**) không khớp `Bill`; nếu sửa đơn trong form thì Bill bị tính lại → số liệu "nhảy". Đã sửa.

---

## BƯỚC 5 — Cập nhật database `chainsync` thật

- Kết nối `127.0.0.1:3307`, user `root`, db `chainsync` bằng `mysql-connector-python` (đã có trong `requirements.txt`) — **không cần `mysql.exe`**.
- Charset `utf8mb4` (đã kiểm tra, không cần ALTER).
- **`UPDATE` 26 dòng**: 5 supplier + 6 product + 4 warehouse + 5 customer + 6 orders.
- **Giữ nguyên**:
  - `inventory` — có thay đổi của người dùng thật (`I003=5399`, `I004=66`).
  - `user` — 6 tài khoản (`admin` + `C001…C005`), không đụng đến hash mật khẩu.
  - Toàn bộ khóa chính / FK / cấu trúc bảng.

**Verify sau update:** 0 ô mojibake, 0 dữ liệu tiếng Anh, `Bill = Đơn giá × SL` đủ 6/6 đơn.

---

## BƯỚC 6 — Dọn dẹp code

1. **Xóa BOM** đầu `frontend/src/App.js` (118 603 → 118 530 bytes; `CRLF` giữ nguyên 1835 dòng) → hết cảnh báo `unicode-bom` của ESLint.
2. **Xóa `const blank` không dùng ở Orders** (`Orders` không có form thêm, không chỗ nào tham chiếu) — hết warning *defined but never used*.

---

## Quyết định GIỮ NGUYÊN (cố ý)

| Nội dung | Lý do |
|---|---|
| `Net 30` (Invoice) | Thuật ngữ thanh toán quốc tế, không dịch |
| `CustomerType = 'Individual'/'Business'` | **Giá trị code** có `CHECK` constraint; UI đã map → `Cá nhân` / `Doanh nghiệp` |
| `Status = 'Pending'/'Accepted'/'Rejected'` | **Giá trị code** có `CHECK` + validate ở `app.py`; UI map qua `STATUS_VI` |
| `CAT_VI` + 4 key EN trong `CAT_GRAD` | Legacy map cho dữ liệu cũ còn sót trong DB người dùng |
| Tên class CSS, tên biến, hook (`useState`, `blank`, `filtered`) | Không phải chuỗi hiển thị |
| Comment trong code | Không hiển thị ra UI |
| Sidebar `Tổng quan`, hero `thông minh` | Tiếng Việt; đã chọn từ khóa thay cho "Dashboard"/"Smart" |

---

## File đã sửa

| File | Thay đổi |
|---|---|
| `frontend/src/App.js` | 13 thao tác sửa: 5 nhóm category + 8 chỗ tiếng Anh (9 chuỗi) + xóa BOM + xóa `blank` thừa |
| `backend/schema.sql` | Toàn bộ block `INSERT` dữ liệu mẫu (108–150) viết lại tiếng Việt |
| DB `chainsync` | 26 dòng `UPDATE` (supplier, product, warehouse, customer, orders) |

Không sửa `backend/app.py` (logic giữ nguyên, `py_compile` PASS).
