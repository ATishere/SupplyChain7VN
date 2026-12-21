# 01_AUTHENTICATION.md — SUPPLYCHAIN7VN Deep Code Trace

> Đọc trước: `SUPPLYCHAIN7VN_CODEBASE_MAP.md`.
> Source chính: `backend/app.py` và `frontend/src/App.js`.

---

## A. Business Understanding

Authentication module giải quyết vấn đề: **ai đang đăng nhập, họ có hợp lệ không, họ có quyền gì, tổ chức nào họ thuộc về.**

Người dùng:
- Admin (quản trị viên): tài khoản `admin`, có quyền toàn hệ thống.
- Organization Customer: tài khoản doanh nghiệp, role `org_manager` hoặc `org_staff`. Đăng nhập được tổ chức, có `organization_id` + `customer_id`.
- Customer cá nhân (retail): login cổng khách lẻ qua `/api/auth/customer-login`, role `customer`.

Thuật ngữ:
- **JWT**: JSON Web Token — đoạn JSON được ký, client gửi theo request, backend verify chữ ký và đọc claim (role, customer_id, organization_id, full_name, jti).
- **Claim**: thông tin đính kèm trong JWT (ví dụ role, organization_id).
- **JTI**: JWT ID — mã duy nhất của token, dùng để blacklist.
- **Blacklist**: danh sách jti đã logout, token trong blacklist bị từ chối.
- **HS256**: thuật toán ký JWT bằng HMAC-SHA256, dùng secret key.
- **bcrypt**: hash mật khẩu; cost 12 là số vòng lặp.

Quy trình thực tế đơn giản:
1. Client gửi username/password.
2. Backend tìm user, check mật khẩu (bcrypt).
3. Nếu đúng, sinh JWT có claim role/customer_id/organization_id/full_name.
4. Client chứa token trong localStorage.
5. Mỗi request API gửi `Authorization: Bearer <token>`.
6. Backend verify token, đọc claim → phân quyền.

Ví dụ thực tế:
- Login `an.nguyen`/`<DEMO_PASSWORD>` → trả role `org_manager`, customer_id `C001`, organization_id `ORG001`, full_name `Nguyễn Văn An`, organization `{OrganizationID: "ORG001", OrganizationCode: "ABC", OrganizationName: "Công ty TNHH ABC"}`.

Module liên quan:
- Organization (xem profile, members).
- Order, CPR, PR, PO, Return, Stocktake (authz phụ thuộc role/claims).

---

## B. Database Understanding

### Bảng hỗ trợ auth

**`user`** — `backend/schema.sql`
- UserID INT AUTO_INCREMENT PK.
- Username VARCHAR(50) UNIQUE NOT NULL (tài khoản login).
- PasswordHash VARCHAR(100) NOT NULL (bcrypt hash).
- Role VARCHAR(20) DEFAULT 'customer' (schema gốc chỉ CHECK IN admin/customer; trong code còn nhận org_manager/org_staff).
- CustomerID VARCHAR(10) FK nullable → customer.
- OrganizationID VARCHAR(10) nullable (B2B, thêm trong migration/seed).
- FullName/Position/Email/Status/CreatedAt (thêm trong B2B).

**Hành động**: create khi đăng ký/user seed; đọc khi login/ me; update khi đổi password/status.

**`token_blacklist`** — `backend/schema.sql` + init trong `app.py init_blacklist_table` (line 67)
- JTI VARCHAR(64) PK.
- RevokedAt TIMESTAMP.

**Hành động**: insert khi logout; đọc để kiểm tra token có hợp lệ không.

**`order_id_sequence`, `entity_id_sequence`** — sequence sinh ID chứng từ (liên quan đến nghiệp vụ, không trực tiếp auth, nhưng dùng trong business logic).

### Quan hệ

- 1 user ← 0..1 customer (CustomerID).
- 1 user ← 0..1 organization (OrganizationID) (B2B).
- token_blacklist độc lập, không FK, chỉ based on jti.

### Hạn chế thiết kế

- Schema gốc role check chỉ admin/customer → code runtime chấp nhận thêm org_manager/org_staff (không có constraint DB cho role org_staff/org_manager trong schema gốc).
- Không có bảng refresh token → token access hết hạn phải login lại.

---

