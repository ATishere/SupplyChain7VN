"""Tồn theo vị trí trong kho. `stock_balance` là tổng; `stock_detail` chia tổng đó theo vị trí.

Người gọi phải đang khóa dòng số dư (kho, sản phẩm) `FOR UPDATE` trước khi đổi chi tiết.
"""
DEFAULT_CODE = 'DEFAULT'
NO_LOT = 0


def default_location(cursor, warehouse_id):
    cursor.execute("INSERT INTO warehouse_location (warehouse_id, code) VALUES (%s, %s) "
                   "ON DUPLICATE KEY UPDATE code = code", (warehouse_id, DEFAULT_CODE))
    cursor.execute("SELECT id FROM warehouse_location WHERE warehouse_id=%s AND code=%s FOR UPDATE",
                   (warehouse_id, DEFAULT_CODE))
    return cursor.fetchone()['id']


def _record(cursor, movement_id, location_id, delta):
    cursor.execute("INSERT INTO bin_movement (movement_id, location_id, quantity_delta) VALUES (%s, %s, %s)",
                   (movement_id, location_id, delta))


def put(cursor, warehouse_id, product_id, location_id, quantity, movement_id):
    cursor.execute("INSERT INTO stock_detail (warehouse_id, product_id, location_id, lot_id, quantity) "
                   "VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE quantity = quantity + %s",
                   (warehouse_id, product_id, location_id, NO_LOT, quantity, quantity))
    _record(cursor, movement_id, location_id, quantity)


def held_at(cursor, warehouse_id, product_id, location_id):
    cursor.execute("SELECT quantity FROM stock_detail WHERE warehouse_id=%s AND product_id=%s AND location_id=%s "
                   "AND lot_id=%s FOR UPDATE", (warehouse_id, product_id, location_id, NO_LOT))
    row = cursor.fetchone()
    return int(row['quantity']) if row else 0


def take(cursor, warehouse_id, product_id, location_id, quantity, movement_id):
    key = (warehouse_id, product_id, location_id, NO_LOT)
    where = "WHERE warehouse_id=%s AND product_id=%s AND location_id=%s AND lot_id=%s"
    if quantity == held_at(cursor, warehouse_id, product_id, location_id):
        cursor.execute(f"DELETE FROM stock_detail {where}", key)
    else:
        cursor.execute(f"UPDATE stock_detail SET quantity = quantity - %s {where}", (quantity, *key))
    _record(cursor, movement_id, location_id, -quantity)


def apply(cursor, warehouse_id, product_id, delta, movement_id):
    """Phân bổ một biến động vào vị trí: nhập vào DEFAULT; xuất lấy DEFAULT trước rồi theo mã."""
    if delta > 0:
        put(cursor, warehouse_id, product_id, default_location(cursor, warehouse_id), delta, movement_id)
        return
    cursor.execute("""
        SELECT d.location_id, d.quantity FROM stock_detail d JOIN warehouse_location l ON l.id = d.location_id
        WHERE d.warehouse_id=%s AND d.product_id=%s AND d.lot_id=%s
        ORDER BY l.code <> %s, l.code FOR UPDATE
    """, (warehouse_id, product_id, NO_LOT, DEFAULT_CODE))
    left = -delta
    for row in cursor.fetchall():
        part = min(left, int(row['quantity']))
        if part:
            take(cursor, warehouse_id, product_id, row['location_id'], part, movement_id)
            left -= part
    if left:
        raise RuntimeError(f'Lệch tồn theo vị trí: kho {warehouse_id}, sản phẩm {product_id}, thiếu {left}')
