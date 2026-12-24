# Phase 4.6 — Thanh toán VNPay (bản thử): thiết kế

Tài liệu gốc: https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html và trang querydr/refund (đọc 12/2026).

## Phạm vi
- Một cổng: VNPay, **chỉ sandbox** (địa chỉ cổng ghi cứng trong mã; không có cách trỏ sang production).
- Khách hàng/tổ chức tự trả **toàn bộ số còn nợ** của hóa đơn đơn hàng của mình.
- Tắt mặc định: thiếu `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_RETURN_URL` thì không tạo được thanh toán.
- Chưa làm hoàn tiền qua API.

## Luật
- Chỉ IPN (có chữ ký HMAC-SHA512) hoặc kết quả querydr do admin bấm đối soát mới ghi tiền. Trang quay về
  chỉ hiển thị trạng thái đọc từ cơ sở dữ liệu.
- Kiểm chữ ký, mã merchant, mã giao dịch, số tiền trước khi ghi. Một giao dịch ghi tiền tối đa một lần
  (khóa hóa đơn rồi khóa giao dịch; `payment.client_key = vnpay-<TxnRef>`).
- Thành công khi `vnp_ResponseCode` và `vnp_TransactionStatus` cùng là `00`.
- Tiền đã trừ nhưng không ghi được (hóa đơn đã hủy hoặc đã thu tay đủ) hoặc nghi gian lận: trạng thái
  `Review`, xử lý tay trên cổng VNPay.
- Mỗi hóa đơn một giao dịch đang chờ còn hạn (15 phút); bấm lại trả về đúng giao dịch đó.
- Bút toán VNPay không nhập tay và không hủy tay được.

Order, Invoice (`sales_invoice`), Payment (`payment`), Payment Transaction (`payment_transaction`, sổ sự kiện
`payment_event`), Accounts Receivable (`v_invoice_balance`) là các bảng/view riêng. Refund chưa làm.

```mermaid
sequenceDiagram
    Khách->>API: POST /api/orders/{mã}/pay
    API-->>Khách: URL VNPay (ký)
    Khách->>VNPay: thanh toán
    VNPay->>API: IPN (ký)
    API->>DB: ghi Payment một lần
    VNPay-->>Khách: quay về, xem trạng thái
```

## Bật trên môi trường thử (người dùng tự làm)
1. Đăng ký merchant thử tại https://sandbox.vnpayment.vn/devreg.
2. Trên Render đặt `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_RETURN_URL` (địa chỉ frontend, có `/` cuối).
3. Khai IPN URL `https://<backend>/api/payments/vnpay/ipn` trong trang quản trị VNPay.
4. Chạy migration 055, 056 trước khi lên backend mới.
5. Thử một giao dịch bằng thẻ thử của VNPay; kiểm tra IPN về và bút toán ghi đúng một lần.
