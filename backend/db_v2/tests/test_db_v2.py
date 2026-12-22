"""
Kiểm thử lược đồ DB v2 + migration v1 -> v2 trên MySQL/MariaDB THẬT.

Chạy qua db_v2/tests/run_check.sh (dựng container, nạp v1 + fixture, chạy schema_v2 + migration),
hoặc tự đặt biến môi trường rồi:  python -m pytest db_v2/tests -q
    SC7_TEST_DB_HOST / _PORT / _USER / _PASSWORD
Không có biến => toàn bộ file được bỏ qua (không ảnh hưởng bộ test backend).
Chỉ dùng trên DB THỬ: một số test ghi rồi ROLLBACK.
"""
import os
from decimal import Decimal

import mysql.connector
import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("SC7_TEST_DB_HOST"),
    reason="Đặt SC7_TEST_DB_HOST/PORT/USER/PASSWORD để chạy test DB thật",
)

# 1062 trùng khóa, 1048 NULL, 1452/1451 FK, 3819 (MySQL) / 4025 (MariaDB) CHECK
REJECT_ERRNOS = {1062, 1048, 1452, 1451, 3819, 4025}


@pytest.fixture(scope="module")
def db():
    conn = mysql.connector.connect(
        host=os.environ["SC7_TEST_DB_HOST"],
        port=int(os.environ.get("SC7_TEST_DB_PORT", "3306")),
        user=os.environ.get("SC7_TEST_DB_USER", "root"),
        password=os.environ.get("SC7_TEST_DB_PASSWORD", ""),
        database="supplychain7vn",
        ssl_disabled=True,
        autocommit=False,
    )
    yield conn
    conn.close()


def q(db, sql, params=()):
    cur = db.cursor()
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    db.rollback()
    return rows


def scalar(db, sql, params=()):
    return q(db, sql, params)[0][0]


def assert_rejected(db, sql, params=()):
    """Câu lệnh PHẢI bị DB từ chối bằng lỗi ràng buộc (không phải lỗi cú pháp)."""
    cur = db.cursor()
    try:
        with pytest.raises(mysql.connector.Error) as info:
            cur.execute(sql, params)
        assert info.value.errno in REJECT_ERRNOS, f"lỗi không phải ràng buộc: {info.value}"
    finally:
        cur.close()
        db.rollback()


# ───────────────────────── 1. BẤT BIẾN SAU DI TRÚ ─────────────────────────
def test_stock_balance_matches_ledger(db):
    assert scalar(db, "SELECT COUNT(*) FROM v_stock_reconciliation WHERE drift <> 0") == 0


def test_ledger_running_balance_ends_at_on_hand(db):
    bad = q(db, """
        SELECT b.warehouse_id, b.product_id FROM stock_balance b
        JOIN stock_movement m ON m.id = (SELECT MAX(x.id) FROM stock_movement x
                                          WHERE x.warehouse_id = b.warehouse_id AND x.product_id = b.product_id)
        WHERE m.quantity_after <> b.on_hand""")
    assert bad == []


def test_balance_equals_v1_inventory_sum(db):
    rows = q(db, """
        SELECT w.code, p.sku, b.on_hand,
               (SELECT SUM(i.QuantityAvailable) FROM chainsync.inventory i
                 WHERE i.WarehouseID = w.code AND i.ProductID = p.sku) AS v1_sum
        FROM stock_balance b JOIN warehouse w ON w.id = b.warehouse_id JOIN product p ON p.id = b.product_id""")
    assert rows and all(r[2] == r[3] for r in rows)
    merged = {(r[0], r[1]): r[2] for r in rows}
    assert merged[("W001", "P001")] == 125  # 120 + dòng trùng 5


def test_inspection_views_are_empty(db):
    for view in ("v_over_received", "v_over_returned", "v_over_shipped"):
        assert scalar(db, f"SELECT COUNT(*) FROM {view}") == 0, view


