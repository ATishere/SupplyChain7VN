"""Giai đoạn 2: giữ hàng, nguồn cung, ATP giải thích được, lời hứa giao hàng.

Mọi hàm nhận cursor dictionary và chạy trong giao dịch của người gọi. Quy ước khóa (tránh deadlock
và đọc số cũ): giao dịch READ COMMITTED -> khóa chứng từ (đơn/PO) -> lock_products() -> số dư kho.

Nguyên tắc: câu trả lời không được chắc chắn hơn dữ liệu. Chỉ tính tồn chưa giữ và PO đã gửi, có ngày
dự kiến, chưa quá hạn; thiếu thì ngày là None; nguồn bị loại vẫn liệt kê kèm lý do.
"""
import json
from datetime import date

import bins

ISOLATION = 'READ COMMITTED'      # sau khi có khóa sản phẩm, câu SELECT thường phải thấy commit mới nhất

EXCLUDE_REASONS = {
    'NOT_SENT': 'PO chưa gửi nhà cung cấp',
    'NO_DATE': 'PO chưa có ngày dự kiến',
    'OVERDUE': 'PO đã quá ngày dự kiến mà chưa nhận đủ',
    'CLOSED_SHORT': 'PO đã đóng thiếu, phần còn lại không về nữa',
    'WAREHOUSE_INACTIVE': 'Kho đã ngừng hoạt động',
    'MATERIAL_LATE': 'Lệnh sản xuất thiếu nguyên liệu đúng ngày bắt đầu, cần xếp lại lịch',
    'MO_OVERDUE': 'Lệnh sản xuất đã quá ngày hoàn thành mà chưa xong',
}


def related_products(cursor, product_ids):
    """Thêm thành phẩm và nguyên liệu dính với các sản phẩm này qua lệnh sản xuất đang mở."""
    ids = set(product_ids)
    for select, key in (("o.product_id", "m.component_id"), ("m.component_id", "o.product_id")):
        if not ids:
            break
        marks = ','.join(['%s'] * len(ids))
        cursor.execute(f"SELECT DISTINCT {select} AS id FROM production_material m JOIN production_order o "
                       f"ON o.id = m.production_order_id WHERE o.status='Open' AND {key} IN ({marks})", tuple(ids))
        ids |= {r['id'] for r in cursor.fetchall()}
    return sorted(ids)


def lock_products(cursor, product_ids):
    for pid in related_products(cursor, product_ids):
        cursor.execute("INSERT INTO product_supply_lock (product_id) VALUES (%s) "
                       "ON DUPLICATE KEY UPDATE product_id = product_id", (pid,))
        cursor.execute("SELECT product_id FROM product_supply_lock WHERE product_id=%s FOR UPDATE", (pid,))
        cursor.fetchall()


def order_lines(cursor, order_pk):
    cursor.execute("""
        SELECT i.id, i.line_no, i.product_id, i.quantity, p.sku
        FROM sales_order_item i JOIN product p ON p.id = i.product_id
        WHERE i.order_id=%s ORDER BY i.line_no
    """, (order_pk,))
    return cursor.fetchall()


def inactive_warehouses(cursor):
    cursor.execute("SELECT id FROM warehouse WHERE deleted_at IS NOT NULL OR status<>'Active'")
    return {r['id'] for r in cursor.fetchall()}


