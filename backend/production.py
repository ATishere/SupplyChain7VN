"""Phase 4.4 - CTP: trả lời "bao giờ giao được" khi phải sản xuất thêm.

CTP = ATP của thành phẩm; phần thiếu phải làm ra, tính từ ngày đủ nguyên liệu (ATP của nguyên liệu) và
công suất còn trống của tổ máy. Định mức một cấp, một công đoạn; nghỉ Chủ nhật. Không có định mức thì
không trả ngày - không bao giờ gọi kết quả ATP là CTP.
"""
from datetime import date, timedelta

import supply

HORIZON_DAYS = 365


class ProductionError(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.message, self.status = message, status


def recipe(cursor, product_id):
    cursor.execute("""
        SELECT r.work_center_id, r.setup_minutes, r.minutes_per_unit, w.code AS wc_code, w.minutes_per_day,
               w.warehouse_id, h.status AS wh_status, h.deleted_at AS wh_deleted
        FROM product_recipe r JOIN work_center w ON w.id = r.work_center_id
        JOIN warehouse h ON h.id = w.warehouse_id WHERE r.product_id=%s
    """, (product_id,))
    head = cursor.fetchone()
    if not head:
        return None
    cursor.execute("SELECT b.component_id, b.quantity, p.sku FROM bom_line b JOIN product p ON p.id = b.component_id "
                   "WHERE b.product_id=%s ORDER BY p.sku", (product_id,))
    head['items'] = cursor.fetchall()
    return head


def material_plan(cursor, items, quantity, today):
    """(ngày đủ mọi nguyên liệu hoặc None, chi tiết từng nguyên liệu) cho một nhu cầu MỚI."""
    rows, ready = [], today
    for item in items:
        need = int(item['quantity']) * quantity
        sources = supply.supply_sources(cursor, item['component_id'], today)
        result = supply.walk(sources, supply.claims(cursor, item['component_id']), ('mo', 0), need, today)
        rows.append({'ProductID': item['sku'], 'Required': need, 'FromStock': result['from_stock'],
                     'Incoming': result['from_po'], 'Shortage': result['shortage'],
                     'ReadyDate': result['date'].isoformat() if result['date'] else None})
        ready = None if (ready is None or result['date'] is None) else max(ready, result['date'])
    return ready, rows


def schedule(cursor, plan, quantity, start):
    """[(ngày, phút)] lấp vào công suất còn trống từ `start`, hoặc None nếu quá một năm."""
    cursor.execute("SELECT l.load_date, SUM(l.minutes) AS used FROM production_load l "
                   "JOIN production_order o ON o.id = l.production_order_id "
                   "WHERE o.work_center_id=%s AND o.status='Open' AND l.load_date >= %s GROUP BY l.load_date",
                   (plan['work_center_id'], start))
    used = {r['load_date']: int(r['used']) for r in cursor.fetchall()}
    left = int(plan['setup_minutes']) + int(plan['minutes_per_unit']) * quantity
    day, days = start, []
    while left > 0 and (day - start).days <= HORIZON_DAYS:
        free = int(plan['minutes_per_day']) - used.get(day, 0)
        if day.weekday() != 6 and free > 0:
            take = min(free, left)
            days.append((day, take))
            left -= take
        day += timedelta(days=1)
    return days if left <= 0 else None


def quote(cursor, product_id, quantity, today):
    atp = supply.atp(cursor, product_id, quantity, today)
    used = [date.fromisoformat(s['Date']) for s in atp['Sources'] if s['Allocated']]
    result = {'Requested': quantity, 'FromAvailability': quantity - atp['Shortage'], 'ToProduce': atp['Shortage'],
              'Producible': True, 'EarliestDate': atp['EarliestDate'], 'Materials': [], 'Schedule': [],
              'WorkCenterID': None, 'Blocker': None}
    if not atp['Shortage']:
        return result
    plan = recipe(cursor, product_id)
    result['EarliestDate'] = None
    if not plan:
        result.update(Producible=False, Blocker='Sản phẩm chưa có định mức sản xuất')
        return result
    result['WorkCenterID'] = plan['wc_code']
    if plan['wh_deleted'] or plan['wh_status'] != 'Active':
        result['Blocker'] = 'Kho của tổ máy đã ngừng hoạt động'
        return result
    ready, result['Materials'] = material_plan(cursor, plan['items'], atp['Shortage'], today)
    if not ready:
        result['Blocker'] = 'Thiếu nguyên liệu và chưa có PO đã xác nhận ngày'
        return result
    days = schedule(cursor, plan, atp['Shortage'], ready)
    if not days:
        result['Blocker'] = f'Không đủ công suất trong {HORIZON_DAYS} ngày'
        return result
    result['Schedule'] = [{'Date': d.isoformat(), 'Minutes': m} for d, m in days]
    result['EarliestDate'] = max([days[-1][0], *used]).isoformat()
    return result


def reserve_materials(cursor, mo_id, today):
    """Giữ phần nguyên liệu còn thiếu mà tồn kho đang có cho lệnh này. Trả về số còn chưa giữ được."""
    cursor.execute(supply.PENDING_MATERIAL_SQL + " AND o.id=%s", (mo_id,))
    missing = 0
    for row in [r for r in cursor.fetchall() if int(r['pending']) > 0]:
        component, pending = row['component_id'], int(row['pending'])
        sources = supply.supply_sources(cursor, component, today)
        result = supply.walk(sources, supply.claims(cursor, component), ('mo', mo_id), pending, today)
        taken = 0
        for entry in result['stock']:
            cursor.execute("SELECT id FROM warehouse WHERE code=%s", (entry['warehouse'],))
            warehouse = cursor.fetchone()['id']
            cursor.execute("UPDATE stock_balance SET reserved = reserved + %s WHERE warehouse_id=%s AND product_id=%s "
                           "AND on_hand - reserved >= %s", (entry['quantity'], warehouse, component, entry['quantity']))
            if cursor.rowcount != 1:
                raise ProductionError('Tồn nguyên liệu vừa thay đổi, hãy thử lại')
            cursor.execute("INSERT INTO production_reservation (production_order_id, component_id, warehouse_id, "
                           "quantity) VALUES (%s, %s, %s, %s) ON DUPLICATE KEY UPDATE quantity = quantity + %s",
                           (mo_id, component, warehouse, entry['quantity'], entry['quantity']))
            taken += entry['quantity']
        missing += pending - taken
    return missing


def _book(cursor, mo_id, days):
    cursor.execute("DELETE FROM production_load WHERE production_order_id=%s", (mo_id,))
    for day, minutes in days:
        cursor.execute("INSERT INTO production_load (production_order_id, load_date, minutes) VALUES (%s, %s, %s)",
                       (mo_id, day, minutes))


def _lock_work_center(cursor, work_center_id):
    cursor.execute("SELECT id FROM work_center WHERE id=%s FOR UPDATE", (work_center_id,))
    cursor.fetchall()


def create(cursor, product_id, quantity, code, user_id, sales_order_id, client_key, today):
    """Người gọi đã khóa thành phẩm và nguyên liệu."""
    plan = recipe(cursor, product_id)
    if not plan:
        raise ProductionError('Sản phẩm chưa có định mức sản xuất')
    if plan['wh_deleted'] or plan['wh_status'] != 'Active':
        raise ProductionError('Kho của tổ máy đã ngừng hoạt động')
    ready, rows = material_plan(cursor, plan['items'], quantity, today)
    if not ready:
        short = ', '.join(f"{r['ProductID']} thiếu {r['Shortage']}" for r in rows if r['Shortage'])
        raise ProductionError(f'Chưa đủ nguyên liệu: {short}')
    _lock_work_center(cursor, plan['work_center_id'])
    days = schedule(cursor, plan, quantity, ready)
    if not days:
        raise ProductionError(f'Không đủ công suất trong {HORIZON_DAYS} ngày')
    cursor.execute("INSERT INTO production_order (code, product_id, work_center_id, quantity, start_date, due_date, "
                   "sales_order_id, client_key, created_by_user_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                   (code, product_id, plan['work_center_id'], quantity, days[0][0], days[-1][0], sales_order_id,
                    client_key, user_id))
    mo_id = cursor.lastrowid
    for item in plan['items']:
        cursor.execute("INSERT INTO production_material (production_order_id, component_id, quantity) "
                       "VALUES (%s, %s, %s)", (mo_id, item['component_id'], int(item['quantity']) * quantity))
    _book(cursor, mo_id, days)
    reserve_materials(cursor, mo_id, today)
    return mo_id, days[-1][0]


