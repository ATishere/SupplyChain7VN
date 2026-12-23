"""
Seed dữ liệu demo B2B cho SupplyChain7VN (schema v2).

Chạy:
    python seed_b2b_demo.py

Cách làm: chỉ tạo trực tiếp những gì API không tạo được (tài khoản admin đầu tiên), còn lại
đi qua CHÍNH Flask app bằng test client (tạo NCC, kho, sản phẩm, tổ chức, CPR, PR/PO/GRN,
đơn hàng, trả hàng, kiểm kê). Nhờ vậy mọi chứng từ, sổ kho, hóa đơn đều do cùng một đoạn
code nghiệp vụ sinh ra — seed không thể tạo dữ liệu mà app không tạo được.

Đặc điểm:
- Idempotent ở mức tổ chức: nếu tổ chức demo (theo mã số thuế) đã có thì không làm gì.
- Hai admin (admin, admin2) vì người tạo chứng từ không được tự duyệt.
- Không xóa dữ liệu hiện có, không reset mật khẩu.
- Mật khẩu KHÔNG hardcode (repo có thể công khai): lấy từ DEMO_PASSWORD / ADMIN_PASSWORD /
  ADMIN2_PASSWORD trong môi trường, nếu thiếu thì sinh ngẫu nhiên và in ra MỘT lần.
- Ghi dữ liệu thật vào DB đang trỏ tới (DB_* hoặc .env): đừng chạy nhầm trên production.
"""

import os
import secrets
import sys
from datetime import date, timedelta

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import bcrypt
from dotenv import load_dotenv

load_dotenv()

DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD") or secrets.token_urlsafe(12)
ADMIN2_PASSWORD = os.environ.get("ADMIN2_PASSWORD") or secrets.token_urlsafe(12)
ORG_TAX_CODE = "0301234567"

SUPPLIERS = [
    ("S001", "Công ty Cơ khí Hòa Phát", "0281110001", "TP. Hồ Chí Minh"),
    ("S002", "Công ty Động cơ Việt Nhật", "0281110002", "Bình Dương"),
    ("S004", "Công ty Điện tử Sao Mai", "0241110004", "Hà Nội"),
    ("S005", "Công ty Bao bì Tân Tiến", "0251110005", "Đồng Nai"),
]
WAREHOUSES = [
    ("W001", "Kho trung tâm TP.HCM", "TP. Hồ Chí Minh", 50000),
    ("W002", "Kho miền Bắc", "Hà Nội", 30000),
]
# (mã, tên, nhóm, đơn giá, NCC, đơn vị)
PRODUCTS = [
    ("P001", "Động cơ điện 3 pha 5HP", "Cơ khí", 12500000, "S002", "Cái"),
    ("P002", "Nguyên liệu nhựa PP", "Nguyên liệu", 35000, "S001", "Kg"),
    ("P003", "Thùng carton 5 lớp", "Bao bì", 14000, "S005", "Cái"),
    ("P004", "Bộ điều khiển PLC", "Điện tử", 1500000, "S004", "Bộ"),
    ("P005", "Thép tấm 3mm", "Nguyên liệu", 18500, "S001", "Kg"),
    ("P006", "Cảm biến nhiệt công nghiệp", "Điện tử", 420000, "S004", "Cái"),
]
OPENING_STOCK = [("P001", "W001", 20), ("P002", "W001", 400), ("P003", "W001", 800),
                 ("P004", "W002", 60), ("P005", "W002", 500), ("P006", "W002", 80)]


class Seeder:
    def __init__(self):
        import app as app_module
        app_module.limiter.enabled = False
        self.client = app_module.app.test_client()
        self.tokens = {}

    def login(self, who, username, password):
        r = self.client.post("/api/auth/login", json={"username": username, "password": password})
        if r.status_code != 200:
            raise RuntimeError(f"Đăng nhập {username} thất bại: {r.status_code} {r.get_json()}")
        self.tokens[who] = r.get_json()["access_token"]

    def call(self, who, method, path, ok=(200, 201), **kw):
        r = getattr(self.client, method)(path, headers={"Authorization": f"Bearer {self.tokens[who]}"}, **kw)
        if r.status_code not in ok:
            raise RuntimeError(f"{method.upper()} {path} -> {r.status_code}: {r.get_json()}")
        return r.get_json()


