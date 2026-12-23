# Nghiên cứu UI/UX ERP & Design Brief — ChainSync (SupplyChain7VN)

> Tài liệu nghiên cứu thực hiện trước khi tái cấu trúc và thiết kế lại giao diện `frontend/` (hiện tại `frontend/src/App.js` dài 4.518 dòng trong một file duy nhất).  
> **Trạng thái:** Chờ duyệt **Design Brief (Mục 5)** trước khi tiến hành tách module và build.

---

## 1. Nghiên cứu các hệ thống ERP / WMS hiện đại

### 1.1. Odoo (Web Client / OWL Framework)
- **Nguồn chính thức:**
  - Odoo View Architectures: https://www.odoo.com/documentation/latest/developer/reference/user_interface/view_architectures.html
  - Odoo JavaScript / OWL Framework: https://www.odoo.com/documentation/latest/developer/reference/frontend/framework_overview.html
  - Odoo Coding Guidelines: https://www.odoo.com/documentation/latest/developer/contributing/development/coding_guidelines.html
- **Mẫu giao diện chính:**
  - **Điều hướng:** Thanh top bar gọn theo module + breadcrumb phân cấp khi đi sâu vào chứng từ (List → Form), không nhồi nhét toàn bộ menu mọi lúc.
  - **Bảng dữ liệu (`<list>`):** Mật độ cao, cột ngắn gọn, tránh nhồi văn bản dài; hỗ trợ chọn dòng để thao tác hàng loạt và sắp xếp trực tiếp trên tiêu đề cột.
  - **Form nhiều dòng (`<form>`):** Chia rõ 3 vùng chuẩn mực:
    1. `<header>` trên cùng chứa **thanh trạng thái (`statusbar`)** và **nút hành động chính theo luồng** (Confirm, Cancel…).
    2. `<sheet>` dạng tờ giấy trắng trung tâm chứa thông tin đầu phiếu (chia cột bằng `<group>`) + `<notebook>`/`<page>` (tab) cho bảng chi tiết dòng hàng (Order Lines) và thông tin phụ.
    3. Chatter/lịch sử thay đổi bên dưới hoặc bên cạnh.
  - **Trạng thái chứng từ & Tồn kho:** Dùng badge/pill màu ngữ nghĩa Bootstrap nhất quán (`badge`, `progressbar`), dùng `invisible` để ẩn trường không liên quan theo trạng thái (progressive disclosure).

### 1.2. ERPNext / Frappe (Espresso Design System & Frappe UI)
- **Nguồn chính thức:**
  - Frappe Espresso Design System / Blog: https://frappe.io/blog/design/introducing-espresso-design-system
  - Frappe UI (Vue 3 + Tailwind primitives): https://frappeui.com/
  - Frappe UX / Form Guidelines: https://github.com/frappe/erpnext/wiki
- **Mẫu giao diện chính:**
  - **Triết lý "Disappearing UI" & "Design is Copy":** Giao diện lùi về nền trung tính (neutral/monochrome) để dữ liệu nổi bật; mọi nhãn, nút bấm phải rõ nghĩa hành động.
  - **Điều hướng:** Sidebar gọn kết hợp DesktopShell, thanh tiêu đề trang chỉ giữ **1 nút hành động chính (Primary CTA)** để tránh phân tán lựa chọn.
  - **Form & Bảng:** Chia section có tiêu đề rõ ràng (mỗi section < 6 trường); trường bắt buộc và định danh đặt ở góc trên-trái; **không đặt nút action rời rạc bên trong thân form** mà gom lên thanh tiêu đề/toolbar; bảng thay thế viền dày bằng khoảng trắng và hover nhẹ.
  - **Tồn kho & Liên kết ngữ cảnh:** Dashboard và danh sách luôn gắn link trực tiếp tới chứng từ liên quan (ví dụ từ Tồn kho/PO nhảy thẳng sang Phiếu nhập hoặc Sổ kho).