# ── Giữ hàng ───────────────────────────────────────────────────────────────
def reserve_lines(cursor, lines, user_id):
    """Giữ đủ mọi dòng (chia nhiều kho) hoặc ném Shortage; người gọi phải rollback khi lỗi."""
    excluded = inactive_warehouses(cursor)
    for line in sorted(lines, key=lambda l: (l['product_id'], l['id'])):
        cursor.execute("SELECT warehouse_id, on_hand - reserved AS avail FROM stock_balance "
                       "WHERE product_id=%s ORDER BY warehouse_id FOR UPDATE", (line['product_id'],))
        found = cursor.fetchall()
        dead = bins.expired(cursor, line['product_id'])
        rows = [{**r, 'avail': int(r['avail']) - dead.get(r['warehouse_id'], 0)} for r in found
                if r['warehouse_id'] not in excluded]
        rows = [r for r in rows if r['avail'] > 0]
        rows.sort(key=lambda r: (-int(r['avail']), r['warehouse_id']))
        need = int(line['quantity'])
        total = sum(int(r['avail']) for r in rows)
        if total < need:
            raise Shortage(f'Sản phẩm {line["sku"]} không đủ tồn kho (Còn {total}, yêu cầu {need})')
        for r in rows:
            take = min(int(r['avail']), need)
            if take <= 0:
                break
            cursor.execute("UPDATE stock_balance SET reserved = reserved + %s "
                           "WHERE warehouse_id=%s AND product_id=%s AND on_hand - reserved >= %s",
                           (take, r['warehouse_id'], line['product_id'], take))
            if cursor.rowcount != 1:
                raise Shortage(f'Sản phẩm {line["sku"]} không đủ tồn kho')
            cursor.execute("INSERT INTO stock_reservation (order_item_id, warehouse_id, product_id, quantity, "
                           "created_by_user_id) VALUES (%s, %s, %s, %s, %s)",
                           (line['id'], r['warehouse_id'], line['product_id'], take, user_id))
            need -= take


class Shortage(Exception):
    pass


def has_reservations(cursor, order_pk):
    """False => đơn duyệt trước khi có cơ chế giữ hàng (đã trừ kho lúc Accept)."""
    cursor.execute("SELECT 1 FROM stock_reservation r JOIN sales_order_item i ON i.id = r.order_item_id "
                   "WHERE i.order_id=%s LIMIT 1", (order_pk,))
    return cursor.fetchone() is not None


def close_reservations(cursor, order_pk, new_status):
    """Active -> Consumed/Released và trừ `reserved`. Trả về các bản ghi vừa đóng."""
    cursor.execute("""
        SELECT r.id, r.order_item_id, r.warehouse_id, r.product_id, r.quantity
        FROM stock_reservation r JOIN sales_order_item i ON i.id = r.order_item_id
        WHERE i.order_id=%s AND r.status='Active'
        ORDER BY r.product_id, r.warehouse_id, r.id FOR UPDATE
    """, (order_pk,))
    rows = cursor.fetchall()
    for r in rows:
        cursor.execute("UPDATE stock_balance SET reserved = reserved - %s "
                       "WHERE warehouse_id=%s AND product_id=%s AND reserved >= %s",
                       (r['quantity'], r['warehouse_id'], r['product_id'], r['quantity']))
        if cursor.rowcount != 1:
            raise RuntimeError(f'Lệch dữ liệu giữ hàng: reservation {r["id"]} lớn hơn reserved của kho')
        cursor.execute("UPDATE stock_reservation SET status=%s, closed_at=NOW() WHERE id=%s", (new_status, r['id']))
    return rows


# ── Nguồn cung ─────────────────────────────────────────────────────────────
PO_LINE_SQL = """
    SELECT i.id AS po_item_id, i.po_id, i.line_no, i.product_id, i.quantity, po.code AS po_code, po.status,
           po.sent_at, po.pr_id, i.expected_date AS line_date, po.expected_date AS head_date,
           (SELECT COUNT(*) FROM po_expected_date_history h WHERE h.po_item_id = i.id) AS changes,
           (SELECT COUNT(*) FROM purchase_order_closure c WHERE c.po_id = po.id) AS closed,
           (SELECT COALESCE(SUM(gi.quantity), 0) FROM goods_receipt_item gi
              JOIN goods_receipt g ON g.id = gi.grn_id AND g.status = 'Posted'
             WHERE gi.po_item_id = i.id) AS received
    FROM purchase_order_item i JOIN purchase_order po ON po.id = i.po_id
"""


