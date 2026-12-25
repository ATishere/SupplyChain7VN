# Hướng dẫn cho nhóm: đọc, chạy và kiểm thử SupplyChain7VN

Tài liệu này dành cho các thành viên nhóm mới. Đi theo thứ tự từ trên xuống là chạy được hệ thống, chạy được test, và tìm được báo cáo.

## 0. Nhánh làm việc

- Mã nguồn: nhánh `main`.
- Báo cáo nhóm 6 và tài liệu này: nhánh `docs/group6-report`.
- Nhánh `security/hardening` là PR #5 đang chờ quyết định, không dùng để chạy bản ổn định.

```powershell
git clone https://github.com/ATishere/SupplyChain7VN.git
cd SupplyChain7VN
git checkout docs/group6-report
```

## 1. Cài công cụ cần thiết

| Công cụ | Dùng để | Ghi chú |
|---|---|---|
| Python 3.10+ | backend, test | Kiểm tra: `python --version` |
| Node.js LTS | frontend | Kiểm tra: `node --version` |
| Git | clone, commit | |
| Docker Desktop | chạy test database (tùy chọn) | Chỉ cần khi chạy `run_check.sh` và `run_api_check.sh` |
| Git Bash | chạy file `.sh` trên Windows | Đi kèm Git for Windows |
| Chrome | in báo cáo ra PDF (tùy chọn) | |

## 2. Chạy backend

Chạy các lệnh trong thư mục `backend`:

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Mở `.env` và điền:

- `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`: thông tin database.
- `JWT_SECRET_KEY`: tối thiểu 32 ký tự, không dùng giá trị mẫu.
- `CORS_ORIGINS`: mặc định chỉ cho localhost.

**Không** copy thông tin kết nối database production vào file này, và không commit file `.env`. File `.env` đã nằm trong `.gitignore`.

Tạo database:

```powershell
mysql -u root -p < db_v2\schema_v2.sql
python db_v2\migrate.py --status
python db_v2\migrate.py
```

Chạy server:

```powershell
python app.py
```

API chạy tại `http://127.0.0.1:5000/api`.

> Lưu ý: file `backend/README.md` là hướng dẫn chính cho backend. Các file `schema.sql` ở gốc `backend/` là lược đồ v1 cũ, chỉ dùng cho test di trú, không dùng để tạo database mới.

## 3. Chạy frontend

```powershell
cd frontend
npm install
npm start
```

Giao diện chạy tại `http://localhost:3000`. Frontend gọi API tại `http://127.0.0.1:5000`.

## 4. Chạy test

### 4.1. Test offline (không cần database)

Đây là bộ test nhanh nhất, chạy được ngay sau khi cài xong.

```powershell
cd backend
pip install -r requirements-dev.txt
python -m pytest tests -q
```

Kết quả mong đợi tại thời điểm viết tài liệu: 121 test đạt.

Frontend:

```powershell
cd frontend
$env:CI = "true"
npx react-scripts test --watchAll=false --testTimeout=30000
```

Kết quả mong đợi: 18 suite, 97 test đạt.

### 4.2. Test database (cần Docker)

Các script này tự dựng một MySQL hoặc MariaDB trong container tạm, nạp schema và dữ liệu, chạy test rồi xóa container. Không dùng database thật.

Chạy trong Git Bash, tại thư mục `backend`:

```bash
bash db_v2/tests/run_check.sh mysql:8.0 3399
bash db_v2/tests/run_api_check.sh mysql:8.0 3398
```

- `run_check.sh`: kiểm tra schema và migration, 39 test.
- `run_api_check.sh`: kiểm tra API với database, 162 test.

Nếu cổng bị chiếm, đổi số cổng ở tham số thứ hai. Script có thể mất vài phút.

## 5. Cấu trúc tài liệu chính

| Đường dẫn | Nội dung |
|---|---|
| `backend/README.md` | Hướng dẫn chạy backend (nguồn chính) |
| `README.md` (gốc) | Tổng quan dự án. Lưu ý: phần bảng và API trong file này đã cũ |
| `OVERVIEW_PROJECT.md` | Tổng quan dự án |
| `DATABASE_SCHEMA.md`, `API_DOCUMENTATION.md` | Lược đồ và API |
| `docs/DB_V2_DESIGN.md` | Thiết kế database v2 |
| `docs/report/report_en.html` | Báo cáo tiếng Anh nhóm 6 (nguồn) |
| `docs/report/Group 6 - ... .pdf` | Báo cáo tiếng Anh nhóm 6 (bản PDF, 40 trang) |
| `docs/report/BAO_CAO_DRAFT.md` | Bản nháp tiếng Việt, đã thay bằng bản tiếng Anh, chỉ để tham khảo |
| `docs/report/TODO_TEAM.md` | Danh sách việc còn lại trước khi nộp |
| `docs/architecture/diagrams/` | Sơ đồ module (ban đầu và hiện tại) |

## 6. Sửa báo cáo

- Nguồn báo cáo là `docs/report/report_en.html`. Sửa file này, rồi in ra PDF bằng Chrome:

```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf="$((Resolve-Path docs\report).Path)\Group 6 - Building a Supply Chain and Inventory Management System.pdf" "file:///$((Resolve-Path docs\report\report_en.html).Path -replace '\\','/')"
```

- Mục nào còn `[TODO]` hoặc ô vàng `.todo` thì phải xử lý trước khi nộp. Xem `docs/report/TODO_TEAM.md`.
- Nội dung phải do nhóm tự viết. Không dùng công cụ để né kiểm tra đạo văn hay phát hiện văn bản AI.

## 7. Quy tắc làm việc chung

- Tạo nhánh riêng cho mỗi việc, ví dụ `docs/ten-viec`, không commit thẳng vào `main`.
- Không commit `.env`, `backend/.env.tidb`, mật khẩu, hay khóa API.
- Repo đang public. Mọi thứ commit lên đều ai cũng đọc được.
- Trước khi mở PR, chạy lại test offline ở mục 4.1.
