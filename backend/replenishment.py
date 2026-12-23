"""Phase 4.2: đề xuất nhập hàng. Thống kê cơ bản trên lịch sử, không phải AI; chỉ đọc.
Vị thế tồn = khả dụng + đang về + đang đặt chưa chắc ngày - cam kết chưa giữ (mỗi lượng đếm một lần)."""
from datetime import date, timedelta
from math import ceil, sqrt

import supply

WINDOW_DAYS = 90
MIN_HISTORY_DAYS = 28
MIN_DEMAND_DAYS = 4
EXCESS_DAYS = 180
DISMISS_DAYS = 7
HORIZON_DAYS = 365
Z = {90: 1.2816, 95: 1.6449, 99: 2.3263}
DEFAULT_POLICY = {'MinOrderQty': 1, 'PackSize': 1, 'ServiceLevel': 95, 'ReviewDays': 30}
PIPELINE_REASONS = ('NOT_SENT', 'NO_DATE')


def demand_stats(by_day, first_day, today):
    """by_day = {ngày: số lượng}. Cửa sổ kết thúc hôm qua, ngày không bán tính 0."""
    if not first_day or first_day >= today:
        return {'Days': 0, 'Total': 0, 'Daily': 0, 'StdDev': 0, 'DemandDays': 0, 'Enough': False}
    start = max(first_day, today - timedelta(days=WINDOW_DAYS))
    series = [by_day.get(start + timedelta(days=n), 0) for n in range((today - start).days)]
    days, total = len(series), sum(series)
    mean = total / days
    std = sqrt(sum((x - mean) ** 2 for x in series) / (days - 1)) if days > 1 else 0
    active = sum(1 for x in series if x)
    return {'Days': days, 'Total': total, 'Daily': mean, 'StdDev': std, 'DemandDays': active,
            'Enough': days >= MIN_HISTORY_DAYS and active >= MIN_DEMAND_DAYS}


def levels(daily, std, lead, lead_std, service_level, review_days):
    safety = Z[service_level] * sqrt(lead * std ** 2 + (daily * lead_std) ** 2)
    point = ceil(daily * lead + safety - 1e-9)
    return {'SafetyStock': ceil(safety - 1e-9), 'ReorderPoint': point,
            'Target': point + ceil(daily * review_days - 1e-9)}


def order_quantity(need, minimum, pack):
    if need <= 0:
        return 0
    return ceil(max(need, minimum) / pack) * pack


def stockout_date(start_stock, incoming, daily, today):
    """Ngày đầu tiên tồn âm nếu mỗi ngày bán `daily`; incoming = {ngày: số lượng}."""
    stock = start_stock + sum(q for day, q in incoming.items() if day <= today)
    if stock < 0:
        return today
    if daily <= 0:
        return None
    for n in range(1, HORIZON_DAYS + 1):
        day = today + timedelta(days=n)
        stock += incoming.get(day, 0) - daily
        if stock < -1e-9:
            return day
    return None


def demand_history(cursor, product_pk, today):
    by_day, firsts = {}, []
    queries = (
        ("SELECT demand_date AS day, quantity FROM v_demand_daily WHERE product_id=%s AND demand_date < %s",),
        ("SELECT DATE(created_at) AS day, -quantity_delta AS quantity FROM stock_movement "
         "WHERE product_id=%s AND movement_type='ProductionIssue' AND DATE(created_at) < %s",),
    )
    for (query,) in queries:
        cursor.execute(query, (product_pk, today))
        for row in cursor.fetchall():
            by_day[row['day']] = by_day.get(row['day'], 0) + int(row['quantity'])
            firsts.append(row['day'])
    return by_day, min(firsts, default=None)


def lead_time(cursor, product_pk):
    """(số ngày, độ lệch, nguồn) hoặc (None, 0, None). Ưu tiên nhà cung cấp chính."""
    cursor.execute("SELECT supplier_id, lead_time_days, is_preferred FROM supplier_product WHERE product_id=%s",
                   (product_pk,))
    links = cursor.fetchall()
    preferred = next((l for l in links if l['is_preferred']), None)
    cursor.execute("SELECT supplier_id, days FROM v_po_lead_time WHERE product_id=%s", (product_pk,))
    samples = cursor.fetchall()

    def from_history(rows, label):
        days = [float(r['days']) for r in rows]
        mean = sum(days) / len(days)
        std = sqrt(sum((d - mean) ** 2 for d in days) / (len(days) - 1)) if len(days) > 1 else 0
        return round(mean, 1), std, f'{label} ({len(days)} lần nhận)'

    mine = [r for r in samples if preferred and r['supplier_id'] == preferred['supplier_id']]
    if mine:
        return from_history(mine, 'lịch sử nhà cung cấp chính')
    if preferred and preferred['lead_time_days']:
        return int(preferred['lead_time_days']), 0, 'khai báo của nhà cung cấp chính'
    if samples:
        return from_history(samples, 'lịch sử nhà cung cấp khác')
    declared = [int(l['lead_time_days']) for l in links if l['lead_time_days']]
    if declared:
        return max(declared), 0, 'khai báo nhà cung cấp'
    return None, 0, None


