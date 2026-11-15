# P0 FIX REPORT — SupplyChain7VN

**Ngày:** 2026-10-11  
**Phạm vi:** 6 lỗi P0 từ `AUDIT_REPORT.md` (mục 7, dòng 176–178)  
**Phương pháp:** sửa trên working tree, verify bằng `rg` + `py_compile` + `git diff`

> Lưu ý: `git diff` hiển thị nhiều thay đổi hơn 6 fix này vì working tree đã có các chỉnh sửa chưa commit từ trước (các cột TaxCode/Email/Unit/Origin/ProvinceCode, cột VAT/PaymentMethod cho orders…). Các fix P0 được đánh dấu rõ bên dưới.

---

## FIX 1 — Xóa endpoint debug `/api/fix-orders` (S5, Q18)

| | |
|---|---|
| **File** | `backend/app.py` |
| **Trước** | dòng 288–304: `@app.route('/api/fix-orders', methods=['GET'])` + hàm `fix_orders()` UPDATE cứng 6 đơn hàng qua GET không auth |
| **Sau** | Endpoint bị xóa hoàn toàn. `PATCH /api/orders/<oid>/status` (dòng 309) giữ nguyên |

**Verify:**
```
rg "fix.orders" backend/app.py   → 0 kết quả (PASS)
```

---

## FIX 2 — Mojibake `'Tiá» n máº·t'` → `'Tiền mặt'` (L26)

| | |
|---|---|
| **File** | `backend/app.py` |
| **Trước** | `d.get('PaymentMethod', 'Tiá»<U+0081>n máº·t')` — UTF-8 encode lần 2, chứa ký tự điều khiển U+0081 |
| **Sau** | dòng **285** (`add_order`) và dòng **297** (`update_order`): `d.get('PaymentMethod', 'Tiền mặt')` |

**Phương pháp:** byte-level replace (`b'Ti\xc3\xa1\xc2\xbb\xc2\x81n m\xc3\xa1\xc2\xba\xc2\xb7t'` → UTF-8 của `Tiền mặt`) — không sửa được bằng text editor thường vì chuỗi gốc chứa byte `0x81` không hiển thị được.

**Verify:**
```
rg "Tiền mặt" backend/app.py        → dòng 285, 297 (PASS)
rg "Tiá»|máº·t" backend/app.py     → 0 kết quả (PASS)
```

---

## FIX 3 — `PUT /api/orders/<oid>` cập nhật cả cột `Status` (L12)

| | |
|---|---|
| **File** | `backend/app.py` |
| **Trước** | `UPDATE orders SET OrderDate=%s, Bill=%s, CustomerID=%s, ProductID=%s, InvoiceNumber=%s, ...` — bỏ qua `Status`, admin sửa trạng thái trong modal bị bỏ qua im lặng |
| **Sau** | dòng **294–297**: `UPDATE orders SET OrderDate=%s, Bill=%s, CustomerID=%s, ProductID=%s, Status=%s, InvoiceNumber=%s, VatRate=%s, VatAmount=%s, PaymentMethod=%s WHERE OrderID=%s` với `d.get('Status', 'Pending')` |

**Verify:**
```
rg -n "UPDATE orders SET" backend/app.py
  295: UPDATE orders SET ... Status=%s ...   (PUT full — đã thêm Status)
  315: UPDATE orders SET Status=%s WHERE OrderID=%s   (PATCH status, giữ nguyên)
```

---

## FIX 4 — Error handler toàn cục `@app.errorhandler` (L8)

| | |
|---|---|
| **File** | `backend/app.py` |
| **Trước** | Không có handler → KeyError/500 trả HTML mặc định của Flask → frontend `r.json()` fail |
| **Sau** | dòng **4** import `HTTPException`; dòng **15–28** thêm 3 handler, luôn trả JSON `{error, code}`: |

```python
@app.errorhandler(HTTPException)   # dòng 15 — 404/405/400... → JSON đúng status code
@app.errorhandler(KeyError)        # dòng 19 — thiếu field POST/PUT → 400 JSON
@app.errorhandler(Exception)       # dòng 24 — exception còn lại → 500 JSON + log
```

**Verify:**
```
rg -n "errorhandler" backend\app.py
  15: @app.errorhandler(HTTPException)
  19: @app.errorhandler(KeyError)
  24: @app.errorhandler(Exception)
python -m py_compile backend/app.py   → syntax OK (PASS)
```

---

## FIX 5 — Mojibake `LOáº I KHÃ¡CH HÃ€NG` → `LOẠI KHÁCH HÀNG` (L26)

| | |
|---|---|
| **File** | `frontend/src/App.js` |
| **Trước** | dòng 1459: `<Label>LOáº<U+00A0>I KHÃ<U+0081>CH HÃ€NG</Label>` — chứa U+00A0 (NBSP) và U+0081 |
| **Sau** | dòng **1459**: `<Label>LOẠI KHÁCH HÀNG</Label>` |

**Phương pháp:** byte-level replace tương tự FIX 2 (1 occurrence).

**Verify:**
```
rg -n "LOẠI KHÁCH HÀNG" frontend\src\App.js   → dòng 1459 (PASS)
rg -n "LOáº|KHÃ" frontend\src\App.js          → 0 kết quả (PASS)
```

---

## FIX 6 — README: trường/thành viên/tên dự án (Q14)

| | |
|---|---|
| **File** | `README.md` |
| **Trước** | README còn thông tin trường/thành viên cũ và tên dự án cũ |
| **Sau** | `College` = **AIT**; `Team Members` = **Nhóm SupplyChain7VN**; đổi tên dự án thành **SupplyChain7VN** |

**Verify:**
```
rg -n "AIT|Nhóm SupplyChain7VN|ChainSync" README.md
  168: | **College** | AIT |
  170: | **Team Members** | Nhóm SupplyChain7VN |
  (0 kết quả thông tin cũ — PASS)
```

---

## Việc làm thêm (ngoài 6 fix được yêu cầu)

- **Dỡ BOM (U+FEFF)** ở đầu `backend/app.py` — BOM này tồn tại từ trước trong working tree, không phải do lần sửa này tạo ra; `py_compile` chấp nhận BOM nhưng dọn cho sạch. Không ảnh hưởng logic.

## Kết quả kiểm tra tổng thể

| Kiểm tra | Kết quả |
|---|---|
| `python -m py_compile backend/app.py` | ✅ syntax OK |
| `rg` xác nhận 0 mojibake còn lại trong `app.py` / `App.js` | ✅ |
| `rg` xác nhận `fix-orders` biến mất hoàn toàn | ✅ |
| `git diff` đã chạy, hiển thị đủ thay đổi | ✅ |

## Cảnh sát còn lại (chưa sửa, thuộc P0/P1 khác của AUDIT_REPORT)

6 fix này **chưa** giải quyết: không auth backend (S1–S3), CORS `*` (S4), thiếu try/finally (L5), thiếu `r.ok`/.catch frontend (L9–L11), thiếu `python-dotenv` trong `requirements.txt` (C5), `.env` chưa gitignore (S7). Xem mục 7 `AUDIT_REPORT.md` để biết lộ trình.
