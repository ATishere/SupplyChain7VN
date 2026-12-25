# Prompt giao cho Antigravity agent: nghiên cứu và thiết kế lại UI SupplyChain7VN

> Cách dùng: mở repo `ATishere/SupplyChain7VN` trong Antigravity, dán toàn bộ phần "PROMPT" bên dưới vào agent.
> Chạy trên nhánh riêng, không làm trực tiếp trên `main`.

---

## PROMPT

Bạn là một senior product designer kiêm frontend engineer. Nhiệm vụ: **nghiên cứu rồi thiết kế lại giao diện** của ứng dụng quản lý chuỗi cung ứng B2B "SupplyChain7VN", rồi **tự build** và kiểm chứng. Làm việc trên nhánh `feat/ui-redesign` (tạo từ `main`). Không push lên `main`.

### 1. Bối cảnh sản phẩm
- Ứng dụng B2B: nhà cung cấp, sản phẩm, kho, tồn kho và sổ kho, mua hàng (PR→PO→nhập kho), bán hàng (CPR→đơn→xuất kho→hóa đơn→trả hàng), kiểm kê, dashboard.
- Hai nhóm người dùng, giao diện khác nhau theo vai trò:
  - **Nội bộ (admin):** vận hành toàn bộ. Menu nhóm: Danh mục / Mua hàng / Bán hàng / Kho.
  - **Tổ chức khách hàng (org_manager, org_staff, customer):** xem danh mục, tạo yêu cầu mua (CPR), theo dõi đơn, yêu cầu trả hàng; manager thêm quản lý thành viên.
- Người dùng là người Việt, dữ liệu và nhãn tiếng Việt. Tiền tệ VND (không có số lẻ), ngày dd/mm/yyyy.
- Đây là đồ án đại học: ưu tiên rõ ràng, nhất quán, dễ demo. Không cần trang marketing.

### 2. Hiện trạng kỹ thuật (đọc code trước khi làm)
- `frontend/`: Create React App 5, React 19, `react-router-dom` 7. Toàn bộ UI nằm trong `frontend/src/App.js` (~4.500 dòng, một file) cộng `tableView.js` (bảng dùng chung: sắp xếp, phân trang) và CSS rất ít (`App.css`, `index.css`, phần lớn style inline).
- Gọi API qua biến `REACT_APP_API_URL` (hằng `API` ở đầu `App.js`). Menu định nghĩa trong `NAV`, `NAV_ORG`, `NAV_ORG_MANAGER`, hàm `navForRole`.
- Đã có: router theo URL, hộp thoại xác nhận (`role="dialog"`), bảng có sắp xếp/phân trang, responsive cơ bản. Có test Jest (`App.test.js`, `ui.test.js`, `tableView.test.js`).
- Backend Flask nằm ở `backend/`, **không được sửa**. Tài liệu API ngầm nằm trong code `backend/app.py` (66 route, JSON, tên trường PascalCase như `OrderID`, `ProductName`).

### 3. Ràng buộc cứng (vi phạm là fail)
1. **Không đổi hợp đồng API.** Giữ nguyên URL, tên trường, luồng JWT (`Authorization: Bearer`). Không sửa thư mục `backend/`.
2. **Không làm hỏng phân quyền giao diện theo vai trò**: mỗi vai trò chỉ thấy đúng menu và hành động hiện có (`navForRole`).
3. **Không commit bí mật**: không `.env`, không mật khẩu, không token. Không hardcode URL backend; vẫn dùng `REACT_APP_API_URL`.
4. Giữ tiếng Việt cho mọi nhãn. Không thêm thư viện nặng không cần thiết. Được dùng thư viện UI nếu bạn lập luận được (xem mục 4), nhưng phải build qua `npm run build` trên CRA hiện có (hoặc nêu rõ nếu chuyển sang Vite và cập nhật cấu hình Vercel).
5. Không xóa test hiện có trừ khi thay bằng test tương đương tốt hơn. `npm test` và `npm run build` phải qua.

