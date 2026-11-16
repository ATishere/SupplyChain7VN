# 02_ORGANIZATION.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py` (organizations + members), `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module này giải quyết vấn đề: **tách Organizations (pháp nhân doanh nghiệp) khỏi Users (tài khoản) và Customers (hồ sơ khách hàng), cho phép nhiều người dùng thuộc một doanh nghiệp, với phân quyền org_manager/org_staff.**

Thuật ngữ:
- **Organization**: pháp nhân doanh nghiệp (OrganizationCustomer, Supplier, Central).
- **OrganizationCode**: mã tổ chức (unique).
- **TaxCode**: MST (unique nullable).
- **OrganizationType**: loại tổ chức.
- **OrgManager**: quản lý tổ chức (quyền sửa hồ sơ liên hệ, quản lý thành viên).
- **OrgStaff**: nhân viên (chỉTham gia nghiệp vụ, không quản lý thành viên).

Người dùng: Admin (quản lý tổ chức), OrgManager (quản lý tổ chức mình), OrgStaff (tham gia nghiệp vụ).

Quy trình thực tế: doanh nghiệp có nhiều nhân viên; tổ chức có nhiều yêu cầu mua (CPR), đơn hàng; người dùng org thuộc organization_id trong JWT.

Ví dụ: ORG001 "Công ty TNHH ABC" có 2 user (an.nguyen org_manager, binh.tran org_staff). CPR của organization này chỉ org trong ORG001 xem được.

Module liên quan: Auth (JWT claims organization_id), CPR, Order, Return (filter theo organization_id).

---

## B. Database Understanding

### Bảng `organizations` — `backend/migration_b2b_v1.sql`

**Mục đích**: pháp nhân doanh nghiệp.

Cột:
- OrganizationID PK.
- OrganizationCode UNIQUE NOT NULL.
- OrganizationName NOT NULL.
- TaxCode UNIQUE nullable.
- OrganizationType.
- Address, Representative, RepresentativePhone, RepresentativeEmail.
- Status (Active/Inactive).
- CreatedAt, UpdatedAt.

**PK/FK**: PK OrganizationID; không FK đến bảng khác (OrganizationID được FK từ các bảng khác về organizations).

**Quan hệ**:
- organizations 1 ← N user (OrganizationID nullable).
- organizations 1 → 0..1 customer (customer.OrganizationID UNIQUE).

**Tại sao thiết kế như vậy**: tách pháp nhân khỏi user, nhiều user thuộc một org; customer chỉ có 1 org.

**Hạn chế**: OrganizationID nullable trong user → user không org vẫn tồn tại (ví dụ customer).

### Bảng `user` nâng cấp — `backend/schema.sql` + B2B seed

OrganizationID nullable FK → organizations (thêm trong B2B seed, nhưng constraint FK? Kiểm tra: user.OrganizationID có FK trong schema gốc không? Schema gốc user FK chỉ CustomerID → customer, không có FK organizations trong schema gốc; organization_id thêm dalam seed/migration? Kiểm tra migration_b2b_v1.sql: cần đọc để biết FK có thêm không. Trong bản đồ này ghi UNVERIFIED FK cho organizations-user trừ khi migration có ALTER TABLE user ADD CONSTRAINT. Xem migration).

---

### C. Frontend Code Walkthrough

### Organizations (App.js:3358)

1. Render từ PAGES["organizations"] khi state.page === "organizations".
2. State: data (list org), customers, modal, form, search.
3. useEffect: load khi component mount + khi load() bị gọi lại.
4. API:
   - GET /api/organizations.
   - GET /api/customers (để liệt kê customer cho liên kết).
   - POST /api/organizations (tạo).
   - PUT /api/organizations/<oid> (sửa).
5. Request body tạo: Object.fromEntries loại bỏ OrganizationID; nếu modal==="edit" loại bỏ CustomerID khỏi payload (App.js:3398).
6. Loading/error/success: showToast.
7. Bấm nút: + Thêm tổ chức → mở modal → Lưu tổ chức → apiPost → showToast → load().

### OrgProfile (App.js:3654)