## C. Frontend Code Walkthrough

File: `frontend/src/App.js`.

### 1. Component xuất hiện từ đâu

- `LoginPage` (App.js:721): render khi state.screen === "login".
- `CustomerPortal` (App.js:779): render khi state.screen === "customer".
- `bootstrapAuth` (App.js:108+): chạy ở cuối App() để khởi tạo state.screen từ localStorage.

### 2. State nào được dùng

- `state.screen` (landing/login/customer/app).
- Auth state lưu trong localStorage: key `token`, `auth`, `customer`.
- `bootstrapAuth()`: nếu có token hợp lệ, đọc `auth` + decode JWT → trả user + screen.

### 3. useEffect chạy khi nào

Không có useEffect trong login flow (LoginPage là pure form); trạng thái auth hoạt động bằng localStorage + `setAuth`/`clearAuth`.
Sau login, `handleLogin` (App.js:719+) gọi setUser + setPage + setScreen("app").

### 4. API nào được gọi

- Login Admin: `POST /api/auth/login` (App.js LoginPage handle).
- Login Customer: `POST /api/auth/customer-login` — thực tế frontend CustomerPortal hiện tại dùng flow đăng nhập customer? Cần đọc CustomerPortal login; nhưng API customer-login có trong backend.
- Logout: `POST /api/auth/logout` (App.js handleLogout).
- Me: `GET /api/auth/me` (App.js auth_me? — có apiFetch trong auth check? Xem app.js).

### 5. Request body tạo thế nào

LoginPage: body `{username, password}`.

### 6. Loading/error/success xử lý thế nào

LoginPage: state loading/error message; success → setAuth + handleLogin → chuyển app.

### 7. Bấm nút chạy hàm nào

LoginPage: click "Đăng nhập" → `handle()` → `request('/auth/login', 'POST', {username,password})` → nếu success → `setAuth('app', {...})` + `handleLogin(auth)`.

### 8. Kết quả API cập nhật giao diện thế nào

Login success → lưu token + auth trong localStorage, chuyển screen sang "app", render App() theo role.

---

## D. Backend Code Walkthrough

### Endpoint /api/auth/login — POST — `auth_login` (app.py:380)

#### Auth
Không cần token (public path — app.py: PUBLIC_PATHS bao gồm `/api/auth/login`).
Rate limit: 5 req/phút (app.py:380).

#### Authorization
Không (public).

#### Input & validation
- `request.get_json(silent=True) or {}`.
- `username = (d.get('username') or '').strip()`.
- `password = d.get('password') or ''`.
- Nếu thiếu → 400 "Thiếu username hoặc password".

#### Business logic theo thứ tự

1. `conn = get_connection()`.
2. `cursor = conn.cursor(dictionary=True)`.
3. `cursor.execute("SELECT * FROM user WHERE Username=%s", (username,))`.
4. `u = cursor.fetchone()`.
5. **Timing attack mitigaton** (app.py:412-415): nếu user tồn tại dùng `u['PasswordHash']`, nếu không dùng `DUMMY_BCRYPT_HASH`. → luôn chạy bcrypt check với 1 hash (thực tế hoặc dummy) → chống timing side-channel.
6. `password_valid = bcrypt.checkpw(password.encode(...), target_hash)`.
7. Nếu không u hoặc không password_valid → 401.
8. Nếu status không Active → 403 "Tài khoản đã bị vô hiệu hóa".
9. Nếu user có OrganizationID: query organizations lấy OrganizationID, OrganizationCode, OrganizationName.
10. Tạo JWT: `create_access_token(identity=u['Username'], additional_claims={'role': u['Role'], 'customer_id': u.get('CustomerID'), 'organization_id': u.get('OrganizationID'), 'full_name': u.get('FullName')})`.
11. Trả JSON: access_token, role, customer_id, organization_id, full_name, organization.

#### SQL
- `SELECT * FROM user WHERE Username=%s`.
- (nếu có org) `SELECT OrganizationID, OrganizationCode, OrganizationName FROM organizations WHERE OrganizationID=%s`.

#### Model/table
- `user`.
- `organizations`.

#### Transaction
Không dùng transaction (chỉ readonly lookup, không ghi trong login).

#### Commit/rollback
Không applicable.

#### Response
200 JSON với access_token + claims.

