# Giai đoạn 2: thay đổi API và gợi ý giao diện

Quy ước: ngày dạng `YYYY-MM-DD`; lỗi dạng `{"error": "...", "code": N}`.
Chung cho mọi endpoint: 401 (token thiếu/hết hạn/bị thu hồi), 403 (sai vai trò), 429 (quá giới hạn),
409 "vui lòng thử lại" (deadlock hoặc chờ khóa quá lâu), 503 (CSDL chưa chạy migration).
"admin" = chỉ admin; "khách" = `customer`, `org_manager`, `org_staff`, chỉ với đơn của chính mình.

## 0. Việc giao diện BẮT BUỘC

| Chỗ | Vì sao |
|---|---|
| Màn tồn kho: hiện `QuantityReserved` và `AvailableToSell` | Duyệt đơn nay chỉ **giữ** hàng. `QuantityAvailable` vẫn là tồn thực (on_hand), không giảm khi duyệt nữa |
| `App.js` cột đúng hạn: `OnTimeRate ?? 100` | API nay trả `null` khi chưa có dữ liệu; hiện tại màn hình vẫn vẽ 100%. Phải hiện "Chưa có dữ liệu" |
| Form nhà cung cấp: bỏ ô nhập "Tỷ lệ đúng hạn" | Server bỏ qua giá trị này |
| Nút "Hoàn tất" đơn bán | Hàng chỉ rời kho (phiếu xuất, sổ kho) khi đơn `Completed` |

## 1. Endpoint mới

### GET /api/atp?product_id=&quantity=&requested_date=  (admin)
`quantity` mặc định 1. Trả 200:

```json
{"ProductID":"P007","AsOf":"2026-12-22","Requested":40,"RequestedDate":null,"MeetsRequestedDate":null,
 "AvailableNow":5,"TotalAvailable":55,"EarliestDate":"2027-01-01","Shortage":0,"UnpromisedPendingDemand":0,
 "Sources":[
  {"Type":"Stock","WarehouseID":"W001","LineNo":null,"Quantity":5,"ClaimedByPromises":0,"Available":5,
   "Allocated":5,"Date":"2026-12-22","Included":true,"ReasonCode":null,"Reason":null},
  {"Type":"PurchaseOrder","POID":"PO-2026-000005","LineNo":1,"Quantity":20,"ClaimedByPromises":0,
   "Available":0,"Allocated":0,"Date":"2026-12-17","Included":false,"ReasonCode":"OVERDUE",
   "Reason":"PO đã quá ngày dự kiến mà chưa nhận đủ"}]}
```

- `ReasonCode`: `NOT_SENT`, `NO_DATE`, `OVERDUE`, `CLOSED_SHORT`, `WAREHOUSE_INACTIVE`.
- `Shortage > 0` thì `EarliestDate` luôn là `null`.
- `UnpromisedPendingDemand`: nhu cầu của đơn Pending chưa được hứa, **chưa** bị trừ.
- Lỗi: 400 (số lượng/ngày sai), 404 (sản phẩm).

### GET /api/orders/<oid>/atp  (admin)
Đơn `Pending`. Trả `{OrderID, AsOf, RequestedDate, EarliestDate, Shortage, MeetsRequestedDate,
Lines:[<như trên> + LineID, LineNo, ProductID]}`. Trừ các lời hứa xếp trước đơn này. Lỗi: 404, 409 (không còn Pending).

### POST /api/orders/<oid>/promise  (admin)
Body tùy chọn `{"Reason": "..."}`. Đơn `Pending`. Ghi bản chụp lời hứa cho mọi dòng, trả 201 cùng dạng GET bên dưới.
Thiếu hàng vẫn ghi được, nhưng `PromisedDate = null` (dòng đó giữ chỗ phần nguồn lấy được).
Bấm lại khi không có gì đổi không sinh revision. Lỗi: 404, 409.