def test_every_order_has_items_and_money_matches_v1(db):
    assert scalar(db, "SELECT COUNT(*) FROM sales_order o WHERE NOT EXISTS "
                      "(SELECT 1 FROM sales_order_item i WHERE i.order_id = o.id)") == 0
    rows = q(db, """
        SELECT o.OrderID, o.Bill, t.subtotal, COALESCE(o.VatAmount, 0), t.vat_total
        FROM chainsync.orders o JOIN sales_order so ON so.code = o.OrderID
        JOIN v_sales_order_total t ON t.order_id = so.id""")
    assert len(rows) == 18
    for code, bill, sub, vat1, vat2 in rows:
        assert bill == sub, f"{code}: Bill {bill} != subtotal {sub}"
        assert vat1 == vat2, f"{code}: VAT {vat1} != {vat2}"


def test_invoice_snapshot_equals_order_total(db):
    assert scalar(db, """SELECT COUNT(*) FROM sales_invoice v JOIN v_sales_order_total t ON t.order_id = v.order_id
                         WHERE v.grand_total <> t.grand_total""") == 0
    assert scalar(db, "SELECT COUNT(*) FROM sales_invoice") == 10


def test_row_counts_vs_v1(db):
    pairs = {
        "supplier": "chainsync.supplier", "sales_order": "chainsync.orders",
        "customer_purchase_request": "chainsync.customer_purchase_requests",
        "purchase_order": "chainsync.purchase_orders", "goods_receipt": "chainsync.goods_receipt_notes",
        "sales_return": "chainsync.return_orders", "stocktake_session": "chainsync.stocktake_sessions",
        "audit_log": "chainsync.audit_log", "warehouse": "chainsync.warehouse",
    }
    for v2, v1 in pairs.items():
        assert scalar(db, f"SELECT COUNT(*) FROM {v2}") == scalar(db, f"SELECT COUNT(*) FROM {v1}"), v2


def test_customer_and_organization_merged(db):
    row = q(db, "SELECT name, customer_type, tax_code, representative_name FROM customer WHERE code='C001'")[0]
    assert row == ("Công ty TNHH ABC", "Business", "0301234567", "Nguyễn Văn An")
    # tài khoản chỉ gắn OrganizationID ở v1 phải trỏ đúng customer đã gộp
    assert scalar(db, """SELECT c.code FROM app_user u JOIN customer c ON c.id = u.customer_id
                         WHERE u.username = 'an.nguyen'""") == "C001"
    assert scalar(db, "SELECT COUNT(*) FROM customer WHERE code = 'ORG002' OR code = 'XYZ'") == 1


def test_duplicate_tax_code_kept_once(db):
    assert scalar(db, "SELECT COUNT(*) FROM customer WHERE tax_code = '0301234569'") == 1
    assert scalar(db, "SELECT tax_code FROM customer WHERE code='C006'") is None


def test_orphan_order_uses_legacy_product_not_dropped(db):
    sku = scalar(db, """SELECT p.sku FROM sales_order o JOIN sales_order_item i ON i.order_id = o.id
                        JOIN product p ON p.id = i.product_id WHERE o.code = 'ORD013'""")
    assert sku == "LEGACY-UNKNOWN"
    assert scalar(db, "SELECT status FROM product WHERE sku='LEGACY-UNKNOWN'") == "Discontinued"


def test_cross_tenant_cpr_link_removed_and_logged(db):
    assert scalar(db, "SELECT source_cpr_id FROM sales_order WHERE code='ORD016'") is None
    assert scalar(db, "SELECT COUNT(*) FROM migration_issue WHERE source_key='ORD016' AND severity='FIXED'") == 1


def test_orphan_user_skipped_and_logged(db):
    assert scalar(db, "SELECT COUNT(*) FROM app_user WHERE username='ghost'") == 0
    assert scalar(db, "SELECT severity FROM migration_issue WHERE source_table='user' AND source_key='ghost'") == "SKIPPED"