def policy(cursor, product_pk):
    cursor.execute("SELECT min_order_qty AS MinOrderQty, pack_size AS PackSize, service_level AS ServiceLevel, "
                   "review_days AS ReviewDays FROM replenishment_policy WHERE product_id=%s", (product_pk,))
    row = cursor.fetchone()
    return {k: int(v) for k, v in row.items()} if row else dict(DEFAULT_POLICY)


def position(cursor, product_pk, today):
    cursor.execute("SELECT b.on_hand, b.reserved FROM stock_balance b JOIN warehouse w ON w.id=b.warehouse_id "
                   "WHERE b.product_id=%s AND w.deleted_at IS NULL AND w.status='Active'", (product_pk,))
    balances = cursor.fetchall()
    sources = supply.supply_sources(cursor, product_pk, today)
    available = sum(s['available'] for s in sources if s['type'] == 'stock')
    incoming, pipeline, overdue = {}, 0, 0
    for s in sources:
        if s['type'] != 'po':
            continue
        if not s['reason']:
            incoming[s['date']] = incoming.get(s['date'], 0) + s['quantity']
        elif s['reason'] in PIPELINE_REASONS:
            pipeline += s['quantity']
        elif s['reason'] == 'OVERDUE':
            overdue += s['quantity']
    cursor.execute("SELECT COALESCE(SUM(i.quantity), 0) AS n FROM purchase_requisition_item i "
                   "JOIN purchase_requisition r ON r.id=i.pr_id WHERE i.product_id=%s "
                   "AND r.status IN ('Draft', 'Pending_Approval', 'Approved') "
                   "AND NOT EXISTS (SELECT 1 FROM purchase_order po WHERE po.pr_id=r.id AND po.status<>'Cancelled')",
                   (product_pk,))
    pipeline += int(cursor.fetchone()['n'])
    cursor.execute("SELECT COALESCE(SUM(i.quantity), 0) AS n FROM sales_order_item i "
                   "JOIN sales_order o ON o.id=i.order_id WHERE i.product_id=%s AND o.status='Pending'", (product_pk,))
    committed = int(cursor.fetchone()['n'])
    cursor.execute(supply.PENDING_MATERIAL_SQL + " AND m.component_id=%s", (product_pk,))
    committed += sum(max(int(r['pending']), 0) for r in cursor.fetchall())
    return {'OnHand': sum(int(b['on_hand']) for b in balances),
            'Reserved': sum(int(b['reserved']) for b in balances),
            'Available': available, 'IncomingByDate': incoming, 'Incoming': sum(incoming.values()),
            'Pipeline': pipeline, 'OverdueIncoming': overdue, 'Committed': committed,
            'Position': available + sum(incoming.values()) + pipeline - committed}


def unit_price(cursor, product_pk):
    cursor.execute("SELECT unit_cost FROM supplier_product WHERE product_id=%s AND is_preferred=1", (product_pk,))
    row = cursor.fetchone()
    if row and row['unit_cost'] is not None:
        return row['unit_cost']
    cursor.execute("SELECT i.unit_price FROM purchase_order_item i JOIN purchase_order po ON po.id=i.po_id "
                   "WHERE i.product_id=%s AND po.sent_at IS NOT NULL AND po.status<>'Cancelled' "
                   "ORDER BY po.order_date DESC, po.id DESC LIMIT 1", (product_pk,))
    row = cursor.fetchone()
    return row['unit_price'] if row else None


