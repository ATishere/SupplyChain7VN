"""
Kiểm thử TÍCH HỢP API Flask trên DB v2 THẬT (MariaDB/MySQL): đi qua toàn bộ vòng đời nghiệp vụ
bằng test client rồi đối chiếu các view "thanh tra" của schema.

Chạy: bash db_v2/tests/run_api_check.sh   (dựng container, nạp schema_v2.sql, chạy file này)
Không có SC7_TEST_DB_HOST => bỏ qua toàn bộ. Phải chạy TÁCH khỏi `backend/tests` (bộ đó vá
get_connection bằng FakeDB), vì vậy run_api_check.sh chỉ chạy đúng file này.
Chỉ dùng trên DB THỬ: file này GHI dữ liệu và không dọn lại.
"""
import os
import secrets
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("SC7_TEST_DB_HOST"),
    reason="Đặt SC7_TEST_DB_HOST/PORT/USER/PASSWORD để chạy test API trên DB thật",
)

if os.environ.get("SC7_TEST_DB_HOST"):
    # Phải đặt TRƯỚC khi import app (app đọc env lúc import)
    os.environ.update({
        "JWT_SECRET_KEY": "api-test-secret-key-api-test-secret-key-0123456789",
        "DB_HOST": os.environ["SC7_TEST_DB_HOST"],
        "DB_PORT": os.environ.get("SC7_TEST_DB_PORT", "3306"),
        "DB_USER": os.environ.get("SC7_TEST_DB_USER", "root"),
        "DB_PASSWORD": os.environ.get("SC7_TEST_DB_PASSWORD", ""),
        "DB_NAME": "supplychain7vn",
        "DB_SSL_DISABLED": os.environ.get("SC7_TEST_SSL_DISABLED", "1"),
        "CORS_ORIGINS": "http://localhost:3000",
    })
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import bcrypt  # noqa: E402

ADMIN_PW = "Adm1n-" + secrets.token_hex(6)       # mật khẩu ngẫu nhiên, chỉ sống trong lần chạy test
ORG_PW = "Org1-" + secrets.token_hex(6)


@pytest.fixture(scope="module")
def env():
    import app as app_module
    from db import get_connection
    app_module.limiter.enabled = False
    app_module.app.config["TESTING"] = True

    conn = get_connection()
    cur = conn.cursor()
    hash_admin = bcrypt.hashpw(ADMIN_PW.encode(), bcrypt.gensalt(4)).decode()
    hash_org = bcrypt.hashpw(ORG_PW.encode(), bcrypt.gensalt(4)).decode()
    cur.execute("INSERT INTO app_user (username, password_hash, account_type, role_code, full_name) "
                "VALUES ('admin', %s, 'internal', 'admin', 'Quản trị')", (hash_admin,))
    cur.execute("INSERT INTO app_user (username, password_hash, account_type, role_code, full_name) "
                "VALUES ('boss', %s, 'internal', 'admin', 'Người duyệt')", (hash_admin,))
    cur.execute("INSERT INTO customer (code, name, customer_type, tax_code, address, phone, status) "
                "VALUES ('ORG-T1', 'Công ty Thử Nghiệm', 'Business', '0101010101', 'Hà Nội', '0900000001', 'Active')")
    org_pk = cur.lastrowid
    cur.execute("INSERT INTO app_user (username, password_hash, account_type, role_code, customer_id, full_name) "
                "VALUES ('org.manager', %s, 'customer', 'org_manager', %s, 'Quản lý tổ chức')", (hash_org, org_pk))
    conn.commit()
    cur.close()
    conn.close()
    return {"client": app_module.app.test_client(), "state": {}, "get_connection": get_connection}


def sql(env, query, params=()):
    conn = env["get_connection"]()
    cur = conn.cursor(dictionary=True)
    cur.execute(query, params)
    rows = cur.fetchall()
    conn.commit()
    cur.close()
    conn.close()
    return rows


def login(env, username, password):
    r = env["client"].post("/api/auth/login", json={"username": username, "password": password})
    return r


def hdr(env, who):
    return {"Authorization": f"Bearer {env['state'][who]}"}


def call(env, who, method, path, **kw):
    return getattr(env["client"], method)(path, headers=hdr(env, who), **kw)


# ── 1. Đăng nhập ───────────────────────────────────────────────────────────
def test_login_flows(env):
    assert login(env, "admin", "sai-mat-khau").status_code == 401
    assert login(env, "khong.ton.tai", "x").status_code == 401
    r = login(env, "admin", ADMIN_PW)
    assert r.status_code == 200 and r.get_json()["role"] == "admin"
    env["state"]["admin"] = r.get_json()["access_token"]
    env["state"]["boss"] = login(env, "boss", ADMIN_PW).get_json()["access_token"]
    r = login(env, "org.manager", ORG_PW)
    assert r.status_code == 200
    body = r.get_json()
    assert body["organization_id"] == "ORG-T1" and body["organization"]["OrganizationName"] == "Công ty Thử Nghiệm"
    env["state"]["org"] = body["access_token"]
    me = call(env, "org", "get", "/api/auth/me").get_json()
    assert me["Role"] == "org_manager" and me["OrganizationID"] == "ORG-T1"
    assert env["client"].get("/api/products").status_code == 401        # không token => chặn