def test_backfilled_statuses_satisfy_checks(db):
    assert scalar(db, "SELECT approved_at IS NOT NULL AND converted_at IS NOT NULL "
                      "FROM customer_purchase_request WHERE code='CPR002'") == 1
    assert scalar(db, "SELECT completed_at IS NOT NULL FROM stocktake_session WHERE code='ST001'") == 1
    assert scalar(db, "SELECT received_at IS NOT NULL AND refund_status='Refunded' "
                      "FROM sales_return WHERE code='RTN001'") == 1


def test_po_status_mapping_and_vat_from_header_tax(db):
    st = dict(q(db, "SELECT code, status FROM purchase_order"))
    assert st == {"PO001": "Ordered", "PO002": "Received", "PO003": "Draft", "PO004": "Ordered"}
    # TaxAmount 125000 / 1250000 = 10%
    assert scalar(db, """SELECT i.vat_rate FROM purchase_order_item i JOIN purchase_order p ON p.id = i.po_id
                         WHERE p.code='PO001'""") == Decimal("10.00")
    assert scalar(db, "SELECT expected_date FROM purchase_order WHERE code='PO004'") is None


def test_grn_item_linked_to_po_line_and_orphan_line_skipped(db):
    assert scalar(db, "SELECT COUNT(*) FROM goods_receipt_item") == 1
    rec = q(db, "SELECT received_qty, outstanding_qty FROM v_po_item_received v "
                "JOIN purchase_order p ON p.id = v.po_id WHERE p.code='PO002'")[0]
    assert rec == (20, 0)


def test_multi_warehouse_issue_becomes_two_shipments(db):
    rows = q(db, """SELECT w.code, SUM(si.quantity) FROM sales_shipment sh
                    JOIN sales_order o ON o.id = sh.order_id JOIN warehouse w ON w.id = sh.warehouse_id
                    JOIN sales_shipment_item si ON si.shipment_id = sh.id
                    WHERE o.code='ORD005' GROUP BY w.code ORDER BY w.code""")
    assert rows == [("W001", 20), ("W004", 30)]
    # đơn bị hủy: xuất rồi hoàn => phiếu xuất tồn tại nhưng ròng 0 dòng
    assert scalar(db, """SELECT COUNT(*) FROM sales_shipment_item si JOIN sales_shipment sh ON sh.id = si.shipment_id
                         JOIN sales_order o ON o.id = sh.order_id WHERE o.code='ORD018'""") == 0


def test_sod_violation_is_reported_not_hidden(db):
    codes = {r[2] for r in q(db, "SELECT * FROM v_sod_violations")}
    assert "PR001" in codes


def test_ledger_reference_integrity(db):
    # mọi tham chiếu sổ kho phải trỏ tới bản ghi có thật
    for rtype, table in (("GoodsReceipt", "goods_receipt"), ("SalesShipment", "sales_shipment"),
                         ("SalesOrder", "sales_order"), ("SalesReturn", "sales_return"),
                         ("Stocktake", "stocktake_session")):
        n = scalar(db, f"""SELECT COUNT(*) FROM stock_movement m LEFT JOIN {table} t ON t.id = m.reference_id
                           WHERE m.reference_type = %s AND t.id IS NULL""", (rtype,))
        assert n == 0, rtype


# ───────────────────── 2. RÀNG BUỘC PHẢI TỪ CHỐI DỮ LIỆU SAI ─────────────────────
def test_reject_duplicate_stock_balance_row(db):
    assert_rejected(db, "INSERT INTO stock_balance (warehouse_id, product_id, on_hand) "
                        "SELECT warehouse_id, product_id, 1 FROM stock_balance LIMIT 1")


def test_reject_reserved_above_on_hand(db):
    assert_rejected(db, "UPDATE stock_balance SET reserved = on_hand + 1 LIMIT 1")