### GET /api/orders/<oid>/promise  (admin; khách với đơn của mình)
```json
{"OrderID":"ORD-...","OrderStatus":"Pending","RequestedDate":"2027-01-05","PromisedDate":"2027-01-01",
 "Lines":[{"LineID":3,"LineNo":1,"ProductID":"P007","Quantity":40,"Status":"Confirmed",
   "PromisedDate":"2027-01-01","LastPromisedDate":"2027-01-01","PromisedAt":"...","Late":false}]}
```
Admin có thêm mỗi dòng `CurrentEarliestDate` và `Revisions[{Revision, Quantity, PromisedDate, FromStock,
FromPurchaseOrders, Sources:{stock:[{warehouse,quantity}], po:[{po_item_id,po,quantity,date}]}, Reason,
CreatedBy, CreatedAt}]`. Khách không thấy nguồn, mã PO, lý do.

| `Status` | Nghĩa | Hiển thị gợi ý |
|---|---|---|
| `NotPromised` | chưa hứa | "Chưa xác nhận ngày" |
| `Confirmed` | số liệu hiện tại vẫn đáp ứng | ngày hứa |
| `NotDetermined` | đã xem xét nhưng nguồn không đủ | "Chưa xác định được ngày" |
| `NeedsReconfirmation` | số liệu đã đổi (ví dụ PO quá hạn); `PromisedDate=null` | "Đang xác nhận lại" kèm `LastPromisedDate` |
| `Reserved` / `Fulfilled` | đã giữ hàng / đã giao | ngày hứa |
| `Void` | đơn hủy/từ chối | ẩn |

`PromisedDate` của đơn = dòng muộn nhất; `null` nếu có bất kỳ dòng nào chưa biết.

### POST /api/promises/recompute  (admin)
Body `{"ProductID"?, "Reason"?}`. Dùng khi số liệu đổi mà không có sự kiện (PO vừa quá hạn). Trả
`{"AffectedPromises":[{"OrderID","OldDate","NewDate"}]}`. Gợi ý: nút "Tính lại lời hứa".

### POST /api/orders/<oid>/shortage-pr  (admin)
Body `{"WarehouseID"?}`. Đơn `Pending`. 201 khi tạo PR (`Pending_Approval`), 200 khi không cần tạo:
```json
{"message":"...","PRID":"PR-...","Lines":[{"LineNo":1,"ProductID":"P007","Shortage":30,
  "AlreadyRequested":0,"ExistingPRIDs":[],"NewQuantity":30}]}
```
- `AlreadyRequested`: phần đã có PR còn hiệu lực mà ATP chưa tính (PR chờ duyệt/đã duyệt, hoặc PO chưa gửi,
  chưa có ngày, quá hạn). PO đã được ATP tính, đã nhận hoặc đóng thiếu thì không trừ nữa.
- Nếu đơn đang thiếu, endpoint cũng ghi lời hứa để đơn giữ thứ tự ưu tiên đối với hàng mua về.
- Lỗi: 400 (kho), 404, 409.
- Giao diện: thay nút tạo PR lấy đủ số lượng đơn (K32) bằng nút này.

### PATCH /api/purchase-orders/<poid>/expected-date  (admin)
`{"ExpectedDate":"YYYY-MM-DD"|null, "Reason":"bắt buộc", "LineNo"?}`. Bỏ `LineNo` = mọi dòng còn chờ nhận.
`null` = nhà cung cấp chưa xác nhận (dòng rời ATP). Trả `{message, POID, ExpectedDate, ChangedLines, AffectedPromises}`.
Lỗi: 400 (thiếu lý do, ngày trong quá khứ hoặc trước OrderDate), 404, 409 (PO đã nhận đủ/hủy, không còn dòng chờ).

### GET /api/purchase-orders/<poid>/expected-date-history  (admin)
`[{LineNo, ProductID, OldDate, NewDate, Reason, ChangedBy, ChangedAt}]`. 404.