def evaluate(cursor, product, today=None):
    """product = {id, sku, name, reorder_level, created_at}."""
    today = today or date.today()
    pk = product['id']
    rule, stock = policy(cursor, pk), position(cursor, pk, today)
    by_day, first = demand_history(cursor, pk, today)
    stats = demand_stats(by_day, first, today)
    lead, lead_std, lead_source = lead_time(cursor, pk)
    cursor.execute("SELECT 1 FROM product_recipe WHERE product_id=%s", (pk,))
    manufactured = bool(cursor.fetchone())
    use_history = stats['Enough'] and lead is not None
    daily = stats['Daily'] if stats['Enough'] else None
    calc = levels(daily, stats['StdDev'], lead, lead_std, rule['ServiceLevel'], rule['ReviewDays']) \
        if use_history else {'SafetyStock': None, 'ReorderPoint': None, 'Target': None}
    incoming = stock.pop('IncomingByDate')
    out_date = stockout_date(stock['Available'] - stock['Committed'], incoming, daily, today) \
        if daily is not None else None
    slow = (stats['Total'] == 0 and stock['OnHand'] > 0
            and product['created_at'].date() <= today - timedelta(days=WINDOW_DAYS))
    excess = max(0, stock['Available'] - ceil(daily * EXCESS_DAYS)) if daily else 0
    reasons = []
    if use_history:
        need = stock['Position'] <= calc['ReorderPoint']
        quantity = order_quantity(calc['Target'] - stock['Position'], rule['MinOrderQty'], rule['PackSize']) if need else 0
        reasons.append(f"Bán trung bình {str(round(daily, 2)).replace('.', ',')}/ngày trong {stats['Days']} ngày qua")
        reasons.append(f"Lead time {lead} ngày theo {lead_source}")
        reasons.append(f"Vị thế tồn {stock['Position']} {'không cao hơn' if need else 'cao hơn'} điểm đặt hàng "
                       f"{calc['ReorderPoint']}")
    else:
        need = not slow and stock['Position'] < product['reorder_level']
        quantity = order_quantity(product['reorder_level'] - stock['Position'], rule['MinOrderQty'],
                                  rule['PackSize']) if need else 0
        reasons.append('Chưa đủ lịch sử bán' if not stats['Enough'] else 'Chưa có lead time')
        reasons.append(f"Dùng ngưỡng đặt tay {product['reorder_level']}; vị thế tồn {stock['Position']}")
    if stock['OverdueIncoming']:
        reasons.append(f"Có {stock['OverdueIncoming']} trên đơn mua quá hạn chưa về, chưa tính: kiểm tra trước khi đặt")
    if stock['Committed']:
        reasons.append(f"Đã trừ {stock['Committed']} đang cam kết nhưng chưa giữ")
    if stock['Pipeline']:
        reasons.append(f"Đã cộng {stock['Pipeline']} đang đặt (yêu cầu mua, đơn chưa gửi hoặc chưa có ngày)")
    if quantity:
        status = 'REORDER'
    elif slow:
        status = 'SLOW'
    elif excess:
        status = 'EXCESS'
    else:
        status = 'OK' if use_history or not need else 'REORDER'
    risk = bool(out_date and lead is not None and out_date <= today + timedelta(days=ceil(lead)))
    price = unit_price(cursor, pk)
    cursor.execute("SELECT reason AS Reason, decided_at AS DecidedAt FROM replenishment_decision "
                   "WHERE product_id=%s AND decision='Dismissed' AND decided_at >= %s ORDER BY id DESC LIMIT 1",
                   (pk, today - timedelta(days=DISMISS_DAYS)))
    dismissed = cursor.fetchone()
    return {
        'ProductID': product['sku'], 'ProductName': product['name'], 'Status': status,
        'Basis': 'HISTORY' if use_history else 'MANUAL', 'Manufactured': manufactured, **stock, **calc,
        'DailyDemand': round(daily, 2) if daily is not None else None, 'HistoryDays': stats['Days'],
        'LeadTimeDays': lead, 'LeadTimeSource': lead_source, 'SuggestedQuantity': quantity,
        'ReorderLevel': product['reorder_level'],
        'EstimatedValue': price * quantity if price is not None and quantity else None,
        'StockoutDate': out_date,
        'OrderByDate': max(today, out_date - timedelta(days=ceil(lead))) if out_date and lead is not None else None,
        'StockoutRisk': risk,
        'DaysOfInventory': round(stock['Available'] / daily, 1) if daily else None,
        'TurnoverPerYear': round(daily * 365 / stock['OnHand'], 1) if daily and stock['OnHand'] else None,
        'ExcessQuantity': excess, 'Policy': rule, 'Reasons': reasons, 'Dismissed': dismissed,
    }


PRODUCT_SQL = ("SELECT id, sku, name, reorder_level, created_at FROM product "
               "WHERE deleted_at IS NULL AND status='Active'")


def product_row(cursor, sku):
    cursor.execute(PRODUCT_SQL + " AND sku=%s", (sku,))
    return cursor.fetchone()


def suggestions(cursor):
    cursor.execute(PRODUCT_SQL + " ORDER BY sku")
    today = date.today()
    items = [evaluate(cursor, p, today) for p in cursor.fetchall()]
    order = {'REORDER': 0, 'EXCESS': 1, 'SLOW': 2, 'OK': 3}
    items.sort(key=lambda i: (order[i['Status']], i['StockoutDate'] or date.max, i['ProductID']))
    return {'AsOf': today, 'Items': items}


def decisions(cursor, limit=100):
    cursor.execute("""
        SELECT p.sku AS ProductID, d.decision AS Decision, d.suggested_qty AS SuggestedQuantity,
               d.quantity AS Quantity, d.reason AS Reason, r.code AS PRID, u.username AS DecidedBy,
               d.decided_at AS DecidedAt
        FROM replenishment_decision d JOIN product p ON p.id=d.product_id
        LEFT JOIN purchase_requisition r ON r.id=d.pr_id
        LEFT JOIN app_user u ON u.id=d.decided_by_user_id
        ORDER BY d.id DESC LIMIT %s
    """, (limit,))
    return cursor.fetchall()
