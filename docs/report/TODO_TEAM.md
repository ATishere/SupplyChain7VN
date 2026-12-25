# Việc còn lại trước khi nộp báo cáo nhóm 6

File nguồn: `report_en.html`. Sau khi sửa, in lại PDF theo mục 6 của `docs/TEAM_ONBOARDING.md`.
Tìm các dấu `[TODO` và ô vàng `.todo` trong file để không bỏ sót.

## A. Kết quả test (mục 5, bảng test case)

Mỗi dòng TC01–TC14 đang ghi `[TODO: confirm from test run]`. Phải chạy test, đối chiếu kết quả thật rồi điền vào cột "Actual result". Gợi ý chạy:

- Test offline: `python -m pytest tests -q` (trong `backend/`).
- Test API: `backend/db_v2/tests/test_api_v2.py`.
- Có thể ghi tên hàm test cụ thể vào bảng để người chấm kiểm tra được.

## B. Yêu cầu phi chức năng (mục 5)

| Mã | Việc cần làm |
|---|---|
| NFR-01 | Gọi từng endpoint nghiệp vụ bằng một vai trò không có quyền, xác nhận HTTP 403. Hiện mới có test offline, chưa quét toàn bộ endpoint. |
| NFR-04 | Đọc header bảo mật của backend và frontend trên môi trường đã deploy. Chỉ làm được sau khi PR #5 (`security/hardening`) được merge. |
| NFR-05 | Chạy test database với ràng buộc CHECK bật, ghi kết quả. |
| NFR-06 | Kiểm tra bảng audit sau các thao tác duyệt, nhận hàng. |
| NFR-07 | ✅ Đã đo trên live (5 endpoint × 10 lần, tất cả HTTP 200). Kết quả: `docs/report/nfr07_ket_qua.csv`. |
| NFR-08 | Đo thời gian phản hồi đầu tiên của health endpoint sau khi server nghỉ. |
| NFR-10 | Chạy migration hai lần trên bản sao database, ghi kết quả. |

## C. Hình và ảnh

- **Hình 3 (sơ đồ use case):** vẽ bằng draw.io hoặc Lucidchart, chèn vào chỗ có `[TODO: draw the diagram ...]`. Danh sách use case lấy từ Bảng 3.
- **Hình 5 (ERD):** xuất từ các script migration (chỉ dùng bảng có sau migration 056), chèn vào chỗ có `[TODO: export the ERD ...]`.
- **Ảnh giao diện (mục 4):** chụp ít nhất 10 màn hình chính, chèn đúng vị trí, có chú thích. Các màn hình gợi ý: đăng nhập, dashboard, đơn hàng, duyệt phiếu, nhận hàng, kiểm kê, công nợ, nhà cung cấp, thanh toán VNPay, phân quyền.
- Xóa mọi ô vàng `.todo` sau khi chèn xong.

## D. Thông tin chung

- Trang bìa: điền tên nhóm trưởng và các thành viên.
- Xác nhận tên trường trên bìa: "VIETNAM NATIONAL UNIVERSITY, HANOI INTERNATIONAL SCHOOL".
- Mục lời cảm ơn hoặc đóng góp: mỗi thành viên viết khoảng 80 từ về phần mình làm và điều đã học.
- Mục lục, danh sách hình và bảng: tạo trong Word hoặc Google Docs trước khi nộp. Không tự gõ tay.

## E. Tài liệu tham khảo

- Mục 1 (so sánh hệ thống): kiểm tra từng hệ thống trên trang chính thức, ghi phiên bản và link.
- VNPay: ghi đúng trang tài liệu đã dùng.
- OWASP Top 10 for LLM Applications: thêm năm và link.
- Chopra & Meindl: xác nhận edition và chương đã dùng.
- Odoo, ERPNext, SAP Business One: thêm ngày truy cập và đúng trang đã dùng.

## F. Các quyết định chưa chốt

- PR #5 (`security/hardening`): chưa merge. Merge sẽ deploy backend và frontend, nên cần quyết định riêng trước khi làm.
- Bản nháp tiếng Việt `BAO_CAO_DRAFT.md` đã được thay bằng bản tiếng Anh. Có thể xóa khi nhóm không cần nữa.
- Nội dung báo cáo phải do nhóm tự viết lại bằng lời của mình. Kiểm tra phát hiện văn bản AI là trách nhiệm của từng thành viên.

## G. Sau khi sửa code

Nếu code thay đổi sau khi chạy test, chạy lại test offline và test database rồi cập nhật bảng ở mục 5.