def open_order(cursor, code):
    """Khóa lệnh đang mở; trả (dòng lệnh, [mọi sản phẩm liên quan])."""
    cursor.execute("""
        SELECT o.id, o.code, o.product_id, o.work_center_id, o.quantity, o.status, o.due_date, w.warehouse_id,
               w.minutes_per_day, h.status AS wh_status, h.deleted_at AS wh_deleted
        FROM production_order o JOIN work_center w ON w.id = o.work_center_id
        JOIN warehouse h ON h.id = w.warehouse_id WHERE o.code=%s FOR UPDATE
    """, (code,))
    order = cursor.fetchone()
    if not order:
        raise ProductionError('Không tìm thấy lệnh sản xuất', 404)
    if order['status'] != 'Open':
        raise ProductionError(f"Lệnh đã {order['status']}")
    cursor.execute("SELECT component_id FROM production_material WHERE production_order_id=%s", (order['id'],))
    return order, [order['product_id'], *[r['component_id'] for r in cursor.fetchall()]]


def reservations(cursor, mo_id):
    cursor.execute("SELECT component_id, warehouse_id, quantity FROM production_reservation "
                   "WHERE production_order_id=%s ORDER BY component_id, warehouse_id", (mo_id,))
    return cursor.fetchall()


def release(cursor, row):
    cursor.execute("SELECT id FROM stock_balance WHERE warehouse_id=%s AND product_id=%s FOR UPDATE",
                   (row['warehouse_id'], row['component_id']))
    cursor.fetchall()
    cursor.execute("UPDATE stock_balance SET reserved = reserved - %s WHERE warehouse_id=%s AND product_id=%s "
                   "AND reserved >= %s", (row['quantity'], row['warehouse_id'], row['component_id'], row['quantity']))
    if cursor.rowcount != 1:
        raise RuntimeError('Lệch dữ liệu giữ nguyên liệu')