### 1.3. SAP Fiori (SAP Design System — Horizon / Quartz)
- **Nguồn chính thức:**
  - SAP Design System Portal: https://www.sap.com/design-system
  - SAP Fiori Floorplans (List Report, Object Page, Dynamic Page): https://experience.sap.com/fiori-design-web/floorplans/
  - SAP UI5 Web Components: https://sap.github.io/ui5-webcomponents/
- **Mẫu giao diện chính:**
  - **Điều hướng theo vai trò (Role-based):** Người dùng chỉ thấy đúng không gian làm việc và các tác vụ thuộc vai trò của mình.
  - **Floorplan chuẩn hóa:**
    - *List Report:* Thanh lọc (Filter Bar) ở trên + Bảng dữ liệu (Table) ở dưới với thanh công cụ (Toolbar) gắn liền bảng.
    - *Object Page:* Tiêu đề tóm tắt (Header với KPI/Trạng thái) + các section cuộn/tab bên dưới.
    - *Flexible Column Layout:* Master-Detail (Danh sách bên trái, chi tiết trượt từ bên phải) giúp xử lý nhanh mà không mất ngữ cảnh danh sách.
  - **Tồn kho:** Nhấn mạnh cảnh báo ngưỡng tồn (Critical/Warning/Positive semantic colors) và số liệu căn phải với đơn vị rõ ràng.

### 1.4. Microsoft Dynamics 365 (Fluent 2 Design System)
- **Nguồn chính thức:**
  - Microsoft Fluent 2 Design System: https://fluent2.microsoft.design/
  - Dynamics 365 Model-Driven Modern UI / Fluent Themes: https://learn.microsoft.com/en-us/power-apps/user/modern-fluent-design
  - Fluent UI React v9: https://react.fluentui.dev/
- **Mẫu giao diện chính:**
  - **Tỷ lệ màu 60-30-10:** 60% màu trung tính (nền, thẻ, đường kẻ) giảm mỏi mắt khi nhập liệu lâu; 30% màu thương hiệu cho CTA chính; 10% màu ngữ nghĩa (Success/Warning/Danger).
  - **Island-style surfaces:** Các khối nội dung tách lớp bằng nền card bo góc nhẹ và viền/đổ bóng tinh tế trên nền xám nhạt.
  - **Accessibility (WCAG 2.1/2.2):** Chuẩn hóa tương phản, điều hướng bàn phím đầy đủ trên grid và timeline chứng từ.

### 1.5. Oracle NetSuite (Redwood Design System)
- **Nguồn chính thức:**
  - Oracle Redwood Design System: https://www.oracle.com/webfolder/technetwork/jet/index.html
  - NetSuite Redwood UX Overview: https://www.netsuite.com/portal/resource/articles/erp/redwood-user-experience.shtml
- **Mẫu giao diện chính:**
  - **Activity Hubs theo vai trò:** Trang tổng quan cá nhân hóa theo từng vai trò (tài chính, kho, mua hàng), ưu tiên việc cần duyệt/xử lý ngay.
  - **Drawer / Slide-over Panels:** Ưu tiên mở panel trượt bên phải hoặc modal rộng cho thao tác tạo/xem nhanh trong SPA để không gián đoạn mạch làm việc.
  - **Khoảng thở (Whitespace):** Thoát khỏi kiểu bảng tính chật chội truyền thống bằng phân cấp chữ rõ và padding hợp lý.

### 1.6. Zoho Inventory (Tham chiếu bổ sung cho luồng Mua/Bán/Kho)
- **Nguồn chính thức:**
  - Zoho Inventory Purchase Order & Workflows: https://www.zoho.com/inventory/help/purchase-orders/
- **Mẫu giao diện chính:**
  - **Form tạo PO/Đơn hàng 3 phần:** (1) Header thông tin đối tác/ngày/kho → (2) Bảng ma trận Line Items (chọn sản phẩm, hiện tồn kho tham chiếu, số lượng, đơn giá, thành tiền, thêm/xóa dòng nhanh) → (3) Footer ghi chú bên trái + bảng tổng tiền căn phải bên phải.
  - **Nút chuyển đổi trạng thái chuỗi cung ứng:** Sau khi lưu PO/CPR, thanh header hiển thị rõ nút chuyển bước tiếp theo (*Chuyển thành Đơn hàng*, *Tạo Phiếu nhập kho / Nhận hàng*).