def test_reject_negative_stock(db):
    assert_rejected(db, "UPDATE stock_balance SET on_hand = -1 LIMIT 1")


def test_reject_order_linked_to_other_customers_cpr(db):
    assert_rejected(db, """INSERT INTO sales_order (code, customer_id, source_cpr_id, order_date, status, payment_method_code)
        VALUES ('X-CROSS', (SELECT id FROM customer WHERE code='C002'),
                (SELECT id FROM customer_purchase_request WHERE code='CPR003'), '2026-01-01', 'Pending', 'CASH')""")


def test_reject_shipment_line_from_other_order(db):
    assert_rejected(db, """INSERT INTO sales_shipment_item (shipment_id, order_id, order_item_id, quantity)
        SELECT sh.id, sh.order_id, soi.id, 1 FROM sales_shipment sh
        JOIN sales_order_item soi ON soi.order_id <> sh.order_id LIMIT 1""")


def test_reject_return_line_from_other_order(db):
    assert_rejected(db, """INSERT INTO sales_return_item (return_id, order_id, order_item_id, quantity)
        SELECT r.id, r.order_id, soi.id, 1 FROM sales_return r
        JOIN sales_order_item soi ON soi.order_id <> r.order_id LIMIT 1""")


def test_reject_receipt_line_from_other_po(db):
    assert_rejected(db, """INSERT INTO goods_receipt_item (grn_id, po_id, po_item_id, quantity)
        SELECT g.id, g.po_id, pi.id, 1 FROM goods_receipt g
        JOIN purchase_order_item pi ON pi.po_id <> g.po_id LIMIT 1""")


def test_reject_internal_account_with_customer(db):
    assert_rejected(db, """INSERT INTO app_user (username, password_hash, account_type, role_code, customer_id)
        SELECT 'x-int', 'h', 'internal', 'admin', id FROM customer LIMIT 1""")


def test_reject_customer_account_without_customer(db):
    assert_rejected(db, """INSERT INTO app_user (username, password_hash, account_type, role_code, customer_id)
        VALUES ('x-cus', 'h', 'customer', 'org_staff', NULL)""")


def test_reject_role_not_matching_account_type(db):
    assert_rejected(db, """INSERT INTO app_user (username, password_hash, account_type, role_code, customer_id)
        VALUES ('x-role', 'h', 'internal', 'org_manager', NULL)""")


def test_reject_issue_movement_with_positive_delta(db):
    assert_rejected(db, """INSERT INTO stock_movement (movement_type, warehouse_id, product_id, quantity_delta, quantity_after)
        SELECT 'SalesIssue', warehouse_id, product_id, 5, 5 FROM stock_balance LIMIT 1""")


def test_reject_half_filled_ledger_reference(db):
    assert_rejected(db, """INSERT INTO stock_movement (movement_type, warehouse_id, product_id, quantity_delta,
                                                       quantity_after, reference_type)
        SELECT 'ManualAdjustment', warehouse_id, product_id, 1, 1, 'Stocktake' FROM stock_balance LIMIT 1""")


def test_reject_second_preferred_supplier_for_a_product(db):
    assert_rejected(db, """INSERT INTO supplier_product (supplier_id, product_id, is_preferred)
        SELECT s.id, sp.product_id, 1 FROM supplier_product sp
        JOIN supplier s ON s.id <> sp.supplier_id WHERE sp.is_preferred = 1 LIMIT 1""")


def test_reject_invoice_whose_totals_do_not_add_up(db):
    assert_rejected(db, """INSERT INTO sales_invoice (invoice_no, order_id, issue_date, subtotal, vat_total, grand_total)
        VALUES ('HD-BAD', (SELECT id FROM sales_order WHERE code='ORD003'), '2026-01-01', 100, 10, 999)""")


def test_reject_completed_stocktake_without_completion_time(db):
    assert_rejected(db, """INSERT INTO stocktake_session (code, warehouse_id, status)
        VALUES ('X-ST', (SELECT id FROM warehouse WHERE code='W001'), 'Completed')""")