def effective_date(row):
    """Đã từng đổi ngày thì ngày trên dòng là thật (kể cả NULL = NCC chưa xác nhận)."""
    if int(row['changes'] or 0):
        return row['line_date']
    return row['line_date'] or row['head_date']


def po_line_state(row, today):
    """(còn phải về, ngày, mã lý do loại hoặc None)."""
    outstanding = int(row['quantity']) - int(row['received'] or 0)
    due = effective_date(row)
    if int(row['closed'] or 0):
        reason = 'CLOSED_SHORT'
    elif row['status'] == 'Draft' or (row['status'] == 'Ordered' and not row['sent_at']):
        reason = 'NOT_SENT'        # đã nhận một phần nghĩa là NCC đang giao, coi như đã gửi
    elif not due:
        reason = 'NO_DATE'
    elif due < today:
        reason = 'OVERDUE'
    else:
        reason = None
    return outstanding, due, reason


def supply_sources(cursor, product_id, today):
    """Mọi nguồn của sản phẩm: kho (theo mã) rồi PO (theo ngày). `available` là phần còn chưa ai chiếm."""
    cursor.execute("""
        SELECT w.code, b.warehouse_id, b.on_hand, b.reserved, w.status, w.deleted_at
        FROM stock_balance b JOIN warehouse w ON w.id = b.warehouse_id
        WHERE b.product_id=%s ORDER BY w.code
    """, (product_id,))
    sources = []
    balances = cursor.fetchall()
    dead = bins.expired(cursor, product_id)
    for r in balances:
        free = int(r['on_hand']) - int(r['reserved']) - dead.get(r.get('warehouse_id'), 0)
        reason = 'WAREHOUSE_INACTIVE' if (r['deleted_at'] or r['status'] != 'Active') else None
        if free > 0:
            sources.append({'type': 'stock', 'ref': r['code'], 'quantity': free,
                            'available': 0 if reason else free, 'date': today, 'reason': reason})
    cursor.execute(PO_LINE_SQL + " WHERE i.product_id=%s AND po.status<>'Cancelled'", (product_id,))
    pos = []
    for r in cursor.fetchall():
        outstanding, due, reason = po_line_state(r, today)
        if outstanding > 0:
            pos.append({'type': 'po', 'ref': r['po_code'], 'po_item_id': r['po_item_id'], 'line_no': r['line_no'],
                        'quantity': outstanding, 'available': 0 if reason else outstanding,
                        'date': due, 'reason': reason})
    cursor.execute("SELECT id, code, quantity, start_date, due_date FROM production_order "
                   "WHERE product_id=%s AND status='Open'", (product_id,))
    for r in cursor.fetchall():
        reason = 'MO_OVERDUE' if r['due_date'] < today else (
            'MATERIAL_LATE' if material_late(cursor, r['id'], r['start_date'], today) else None)
        # id âm: đi chung đường với dòng PO khi ghi lời hứa mà không trùng khóa
        pos.append({'type': 'po', 'production': True, 'ref': r['code'], 'po_item_id': -int(r['id']), 'line_no': None,
                    'quantity': int(r['quantity']), 'available': 0 if reason else int(r['quantity']),
                    'date': r['due_date'], 'reason': reason})
    pos.sort(key=lambda s: (s['date'] or date.max, s['po_item_id']))
    return sources + pos


PENDING_MATERIAL_SQL = """
    SELECT o.id, o.code, o.created_at, m.component_id,
           m.quantity - COALESCE((SELECT SUM(r.quantity) FROM production_reservation r
                                   WHERE r.production_order_id = o.id AND r.component_id = m.component_id), 0) AS pending
    FROM production_material m JOIN production_order o ON o.id = m.production_order_id
    WHERE o.status='Open'
"""


def material_late(cursor, mo_id, start_date, today):
    """Phần nguyên liệu chưa giữ được có về kịp ngày bắt đầu không."""
    cursor.execute(PENDING_MATERIAL_SQL + " AND o.id=%s", (mo_id,))
    for r in cursor.fetchall():
        if int(r['pending']) <= 0:
            continue
        sources = supply_sources(cursor, r['component_id'], today)      # nguyên liệu không có lệnh SX (một cấp)
        ready = walk(sources, claims(cursor, r['component_id']), ('mo', mo_id), int(r['pending']), today)['date']
        if not ready or ready > max(start_date, today):
            return True
    return False