### 4. Bước 1: nghiên cứu (làm TRƯỚC khi viết code, ghi kết quả vào `docs/UI_RESEARCH.md`)
Tìm và đọc tài liệu chính thức hoặc nguồn đáng tin, dẫn link cho từng kết luận:
- Mẫu giao diện của các ERP/WMS hiện đại: Odoo, ERPNext (Frappe UI), SAP Fiori, Microsoft Dynamics 365, NetSuite, Zoho Inventory. Với mỗi hệ: bố cục điều hướng, bảng dữ liệu, form nhiều dòng, trạng thái chứng từ, màn hình tồn kho.
- Design system tham chiếu: SAP Fiori guidelines, Material 3, Carbon (IBM, rất mạnh về data table), Ant Design, Shadcn/Radix. Chọn **một** hướng và giải thích vì sao hợp B2B nhiều bảng dữ liệu.
- Mẫu cụ thể cần chốt: (a) bảng dữ liệu (lọc, tìm, chọn cột, sắp xếp, phân trang phía server hay client, hành động theo dòng, trạng thái rỗng/lỗi/tải); (b) badge trạng thái chứng từ (Pending/Accepted/Completed/Cancelled, Draft/Ordered/Received…) và màu; (c) form tạo chứng từ nhiều dòng; (d) dashboard KPI (đừng dùng quá nhiều biểu đồ trang trí); (e) điều hướng cho hai nhóm người dùng.
- Khả năng truy cập: WCAG 2.2 AA (tương phản màu, focus, bàn phím, nhãn form, bẫy focus trong hộp thoại), và i18n số/ngày tiếng Việt.
- Kết thúc bước này bằng một **design brief ngắn**: nguyên tắc, design token (màu, cỡ chữ, khoảng cách, bo góc, đổ bóng), danh sách component, sơ đồ điều hướng cho từng vai trò. Dừng lại và **trình bày brief cho tôi duyệt** trước khi build toàn bộ.

### 5. Bước 2: xây dựng
- Tách `App.js` khổng lồ thành cấu trúc rõ ràng (ví dụ `src/api/`, `src/components/`, `src/pages/`, `src/auth/`, `src/theme/`). Tách từng bước nhỏ, mỗi bước app vẫn chạy và test vẫn qua. Không viết lại một lần rồi hy vọng.
- Dựng design token (CSS variables) và bộ component dùng chung: Button, Input/Select/DatePicker, DataTable, StatusBadge, Modal/ConfirmDialog, FormRow nhiều dòng, EmptyState, Skeleton/Spinner, Toast, PageHeader, Sidebar/Topbar.
- Hỗ trợ chế độ sáng/tối nếu rẻ để làm. Responsive: dùng được trên tablet (kho) và điện thoại cho các màn hình tra cứu.
- Các màn cần làm lại: đăng nhập, dashboard (nội bộ và tổ chức), danh mục (NCC, sản phẩm, kho, khách hàng, tổ chức), mua hàng (PR/PO), nhập hàng (GRN nhận từng phần), CPR, đơn hàng, trả hàng, tồn kho, kiểm kê, sổ kho, quản lý thành viên.
- Hiệu năng: bảng lớn phải phân trang; tránh render lại thừa; ảnh/biểu tượng nhẹ. Backend chạy gói free nên **lần gọi đầu có thể mất ~1 phút** (Render ngủ): hiển thị trạng thái "đang đánh thức máy chủ" thay vì treo.

### 6. Bước 3: kiểm chứng (bắt buộc, báo kết quả thật)
- `npm test` và `npm run build` qua, không có cảnh báo lint mới.
- Chạy app với backend thật hoặc giả lập theo hợp đồng API. Dùng trình duyệt tự động (Playwright hoặc trình duyệt tích hợp của Antigravity) để đi qua luồng chính bằng từng vai trò: đăng nhập → tạo CPR → admin duyệt và chuyển đơn → duyệt đơn → nhập kho → trả hàng. Chụp ảnh màn hình trước/sau cho từng màn hình chính.
- Kiểm tra khả năng truy cập: chạy axe hoặc Lighthouse, điều hướng chỉ bằng bàn phím, kiểm tra 3 độ rộng (360, 768, 1280).
- Ghi rõ trong báo cáo cuối: cái gì đã làm, cái gì chưa làm hoặc chưa kiểm chứng. Không tuyên bố hoàn thành nếu chưa chạy.

### 7. Cách làm việc và bàn giao
- Commit nhỏ, thông điệp rõ (tiếng Việt không dấu hoặc tiếng Anh đều được). Mở PR vào `main`, mô tả thay đổi, kèm ảnh trước/sau và kết quả kiểm chứng. **Không tự merge.**
- Không chạm vào cấu hình Vercel/Render/TiDB. Frontend tự deploy khi `main` đổi; vì vậy mọi thứ phải làm trên nhánh và PR.
- Nếu một yêu cầu mơ hồ hoặc mâu thuẫn với ràng buộc, hỏi tôi thay vì tự đoán.

### 8. Kết quả mong đợi
1. `docs/UI_RESEARCH.md` (nghiên cứu có dẫn nguồn + design brief).
2. Nhánh `feat/ui-redesign` với UI đã tách module, có design token và component dùng chung.
3. PR kèm ảnh chụp, kết quả test/build/axe, danh sách việc còn lại.