# ── 2. Danh mục + kho ──────────────────────────────────────────────────────
def test_master_data_and_inventory(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    assert c("post", "/api/suppliers", json={"SupplierID": "S-T1", "SupplierName": "NCC Thử", "ContactNumber": "0911",
                                             "Location": "HCM", "Email": "ncc@example.test", "Rating": 4}).status_code == 201
    assert c("post", "/api/warehouses", json={"WarehouseID": "W-T1", "WarehouseName": "Kho 1", "Location": "HN",
                                              "Capacity": 1000}).status_code == 201
    assert c("post", "/api/warehouses", json={"WarehouseID": "W-T2", "WarehouseName": "Kho 2", "Location": "ĐN",
                                              "Capacity": 500}).status_code == 201
    r = c("post", "/api/products", json={"ProductID": "P-T1", "ProductName": "Sản phẩm 1", "Category": "Điện tử",
                                         "UnitPrice": 100000, "SupplierID": "S-T1", "Unit": "Cái"})
    assert r.status_code == 201
    assert c("post", "/api/products", json={"ProductID": "P-T2", "ProductName": "Sản phẩm 2", "Category": "Điện tử",
                                            "UnitPrice": 50000, "SupplierID": "S-T1"}).status_code == 201
    products = {p["ProductID"]: p for p in c("get", "/api/products").get_json()}
    assert products["P-T1"]["SupplierID"] == "S-T1" and products["P-T1"]["Category"] == "Điện tử"
    assert float(products["P-T1"]["UnitPrice"]) == 100000.0
    # trùng mã => 4xx, không phải 500
    assert c("post", "/api/suppliers", json={"SupplierID": "S-T1", "SupplierName": "x", "ContactNumber": "1",
                                             "Location": "y"}).status_code in (400, 409)
    # tồn đầu kỳ qua API => có dòng OpeningBalance trong sổ kho
    r = c("post", "/api/inventory", json={"ProductID": "P-T1", "WarehouseID": "W-T1", "QuantityAvailable": 10})
    assert r.status_code == 201
    inv_id = r.get_json()["InventoryID"]
    assert c("post", "/api/inventory", json={"ProductID": "P-T1", "WarehouseID": "W-T1"}).status_code == 409
    # điều chỉnh thủ công qua API => ManualAdjustment
    r = c("post", "/api/inventory/adjust", json={"InventoryID": inv_id, "NewQuantity": 4, "Reason": "Kiểm kê"})
    assert r.status_code == 200 and r.get_json()["OldQuantity"] == 10
    assert c("post", "/api/inventory/adjust", json={"InventoryID": inv_id, "NewQuantity": 5, "Reason": "bậy"}).status_code == 400
    assert c("post", "/api/inventory/adjust", json={"InventoryID": inv_id, "NewQuantity": -1, "Reason": "Kiểm kê"}).status_code == 400
    # khách/tổ chức không được ghi danh mục
    assert call(env, "org", "post", "/api/products", json={}).status_code == 403
    tx = c("get", "/api/inventory/transactions?product_id=P-T1").get_json()
    assert {t["TransactionType"] for t in tx} == {"OpeningBalance", "ManualAdjustment"}
    # đưa tồn về 0 để các bước sau bắt đầu từ trạng thái rõ ràng
    assert c("post", "/api/inventory/adjust", json={"InventoryID": inv_id, "NewQuantity": 0, "Reason": "Kiểm kê"}).status_code == 200
    env["state"]["inv_id"] = inv_id


# ── 3. Mua hàng: PR -> PO -> GRN (nhận từng phần) ─────────────────────────
def test_procurement_cycle(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    r = c("post", "/api/purchase-requisitions", json={"Items": [{"ProductID": "P-T1", "Quantity": 30},
                                                                {"ProductID": "P-T2", "Quantity": 20}],
                                                      "Reason": "Bổ sung kho", "WarehouseID": "W-T1"})
    assert r.status_code == 201, r.get_json()
    prid = r.get_json()["PRID"]
    assert c("post", "/api/purchase-orders", json={"PRID": prid, "SupplierID": "S-T1"}).status_code == 409   # chưa duyệt
    assert c("patch", f"/api/purchase-requisitions/{prid}/status", json={"Status": "Approved"}).status_code == 403   # tự duyệt
    assert call(env, "boss", "patch", f"/api/purchase-requisitions/{prid}/status",
                json={"Status": "Approved"}).status_code == 200
    r = c("post", "/api/purchase-orders", json={"PRID": prid, "SupplierID": "S-T1", "ShippingFee": 15000,
                                                "ExpectedDate": "2099-01-01"})
    assert r.status_code == 201, r.get_json()
    poid = r.get_json()["POID"]
    # 30*100000 + 20*50000 = 4.000.000 ; VAT 10% = 400.000 ; ship 15.000
    assert r.get_json()["TotalAmount"] == 4000000.0 and r.get_json()["GrandTotal"] == 4415000.0
    assert c("post", "/api/purchase-orders", json={"PRID": prid, "SupplierID": "S-T1"}).status_code == 409   # đã có PO
    env["state"]["poid"] = poid

    # nhận từng phần: P-T1 x 10
    r = c("post", f"/api/purchase-orders/{poid}/receipts", json={"Items": [{"ProductID": "P-T1", "QuantityReceived": 10}]})
    assert r.status_code == 201 and r.get_json()["Status"] == "Partially_Received"
    assert c("post", f"/api/purchase-orders/{poid}/receipts",
             json={"Items": [{"ProductID": "P-T1", "QuantityReceived": 999}]}).status_code == 400   # vượt phần còn lại
    # phiếu bị từ chối không làm đổi PO: vẫn đã nhận 10 và chỉ có một phiếu nhận
    po_mid = next(p for p in c("get", "/api/purchase-orders").get_json() if p["POID"] == poid)
    assert po_mid["Status"] == "Partially_Received" and po_mid["ReceivedQuantity"] == 10
    assert len(c("get", f"/api/purchase-orders/{poid}/receipts").get_json()) == 1
    # nhận nốt bằng endpoint cũ
    r = c("patch", f"/api/purchase-orders/{poid}/receive")
    assert r.status_code == 200, r.get_json()
    po = next(p for p in c("get", "/api/purchase-orders").get_json() if p["POID"] == poid)
    assert po["Status"] == "Received" and po["ReceivedQuantity"] == 50 and po["ItemCount"] == 2
    assert [i["ReceivedQuantity"] for i in po["Items"]] == [30, 20]
    assert c("patch", f"/api/purchase-orders/{poid}/receive").get_json()["message"].startswith("Đơn mua hàng đã")
    assert c("patch", f"/api/purchase-orders/{poid}/status", json={"Status": "Cancelled"}).status_code == 409
    receipts = c("get", f"/api/purchase-orders/{poid}/receipts").get_json()
    assert len(receipts) == 2 and sum(i["QuantityReceived"] for r_ in receipts for i in r_["Items"]) == 50
    inv = {(i["ProductID"], i["WarehouseID"]): i["QuantityAvailable"] for i in c("get", "/api/inventory").get_json()}
    assert inv[("P-T1", "W-T1")] == 30 and inv[("P-T2", "W-T1")] == 20

    # PO hủy được khi chưa nhập; PO "Sent" hiển thị đúng
    r = c("post", "/api/purchase-orders", json={"SupplierID": "S-T1", "Items": [{"ProductID": "P-T2", "Quantity": 5}]})
    po2 = r.get_json()["POID"]
    assert c("patch", f"/api/purchase-orders/{po2}/status", json={"Status": "Sent"}).status_code == 200
    assert next(p for p in c("get", "/api/purchase-orders").get_json() if p["POID"] == po2)["Status"] == "Sent"
    assert c("patch", f"/api/purchase-orders/{po2}/status", json={"Status": "Cancelled"}).status_code == 200


# ── 4. Bán hàng B2B: CPR -> đơn -> xuất kho + hóa đơn -> hoàn tất -> trả hàng ──
def sellable(env):
    """Tồn còn bán được (on_hand - reserved) theo sản phẩm: duyệt đơn chỉ GIỮ hàng."""
    rows = call(env, "admin", "get", "/api/inventory").get_json()
    return {i["ProductID"]: i["AvailableToSell"] for i in rows}


def test_sales_cycle(env):
    org = lambda m, p, **kw: call(env, "org", m, p, **kw)
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    r = org("post", "/api/customer-purchase-requests",
            json={"Items": [{"ProductID": "P-T1", "Quantity": 12}, {"ProductID": "P-T2", "Quantity": 5}], "Note": "Đợt 1"})
    assert r.status_code == 201, r.get_json()
    cpr = r.get_json()["CPRID"]
    assert r.get_json()["Status"] == "Submitted" and r.get_json()["TotalEstimated"] == 1450000.0
    assert org("post", "/api/orders", json={"OrderDate": "2026-01-01", "ProductID": "P-T1"}).status_code == 403
    assert c("post", f"/api/customer-purchase-requests/{cpr}/convert").status_code == 409        # chưa duyệt
    assert org("patch", f"/api/customer-purchase-requests/{cpr}/status", json={"Status": "Approved"}).status_code == 403
    assert c("patch", f"/api/customer-purchase-requests/{cpr}/status", json={"Status": "Approved"}).status_code == 200
    r = c("post", f"/api/customer-purchase-requests/{cpr}/convert")
    assert r.status_code == 201, r.get_json()
    order = r.get_json()["OrderIDs"][0]
    assert c("post", f"/api/customer-purchase-requests/{cpr}/convert").status_code == 409        # không chuyển hai lần
    detail = org("get", f"/api/customer-purchase-requests/{cpr}").get_json()
    assert detail["Status"] == "Converted" and detail["ConvertedOrders"][0]["OrderID"] == order and len(detail["Items"]) == 2

    # tổ chức chỉ thấy đơn của mình; bảng giá chốt trong đơn: 12*100000 + 5*50000 = 1.450.000, VAT 145.000
    mine = org("get", "/api/orders").get_json()
    assert [o["OrderID"] for o in mine] == [order] and float(mine[0]["Bill"]) == 1450000.0
    assert float(mine[0]["VatAmount"]) == 145000.0 and mine[0]["ItemCount"] == 2

    # tồn kho: P-T1=30, P-T2=20. Duyệt đơn -> trừ kho, lập phiếu xuất + hóa đơn
    assert org("patch", f"/api/orders/{order}/status", json={"Status": "Accepted"}).status_code == 403
    assert c("patch", f"/api/orders/{order}/status", json={"Status": "Accepted"}).status_code == 403      # admin tự chuyển đơn
    r = call(env, "boss", "patch", f"/api/orders/{order}/status", json={"Status": "Accepted"})
    assert r.status_code == 200, r.get_json()
    assert sellable(env) == {"P-T1": 18, "P-T2": 15}
    on_hand = {i["ProductID"]: i["QuantityAvailable"] for i in c("get", "/api/inventory").get_json()}
    assert on_hand == {"P-T1": 30, "P-T2": 20}          # chưa trừ kho cho tới khi Completed
    o = org("get", "/api/orders").get_json()[0]
    assert o["Status"] == "Accepted" and o["InvoiceNumber"]
    ship = sql(env, "SELECT COUNT(*) n FROM sales_shipment s JOIN sales_order o ON o.id=s.order_id WHERE o.code=%s", (order,))
    assert ship[0]["n"] == 0                               # phiếu xuất lập lúc Completed

    # đơn thứ hai vượt tồn -> 409 và không đổi gì
    r = c("post", "/api/orders", json={"OrderDate": "2026-01-02", "ProductID": "P-T1", "Quantity": 500,
                                       "CustomerID": "ORG-T1", "PaymentMethod": "Chuyển khoản"})
    assert r.status_code == 201
    big = r.get_json()["OrderID"]
    status_of_big = lambda: next(o["Status"] for o in c("get", "/api/orders").get_json() if o["OrderID"] == big)
    before = status_of_big()
    assert call(env, "boss", "patch", f"/api/orders/{big}/status", json={"Status": "Accepted"}).status_code == 409
    assert sellable(env) == {"P-T1": 18, "P-T2": 15}
    assert status_of_big() == before != "Accepted"           # duyệt bị từ chối: trạng thái đơn không đổi
    assert c("delete", f"/api/orders/{big}").status_code == 200

    # hủy đơn đã duyệt (admin) -> hoàn kho + hủy hóa đơn; khách không được hủy đơn đã duyệt
    r = c("post", "/api/orders", json={"OrderDate": "2026-01-03", "ProductID": "P-T2", "Quantity": 4, "CustomerID": "ORG-T1"})
    cancel_me = r.get_json()["OrderID"]
    assert call(env, "boss", "patch", f"/api/orders/{cancel_me}/status", json={"Status": "Accepted"}).status_code == 200
    assert sellable(env)["P-T2"] == 11
    assert org("patch", f"/api/orders/{cancel_me}/status", json={"Status": "Cancelled"}).status_code == 403
    assert c("patch", f"/api/orders/{cancel_me}/status", json={"Status": "Cancelled"}).status_code == 200
    assert sellable(env)["P-T2"] == 15
    assert sql(env, "SELECT i.status s FROM sales_invoice i JOIN sales_order o ON o.id=i.order_id WHERE o.code=%s",
               (cancel_me,))[0]["s"] == "Cancelled"
    assert c("patch", f"/api/orders/{cancel_me}/status", json={"Status": "Accepted"}).status_code == 409   # trạng thái cuối

    # hoàn tất -> trả hàng
    assert c("patch", f"/api/orders/{order}/status", json={"Status": "Completed"}).status_code == 200
    assert sql(env, "SELECT COUNT(*) n FROM sales_shipment s JOIN sales_order o ON o.id=s.order_id WHERE o.code=%s",
               (order,))[0]["n"] == 1
    assert sellable(env) == {"P-T1": 18, "P-T2": 15}
    r = org("post", "/api/returns", json={"OriginalOrderID": order, "Quantity": 2, "Reason": "Lỗi"})
    assert r.status_code == 400 and "ProductID" in r.get_json()["error"]               # đơn 2 dòng cần chỉ rõ sản phẩm
    r = org("post", "/api/returns", json={"OriginalOrderID": order, "ProductID": "P-T1", "Quantity": 2, "Reason": "Lỗi"})
    assert r.status_code == 201, r.get_json()
    rid = r.get_json()["ReturnID"]
    assert org("post", "/api/returns", json={"OriginalOrderID": order, "ProductID": "P-T1", "Quantity": 11,
                                             "Reason": "x"}).status_code == 409          # 2 + 11 > 12
    r = c("patch", f"/api/returns/{rid}/status", json={"Status": "Approved"})
    # hoàn theo tổng thanh toán: 2/12 * (1.200.000 + 120.000) = 220.000
    assert r.status_code == 200 and r.get_json()["RefundAmount"] == 220000.0
    r = c("post", f"/api/returns/{rid}/receive", json={})
    assert r.status_code == 200 and r.get_json()["NewQuantity"] == 20, r.get_json()
    ret = org("get", "/api/returns").get_json()[0]
    assert ret["Status"] == "Received" and ret["RefundStatus"] == "Pending" and ret["CustomerID"] == "ORG-T1"
    env["state"]["order"] = order


# ── 5. Kiểm kê, điều chỉnh ─────────────────────────────────────────────────
def test_stocktake(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    r = c("post", "/api/stocktake-sessions", json={"WarehouseID": "W-T1"})
    assert r.status_code == 201 and r.get_json()["ItemCount"] == 2
    sid = r.get_json()["SessionID"]
    assert c("patch", f"/api/stocktake-sessions/{sid}/items",
             json={"Items": [{"ProductID": "P-T1", "ActualQuantity": 17}]}).status_code == 200
    assert c("patch", f"/api/stocktake-sessions/{sid}/items",
             json={"Items": [{"ProductID": "NOPE", "ActualQuantity": 1}]}).status_code == 400
    detail = c("get", f"/api/stocktake-sessions/{sid}").get_json()
    item = next(i for i in detail["items"] if i["ProductID"] == "P-T1")
    assert item["SystemQuantity"] == 20 and item["ActualQuantity"] == 17 and item["Difference"] == -3
    r = c("patch", f"/api/stocktake-sessions/{sid}/complete")
    assert r.status_code == 200 and r.get_json()["AdjustedCount"] == 1
    assert c("patch", f"/api/stocktake-sessions/{sid}/items", json={"Items": []}).status_code in (400, 409)
    inv = {i["ProductID"]: i["QuantityAvailable"] for i in c("get", "/api/inventory").get_json()}
    assert inv["P-T1"] == 17


# ── 6. Tổ chức, thành viên, đổi mật khẩu, dashboard, audit ───────────────────
def test_org_members_password_dashboards_audit(env):
    org = lambda m, p, **kw: call(env, "org", m, p, **kw)
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    staff_pw = "Staff-" + secrets.token_hex(6)
    r = org("post", "/api/organizations/members", json={"Username": "org.staff", "Password": staff_pw,
                                                         "FullName": "Nhân viên"})
    assert r.status_code == 201, r.get_json()
    members = org("get", "/api/organizations/members").get_json()
    assert {m["Username"] for m in members} == {"org.manager", "org.staff"}
    staff = login(env, "org.staff", staff_pw).get_json()
    env["state"]["staff"] = staff["access_token"]
    # nhân viên tạo yêu cầu => Draft; quản lý duyệt nội bộ => Submitted
    r = call(env, "staff", "post", "/api/customer-purchase-requests", json={"ProductID": "P-T1", "Quantity": 1})
    assert r.get_json()["Status"] == "Draft"
    cpr = r.get_json()["CPRID"]
    assert call(env, "staff", "patch", f"/api/customer-purchase-requests/{cpr}/status", json={"Status": "Submitted"}).status_code == 403
    assert org("patch", f"/api/customer-purchase-requests/{cpr}/status", json={"Status": "Submitted"}).status_code == 200
    # khóa nhân viên => token cũ bị chặn ngay
    assert org("put", "/api/organizations/members/org.staff", json={"Status": "Inactive"}).status_code == 200
    assert call(env, "staff", "get", "/api/orders").status_code == 401

    # đổi mật khẩu => token hiện tại hết hiệu lực
    new_pw = "New-" + secrets.token_hex(6)
    r = org("post", "/api/auth/change-password", json={"current_password": ORG_PW, "new_password": new_pw})
    assert r.status_code == 200, r.get_json()
    assert org("get", "/api/orders").status_code == 401
    assert login(env, "org.manager", ORG_PW).status_code == 401
    assert login(env, "org.manager", new_pw).status_code == 200

    # logout thu hồi token
    tok = login(env, "admin", ADMIN_PW).get_json()["access_token"]
    env["state"]["admin2"] = tok
    assert call(env, "admin2", "post", "/api/auth/logout").status_code == 200
    assert call(env, "admin2", "get", "/api/products").status_code == 401

    # dashboard + danh sách còn lại
    s = c("get", "/api/dashboard/summary").get_json()
    assert s["totals"]["ProductCount"] == 2 and s["totals"]["OrganizationCount"] >= 1
    assert s["totals"]["InventoryUnits"] == 17 + 15 and s["ordersByStatus"]["Completed"] == 1
    new_tok = login(env, "org.manager", new_pw).get_json()["access_token"]
    env["state"]["org"] = new_tok
    d = org("get", "/api/dashboard/org").get_json()
    assert d["totals"]["TotalOrders"] == 1 and d["totals"]["MemberCount"] == 1
    assert len(c("get", "/api/organizations").get_json()) == 1
    assert c("get", "/api/customers").status_code == 200
    assert org("get", "/api/customers").status_code == 403
    # audit_log ghi đủ sự kiện chính, gắn đúng tổ chức
    actions = {a["Action"] for a in c("get", "/api/audit-logs?limit=500").get_json()}
    assert {"LOGIN_OK", "LOGIN_FAILED", "ORDER_STATUS_CHANGED", "GRN_POSTED", "RETURN_RECEIVED",
            "STOCKTAKE_COMPLETED", "PASSWORD_CHANGED", "LOGOUT"} <= actions


# ── 7. Đối soát cuối cùng bằng các view thanh tra của schema ──────────────────
def test_database_invariants_after_workflows(env):
    assert sql(env, "SELECT * FROM v_stock_reconciliation WHERE drift <> 0") == []     # số dư == tổng sổ kho
    assert sql(env, "SELECT * FROM v_over_received") == []
    assert sql(env, "SELECT * FROM v_over_returned") == []
    assert sql(env, "SELECT * FROM v_over_shipped") == []
    # hóa đơn chốt đúng bằng tổng đơn tại thời điểm duyệt
    bad = sql(env, """SELECT i.invoice_no FROM sales_invoice i JOIN v_sales_order_total t ON t.order_id=i.order_id
                      WHERE i.status='Issued' AND i.grand_total <> t.grand_total""")
    assert bad == []
    # mọi dòng sổ kho tham chiếu một chứng từ có thật
    orphan = sql(env, """SELECT m.id FROM stock_movement m WHERE m.reference_type='GoodsReceipt'
                         AND NOT EXISTS (SELECT 1 FROM goods_receipt g WHERE g.id=m.reference_id)""")
    assert orphan == []


# ── 8. Hồi quy giai đoạn 0 (K01, K02, K05, K06) ──────────────────────────────
@pytest.mark.parametrize("threads,rounds", [(2, 20), (5, 15)])
def test_concurrent_document_creation(env, threads, rounds):
    def order():
        return env["client"].application.test_client().post(
            "/api/orders", headers=hdr(env, "admin"),
            json={"OrderDate": "2026-02-01", "ProductID": "P-T1", "Quantity": 1, "CustomerID": "ORG-T1"})

    def cpr():
        return env["client"].application.test_client().post(
            "/api/customer-purchase-requests", headers=hdr(env, "org"),
            json={"Items": [{"ProductID": "P-T1", "Quantity": 1}]})

    for make, key in ((order, "OrderID"), (cpr, "CPRID")):
        codes, failures = [], []
        for _ in range(rounds):
            barrier = threading.Barrier(threads)

            def run():
                barrier.wait()
                r = make()
                if r.status_code == 201:
                    codes.append(r.get_json()[key])
                else:
                    failures.append((r.status_code, r.get_json()))

            workers = [threading.Thread(target=run) for _ in range(threads)]
            for w in workers:
                w.start()
            for w in workers:
                w.join()
        print(f"{key}: {threads} luồng x {rounds} vòng, {len(codes)} thành công, {len(failures)} lỗi")
        assert failures == []
        assert len(set(codes)) == threads * rounds


def test_client_document_codes_rejected(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    order = {"OrderDate": "2026-02-02", "ProductID": "P-T1", "CustomerID": "ORG-T1"}
    assert c("post", "/api/orders", json={**order, "OrderID": "ord-2099-000001"}).status_code == 400
    assert c("post", "/api/organizations",
             json={"OrganizationName": "X", "OrganizationID": "ORG-2099-000001"}).status_code == 400
    assert c("post", "/api/customers", json={"CustomerID": "ORG-2099-000002", "CustomerName": "X",
                                             "ContactNumber": "1", "Address": "a"}).status_code == 400
    assert c("post", "/api/orders", json={**order, "OrderID": "MANUAL-1"}).status_code == 400
    assert c("post", "/api/organizations",
             json={"OrganizationName": "X", "OrganizationID": "ORG-MINE"}).status_code == 400


def test_stocktake_keeps_movements_after_counting(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    assert c("post", "/api/warehouses", json={"WarehouseID": "W-K5", "WarehouseName": "Kho K5", "Location": "HN",
                                              "Capacity": 100}).status_code == 201
    inv = {}
    for pid in ("P-T1", "P-T2"):
        r = c("post", "/api/inventory", json={"ProductID": pid, "WarehouseID": "W-K5", "QuantityAvailable": 10})
        assert r.status_code == 201
        inv[pid] = r.get_json()["InventoryID"]

    def on_hand(pid):
        return next(i["QuantityAvailable"] for i in c("get", "/api/inventory").get_json()
                    if i["ProductID"] == pid and i["WarehouseID"] == "W-K5")

    def set_stock(pid, qty):
        assert c("post", "/api/inventory/adjust",
                 json={"InventoryID": inv[pid], "NewQuantity": qty, "Reason": "Xuất kho"}).status_code == 200

    def new_session():
        r = c("post", "/api/stocktake-sessions", json={"WarehouseID": "W-K5"})
        assert r.status_code == 201, r.get_json()
        return r.get_json()["SessionID"]

    def count(sid, qty):
        assert c("patch", f"/api/stocktake-sessions/{sid}/items",
                 json={"Items": [{"ProductID": "P-T1", "ActualQuantity": qty}]}).status_code == 200

    sid = new_session()
    assert c("post", "/api/stocktake-sessions", json={"WarehouseID": "W-K5"}).status_code == 409
    count(sid, 9)
    set_stock("P-T1", 5)
    set_stock("P-T2", 3)                 # dòng không đếm
    count(sid, 9)                        # lưu lại cùng số (giao diện gửi lại mọi dòng) không đổi mốc
    assert c("patch", f"/api/stocktake-sessions/{sid}/complete").status_code == 200
    assert on_hand("P-T1") == 4 and on_hand("P-T2") == 3

    # mốc lấy lúc lưu số đếm, không phải lúc tạo phiên
    sid = new_session()
    set_stock("P-T1", 10)
    count(sid, 8)
    assert c("patch", f"/api/stocktake-sessions/{sid}/complete").status_code == 200
    assert on_hand("P-T1") == 8

    # kết quả âm => 409, không đổi gì
    sid = new_session()
    count(sid, 0)
    set_stock("P-T1", 2)
    assert c("patch", f"/api/stocktake-sessions/{sid}/complete").status_code == 409
    assert on_hand("P-T1") == 2
    assert c("get", f"/api/stocktake-sessions/{sid}").get_json()["Status"] == "In_Progress"


def test_order_detail(env):
    order = env["state"]["order"]
    listed = next(o for o in call(env, "org", "get", "/api/orders").get_json() if o["OrderID"] == order)
    r = call(env, "org", "get", f"/api/orders/{order}")
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    items = body.pop("Items")
    assert body == listed and body["InvoiceNumber"]
    assert set(items[0]) == {"LineID", "LineNo", "ProductID", "ProductName", "Unit", "Quantity", "UnitPrice", "VatRate",
                             "LineAmount", "VatAmount", "ReturnedQuantity"}
    assert [(i["ProductID"], i["Quantity"], i["LineAmount"], i["VatAmount"], i["ReturnedQuantity"]) for i in items] \
        == [("P-T1", 12, 1200000.0, 120000.0, 2), ("P-T2", 5, 250000.0, 25000.0, 0)]
    assert call(env, "admin", "get", f"/api/orders/{order}").status_code == 200
    assert call(env, "admin", "get", "/api/orders/KHONG-CO").status_code == 404

    # tổ chức khác không thấy
    assert call(env, "admin", "post", "/api/customers",
                json={"CustomerID": "C-OTHER", "CustomerName": "Khác", "ContactNumber": "1",
                      "Address": "a"}).status_code == 201
    other = call(env, "admin", "post", "/api/orders",
                 json={"OrderDate": "2026-02-03", "ProductID": "P-T1", "CustomerID": "C-OTHER"}).get_json()["OrderID"]
    assert call(env, "org", "get", f"/api/orders/{other}").status_code == 404
    assert env["client"].get(f"/api/orders/{order}").status_code == 401


def test_invariants_after_stage0(env):
    assert sql(env, "SELECT * FROM v_stock_reconciliation WHERE drift <> 0") == []


def test_edit_organization_customer_without_phone(env):
    """Tổ chức tạo qua /api/organizations không có SĐT vẫn sửa được; khách lẻ vẫn bắt buộc SĐT."""
    r = call(env, "admin", "post", "/api/organizations", json={"OrganizationName": "Không SĐT"})
    assert r.status_code == 201
    code = r.get_json()["OrganizationID"]
    body = {"CustomerName": "Đổi tên", "ContactNumber": "", "Address": "", "CustomerType": "Business"}
    assert call(env, "admin", "put", f"/api/customers/{code}", json=body).status_code == 200
    body["CustomerType"] = "Individual"
    assert call(env, "admin", "put", f"/api/customers/{code}", json=body).status_code == 400


# ── 9. Giai đoạn 1 ──────────────────────────────────────────────────────────
PW1 = "Stage1-" + secrets.token_hex(8)


def _as(env, who, username, password=PW1):
    r = login(env, username, password)
    assert r.status_code == 200, r.get_json()
    env["state"][who] = r.get_json()["access_token"]


def _new_user(env, username, role, **extra):
    return call(env, "admin", "post", "/api/admin/users",
                json={"Username": username, "Password": PW1, "FullName": username, "Role": role, **extra})


def _new_org(env, name, **extra):
    r = call(env, "admin", "post", "/api/organizations", json={"OrganizationName": name, **extra})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["OrganizationID"]


def test_admin_provisions_accounts(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    org = _new_org(env, "Tổ chức cấp tài khoản", TaxCode="0900000009")
    env["state"]["s1_org"] = org
    assert c("post", "/api/customers", json={"CustomerID": "C-S1", "CustomerName": "Lẻ", "ContactNumber": "1",
                                             "Address": "a"}).status_code == 201
    assert _new_user(env, "s1.mgr", "org_manager", CustomerID=org).status_code == 201
    assert _new_user(env, "s1.cust", "customer", CustomerID="C-S1").status_code == 201
    assert _new_user(env, "s1.cust2", "customer", CustomerID="C-S1").status_code == 409
    assert _new_user(env, "s1.bad", "customer", CustomerID=org).status_code == 409
    assert _new_user(env, "s1.bad", "org_staff", CustomerID="C-S1").status_code == 409
    assert _new_user(env, "s1.bad", "admin", CustomerID=org).status_code == 400
    assert _new_user(env, "s1.mgr", "admin").status_code == 409
    assert _new_user(env, "s1.admin", "admin").status_code == 201
    _as(env, "s1_mgr", "s1.mgr")
    assert login(env, "s1.admin", PW1).get_json()["role"] == "admin"
    assert env["client"].post("/api/auth/customer-login",
                              json={"customer_id": "C-S1", "password": PW1}).status_code == 200
    assert call(env, "s1_mgr", "get", "/api/admin/users").status_code == 403
    users = c("get", f"/api/admin/users?customer_id={org}").get_json()
    assert [u["Username"] for u in users] == ["s1.mgr"] and "PasswordHash" not in users[0]
    assert c("put", "/api/admin/users/admin", json={"Status": "Inactive"}).status_code == 403
    assert c("put", "/api/admin/users/s1.admin", json={"Password": PW1 + "x"}).status_code == 403
    time.sleep(1.1)   # password_changed_at chính xác tới giây: token cấp cùng giây vẫn được nhận
    assert c("put", "/api/admin/users/s1.mgr", json={"Password": PW1 + "x"}).status_code == 200
    assert call(env, "s1_mgr", "get", "/api/orders").status_code == 401        # token cũ bị thu hồi
    _as(env, "s1_mgr", "s1.mgr", PW1 + "x")


def test_password_byte_limit(env):
    long_vi = "mậtkhẩu" * 10           # < 128 ký tự nhưng > 72 byte
    r = call(env, "admin", "post", "/api/admin/users",
             json={"Username": "s1.long", "Password": long_vi, "FullName": "x", "Role": "admin"})
    assert r.status_code == 400 and "byte" in r.get_json()["error"]
    assert login(env, "s1.cust", long_vi).status_code == 401                    # không 500
    assert env["client"].post("/api/auth/login", json={"username": 1, "password": ["x"]}).status_code == 400


def test_customer_visibility_and_profile(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    org = env["state"]["s1_org"]
    m = lambda method, p, **kw: call(env, "s1_mgr", method, p, **kw)
    assert m("get", "/api/suppliers").status_code == 403
    assert m("get", "/api/warehouses").status_code == 403
    assert all("SupplierID" not in p and "UnitCost" not in p for p in m("get", "/api/products").get_json())
    inv = m("get", "/api/inventory").get_json()
    assert inv and all(set(i) == {"ProductID", "QuantityAvailable"} for i in inv)
    assert len({i["ProductID"] for i in inv}) == len(inv)
    assert m("post", "/api/organizations/members",
             json={"Username": "s1.staff", "Password": PW1, "FullName": "NV"}).status_code == 201
    _as(env, "s1_staff", "s1.staff")
    body = {"ContactNumber": "0988", "Address": "Huế"}
    assert call(env, "s1_staff", "put", f"/api/customers/{org}", json=body).status_code == 403
    assert m("put", f"/api/customers/{org}", json=body).status_code == 200

    def row(code):
        return next(x for x in c("get", "/api/customers").get_json() if x["CustomerID"] == code)

    assert c("put", f"/api/customers/{org}", json={"CustomerName": "Tên mới"}).status_code == 200
    after = row(org)
    assert (after["CustomerType"], after["TaxCode"], after["Address"]) == ("Business", "0900000009", "Huế")
    # nâng cấp khách có sẵn thành tổ chức không xóa trường bỏ trống
    assert c("post", "/api/customers", json={"CustomerID": "C-UP", "CustomerName": "Up", "ContactNumber": "1",
                                             "Address": "giữ lại", "TaxCode": "0900000010"}).status_code == 201
    assert c("post", "/api/organizations", json={"CustomerID": "C-UP", "OrganizationName": "Up Co",
                                                 "TaxCode": "", "Address": ""}).status_code == 201
    assert (row("C-UP")["TaxCode"], row("C-UP")["Address"]) == ("0900000010", "giữ lại")
    assert c("put", f"/api/customers/{org}", json={"CustomerType": "Individual"}).status_code == 409


def _cpr(env, who="s1_mgr"):
    r = call(env, who, "post", "/api/customer-purchase-requests", json={"Items": [{"ProductID": "P-T1", "Quantity": 1}]})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["CPRID"]


def _cpr_status(env, cpr):
    return call(env, "admin", "get", f"/api/customer-purchase-requests/{cpr}").get_json()["Status"]


def _cpr_set(env, who, cpr, status, **extra):
    return call(env, who, "patch", f"/api/customer-purchase-requests/{cpr}/status", json={"Status": status, **extra})


def test_cpr_is_never_stuck(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    boss = lambda m, p, **kw: call(env, "boss", m, p, **kw)
    cpr = _cpr(env)
    assert _cpr_set(env, "admin", cpr, "Approved").status_code == 200

    def convert():
        r = c("post", f"/api/customer-purchase-requests/{cpr}/convert")
        assert r.status_code == 201, r.get_json()
        return r.get_json()["OrderIDs"][0]

    assert c("delete", f"/api/orders/{convert()}").status_code == 200
    assert _cpr_status(env, cpr) == "Approved"
    assert c("patch", f"/api/orders/{convert()}/status", json={"Status": "Rejected"}).status_code == 200
    assert _cpr_status(env, cpr) == "Approved"
    order = convert()
    assert c("patch", f"/api/orders/{order}/status", json={"Status": "Accepted"}).status_code == 403
    assert boss("patch", f"/api/orders/{order}/status", json={"Status": "Accepted"}).status_code == 200
    assert c("patch", f"/api/orders/{order}/status", json={"Status": "Cancelled"}).status_code == 200
    assert _cpr_status(env, cpr) == "Approved"
    assert _cpr_set(env, "admin", cpr, "Rejected", RejectReason="hết nhu cầu").status_code == 200
    cpr2 = _cpr(env)
    assert _cpr_set(env, "admin", cpr2, "Approved").status_code == 200
    assert _cpr_set(env, "s1_mgr", cpr2, "Cancelled").status_code == 200


def test_cancelled_po_reopens_pr_and_prices(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    boss = lambda m, p, **kw: call(env, "boss", m, p, **kw)
    product = next(p for p in c("get", "/api/products").get_json() if p["ProductID"] == "P-T1")
    body = {k: product[k] for k in ("ProductName", "Category", "UnitPrice", "SupplierID", "Unit", "Origin")}
    assert c("put", "/api/products/P-T1", json={**body, "UnitCost": 70000}).status_code == 200
    assert c("put", "/api/products/P-T1", json={**body, "UnitCost": None}).status_code == 200   # không xóa giá vốn
    r = c("post", "/api/purchase-requisitions", json={"Items": [{"ProductID": "P-T1", "Quantity": 2}]})
    prid = r.get_json()["PRID"]
    assert boss("patch", f"/api/purchase-requisitions/{prid}/status", json={"Status": "Approved"}).status_code == 200
    r = c("post", "/api/purchase-orders", json={"PRID": prid, "SupplierID": "S-T1"})
    assert r.get_json()["Lines"] == [{"ProductID": "P-T1", "Quantity": 2, "UnitPrice": 70000.0,
                                      "PriceSource": "SupplierCost"}]
    assert c("patch", f"/api/purchase-orders/{r.get_json()['POID']}/status",
             json={"Status": "Cancelled"}).status_code == 200
    assert next(p for p in c("get", "/api/purchase-requisitions").get_json() if p["PRID"] == prid)["Status"] == "Approved"
    assert c("post", "/api/purchase-orders", json={"PRID": prid, "SupplierID": "S-T1",
                                                   "Items": [{"ProductID": "NOPE", "UnitPrice": 1}]}).status_code == 400
    r = c("post", "/api/purchase-orders", json={"PRID": prid, "SupplierID": "S-T1",
                                                "Items": [{"ProductID": "P-T1", "UnitPrice": 65000}]})
    assert r.status_code == 201 and r.get_json()["TotalAmount"] == 130000.0
    assert r.get_json()["Lines"][0]["PriceSource"] == "Request"


def test_revenue_counts_completed_minus_returns(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    boss = lambda m, p, **kw: call(env, "boss", m, p, **kw)
    revenue = lambda: c("get", "/api/dashboard/summary").get_json()["totals"]["Revenue"]
    spend = lambda: call(env, "s1_mgr", "get", "/api/dashboard/org").get_json()["totals"]["TotalSpend"]
    assert c("post", "/api/inventory/adjust", json={"InventoryID": env["state"]["inv_id"], "NewQuantity": 20,
                                                    "Reason": "Nhập thêm"}).status_code == 200
    before = revenue()
    r = c("post", "/api/orders", json={"OrderDate": "2026-03-01", "ProductID": "P-T1", "Quantity": 4,
                                       "CustomerID": env["state"]["s1_org"]})
    order = r.get_json()["OrderID"]
    assert revenue() == before and spend() == 0                    # Pending chưa là doanh thu
    for status in ("Accepted", "Completed"):
        assert boss("patch", f"/api/orders/{order}/status", json={"Status": status}).status_code == 200
    assert revenue() == before + 400000 and spend() == 400000
    r = c("post", "/api/returns", json={"OriginalOrderID": order, "Quantity": 1, "Reason": "lỗi"})
    rid = r.get_json()["ReturnID"]
    assert c("patch", f"/api/returns/{rid}/status", json={"Status": "Approved"}).status_code == 403    # tự duyệt
    assert boss("patch", f"/api/returns/{rid}/status", json={"Status": "Approved"}).status_code == 200
    assert c("post", f"/api/returns/{rid}/receive", json={}).status_code == 200
    assert revenue() == before + 300000 and spend() == 300000
    ret = next(x for x in c("get", "/api/returns").get_json() if x["ReturnID"] == rid)
    assert ret["RefundStatus"] == "Pending"


def test_deleted_customer_cannot_trade(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    boss = lambda m, p, **kw: call(env, "boss", m, p, **kw)
    r = env["client"].post("/api/auth/customer-login", json={"customer_id": "C-S1", "password": PW1})
    env["state"]["s1_cust"] = r.get_json()["access_token"]
    order_body = {"OrderDate": "2026-03-02", "ProductID": "P-T1"}
    pending = call(env, "s1_cust", "post", "/api/orders", json=order_body).get_json()["OrderID"]
    assert c("delete", "/api/customers/C-S1").status_code == 200
    assert call(env, "s1_cust", "post", "/api/orders", json=order_body).status_code == 403
    assert login(env, "s1.cust", PW1).status_code == 403
    assert env["client"].post("/api/auth/customer-login",
                              json={"customer_id": "C-S1", "password": PW1}).status_code == 403
    assert c("post", "/api/orders", json={**order_body, "CustomerID": "C-S1"}).status_code == 404
    assert boss("patch", f"/api/orders/{pending}/status", json={"Status": "Accepted"}).status_code == 409
    assert c("patch", f"/api/orders/{pending}/status", json={"Status": "Cancelled"}).status_code == 200

    org = env["state"]["s1_org"]
    cpr = _cpr(env)
    assert _cpr_set(env, "admin", cpr, "Approved").status_code == 200
    assert c("delete", f"/api/customers/{org}").status_code == 200
    assert c("post", f"/api/customer-purchase-requests/{cpr}/convert").status_code == 409
    assert call(env, "s1_mgr", "get", "/api/orders").status_code == 403
    assert c("put", f"/api/organizations/{org}", json={"Status": "Active"}).status_code == 404
    assert _new_user(env, "s1.ghost", "org_manager", CustomerID=org).status_code == 404


@pytest.mark.parametrize("method,path,body", [
    ("post", "/api/suppliers", [1, 2]),
    ("post", "/api/suppliers", {"SupplierID": "x" * 200, "SupplierName": "n", "ContactNumber": "1", "Location": "l"}),
    ("post", "/api/suppliers", {"SupplierID": {"a": 1}, "SupplierName": "n", "ContactNumber": "1", "Location": "l"}),
    ("post", "/api/warehouses", {"WarehouseID": "W-BIG", "WarehouseName": "n", "Location": "l", "Capacity": 10 ** 30}),
    ("post", "/api/warehouses", {"WarehouseID": "W-DEC", "WarehouseName": "n", "Location": "l", "Capacity": 1.9}),
    ("post", "/api/orders", {"OrderDate": "2026-02-31", "ProductID": "P-T1", "CustomerID": "ORG-T1"}),
    ("post", "/api/orders", {"OrderDate": "2026-02-01", "ProductID": "P-T1", "CustomerID": "ORG-T1", "Quantity": 1.9}),
    ("post", "/api/orders", {"OrderDate": "2026-02-01", "ProductID": "P-T1", "CustomerID": "ORG-T1", "Bill": 1e14}),
    ("post", "/api/products", {"ProductID": "P-BIG", "ProductName": "n", "Category": "c", "UnitPrice": "1e40",
                               "SupplierID": "S-T1"}),
    ("post", "/api/purchase-orders", {"SupplierID": "S-T1", "Items": [{"ProductID": "P-T1", "Quantity": 10 ** 9,
                                                                       "UnitPrice": 10 ** 12}]}),
    ("post", "/api/purchase-orders", {"SupplierID": "S-T1", "Items": "abc"}),
    ("post", "/api/purchase-requisitions", {"Items": [{"ProductID": "P-T1", "Quantity": "2.5"}]}),
])
def test_bad_input_is_400(env, method, path, body):
    r = call(env, "admin", method, path, json=body)
    assert r.status_code == 400, (r.status_code, r.get_json())


def test_migrations_are_recorded_once(env):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import migrate
    versions = [v for v, _ in migrate.list_migrations()]
    conn = env["get_connection"]()
    try:
        migrate.migrate(conn, out=lambda *_: None)
        assert migrate.migrate(conn, out=lambda *_: None) == []
    finally:
        conn.close()
    assert [r["version"] for r in sql(env, "SELECT version FROM schema_version ORDER BY version")] == versions


def test_invariants_after_stage1(env):
    assert sql(env, "SELECT * FROM v_stock_reconciliation WHERE drift <> 0") == []
    assert sql(env, "SELECT * FROM v_sod_violations") == []


# ── 9. Giai đoạn 2: giữ hàng, ngày PO, ATP, lời hứa, PR thiếu hụt ─────────
def day(offset):
    return (date.today() + timedelta(days=offset)).isoformat()


def adm(env, method, path, ok=(200, 201), **kw):
    r = call(env, "admin", method, path, **kw)
    assert r.status_code in ok, (method, path, r.status_code, r.get_json())
    return r.get_json()


def status(env, oid, value, who="boss"):
    return call(env, who, "patch", f"/api/orders/{oid}/status", json={"Status": value})


def s2_product(env, sku, stock=0, warehouses=("W-S2A",)):
    adm(env, "post", "/api/products", json={"ProductID": sku, "ProductName": sku, "Category": "S2",
                                           "UnitPrice": 1000, "SupplierID": "S-S2", "Unit": "Cái"})
    if stock:
        adm(env, "post", "/api/inventory", json={"ProductID": sku, "WarehouseID": warehouses[0],
                                                 "QuantityAvailable": stock})


def s2_order(env, sku, qty, **extra):
    return adm(env, "post", "/api/orders", json={"OrderDate": date.today().isoformat(), "ProductID": sku,
                                                 "Quantity": qty, "CustomerID": "ORG-T1", **extra})["OrderID"]


def s2_po(env, sku, qty, expected=None, send=True):
    body = {"SupplierID": "S-S2", "WarehouseID": "W-S2A", "Items": [{"ProductID": sku, "Quantity": qty}]}
    if expected:
        body["ExpectedDate"] = expected
    poid = adm(env, "post", "/api/purchase-orders", json=body)["POID"]
    if send:
        adm(env, "patch", f"/api/purchase-orders/{poid}/status", json={"Status": "Sent"})
    return poid


def assert_reservations_clean(env):
    assert sql(env, "SELECT * FROM v_reservation_reconciliation WHERE drift <> 0") == []
    assert sql(env, "SELECT * FROM v_stock_reconciliation WHERE drift <> 0") == []
    assert sql(env, "SELECT * FROM stock_balance WHERE reserved < 0 OR reserved > on_hand") == []


def balance(env, sku):
    row = sql(env, "SELECT SUM(on_hand) h, SUM(reserved) r FROM stock_balance b JOIN product p ON p.id=b.product_id "
                   "WHERE p.sku=%s", (sku,))[0]
    return int(row["h"] or 0), int(row["r"] or 0)


def test_s2_setup(env):
    for user in ("admin", "boss"):
        env["state"][user] = login(env, user, ADMIN_PW).get_json()["access_token"]
    adm(env, "post", "/api/admin/users", json={"Username": "s2.mgr", "Password": ORG_PW + "-s2", "FullName": "S2",
                                              "Role": "org_manager", "CustomerID": "ORG-T1"})
    env["state"]["org"] = login(env, "s2.mgr", ORG_PW + "-s2").get_json()["access_token"]
    adm(env, "post", "/api/suppliers", json={"SupplierID": "S-S2", "SupplierName": "NCC S2",
                                             "ContactNumber": "1", "Location": "HN"})
    for wid in ("W-S2A", "W-S2B"):
        adm(env, "post", "/api/warehouses", json={"WarehouseID": wid, "WarehouseName": wid, "Location": "HN",
                                                  "Capacity": 100000})
    rows = adm(env, "get", "/api/suppliers")
    assert next(r for r in rows if r["SupplierID"] == "S-S2")["OnTimeRate"] is None    # K28: chưa có dữ liệu


def test_s2_reserve_consume_release(env):
    s2_product(env, "S2-R", 6)
    adm(env, "post", "/api/inventory", json={"ProductID": "S2-R", "WarehouseID": "W-S2B", "QuantityAvailable": 4})
    order = s2_order(env, "S2-R", 8)
    assert status(env, order, "Accepted").status_code == 200
    assert balance(env, "S2-R") == (10, 8)
    detail = adm(env, "get", f"/api/orders/{order}")
    assert sorted(r["Quantity"] for r in detail["Reservations"]) == [2, 6]
    # mọi đường ghi kho không được làm tồn thấp hơn phần đang giữ
    inv = next(i for i in adm(env, "get", "/api/inventory") if i["ProductID"] == "S2-R" and i["WarehouseID"] == "W-S2A")
    r = call(env, "admin", "post", "/api/inventory/adjust",
             json={"InventoryID": inv["InventoryID"], "NewQuantity": 5, "Reason": "Kiểm kê"})
    assert r.status_code == 409 and "giữ" in r.get_json()["error"]
    r = call(env, "admin", "put", f"/api/inventory/{inv['InventoryID']}",
             json={"ProductID": "S2-R", "WarehouseID": "W-S2A", "QuantityAvailable": 0})
    assert r.status_code == 409
    sid = adm(env, "post", "/api/stocktake-sessions", json={"WarehouseID": "W-S2A"})["SessionID"]
    adm(env, "patch", f"/api/stocktake-sessions/{sid}/items",
        json={"Items": [{"ProductID": "S2-R", "ActualQuantity": 1}]})
    assert call(env, "admin", "patch", f"/api/stocktake-sessions/{sid}/complete").status_code == 409
    adm(env, "patch", f"/api/stocktake-sessions/{sid}/items",
        json={"Items": [{"ProductID": "S2-R", "ActualQuantity": 6}]})
    adm(env, "patch", f"/api/stocktake-sessions/{sid}/complete")
    assert balance(env, "S2-R") == (10, 8)
    assert_reservations_clean(env)
    # hủy => nhả, không sinh bút toán kho
    assert status(env, order, "Cancelled", "admin").status_code == 200
    assert balance(env, "S2-R") == (10, 0)
    assert sql(env, "SELECT COUNT(*) n FROM stock_movement m JOIN product p ON p.id=m.product_id "
                    "WHERE p.sku='S2-R' AND m.movement_type IN ('SalesIssue','IssueReversal')")[0]["n"] == 0
    # hoàn tất => trừ kho, lập phiếu xuất
    order = s2_order(env, "S2-R", 7)
    assert status(env, order, "Accepted").status_code == 200
    assert status(env, order, "Processing").status_code == 200
    assert status(env, order, "Completed").status_code == 200
    assert status(env, order, "Completed").status_code == 200                       # lặp lại không trừ hai lần
    assert balance(env, "S2-R") == (3, 0)
    assert_reservations_clean(env)


def test_s2_legacy_accepted_order_keeps_old_behaviour(env):
    """Đơn duyệt trước migration: đã trừ kho lúc Accept, không có reservation."""
    s2_product(env, "S2-L", 10)
    done, cancel = s2_order(env, "S2-L", 2), s2_order(env, "S2-L", 3)
    conn = env["get_connection"]()
    cur = conn.cursor(dictionary=True)
    import app as app_module
    with app_module.app.test_request_context():
        for code in (done, cancel):
            cur.execute("SELECT o.id order_id, i.id item_id, i.product_id, i.quantity FROM sales_order o "
                        "JOIN sales_order_item i ON i.order_id=o.id WHERE o.code=%s", (code,))
            row = cur.fetchone()
            cur.execute("SELECT warehouse_id FROM stock_balance WHERE product_id=%s", (row["product_id"],))
            wid = cur.fetchone()["warehouse_id"]
            ship = app_module.next_code(cur, "SHP", "SHP")
            cur.execute("INSERT INTO sales_shipment (code, order_id, warehouse_id) VALUES (%s,%s,%s)",
                        (ship, row["order_id"], wid))
            ship_pk = cur.lastrowid
            cur.execute("INSERT INTO sales_shipment_item VALUES (%s,%s,%s,%s)",
                        (ship_pk, row["order_id"], row["item_id"], row["quantity"]))
            app_module.stock_change(cur, row["product_id"], wid, -row["quantity"], "SalesIssue",
                                    "SalesShipment", ship_pk)
            cur.execute("UPDATE sales_order SET status='Accepted' WHERE id=%s", (row["order_id"],))
    conn.commit()
    conn.close()
    assert balance(env, "S2-L") == (5, 0)
    assert status(env, done, "Completed").status_code == 200
    assert balance(env, "S2-L") == (5, 0)                                          # không trừ lại
    assert status(env, cancel, "Cancelled", "admin").status_code == 200
    assert balance(env, "S2-L") == (8, 0)                                          # hoàn kho
    assert_reservations_clean(env)


def _race(env, jobs):
    barrier, results = threading.Barrier(len(jobs)), [None] * len(jobs)

    def run(i, who, method, path, body):
        client = env["client"].application.test_client()
        barrier.wait()
        r = getattr(client, method)(path, headers=hdr(env, who), json=body)
        results[i] = (r.status_code, r.get_json())

    workers = [threading.Thread(target=run, args=(i, *job)) for i, job in enumerate(jobs)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    return results


@pytest.mark.parametrize("attempt", range(12))
def test_s2_last_unit_has_exactly_one_winner(env, attempt):
    sku = f"S2-C{attempt}"
    s2_product(env, sku, 1)
    orders = [s2_order(env, sku, 1) for _ in range(2 if attempt < 8 else 5)]
    results = _race(env, [("boss", "patch", f"/api/orders/{o}/status", {"Status": "Accepted"}) for o in orders])
    assert sorted(code for code, _ in results) == [200] + [409] * (len(orders) - 1), results
    assert balance(env, sku) == (1, 1)
    assert_reservations_clean(env)


def test_s2_concurrent_accept_cancel_complete_and_adjust(env):
    s2_product(env, "S2-X", 30)
    s2_product(env, "S2-Y", 30)
    inv = next(i for i in adm(env, "get", "/api/inventory") if i["ProductID"] == "S2-X")
    held = [s2_order(env, "S2-X", 3) for _ in range(4)]
    for o in held:
        assert status(env, o, "Accepted").status_code == 200
    fresh = [s2_order(env, sku, 7) for sku in ("S2-X", "S2-Y", "S2-X", "S2-Y", "S2-X")]
    jobs = [("boss", "patch", f"/api/orders/{o}/status", {"Status": "Accepted"}) for o in fresh]
    jobs += [("admin", "patch", f"/api/orders/{o}/status", {"Status": v})
             for o, v in zip(held, ("Cancelled", "Completed", "Cancelled", "Completed"))]
    jobs.append(("admin", "post", "/api/inventory/adjust",
                 {"InventoryID": inv["InventoryID"], "NewQuantity": 25, "Reason": "Kiểm kê"}))
    # cùng lúc: hứa giao, sửa đơn, nhận hàng, đổi ngày, xóa đơn trên cùng hai sản phẩm
    po = s2_po(env, "S2-X", 40, day(5))
    edit, drop, promise = (s2_order(env, "S2-Y", 1), s2_order(env, "S2-X", 1), s2_order(env, "S2-X", 9))
    adm(env, "post", f"/api/orders/{drop}/promise", json={})
    jobs += [("admin", "post", f"/api/orders/{promise}/promise", {}),
             ("admin", "put", f"/api/orders/{edit}", {"OrderDate": date.today().isoformat(), "CustomerID": "ORG-T1",
                                                      "ProductID": "S2-X", "Quantity": 2, "PaymentMethod": "Tiền mặt"}),
             ("admin", "delete", f"/api/orders/{drop}", None),
             ("admin", "post", f"/api/purchase-orders/{po}/receipts",
              {"Items": [{"ProductID": "S2-X", "QuantityReceived": 10}]}),
             ("admin", "patch", f"/api/purchase-orders/{po}/expected-date",
              {"ExpectedDate": day(8), "Reason": "dời"})]
    results = _race(env, jobs)
    assert all(code in (200, 201, 409) for code, _ in results), results
    if "TiDB" not in sql(env, "SELECT VERSION() AS v")[0]["v"]:      # TiDB được phép bảo "thử lại" khi tranh khóa
        assert not [b for _, b in results if "thử lại" in str(b.get("error", ""))], results     # không deadlock
    assert_reservations_clean(env)


@pytest.mark.parametrize("attempt", range(5))
def test_s2_two_promises_for_the_last_unit(env, attempt):
    sku = f"S2-Q{attempt}"
    s2_product(env, sku, 1)
    orders = [s2_order(env, sku, 1) for _ in range(2)]
    results = _race(env, [("admin", "post", f"/api/orders/{o}/promise", {}) for o in orders])
    assert sorted(str(body["PromisedDate"]) for _, body in results) == sorted([day(0), "None"]), results


def test_s2_bigger_quantity_keeps_only_the_old_place_in_line(env):
    s2_product(env, "S2-Z", 10)
    first, second = s2_order(env, "S2-Z", 4), s2_order(env, "S2-Z", 6)
    for o in (first, second):
        assert adm(env, "post", f"/api/orders/{o}/promise", json={})["PromisedDate"] == day(0)
    adm(env, "put", f"/api/orders/{first}", json={"OrderDate": date.today().isoformat(), "CustomerID": "ORG-T1",
                                                  "ProductID": "S2-Z", "Quantity": 7, "PaymentMethod": "Tiền mặt"})
    assert adm(env, "get", f"/api/orders/{second}/promise")["PromisedDate"] == day(0)
    view = adm(env, "get", f"/api/orders/{first}/promise")
    assert view["PromisedDate"] is None and view["Lines"][0]["Revisions"][-1]["FromStock"] == 4


def test_s2_requested_date_and_stable_line(env):
    s2_product(env, "S2-E", 5)
    order = s2_order(env, "S2-E", 2, RequestedDate=day(10))
    line = adm(env, "get", f"/api/orders/{order}")["Items"][0]["LineID"]
    body = {"OrderDate": date.today().isoformat(), "CustomerID": "ORG-T1", "ProductID": "S2-E", "Quantity": 4,
            "PaymentMethod": "Tiền mặt"}
    adm(env, "put", f"/api/orders/{order}", json=body)
    after = adm(env, "get", f"/api/orders/{order}")
    assert after["Items"][0]["LineID"] == line and after["RequestedDate"] == day(10)   # không gửi => giữ
    adm(env, "put", f"/api/orders/{order}", json={**body, "RequestedDate": None})
    assert adm(env, "get", f"/api/orders/{order}")["RequestedDate"] is None
    assert call(env, "admin", "put", f"/api/orders/{order}",
                json={**body, "RequestedDate": day(-5)}).status_code == 400
    cpr = call(env, "org", "post", "/api/customer-purchase-requests",
               json={"Items": [{"ProductID": "S2-E", "Quantity": 1}], "RequestedDate": day(7)}).get_json()["CPRID"]
    adm(env, "patch", f"/api/customer-purchase-requests/{cpr}/status", json={"Status": "Approved"})
    converted = adm(env, "post", f"/api/customer-purchase-requests/{cpr}/convert")["OrderIDs"][0]
    assert adm(env, "get", f"/api/orders/{converted}")["RequestedDate"] == day(7)


def test_s2_atp_sources_and_exclusions(env):
    s2_product(env, "S2-A", 10)
    good = s2_po(env, "S2-A", 20, day(5))
    unsent = s2_po(env, "S2-A", 100, day(1), send=False)
    undated = s2_po(env, "S2-A", 100)
    overdue = s2_po(env, "S2-A", 100, day(2))
    conn = env["get_connection"]()
    cur = conn.cursor()
    cur.execute("UPDATE purchase_order SET order_date=%s, expected_date=%s WHERE code=%s", (day(-9), day(-1), overdue))
    conn.commit()
    conn.close()
    atp = adm(env, "get", "/api/atp?product_id=S2-A&quantity=25&requested_date=" + day(5))
    assert (atp["AvailableNow"], atp["EarliestDate"], atp["Shortage"], atp["MeetsRequestedDate"]) == (10, day(5), 0, True)
    reasons = {x["POID"]: x["ReasonCode"] for x in atp["Sources"] if x["Type"] == "PurchaseOrder"}
    assert reasons == {good: None, unsent: "NOT_SENT", undated: "NO_DATE", overdue: "OVERDUE"}
    short = adm(env, "get", "/api/atp?product_id=S2-A&quantity=31")
    assert (short["EarliestDate"], short["Shortage"]) == (None, 1)
    assert call(env, "org", "get", "/api/atp?product_id=S2-A").status_code == 403


def test_s2_promise_follows_supply_changes(env):
    s2_product(env, "S2-P", 2)
    po = s2_po(env, "S2-P", 10, day(5))
    order = s2_order(env, "S2-P", 8, RequestedDate=day(6))
    view = adm(env, "post", f"/api/orders/{order}/promise", json={})
    line = view["Lines"][0]
    assert (view["PromisedDate"], line["Status"], line["Late"]) == (day(5), "Confirmed", False)
    assert (line["Revisions"][0]["FromStock"], line["Revisions"][0]["FromPurchaseOrders"]) == (2, 6)
    # đơn sau chỉ còn lại 4 đơn vị của PO
    other = s2_order(env, "S2-P", 5)
    atp = adm(env, "get", f"/api/orders/{other}/atp")
    assert (atp["Shortage"], atp["EarliestDate"], atp["Lines"][0]["TotalAvailable"]) == (1, None, 4)
    # khách chỉ thấy ngày của đơn mình, không thấy nguồn
    mine = call(env, "org", "get", f"/api/orders/{order}/promise").get_json()
    assert mine["PromisedDate"] == day(5) and "Revisions" not in mine["Lines"][0] and po not in str(mine)
    assert call(env, "org", "post", f"/api/orders/{order}/promise", json={}).status_code == 403
    # NCC dời ngày
    assert call(env, "admin", "patch", f"/api/purchase-orders/{po}/expected-date",
                json={"ExpectedDate": day(9)}).status_code == 400                    # thiếu lý do
    r = adm(env, "patch", f"/api/purchase-orders/{po}/expected-date",
            json={"ExpectedDate": day(9), "Reason": "NCC thiếu nguyên liệu"})
    assert r["AffectedPromises"] == [{"OrderID": order, "OldDate": day(5), "NewDate": day(9)}]
    view = adm(env, "get", f"/api/orders/{order}/promise")
    assert view["PromisedDate"] == day(9) and view["Lines"][0]["Late"] is True
    assert len(view["Lines"][0]["Revisions"]) == 2 and "NCC thiếu" in view["Lines"][0]["Revisions"][1]["Reason"]
    history = adm(env, "get", f"/api/purchase-orders/{po}/expected-date-history")
    assert [(h["OldDate"], h["NewDate"]) for h in history] == [(day(5), day(9))]
    assert next(p for p in adm(env, "get", "/api/purchase-orders") if p["POID"] == po)["ExpectedDate"] == day(9)
    # nhận một phần: nguồn chuyển từ PO sang kho, ngày không đổi; đóng thiếu => mất phần còn lại
    adm(env, "post", f"/api/purchase-orders/{po}/receipts",
        json={"Items": [{"ProductID": "S2-P", "QuantityReceived": 3}]})
    assert adm(env, "get", f"/api/orders/{order}/promise")["PromisedDate"] == day(9)
    r = adm(env, "post", f"/api/purchase-orders/{po}/close-short", json={"Reason": "NCC hết hàng"})
    assert r["AffectedPromises"][0]["NewDate"] is None
    view = adm(env, "get", f"/api/orders/{order}/promise")
    assert view["PromisedDate"] is None and view["Lines"][0]["Status"] == "NotDetermined"
    row = next(p for p in adm(env, "get", "/api/purchase-orders") if p["POID"] == po)
    assert row["ClosedShort"] and row["Status"] == "Received" and row["ReceivedQuantity"] == 3
    atp = adm(env, "get", "/api/atp?product_id=S2-P")
    assert {x["ReasonCode"] for x in atp["Sources"] if x["Type"] == "PurchaseOrder"} == {"CLOSED_SHORT"}
    assert call(env, "admin", "post", f"/api/purchase-orders/{po}/receipts", json={}).status_code == 409
    env["state"]["s2_short_order"] = order


def test_s2_overdue_po_without_event_is_not_shown_as_confirmed(env):
    s2_product(env, "S2-O")
    po = s2_po(env, "S2-O", 5, day(3))
    order = s2_order(env, "S2-O", 5)
    assert adm(env, "post", f"/api/orders/{order}/promise", json={})["PromisedDate"] == day(3)
    conn = env["get_connection"]()
    cur = conn.cursor()
    cur.execute("UPDATE purchase_order SET order_date=%s, expected_date=%s WHERE code=%s", (day(-9), day(-1), po))
    conn.commit()
    conn.close()
    mine = call(env, "org", "get", f"/api/orders/{order}/promise").get_json()
    assert mine["PromisedDate"] is None and mine["Lines"][0]["Status"] == "NeedsReconfirmation"
    assert adm(env, "post", "/api/promises/recompute", json={"ProductID": "S2-O"})["AffectedPromises"][0]["NewDate"] is None
    rate = next(r for r in adm(env, "get", "/api/suppliers") if r["SupplierID"] == "S-S2")
    assert rate["OnTimeRate"] < 100 and rate["OnTimeSample"] >= 1                    # PO quá hạn bị tính trễ


def test_s2_shortage_requisition_is_not_duplicated(env):
    s2_product(env, "S2-S", 10)
    order = s2_order(env, "S2-S", 40)
    results = _race(env, [("admin", "post", f"/api/orders/{order}/shortage-pr", {})] * 4)
    assert sorted(code for code, _ in results) == [200, 200, 200, 201], results
    first = next(body for code, body in results if code == 201)
    assert first["Lines"][0]["NewQuantity"] == 30
    prid = first["PRID"]
    pr = next(p for p in adm(env, "get", "/api/purchase-requisitions") if p["PRID"] == prid)
    assert pr["Items"][0]["Quantity"] == 30 and pr["Items"][0]["SourceOrderID"] == order
    # đơn khác không được tính lại lượng tồn mà đơn này đang chờ mua bù
    other = s2_order(env, "S2-S", 30)
    assert adm(env, "post", f"/api/orders/{other}/shortage-pr", json={})["Lines"][0]["NewQuantity"] == 30
    assert call(env, "boss", "patch", f"/api/purchase-requisitions/{prid}/status",
                json={"Status": "Approved"}).status_code == 200
    po = adm(env, "post", "/api/purchase-orders", json={"PRID": prid, "SupplierID": "S-S2"})["POID"]
    again = adm(env, "post", f"/api/orders/{order}/shortage-pr", json={})       # PO chưa gửi: ATP chưa tính
    assert again["PRID"] is None and again["Lines"][0]["AlreadyRequested"] == 30
    adm(env, "patch", f"/api/purchase-orders/{po}/status", json={"Status": "Sent"})
    adm(env, "patch", f"/api/purchase-orders/{po}/expected-date", json={"ExpectedDate": day(4), "Reason": "xác nhận"})
    assert adm(env, "get", f"/api/orders/{order}/promise")["PromisedDate"] == day(4)
    assert adm(env, "post", f"/api/orders/{order}/shortage-pr", json={})["Lines"][0]["Shortage"] == 0
    # khách sửa tăng số lượng: chỉ mua thêm phần tăng, PO đang tính không bị trừ hai lần
    adm(env, "put", f"/api/orders/{order}", json={"OrderDate": date.today().isoformat(), "CustomerID": "ORG-T1",
                                                  "ProductID": "S2-S", "Quantity": 50, "PaymentMethod": "Tiền mặt"})
    assert adm(env, "post", f"/api/orders/{order}/shortage-pr", json={})["Lines"][0]["NewQuantity"] == 10
    # PR bị từ chối thì phần đó được lập lại
    rows = adm(env, "get", "/api/purchase-requisitions")
    last = next(p for p in rows if p["Items"][0]["SourceOrderID"] == order and p["Status"] == "Pending_Approval")
    adm(env, "patch", f"/api/purchase-requisitions/{last['PRID']}/status", json={"Status": "Rejected"})
    assert adm(env, "post", f"/api/orders/{order}/shortage-pr", json={})["Lines"][0]["NewQuantity"] == 10


def test_invariants_after_stage2(env):
    assert_reservations_clean(env)
    assert sql(env, "SELECT * FROM v_over_shipped") == []
    assert sql(env, "SELECT * FROM v_sod_violations") == []


# ── Phase 3.0: chặn mặc định và cách ly dữ liệu giữa các khách ─────────────
def test_access_default_deny_and_isolation(env):
    """Khách A không đọc/đổi được chứng từ của khách B; tài khoản bị khóa mất quyền ngay với token cũ."""
    a = _new_org(env, "Cách ly A", TaxCode="0900000031")
    b = _new_org(env, "Cách ly B", TaxCode="0900000032")
    assert _new_user(env, "iso.a", "org_manager", CustomerID=a).status_code == 201
    assert _new_user(env, "iso.b", "org_manager", CustomerID=b).status_code == 201
    _as(env, "iso_a", "iso.a")
    _as(env, "iso_b", "iso.b")
    r = call(env, "admin", "post", "/api/orders",
             json={"CustomerID": b, "ProductID": "P-T1", "Quantity": 1, "OrderDate": "2026-12-22"})
    assert r.status_code == 201, r.get_json()
    other = r.get_json()["OrderID"]
    mine = [o["OrderID"] for o in call(env, "iso_a", "get", "/api/orders").get_json()]
    assert other not in mine
    assert call(env, "iso_b", "get", f"/api/orders/{other}").status_code == 200   # chủ đơn vẫn xem được
    assert call(env, "iso_a", "get", f"/api/orders/{other}").status_code == 404
    assert call(env, "iso_a", "get", f"/api/orders/{other}/promise").status_code in (403, 404)
    r = call(env, "iso_a", "patch", f"/api/orders/{other}/status", json={"Status": "Cancelled"})
    assert r.status_code == 403
    for path in ("/api/suppliers", "/api/purchase-orders", "/api/admin/users", "/api/customers"):
        assert call(env, "iso_a", "get", path).status_code == 403, path
    assert call(env, "admin", "put", "/api/admin/users/iso.a", json={"Status": "Inactive"}).status_code == 200
    assert call(env, "iso_a", "get", "/api/orders").status_code == 401
    assert login(env, "iso.a", PW1).status_code == 403


# ── Phase 3.1: cổng nhà cung cấp ───────────────────────────────────────────
LEAKS = ("promise", "orderid", "customer", "notes", "prid", "createdby", "requestedby")


def _keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from _keys(v)


def _supplier_setup(env):
    c = lambda m, p, **kw: call(env, "admin", m, p, **kw)
    assert c("post", "/api/suppliers", json={"SupplierID": "S-P2", "SupplierName": "NCC Hai", "ContactNumber": "0922",
                                             "Location": "HN", "Email": "ncc2@example.test"}).status_code == 201
    for username, code in (("ncc.mot", "S-T1"), ("ncc.hai", "S-P2")):
        r = c("post", "/api/admin/users", json={"Username": username, "Password": PW1, "FullName": username,
                                                "Role": "supplier", "SupplierID": code})
        assert r.status_code == 201, r.get_json()
        _as(env, username.replace(".", "_"), username)


def _new_po(env, supplier, quantity=5, send=True):
    r = call(env, "admin", "post", "/api/purchase-orders",
             json={"SupplierID": supplier, "ProductID": "P-T2", "Quantity": quantity, "UnitPrice": 1000,
                   "Notes": "ghi chu noi bo"})
    assert r.status_code == 201, r.get_json()
    poid = r.get_json()["POID"]
    if send:
        assert call(env, "admin", "patch", f"/api/purchase-orders/{poid}/status",
                    json={"Status": "Sent"}).status_code == 200
    return poid


def test_supplier_account_rules(env):
    _supplier_setup(env)
    c = lambda **body: call(env, "admin", "post", "/api/admin/users",
                            json={"Username": "ncc.sai", "Password": PW1, "FullName": "x", **body})
    assert c(Role="supplier").status_code == 400
    assert c(Role="supplier", SupplierID="S-T1", CustomerID="ORG-T1").status_code == 400
    assert c(Role="admin", SupplierID="S-T1").status_code == 400
    assert c(Role="org_staff", CustomerID="ORG-T1", SupplierID="S-T1").status_code == 400
    assert c(Role="supplier", SupplierID="KHONG-CO").status_code == 404
    me = call(env, "ncc_mot", "get", "/api/supplier/me").get_json()
    assert me["SupplierID"] == "S-T1" and me["SupplierName"] == "NCC Thử"
    assert call(env, "ncc_mot", "get", "/api/auth/me").get_json()["SupplierID"] == "S-T1"
    users = {u["Username"]: u for u in call(env, "admin", "get", "/api/admin/users").get_json()}
    assert users["ncc.hai"]["SupplierID"] == "S-P2" and users["ncc.hai"]["CustomerID"] is None


def test_supplier_sees_only_own_sent_orders(env):
    mine, theirs = _new_po(env, "S-T1"), _new_po(env, "S-P2")
    unsent = _new_po(env, "S-T1", send=False)
    env["state"].update(po_mine=mine, po_theirs=theirs)
    listed = [p["POID"] for p in call(env, "ncc_mot", "get", "/api/supplier/purchase-orders").get_json()]
    assert mine in listed and theirs not in listed and unsent not in listed
    body = call(env, "ncc_mot", "get", f"/api/supplier/purchase-orders/{mine}").get_json()
    assert body["Items"][0]["Quantity"] == 5 and body["Confirmation"] == "Unconfirmed"
    assert "ghi chu noi bo" not in str(body)
    assert [k for k in _keys(body) if any(word in k.lower() for word in LEAKS)] == []
    for poid in (theirs, unsent, "KHONG-CO"):
        assert call(env, "ncc_mot", "get", f"/api/supplier/purchase-orders/{poid}").status_code == 404, poid
        for action, payload in (("respond", {"Action": "Confirm"}),
                                ("propose-date", {"ProposedDate": "2030-01-01", "Reason": "x"})):
            r = call(env, "ncc_mot", "post", f"/api/supplier/purchase-orders/{poid}/{action}", json=payload)
            assert r.status_code == 404, (poid, action)
    for path in ("/api/purchase-orders", "/api/orders", "/api/products", "/api/inventory", "/api/suppliers"):
        assert call(env, "ncc_mot", "get", path).status_code == 403, path


def test_supplier_confirm_and_reject(env):
    respond = lambda who, poid, **body: call(env, who, "post", f"/api/supplier/purchase-orders/{poid}/respond", json=body)
    mine, theirs = env["state"]["po_mine"], env["state"]["po_theirs"]
    assert respond("ncc_mot", mine, Action="Nhan").status_code == 400
    assert respond("ncc_mot", mine, Action="Confirm").status_code == 201
    assert respond("ncc_mot", mine, Action="Confirm").status_code == 409
    assert respond("ncc_mot", mine, Action="Reject", Note="doi y").status_code == 409
    assert respond("ncc_hai", theirs, Action="Reject").status_code == 400          # thiếu lý do
    assert respond("ncc_hai", theirs, Action="Reject", Note="hết hàng").status_code == 201
    listed = {p["POID"]: p for p in call(env, "admin", "get", "/api/purchase-orders").get_json()}
    assert listed[mine]["SupplierConfirmation"] == "Confirmed"
    assert listed[theirs]["SupplierConfirmation"] == "Rejected"
    assert listed[theirs]["Status"] == "Sent"                                     # không tự hủy PO


def test_supplier_date_proposal_needs_admin(env):
    mine = env["state"]["po_mine"]
    soon = (date.today() + timedelta(days=10)).isoformat()
    later = (date.today() + timedelta(days=20)).isoformat()
    propose = lambda **body: call(env, "ncc_mot", "post", f"/api/supplier/purchase-orders/{mine}/propose-date", json=body)
    detail = lambda: call(env, "ncc_mot", "get", f"/api/supplier/purchase-orders/{mine}").get_json()
    decide = lambda rid, **body: call(env, "admin", "post",
                                      f"/api/purchase-orders/{mine}/date-proposals/{rid}/decision", json=body)
    assert propose(ProposedDate=soon).status_code == 400                           # thiếu lý do
    assert propose(ProposedDate="2000-01-01", Reason="x").status_code == 400
    assert propose(ProposedDate=soon, Reason="x", LineNo=9).status_code == 409
    first = propose(ProposedDate=soon, Reason="kẹt cảng").get_json()["ResponseID"]
    assert propose(ProposedDate=soon, Reason="bấm lại").status_code == 409
    assert detail()["ExpectedDate"] is None                                        # chưa duyệt thì chưa đổi
    second = propose(ProposedDate=later, Reason="lùi thêm").get_json()["ResponseID"]
    assert decide(first, Decision="Approve").status_code == 409                     # đã bị đề xuất mới thay
    assert decide(second, Decision="Reject").status_code == 400                     # thiếu lý do
    listed = {p["POID"]: p for p in call(env, "admin", "get", "/api/purchase-orders").get_json()}
    assert listed[mine]["PendingProposals"] == 1
    assert decide(second, Decision="Approve").status_code == 200
    assert decide(second, Decision="Approve").status_code == 409
    body = detail()
    assert body["ExpectedDate"] == later
    assert [r["Decision"] for r in body["Responses"] if r["ResponseID"] == second] == ["Approved"]
    history = call(env, "admin", "get", f"/api/purchase-orders/{mine}/expected-date-history").get_json()
    assert history[-1]["NewDate"] == later and "lùi thêm" in history[-1]["Reason"]
    third = propose(ProposedDate=soon, Reason="giao sớm được").get_json()["ResponseID"]
    assert decide(third, Decision="Reject", Reason="kho chưa sẵn").status_code == 200
    assert detail()["ExpectedDate"] == later
    seen = call(env, "admin", "get", f"/api/purchase-orders/{mine}/supplier-responses").get_json()
    assert [r["Kind"] for r in seen] == ["CONFIRM", "PROPOSE_DATE", "PROPOSE_DATE", "PROPOSE_DATE"]
    assert call(env, "admin", "post", f"/api/purchase-orders/{env['state']['po_theirs']}/date-proposals/{third}/decision",
                json={"Decision": "Approve"}).status_code == 404


def test_supplier_loses_access_when_locked_or_removed(env):
    assert call(env, "admin", "put", "/api/admin/users/ncc.mot", json={"Status": "Inactive"}).status_code == 200
    assert call(env, "ncc_mot", "get", "/api/supplier/purchase-orders").status_code == 401
    assert login(env, "ncc.mot", PW1).status_code == 403
    assert call(env, "admin", "delete", "/api/suppliers/S-P2").status_code == 200
    assert call(env, "ncc_hai", "get", "/api/supplier/purchase-orders").status_code == 403
    assert login(env, "ncc.hai", PW1).status_code == 403


def test_supplier_migrations_can_run_again(env):
    """Hai migration đổi ràng buộc chạy lại được (lỗi giữa chừng vẫn chạy tiếp được)."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import migrate
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM schema_version WHERE version IN (12, 13, 16, 17, 18)")
        cur.execute("ALTER TABLE app_user DROP CONSTRAINT user_tenant_chk")
        conn.commit()
        cur.close()
        assert migrate.migrate(conn, out=lambda *_: None) == [12, 13, 16, 17, 18]
    finally:
        conn.close()
    with pytest.raises(Exception):
        sql(env, "UPDATE app_user SET supplier_id=NULL WHERE role_code='supplier'")


# ── Phase 3.2: RFQ và báo giá ──────────────────────────────────────────────
RFQ_LEAKS = ("supplierid", "suppliername", "invite", "listprice", "createdby", "prid", "reason", "stock", "awardedby")


def execute(env, query, params=()):
    conn = env["get_connection"]()
    cur = conn.cursor()
    cur.execute(query, params)
    conn.commit()
    cur.close()
    conn.close()


def later(hours=48):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def expire(env, rfq):
    execute(env, "UPDATE rfq SET deadline = UTC_TIMESTAMP() - INTERVAL 1 MINUTE WHERE code=%s", (rfq,))


def _rfq(env, suppliers=("S-R1", "S-R2"), publish=True, **extra):
    body = {"Title": "Linh kiện quý 1", "Deadline": later(), "Suppliers": list(suppliers), "Note": "noi bo khong lo",
            "Items": [{"ProductID": "P-T1", "Quantity": 10}, {"ProductID": "P-T2", "Quantity": 4}], **extra}
    rfq = adm(env, "post", "/api/rfqs", json=body)["RFQID"]
    if publish:
        adm(env, "post", f"/api/rfqs/{rfq}/publish", json={})
    return rfq


def _offer(price=1000, **extra):
    return {"DeliveryDate": day(15), "LeadTimeDays": 12, "Note": "giá tốt",
            "Items": [{"LineNo": 1, "UnitPrice": price, "VatRate": 10},
                      {"LineNo": 2, "UnitPrice": price * 2, "VatRate": 8, "MinQuantity": 4}], **extra}


def _bid(env, who, rfq, body=None, ok=201):
    r = call(env, who, "post", f"/api/supplier/rfqs/{rfq}/quotes", json=body or _offer())
    assert r.status_code == ok, (r.status_code, r.get_json())
    return r.get_json()


def _award(env, rfq, quote_id, who="boss", reason="giá tốt nhất"):
    return call(env, who, "post", f"/api/rfqs/{rfq}/award", json={"QuoteID": quote_id, "Reason": reason})


def _po_count(env):
    return sql(env, "SELECT COUNT(*) n FROM purchase_order")[0]["n"]


def test_rfq_setup(env):
    for n in (1, 2, 3):
        adm(env, "post", "/api/suppliers", json={"SupplierID": f"S-R{n}", "SupplierName": f"NCC RFQ {n}",
                                                "ContactNumber": f"093{n}", "Location": "HN",
                                                "Email": f"rfq{n}@example.test"})
        assert _new_user(env, f"rfq.{n}", "supplier", SupplierID=f"S-R{n}").status_code == 201
        _as(env, f"rfq{n}", f"rfq.{n}")


def test_rfq_create_and_publish_rules(env):
    post = lambda **body: call(env, "admin", "post", "/api/rfqs", json={
        "Title": "x", "Deadline": later(), "Suppliers": ["S-R1"], "Items": [{"ProductID": "P-T1", "Quantity": 1}], **body})
    assert post(Title="").status_code == 400
    assert post(Deadline=later(-1)).status_code == 400
    assert post(Deadline="mai").status_code == 400
    assert post(Items=[]).status_code == 400
    assert post(Items=[{"ProductID": "KHONG-CO", "Quantity": 1}]).status_code == 400
    assert post(Suppliers=["KHONG-CO"]).status_code == 400
    assert post(Suppliers=["S-P2"]).status_code == 400                         # đã xóa ở 3.1
    assert post(Suppliers=["S-R1", "S-R1"]).status_code == 400
    draft = _rfq(env, suppliers=(), publish=False)
    assert call(env, "admin", "post", f"/api/rfqs/{draft}/publish", json={}).status_code == 409   # chưa mời ai
    assert call(env, "rfq1", "get", f"/api/supplier/rfqs/{draft}").status_code == 404
    hidden = _rfq(env, publish=False)
    assert call(env, "rfq1", "get", f"/api/supplier/rfqs/{hidden}").status_code == 404           # chưa phát hành
    assert call(env, "rfq1", "post", f"/api/supplier/rfqs/{hidden}/quotes", json=_offer()).status_code == 404
    assert call(env, "org", "get", "/api/rfqs").status_code == 403
    assert call(env, "rfq1", "get", "/api/rfqs").status_code == 403


def test_rfq_suppliers_see_only_their_own(env):
    rfq = _rfq(env)
    env["state"]["rfq"] = rfq
    assert rfq in [r["RFQID"] for r in call(env, "rfq1", "get", "/api/supplier/rfqs").get_json()]
    assert rfq not in [r["RFQID"] for r in call(env, "rfq3", "get", "/api/supplier/rfqs").get_json()]
    assert call(env, "rfq3", "get", f"/api/supplier/rfqs/{rfq}").status_code == 404
    assert call(env, "rfq3", "post", f"/api/supplier/rfqs/{rfq}/quotes", json=_offer()).status_code == 404
    _bid(env, "rfq1", rfq, _offer(price=1111))
    other = call(env, "rfq2", "get", f"/api/supplier/rfqs/{rfq}").get_json()
    assert other["Status"] == "Open" and other["Quotes"] == [] and "1111" not in str(other)
    assert [i["Quantity"] for i in other["Items"]] == [10, 4]
    assert "noi bo khong lo" not in str(other)
    assert [k for k in _keys(other) if any(w in k.lower() for w in RFQ_LEAKS)] == []


def test_rfq_quotes_are_versioned_and_hidden_until_close(env):
    rfq = env["state"]["rfq"]
    bad = lambda **body: call(env, "rfq2", "post", f"/api/supplier/rfqs/{rfq}/quotes", json=_offer(**body)).status_code
    assert bad(DeliveryDate=day(-1)) == 400
    assert bad(Items=[{"LineNo": 1, "UnitPrice": 5}]) == 400                  # thiếu dòng
    assert bad(Items=[{"LineNo": 1, "UnitPrice": 0}, {"LineNo": 2, "UnitPrice": 5}]) == 400
    assert bad(Items=[{"LineNo": 1, "UnitPrice": 5}, {"LineNo": 9, "UnitPrice": 5}]) == 400
    assert bad(Items=[{"LineNo": 1, "UnitPrice": 5, "VatRate": 101}, {"LineNo": 2, "UnitPrice": 5}]) == 400
    assert bad(LeadTimeDays=-1) == 400
    first = _bid(env, "rfq2", rfq, _offer(price=900))
    assert first["Version"] == 1
    again = _bid(env, "rfq2", rfq, _offer(price=900), ok=200)                 # bấm lại y hệt
    assert again["QuoteID"] == first["QuoteID"] and again["Version"] == 1
    second = _bid(env, "rfq2", rfq, _offer(price=800))
    assert second["Version"] == 2
    own = call(env, "rfq2", "get", f"/api/supplier/rfqs/{rfq}").get_json()["Quotes"]
    assert [(q["Version"], q["Items"][0]["UnitPrice"]) for q in own] == [(1, 900.0), (2, 800.0)]   # bản cũ giữ nguyên
    seen = adm(env, "get", f"/api/rfqs/{rfq}")
    assert seen["PricesVisible"] is False and seen["Status"] == "Published"
    assert {(q["SupplierID"], q["Version"]) for q in seen["Quotes"]} == {("S-R1", 1), ("S-R2", 2)}
    assert all(set(q) == {"SupplierID", "SupplierName", "Version", "SubmittedAt"} for q in seen["Quotes"])
    assert "800" not in str(seen["Quotes"]) and "1111" not in str(seen["Quotes"])
    env["state"].update(old_quote=first["QuoteID"], quote=second["QuoteID"])
    assert _award(env, rfq, second["QuoteID"]).status_code == 409             # chưa đóng


def test_rfq_deadline_stops_quotes_and_opens_prices(env):
    rfq = env["state"]["rfq"]
    expire(env, rfq)
    assert call(env, "rfq1", "post", f"/api/supplier/rfqs/{rfq}/quotes", json=_offer(price=1)).status_code == 409
    seen = adm(env, "get", f"/api/rfqs/{rfq}")
    assert seen["Status"] == "Closed" and seen["PricesVisible"] is True
    assert [q["SupplierID"] for q in seen["Quotes"]] == ["S-R2", "S-R1"]      # rẻ trước
    cheapest = seen["Quotes"][0]
    assert cheapest["TotalAmount"] == 800 * 10 + 1600 * 4 and cheapest["TaxAmount"] == 800 + 512
    assert cheapest["Issues"] == []
    assert call(env, "rfq1", "get", f"/api/supplier/rfqs/{rfq}").get_json()["Status"] == "Closed"


def test_rfq_award_creates_exactly_one_order(env):
    rfq, quote = env["state"]["rfq"], env["state"]["quote"]
    before = _po_count(env)
    assert _award(env, rfq, quote, who="admin").status_code == 403            # người tạo không tự trao
    assert _award(env, rfq, quote, reason=" ").status_code == 400
    assert _award(env, rfq, env["state"]["old_quote"]).status_code == 409     # bản đã bị thay
    assert _award(env, rfq, 999999).status_code == 404
    assert _po_count(env) == before
    r = _award(env, rfq, quote)
    assert r.status_code == 201, r.get_json()
    poid = r.get_json()["POID"]
    again = _award(env, rfq, quote)
    assert again.status_code == 200 and again.get_json()["POID"] == poid
    other = sql(env, "SELECT q.id FROM quote q JOIN supplier s ON s.id=q.supplier_id JOIN rfq r ON r.id=q.rfq_id "
                     "WHERE r.code=%s AND s.code='S-R1'", (rfq,))[0]["id"]
    assert _award(env, rfq, other).status_code == 409
    assert _po_count(env) == before + 1
    po = next(p for p in adm(env, "get", "/api/purchase-orders") if p["POID"] == poid)
    assert po["SupplierID"] == "S-R2" and po["Status"] == "Ordered"
    lines = sql(env, "SELECT i.quantity, i.unit_price, i.vat_rate, po.expected_date FROM purchase_order_item i "
                     "JOIN purchase_order po ON po.id=i.po_id WHERE po.code=%s ORDER BY i.line_no", (poid,))
    assert [(l["quantity"], float(l["unit_price"]), float(l["vat_rate"])) for l in lines] == [(10, 800, 10), (4, 1600, 8)]
    assert lines[0]["expected_date"].isoformat() == day(15)
    seen = adm(env, "get", f"/api/rfqs/{rfq}")
    assert seen["Status"] == "Awarded" and seen["Award"]["POID"] == poid and seen["Award"]["SupplierID"] == "S-R2"
    won = call(env, "rfq2", "get", f"/api/supplier/rfqs/{rfq}").get_json()
    assert won["Status"] == "Won" and won["POID"] is None                     # PO chưa gửi
    assert call(env, "rfq1", "get", f"/api/supplier/rfqs/{rfq}").get_json()["Status"] == "Lost"
    adm(env, "patch", f"/api/purchase-orders/{poid}/status", json={"Status": "Sent"})
    assert call(env, "rfq2", "get", f"/api/supplier/rfqs/{rfq}").get_json()["POID"] == poid
    assert call(env, "admin", "post", f"/api/rfqs/{rfq}/cancel", json={"Reason": "x"}).status_code == 409


def test_rfq_invalid_quote_cannot_win(env):
    rfq = _rfq(env)
    body = _offer()
    body["Items"][1]["MinQuantity"] = 5                                        # cần 4, tối thiểu 5
    too_many = _bid(env, "rfq1", rfq, body)["QuoteID"]
    stale = _bid(env, "rfq2", rfq)["QuoteID"]
    expire(env, rfq)
    execute(env, "UPDATE quote SET delivery_date = CURRENT_DATE - INTERVAL 1 DAY WHERE id=%s", (stale,))
    before = _po_count(env)
    issues = {q["SupplierID"]: q["Issues"] for q in adm(env, "get", f"/api/rfqs/{rfq}")["Quotes"]}
    assert issues["S-R1"] and issues["S-R2"]
    assert _award(env, rfq, too_many).status_code == 409
    assert _award(env, rfq, stale).status_code == 409
    assert _po_count(env) == before


def test_rfq_close_early_and_cancel(env):
    rfq = _rfq(env)
    post = lambda action, **body: call(env, "admin", "post", f"/api/rfqs/{rfq}/{action}", json=body)
    assert post("close").status_code == 400                                    # thiếu lý do
    assert post("close", Reason="đủ báo giá").status_code == 200
    assert call(env, "rfq1", "post", f"/api/supplier/rfqs/{rfq}/quotes", json=_offer()).status_code == 409
    assert adm(env, "get", f"/api/rfqs/{rfq}")["PricesVisible"] is True
    assert post("cancel", Reason="đổi kế hoạch").status_code == 200
    assert post("publish").status_code == 409
    assert call(env, "rfq1", "get", f"/api/supplier/rfqs/{rfq}").get_json()["Status"] == "Cancelled"


def test_rfq_from_requisition(env):
    pr = adm(env, "post", "/api/purchase-requisitions", json={"Items": [{"ProductID": "P-T2", "Quantity": 7}],
                                                             "Reason": "bổ sung"})["PRID"]
    body = {"Title": "Theo PR", "Deadline": later(), "Suppliers": ["S-R1"], "PRID": pr}
    assert call(env, "admin", "post", "/api/rfqs", json=body).status_code == 409             # PR chưa duyệt
    assert call(env, "boss", "patch", f"/api/purchase-requisitions/{pr}/status",
                json={"Status": "Approved"}).status_code == 200
    rfq = adm(env, "post", "/api/rfqs", json=body)["RFQID"]
    assert call(env, "admin", "post", "/api/rfqs", json=body).status_code == 409             # đã có RFQ đang chạy
    adm(env, "post", f"/api/rfqs/{rfq}/publish", json={})
    quote = _bid(env, "rfq1", rfq, {"DeliveryDate": day(9), "Items": [{"LineNo": 1, "UnitPrice": 500}]})["QuoteID"]
    expire(env, rfq)
    assert _award(env, rfq, quote).status_code == 201
    pr_row = next(p for p in adm(env, "get", "/api/purchase-requisitions") if p["PRID"] == pr)
    assert pr_row["Status"] == "Converted"


@pytest.mark.parametrize("attempt", range(5))
def test_rfq_concurrent_awards_make_one_order(env, attempt):
    rfq = _rfq(env)
    one, two = _bid(env, "rfq1", rfq)["QuoteID"], _bid(env, "rfq2", rfq, _offer(price=999))["QuoteID"]
    expire(env, rfq)
    before = _po_count(env)
    job = lambda quote: ("boss", "post", f"/api/rfqs/{rfq}/award", {"QuoteID": quote, "Reason": "đua"})
    results = _race(env, [job(one), job(two)])
    assert sorted(code for code, _ in results) == [201, 409], results
    results = _race(env, [job(one), job(one)]) if results[0][0] == 201 else _race(env, [job(two), job(two)])
    assert [code for code, _ in results] == [200, 200], results
    assert _po_count(env) == before + 1


def test_rfq_concurrent_quotes_keep_distinct_versions(env):
    rfq = _rfq(env)
    job = lambda price: ("rfq1", "post", f"/api/supplier/rfqs/{rfq}/quotes", _offer(price=price))
    results = _race(env, [job(100), job(200), job(300)])
    assert sorted(body["Version"] for code, body in results if code == 201) == [1, 2, 3], results


# ── Phase 3.3: giao hàng nhiều đợt ─────────────────────────────────────────
def _accepted(env, sku, qty, stock=None, warehouses=("W-S2A",)):
    s2_product(env, sku, stock=qty if stock is None else stock, warehouses=warehouses)
    order = s2_order(env, sku, qty)
    assert status(env, order, "Accepted").status_code == 200
    return order


def _ships(env, order, who="admin"):
    return call(env, who, "get", f"/api/orders/{order}/shipments").get_json()


def _plan(env, order, qty, warehouse="W-S2A", line=1):
    return call(env, "admin", "post", f"/api/orders/{order}/shipments",
                json={"WarehouseID": warehouse, "Items": [{"LineNo": line, "Quantity": qty}]})


def _move(env, shipment, to, **extra):
    return call(env, "admin", "patch", f"/api/shipments/{shipment}/status", json={"Status": to, **extra})


def _dispatch(env, shipment):
    for step in ("Picking", "Packed", "Dispatched"):
        r = _move(env, shipment, step)
        assert r.status_code == 200, (step, r.get_json())
    return r.get_json()


def _order_status(env, order):
    return call(env, "admin", "get", f"/api/orders/{order}").get_json()["Status"]


def _revenue(env):
    return adm(env, "get", "/api/dashboard/summary")["totals"]["Revenue"]


def test_ship_in_two_batches(env):
    order = _accepted(env, "SH-A", 10)
    view = _ships(env, order)
    assert view["State"] == "NotShipped" and view["Plannable"] == [{"LineNo": 1, "WarehouseID": "W-S2A", "Quantity": 10}]
    assert _plan(env, order, 11).status_code == 409
    assert _plan(env, order, 0).status_code == 400
    assert _plan(env, order, 1, line=9).status_code == 409
    first = _plan(env, order, 4).get_json()["ShipmentID"]
    assert _order_status(env, order) == "Processing"
    assert _plan(env, order, 7).status_code == 409                          # 4 đã nằm trong đợt đang mở
    assert balance(env, "SH-A") == (10, 10)                                 # lập đợt chưa trừ kho
    assert _move(env, first, "Dispatched").status_code == 409               # không nhảy bước
    _dispatch(env, first)
    assert balance(env, "SH-A") == (6, 6)
    assert _move(env, first, "Dispatched").status_code == 200               # gọi lại không trừ lần hai
    assert balance(env, "SH-A") == (6, 6)
    assert _move(env, first, "Cancelled", Reason="x").status_code == 409
    view = _ships(env, order)
    assert view["State"] == "PartiallyShipped"
    line = view["Lines"][0]
    assert (line["Ordered"], line["Shipped"], line["Planned"], line["Remaining"]) == (10, 4, 0, 6)
    second = _plan(env, order, 6).get_json()["ShipmentID"]
    _dispatch(env, second)
    assert balance(env, "SH-A") == (0, 0) and _order_status(env, order) == "Completed"
    assert _ships(env, order)["State"] == "Shipped"
    for shipment in (first, second):
        assert _move(env, shipment, "Delivered").status_code == 200
    assert _ships(env, order)["State"] == "Delivered"
    assert_reservations_clean(env)


def test_cancel_shipment_frees_the_plan_but_keeps_the_hold(env):
    order = _accepted(env, "SH-B", 5)
    shipment = _plan(env, order, 5).get_json()["ShipmentID"]
    assert _move(env, shipment, "Cancelled").status_code == 400             # thiếu lý do
    assert status(env, order, "Completed").status_code == 409               # còn đợt đang mở
    assert _move(env, shipment, "Cancelled", Reason="soạn nhầm").status_code == 200
    assert balance(env, "SH-B") == (5, 5)
    assert _move(env, shipment, "Picking").status_code == 409
    assert _plan(env, order, 5).status_code == 201


def test_complete_button_ships_only_the_rest(env):
    order = _accepted(env, "SH-C", 8)
    _dispatch(env, _plan(env, order, 3).get_json()["ShipmentID"])
    assert status(env, order, "Completed").status_code == 200
    assert balance(env, "SH-C") == (0, 0)
    assert sorted(s["Items"][0]["Quantity"] for s in _ships(env, order)["Shipments"]) == [3, 5]
    assert_reservations_clean(env)


def test_cancel_before_any_dispatch(env):
    order = _accepted(env, "SH-D", 4)
    shipment = _plan(env, order, 4).get_json()["ShipmentID"]
    assert status(env, order, "Cancelled").status_code == 200
    assert balance(env, "SH-D") == (4, 0)
    assert [s["Status"] for s in _ships(env, order)["Shipments"]] == ["Cancelled"]
    assert _move(env, shipment, "Picking").status_code == 409
    assert _plan(env, order, 1).status_code == 409


def test_close_short_releases_only_the_unshipped_part(env):
    revenue = _revenue(env)
    order = _accepted(env, "SH-E", 10)                                       # 10 x 1000, VAT theo sản phẩm
    close = lambda **body: call(env, "admin", "post", f"/api/orders/{order}/close-short", json=body)
    assert close(Reason="x").status_code == 409                              # chưa giao gì => hủy đơn
    _dispatch(env, _plan(env, order, 4).get_json()["ShipmentID"])
    open_one = _plan(env, order, 2).get_json()["ShipmentID"]
    assert status(env, order, "Cancelled").status_code == 409
    assert close().status_code == 400
    r = close(Reason="khách không lấy phần còn lại")
    assert r.status_code == 200, r.get_json()
    assert balance(env, "SH-E") == (6, 0) and _order_status(env, order) == "Completed"
    assert close(Reason="lại").status_code == 409
    view = _ships(env, order)
    rate = float(call(env, "admin", "get", f"/api/orders/{order}").get_json()["Items"][0]["VatRate"])
    assert view["Closure"]["ReducedSubtotal"] == 6000 and view["Closure"]["ReducedVat"] == 6000 * rate / 100
    assert {s["ShipmentID"]: s["Status"] for s in view["Shipments"]}[open_one] == "Cancelled"
    assert _revenue(env) == revenue + 4000
    ret = lambda qty: call(env, "admin", "post", "/api/returns",
                           json={"OriginalOrderID": order, "Quantity": qty, "Reason": "lỗi"})
    assert ret(5).status_code in (400, 409)                                  # chỉ giao 4
    assert call(env, "admin", "get", f"/api/orders/{order}").get_json()["Items"][0]["DeliveredQuantity"] == 4
    assert ret(4).status_code == 201
    assert sql(env, "SELECT * FROM v_over_shipped") == []
    assert_reservations_clean(env)


def test_shipment_visibility(env):
    order = _accepted(env, "SH-F", 2)
    _plan(env, order, 2)
    mine = _ships(env, order, who="org")
    owner = call(env, "admin", "get", f"/api/orders/{order}").get_json()["CustomerID"]
    if owner == "ORG-T1":
        assert "Plannable" not in mine and "W-S2A" not in str(mine)
    other = _ships(env, order, who="iso_b")
    assert other["code"] == 404


def test_shipment_across_warehouses_and_double_dispatch(env):
    s2_product(env, "SH-G", stock=3, warehouses=("W-S2A",))
    adm(env, "post", "/api/inventory", json={"ProductID": "SH-G", "WarehouseID": "W-T1", "QuantityAvailable": 3})
    order = s2_order(env, "SH-G", 6)
    assert status(env, order, "Accepted").status_code == 200
    assert _plan(env, order, 4).status_code == 409                          # kho này chỉ giữ 3
    one = _plan(env, order, 3).get_json()["ShipmentID"]
    two = _plan(env, order, 3, warehouse="W-T1").get_json()["ShipmentID"]
    for shipment in (one, two):
        _move(env, shipment, "Picking")
        _move(env, shipment, "Packed")
    job = lambda sid: ("admin", "patch", f"/api/shipments/{sid}/status", {"Status": "Dispatched"})
    assert [code for code, _ in _race(env, [job(one), job(one), job(two), job(two)])] == [200] * 4
    assert balance(env, "SH-G") == (0, 0) and _order_status(env, order) == "Completed"
    assert_reservations_clean(env)


def test_shipment_migrations_can_run_again(env):
    """026-030 chạy lại được trên DB đã có đợt giao."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import migrate
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM schema_version WHERE version BETWEEN 26 AND 30")
        conn.commit()
        cur.close()
        assert migrate.migrate(conn, out=lambda *_: None) == [26, 27, 28, 29, 30]
    finally:
        conn.close()
    assert sql(env, "SELECT * FROM v_over_shipped") == []


# ── Phase 3.4: vị trí trong kho ────────────────────────────────────────────
def _bins(env, sku, wh="W-S2A"):
    """{mã vị trí: số lượng} của một sản phẩm."""
    data = adm(env, "get", f"/api/warehouses/{wh}/locations")
    return {loc["Code"]: s["Quantity"] for loc in data for s in loc["Stock"] if s["ProductID"] == sku}


def _location(env, code, wh="W-S2A", **extra):
    return call(env, "admin", "post", f"/api/warehouses/{wh}/locations", json={"Code": code, **extra})


def _transfer(env, sku, src, dst, qty, key, wh="W-S2A"):
    return call(env, "admin", "post", f"/api/warehouses/{wh}/transfers",
                json={"ProductID": sku, "FromLocation": src, "ToLocation": dst, "Quantity": qty, "RequestKey": key})


def _bin_drift(env):
    return sql(env, "SELECT * FROM v_bin_reconciliation WHERE drift<>0")


def test_location_codes_are_unique_per_warehouse(env):
    s2_product(env, "BIN-A", stock=1, warehouses=("W-S2A",))
    assert _location(env, "A-01", Zone="A", Rack="1").status_code == 201
    assert _location(env, "A-01").status_code == 409
    assert _location(env, "DEFAULT").status_code == 409
    assert _location(env, "a b/c").status_code == 400
    assert _location(env, "A-01", wh="W-T1").status_code == 201
    assert _location(env, "A-01", wh="NOPE").status_code == 404


def test_transfer_keeps_total_and_cannot_exceed_the_source(env):
    s2_product(env, "BIN-B", stock=10, warehouses=("W-S2A",))
    _location(env, "B-01")
    assert _bins(env, "BIN-B") == {"DEFAULT": 10}
    flow = adm(env, "get", "/api/dashboard/summary")["goodsFlow"]
    first = _transfer(env, "BIN-B", "DEFAULT", "B-01", 4, "k-b1")
    assert first.status_code == 201, first.get_json()
    again = _transfer(env, "BIN-B", "DEFAULT", "B-01", 4, "k-b1")
    assert again.status_code == 200 and again.get_json()["TransferID"] == first.get_json()["TransferID"]
    assert _transfer(env, "BIN-B", "DEFAULT", "B-01", 5, "k-b1").status_code == 409
    assert _bins(env, "BIN-B") == {"DEFAULT": 6, "B-01": 4} and balance(env, "BIN-B") == (10, 0)
    assert _transfer(env, "BIN-B", "B-01", "DEFAULT", 5, "k-b2").status_code == 409
    assert _transfer(env, "BIN-B", "B-01", "B-01", 1, "k-b3").status_code == 400
    assert _transfer(env, "BIN-B", "B-01", "DEFAULT", 0, "k-b4").status_code == 400
    assert _transfer(env, "BIN-B", "NOPE", "B-01", 1, "k-b5").status_code == 404
    rows = sql(env, "SELECT m.quantity_delta AS d FROM stock_movement m JOIN product p ON p.id=m.product_id "
                    "WHERE p.sku='BIN-B' AND m.movement_type='BinTransfer' ORDER BY m.id")
    assert [r["d"] for r in rows] == [-4, 4]
    assert adm(env, "get", "/api/dashboard/summary")["goodsFlow"] == flow      # không tính là nhập/xuất
    assert _bin_drift(env) == []


def test_reserved_stock_can_move_and_dispatch_takes_default_first(env):
    order = _accepted(env, "BIN-C", 6, stock=10)
    _location(env, "C-02")
    _location(env, "C-01")
    assert _transfer(env, "BIN-C", "DEFAULT", "C-02", 5, "k-c1").status_code == 201
    assert _transfer(env, "BIN-C", "DEFAULT", "C-01", 3, "k-c2").status_code == 201
    assert balance(env, "BIN-C") == (10, 6)
    _dispatch(env, _plan(env, order, 6).get_json()["ShipmentID"])
    assert _bins(env, "BIN-C") == {"C-02": 4}                    # DEFAULT 2, C-01 3, C-02 1
    picked = sql(env, "SELECT l.code, b.quantity_delta AS d FROM bin_movement b "
                      "JOIN stock_movement m ON m.id=b.movement_id JOIN warehouse_location l ON l.id=b.location_id "
                      "JOIN product p ON p.id=m.product_id WHERE p.sku='BIN-C' AND m.movement_type='SalesIssue'")
    assert {r["code"]: r["d"] for r in picked} == {"DEFAULT": -2, "C-01": -3, "C-02": -1}
    assert _bin_drift(env) == []


def test_deactivate_only_empty_locations(env):
    s2_product(env, "BIN-D", stock=3, warehouses=("W-S2A",))
    _location(env, "D-01")
    patch = lambda code, **body: call(env, "admin", "patch", f"/api/warehouses/W-S2A/locations/{code}", json=body)
    _transfer(env, "BIN-D", "DEFAULT", "D-01", 1, "k-d1")
    assert patch("D-01", Status="Inactive").status_code == 409
    assert patch("DEFAULT", Status="Inactive").status_code == 409
    assert _transfer(env, "BIN-D", "D-01", "DEFAULT", 1, "k-d2").status_code == 201
    assert patch("D-01", Status="Inactive", Shelf="3").status_code == 200
    assert _transfer(env, "BIN-D", "DEFAULT", "D-01", 1, "k-d3").status_code == 409


def test_concurrent_transfers_and_adjustment_keep_bins_equal_to_stock(env):
    s2_product(env, "BIN-E", stock=5, warehouses=("W-S2A",))
    for code in ("E-01", "E-02"):
        _location(env, code)
    job = lambda dst, key, qty=4: ("admin", "post", "/api/warehouses/W-S2A/transfers",
                                   {"ProductID": "BIN-E", "FromLocation": "DEFAULT", "ToLocation": dst,
                                    "Quantity": qty, "RequestKey": key})
    codes = sorted(code for code, _ in _race(env, [job("E-01", "k-e1"), job("E-02", "k-e2")]))
    assert codes == [201, 409] and balance(env, "BIN-E") == (5, 0)
    same = _race(env, [job("E-01", "k-e3", 1), job("E-01", "k-e3", 1)])     # gửi đúp cùng lúc
    assert sorted(code for code, _ in same) == [200, 201] and "DEFAULT" not in _bins(env, "BIN-E")
    row = next(r for r in adm(env, "get", "/api/inventory") if r["ProductID"] == "BIN-E")
    adm(env, "put", f"/api/inventory/{row['InventoryID']}",
        json={"ProductID": "BIN-E", "WarehouseID": "W-S2A", "QuantityAvailable": 2})
    assert sum(_bins(env, "BIN-E").values()) == 2 and _bin_drift(env) == []


def test_backfill_puts_existing_stock_in_default_and_reruns(env):
    import migrate
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM stock_detail")
        cur.execute("DELETE FROM schema_version WHERE version BETWEEN 35 AND 37")
        conn.commit()
        cur.close()
        assert migrate.migrate(conn, out=lambda *_: None) == [35, 36, 37]
    finally:
        conn.close()
    assert _bin_drift(env) == []


# ── 3.5: lô, hạn dùng, serial ──────────────────────────────────────────────
def _days(n):
    return (date.today() + timedelta(days=n)).isoformat()


def _tracked(env, sku, mode="lot", expiry=True):
    s2_product(env, sku)
    adm(env, "patch", f"/api/products/{sku}/tracking", json={"Mode": mode, "HasExpiry": expiry})


def _receive_lots(env, sku, lots, qty=None, po=None):
    qty = sum(l.get("Quantity", 1) for l in lots) if qty is None else qty
    po = po or s2_po(env, sku, qty)
    return call(env, "admin", "post", f"/api/purchase-orders/{po}/receipts",
                json={"WarehouseID": "W-S2A", "Items": [{"ProductID": sku, "QuantityReceived": qty, "Lots": lots}]})


def _lot(code, qty, days=None):
    return {"Code": code, "Quantity": qty, **({"ExpiryDate": _days(days)} if days is not None else {})}


def _lots(env, sku):
    """{mã lô: số lượng còn} của một sản phẩm."""
    return {r["LotCode"]: r["Quantity"] for r in adm(env, "get", f"/api/lots?ProductID={sku}")}


def _expire(env, sku, code):
    conn = env["get_connection"]()
    cur = conn.cursor()
    cur.execute("UPDATE lot l JOIN product p ON p.id=l.product_id SET l.expiry_date=%s WHERE p.sku=%s AND l.code=%s",
                (_days(-1), sku, code))
    conn.commit()
    cur.close()
    conn.close()


def _ship_all(env, sku, qty):
    order = s2_order(env, sku, qty)
    assert status(env, order, "Accepted").status_code == 200
    shipment = _plan(env, order, qty).get_json()["ShipmentID"]
    _dispatch(env, shipment)
    return order


def _no_untracked_detail(env):
    return sql(env, "SELECT d.* FROM stock_detail d JOIN product p ON p.id=d.product_id "
                    "WHERE p.tracking_mode<>'none' AND d.lot_id=0") == [] and _bin_drift(env) == []


def test_tracking_can_only_change_without_stock(env):
    s2_product(env, "LOT-A", stock=3)
    change = lambda **body: call(env, "admin", "patch", "/api/products/LOT-A/tracking", json=body)
    assert change(Mode="lot").status_code == 409
    assert change(Mode="batch").status_code == 400
    s2_product(env, "LOT-B")
    assert call(env, "admin", "patch", "/api/products/LOT-B/tracking", json={"Mode": "lot"}).status_code == 200
    listed = next(p for p in adm(env, "get", "/api/products") if p["ProductID"] == "LOT-B")
    assert listed["TrackingMode"] == "lot" and listed["HasExpiry"] is False
    assert call(env, "admin", "post", "/api/inventory",
                json={"ProductID": "LOT-B", "WarehouseID": "W-S2A", "QuantityAvailable": 1}).status_code == 409


def test_receipt_of_tracked_goods_needs_valid_lots(env):
    _tracked(env, "LOT-C")
    po = s2_po(env, "LOT-C", 10)
    bare = call(env, "admin", "post", f"/api/purchase-orders/{po}/receipts", json={"WarehouseID": "W-S2A"})
    assert bare.status_code == 400
    for lots in ([_lot("L1", 10)], [_lot("L1", 10, -1)], [_lot("L1", 4, 30)], [_lot("", 10, 30)],
                 [_lot("L1", 5, 30), _lot("L1", 5, 30)]):
        assert _receive_lots(env, "LOT-C", lots, qty=10, po=po).status_code == 400, lots
    assert balance(env, "LOT-C") == (0, 0)
    r = _receive_lots(env, "LOT-C", [_lot("L1", 4, 30), _lot("L2", 6, 60)], po=po)
    assert r.status_code == 201, r.get_json()
    assert _lots(env, "LOT-C") == {"L1": 4, "L2": 6}
    assert _receive_lots(env, "LOT-C", [_lot("L1", 1, 90)]).status_code == 409      # cùng mã, khác hạn
    assert _no_untracked_detail(env)


def test_serial_numbers_are_unique_single_units(env):
    _tracked(env, "SER-A", mode="serial", expiry=False)
    assert _receive_lots(env, "SER-A", [_lot("SN1", 2)]).status_code == 400
    assert _receive_lots(env, "SER-A", [{"Code": "SN1"}, {"Code": "SN2"}]).status_code == 201
    assert _receive_lots(env, "SER-A", [{"Code": "SN1"}]).status_code == 409
    order = _ship_all(env, "SER-A", 1)
    assert _lots(env, "SER-A") == {"SN2": 1}
    assert _receive_lots(env, "SER-A", [{"Code": "SN1"}]).status_code == 409         # đã bán vẫn không nhập mới
    trace = adm(env, "get", "/api/lots/trace?ProductID=SER-A&LotCode=SN1")
    assert [t["Quantity"] for t in trace] == [1, -1] and trace[-1]["OrderID"] == order
    assert _no_untracked_detail(env)


def test_issue_takes_earliest_expiry_and_never_expired(env):
    _tracked(env, "LOT-D")
    _receive_lots(env, "LOT-D", [_lot("LATE", 5, 90), _lot("SOON", 3, 10), _lot("DEAD", 4, 20)])
    _expire(env, "LOT-D", "DEAD")
    assert adm(env, "get", "/api/atp?product_id=LOT-D&quantity=9")["AvailableNow"] == 8
    too_many = s2_order(env, "LOT-D", 9)
    assert status(env, too_many, "Accepted").status_code == 409                      # 4 hết hạn không tính
    _ship_all(env, "LOT-D", 4)
    assert _lots(env, "LOT-D") == {"LATE": 4, "DEAD": 4}
    assert _no_untracked_detail(env)


def test_expiry_after_reservation_blocks_dispatch(env):
    _tracked(env, "LOT-E")
    _receive_lots(env, "LOT-E", [_lot("X", 2, 5)])
    order = s2_order(env, "LOT-E", 2)
    assert status(env, order, "Accepted").status_code == 200
    shipment = _plan(env, order, 2).get_json()["ShipmentID"]
    _expire(env, "LOT-E", "X")
    assert _move(env, shipment, "Picking").status_code == 200
    assert _move(env, shipment, "Packed").status_code == 200
    assert _move(env, shipment, "Dispatched").status_code == 409
    assert balance(env, "LOT-E") == (2, 2) and _no_untracked_detail(env)


def test_adjustments_and_write_off_of_tracked_goods(env):
    _tracked(env, "LOT-F")
    _receive_lots(env, "LOT-F", [_lot("A", 3, 10), _lot("B", 5, 40)])
    row = next(r for r in adm(env, "get", "/api/inventory") if r["ProductID"] == "LOT-F")
    put = lambda qty: call(env, "admin", "put", f"/api/inventory/{row['InventoryID']}",
                           json={"ProductID": "LOT-F", "WarehouseID": "W-S2A", "QuantityAvailable": qty})
    assert put(9).status_code == 409 and balance(env, "LOT-F") == (8, 0)
    off = lambda **body: call(env, "admin", "post", "/api/lots/write-off",
                              json={"ProductID": "LOT-F", "WarehouseID": "W-S2A", "LotCode": "B", "Quantity": 2,
                                    "Reason": "vỡ", **body})
    assert off(Reason="").status_code == 400
    assert off(Quantity=6).status_code == 409
    assert off().status_code == 201
    assert _lots(env, "LOT-F") == {"A": 3, "B": 3}
    assert put(4).status_code == 200 and _lots(env, "LOT-F") == {"A": 1, "B": 3}
    assert _no_untracked_detail(env)


def test_transfer_of_tracked_goods_names_the_lot(env):
    _tracked(env, "LOT-G")
    _receive_lots(env, "LOT-G", [_lot("A", 3, 10), _lot("B", 5, 40)])
    _location(env, "G-01")
    move = lambda key, **extra: call(env, "admin", "post", "/api/warehouses/W-S2A/transfers", json={
        "ProductID": "LOT-G", "FromLocation": "DEFAULT", "ToLocation": "G-01", "Quantity": 2, "RequestKey": key, **extra})
    assert move("k-g1").status_code == 400
    assert move("k-g2", LotCode="B").status_code == 201
    assert move("k-g2", LotCode="A").status_code == 409
    stock = {(l["Code"], s["LotCode"]): s["Quantity"] for l in adm(env, "get", "/api/warehouses/W-S2A/locations")
             for s in l["Stock"] if s["ProductID"] == "LOT-G"}
    assert stock == {("DEFAULT", "A"): 3, ("DEFAULT", "B"): 3, ("G-01", "B"): 2}
    assert _no_untracked_detail(env)


def test_return_goes_back_to_the_issued_lot(env):
    _tracked(env, "LOT-H")
    _receive_lots(env, "LOT-H", [_lot("A", 2, 10), _lot("B", 2, 40)])
    order = _ship_all(env, "LOT-H", 3)                       # A:2, B:1
    boss = lambda rid: adm_boss(env, rid)
    r = adm(env, "post", "/api/returns", json={"OriginalOrderID": order, "Quantity": 1, "Reason": "lỗi"})
    rid = r["ReturnID"]
    boss(rid)
    receive = lambda **body: call(env, "admin", "post", f"/api/returns/{rid}/receive", json=body)
    assert receive().status_code == 409                      # chưa biết trả lô nào
    assert receive(Lots=[{"Code": "KHAC", "Quantity": 1}]).status_code == 409
    assert receive(Lots=[{"Code": "A", "Quantity": 1}]).status_code == 200
    assert _lots(env, "LOT-H") == {"A": 1, "B": 1}
    assert _no_untracked_detail(env)


def adm_boss(env, rid):
    r = call(env, "boss", "patch", f"/api/returns/{rid}/status", json={"Status": "Approved"})
    assert r.status_code == 200, r.get_json()


def test_direct_po_rejects_deleted_supplier(env):
    adm(env, "post", "/api/suppliers", json={"SupplierID": "S-GONE", "SupplierName": "NCC đã xóa",
                                             "ContactNumber": "2", "Location": "HN"})
    s2_product(env, "PO-GONE")
    adm(env, "delete", "/api/suppliers/S-GONE")
    r = call(env, "admin", "post", "/api/purchase-orders",
             json={"SupplierID": "S-GONE", "Items": [{"ProductID": "PO-GONE", "Quantity": 1}]})
    assert r.status_code == 400, r.get_json()


def test_only_one_migrate_runs_at_a_time(env):
    import migrate
    holder, other = env["get_connection"](), env["get_connection"]()
    try:
        cur = holder.cursor()
        cur.execute("SELECT GET_LOCK(%s, 0)", (migrate.LOCK_NAME,))
        assert cur.fetchall()[0][0] == 1
        with pytest.raises(SystemExit):
            migrate.migrate(other, out=lambda *_: None)
        cur.execute("SELECT RELEASE_LOCK(%s)", (migrate.LOCK_NAME,))
        cur.fetchall()
        cur.close()
        assert migrate.migrate(other, out=lambda *_: None) == []
    finally:
        holder.close()
        other.close()


def test_movement_check_migration_reruns_on_existing_ledger(env):
    """TiDB báo vi phạm giả khi thêm CHECK có OR (không bọc ngoặc) lên bảng đã có dữ liệu."""
    import migrate
    assert sql(env, "SELECT COUNT(*) AS n FROM stock_movement")[0]["n"] > 0
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM schema_version WHERE version IN (35, 49)")   # 049 mở rộng cùng ràng buộc nên phải chạy sau
        conn.commit()
        cur.close()
        assert migrate.migrate(conn, out=lambda *_: None) == [35, 49]
    finally:
        conn.close()


# ── Phase 4.0: thu tiền, lý do từ chối, nhu cầu, lead time ──────────────────
def _invoice(env, order):
    return next(r for r in adm(env, "get", "/api/receivables") if r["OrderID"] == order)


def _pay(env, invoice, amount, key, who="admin", **extra):
    return call(env, who, "post", f"/api/invoices/{invoice}/payments",
                json={"Amount": amount, "Method": "BANK_TRANSFER", "ClientKey": key, **extra})


def test_p4_payments_partial_replay_void_and_cancel_guard(env):
    order = _accepted(env, "P4-PAY", 10)
    inv = _invoice(env, order)
    number, total = inv["InvoiceNo"], inv["Receivable"]
    assert total > 0 and inv["Paid"] == 0 and inv["Outstanding"] == total
    assert _pay(env, number, total + 1, "k-over").status_code == 409
    assert _pay(env, number, 0, "k-zero").status_code == 400
    assert _pay(env, number, 1000, "k1", who="org").status_code == 403
    assert call(env, "org", "get", "/api/receivables").status_code == 403
    first = _pay(env, number, 1000, "k1", ReferenceNo="FT001")
    assert first.status_code == 201, first.get_json()
    replay = _pay(env, number, 1000, "k1")                      # bấm hai lần / mạng gửi lại
    assert replay.status_code == 200 and replay.get_json()["PaymentID"] == first.get_json()["PaymentID"]
    assert _pay(env, number, 2000, "k1").status_code == 409     # cùng khóa, khác số tiền
    assert _invoice(env, order)["Paid"] == 1000 and _invoice(env, order)["Outstanding"] == total - 1000
    assert status(env, order, "Cancelled").status_code == 409   # còn tiền đã thu thì không hủy được
    pid = first.get_json()["PaymentID"]
    void = lambda **body: call(env, "admin", "post", f"/api/payments/{pid}/void", json=body)
    assert void().status_code == 400
    assert void(Reason="ghi nhầm").status_code == 200
    assert void(Reason="lại").status_code == 409
    assert _invoice(env, order)["Outstanding"] == total
    assert status(env, order, "Cancelled").status_code == 200
    assert _pay(env, number, 1000, "k2").status_code == 409     # hóa đơn đã hủy


def test_p4_two_full_payments_at_once_only_one_wins(env):
    order = _accepted(env, "P4-RACE", 3)
    inv = _invoice(env, order)
    jobs = [("admin", "post", f"/api/invoices/{inv['InvoiceNo']}/payments",
             {"Amount": inv["Receivable"], "Method": "CASH", "ClientKey": f"race-{i}"}) for i in range(4)]
    codes = sorted(code for code, _ in _race(env, jobs))
    assert codes.count(201) == 1 and set(codes) <= {201, 409}, codes
    assert _invoice(env, order)["Outstanding"] == 0


def test_p4_close_short_reduces_receivable_and_never_below_paid(env):
    order = _accepted(env, "P4-SHORT", 10)
    inv = _invoice(env, order)
    _dispatch(env, _plan(env, order, 4).get_json()["ShipmentID"])
    paid = _pay(env, inv["InvoiceNo"], inv["Receivable"], "short-full").get_json()["PaymentID"]
    close = lambda: call(env, "admin", "post", f"/api/orders/{order}/close-short", json={"Reason": "bỏ phần còn lại"})
    assert close().status_code == 409                            # đã thu nhiều hơn số còn phải thu
    adm(env, "post", f"/api/payments/{paid}/void", json={"Reason": "thu lại sau"})
    closed = close()
    assert closed.status_code == 200, closed.get_json()
    after = _invoice(env, order)
    assert after["Receivable"] == pytest.approx(inv["Receivable"] - closed.get_json()["ReducedTotal"])


def test_p4_rejection_reason_is_structured(env):
    s2_product(env, "P4-REJ", 0)
    order = s2_order(env, "P4-REJ", 5)
    reject = lambda **body: call(env, "boss", "patch", f"/api/orders/{order}/status",
                                 json={"Status": "Rejected", **body})
    assert reject(ReasonCode="BAD").status_code == 400
    assert reject(ReasonCode="OUT_OF_STOCK", Reason="hết hàng").status_code == 200
    lost = [r for r in adm(env, "get", "/api/demand/lost") if r["OrderID"] == order]
    assert lost == [{"OrderID": order, "ProductID": "P4-REJ", "Quantity": 5, "OrderDate": date.today().isoformat(),
                     "ReasonCode": "OUT_OF_STOCK", "Note": "hết hàng"}]


def test_p4_demand_counts_only_committed_orders_by_week(env):
    s2_product(env, "P4-DEM", 20)
    kept = s2_order(env, "P4-DEM", 3)
    cancelled = s2_order(env, "P4-DEM", 4)
    s2_order(env, "P4-DEM", 5)                                   # còn chờ duyệt
    for order in (kept, cancelled):
        assert status(env, order, "Accepted").status_code == 200
    assert status(env, cancelled, "Cancelled").status_code == 200
    body = adm(env, "get", "/api/demand?ProductID=P4-DEM&Weeks=4")
    assert [w["Quantity"] for w in body["Weeks"]] == [0, 0, 0, 3]
    monday = date.today() - timedelta(days=date.today().weekday())
    assert body["Weeks"][-1]["WeekStart"] == monday.isoformat()
    assert call(env, "admin", "get", "/api/demand?ProductID=P4-DEM&Weeks=999").status_code == 400
    assert call(env, "admin", "get", "/api/demand?ProductID=NOPE").status_code == 404
    assert call(env, "org", "get", "/api/demand?ProductID=P4-DEM").status_code == 403


def test_p4_demand_is_dated_by_the_day_the_customer_needs_it(env):
    s2_product(env, "P4-NEED", 20)
    monday = date.today() - timedelta(days=date.today().weekday())
    order = s2_order(env, "P4-NEED", 2, OrderDate=(monday - timedelta(days=21)).isoformat(),
                     RequestedDate=(monday - timedelta(days=7)).isoformat())
    assert status(env, order, "Accepted").status_code == 200
    body = adm(env, "get", "/api/demand?ProductID=P4-NEED&Weeks=4")
    assert [w["Quantity"] for w in body["Weeks"]] == [0, 0, 2, 0]


def test_p4_lead_time_uses_only_fully_received_lines(env):
    s2_product(env, "P4-LT", 0)
    part, full = s2_po(env, "P4-LT", 10), s2_po(env, "P4-LT", 6)
    for po, qty in ((part, 4), (full, 6)):
        adm(env, "post", f"/api/purchase-orders/{po}/receipts",
            json={"Items": [{"ProductID": "P4-LT", "QuantityReceived": qty}]})
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE purchase_order SET sent_at = sent_at - INTERVAL 9 DAY WHERE code=%s", (full,))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    row = next(r for r in adm(env, "get", "/api/lead-times") if r["ProductID"] == "P4-LT")
    assert (row["SupplierID"], row["Samples"], row["AverageDays"], row["MinDays"], row["MaxDays"]) == \
        ("S-S2", 1, 9, 9, 9)


def test_p4_purge_expired_tokens(env):
    import jobs
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO revoked_token (jti, expires_at) VALUES ('p4-old', '2000-01-01'), "
                    "('p4-new', '2999-01-01')")
        conn.commit()
        cur.close()
    finally:
        conn.close()
    assert jobs.purge_tokens() >= 1
    assert [r["jti"] for r in sql(env, "SELECT jti FROM revoked_token WHERE jti LIKE 'p4-%'")] == ["p4-new"]


def test_p4_logout_stores_token_expiry(env):
    token = login(env, "admin", ADMIN_PW).get_json()["access_token"]
    before = sql(env, "SELECT COUNT(*) AS n FROM revoked_token WHERE expires_at > UTC_TIMESTAMP() "
                      "AND expires_at < '2999-01-01'")[0]["n"]
    assert env["client"].post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert sql(env, "SELECT COUNT(*) AS n FROM revoked_token WHERE expires_at > UTC_TIMESTAMP() "
                    "AND expires_at < '2999-01-01'")[0]["n"] == before + 1


def test_p4_simulated_history_goes_through_the_app_and_stays_consistent(env, monkeypatch):
    import seed_simulated_sales as sim
    monkeypatch.setenv("DB_HOST", "127.0.0.1")
    sim.main(["--weeks", "4", "--seed", "3"])
    assert sql(env, "SELECT COUNT(*) AS n FROM sales_order o JOIN customer c ON c.id=o.customer_id "
                    "WHERE c.code='SIM-C1' AND o.order_date < CURDATE()")[0]["n"] > 0
    for view in ("v_stock_reconciliation", "v_reservation_reconciliation", "v_bin_reconciliation"):
        assert sql(env, f"SELECT COUNT(*) AS n FROM {view} WHERE drift<>0")[0]["n"] == 0
    assert sql(env, "SELECT COUNT(*) AS n FROM app_user WHERE username LIKE 'sim.%' AND status<>'Locked'")[0]["n"] == 0


# ── Phase 4.4: CTP (đáp ứng bằng sản xuất) ─────────────────────────────────
def workdays(start, count):
    """Ngày làm việc thứ `count` (1 = ngày làm việc đầu tiên từ `start`), nghỉ Chủ nhật."""
    day = start
    while True:
        if day.weekday() != 6:
            count -= 1
            if not count:
                return day
        day += timedelta(days=1)


def plant(env, tag, minutes_per_day=60, per_unit=10, components=((1, 100),), setup=0):
    """Một tổ máy riêng, một thành phẩm, nguyên liệu = [(định mức, tồn)]. Trả (sku, [sku nguyên liệu])."""
    s2_product(env, f"{tag}-FG")
    parts = []
    for n, (per, stock) in enumerate(components, 1):
        s2_product(env, f"{tag}-M{n}", stock)
        parts.append((f"{tag}-M{n}", per))
    adm(env, "post", "/api/work-centers", json={"WorkCenterID": f"WC-{tag}", "Name": tag, "WarehouseID": "W-S2A",
                                                "MinutesPerDay": minutes_per_day})
    adm(env, "put", f"/api/recipes/{tag}-FG", json={"WorkCenterID": f"WC-{tag}", "SetupMinutes": setup,
                                                    "MinutesPerUnit": per_unit,
                                                    "Items": [{"ProductID": s, "Quantity": q} for s, q in parts]})
    return f"{tag}-FG", [s for s, _ in parts]


def ctp(env, sku, qty, **extra):
    query = "".join(f"&{k}={v}" for k, v in extra.items())
    return adm(env, "get", f"/api/ctp?product_id={sku}&quantity={qty}{query}")


def make(env, sku, qty, ok=(201,), **extra):
    return adm(env, "post", "/api/production-orders", ok=ok, json={"ProductID": sku, "Quantity": qty, **extra})


def stock_of(env, sku):
    row = sql(env, "SELECT COALESCE(SUM(b.on_hand),0) AS on_hand, COALESCE(SUM(b.reserved),0) AS reserved "
                   "FROM stock_balance b JOIN product p ON p.id=b.product_id WHERE p.sku=%s", (sku,))[0]
    return int(row["on_hand"]), int(row["reserved"])


def test_ctp_needs_a_recipe_and_never_relabels_atp(env):
    s2_product(env, "CTP-PLAIN", 5)
    body = ctp(env, "CTP-PLAIN", 8)
    assert body["Producible"] is False and body["EarliestDate"] is None


def test_ctp_recipe_rejects_nesting_tracked_parts_and_self(env):
    fg, (m1,) = plant(env, "CTP-R")
    s2_product(env, "CTP-R-TOP")
    s2_product(env, "CTP-R-LOT")
    adm(env, "patch", "/api/products/CTP-R-LOT/tracking", json={"Mode": "lot"})

    def put(sku, part):
        return call(env, "admin", "put", f"/api/recipes/{sku}",
                    json={"WorkCenterID": "WC-CTP-R", "MinutesPerUnit": 1, "Items": [{"ProductID": part, "Quantity": 1}]})

    assert put("CTP-R-TOP", fg).status_code == 409          # nguyên liệu không được có định mức
    assert put(m1, "CTP-R-TOP").status_code == 409          # đang là nguyên liệu thì không có định mức riêng
    assert put("CTP-R-TOP", "CTP-R-TOP").status_code == 400
    assert put("CTP-R-TOP", "CTP-R-LOT").status_code == 409
    assert call(env, "s1_mgr", "get", "/api/recipes").status_code == 403


def test_ctp_date_follows_material_and_capacity(env):
    today = date.today()
    fg, (m1,) = plant(env, "CTP-D", components=((2, 4),))   # 60 phút/ngày, 10 phút/sp, 2 NL/sp
    body = ctp(env, fg, 2)
    assert body["Producible"] and body["ToProduce"] == 2
    assert body["EarliestDate"] == workdays(today, 1).isoformat()

    short = ctp(env, fg, 12)                                 # cần 24 NL, có 4
    assert short["EarliestDate"] is None and short["Materials"][0]["Shortage"] == 20

    due = today + timedelta(days=10)
    po = s2_po(env, m1, 20, due.isoformat())
    assert ctp(env, fg, 12)["EarliestDate"] == workdays(due, 2).isoformat()      # 120 phút = 2 ngày
    later = today + timedelta(days=20)
    adm(env, "patch", f"/api/purchase-orders/{po}/expected-date",
        json={"ExpectedDate": later.isoformat(), "Reason": "NCC dời"})
    assert ctp(env, fg, 12)["EarliestDate"] == workdays(later, 2).isoformat()


def test_ctp_orders_share_capacity_and_cancel_frees_it(env):
    today = date.today()
    fg, _ = plant(env, "CTP-C")
    first, second = make(env, fg, 6), make(env, fg, 6)      # mỗi lệnh đúng một ngày công
    assert first["DueDate"] == workdays(today, 1).isoformat()
    assert second["DueDate"] == workdays(today, 2).isoformat()
    adm(env, "post", f"/api/production-orders/{first['ProductionOrderID']}/cancel", json={"Reason": "khách hủy"})
    assert make(env, fg, 6)["DueDate"] == workdays(today, 1).isoformat()


def test_ctp_materials_are_held_so_they_cannot_be_promised_twice(env):
    fg, (m1,) = plant(env, "CTP-H", components=((5, 10),))
    make(env, fg, 2)
    assert stock_of(env, m1) == (10, 10)
    assert adm(env, "get", f"/api/atp?product_id={m1}&quantity=1")["AvailableNow"] == 0
    assert make(env, fg, 1, ok=(409,))["code"] == 409
    order = s2_order(env, m1, 1)
    assert status(env, order, "Accepted").status_code == 409
    assert sql(env, "SELECT * FROM v_reservation_reconciliation WHERE drift <> 0") == []


def test_ctp_completion_consumes_material_and_receives_goods(env):
    fg, (m1, m2) = plant(env, "CTP-F", components=((2, 10), (1, 0)))
    due = date.today() + timedelta(days=5)
    po = s2_po(env, m2, 3, due.isoformat())
    mo = make(env, fg, 3)["ProductionOrderID"]
    assert stock_of(env, m1) == (10, 6) and stock_of(env, m2) == (0, 0)
    assert call(env, "admin", "post", f"/api/production-orders/{mo}/complete").status_code == 409   # NL chưa về
    assert stock_of(env, m1) == (10, 6)

    adm(env, "post", f"/api/purchase-orders/{po}/receipts",
        json={"Items": [{"ProductID": m2, "QuantityReceived": 3}], "WarehouseID": "W-S2A"})
    adm(env, "post", f"/api/production-orders/{mo}/complete")
    assert stock_of(env, m1) == (4, 0) and stock_of(env, m2) == (0, 0) and stock_of(env, fg) == (3, 0)
    assert call(env, "admin", "post", f"/api/production-orders/{mo}/complete").status_code == 409
    refs = {t["ReferenceID"] for t in adm(env, "get", "/api/inventory/transactions") if t["TransactionType"].startswith("Production")}
    assert mo in refs
    for view in ("v_stock_reconciliation", "v_reservation_reconciliation", "v_bin_reconciliation"):
        assert sql(env, f"SELECT * FROM {view} WHERE drift <> 0") == []


def test_ctp_open_production_is_supply_only_while_materials_are_on_time(env):
    today = date.today()
    fg, (m1,) = plant(env, "CTP-S", components=((1, 0),))
    po = s2_po(env, m1, 4, (today + timedelta(days=3)).isoformat())
    mo = make(env, fg, 4)
    atp = adm(env, "get", f"/api/atp?product_id={fg}&quantity=4")
    assert atp["EarliestDate"] == mo["DueDate"]
    assert [s["Type"] for s in atp["Sources"]] == ["Production"]
    again = ctp(env, fg, 4)                                   # đã có lệnh đang chạy: không cần sản xuất thêm
    assert again["ToProduce"] == 0 and again["EarliestDate"] == mo["DueDate"]

    adm(env, "patch", f"/api/purchase-orders/{po}/expected-date",
        json={"ExpectedDate": (today + timedelta(days=30)).isoformat(), "Reason": "NCC dời"})
    late = adm(env, "get", f"/api/atp?product_id={fg}&quantity=4")
    assert late["EarliestDate"] is None and late["Sources"][0]["ReasonCode"] == "MATERIAL_LATE"
    moved = adm(env, "post", f"/api/production-orders/{mo['ProductionOrderID']}/reschedule")
    assert moved["DueDate"] == workdays(today + timedelta(days=30), 1).isoformat()
    assert adm(env, "get", f"/api/atp?product_id={fg}&quantity=4")["EarliestDate"] == moved["DueDate"]


@pytest.mark.parametrize("attempt", range(4))
def test_ctp_concurrent_orders_do_not_double_book_a_work_center(env, attempt):
    tag = f"CTP-X{attempt}"
    first, _ = plant(env, tag)
    s2_product(env, f"{tag}-FG2")
    s2_product(env, f"{tag}-N", 100)
    adm(env, "put", f"/api/recipes/{tag}-FG2", json={"WorkCenterID": f"WC-{tag}", "MinutesPerUnit": 10,
                                                     "Items": [{"ProductID": f"{tag}-N", "Quantity": 1}]})
    jobs = [("admin", "post", "/api/production-orders", {"ProductID": sku, "Quantity": 6})
            for sku in (first, f"{tag}-FG2")]
    results = _race(env, jobs)
    assert [code for code, _ in results] == [201, 201], results
    booked = sql(env, "SELECT l.load_date, SUM(l.minutes) AS m FROM production_load l JOIN production_order o "
                      "ON o.id=l.production_order_id JOIN work_center w ON w.id=o.work_center_id "
                      "WHERE w.code=%s GROUP BY l.load_date", (f"WC-{tag}",))
    assert [int(r["m"]) for r in booked] == [60, 60]


def test_ctp_client_key_replays_the_same_order(env):
    fg, (m1,) = plant(env, "CTP-K")
    first = make(env, fg, 2, ClientKey="k-1")
    assert make(env, fg, 2, ok=(200,), ClientKey="k-1") == first
    assert stock_of(env, m1) == (100, 2)
    assert make(env, fg, 3, ok=(409,), ClientKey="k-1")["code"] == 409


# ── Phase 4.3: đánh giá nhà cung cấp ──────────────────────────────────────
def si_supplier(env, code):
    adm(env, "post", "/api/suppliers", json={"SupplierID": code, "SupplierName": f"NCC {code}",
                                             "ContactNumber": "0900", "Location": "HN",
                                             "Email": f"{code.lower()}@example.test"})


def si_po(env, supplier, sku, qty, due_ago, receipts=(), send=True, price=1000):
    """PO có hạn cách đây `due_ago` ngày; receipts = [(số lượng, cách đây mấy ngày)]."""
    poid = adm(env, "post", "/api/purchase-orders", json={
        "SupplierID": supplier, "WarehouseID": "W-S2A", "ExpectedDate": date.today().isoformat(),
        "Items": [{"ProductID": sku, "Quantity": qty, "UnitPrice": price}]})["POID"]
    if send:
        adm(env, "patch", f"/api/purchase-orders/{poid}/status", json={"Status": "Sent"})
    for got, _ in receipts:
        adm(env, "post", f"/api/purchase-orders/{poid}/receipts",
            json={"Items": [{"ProductID": sku, "QuantityReceived": got}]})
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        back = date.today() - timedelta(days=max(due_ago, 0) + 30)
        due = date.today() - timedelta(days=due_ago)
        cur.execute("UPDATE purchase_order SET order_date=%s, expected_date=%s, "
                    "sent_at=IF(sent_at IS NULL, NULL, %s) WHERE code=%s", (back, due, back, poid))
        cur.execute("SELECT g.id FROM goods_receipt g JOIN purchase_order p ON p.id=g.po_id "
                    "WHERE p.code=%s ORDER BY g.id", (poid,))
        for (grn,), (_, ago) in zip(cur.fetchall(), receipts):
            cur.execute("UPDATE goods_receipt SET received_at=%s WHERE id=%s",
                        (date.today() - timedelta(days=ago), grn))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return poid


def si_row(env, supplier, query=""):
    rows = adm(env, "get", f"/api/supplier-performance{query}")["Suppliers"]
    return next((r for r in rows if r["SupplierID"] == supplier), None)


def test_p43_delivery_metrics_count_partial_and_late_receipts(env):
    si_supplier(env, "SI-1")
    s2_product(env, "SI-A", 0)
    s2_product(env, "SI-B", 0)
    si_po(env, "SI-1", "SI-A", 10, 20, [(10, 25)])
    si_po(env, "SI-1", "SI-A", 10, 20, [(4, 22), (6, 15)])
    si_po(env, "SI-1", "SI-B", 10, 10, [(5, 12)])
    si_po(env, "SI-1", "SI-A", 10, -5)                                  # chưa đến hạn
    r = si_row(env, "SI-1")
    assert (r["DuePOs"], r["OnTimePOs"], r["OnTimeRate"], r["Enough"]) == (3, 1, 33.33, False)
    assert (r["CompletedPOs"], r["AvgDelayDays"], r["MedianDelayDays"]) == (2, 2.5, 2.5)
    assert (r["FillRate"], r["ReceivedQuantity"], r["OverdueOpenPOs"]) == (83.33, 25, 1)
    assert r["Risk"] is None and [f["Code"] for f in r["Flags"]] == ["OVERDUE_OPEN"]
    assert r["LeadTimeSamples"] is None                                  # chưa lọc sản phẩm: không trộn
    assert sum(m["Due"] for m in r["Trend"]) == 3 and sum(m["OnTime"] for m in r["Trend"]) == 1

    one = si_row(env, "SI-1", "?product_id=SI-B")
    assert (one["DuePOs"], one["OnTimeRate"], one["FillRate"]) == (1, 0, 50)
    assert one["LeadTimeSamples"] == 0 and one["LeadTimeAvgDays"] is None
    assert si_row(env, "SI-1", "?product_id=SI-A")["LeadTimeSamples"] == 2
    listed = next(s for s in adm(env, "get", "/api/suppliers") if s["SupplierID"] == "SI-1")
    assert (listed["OnTimeRate"], listed["OnTimeSample"]) == (33.33, 3)   # cùng một định nghĩa


def test_p43_moving_the_date_does_not_erase_lateness(env):
    si_supplier(env, "SI-2")
    s2_product(env, "SI-C", 0)
    po = si_po(env, "SI-2", "SI-C", 5, -10)
    adm(env, "patch", f"/api/purchase-orders/{po}/expected-date",
        json={"ExpectedDate": (date.today() + timedelta(days=20)).isoformat(), "Reason": "dời"})
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE po_expected_date_history h JOIN purchase_order_item i ON i.id=h.po_item_id "
                    "JOIN purchase_order p ON p.id=i.po_id SET h.old_date=%s WHERE p.code=%s",
                    (date.today() - timedelta(days=3), po))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    r = si_row(env, "SI-2")
    assert (r["DuePOs"], r["OnTimeRate"], r["OverdueOpenPOs"]) == (1, 0, 1)


def test_p43_unsent_and_refused_orders_are_not_delivery_failures(env):
    si_supplier(env, "SI-3")
    s2_product(env, "SI-D", 0)
    draft = si_po(env, "SI-3", "SI-D", 5, 10, send=False)
    refused = si_po(env, "SI-3", "SI-D", 5, 10)
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO po_supplier_response (po_id, kind, note) "
                    "SELECT id, 'REJECT', 'hết hàng' FROM purchase_order WHERE code=%s", (refused,))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    for po in (draft, refused):
        adm(env, "patch", f"/api/purchase-orders/{po}/status", json={"Status": "Cancelled"})
    r = si_row(env, "SI-3")
    assert (r["DuePOs"], r["OnTimeRate"], r["SentPOs"], r["RejectedPOs"]) == (0, None, 1, 1)
    listed = next(s for s in adm(env, "get", "/api/suppliers") if s["SupplierID"] == "SI-3")
    assert (listed["OnTimeRate"], listed["OnTimeSample"]) == (None, 0)


def test_p43_period_and_risk_level(env):
    si_supplier(env, "SI-4")
    s2_product(env, "SI-E", 0)
    for _ in range(5):
        si_po(env, "SI-4", "SI-E", 2, 100, [(2, 101)])
    si_po(env, "SI-4", "SI-E", 2, 500, [(2, 490)])                       # trễ, ngoài kỳ 12 tháng
    r = si_row(env, "SI-4")
    assert (r["DuePOs"], r["OnTimeRate"], r["Enough"], r["Risk"], r["Flags"]) == (5, 100, True, "LOW", [])
    assert si_row(env, "SI-4", "?months=24")["DuePOs"] == 6
    body = adm(env, "get", "/api/supplier-performance")
    assert body["Thresholds"]["MinSample"] == 5 and body["Months"] == 12


def test_p43_rfq_response_time_ignores_open_invitations(env):
    si_supplier(env, "SI-5")
    si_supplier(env, "SI-6")
    s2_product(env, "SI-F", 0)
    deadline = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rfq = adm(env, "post", "/api/rfqs", json={"Title": "giá SI-F", "Deadline": deadline, "Suppliers": ["SI-5", "SI-6"],
                                              "Items": [{"ProductID": "SI-F", "Quantity": 3}]})["RFQID"]
    adm(env, "post", f"/api/rfqs/{rfq}/publish", json={})
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE rfq SET published_at = published_at - INTERVAL 30 HOUR WHERE code=%s", (rfq,))
        cur.execute("INSERT INTO quote (rfq_id, supplier_id, version, delivery_date, submitted_at) "
                    "SELECT r.id, s.id, 1, %s, r.published_at + INTERVAL 6 HOUR FROM rfq r JOIN supplier s "
                    "ON s.code='SI-5' WHERE r.code=%s", (date.today() + timedelta(days=9), rfq))
        cur.execute("INSERT INTO quote_item (quote_id, rfq_item_id, unit_price, vat_rate) "
                    "SELECT q.id, i.id, 777, 8 FROM quote q JOIN rfq r ON r.id=q.rfq_id "
                    "JOIN rfq_item i ON i.rfq_id=r.id WHERE r.code=%s", (rfq,))
        conn.commit()
        a, b = si_row(env, "SI-5"), si_row(env, "SI-6")
        assert (a["RfqInvited"], a["RfqResponded"], a["RfqMedianHours"]) == (1, 1, 6)
        assert (b["RfqInvited"], b["RfqResponded"], b["RfqMedianHours"]) == (0, 0, None)
        prices = lambda: adm(env, "get", "/api/supplier-performance/prices?product_id=SI-F")
        assert prices() == []                                             # còn hạn nộp: không lộ giá
        cur.execute("UPDATE rfq SET deadline = UTC_TIMESTAMP() - INTERVAL 1 HOUR WHERE code=%s", (rfq,))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    assert si_row(env, "SI-6")["RfqInvited"] == 1
    assert [(p["SupplierID"], p["Source"], p["DocumentID"], p["UnitPrice"]) for p in prices()] == \
        [("SI-5", "QUOTE", rfq, 777)]


def test_p43_price_history_and_access(env):
    si_supplier(env, "SI-7")
    s2_product(env, "SI-G", 0)
    first = si_po(env, "SI-7", "SI-G", 1, 40, price=1000)
    second = si_po(env, "SI-7", "SI-G", 1, -3, price=1200)
    gone = si_po(env, "SI-7", "SI-G", 1, -3, price=5)
    adm(env, "patch", f"/api/purchase-orders/{gone}/status", json={"Status": "Cancelled"})
    si_po(env, "SI-7", "SI-G", 1, -3, send=False, price=6)
    rows = adm(env, "get", "/api/supplier-performance/prices?product_id=SI-G")
    assert [(r["DocumentID"], r["Source"], r["UnitPrice"]) for r in rows] == \
        [(first, "PO", 1000), (second, "PO", 1200)]
    get = lambda who, path: call(env, who, "get", path).status_code
    assert get("admin", "/api/supplier-performance?months=0") == 400
    assert get("admin", "/api/supplier-performance?months=abc") == 400
    assert get("admin", "/api/supplier-performance?product_id=NOPE") == 404
    assert get("admin", "/api/supplier-performance/prices") == 400
    assert get("org", "/api/supplier-performance") == 403
    assert get("org", "/api/supplier-performance/prices?product_id=SI-G") == 403


# ── Phase 4.2: đề xuất nhập hàng ──────────────────────────────────────────
def past_demand(env, sku, qty, days_ago):
    day_ = (date.today() - timedelta(days=days_ago)).isoformat()
    order = s2_order(env, sku, qty, OrderDate=day_)
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE sales_order SET status='Completed', requested_date=NULL WHERE code=%s", (order,))
        conn.commit()
        cur.close()
    finally:
        conn.close()


def rp_product(env, sku, stock=0, lead=10, history=True):
    s2_product(env, sku, stock)
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE supplier_product sp JOIN product p ON p.id=sp.product_id SET sp.lead_time_days=%s "
                    "WHERE p.sku=%s", (lead, sku))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    if history:
        for ago in (7, 14, 21, 28):
            past_demand(env, sku, 14, ago)


def rp(env, sku):
    return next(i for i in adm(env, "get", "/api/replenishment")["Items"] if i["ProductID"] == sku)


def decide(env, sku, ok=(201,), who="admin", **body):
    r = call(env, who, "post", f"/api/replenishment/{sku}/decision", json=body)
    assert r.status_code in ok, (r.status_code, r.get_json())
    return r.get_json()


def test_p42_suggestion_from_history_lead_time_and_stock(env):
    rp_product(env, "RP-1", 20)
    item = rp(env, "RP-1")
    assert (item["Status"], item["Basis"], item["DailyDemand"], item["LeadTimeDays"]) == ("REORDER", "HISTORY", 2, 10)
    assert (item["SafetyStock"], item["ReorderPoint"], item["Position"], item["SuggestedQuantity"]) == (26, 46, 20, 86)
    assert item["StockoutDate"] == (date.today() + timedelta(days=11)).isoformat()
    assert item["OrderByDate"] == (date.today() + timedelta(days=1)).isoformat()
    assert item["DaysOfInventory"] == 10 and item["StockoutRisk"] is False and item["Reasons"]
    adm(env, "put", "/api/replenishment/RP-1/policy",
        json={"MinOrderQty": 100, "PackSize": 12, "ServiceLevel": 95, "ReviewDays": 30})
    assert rp(env, "RP-1")["SuggestedQuantity"] == 108


def test_p42_position_counts_each_supply_and_demand_once(env):
    rp_product(env, "RP-2", 20)
    part = s2_po(env, "RP-2", 30, expected=(date.today() + timedelta(days=3)).isoformat())
    adm(env, "post", f"/api/purchase-orders/{part}/receipts",
        json={"Items": [{"ProductID": "RP-2", "QuantityReceived": 10}]})          # tồn 30, còn về 20
    s2_po(env, "RP-2", 5, send=False)                                            # chưa gửi
    adm(env, "post", "/api/purchase-requisitions", json={"Items": [{"ProductID": "RP-2", "Quantity": 7}]})
    accepted = s2_order(env, "RP-2", 4)
    assert status(env, accepted, "Accepted").status_code == 200                  # đã giữ
    s2_order(env, "RP-2", 6)                                                     # chờ duyệt
    item = rp(env, "RP-2")
    assert (item["OnHand"], item["Reserved"], item["Available"]) == (30, 4, 26)
    assert (item["Incoming"], item["Pipeline"], item["Committed"]) == (20, 12, 6)
    assert item["Position"] == 26 + 20 + 12 - 6


def test_p42_accept_makes_one_pending_request(env):
    rp_product(env, "RP-3", 20)
    first = decide(env, "RP-3", Decision="Accept", ClientKey="rp3-a")
    again = decide(env, "RP-3", ok=(200,), Decision="Accept", ClientKey="rp3-a")
    assert first["PRID"] == again["PRID"]
    decide(env, "RP-3", ok=(409,), Decision="Accept", ClientKey="rp3-b")          # đã đủ nhờ PR này
    rows = sql(env, "SELECT r.code, r.status, i.quantity FROM purchase_requisition r "
                    "JOIN purchase_requisition_item i ON i.pr_id=r.id JOIN product p ON p.id=i.product_id "
                    "WHERE p.sku='RP-3'")
    assert [(r["code"], r["status"], r["quantity"]) for r in rows] == [(first["PRID"], "Pending_Approval", 86)]
    log = next(d for d in adm(env, "get", "/api/replenishment/decisions") if d["ProductID"] == "RP-3")
    assert (log["Decision"], log["Quantity"], log["SuggestedQuantity"], log["PRID"]) == ("Accepted", 86, 86,
                                                                                        first["PRID"])
    assert rp(env, "RP-3")["Status"] == "OK"


def test_p42_two_accepts_at_once_make_one_request(env):
    rp_product(env, "RP-4", 20)
    codes = []
    def go(key):
        codes.append(call(env, "admin", "post", "/api/replenishment/RP-4/decision",
                          json={"Decision": "Accept", "ClientKey": key}).status_code)
    threads = [threading.Thread(target=go, args=(f"rp4-{n}",)) for n in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [201, 409]


def test_p42_dismiss_and_validation(env):
    rp_product(env, "RP-5", 20)
    decide(env, "RP-5", ok=(400,), Decision="Dismiss", ClientKey="rp5-a")          # thiếu lý do
    decide(env, "RP-5", Decision="Dismiss", Reason="chờ báo giá mới", ClientKey="rp5-b")
    item = rp(env, "RP-5")
    assert item["Status"] == "REORDER" and item["Dismissed"]["Reason"] == "chờ báo giá mới"
    decide(env, "RP-5", ok=(400,), Decision="Accept", Quantity=0, ClientKey="rp5-c")
    decide(env, "RP-5", ok=(400,), Decision="Maybe", ClientKey="rp5-d")
    decide(env, "RP-5", ok=(400,), Decision="Accept")
    decide(env, "NOPE", ok=(404,), Decision="Accept", ClientKey="rp5-e")
    decide(env, "RP-5", ok=(403,), who="org", Decision="Accept", ClientKey="rp5-f")
    assert call(env, "org", "get", "/api/replenishment").status_code == 403
    bad = {"MinOrderQty": 0, "PackSize": 0, "ServiceLevel": 95, "ReviewDays": 30}
    assert call(env, "admin", "put", "/api/replenishment/RP-5/policy", json=bad).status_code == 400
    assert call(env, "admin", "put", "/api/replenishment/RP-5/policy",
                json={**bad, "PackSize": 1, "ServiceLevel": 80}).status_code == 400


def test_p42_without_history_the_manual_threshold_is_used_and_labelled(env):
    rp_product(env, "RP-6", 20, history=False)
    item = rp(env, "RP-6")
    assert (item["Basis"], item["Status"], item["DailyDemand"], item["SafetyStock"], item["StockoutDate"]) == \
        ("MANUAL", "REORDER", None, None, None)
    assert item["SuggestedQuantity"] == 30                                     # ngưỡng tay 50 - vị thế 20
    conn = env["get_connection"]()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE product SET created_at = created_at - INTERVAL 120 DAY WHERE sku='RP-6'")
        conn.commit()
        cur.close()
    finally:
        conn.close()
    slow = rp(env, "RP-6")
    assert (slow["Status"], slow["SuggestedQuantity"]) == ("SLOW", 0)


def test_p42_excess_stock_and_manufactured_goods(env):
    rp_product(env, "RP-7", 500)
    assert (rp(env, "RP-7")["Status"], rp(env, "RP-7")["ExcessQuantity"]) == ("EXCESS", 140)
    fg, _ = plant(env, "RP-M")
    item = rp(env, fg)
    assert item["Manufactured"] is True
    decide(env, fg, ok=(409,), Decision="Accept", ClientKey="rpm-a")


# ── Phase 4.5: quy trình phê duyệt ────────────────────────────────────────
@pytest.fixture
def flow(env):
    """Ba admin: admin (người tạo), boss, third. Tắt quy trình sau mỗi test để không ảnh hưởng test khác."""
    if "third" not in env["state"]:
        assert _new_user(env, "third.admin", "admin").status_code == 201
        _as(env, "third", "third.admin")
        assert _new_user(env, "fourth.admin", "admin").status_code == 201
        _as(env, "fourth", "fourth.admin")
        s2_product(env, "WF-1")
    yield lambda doc, *steps: adm(env, "post", "/api/workflows", json={"DocType": doc, "Steps": list(steps)})
    for doc in ("PR", "PO"):
        adm(env, "post", f"/api/workflows/{doc}/disable", json={})


def step(approvers, minimum=0, hours=24, name="Duyệt"):
    return {"Name": name, "MinAmount": minimum, "DueHours": hours, "Approvers": list(approvers)}


def wf_pr(env, qty=2):
    return adm(env, "post", "/api/purchase-requisitions",
               json={"Items": [{"ProductID": "WF-1", "Quantity": qty}]})["PRID"]


def pr_state(env, prid):
    return sql(env, "SELECT status FROM purchase_requisition WHERE code=%s", (prid,))[0]["status"]


def inbox_row(env, doc, who="admin"):
    body = call(env, who, "get", "/api/approvals").get_json()
    return next(r for r in body["Pending"] + body["Recent"] if r["DocumentID"] == doc)


def act(env, who, doc, decision="Approve", **extra):
    row = inbox_row(env, doc)
    return call(env, who, "post", f"/api/approvals/{row['ApprovalID']}/decision",
                json={"Decision": decision, "StepNo": row["StepNo"], **extra})


def patch_pr(env, who, prid, value):
    return call(env, who, "patch", f"/api/purchase-requisitions/{prid}/status", json={"Status": value})


def test_p45_definition_rules_and_versions(env, flow):
    post = lambda **b: call(env, "admin", "post", "/api/workflows", json={"DocType": "PR", **b}).status_code
    assert post(Steps=[]) == 400
    assert post(Steps=[step(["org.manager"])]) == 400                     # không phải admin
    assert post(Steps=[step(["boss"], minimum=5)]) == 400                 # bước 1 phải từ 0
    assert post(Steps=[step(["boss", "boss"])]) == 400
    assert post(Steps=[step(["boss"], hours=0)]) == 400
    assert call(env, "org", "get", "/api/workflows").status_code == 403
    assert call(env, "org", "get", "/api/approvals").status_code == 403
    first = flow("PR", step(["boss"]))["Version"]
    old = wf_pr(env)
    assert flow("PR", step(["third.admin"]))["Version"] == first + 1
    assert act(env, "third", old).status_code == 403                      # chứng từ cũ giữ phiên bản cũ
    assert act(env, "boss", old).status_code == 200 and pr_state(env, old) == "Approved"


def test_p45_old_rules_apply_without_a_workflow_and_to_older_documents(env, flow):
    before = wf_pr(env)
    flow("PR", step(["third.admin"]))
    assert patch_pr(env, "admin", before, "Approved").status_code == 403   # vẫn cấm tự duyệt
    assert patch_pr(env, "boss", before, "Approved").status_code == 200


def test_p45_amount_adds_a_step_and_nobody_skips_it(env, flow):
    flow("PR", step(["boss", "third.admin", "admin"]), step(["boss", "third.admin"], minimum=5000, name="Giám đốc"))
    small, big = wf_pr(env, 2), wf_pr(env, 9)                             # giá niêm yết 1000
    assert (inbox_row(env, small)["StepCount"], inbox_row(env, big)["StepCount"]) == (1, 2)
    assert patch_pr(env, "fourth", big, "Approved").status_code == 403     # admin ngoài danh sách
    assert patch_pr(env, "admin", big, "Approved").status_code == 403      # người tạo
    assert patch_pr(env, "boss", big, "Approved").status_code == 200
    assert pr_state(env, big) == "Pending_Approval"
    assert patch_pr(env, "boss", big, "Approved").status_code == 403       # một người không duyệt hai bước
    row = inbox_row(env, big)
    stale = call(env, "third", "post", f"/api/approvals/{row['ApprovalID']}/decision",
                 json={"Decision": "Approve", "StepNo": 1})
    assert stale.status_code == 409
    assert act(env, "third", big).status_code == 200 and pr_state(env, big) == "Approved"
    history = adm(env, "get", f"/api/approvals/{row['ApprovalID']}")["History"]
    assert [(h["StepNo"], h["Action"], h["Actor"]) for h in history] == \
        [(1, "Approve", "boss"), (2, "Approve", "third.admin")]


def test_p45_return_edit_resubmit_and_reject(env, flow):
    flow("PR", step(["boss"]))
    pr = wf_pr(env, 8)
    assert act(env, "boss", pr, "Return").status_code == 400               # thiếu lý do
    assert act(env, "boss", pr, "Return", Note="mua ít thôi").status_code == 200
    assert pr_state(env, pr) == "Draft"
    assert patch_pr(env, "boss", pr, "Approved").status_code == 409        # không duyệt tắt bản đã trả
    redo = lambda who, qty: call(env, who, "post", f"/api/purchase-requisitions/{pr}/resubmit",
                                 json={"Items": [{"LineNo": 1, "Quantity": qty}]})
    assert inbox_row(env, pr)["ResubmitLines"] == [{"LineNo": 1, "ProductID": "WF-1", "Quantity": 8}]
    assert inbox_row(env, pr, "boss")["ResubmitLines"] == []
    returned_approval = inbox_row(env, pr)["ApprovalID"]
    approvals_of = lambda: sql(env, "SELECT COUNT(*) n FROM approval_instance a JOIN purchase_requisition p "
                                    "ON p.id=a.doc_id WHERE a.doc_type='PR' AND p.code=%s", (pr,))[0]["n"]
    approvals_before = approvals_of()
    assert redo("boss", 3).status_code == 403
    assert redo("admin", 0).status_code == 400
    assert redo("admin", 3).status_code == 200
    assert redo("admin", 3).status_code == 409
    assert inbox_row(env, pr)["Amount"] == 3000 and pr_state(env, pr) == "Pending_Approval"
    assert inbox_row(env, pr)["ApprovalID"] != returned_approval     # trình lại tạo phiên duyệt mới, không ghi đè bản đã trả
    assert approvals_of() == approvals_before + 1                    # đúng một phiên duyệt mới (lần trình lại thứ hai bị 409)
    assert sql(env, "SELECT status FROM approval_instance WHERE id=%s", (returned_approval,))[0]["status"] == "Returned"
    assert act(env, "boss", pr, "Reject", Note="không cần").status_code == 200
    assert pr_state(env, pr) == "Rejected"


def test_p45_delegation_is_dated_and_cannot_beat_self_approval(env, flow):
    flow("PR", step(["boss"]))
    pr = wf_pr(env)
    assert act(env, "fourth", pr).status_code == 403
    give = lambda who, to, start=0, end=5: call(env, who, "post", "/api/delegations", json={
        "ToUser": to, "StartDate": day(start), "EndDate": day(end), "Reason": "nghỉ phép"})
    assert give("boss", "boss").status_code == 400
    assert give("boss", "fourth.admin", 0, 200).status_code == 400
    assert give("boss", "admin").status_code == 201
    assert act(env, "admin", pr).status_code == 403                        # người tạo, dù được ủy quyền
    later_one = give("boss", "fourth.admin", 2, 5)
    assert later_one.status_code == 201 and act(env, "fourth", pr).status_code == 403
    now = give("boss", "fourth.admin").get_json()["DelegationID"]
    assert call(env, "third", "post", f"/api/delegations/{now}/revoke", json={}).status_code == 404
    assert act(env, "fourth", pr).status_code == 200
    body = adm(env, "get", f"/api/approvals/{inbox_row(env, pr)['ApprovalID']}")
    assert body["History"][0]["OnBehalfOf"] == "boss"
    for d in call(env, "boss", "get", "/api/delegations").get_json()["Delegations"]:
        assert call(env, "boss", "post", f"/api/delegations/{d['DelegationID']}/revoke", json={}).status_code == 200


def test_p45_locked_approver_cannot_keep_approving_through_a_delegate(env, flow):
    flow("PR", step(["third.admin"]))
    pr = wf_pr(env)
    given = call(env, "third", "post", "/api/delegations", json={
        "ToUser": "fourth.admin", "StartDate": day(0), "EndDate": day(1), "Reason": "đi công tác"})
    assert given.status_code == 201
    execute(env, "UPDATE app_user SET status='Locked' WHERE username='third.admin'")
    try:
        assert act(env, "fourth", pr).status_code == 403
    finally:
        execute(env, "UPDATE app_user SET status='Active' WHERE username='third.admin'")
    assert act(env, "fourth", pr).status_code == 200


def test_p45_purchase_order_cannot_be_sent_or_received_before_approval(env, flow):
    flow("PO", step(["boss"]), step(["third.admin"], minimum=1_000_000))
    po = s2_po(env, "WF-1", 4, send=False)
    send = lambda: call(env, "admin", "patch", f"/api/purchase-orders/{po}/status", json={"Status": "Sent"})
    receive = lambda: call(env, "admin", "post", f"/api/purchase-orders/{po}/receipts",
                           json={"Items": [{"ProductID": "WF-1", "QuantityReceived": 1}]})
    assert send().status_code == 409 and receive().status_code == 409
    assert call(env, "admin", "patch", f"/api/purchase-orders/{po}/receive", json={}).status_code == 409
    assert act(env, "boss", po, "Return", Note="x").status_code == 400
    assert act(env, "boss", po).status_code == 200
    assert send().status_code == 200 and receive().status_code == 201


def test_p45_rejected_order_is_cancelled_and_frees_its_requisition(env, flow):
    pr = wf_pr(env)
    assert patch_pr(env, "boss", pr, "Approved").status_code == 200
    flow("PO", step(["boss"]))
    po = adm(env, "post", "/api/purchase-orders", json={"SupplierID": "S-S2", "PRID": pr})["POID"]
    assert pr_state(env, pr) == "Converted"
    assert act(env, "boss", po, "Reject", Note="giá cao").status_code == 200
    assert sql(env, "SELECT status FROM purchase_order WHERE code=%s", (po,))[0]["status"] == "Cancelled"
    assert pr_state(env, pr) == "Approved"


def test_p45_overdue_is_flagged_and_cancel_closes_the_record(env, flow):
    flow("PR", step(["boss"], hours=1))
    pr = wf_pr(env)
    assert inbox_row(env, pr)["Overdue"] is False
    execute(env, "UPDATE approval_step SET due_at = due_at - INTERVAL 3 HOUR WHERE instance_id=%s",
            (inbox_row(env, pr)["ApprovalID"],))
    late = inbox_row(env, pr)
    assert late["Overdue"] is True and late["WaitingHours"] >= 2 and pr_state(env, pr) == "Pending_Approval"
    assert patch_pr(env, "admin", pr, "Cancelled").status_code == 200
    assert inbox_row(env, pr)["Status"] == "Cancelled"


def test_p45_two_approvers_at_once_count_one_step_each(env, flow):
    flow("PR", step(["boss", "third.admin"]))
    pr = wf_pr(env)
    codes = []
    threads = [threading.Thread(target=lambda w=w: codes.append(patch_pr(env, w, pr, "Approved").status_code))
               for w in ("boss", "third")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert 200 in codes
    assert sql(env, "SELECT COUNT(*) AS n FROM approval_action x JOIN approval_instance a ON a.id=x.instance_id "
                    "JOIN purchase_requisition r ON r.id=a.doc_id AND a.doc_type='PR' WHERE r.code=%s",
               (pr,))[0]["n"] == 1


# ── Phase 4.6: thanh toán VNPay sandbox ───────────────────────────────────
@pytest.fixture
def gateway(env, monkeypatch):
    """Bật VNPay với khóa giả; trả hàm gọi IPN được ký đúng (hoặc cố tình sai)."""
    import vnpay
    monkeypatch.setenv("VNPAY_TMN_CODE", "TESTTMN1")
    monkeypatch.setenv("VNPAY_HASH_SECRET", "test-secret")
    monkeypatch.setenv("VNPAY_RETURN_URL", "http://localhost:3000/")

    def ipn(txn, amount, code="00", state="00", secret="test-secret", tmn="TESTTMN1"):
        params = {"vnp_TmnCode": tmn, "vnp_TxnRef": txn, "vnp_Amount": str(int(round(amount * 100))),
                  "vnp_ResponseCode": code, "vnp_TransactionStatus": state, "vnp_TransactionNo": "14000001",
                  "vnp_BankCode": "NCB", "vnp_OrderInfo": "Thanh toan"}
        params["vnp_SecureHash"] = vnpay.digest(secret, vnpay.canonical(params))
        r = env["client"].get("/api/payments/vnpay/ipn", query_string=params)
        assert r.status_code == 200
        return r.get_json()["RspCode"]
    return ipn


def pay(env, order, who="org"):
    return call(env, who, "post", f"/api/orders/{order}/pay", json={})


def pay_state(env, order, who="org"):
    return call(env, who, "get", f"/api/orders/{order}/payment").get_json()


def test_p46_off_without_configuration(env, monkeypatch):
    monkeypatch.delenv("VNPAY_TMN_CODE", raising=False)
    order = _accepted(env, "VN-OFF", 2)
    assert pay_state(env, order)["Enabled"] is False
    assert pay(env, order).status_code == 503


def test_p46_only_the_owner_pays_and_ipn_books_once(env, gateway):
    order = _accepted(env, "VN-OK", 2)
    due = pay_state(env, order)["Outstanding"]
    assert due > 0 and pay(env, order, "admin").status_code == 403
    first, again = pay(env, order).get_json(), pay(env, order).get_json()
    assert first == again and first["PaymentUrl"].startswith("https://sandbox.vnpayment.vn/")
    txn = first["TxnRef"]
    assert gateway(txn, due, secret="wrong") == "97"
    assert gateway("SC-none", due) == "01"
    assert gateway(txn, due, tmn="OTHER") == "01"
    assert gateway(txn, due - 1) == "04"
    assert _invoice(env, order)["Paid"] == 0
    assert gateway(txn, due) == "00" and gateway(txn, due) == "02"
    invoice = _invoice(env, order)
    assert invoice["Paid"] == due and invoice["Outstanding"] == 0 and len(invoice["Payments"]) == 1
    result = call(env, "org", "get", f"/api/payments/vnpay/result/{txn}").get_json()
    assert result["Status"] == "Success" and result["OrderID"] == order
    assert pay(env, order).status_code == 409
    paid_id = invoice["Payments"][0]["PaymentID"]
    assert call(env, "admin", "post", f"/api/payments/{paid_id}/void", json={"Reason": "x"}).status_code == 409


def test_p46_other_customers_see_nothing(env, gateway):
    other = _new_org(env, "VNPay Other Co")
    s2_product(env, "VN-ISO", stock=5, warehouses=("W-S2A",))
    order = adm(env, "post", "/api/orders", json={
        "OrderDate": date.today().isoformat(), "ProductID": "VN-ISO", "Quantity": 1, "CustomerID": other})["OrderID"]
    assert status(env, order, "Accepted").status_code == 200
    assert pay(env, order).status_code == 404
    assert call(env, "org", "get", f"/api/orders/{order}/payment").status_code == 404
    mine = _accepted(env, "VN-MINE", 1)
    txn = pay(env, mine).get_json()["TxnRef"]
    execute(env, "UPDATE payment_transaction SET invoice_id=(SELECT s.id FROM sales_invoice s JOIN sales_order o "
                 "ON o.id=s.order_id WHERE o.code=%s) WHERE txn_ref=%s", (order, txn))
    assert call(env, "org", "get", f"/api/payments/vnpay/result/{txn}").status_code == 404
    assert call(env, "org", "get", "/api/payments/vnpay/transactions").status_code == 403


def test_p46_failed_payment_books_nothing_and_manual_vnpay_is_refused(env, gateway):
    order = _accepted(env, "VN-FAIL", 2)
    due = pay_state(env, order)["Outstanding"]
    number = _invoice(env, order)["InvoiceNo"]
    manual = call(env, "admin", "post", f"/api/invoices/{number}/payments",
                  json={"Amount": due, "Method": "VNPAY", "ClientKey": "vn-manual"})
    assert manual.status_code == 400
    txn = pay(env, order).get_json()["TxnRef"]
    assert gateway(txn, due, code="24", state="02") == "00"
    assert _invoice(env, order)["Paid"] == 0
    assert pay(env, order).get_json()["TxnRef"] != txn


def test_p46_money_that_cannot_be_booked_goes_to_review(env, gateway):
    order = _accepted(env, "VN-REVIEW", 2)
    due = pay_state(env, order)["Outstanding"]
    txn = pay(env, order).get_json()["TxnRef"]
    assert _pay(env, _invoice(env, order)["InvoiceNo"], due, "vn-cash-first").status_code == 201
    assert gateway(txn, due) == "00"
    row = next(t for t in adm(env, "get", "/api/payments/vnpay/transactions") if t["TxnRef"] == txn)
    assert row["Status"] == "Review" and row["Note"]
    assert _invoice(env, order)["Paid"] == due


def test_p46_expiry_late_ipn_and_concurrent_ipn(env, gateway):
    order = _accepted(env, "VN-LATE", 2)
    due = pay_state(env, order)["Outstanding"]
    old = pay(env, order).get_json()["TxnRef"]
    execute(env, "UPDATE payment_transaction SET expires_at = expires_at - INTERVAL 1 HOUR WHERE txn_ref=%s", (old,))
    assert pay_state(env, order)["Transactions"][0]["Status"] == "Expired"
    assert pay(env, order).get_json()["TxnRef"] != old
    codes = []
    threads = [threading.Thread(target=lambda: codes.append(gateway(old, due))) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert codes.count("00") == 1 and len(codes) == 3
    assert len(_invoice(env, order)["Payments"]) == 1


def test_p46_reconcile_books_what_the_gateway_confirms(env, gateway, monkeypatch):
    import vnpay
    order = _accepted(env, "VN-QUERY", 2)
    due = pay_state(env, order)["Outstanding"]
    txn = pay(env, order).get_json()["TxnRef"]
    answer = {}

    def fake(url, body):
        assert url == vnpay.QUERY_URL and body["vnp_TxnRef"] == txn
        reply = {"vnp_ResponseCode": "00", "vnp_TxnRef": txn, "vnp_Amount": str(int(round(due * 100))), **answer}
        return dict(reply, vnp_SecureHash=vnpay.pipe("test-secret", reply, vnpay.REPLY_FIELDS))
    monkeypatch.setattr(vnpay, "post_json", fake)
    check = lambda who="admin": call(env, who, "post", f"/api/payments/vnpay/transactions/{txn}/reconcile", json={})
    assert check("org").status_code == 403
    answer["vnp_TransactionStatus"] = "01"
    assert check().get_json()["Status"] == "Pending"
    answer.update(vnp_TransactionStatus="00", vnp_Amount="1")
    assert check().get_json()["Status"] == "Pending"
    del answer["vnp_Amount"]
    assert check().get_json()["Status"] == "Success"
    assert check().get_json()["Status"] == "Success" and len(_invoice(env, order)["Payments"]) == 1

    def down(url, body):
        raise OSError("timeout")
    monkeypatch.setattr(vnpay, "post_json", down)
    assert check().status_code == 502
