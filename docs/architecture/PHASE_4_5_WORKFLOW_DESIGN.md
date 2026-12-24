# Phase 4.5 — Quy trình phê duyệt: thiết kế

## Hiện trạng
Duyệt đang có: PR (một admin khác người tạo), RFQ award (khác người tạo RFQ), CPR, đơn bán, trả hàng.
PO không có bước duyệt: tạo xong là gửi được. Chỉ có một vai trò nội bộ (`admin`).

## Phạm vi
- Áp dụng cho **yêu cầu mua (PR)** và **đơn mua (PO)**. PO sinh từ RFQ award đi qua quy trình PO.
- Đơn bán, trả hàng, kiểm kê, điều chỉnh tồn: chưa đưa vào.
- **Tùy chọn**: chưa công bố quy trình thì mọi thứ chạy như cũ. Chứng từ tạo trước khi công bố cũng theo luật cũ.

## Luật
- Người duyệt là danh sách tài khoản admin được chỉ định theo bước; admin ngoài danh sách không duyệt được.
- 1–5 bước; bước 1 áp dụng cho mọi giá trị, bước sau theo ngưỡng tiền.
- Không tự duyệt; một người không duyệt hai bước của cùng chứng từ, kể cả qua ủy quyền.
- Ủy quyền trực tiếp, có thời hạn (tối đa 90 ngày), không chuyển tiếp; không lách được cấm tự duyệt.
- Công bố lại tạo phiên bản mới; phiên bản và bước cũ không sửa, chứng từ đang chạy giữ phiên bản của nó.
- PR: Duyệt / Từ chối / Trả lại để sửa (PR về Nháp, người tạo sửa số lượng rồi trình lại).
- PO: Duyệt / Từ chối (từ chối thì hủy PO, PR nguồn mở lại). Chưa duyệt xong thì không gửi và không nhận hàng được.
- Quá hạn chỉ cảnh báo, không tự duyệt.

Giá trị PO = tổng dòng gồm VAT + phí vận chuyển. Giá trị PR là **ước tính**: số lượng x giá mua của NCC ưu tiên
(không có thì giá niêm yết).

## Trình tự
```mermaid
sequenceDiagram
    Người tạo->>API: tạo PR/PO
    API->>DB: instance (chụp phiên bản + các bước đạt ngưỡng)
    Người duyệt 1->>API: duyệt (StepNo)
    API->>DB: khóa chứng từ, kiểm quyền, sang bước 2
    Người duyệt 2->>API: duyệt
    API->>DB: instance Approved, PR Approved / PO được gửi
```

## Dữ liệu và API
Migration 053 (`workflow_version`, `workflow_step`, `workflow_step_approver`), 054 (`approval_instance`,
`approval_step`, `approval_action`, `approval_delegation`). Module `backend/approvals.py`.

`GET/POST /api/workflows`, `POST /api/workflows/<PR|PO>/disable`, `GET /api/approvals`, `GET /api/approvals/<id>`,
`POST /api/approvals/<id>/decision`, `POST /api/purchase-requisitions/<mã>/resubmit`,
`GET/POST /api/delegations`, `POST /api/delegations/<id>/revoke`. Tất cả chỉ admin.

## Rủi ro và cách lùi
Muốn dừng: tắt quy trình (chứng từ mới theo luật cũ). Chứng từ đang chờ vẫn cần người duyệt của phiên bản đó;
nếu người đó nghỉ, hủy chứng từ rồi tạo lại. Bảng mới chỉ thêm, backend cũ bỏ qua được (khi đó không còn chặn gửi PO).
