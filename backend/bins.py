"""Tồn theo vị trí và lô. `stock_balance` là tổng; `stock_detail` chia tổng đó theo (vị trí, lô).

Người gọi phải đang khóa dòng số dư (kho, sản phẩm) `FOR UPDATE` trước khi đổi chi tiết.
"""
from datetime import date

DEFAULT_CODE = 'DEFAULT'
NO_LOT = 0


class BinError(ValueError):
    """Không phân bổ được biến động vào vị trí/lô (lỗi nghiệp vụ, trả 409)."""


def default_location(cursor, warehouse_id):
    cursor.execute("INSERT INTO warehouse_location (warehouse_id, code) VALUES (%s, %s) "
                   "ON DUPLICATE KEY UPDATE code = code", (warehouse_id, DEFAULT_CODE))
    cursor.execute("SELECT id FROM warehouse_location WHERE warehouse_id=%s AND code=%s FOR UPDATE",
                   (warehouse_id, DEFAULT_CODE))
    return cursor.fetchone()['id']


def tracking_mode(cursor, product_id):
    cursor.execute("SELECT tracking_mode FROM product WHERE id=%s", (product_id,))
    row = cursor.fetchone()
    return (row or {}).get('tracking_mode') or 'none'


def expired(cursor, product_id):
    """{warehouse_id: số lượng đã quá hạn} - không được giữ, hứa hay bán."""
    cursor.execute("SELECT d.warehouse_id, SUM(d.quantity) AS quantity FROM stock_detail d "
                   "JOIN lot t ON t.id = d.lot_id WHERE d.product_id=%s AND t.expiry_date < %s "
                   "GROUP BY d.warehouse_id", (product_id, date.today()))
    return {r['warehouse_id']: int(r['quantity']) for r in cursor.fetchall()}


def _record(cursor, movement_id, location_id, lot_id, delta):
    cursor.execute("INSERT INTO bin_movement (movement_id, location_id, lot_id, quantity_delta) "
                   "VALUES (%s, %s, %s, %s)", (movement_id, location_id, lot_id, delta))


def put(cursor, warehouse_id, product_id, location_id, quantity, movement_id, lot_id=NO_LOT):
    cursor.execute("INSERT INTO stock_detail (warehouse_id, product_id, location_id, lot_id, quantity) "
                   "VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE quantity = quantity + %s",
                   (warehouse_id, product_id, location_id, lot_id, quantity, quantity))
    _record(cursor, movement_id, location_id, lot_id, quantity)


def held_at(cursor, warehouse_id, product_id, location_id, lot_id=NO_LOT):
    cursor.execute("SELECT quantity FROM stock_detail WHERE warehouse_id=%s AND product_id=%s AND location_id=%s "
                   "AND lot_id=%s FOR UPDATE", (warehouse_id, product_id, location_id, lot_id))
    row = cursor.fetchone()
    return int(row['quantity']) if row else 0


def take(cursor, warehouse_id, product_id, location_id, quantity, movement_id, lot_id=NO_LOT):
    key = (warehouse_id, product_id, location_id, lot_id)
    where = "WHERE warehouse_id=%s AND product_id=%s AND location_id=%s AND lot_id=%s"
    if quantity == held_at(cursor, *key):
        cursor.execute(f"DELETE FROM stock_detail {where}", key)
    else:
        cursor.execute(f"UPDATE stock_detail SET quantity = quantity - %s {where}", (quantity, *key))
    _record(cursor, movement_id, location_id, lot_id, -quantity)


def _take_across(cursor, warehouse_id, product_id, rows, quantity, movement_id):
    """Lấy lần lượt theo thứ tự của `rows`; trả về phần còn thiếu."""
    for row in rows:
        part = min(quantity, int(row['quantity']))
        if part:
            take(cursor, warehouse_id, product_id, row['location_id'], part, movement_id, row['lot_id'])
            quantity -= part
    return quantity


def apply(cursor, warehouse_id, product_id, delta, movement_id, movement_type=None, lots=None):
    """Phân bổ một biến động. Nhập vào DEFAULT (hàng theo dõi phải chỉ rõ `lots` = [(lot_id, số lượng)]).
    Xuất: đúng `lots` nếu có; không thì hạn sớm trước (FEFO), DEFAULT trước. Xuất bán bỏ qua lô quá hạn."""
    mode = tracking_mode(cursor, product_id)
    if lots is not None and sum(q for _, q in lots) != abs(delta):
        raise BinError('Tổng số lượng theo lô không khớp')
    if delta > 0:
        if lots is None:
            if mode != 'none':
                raise BinError('Hàng theo dõi lô/serial chỉ tăng tồn qua phiếu nhận hoặc trả hàng có ghi lô')
            lots = [(NO_LOT, delta)]
        location = default_location(cursor, warehouse_id)
        for lot_id, quantity in lots:
            put(cursor, warehouse_id, product_id, location, quantity, movement_id, lot_id)
        return
    if lots is None and mode == 'serial' and movement_type != 'SalesIssue':
        raise BinError('Hàng serial: hãy dùng chức năng hủy hàng và chọn đúng số serial')

    query = ("SELECT d.location_id, d.lot_id, d.quantity FROM stock_detail d "
             "JOIN warehouse_location l ON l.id = d.location_id LEFT JOIN lot t ON t.id = d.lot_id "
             "WHERE d.warehouse_id=%s AND d.product_id=%s")
    order = " ORDER BY t.expiry_date IS NULL, t.expiry_date, d.lot_id, l.code <> %s, l.code FOR UPDATE"
    if lots is not None:
        for lot_id, quantity in lots:
            cursor.execute(query + " AND d.lot_id=%s" + order, (warehouse_id, product_id, lot_id, DEFAULT_CODE))
            if _take_across(cursor, warehouse_id, product_id, cursor.fetchall(), quantity, movement_id):
                raise BinError('Lô được chọn không đủ số lượng trong kho này')
        return
    params = [warehouse_id, product_id]
    if movement_type == 'SalesIssue':
        query += " AND (t.expiry_date IS NULL OR t.expiry_date >= %s)"
        params.append(date.today())
    cursor.execute(query + order, (*params, DEFAULT_CODE))
    left = _take_across(cursor, warehouse_id, product_id, cursor.fetchall(), -delta, movement_id)
    if left:
        if movement_type == 'SalesIssue' and mode != 'none':
            raise BinError(f'Không đủ hàng còn hạn để xuất (thiếu {left})')
        raise RuntimeError(f'Lệch tồn theo vị trí: kho {warehouse_id}, sản phẩm {product_id}, thiếu {left}')


def issued_lots(cursor, order_pk, product_id):
    """Phần đã xuất cho đơn mà chưa hoàn lại, theo (kho, lô)."""
    cursor.execute("""
        SELECT m.warehouse_id, b.lot_id, t.code, -SUM(b.quantity_delta) AS quantity
        FROM bin_movement b
        JOIN stock_movement m ON m.id = b.movement_id
        JOIN lot t ON t.id = b.lot_id
        LEFT JOIN sales_shipment s ON m.reference_type = 'SalesShipment' AND s.id = m.reference_id
        LEFT JOIN sales_return r ON m.reference_type = 'SalesReturn' AND r.id = m.reference_id
        WHERE m.product_id=%s AND (s.order_id=%s OR r.order_id=%s
              OR (m.reference_type = 'SalesOrder' AND m.reference_id=%s))
        GROUP BY m.warehouse_id, b.lot_id, t.code
    """, (product_id, order_pk, order_pk, order_pk))
    return [r for r in cursor.fetchall()]
