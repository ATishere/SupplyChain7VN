"""
Sinh lịch sử mua – bán MÔ PHỎNG để thử dự báo và tối ưu tồn (Phase 4). KHÔNG phải dữ liệu thật.

    python seed_simulated_sales.py [--weeks 104] [--seed 7]

Mọi chứng từ đi qua chính API của app (giữ hàng, hóa đơn, sổ kho, PO/GRN, thu tiền) rồi mới lùi ngày,
nên các view đối soát vẫn khớp. Mã bắt đầu bằng SIM-, tên có "[MÔ PHỎNG]". Cùng --seed cho cùng số liệu.
Nhật ký audit giữ thời điểm chạy thật.

Chỉ chạy với DB cục bộ (DB_HOST là 127.0.0.1 / localhost) để số giả không lẫn vào dữ liệu thật.
"""
import argparse
import math
import os
import random
import secrets
import sys
from datetime import date, datetime, timedelta

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import bcrypt
from dotenv import load_dotenv

load_dotenv()

TAG = "[MÔ PHỎNG]"
WAREHOUSE = "SIM-W1"
# mã: (đơn giá, kiểu nhu cầu, mức trung bình/tuần, NCC)
PRODUCTS = {
    "SIM-ON-DINH": (120000, "steady", 20, "SIM-S1"),
    "SIM-TANG": (250000, "trend", 12, "SIM-S1"),
    "SIM-TET": (90000, "seasonal", 15, "SIM-S2"),
    "SIM-LE-TE": (1500000, "intermittent", 3, "SIM-S2"),
    "SIM-MOI": (400000, "new", 10, "SIM-S1"),
    "SIM-GIAM": (60000, "declining", 25, "SIM-S2"),
}
SUPPLIERS = {"SIM-S1": (7, 2), "SIM-S2": (21, 5)}     # lead time trung bình, độ lệch (ngày)
# cột ngày cần lùi theo tuần mô phỏng
BACKDATE = {
    "sales_order": ("order_date", "created_at", "updated_at"),
    "sales_invoice": ("issue_date", "created_at"),
    "sales_shipment": ("shipped_at",),
    "stock_movement": ("created_at",),
    "payment": ("paid_at",),
    "purchase_order": ("order_date", "sent_at", "created_at", "updated_at"),
    "goods_receipt": ("received_at",),
}


def weekly_demand(kind, base, week, weeks, monday, rng):
    """Nhu cầu một tuần: trung bình theo kiểu sản phẩm, cộng nhiễu."""
    mean = float(base)
    if kind == "trend":
        mean *= 0.5 + week / weeks
    elif kind == "declining":
        mean *= 1.4 - week / weeks
    elif kind == "seasonal":                       # cao trước Tết (tháng 12 – giữa tháng 2), thấp sau Tết
        day = monday.timetuple().tm_yday
        mean *= 1 + 1.6 * math.exp(-((min(day, 365 - day + 20) - 20) / 30) ** 2)
    elif kind == "intermittent":
        return 0 if rng.random() < 0.65 else rng.randint(2, 12)
    elif kind == "new":
        if week < weeks - 16:
            return 0
        mean *= min(1.0, 0.3 + (week - (weeks - 16)) / 12)
    spike = 2.5 if rng.random() < 0.02 else 1.0
    return max(0, round(rng.gauss(mean, mean * 0.2) * spike))


