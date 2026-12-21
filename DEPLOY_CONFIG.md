# DEPLOY_CONFIG — SupplyChain7VN

Bảng này gom mọi biến cấu hình của ba nơi triển khai. **Không ghi giá trị bí mật vào file này.**
Giá trị thật chỉ nằm trên dashboard của từng nền tảng hoặc trong `.env` local (đã gitignore).

## Kiến trúc

| Thành phần | Nền tảng | Lấy code từ | Thư mục gốc (Root Directory) |
|---|---|---|---|
| Frontend (React CRA) | Vercel | repo `SupplyChain7VN` | `frontend` |
| Backend (Flask/gunicorn) | Render (free) | repo `SupplyChain7VN` | `backend` |
| Cơ sở dữ liệu (MySQL 8) | Aiven | — (dịch vụ riêng) | — |
| Ping giữ máy chủ thức | GitHub Actions | `.github/workflows/keep-alive.yml` | gốc repo |

Trạng thái hiện tại: Render đang lấy code từ `ATishere/supplychain-backend` (repo riêng, Root Directory trống).
Cần đổi sang repo `SupplyChain7VN` với Root Directory = `backend` khi repo đã được tạo.

## Biến môi trường — Backend (Render)

| Biến | Bắt buộc | Mẫu / ghi chú |
|---|---|---|
| `DB_HOST` | ✅ | host MySQL trên Aiven |
| `DB_PORT` | ✅ | port MySQL trên Aiven |
| `DB_USER` | ✅ | user DB (cần quyền DDL để tạo `audit_log`) |
| `DB_PASSWORD` | ✅ | đặt trên Render, không commit |
| `DB_NAME` | ✅ | tên database |
| `JWT_SECRET_KEY` | ✅ | ≥ 32 ký tự ngẫu nhiên; app từ chối khởi động nếu thiếu |
| `CORS_ORIGINS` | ✅ | URL Vercel, ví dụ `https://<ten-du-an>.vercel.app` (không có dấu `/` cuối) |
| `TRUST_PROXY_HOPS` | ✅ trên Render | `1` (sau proxy của Render); mặc định `0` gây rate limit gom chung |
| `JWT_EXPIRES_MINUTES` | ❌ | mặc định `60` |
| `ACCOUNT_CACHE_SECONDS` | ❌ | mặc định `0` (kiểm tra DB mỗi request); gợi ý `10` nếu thấy chậm |
| `RATELIMIT_STORAGE_URI` | ❌ | mặc định `memory://`; dùng Redis nếu chạy nhiều worker |

## Biến môi trường — Frontend (Vercel)

| Biến | Bắt buộc | Mẫu / ghi chú |
|---|---|---|
| `REACT_APP_API_URL` | ✅ | `https://<ten-service>.onrender.com/api` (có `/api` ở cuối) |

Lưu ý: biến `REACT_APP_*` được nhúng vào bundle lúc build, nên đổi giá trị phải **deploy lại**.

## Biến chỉ dùng khi chạy script (local, không đặt trên Render)

| Biến | Dùng cho | Ghi chú |
|---|---|---|
| `DEMO_PASSWORD` | `seed_b2b_demo.py`, `smoke_test_b2b.py` | Nếu không đặt, seed sinh mật khẩu ngẫu nhiên và in ra một lần |
| `DB_*` | seed và test trên DB thật | Đừng trỏ script vào DB production |

## Việc anh cần làm trên dashboard (theo thứ tự)

1. **Aiven:** đổi mật khẩu của `an.nguyen`, `binh.tran` trên DB đang chạy (nếu có tài khoản demo với mật khẩu cũ).
2. **Render:** đặt các biến ở bảng backend, đặc biệt `TRUST_PROXY_HOPS=1` và `CORS_ORIGINS`.
3. **Vercel:** đặt `REACT_APP_API_URL`, rồi deploy lại.
4. Sau khi repo `SupplyChain7VN` được tạo: Render và Vercel đổi nguồn repo, Root Directory như bảng trên.
5. Kiểm tra: `GET https://<render>/api/health` trả `{"status":"ok"}`; đăng nhập được từ Vercel không lỗi CORS.

## Kiểm tra nhanh sau deploy

- `/api/health?deep=1` trả 200 khi DB sống, 503 khi DB lỗi.
- Đăng nhập sai nhiều lần bị giới hạn (rate limit) theo IP người dùng, không theo IP của Render.
- Tài khoản đã khóa bị từ chối ngay ở request kế tiếp (nếu `ACCOUNT_CACHE_SECONDS=0`).