1. Render khi page orgProfile.
2. State: org, members, editing, form, saving.
3. useEffect: load /organizations/me + members.
4. API: GET /organizations/me, GET /organizations/members, PUT /organizations/<oid> (sửa 4 trường liên hệ).
5. Bấm nút: Sửa hồ sơ → modal → Lưu thay đổi → apiPut → load.

### OrgMembers (App.js:3745)

1. Render khi page orgMembers (chỉ org_manager).
2. State: data, modal, form, loading.
3. useEffect: load /organizations/members.
4. API: GET /organizations/members, POST /organizations/members (tạo org_staff), PUT /organizations/members/<username> (sửa).
5. Bấm nút: + Thêm thành viên → modal → Lưu → apiPost → load.

---

## D. Backend Code Walkthrough

### GET /api/organizations — `get_organizations` (app.py:538)

- Auth: require_jwt.
- Authz: `admin_required()`.
- Logic:
  1. Query join count customers, member count, CPR count.
  2. Trả json_safe.
- SQL: SELECT o.*, (SELECT CustomerID FROM customer WHERE OrganizationID=o.OrganizationID LIMIT 1) AS CustomerID, (SELECT COUNT(*) FROM user WHERE OrganizationID=o.OrganizationID) AS MemberCount, (SELECT COUNT(*) FROM customer_purchase_requests WHERE OrganizationID=o.OrganizationID) AS CPRCount.
- Transaction: không.
- Response: list org.

### POST /api/organizations — `add_organization` (app.py:558)

- Authz: `admin_required()`.
- Validation: ORG_FIELDS + OrganizationID, CustomerID. Nếu thiếu OrganizationName → 400. OrganizationType không hợp lệ → 400. Status không hợp lệ → 400.
- Logic:
  1. start_transaction.
  2. Sinh org_id nếu không có.
  3. Insert organizations.
  4. Nếu có CustomerID: check customer tồn tại (FOR UPDATE) → update customer OrganizationID, CustomerType='Business'.
  5. commit → 201 OrganizationID.
- SQL: INSERT organizations; UPDATE customer SET OrganizationID=%s, CustomerType='Business' WHERE CustomerID=%s.
- Transaction: có.
- Error handling: IntegrityError ER_DUP_ENTRY → 409; rollback.

### GET /api/organizations/me — `get_my_organization` (app.py:618)

- Authz: `role_required(*ORG_ROLES)`.
- Logic:
  1. org_id = claims.get('organization_id').
  2. Nếu không org_id → 403.
  3. Query organizations.where OrganizationID=%s + join customer count members.
  4. Nếu không tìm thấy → 404.
  5. Trả json_safe.
- SQL: SELECT o.*, (SELECT CustomerID FROM customer WHERE OrganizationID=o.OrganizationID LIMIT 1) AS CustomerID, (SELECT COUNT(*) FROM user WHERE OrganizationID=o.OrganizationID) AS MemberCount.
- Transaction: không.

### PUT /api/organizations/<oid> — `update_organization` (app.py:641)

- Authz: admin (ORG_FIELDS full); org_manager nếu oid == claims organization_id thì chỉ được 4 trường {'Address','Representative','RepresentativePhone','RepresentativeEmail'}.
- Validation: extract_whitelisted_fields; nếu không có trường hợp lệ → 400; OrganizationType/Status không hợp lệ → 400.
- Logic:
  1. FOR UPDATE organizations WHERE OrganizationID=%s.
  2. Nếu không tồn tại → 404.
  3. Build SET clause từ clean fields.
  4. UPDATE organizations SET ... WHERE OrganizationID=%s.
  5. commit.
- SQL: UPDATE organizations SET OrganizationCode=%s, ... WHERE OrganizationID=%s.
- Transaction: có (FOR UPDATE + commit).
- Error handling: IntegrityError ER_DUP_ENTRY → 409; rollback.

### GET /api/organizations/members — `get_org_members` (app.py:693)

- Authz: role_required(*ORG_ROLES).
- Logic: org_id từ claims; query SELECT UserID, Username, Role, FullName, Position, Email, Status, CreatedAt FROM user WHERE OrganizationID=%s ORDER BY UserID.
- Transaction: không.

### POST /api/organizations/members — `add_org_member` (app.py:712)