def ensure_admin(cur):
    cur.execute("SELECT id FROM app_user WHERE username='admin'")
    if cur.fetchone():
        return False
    pw_hash = bcrypt.hashpw(ADMIN_PASSWORD.encode(), bcrypt.gensalt(12)).decode()
    cur.execute(
        "INSERT INTO app_user (username, password_hash, account_type, role_code, full_name) "
        "VALUES ('admin', %s, 'internal', 'admin', 'Quản trị hệ thống')", (pw_hash,))
    return True


def main():
    from db import get_connection

    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code FROM customer WHERE tax_code=%s", (ORG_TAX_CODE,))
    existing = cur.fetchone()
    if existing:
        print(f"Tổ chức demo {existing['code']} đã tồn tại — bỏ qua seed (idempotent).")
        cur.close(); conn.close()
        return
    created_admin = ensure_admin(cur)
    conn.commit()
    cur.close(); conn.close()

    s = Seeder()
    if created_admin:
        s.login("admin", "admin", ADMIN_PASSWORD)
    else:
        pw = os.environ.get("ADMIN_PASSWORD")
        if not pw:
            raise SystemExit("Đã có user 'admin' từ trước: đặt ADMIN_PASSWORD để seed đăng nhập và tạo dữ liệu.")
        s.login("admin", "admin", pw)

    # Quản trị viên thứ hai: duyệt những chứng từ do 'admin' tạo (và ngược lại)
    r = s.call("admin", "post", "/api/admin/users", ok=(201, 409),
               json={"Username": "admin2", "Password": ADMIN2_PASSWORD, "FullName": "Người phê duyệt",
                     "Role": "admin"})
    created_admin2 = "Username" in r
    if not created_admin2 and not os.environ.get("ADMIN2_PASSWORD"):
        raise SystemExit("Đã có user 'admin2' từ trước: đặt ADMIN2_PASSWORD để seed đăng nhập.")
    s.login("approver", "admin2", ADMIN2_PASSWORD)

    print("Seeding B2B demo data (qua API)...")
    for code, name, phone, loc in SUPPLIERS:
        s.call("admin", "post", "/api/suppliers", ok=(201, 409),
               json={"SupplierID": code, "SupplierName": name, "ContactNumber": phone, "Location": loc})
    for code, name, loc, cap in WAREHOUSES:
        s.call("admin", "post", "/api/warehouses", ok=(201, 409),
               json={"WarehouseID": code, "WarehouseName": name, "Location": loc, "Capacity": cap})
    for code, name, cat, price, sup, unit in PRODUCTS:
        s.call("admin", "post", "/api/products", ok=(201, 409),
               json={"ProductID": code, "ProductName": name, "Category": cat, "UnitPrice": price,
                     "SupplierID": sup, "Unit": unit})
    for pid, wid, qty in OPENING_STOCK:
        s.call("admin", "post", "/api/inventory", ok=(201, 409),
               json={"ProductID": pid, "WarehouseID": wid, "QuantityAvailable": qty})
    print("  + danh mục: NCC, kho, sản phẩm, tồn đầu kỳ")

    org_code = s.call("admin", "post", "/api/organizations", json={
        "OrganizationName": "Công ty TNHH ABC", "TaxCode": ORG_TAX_CODE,
        "Address": "12 Lê Lợi, Quận 1, TP. Hồ Chí Minh", "Representative": "Nguyễn Văn An",
        "RepresentativePhone": "0912345678", "RepresentativeEmail": "contact@abc.vn"})["OrganizationID"]
    s.call("admin", "post", "/api/admin/users", json={
        "Username": "an.nguyen", "Password": DEMO_PASSWORD, "FullName": "Nguyễn Văn An",
        "Role": "org_manager", "CustomerID": org_code, "Position": "Giám đốc mua hàng"})
    s.login("manager", "an.nguyen", DEMO_PASSWORD)
    s.call("manager", "post", "/api/organizations/members",
           json={"Username": "binh.tran", "Password": DEMO_PASSWORD, "FullName": "Trần Thị Bình",
                 "Position": "Chuyên viên mua hàng"})
    s.login("staff", "binh.tran", DEMO_PASSWORD)
    print(f"  + tổ chức {org_code} và 2 tài khoản (an.nguyen, binh.tran)")

    # CPR: nhân viên lập Nháp -> manager duyệt nội bộ -> admin duyệt -> chuyển đơn
    cpr1 = s.call("staff", "post", "/api/customer-purchase-requests", json={
        "Items": [{"ProductID": "P001", "Quantity": 2}, {"ProductID": "P004", "Quantity": 5}],
        "Note": "Bổ sung thiết bị cho dây chuyền sản xuất số 2"})["CPRID"]
    s.call("manager", "patch", f"/api/customer-purchase-requests/{cpr1}/status", json={"Status": "Submitted"})
    cpr2 = s.call("manager", "post", "/api/customer-purchase-requests", json={
        "Items": [{"ProductID": "P002", "Quantity": 20}, {"ProductID": "P003", "Quantity": 100}],
        "Note": "Đơn hàng nguyên vật liệu và bao bì quý IV"})["CPRID"]
    s.call("admin", "patch", f"/api/customer-purchase-requests/{cpr2}/status", json={"Status": "Approved"})
    cpr3 = s.call("manager", "post", "/api/customer-purchase-requests", json={
        "Items": [{"ProductID": "P005", "Quantity": 50}, {"ProductID": "P006", "Quantity": 30}],
        "Note": "Nhu cầu thép và vật tư đóng gói"})["CPRID"]
    s.call("admin", "patch", f"/api/customer-purchase-requests/{cpr3}/status", json={"Status": "Approved"})
    order_pending = s.call("admin", "post", f"/api/customer-purchase-requests/{cpr3}/convert")["OrderIDs"][0]
    print(f"  + CPR {cpr1} (Submitted), {cpr2} (Approved), {cpr3} (Converted -> {order_pending} Pending)")

    # Một đơn đã hoàn tất để có dữ liệu trả hàng
    done = s.call("admin", "post", "/api/orders", json={
        "OrderDate": "2026-01-05", "ProductID": "P001", "Quantity": 2, "CustomerID": org_code,
        "PaymentMethod": "Chuyển khoản"})["OrderID"]
    s.call("approver", "patch", f"/api/orders/{done}/status", json={"Status": "Accepted"})
    s.call("admin", "patch", f"/api/orders/{done}/status", json={"Status": "Completed"})
    rtn_pending = s.call("manager", "post", "/api/returns", json={
        "OriginalOrderID": done, "Quantity": 1, "Reason": "Động cơ có tiếng ồn bất thường khi chạy thử"})["ReturnID"]
    rtn_done = s.call("manager", "post", "/api/returns", json={
        "OriginalOrderID": done, "Quantity": 1, "Reason": "Sai quy cách so với đơn đặt hàng"})["ReturnID"]
    s.call("admin", "patch", f"/api/returns/{rtn_done}/status", json={"Status": "Approved"})
    s.call("admin", "post", f"/api/returns/{rtn_done}/receive", json={})
    print(f"  + đơn {done} (Completed), trả hàng {rtn_pending} (Pending), {rtn_done} (Received)")

    # Mua hàng: PR -> PO -> nhận một phần; PO nhận đủ; PO đã gửi chờ giao
    pr1 = s.call("admin", "post", "/api/purchase-requisitions", json={
        "Items": [{"ProductID": "P001", "Quantity": 5}], "Reason": "Mua động cơ bổ sung", "WarehouseID": "W001"})["PRID"]
    s.call("approver", "patch", f"/api/purchase-requisitions/{pr1}/status", json={"Status": "Approved"})
    po1 = s.call("admin", "post", "/api/purchase-orders", json={"PRID": pr1, "SupplierID": "S002"})["POID"]
    s.call("admin", "post", f"/api/purchase-orders/{po1}/receipts",
           json={"Items": [{"ProductID": "P001", "QuantityReceived": 3}], "Notes": "Nhận đợt 1, còn 2 chiếc chờ giao"})
    po2 = s.call("admin", "post", "/api/purchase-orders", json={
        "SupplierID": "S005", "Items": [{"ProductID": "P003", "Quantity": 500}], "WarehouseID": "W001"})["POID"]
    s.call("admin", "patch", f"/api/purchase-orders/{po2}/receive")
    po3 = s.call("admin", "post", "/api/purchase-orders", json={
        "SupplierID": "S004", "Items": [{"ProductID": "P004", "Quantity": 30}], "WarehouseID": "W001"})["POID"]
    s.call("admin", "patch", f"/api/purchase-orders/{po3}/status", json={"Status": "Sent"})
    s.call("admin", "post", "/api/purchase-requisitions", json={
        "Items": [{"ProductID": "P004", "Quantity": 20}, {"ProductID": "P006", "Quantity": 10}],
        "Reason": "Thiết bị điện tử phục vụ bảo trì", "WarehouseID": "W002"})
    print(f"  + PR/PO/GRN: {po1} (nhận một phần), {po2} (đã nhận đủ), {po3} (đã gửi NCC)")

    # Lời hứa giao hàng: đơn Pending thiếu tồn, một PO đã gửi đủ bù, hai PO bị loại (quá hạn, chưa gửi)
    def day(offset):
        return (date.today() + timedelta(days=offset)).isoformat()

    s.call("admin", "post", "/api/products", ok=(201, 409), json={
        "ProductID": "P007", "ProductName": "Van điều khiển khí nén", "Category": "Cơ khí",
        "UnitPrice": 850000, "SupplierID": "S002", "Unit": "Cái"})
    s.call("admin", "post", "/api/inventory", ok=(201, 409),
           json={"ProductID": "P007", "WarehouseID": "W001", "QuantityAvailable": 5})

    def purchase(qty, expected, ordered, send):
        poid = s.call("admin", "post", "/api/purchase-orders", json={
            "SupplierID": "S002", "WarehouseID": "W001", "OrderDate": day(ordered), "ExpectedDate": day(expected),
            "Items": [{"ProductID": "P007", "Quantity": qty}]})["POID"]
        if send:
            s.call("admin", "patch", f"/api/purchase-orders/{poid}/status", json={"Status": "Sent"})
        return poid

    po_ok = purchase(50, 10, 0, True)
    po_late = purchase(20, -5, -20, True)
    po_draft = purchase(30, 7, 0, False)
    short = s.call("admin", "post", "/api/orders", json={
        "OrderDate": day(0), "RequestedDate": day(14), "ProductID": "P007", "Quantity": 40,
        "CustomerID": org_code, "PaymentMethod": "Chuyển khoản"})["OrderID"]
    promised = s.call("admin", "post", f"/api/orders/{short}/promise", json={})["PromisedDate"]
    print(f"  + lời hứa: đơn {short} (tồn 5/40) hứa {promised} nhờ {po_ok}; {po_late} quá hạn và "
          f"{po_draft} chưa gửi không được tính")

    # Kiểm kê kho miền Bắc, không lệch
    st = s.call("admin", "post", "/api/stocktake-sessions", json={"WarehouseID": "W002"})["SessionID"]
    detail = s.call("admin", "get", f"/api/stocktake-sessions/{st}")
    s.call("admin", "patch", f"/api/stocktake-sessions/{st}/items", json={"Items": [
        {"ProductID": i["ProductID"], "ActualQuantity": i["SystemQuantity"]} for i in detail["items"]]})
    s.call("admin", "patch", f"/api/stocktake-sessions/{st}/complete")
    print(f"  + kiểm kê {st} (Completed)")

    print("\nHoàn tất seed demo. Tài khoản:")
    print(f"  - an.nguyen / {DEMO_PASSWORD}  (org_manager, {org_code})")
    print(f"  - binh.tran / {DEMO_PASSWORD}  (org_staff, {org_code})")
    if created_admin2:
        print(f"  - admin2 / {ADMIN2_PASSWORD}  (admin)  [vừa tạo — ghi lại ngay]")
    if created_admin:
        print(f"  - admin / {ADMIN_PASSWORD}  (admin)  [vừa tạo — ghi lại ngay, sẽ không hiển thị lần nữa]")
    print("Mật khẩu chỉ có trong lần chạy này nếu không đặt DEMO_PASSWORD/ADMIN_PASSWORD/ADMIN2_PASSWORD; hãy đổi sau khi dùng.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"SEED FAILED: {exc}")
        sys.exit(1)
