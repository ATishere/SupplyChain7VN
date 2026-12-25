# Phase 3.5 — Lô, hạn dùng, serial

## Quyết định
| Việc | Cách làm |
|---|---|
| Bật theo dõi | `product.tracking_mode` = none / lot / serial; `has_expiry`. Chỉ đổi khi tổng tồn = 0 (D11) |
| Lô | `lot(product, code, expiry_date)`, mã duy nhất theo sản phẩm; chi tiết tồn ghi `lot_id` (bảng của 3.4) |
| Serial | là lô 1 đơn vị, mã = số serial; không bảng riêng. Mỗi serial chỉ nhập mới một lần |
| Nhận hàng | dòng hàng theo dõi phải kèm `Lots: [{Code, ExpiryDate, Quantity}]`; không nhận lô đã hết hạn; nhận "tất cả" không khai lô bị từ chối |
| Xuất bán | FEFO lúc xuất kho (hạn sớm trước, rồi lô cũ trước); **không bao giờ** xuất lô quá hạn (D10) |
| Hết hạn | `expiry_date < hôm nay`. Phần hết hạn không tính vào tồn khả dụng, giữ hàng, ATP |
| Hủy hàng | `write-off` theo đúng lô (ghi sổ `ManualAdjustment`, bắt buộc lý do) |
| Sửa tồn tay / kiểm kê | hàng `lot`: chỉ được giảm (FEFO, gồm lô hết hạn). Tăng, hoặc mọi chênh lệch của hàng `serial`: từ chối |
| Trả hàng / hoàn kho | trả về đúng lô đã xuất của đơn. Còn nhiều khả năng mà không trả hết -> phải khai `Lots` |
| Chuyển vị trí | hàng theo dõi phải chọn lô |
| Quyền | admin |

## Bất biến
- Tổng `stock_detail` = `stock_balance` (giữ nguyên từ 3.4).
- Hàng theo dõi không có chi tiết `lot_id = 0`; hàng serial mỗi lô có tổng tồn <= 1.
- Phân bổ lô xảy ra trong cùng giao dịch với sổ kho, sau khi khóa dòng số dư.

## Giới hạn (ghi rõ)
- ATP loại hàng đã hết hạn *tính tới hôm nay*; chưa loại hàng sẽ hết hạn trước ngày giao dự kiến trong tương lai.
- Lô sắp soạn chưa được "giữ riêng": lô cụ thể chốt khi xuất kho.
- Giữ hàng không theo lô: nếu lô hết hạn sau khi đơn đã duyệt, xuất kho bị chặn cho tới khi có hàng còn hạn.
- Chưa quét mã, chưa nhập serial hàng loạt từ file.

## DB (038-040)
`product` thêm 2 cột; bảng `lot`; `bin_transfer.lot_id`. Không đổi dữ liệu cũ (mặc định `none`).

## Đổi kèm
- Bộ lọc thân request cho phép `Lots` là danh sách object phẳng (trong `Items` và ở gốc), ngoài ra giữ nguyên.
- Endpoint trả hàng nay trả lỗi nghiệp vụ dạng 4xx (trước đây `ApiError` sẽ thành 500).

## Kết quả (2026-12-23)
- Offline 100; API 107 (MariaDB 10.11 và MySQL 8.0, view đối soát = 0); schema 39 (MySQL 8.0); frontend 75, build đạt.
- Bấm thử (khung 398px): nhận 2 lô, trạng thái sắp hết hạn/còn hạn, hủy 1, truy vết. Xuất FEFO, serial, trả hàng:
  chỉ kiểm bằng test API.
- TiDB chưa thử.
