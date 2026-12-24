# Phase 4 — Kiến trúc đề xuất (chưa triển khai)

Giữ modular monolith. Module mới là file riêng cạnh `supply.py`: `demand`, `supplier_stats`, `replenish`, `approvals`,
`payments/`, `integrations/`. Module phân tích chỉ đọc bảng nghiệp vụ; muốn đổi dữ liệu phải đi qua service hiện có.
Gọi ra ngoài qua outbox (ghi cùng giao dịch, lệnh CLI định kỳ gửi), không gọi trong giao dịch tồn kho.

## Tổng thể
```mermaid
flowchart LR
  UI[React] --> API[Flask]
  API --> CORE[Nghiệp vụ lõi: mua, kho, bán, giao]
  CORE --> DB[(MySQL / TiDB)]
  AN[demand, supplier_stats, replenish] -- chỉ đọc --> DB
  API --> AN
  API --> WF[approvals]
  WF --> CORE
  CORE --> OUT[(outbox)]
  OUT --> AD[adapter: thanh toán, kế toán, HĐĐT]
  AD <--> EXT[Nhà cung cấp ngoài]
```

## Luồng dữ liệu
```mermaid
flowchart LR
  SO[Đơn bán] --> D[Chuỗi nhu cầu] --> F[Dự báo] --> R[Đề xuất bổ sung] --> PR[PR] --> PO[PO] --> GRN[Nhận hàng]
  GRN --> ST[Tồn kho, sổ kho] --> R
  GRN --> SI[Chỉ số NCC] --> R
```

## Dự báo
```mermaid
flowchart TD
  A[Chuỗi theo tuần] --> B{Đủ dữ liệu?}
  B -- không --> X[Chỉ hiển thị lịch sử]
  B -- có --> C[Baseline] --> D[Rolling-origin backtest] --> E{Mô hình khác tốt hơn?}
  E -- không --> G[Dùng baseline]
  E -- có --> H[Dùng mô hình, ghi phiên bản]
  G --> S[(Lưu dự báo + sai số)]
  H --> S
```

## Tối ưu tồn
```mermaid
flowchart TD
  P[Vị thế tồn] --> Q{Dưới ROP?}
  Q -- không --> N[Không đề xuất]
  Q -- có --> S[Đề xuất: số lượng, ngày, lý do, đầu vào] --> U{Người có quyền}
  U -- từ chối --> H[(Lịch sử)]
  U -- nhận --> PR[Tạo PR một lần] --> H
```

## CTP (chỉ mô tả, đề xuất không xây)
```mermaid
sequenceDiagram
  participant S as Bán hàng
  participant A as ATP
  participant B as BOM/Năng lực
  S->>A: số lượng, ngày cần
  A-->>S: đủ từ tồn/nguồn về?
  S->>B: phần thiếu
  B-->>S: nguyên liệu, lịch máy, ngày xong hoặc lý do không được
```

## Supplier Intelligence
```mermaid
flowchart LR
  PO[PO, ngày hẹn gốc] --> M[Tính theo kỳ]
  GRN[GRN] --> M
  Q[Báo giá, phản hồi] --> M
  M --> N{Đủ mẫu?}
  N -- không --> X[Chưa đủ dữ liệu]
  N -- có --> V[Chỉ số + công thức + cỡ mẫu]
```

## Trạng thái duyệt
```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Pending: nộp (chụp phiên bản quy trình)
  Pending --> Pending: còn bước sau
  Pending --> Approved: đủ bước
  Pending --> Rejected
  Pending --> ChangesRequested
  ChangesRequested --> Draft
```

## Thanh toán
```mermaid
sequenceDiagram
  participant K as Khách
  participant A as API
  participant G as Cổng
  K->>A: tạo yêu cầu thu
  A-->>K: URL đã ký
  K->>G: thanh toán
  G->>A: IPN (có chữ ký)
  A->>A: kiểm chữ ký, số tiền, trùng; ghi payment
  A-->>G: xác nhận
  G-->>K: quay về trang kết quả (chỉ hiển thị)
  A->>G: truy vấn đối soát giao dịch treo
```

## Kế toán / hóa đơn điện tử
```mermaid
sequenceDiagram
  participant C as Nghiệp vụ
  participant O as Outbox
  participant J as Tác vụ gửi
  participant P as Nhà cung cấp
  C->>O: ghi sự kiện cùng giao dịch
  J->>O: lấy việc chờ
  J->>P: gửi kèm khóa chống trùng
  P-->>J: chấp nhận / từ chối / timeout
  J->>O: trạng thái, lỗi, lịch thử lại
  J->>P: đối soát
```