def close(cursor, order, status, reason):
    cursor.execute("UPDATE production_order SET status=%s, close_reason=%s, closed_at=NOW() WHERE id=%s",
                   (status, reason, order['id']))


def reschedule(cursor, order, today):
    """Xếp lại lịch theo ngày nguyên liệu và công suất hiện tại; lệnh giữ nguyên chỗ ưu tiên nguyên liệu."""
    reserve_materials(cursor, order['id'], today)
    ready = today
    cursor.execute(supply.PENDING_MATERIAL_SQL + " AND o.id=%s", (order['id'],))
    for row in [r for r in cursor.fetchall() if int(r['pending']) > 0]:
        sources = supply.supply_sources(cursor, row['component_id'], today)
        got = supply.walk(sources, supply.claims(cursor, row['component_id']), ('mo', order['id']),
                          int(row['pending']), today)['date']
        if not got:
            raise ProductionError('Chưa có ngày về cho nguyên liệu còn thiếu')
        ready = max(ready, got)
    _lock_work_center(cursor, order['work_center_id'])
    cursor.execute("DELETE FROM production_load WHERE production_order_id=%s", (order['id'],))
    cursor.execute("SELECT setup_minutes, minutes_per_unit FROM product_recipe WHERE product_id=%s",
                   (order['product_id'],))
    timing = cursor.fetchone()
    if not timing:
        raise ProductionError('Sản phẩm không còn định mức, không xếp lại lịch được')
    days = schedule(cursor, {**order, **timing}, int(order['quantity']), ready)
    if not days:
        raise ProductionError(f'Không đủ công suất trong {HORIZON_DAYS} ngày')
    _book(cursor, order['id'], days)
    cursor.execute("UPDATE production_order SET start_date=%s, due_date=%s WHERE id=%s",
                   (days[0][0], days[-1][0], order['id']))
    return days[-1][0]