def test_reject_converted_cpr_without_conversion_time(db):
    assert_rejected(db, """INSERT INTO customer_purchase_request (code, customer_id, status, approved_at)
        VALUES ('X-CPR', (SELECT id FROM customer WHERE code='C001'), 'Converted', NOW())""")


def test_reject_refunded_return_that_was_not_received(db):
    assert_rejected(db, """INSERT INTO sales_return (code, order_id, status, refund_status, reason, reviewed_at)
        VALUES ('X-RTN', (SELECT id FROM sales_order WHERE code='ORD001'), 'Approved', 'Refunded', 'x', NOW())""")


def test_reject_purchase_order_expected_before_order_date(db):
    assert_rejected(db, """INSERT INTO purchase_order (code, supplier_id, order_date, expected_date, status)
        VALUES ('X-PO', (SELECT id FROM supplier WHERE code='S001'), '2026-05-10', '2026-05-01', 'Draft')""")


def test_reject_physical_delete_of_referenced_master_data(db):
    assert_rejected(db, "DELETE FROM product WHERE sku = 'P001'")
    assert_rejected(db, "DELETE FROM customer WHERE code = 'C001'")
    assert_rejected(db, "DELETE FROM app_user WHERE username = 'admin'")


# ───────────────────── 3. HÀNH VI ĐÚNG KHI DỮ LIỆU HỢP LỆ ─────────────────────
def test_line_amounts_are_computed_by_database(db):
    cur = db.cursor()
    try:
        cur.execute("""INSERT INTO sales_order (code, customer_id, order_date, status, payment_method_code)
                       VALUES ('X-OK', (SELECT id FROM customer WHERE code='C001'), '2026-01-01', 'Pending', 'CASH')""")
        cur.execute("""INSERT INTO sales_order_item (order_id, line_no, product_id, quantity, unit_price, vat_rate)
                       VALUES (LAST_INSERT_ID(), 1, (SELECT id FROM product WHERE sku='P003'), 3, 33.34, 10)""")
        cur.execute("""SELECT line_net, vat_amount, line_total FROM sales_order_item
                       WHERE order_id = (SELECT id FROM sales_order WHERE code='X-OK')""")
        # 3 × 33.34 = 100.02 ; VAT 10% = 10.002 -> 10.00 ; tổng 110.02
        assert cur.fetchone() == (Decimal("100.02"), Decimal("10.00"), Decimal("110.02"))
        cur.execute("""SELECT subtotal, vat_total, grand_total FROM v_sales_order_total WHERE order_code='X-OK'""")
        assert cur.fetchone() == (Decimal("100.02"), Decimal("10.00"), Decimal("110.02"))
        # xóa header => dòng hàng đi theo (CASCADE), không để dòng mồ côi
        cur.execute("DELETE FROM sales_order WHERE code='X-OK'")
        cur.execute("SELECT COUNT(*) FROM sales_order_item WHERE product_id=(SELECT id FROM product WHERE sku='P003') "
                    "AND quantity=3 AND unit_price=33.34")
        assert cur.fetchone()[0] == 0
    finally:
        cur.close()
        db.rollback()


def test_invoice_balance_view_after_partial_payment(db):
    cur = db.cursor()
    try:
        cur.execute("SELECT id, grand_total FROM sales_invoice ORDER BY id LIMIT 1")
        inv_id, total = cur.fetchone()
        cur.execute("INSERT INTO payment (invoice_id, method_code, amount) VALUES (%s, 'BANK_TRANSFER', 1000)", (inv_id,))
        cur.execute("SELECT paid_amount, outstanding FROM v_invoice_balance WHERE invoice_id = %s", (inv_id,))
        assert cur.fetchone() == (Decimal("1000.00"), total - Decimal("1000.00"))
    finally:
        cur.close()
        db.rollback()