### POST /api/purchase-orders/<poid>/close-short  (admin)
`{"Reason":"bắt buộc"}`. Chỉ PO `Partially_Received`. PO chuyển `Received` với `ClosedShort=true`; phần còn lại
rời nguồn cung. Trả `{message, POID, Status, ClosedShort, AffectedPromises}`; gọi lại trả 200.
Lỗi: 400, 404, 409. Gợi ý: nút "Đóng thiếu" cạnh nút nhận hàng, nhãn "Đã đóng (thiếu)".

## 2. Endpoint cũ đã thay đổi (vẫn tương thích)

| Endpoint | Ai | Thay đổi |
|---|---|---|
| `POST /api/orders`, `PUT /api/orders/<oid>` | admin; khách lẻ (POST) | nhận `RequestedDate` (không bắt buộc, không trước `OrderDate`, 400). PUT không gửi = giữ nguyên, `null` = xóa. PUT giữ nguyên `LineID` |
| `GET /api/orders`, `GET /api/orders/<oid>` | như cũ | thêm `RequestedDate`; `Items[].LineID`; riêng admin thêm `Reservations[{LineNo, WarehouseID, Quantity, Status, CreatedAt, ClosedAt}]` |
| `PATCH /api/orders/<oid>/status` | như cũ | `Accepted` giữ hàng (nhiều kho), lập hóa đơn, chưa trừ kho; thiếu 409. `Completed` tiêu thụ, lập phiếu xuất. `Cancelled` nhả. Đơn duyệt trước migration giữ hành vi cũ. Admin nhận thêm `AffectedPromises` |
| `DELETE /api/orders/<oid>` | admin | lời hứa của đơn bị xóa theo, đơn khác được tính lại |
| `POST /api/customer-purchase-requests` | khách | nhận `RequestedDate` (không trong quá khứ); `convert` chép sang đơn |
| `GET /api/customer-purchase-requests[/<id>]` | như cũ | thêm `RequestedDate` |
| `GET /api/inventory` | admin | thêm `AvailableToSell`. Khách vẫn nhận tổng khả dụng (đã trừ phần giữ) |
| `POST/PUT /api/inventory*`, kiểm kê `complete` | admin | 409 nếu tồn xuống dưới phần đang giữ (kiểm kê: cả phiên không được áp dụng) |
| `GET /api/suppliers` | admin | `OnTimeRate` = số hoặc `null`; thêm `OnTimeSample` (số PO đã đến hạn đánh giá) |
| `POST /api/purchase-orders` | admin | `Items[].ExpectedDate` theo dòng (ghi đè `ExpectedDate` chung) |
| `GET /api/purchase-orders` | admin | `ExpectedDate` = dòng còn chờ về muộn nhất (`null` nếu có dòng chưa có ngày); `Items[].ExpectedDate`, `Items[].ExcludedFromATP`; `ClosedShort`, `CloseReason` |
| `PATCH /api/purchase-orders/<poid>/status`, `.../receipts`, `.../receive`, trả hàng `receive` | admin | tính lại lời hứa liên quan |
| `GET /api/purchase-requisitions` | admin | `Items[].SourceOrderID` (PR sinh từ thiếu hụt) |

## 3. Cách tính (để giải thích trên giao diện)

- Nguồn = tồn chưa giữ ở kho đang hoạt động + PO đã gửi, có ngày, chưa quá hạn (PO đã nhận một phần coi là đã gửi).
- Lời hứa của đơn Pending khác chiếm nguồn theo thứ tự ai được hứa trước. Tăng số lượng thì phần tăng xếp sau.
- Lời hứa **không** phải giữ hàng: đơn khác vẫn duyệt được hàng đó; khi ấy lời hứa bị tính lại và ghi revision.
- Đúng hạn nhà cung cấp so với ngày hẹn **ban đầu**; PO quá hạn chưa nhận đủ tính là trễ.

## 4. Triển khai

Chạy `python db_v2/migrate.py` **trước** khi triển khai code mới (migration 002-011, chỉ thêm).
Sao lưu trước. Chưa chạy thử trên TiDB.