def allocate(sources, need, today):
    """Lấy `need` từ các nguồn (kho trước, PO sớm trước), trừ vào `available`. Ngày None nếu không đủ."""
    taken, left = [], int(need)
    for s in sources:
        take = min(s['available'], left)
        if take <= 0:
            continue
        s['available'] -= take
        left -= take
        taken.append((s, take))
    from_stock = sum(q for s, q in taken if s['type'] == 'stock')
    po = [{'po_item_id': s['po_item_id'], 'po': s['ref'], 'quantity': q, 'date': s['date'].isoformat()}
          for s, q in taken if s['type'] == 'po']
    promised = None
    if left == 0:
        promised = max([s['date'] for s, _ in taken], default=today)
    return {'date': promised, 'from_stock': from_stock, 'from_po': sum(x['quantity'] for x in po),
            'shortage': left, 'taken': taken,
            'stock': [{'warehouse': s['ref'], 'quantity': q} for s, q in taken if s['type'] == 'stock'],
            'po': po}


def claims(cursor, product_id):
    """Phần hàng các đơn Pending đã được hứa, theo thứ tự ưu tiên. Mỗi dòng đơn gồm một hay nhiều phần:
    số lượng hứa lần đầu giữ chỗ cũ; phần TĂNG thêm xếp theo lúc được hứa (chưa hứa thì xếp cuối);
    giảm số lượng thì bỏ phần thêm sau cùng. Đổi sản phẩm không mang chỗ cũ sang."""
    cursor.execute("""
        SELECT i.id AS order_item_id, i.quantity, o.code AS order_code, p.id, p.product_id,
               p.quantity AS promised_qty, p.created_at
        FROM order_promise p
        JOIN sales_order_item i ON i.id = p.order_item_id
        JOIN sales_order o ON o.id = i.order_id
        WHERE o.status='Pending' AND i.product_id=%s
    """, (product_id,))
    revisions = {}
    for r in sorted(cursor.fetchall(), key=lambda r: (r['created_at'], r['id'])):
        revisions.setdefault(r['order_item_id'], []).append(r)
    anchored, waiting = [], []
    for item_id, rows in revisions.items():
        parts = []                                   # [khóa ưu tiên, số lượng]
        for r in rows:
            target = r['promised_qty'] if r['product_id'] == product_id else 0
            covered = sum(q for _, q in parts)
            if target > covered:
                parts.append([(r['created_at'], r['id']), target - covered])
            while covered > target:
                cut = min(parts[-1][1], covered - target)
                parts[-1][1] -= cut
                covered -= cut
                if not parts[-1][1]:
                    parts.pop()
        current, code = int(rows[0]['quantity']), rows[0]['order_code']
        for key, qty in parts:
            qty = min(qty, current)
            if qty:
                anchored.append((key, {'order_item_id': item_id, 'order_code': code, 'quantity': qty}))
                current -= qty
        if current:
            waiting.append(((rows[0]['created_at'], rows[0]['id']),
                            {'order_item_id': item_id, 'order_code': code, 'quantity': current}))
    cursor.execute(PENDING_MATERIAL_SQL + " AND m.component_id=%s", (product_id,))
    for r in cursor.fetchall():
        if int(r['pending']) > 0:
            anchored.append(((r['created_at'], 0), {'order_item_id': ('mo', r['id']), 'order_code': r['code'],
                                                    'quantity': int(r['pending'])}))
    return [c for _, c in sorted(anchored, key=lambda x: x[0]) + sorted(waiting, key=lambda x: x[0])]