#### Exception handling
- `finally: conn.close()`.
- Lỗi DB → errorhandler mysql.connector.Error trả 500 "Database operation failed" (không leak chi tiết).

---

### Endpoint /api/auth/me — GET — `auth_me` (app.py:435)

#### Auth
Đã login (before_request require_jwt).

#### Authorization
Không kiểm tra role cụ thể (apparently mọi user đã login được gọi).

#### Input
Không có body; claims.get('sub') làm identifier.

#### Logic
1. `claims = get_jwt()`.
2. Query `SELECT u.UserID, u.Username, u.Role, u.CustomerID, u.OrganizationID, u.FullName, u.Position, u.Email, u.Status, u.CreatedAt, o.OrganizationCode, o.OrganizationName, o.TaxCode, o.Representative, o.Status AS OrganizationStatus FROM user u LEFT JOIN organizations o ON o.OrganizationID = u.OrganizationID WHERE u.Username=%s`.
3. Nếu không tìm thấy → 404.
4. Trả json_safe(profile).

#### SQL
Join user + organizations.

#### Transaction
Không.

---

### Endpoint /api/auth/customer-login — POST — `auth_customer_login` (app.py:460)

#### Auth
Public (rate limit 5/phút).

#### Logic
1. Nhận `customer_id`, `password`.
2. `cursor.execute("SELECT * FROM user WHERE CustomerID=%s AND Role='customer'", (customer_id,))`.
3. bcrypt check với dummy hash timing protection.
4. Nếu không đúng → 401.
5. Query `SELECT * FROM customer WHERE CustomerID=%s`.
6. Tạo JWT: identity=u['Username'], claims={'role':'customer','customer_id': u['CustomerID']}.
7. Trả access_token + customer.

#### SQL
- user, customer.

#### Transaction
Không.

---

### Endpoint /api/auth/logout — POST — `auth_logout` (app.py:493)

#### Auth
Đã login.

#### Logic
1. `jwt_data = get_jwt()`.
2. `jti = jwt_data.get("jti")`.
3. Nếu không có jti → 400.
4. `_BLACKLISTED_JTIS.add(jti)` + `INSERT IGNORE INTO token_blacklist (jti) VALUES (%s)`.
5. Trả message.

#### SQL
`INSERT IGNORE INTO token_blacklist (jti) VALUES (%s)`.

#### Transaction
Có `conn.commit()`.

---

### Middleware require_jwt — `require_jwt` (app.py:145)