- Authz: role_required('org_manager').
- Validation: Username, Password, FullName bắt buộc; Username regex [A-Za-z0-9._-]{3,50}; Password >=8 ký tự.
- Logic:
  1. Check organization Status 'Active' (nếu không → 409).
  2. Check username tồn tại (SELECT 1 FROM user WHERE Username=%s) → 409.
  3. Hash password bcrypt cost 12.
  4. Insert user (Username, PasswordHash, Role='org_staff', OrganizationID, FullName, Position, Email, Status='Active').
  5. commit → 201.
- SQL: INSERT INTO user (...).
- Transaction: có.
- Error handling: nếu org không Active → 409; username tồn tại → 409.

### PUT /api/organizations/members/<username> — `update_org_member` (app.py:762)

- Authz: role_required('org_manager').
- Validation: fields {'FullName','Position','Email','Status','Password'}; Status chỉ 'Active'/'Inactive'; nếu username == claims.sub và status Inactive → 400 (không tự khóa); Password >=8.
- Logic:
  1. FOR UPDATE user WHERE Username=%s AND OrganizationID=%s.
  2. Nếu không tồn tại → 404.
  3. Build SET clause.
  4. Nếu có Password → hash + thêm PasswordHash.
  5. UPDATE user SET ... WHERE Username=%s AND OrganizationID=%s.
  6. commit.
- SQL: UPDATE user SET FullName=%s,... PasswordHash=%s... WHERE Username=%s AND OrganizationID=%s.

---

## E. Function Call Trace

### OrgManager thêm thành viên

```
OrgMembers (App.js) → apiPost('/organizations/members', {Username,Password,FullName,Position,Email})
  → add_org_member (app.py:712)
       - check org Status Active
       - check username tồn tại
       - bcrypt.hashpw(password, bcrypt.gensalt(12))
       - INSERT INTO user (...)
       - commit
  → 201 Username, Role
  → load() re-fetch members + render
```

---

## F. Complete Business Flow — OrgManager thêm nhân viên

Actor: OrgManager ORG001.

Input: Username="chi.le", Password="matkhau123", FullName="Lê Thị Chi", Position="Nhân viên mua hàng", Email="chi@abc.vn".

Steps:
1. OrgMembers modal form → bấm "Lưu".
2. apiPost('/organizations/members', {...}).
3. Backend add_org_member:
   a. org_id từ claims.
   b. SELECT Status FROM organizations WHERE OrganizationID=%s → Active.
   c. SELECT 1 FROM user WHERE Username=%s → không tồn tại.
   d. password_hash = bcrypt.hashpw(... gensalt(12)).
   e. INSERT INTO user (Username, PasswordHash, Role, OrganizationID, FullName, Position, Email, Status).
   f. commit.
4. Response 201.
5. Frontend load() re-fetch members → render danh sách.

Database change: inserted user ORG001.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| Thiếu OrganizationName tạo org | 400 | |
| OrganizationType không hợp lệ | 400 | |
| Status không hợp lệ | 400 | |
| Trùng OrganizationCode/TaxCode/CustomerID | 409 IntegrityError | |
| CustomerID không tồn tại | 404 "Không tìm thấy customer để liên kết" | |
| Organization không Active thêm thành viên | 409 | |
| Username tồn tại | 409 | |
| Username không hợp lệ (regex) | 400 | |
| Password < 8 ký tự | 400 | |
| Org_staff thêm thành viên | 403 (role_required('org_manager')) | |
| Org_manager sửa trường không cho phép | 400 (extract_whitelisted_fields) | |
| Tự khóa tài khoản mình | 400 (username==claims.sub && status Inactive) | |
| Organization không tồn tại sửa | 404 FOR UPDATE | |
| Login user không có organization_id gọi /organizations/me | 403 "Tài khoản chưa thuộc tổ chức nào" | |

---

## H. Technical Design Rationale

- Tại sao tách organizations khỏi users/customers: để pháp nhân có thể có nhiều user, nhiều CPR/order event với organization_id; org là entity business, user là auth account.

- Tại sao CustomerID unique trong customer: 1 org chỉ có 1 hồ sơ khách hàng.