---

## 2. Nghiên cứu Design Systems & Lựa chọn kiến trúc cho ChainSync

### 2.1. So sánh 4 Design Systems phổ biến

| Tiêu chí | IBM Carbon (v11) | Material Design 3 | Ant Design (v5) | shadcn/ui |
| :--- | :--- | :--- | :--- | :--- |
| **Nguồn chính thức** | [carbondesignsystem.com](https://carbondesignsystem.com/) | [m3.material.io](https://m3.material.io/) | [ant.design](https://ant.design/) | [ui.shadcn.com](https://ui.shadcn.com/) |
| **Thế mạnh cốt lõi** | Hệ thống **Data Table**, Layering token (`$layer-01`, `$layer-02`), mật độ doanh nghiệp (Compact/Short/Standard/Tall), lưới 2x (4px/8px) | Dynamic color roles (`surface`, `on-surface`, `container`), thích hợp mobile & consumer app | Đầy đủ component B2B (`Table`, `Form`, `Descriptions`), 3-tier tokens (Seed/Map/Alias), `compactAlgorithm` | Kiến trúc **CSS Custom Properties** (`--background`, `--foreground`), nhẹ, sở hữu toàn bộ code, a11y chuẩn Radix/WAI-ARIA |
| **Nhược điểm với ChainSync** | Thư viện `@carbon/react` nặng và dùng Sass/prefix riêng | Bo góc lớn, khoảng trống rộng làm giảm mật độ hiển thị bảng ERP | Nặng bundle, dùng CSS-in-JS riêng, dễ xung đột với CRA 5 + inline styles hiện tại | Không tự quy định chuẩn mật độ bảng/layout cho ERP phức tạp |

### 2.2. Quyết định lựa chọn: **IBM Carbon (Data & Layering Architecture) + shadcn/ui (Token & Component Ownership)**

- **Hướng chọn:** Áp dụng **triết lý kiến trúc dữ liệu, mật độ bảng và phân tầng bề mặt của IBM Carbon** làm chuẩn mực thiết kế ERP/WMS, triển khai bằng **hệ thống CSS Custom Properties (Design Tokens) kiểu shadcn/ui** (cặp semantic `bg` / `fg`, hỗ trợ Light/Dark mode gọn nhẹ, không cài thêm thư viện UI nặng vào CRA 5 + React 19).
- **Lý do phù hợp với ChainSync:**
  1. **Tối ưu cho B2B nhiều bảng dữ liệu:** ChainSync có 14 màn hình Admin và 6–7 màn hình Tổ chức, phần lớn là bảng chứng từ (PR, PO, GRN, CPR, Đơn hàng, Trả hàng, Tồn kho, Kiểm kê, Sổ kho). Carbon cung cấp chuẩn mật độ dòng (40px standard / 32px compact), căn lề số liệu, header bảng phân biệt rõ và thanh batch/filter toolbar gắn liền bảng.
  2. **Tương thích tuyệt đối ràng buộc kỹ thuật:** Giữ nguyên Create React App 5 + React 19, không thay đổi hợp đồng API, không phình bundle, tận dụng font `Be Vietnam Pro` đã có.
  3. **Dễ bảo trì & mở rộng:** Tách `App.js` (4.518 dòng) thành các module React thuần + CSS variables giúp đồ án dễ đọc, dễ demo và dễ kiểm thử Jest/axe.

---

## 3. Chốt 5 mẫu giao diện cụ thể cho ChainSync

### 3.1. (a) Bảng dữ liệu (`DataTable`)
- **Thanh công cụ trên bảng (Table Toolbar):** Ô tìm kiếm tức thì bên trái; bộ lọc trạng thái (dạng tabs/pills hoặc select) + nút xuất CSV / thêm mới bên phải.
- **Sắp xếp & Phân trang:** Giữ `useTableView` hiện có (client-side sort hỗ trợ `localeCompare("vi", { numeric: true })`, ô trống luôn nằm cuối, phân trang 10/25/50/100 dòng) và tách thành module `src/utils/tableView.js` + component `DataTable`. Cấu trúc props sẵn sàng mở rộng sang server-side pagination nếu backend hỗ trợ sau này.
- **Căn lề chuẩn ERP:** Văn bản/mã căn trái; **số lượng, đơn giá, thành tiền VND căn phải với `font-variant-numeric: tabular-nums`**; badge trạng thái và cột "Thao tác" căn giữa hoặc phải nhất quán.
- **Hành động theo dòng:** Tối đa 2 nút hành động chính trực tiếp trên dòng (hoặc nhóm vào menu nếu > 2 nút); vùng bấm tối thiểu ≥ 24×24px (chuẩn WCAG 2.2 AA).
- **4 trạng thái bắt buộc:**
  1. *Loading:* Skeleton rows đồng bộ cấu trúc cột.
  2. *Cold-start / Đánh thức máy chủ:* Vì backend Render gói free có thể ngủ (~60s ở request đầu), nếu request kéo dài > 3 giây, hiển thị banner/trạng thái rõ ràng: *"Đang đánh thức máy chủ dữ liệu (có thể mất đến ~60 giây ở lần đầu)..."* kèm nút thử lại nếu timeout.
  3. *Empty:* `EmptyState` có mô tả ngắn + nút CTA tạo mới (hoặc nút "Xóa bộ lọc" nếu đang lọc).
  4. *Error:* Alert inline có thông báo lỗi cụ thể + nút "Thử lại".

### 3.2. (b) Badge trạng thái chứng từ (`StatusBadge`)
Chuẩn hóa toàn bộ **18 trạng thái** trong `STATUS_VI` hiện tại của `App.js`, đảm bảo **độ tương phản ≥ 4.5:1** và **không chỉ phân biệt bằng màu** (luôn kèm nhãn tiếng Việt rõ nghĩa + dot/indicator):

| Nhóm ngữ nghĩa | Trạng thái (`STATUS_VI`) | Màu Light (Bg / Text / Border) |
| :--- | :--- | :--- |
| **Thành công / Hoàn tất** | `Accepted`, `Approved`, `Received`, `Completed`, `Active` | Nền xanh lá nhạt `#DCFCE7` / Chữ `#166534` / Viền `#BBF7D0` |
| **Chờ xử lý / Cảnh báo** | `Pending`, `Pending_Approval`, `Submitted`, `Partially_Received` | Nền vàng hổ phách `#FEF3C7` / Chữ `#92400E` / Viền `#FDE68A` *(Sửa lỗi tương phản cũ ở `Submitted` vốn đang dùng nền `#8a7319` với chữ `#92400E`)* |
| **Đang luân chuyển / Xử lý** | `Ordered`, `In_Progress`, `Converted`, `Sent`, `Processing` | Nền xanh dương nhạt `#DBEAFE` / Chữ `#1E40AF` / Viền `#BFDBFE` |
| **Từ chối / Lỗi** | `Rejected` | Nền đỏ nhạt `#FEE2E2` / Chữ `#991B1B` / Viền `#FECACA` |
| **Nháp / Đóng / Ngừng** | `Draft`, `Cancelled`, `Inactive` | Nền xám `#F3F4F6` / Chữ `#374151` / Viền `#D1D5DB` |

### 3.3. (c) Form tạo chứng từ nhiều dòng (PR, PO, GRN, CPR, Đơn hàng, Kiểm kê)
Áp dụng cấu trúc 3 tầng của Odoo + Zoho Inventory:
1. **Header chứng từ:** Nhóm thông tin chung (Nhà cung cấp / Tổ chức / Kho nhận / Ngày / Ghi chú) thành lưới 2 cột (desktop) → 1 cột (mobile). Tự động điền giá trị mặc định hợp lý.
2. **Ma trận dòng hàng (Line-item Table):** Bảng nhập liệu rõ ràng: `Sản phẩm` (select/tìm kiếm) | `Tồn kho / Đã đặt` (tham chiếu) | `Số lượng` | `Đơn giá (nếu có)` | `Thành tiền` | `Xóa dòng`. Có nút `+ Thêm dòng` cố định ngay dưới bảng.
3. **Footer tổng hợp & Chống gửi trùng:** Hiển thị tổng số dòng, tổng số lượng, tổng tiền (VND, `tabular-nums`); nút Submit có trạng thái loading + `disabled` khi đang gửi để chống double-submit.

### 3.4. (d) Dashboard KPI (Nội bộ & Tổ chức)
- **Nguyên tắc chống nhiễu (theo Carbon & Espresso):** Không dùng biểu đồ trang trí.
- **Bố cục 3 tầng:**
  1. **Hàng KPI (tối đa 4 thẻ):** Số liệu lớn, rõ ràng, có ngữ cảnh so sánh hoặc trạng thái (ví dụ Admin: *Doanh thu / Tổng đơn*, *Đơn chờ duyệt*, *Cảnh báo tồn thấp*, *PO đang chờ nhận*).
  2. **Khu vực hành động ngay (Action Queue):** Danh sách rút gọn các chứng từ đang `Pending` / `Submitted` cần xử lý kèm link nhảy thẳng sang màn hình duyệt.
  3. **Tối đa 1–2 biểu đồ có ý nghĩa quyết định:** Biểu đồ cột/đường xu hướng đơn hàng hoặc phân bổ tồn kho theo kho/nhóm hàng, dùng palette nhất quán với design token.

### 3.5. (e) Điều hướng cho hai nhóm người dùng (`navForRole`)
Giữ nguyên 100% logic phân quyền trong `navForRole(role)` (`App.js` dòng 4307–4313):
- **Admin (`admin`):** Sidebar cố định 248px (desktop) / Drawer trượt (mobile `< 900px`) chia 4 nhóm rõ ràng:
  - *Tổng quan* (`dashboard`)
  - *Danh mục:* Nhà cung cấp, Sản phẩm, Kho hàng, Khách hàng, Tổ chức
  - *Mua hàng:* Mua hàng (PR/PO), Nhập hàng
  - *Bán hàng:* Yêu cầu KH (CPR), Đơn hàng *(kèm badge đếm đơn chờ duyệt)*, Trả hàng
  - *Kho:* Tồn kho, Kiểm kê, Sổ kho
- **Tổ chức (`org_manager`, `org_staff`):** Sidebar gọn 6 mục (`orgDashboard`, `orgProfile`, `orgCatalog`, `orgRequests`, `orders`, `returns`), riêng `org_manager` có thêm `orgMembers` (*Quản lý thành viên*). Hiển thị tên tổ chức ở đầu sidebar để nhận diện ngữ cảnh.
- **Khách hàng (`customer`) & Màn hình công khai:** `LandingPage` + `LoginPage` + `CustomerPortal` giữ nguyên luồng xác thực JWT và guard role.

---

## 4. Khả năng truy cập (WCAG 2.2 AA) & i18n Tiếng Việt

- **Nguồn chuẩn:** W3C WCAG 2.2 Recommendation: https://www.w3.org/TR/WCAG22/
- **Các tiêu chí bắt buộc áp dụng:**
  1. **1.4.3 Contrast (Minimum) & 1.4.11 Non-Text Contrast:** Chữ thường đạt ≥ **4.5:1**, chữ lớn đạt ≥ **3:1**, viền input/button/badge đạt ≥ **3:1** ở cả Light và Dark mode.
  2. **2.4.7 Focus Visible & 2.4.11 Focus Not Obscured (WCAG 2.2 AA):** Mọi phần tử tương tác có `:focus-visible` rõ ràng (`2px solid var(--ring)` với `outline-offset: 2px`), không bị che khuất bởi sticky header/topbar khi tab bằng bàn phím.
  3. **2.5.8 Target Size (Minimum) (WCAG 2.2 AA):** Mọi nút bấm, link điều hướng, nút phân trang, icon đóng modal có vùng bấm tối thiểu **24×24 CSS px** (ưu tiên 32–40px cho nút chính).
  4. **Modal & Dialog:** `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, tự động focus khi mở, **focus trap** bằng `Tab`/`Shift+Tab`, phím `Esc` để đóng và trả focus về nút đã mở.
  5. **Form & Live Regions:** `<Label>` gắn `htmlFor`/`id` tự động hoặc tường minh với ô nhập; thông báo Toast và đếm phân trang dùng `aria-live="polite"`.
- **i18n Tiếng Việt:**
  - Tiền tệ: `vi-VN`, làm tròn không số lẻ (`1.250.000 ₫`), dùng `tabular-nums` khi nằm trong bảng/KPI.
  - Ngày tháng: định dạng `dd/mm/yyyy` nhất quán trên bảng, chi tiết chứng từ và tooltip.

---

## 5. DESIGN BRIEF (Đề xuất chốt trước khi Build)

### 5.1. Nguyên tắc thiết kế (5 nguyên tắc)
1. **Rõ ràng hơn trang trí:** Nền trung tính sáng/tối, ưu tiên khả năng đọc lướt bảng dữ liệu và số liệu tài chính/kho.
2. **Nhất quán theo vai trò:** Giữ đúng phân quyền `navForRole`, chỉ hiện hành động hợp lệ theo vai trò và trạng thái chứng từ.
3. **Mật độ ERP hợp lý:** Tối ưu thông tin trên một màn hình desktop (1280px) nhưng vẫn thao tác tốt trên tablet kho (768px) và tra cứu mobile (360px).
4. **Phản hồi trung thực:** Mọi thao tác đều có trạng thái tải, thông báo thành công/lỗi, xác nhận trước khi hủy/xóa, và thông báo đánh thức máy chủ (~60s cold-start).
5. **Chuẩn mực & Dễ bảo trì:** Tách `App.js` thành các module độc lập, không inline-style lặp lại, 100% token hóa qua CSS variables.

### 5.2. Design Tokens (`src/theme/tokens.css`)
- **Brand & Primary:** Giữ sắc đỏ nhận diện thương hiệu Việt Nam hiện tại của ChainSync nhưng tinh chỉnh độ tương phản đạt chuẩn AA:
  - `--primary: #C81E1E` (hover `#991B1B`), `--primary-fg: #FFFFFF`, `--primary-soft: #FEF2F2`
  - `--ring: #C81E1E` (focus ring)
- **Light Mode Surface & Text:**
  - `--bg: #F4F5F7` (nền ứng dụng kiểu Carbon/Fluent)
  - `--surface: #FFFFFF` (card, bảng, modal)
  - `--surface-subtle: #F9FAFB` (table header, hover row)
  - `--border: #E5E7EB`, `--border-strong: #D1D5DB`
  - `--text: #111827`, `--text-secondary: #4B5563`, `--text-muted: #6B7280`
- **Dark Mode Surface & Text** (toggle qua `data-theme="dark"` trên `<html>`, lưu `localStorage`):
  - `--bg: #0F172A`, `--surface: #1E293B`, `--surface-subtle: #273549`
  - `--border: #334155`, `--border-strong: #475569`
  - `--text: #F8FAFC`, `--text-secondary: #CBD5E1`, `--text-muted: #94A3B8`
  - `--primary: #EF4444`, `--primary-soft: rgba(239, 68, 68, 0.15)`
- **Semantic Colors:** `--success`, `--warning`, `--info`, `--danger` (kèm cặp `-bg`, `-fg`, `-border` cho cả Light/Dark).
- **Typography:** `'Be Vietnam Pro', system-ui, sans-serif`; scale: `11px` (badge/micro), `12px` (table header/meta), `13px` (table cell/compact control), `14px` (body/input), `16px` (card title), `20px` (section), `24px` (page title).
- **Spacing (bội số 4px):** `--space-1: 4px` đến `--space-8: 32px`.
- **Radius & Shadow:** `--radius-sm: 6px`, `--radius-md: 8px`, `--radius-lg: 12px`; `--shadow-sm: 0 1px 2px rgba(0,0,0,0.06)`, `--shadow-md: 0 4px 12px rgba(0,0,0,0.08)`, `--shadow-lg: 0 12px 28px rgba(0,0,0,0.16)`.

### 5.3. Danh sách Component dùng chung (`src/components/`)
- `ui/`: `Button`, `Input`, `Select`, `Label`, `Card`, `StatusBadge`, `IdBadge`, `StarRating`, `Modal`, `ConfirmDialog` (`askConfirm` + `ConfirmHost`), `Toast` (`showToast` + `ToastContainer`), `EmptyState`, `Skeleton` (`SkeletonRow`, `SkeletonCard`), `Spinner`, `ColdStartBanner`.
- `data/`: `DataTable` (`useTableView`, `SortableHeader`, `TablePager`, toolbar tìm kiếm/lọc), `StatCard`, `LineItemsEditor` (bảng nhập nhiều dòng cho PR/PO/CPR/Order/Stocktake).
- `layout/`: `AppShell` (Sidebar + Topbar + Mobile Drawer + Theme Toggle + User Profile/Logout), `PageHeader` (Breadcrumb + Title + Primary Action).

### 5.4. Kiến trúc tách module từ `App.js`
```text
frontend/src/
├── theme/          # tokens.css, global.css, ThemeContext.js (Light/Dark)
├── api/            # client.js (apiFetch/Post/Put/Del/Patch, cold-start detector)
├── auth/           # auth.js (JWT decode, role helpers, bootstrapAuth, navForRole)
├── utils/          # format.js (fmtVnd, fmtDateVi, STATUS_VI, CAT_VI, TXN_VI), tableView.js
├── components/     # ui/*, data/*, layout/*
├── pages/
│   ├── public/     # LandingPage.js, LoginPage.js, CustomerPortal.js
│   ├── admin/      # Dashboard, Suppliers, Products, Warehouses, Customers, Organizations,
│   │               # PurchaseRequisitions, PurchaseOrders, CustomerRequests, Orders,
│   │               # Returns, Inventory, Stocktake, Ledger
│   └── org/        # OrgDashboard, OrgProfile, OrgCatalog, OrgRequests, OrgMembers
└── App.js          # Router + AppShell + điều phối route theo role (~150 dòng)
```

### 5.5. Kế hoạch Build từng bước nhỏ (Incremental Migration)
1. **Bước 1:** Tạo `theme/tokens.css`, `theme/global.css`, `api/client.js`, `auth/auth.js`, `utils/format.js`, `utils/tableView.js` — nối vào `App.js`, chạy `npm test` & `npm run build`.
2. **Bước 2:** Tách & nâng cấp `components/ui/*`, `components/data/*`, `components/layout/*` (giữ nguyên export cho `ui.test.js`). Chạy `npm test` & `npm run build`.
3. **Bước 3:** Tách `pages/public/*` (`LandingPage`, `LoginPage`, `CustomerPortal`). Chạy `npm test` & `npm run build`.
4. **Bước 4:** Tách & làm lại nhóm màn hình `pages/org/*` (`OrgDashboard`, `OrgProfile`, `OrgCatalog`, `OrgRequests`, `OrgMembers`).
5. **Bước 5:** Tách & làm lại nhóm màn hình `pages/admin/*` (Danh mục → Mua hàng/Nhập hàng → Bán hàng/CPR/Đơn hàng/Trả hàng → Kho/Tồn kho/Kiểm kê/Sổ kho → Dashboard).
6. **Bước 6 (Kiểm chứng):** Chạy `npm test`, `npm run build`, E2E trình duyệt tự động theo vai trò (Admin + Org Manager/Staff), kiểm tra truy cập (axe/Lighthouse) ở 3 độ rộng `360px`, `768px`, `1280px`, và chụp ảnh trước/sau.