def merge(parts, today):
    """Gộp nhiều phần phân bổ của cùng một dòng đơn thành một kết quả."""
    taken = [t for p in parts for t in p['taken']]
    shortage = sum(p['shortage'] for p in parts)
    stock, po = {}, {}
    for source, q in taken:
        if source['type'] == 'stock':
            stock[source['ref']] = stock.get(source['ref'], 0) + q
        else:
            entry = po.setdefault(source['po_item_id'], {'po_item_id': source['po_item_id'], 'po': source['ref'],
                                                         'quantity': 0, 'date': source['date'].isoformat()})
            entry['quantity'] += q
    promised = None if shortage else max((s['date'] for s, _ in taken), default=today)
    return {'date': promised, 'from_stock': sum(stock.values()), 'from_po': sum(e['quantity'] for e in po.values()),
            'shortage': shortage, 'taken': taken,
            'stock': [{'warehouse': w, 'quantity': q} for w, q in stock.items()], 'po': list(po.values())}


def walk(sources, segments, line_id, quantity, today, claimed=None):
    """Chia nguồn theo thứ tự ưu tiên tới hết phần của `line_id` (dòng chưa hứa đứng sau tất cả).
    `claimed` (nếu có) cộng dồn phần các dòng KHÁC đã chiếm của từng nguồn."""
    left = sum(1 for c in segments if c['order_item_id'] == line_id)
    mine = []
    for c in segments:
        result = allocate(sources, c['quantity'], today)
        if c['order_item_id'] == line_id:
            mine.append(result)
            left -= 1
            if not left:
                break
        elif claimed is not None:
            for source, q in result['taken']:
                claimed[id(source)] = claimed.get(id(source), 0) + q
    if not mine:
        mine.append(allocate(sources, quantity, today))
    return merge(mine, today)


def atp(cursor, product_id, quantity, today, order_item_id=None):
    """ATP của một nhu cầu: trừ các lời hứa đứng trước nó."""
    sources = supply_sources(cursor, product_id, today)
    claimed = {}
    result = walk(sources, claims(cursor, product_id), order_item_id, quantity, today, claimed)
    used = {}
    for s, q in result['taken']:
        used[id(s)] = used.get(id(s), 0) + q
    free = [s['available'] + used.get(id(s), 0) for s in sources]      # còn lại cho chính nhu cầu này
    listed = [{'Type': 'Stock' if s['type'] == 'stock' else 'Production' if s.get('production') else 'PurchaseOrder',
               'WarehouseID' if s['type'] == 'stock' else 'ProductionOrderID' if s.get('production') else 'POID': s['ref'],
               'LineNo': s.get('line_no'), 'Quantity': s['quantity'], 'ClaimedByPromises': claimed.get(id(s), 0),
               'Available': a, 'Allocated': used.get(id(s), 0),
               'Date': s['date'].isoformat() if s['date'] else None,
               'Included': s['reason'] is None, 'ReasonCode': s['reason'],
               'Reason': EXCLUDE_REASONS.get(s['reason'])} for s, a in zip(sources, free)]
    cursor.execute("""
        SELECT COALESCE(SUM(i.quantity), 0) AS n FROM sales_order_item i JOIN sales_order o ON o.id = i.order_id
        WHERE o.status='Pending' AND i.product_id=%s AND i.id <> %s
          AND NOT EXISTS (SELECT 1 FROM order_promise p WHERE p.order_item_id = i.id)
    """, (product_id, order_item_id or 0))
    row = cursor.fetchone()
    return {'Requested': int(quantity),
            'AvailableNow': sum(a for s, a in zip(sources, free) if s['type'] == 'stock'),
            'TotalAvailable': sum(free), 'EarliestDate': result['date'].isoformat() if result['date'] else None,
            'Shortage': result['shortage'], 'UnpromisedPendingDemand': int(row['n']) if row else 0,
            'Sources': listed}


# ── Lời hứa ────────────────────────────────────────────────────────────────
def latest_promise(cursor, order_item_id):
    cursor.execute("SELECT * FROM order_promise WHERE order_item_id=%s ORDER BY revision DESC LIMIT 1",
                   (order_item_id,))
    return cursor.fetchone()