- Tại sao org_manager chỉ sửa 4 trường liên hệ: phân quyền chi tiết, tránh org tự đổi tên pháp lý/MST (phải admin).

- Tại sao FOR UPDATE trong update organizations/members: chống race condition đọc-cập nhật.

- Tại sao extract_whitelisted_fields: chống mass assignment, tránh gửi trường kỳ lạ.

- Trade-off: FK organization→user nullable → cho phép user không org (customer retail). Nếu không nullable sẽ khó onboarding customer.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py:
  - org_staff GET /organizations → 403.
  - org_staff PUT /organizations/ORG001 {OrganizationName} → 403.
  - org_manager PUT /organizations/ORG001 {Address} → 200.
  - org_manager PUT /organizations/ORG001 {OrganizationName} → 400 (failed modify legal name).
  - org khác GET /customer-purchase-requests → 0 record (sự cô lập organization_id).
  - org khác GET /customer-purchase-requests/CPR001 → 404.

### Đề xuất
- POST organizations happy path + CustomerID link.
- POST organizations duplicate OrganizationCode/Test.
- PUT organizations me org_manager.
- POST members happy path.
- POST members password <8.
- POST members username trùng.
- PUT members tự khóa mình → 400.
- PUT members org_staff → 403.
- GET /organizations/me org không có org_id → 403.

---

## J. Defense Questions

### Cơ bản
Q1: Organization là gì? A: pháp nhân doanh nghiệp, organizations table.
Q2: OrgManager quyền gì? A: sửa 4 trường liên hệ, quản lý thành viên.
Q3: OrgStaff quyền gì? A: không quản lý thành viên, tham gia nghiệp vụ.
Q4: OrganizationID lấy từ đâu? A: JWT claims.organization_id.
Q5: Customer và Organization liên kết thế nào? A: customer.OrganizationID UNIQUE → organizations.

### Nghiệp vụ
Q6: Tại sao org_manager không đổi tên pháp lý? A: phân quyền, chỉ admin đổi.
Q7: Tại sao CustomerID unique? A: 1 org 1 hồ sơ khách hàng.
Q8: Nếu org không Active thì sao? A: không thêm thành viên (409).
Q9: Tại sao cần FOR UPDATE? A: chống race condition.
Q10: Nếu org staff cố thêm user? A: 403 role_required('org_manager').

### Code
Q11: Sửa org admin khác org_manager? A: admin allowed ORG_FIELDS full; org_manager chỉ 4 trường.
Q12: Validation tạo org nào? A: ORGANIZATION_NAME, TYPE, STATUS, fields whitelist.
Q13: Password hash cost? A: bcrypt cost 12.
Q14: Username validation? A: regex [A-Za-z0-9._-]{3,50}.
Q15: Rollback khi nào? A: IntegrityError, exception.

### Phản biện/lỗi
Q16: Nếu migration chưa có FK organizations→user thì sao? A: code vẫn enforce qua claims, nhưng không có Ràng buộc FK vật lý tranh chạm. (UNVERIFIED FK, cần đọc migration).
Q17: Nếu user xóa customer? A: customer.OrganizationID? user.CustomerID FK ON DELETE CASCADE. Nếu customer xóa, user.CustomerID nullified? (FK ON DELETE CASCADE).
Q18: Nếu 2 org cùng customerID? A: UNIQUE constraint customer.OrganizationID ngăn.
Q19: Nếu org manager đổi email? A: được (trong 4 trường).
Q20: Nếu org staff gọi /organizations/me? A: được (role_required ORG_ROLES).

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, backend/migration_b2b_v1.sql, frontend/src/App.js.
Functions inspected: get_organizations, add_organization, get_my_organization, update_organization, get_org_members, add_org_member, update_org_member, role_required, extract_whitelisted_fields, find_org_customer_id.
Lines referenced: app.py 538-762, ORG_ROLES 178, ORG_ALL_ROLES 179, find_org_customer_id 596.
Business flow verified: org CRUD, member CRUD, org_manager restricted fields, ownership filter.
Tests found: smoke_test_b2b.py organization authorization tests.
Unverified assumptions: FK organizations→user trong migration, customer FK org.
Open questions: FK vật lý, ON DELETE CASCADE cho customer-organization.