class Simulator:
    def __init__(self):
        import app as app_module
        from db import get_connection
        app_module.limiter.enabled = False
        self.client = app_module.app.test_client()
        self.get_connection = get_connection
        self.tokens = {}

    def sql(self, query, params=()):
        conn = self.get_connection()
        cur = conn.cursor()
        try:
            cur.execute(query, params)
            rows = cur.fetchall() if cur.with_rows else []
            conn.commit()
            return rows
        finally:
            cur.close()
            conn.close()

    def call(self, who, method, path, **kw):
        r = getattr(self.client, method)(path, headers={"Authorization": f"Bearer {self.tokens[who]}"}, **kw)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"{method.upper()} {path} -> {r.status_code}: {r.get_json()}")
        return r.get_json()

    def setup(self):
        if self.sql("SELECT 1 FROM product WHERE sku LIKE 'SIM-%' LIMIT 1"):
            return False
        password = secrets.token_urlsafe(16)          # tài khoản chỉ dùng trong lần chạy, khóa lại khi xong
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(8)).decode()
        for who in ("sim.admin", "sim.boss"):
            self.sql("INSERT INTO app_user (username, password_hash, account_type, role_code, full_name) "
                     "VALUES (%s, %s, 'internal', 'admin', %s)", (who, hashed, f"{TAG} {who}"))
            r = self.client.post("/api/auth/login", json={"username": who, "password": password})
            self.tokens[who.split(".")[1]] = r.get_json()["access_token"]
        for code in SUPPLIERS:
            self.call("admin", "post", "/api/suppliers", json={
                "SupplierID": code, "SupplierName": f"{TAG} {code}", "ContactNumber": "0900000000", "Location": TAG})
        self.call("admin", "post", "/api/warehouses", json={
            "WarehouseID": WAREHOUSE, "WarehouseName": f"{TAG} Kho", "Location": TAG, "Capacity": 1000000})
        for sku, (price, _, _, supplier) in PRODUCTS.items():
            self.call("admin", "post", "/api/products", json={
                "ProductID": sku, "ProductName": f"{TAG} {sku}", "Category": "Mô phỏng", "UnitPrice": price,
                "SupplierID": supplier, "Unit": "Cái"})
        self.sql("INSERT INTO customer (code, name, customer_type, address, phone, status) "
                 "VALUES ('SIM-C1', %s, 'Business', %s, '0900000000', 'Active')", (f"{TAG} Khách", TAG))
        return True

    def max_ids(self):
        return {t: self.sql(f"SELECT COALESCE(MAX(id), 0) FROM {t}")[0][0] for t in BACKDATE}

    def backdate(self, before, day):
        stamp = datetime.combine(day, datetime.min.time()) + timedelta(hours=9)
        for table, columns in BACKDATE.items():
            sets = ", ".join(f"{c} = %s" for c in columns)
            values = [day if c.endswith("_date") else stamp for c in columns]
            self.sql(f"UPDATE {table} SET {sets} WHERE id > %s", (*values, before[table]))

    def run(self, weeks, seed):
        rng = random.Random(seed)
        today = date.today()
        first = today - timedelta(days=today.weekday(), weeks=weeks)
        stock = {sku: 0 for sku in PRODUCTS}
        on_order = []                                   # (ngày về, mã PO, sku, số lượng)
        counts = {"orders": 0, "rejected": 0, "purchase_orders": 0}

        def day_of(moment, action):
            before = self.max_ids()
            result = action()
            self.backdate(before, moment)
            return result

        def buy(sku, quantity, moment):
            supplier = PRODUCTS[sku][3]
            mean, spread = SUPPLIERS[supplier]
            arrival = moment + timedelta(days=max(2, round(rng.gauss(mean, spread))))

            def create():
                po = self.call("admin", "post", "/api/purchase-orders", json={
                    "SupplierID": supplier, "WarehouseID": WAREHOUSE,
                    "Items": [{"ProductID": sku, "Quantity": quantity}]})["POID"]
                self.call("admin", "patch", f"/api/purchase-orders/{po}/status", json={"Status": "Sent"})
                return po

            on_order.append((arrival, day_of(moment, create), sku, quantity))
            counts["purchase_orders"] += 1

        def receive(until):
            for item in sorted(i for i in on_order if i[0] <= until):
                arrival, po, sku, quantity = item
                day_of(arrival, lambda: self.call("admin", "post", f"/api/purchase-orders/{po}/receipts",
                                                  json={"Items": [{"ProductID": sku, "QuantityReceived": quantity}]}))
                stock[sku] += quantity
                on_order.remove(item)

        def sell(sku, quantity, moment):
            def create():
                order = self.call("admin", "post", "/api/orders", json={
                    "OrderDate": moment.isoformat(), "CustomerID": "SIM-C1", "ProductID": sku,
                    "Quantity": quantity})["OrderID"]
                path = f"/api/orders/{order}/status"
                if quantity > stock[sku]:
                    self.call("boss", "patch", path, json={"Status": "Rejected", "ReasonCode": "OUT_OF_STOCK"})
                    counts["rejected"] += 1
                    return
                self.call("boss", "patch", path, json={"Status": "Accepted"})
                self.call("boss", "patch", path, json={"Status": "Completed"})
                stock[sku] -= quantity
                if rng.random() < 0.85:
                    number, amount = self.sql(
                        "SELECT s.invoice_no, s.grand_total FROM sales_invoice s JOIN sales_order o "
                        "ON o.id = s.order_id WHERE o.code = %s", (order,))[0]
                    self.call("admin", "post", f"/api/invoices/{number}/payments", json={
                        "Amount": float(amount), "Method": "BANK_TRANSFER", "ClientKey": f"sim-{order}"})

            day_of(moment, create)
            counts["orders"] += 1

        for sku, (_, _, base, _) in PRODUCTS.items():
            buy(sku, base * 6, first - timedelta(days=45))          # tồn mở đầu
        receive(first)
        for week in range(weeks):
            monday = first + timedelta(weeks=week)
            receive(monday)
            for sku, (_, kind, base, supplier) in PRODUCTS.items():
                if kind == "new" and week < weeks - 20:
                    continue
                pipeline = stock[sku] + sum(q for _, _, s, q in on_order if s == sku)
                lead_weeks = SUPPLIERS[supplier][0] / 7
                if pipeline < base * (lead_weeks + 1):               # điểm đặt lại đơn giản, cố ý có lúc thiếu
                    buy(sku, max(1, round(base * (lead_weeks + 3))), monday)
                quantity = weekly_demand(kind, base, week, weeks, monday, rng)
                if quantity:
                    sell(sku, quantity, monday + timedelta(days=rng.randint(0, 4)))
            if week % 13 == 12:
                print(f"  tuần {week + 1}/{weeks}: {counts}")
        receive(today)
        self.sql("UPDATE app_user SET status='Locked' WHERE username IN ('sim.admin', 'sim.boss')")
        return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--weeks", type=int, default=104)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    if os.environ.get("DB_HOST", "127.0.0.1") not in ("127.0.0.1", "localhost"):
        raise SystemExit("Dữ liệu mô phỏng chỉ sinh vào DB cục bộ.")
    if not 1 <= args.weeks <= 156:
        raise SystemExit("--weeks từ 1 đến 156")
    simulator = Simulator()
    if not simulator.setup():
        print("Đã có dữ liệu SIM-, bỏ qua.")
        return
    print(simulator.run(args.weeks, args.seed))


if __name__ == "__main__":
    main()