#### Logic
1. Nếu OPTIONS → None (CORS preflight).
2. Nếu không /api/* → None.
3. Nếu path trong PUBLIC_PATHS → None.
4. `verify_jwt_in_request()`; nếu lỗi → log warning + 401 "Unauthorized: Token thiếu, hết hạn hoặc không hợp lệ".

#### Exception handling
Fail-closed: lỗi → 401.

---

### JWT blacklist loader — `check_if_token_revoked` (app.py:45)

#### Logic
1. `jti = jwt_payload.get("jti")`.
2. Nếu không jti → True (fail-closed).
3. Nếu jti trong _BLACKLISTED_JTIS → True.
4. Query `SELECT 1 FROM token_blacklist WHERE jti=%s`.
5. Nếu có → add memory + True.
6. Ngoài ra → False.
7. Exception → log warning + True (fail-closed).

---

### Helper `admin_required` (app.py:160)

#### Logic
1. `claims = get_jwt()`.
2. Nếu không claims hoặc role != 'admin' → 403.
3. Exception → 403 fail-closed.

---

### Helper `role_required(*roles)` (app.py:182)

#### Logic
1. `claims = get_jwt()`.
2. Nếu không claims hoặc role không trong roles → 403.
3. Exception → 403 fail-closed.

---

## E. Function Call Trace

### Login Admin

```
LoginPage.handle (App.js:719+)
  → request('/auth/login','POST',{username,password})
  → fetch (authHeaders: Authorization Bearer)
  → app.py @app.before_request require_jwt() → public path /api/auth/login → bỏ qua
  → auth_login (app.py:380)
       - get_connection()
       - SELECT * FROM user WHERE Username=%s
       - bcrypt.checkpw(password, passwordHash (hoặc dummy))
       - create_access_token(identity=username, claims={role,customer_id,organization_id,full_name})
       - trả access_token + organization
  → response.json() → access_token
  → localStorage.setItem("token", access_token)
  → setAuth("app", {...})
  → localStorage.setItem("auth", JSON.stringify(auth))
  → handleLogin(auth) → setUser, setPage, setScreen("app")
  → re-render App() theo role
```

### Logout

```
App() handleLogout (App.js)
  → request('/auth/logout','POST')
  → auth_logout (app.py:493)
       - get_jwt().jti
       - INSERT IGNORE INTO token_blacklist (jti)
       - commit
  → localStorage.removeItem("token")
  → clearAuth() (xóa auth, customer)
  → setUser(null), setScreen("landing")
```

---

## F. Complete Business Flow — Login Admin → CRUD bảo vệ

Actor: Admin.

Input: username, password.

Steps:
1. LoginPage render form, người dùng nhập `admin` + mật khẩu.
2. Click đăng nhập.
3. LoginPage.handle POST /api/auth/login {username,password}.
4. Backend auth_login:
   a. SELECT user WHERE Username=?
   b. bcrypt check.
   c. Nếu Active → sinh JWT.
   d. Nếu có OrganizationID → SELECT organizations.
   e. Trả JWT + claims.
5. Frontend lưu localStorage token + auth.
6. Đến màn hình App, before_request verify JWT cho mọi /api/* sau này.
7. Frontend gọi API order/supplier/... → claim role/admin được dùng.

Database change: không có thay đổi data khi login; token_blacklist có change khi logout.

Output: JWT token.

Next state: màn hình app, quyền admin.

---

## G. Edge Cases

| Tình huống | Code xử lý? | Ghi chú |
|---|---|---|
| Thiếu username/password | Có (400) | app.py:386 |
| Sai password | Có (401) | |
| Account không Active | Có (403) | |
| User không tồn tại | Có (bcrypt dummy hash) | Mitigaton timing |
| Token hết hạn | Có (401 do verify_jwt_in_request) | |
| Token thiếu jti | Có (401/400 tùy route) | check_if_token_revoked fail-closed |
| Token đã logout | Có (blacklist) | |
| Logout không có jti | Có (400) | |
| Role org_staff/org_manager không có trong schema constraint | Không (code chấp nhận) | Chỉ có constraint admin/customer trong schema |
| Không có refresh token | Có (không có) | Phải login lại |

---

## H. Technical Design Rationale

### Tại sao JWT
Để stateless auth: server không lưu session, client self-contained token, scale dễ.

### Tại sao bcrypt
Mã hóa mật khẩu one-way, chống reverse. Cost 12: chậm hơn, khó brute-force.

### Tại sao RBAC helper
Tách kiểm tra role khỏi handler, giảm lặp code, fail-closed.

### Tại sao SQL parameterization
Tránh SQL injection.

### Tại sao transaction
Nhiệm vụ nghiệp vụ multi-step cần all-or-nothing (ví dụ PO creation, return, stocktake).

### Tại sao FOR UPDATE
Khóa row để chống race condition đọc-cập nhật.

### Tại sao ledger (inventory_transactions)
Audit mọi biến động kho,-trace, chống thao túng trực tiếp kho.

### Tại sao FK
Ràng buộc toàn vẹn reference.

### Tại sao status validation
Chống trạng thái không hợp lệ (ví dụ đơn bị hủy không thể duyệt).

### Tại sao idempotency (nếu có)
Chống ảnh hưởng khi client gửi lại request (ví dụ GRN nhận lại, order status same-state).

### Trade-off
- Token localStorage → dễ XSS → nếu frontend bị compromised token bị đánh cắp. Không HttpOnly cookie.
- Không refresh token → hết hạn phải login lại; tốt cho security nhưng trải nghiệm người dùng phức tạp.
- BCrypt cost 12 → chậm → tốt bảo mật, nhưng login chậm hơn; mitigaton dummy hash timing.

---

## I. Testing

### Test có trong source
- `backend/smoke_test_b2b.py`:
  - login org_manager 200 + trả organization + role + customer_id.
  - login sai password 401.

### Test đề xuất (không có trong source)
- login customer-login happy path.
- login customer sai password.
- me trả profile đúng.
- logout blacklist jti.
- token hết hạn bị 401.
- aloreward admin_required 403 nếu role khác.
- public path không cần token.
- rate limit login 5/phút (không kiểm tra thực tế trong source test, nhưng có rate limit decorator).

---

## J. Defense Questions

### Cơ bản

**Q1: Auth mechanism là gì?**
A: JWT HS256, token lưu localStorage. Source: app.py: auth_login trả access_token; before_request require_jwt verify.

**Q2: Mật khẩu lưu thế nào?**
A: bcrypt cost 12. Source: app.py: auth_login bcrypt.checkpw; schema.sql user.PasswordHash.

**Q3: Token hết hạn xử lý thế nào?**
A: verify_jwt_in_request throw → 401; frontend catch 401 → xóa token + reload. Source: app.py:145; App.js: authHeaders catch 401.

**Q4: User có 3 loại role?**
A: admin, org_manager, org_staff, customer. Source: app.py ORG_ROLES, ORG_ALL_ROLES, login claims.

**Q5: Token đenlisted khi nào?**
A: logout. Source: auth_logout insert token_blacklist; check_if_token_revoked đọc blacklist.

### Nghiệp vụ

**Q6: Login admin trả thêm gì?**
A: access_token, role, customer_id, organization_id, full_name, organization. Source: auth_login return.

**Q7: Tại sao login cần đợi organization?**
A: organization_id claim dùng cho B2B isolation. Source: auth_login query organizations khi có OrganizationID.

**Q8: Customer login khác admin login thế nào?**
A: customer-login dùng customer_id + role='customer'; trả customer record. Source: auth_customer_login.

**Q9: Me endpoint dùng để làm gì?**
A: Lấy profile đầy đủ (join organizations). Source: auth_me.

**Q10: Timing attack mitigation là gì?**
A: luôn bcrypt check với 1 hash (dù user không tồn tại dùng dummy hash) để chống đo thời gian. Source: auth_login DUMMY_BCRYPT_HASH.

### Code

**Q11: require_jwt chạy khi nào?**
A: @app.before_request cho mọi /api/* trừ public paths. Source: app.py:145.

**Q12: admin_required return gì khi không admin?**
A: 403. Source: admin_required.

**Q13: role_required failure return gì?**
A: 403. Source: role_required.

**Q14: Nếu token revoked thì sao?**
A: 401 do check_if_token_revoked trả True. Source: check_if_token_revoked.

**Q15: Lỗi DB trả gì?**
A: 500 "Database operation failed", không leak chi tiết. Source: handle_mysql_error.

### Phản biện / lỗi

**Q16: Nếu hacker lấy token thì sao?**
A: Token dùng được đến khi hết hạn hoặc logout+blacklist. Không có refresh token. Source: jwt, blacklist.

**Q17: Nếu database token_blacklist lỗi thì sao?**
A: check_if_token_revoked exception → True (fail-closed) → 401. Source: check_if_token_revoked except.

**Q18: Nếu người dùng nhiều device, logout(device1) có ảnh hưởng device2?**
A: token device1 khác jti → chỉ blacklist jti device1; 장치 khác không ảnh hưởng. Source: auth_logout insert jti + check_if_token_revoked jti.

**Q19: Tại sao không cache organization trong token?**
A: Token chỉ chứa organization_id; profile organization đọc từ DB mỗi lần cần (ví dụ login trả organization, nhưng me trả đầy đủ). Source: auth_login query organizations.

**Q20: Lỗi nào vẫn chưa xử lý?**
A: Không có refresh token, không có 2FA, không có rate limit me. Source: không tìm thấy.

---

## K. Kết luận module

Files inspected: backend/app.py, backend/schema.sql.
Functions inspected: auth_login, auth_me, auth_customer_login, auth_logout, require_jwt, check_if_token_revoked, admin_required, role_required, init_blacklist_table.
Lines referenced: app.py 45-67, 145-194, 380-493, 21 'JWT_DECODE_ALGORITHMS'.
Business flow verified: login, logout, me, bcrypt, blacklist, fail-closed middleware.
Tests found: smoke_test_b2b.py login org_manager, login sai password.
Unverified assumptions: customer-login frontend flow, refresh token, me role access.
Open questions: customer-login frontend flow, role DB constraint (org_staff/org_manager).