def load_sources(raw):
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode('utf-8')
    return json.loads(raw) if raw else {'stock': [], 'po': []}


def _po_key(entries):
    return sorted((e['po_item_id'], e['quantity'], e['date']) for e in entries)


def same_promise(old, product_id, quantity, new, today):
    """Kho hàng cụ thể đổi không tính là đổi lời hứa; "giao từ tồn" cũ vẫn đúng khi sang ngày mới."""
    if not old or old['product_id'] != product_id or old['quantity'] != quantity:
        return False
    if (old['from_stock'], old['from_po']) != (new['from_stock'], new['from_po']):
        return False
    if _po_key(load_sources(old['sources'])['po']) != _po_key(new['po']):
        return False
    if old['promised_date'] == new['date']:
        return True
    return not new['po'] and bool(old['promised_date'] and new['date']) and old['promised_date'] <= today


def add_revision(cursor, old, order_item_id, product_id, quantity, new, reason, user_id):
    revision = (old['revision'] if old else 0) + 1
    cursor.execute("""
        INSERT INTO order_promise (order_item_id, revision, product_id, quantity, promised_date, from_stock,
                                   from_po, sources, reason, created_by_user_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (order_item_id, revision, product_id, quantity, new['date'], new['from_stock'], new['from_po'],
          json.dumps({'stock': new['stock'], 'po': new['po']}), str(reason)[:255], user_id))
    return revision


def current_plan(cursor, product_id, today):
    """{order_item_id: (mã đơn, số lượng, phân bổ)} cho mọi lời hứa đang hiệu lực theo số liệu hiện tại."""
    segments = claims(cursor, product_id)
    if not segments:
        return {}
    sources = supply_sources(cursor, product_id, today)
    parts, info = {}, {}
    for c in segments:
        item = c['order_item_id']
        if isinstance(item, tuple):                  # nguyên liệu của lệnh SX: chiếm nguồn, không phải lời hứa
            allocate(sources, c['quantity'], today)
            continue
        parts.setdefault(item, []).append(allocate(sources, c['quantity'], today))
        code, qty = info.get(item, (c['order_code'], 0))
        info[item] = (code, qty + c['quantity'])
    return {item: (*info[item], merge(p, today)) for item, p in parts.items()}


def recompute(cursor, product_ids, reason, user_id):
    """Tính lại mọi lời hứa của các sản phẩm; chỉ ghi revision khi kết quả đổi. Gọi khi ĐÃ khóa sản phẩm."""
    today = date.today()
    changed = []
    for product_id in related_products(cursor, product_ids):
        for item_id, (order_code, quantity, new) in current_plan(cursor, product_id, today).items():
            old = latest_promise(cursor, item_id)
            if same_promise(old, product_id, quantity, new, today):
                continue
            add_revision(cursor, old, item_id, product_id, quantity, new, reason, user_id)
            changed.append({'OrderID': order_code,
                            'OldDate': old['promised_date'].isoformat() if old and old['promised_date'] else None,
                            'NewDate': new['date'].isoformat() if new['date'] else None})
    return changed


# ── PR cho phần thiếu ──────────────────────────────────────────────────────
def pending_pr_quantity(cursor, order_item_id, product_id, today):
    """SL đã lập PR cho dòng đơn mà ATP CHƯA tính (để không mua trùng). PR đã thành PO được ATP tính,
    đã nhận hoặc đã đóng thiếu thì không trừ nữa (tránh trừ hai lần / trừ hàng không về)."""
    cursor.execute("""
        SELECT s.quantity, pr.id AS pr_id, pr.status, pr.code FROM purchase_requisition_source s
        JOIN purchase_requisition_item i ON i.id = s.pr_item_id
        JOIN purchase_requisition pr ON pr.id = i.pr_id
        WHERE s.order_item_id=%s AND i.product_id=%s AND pr.status NOT IN ('Rejected','Cancelled')
    """, (order_item_id, product_id))
    total, refs = 0, []
    for link in cursor.fetchall():
        pending = int(link['quantity'])
        if link['status'] == 'Converted':
            cursor.execute(PO_LINE_SQL + " WHERE po.pr_id=%s AND i.product_id=%s AND po.status<>'Cancelled'",
                           (link['pr_id'], product_id))
            open_qty = 0
            for row in cursor.fetchall():
                outstanding, _, reason = po_line_state(row, today)
                if reason in ('NOT_SENT', 'NO_DATE', 'OVERDUE'):
                    open_qty += max(outstanding, 0)
            pending = min(pending, open_qty)
        if pending:
            total += pending
            refs.append(link['code'])
    return total, refs


# ── Đánh giá nhà cung cấp (K28) ────────────────────────────────────────────
def supplier_on_time(cursor, today):
    """{supplier_id: (tỷ lệ % hoặc None, số PO đã đến hạn đánh giá)}. So với ngày HẸN BAN ĐẦU (dời ngày
    không xóa được trễ). Đúng hạn = mọi dòng nhận đủ số lượng trước hạn; quá hạn chưa đủ = trễ."""
    cursor.execute("""
        SELECT i.id, i.quantity, i.expected_date AS line_date, po.expected_date AS head_date, po.id AS po_id,
               po.supplier_id, po.status, po.sent_at, DATE(po.updated_at) AS updated_on,
               (SELECT COUNT(*) FROM purchase_order_closure c WHERE c.po_id = po.id) AS closed
        FROM purchase_order_item i JOIN purchase_order po ON po.id = i.po_id
    """)
    lines = cursor.fetchall()
    cursor.execute("SELECT po_item_id, old_date, new_date FROM po_expected_date_history ORDER BY changed_at, id")
    original = {}
    for h in cursor.fetchall():
        first = h['old_date'] or h['new_date']
        if first:
            original.setdefault(h['po_item_id'], first)
    cursor.execute("""
        SELECT gi.po_item_id, DATE(g.received_at) AS day, gi.quantity FROM goods_receipt_item gi
        JOIN goods_receipt g ON g.id = gi.grn_id AND g.status='Posted'
    """)
    receipts = {}
    for r in cursor.fetchall():
        receipts.setdefault(r['po_item_id'], []).append((r['day'], int(r['quantity'])))
    orders = {}
    for l in lines:
        due = original.get(l['id']) or l['line_date'] or l['head_date']
        got = receipts.get(l['id'], [])
        if not due or l['status'] == 'Draft' or (l['status'] == 'Ordered' and not l['sent_at']):
            continue
        if l['status'] == 'Cancelled':
            result = False if l['updated_on'] and l['updated_on'] > due else None
            if result is None:
                continue
        elif sum(q for day, q in got if day <= due) >= l['quantity']:
            result = True
        elif due < today or int(l['closed'] or 0):
            result = False
        else:
            result = None
        orders.setdefault((l['supplier_id'], l['po_id']), []).append(result)
    tally = {}
    for (supplier_id, _), results in orders.items():
        if False in results:
            on_time = 0
        elif all(results):
            on_time = 1
        else:
            continue
        done, good = tally.get(supplier_id, (0, 0))
        tally[supplier_id] = (done + 1, good + on_time)
    return {sid: (round(100 * good / done, 2), done) for sid, (done, good) in tally.items()}


def promise_lines(cursor, lines, reason, user_id):
    """Ghi lời hứa cho các dòng đơn Pending (giữ thứ tự ưu tiên nếu đã hứa; dòng mới xếp cuối)."""
    today = date.today()
    for line in lines:
        sources = supply_sources(cursor, line['product_id'], today)
        new = walk(sources, claims(cursor, line['product_id']), line['id'], line['quantity'], today)
        old = latest_promise(cursor, line['id'])
        if not same_promise(old, line['product_id'], line['quantity'], new, today):
            add_revision(cursor, old, line['id'], line['product_id'], line['quantity'], new, reason, user_id)
