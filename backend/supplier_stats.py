"""Phase 4.3: đánh giá nhà cung cấp từ lịch sử giao dịch. Chỉ đọc; luật cố định, không phải AI."""
from datetime import date, datetime, timedelta, timezone
from statistics import median

MIN_SAMPLE = 5
ON_TIME_MIN = 80
FILL_MIN = 95
REJECT_MAX = 1
TREND_DAYS, TREND_SAMPLE, TREND_DROP = 90, 3, 20


def judge_line(line, receipts, today):
    """Một dòng PO -> {on_time, delay, fill, overdue_open}; None = không dùng để đánh giá.
    receipts = [(ngày nhận, số lượng)]."""
    due, status = line['due'], line['status']
    if not due or status == 'Draft':
        return None
    if not receipts and (not line['sent_at'] or line['rejected']):
        return None
    total, done_day = 0, None
    for day, quantity in sorted(receipts):
        total += quantity
        if total >= line['quantity']:
            done_day = day
            break
    got = min(sum(q for _, q in receipts), line['quantity'])
    fill = got / line['quantity']
    if status == 'Cancelled':
        if not (line['updated_on'] and line['updated_on'] > due):
            return None
        return {'on_time': False, 'delay': None, 'fill': fill, 'overdue_open': False}
    closed = bool(line['closed'])
    on_time = True if done_day and done_day <= due else (False if due < today or closed else None)
    return {'on_time': on_time,
            'delay': max(0, (done_day - due).days) if done_day else None,
            'fill': fill if done_day or due < today or closed else None,
            'overdue_open': due < today and not done_day and not closed}


def orders(cursor, today, product_pk=None):
    """Một dòng cho mỗi PO (chỉ tính các dòng của product_pk nếu có)."""
    cursor.execute("""
        SELECT i.id, i.product_id, i.quantity, i.expected_date AS line_date, po.expected_date AS head_date,
               po.id AS po_id, po.supplier_id, po.status, po.sent_at, DATE(po.updated_at) AS updated_on,
               (SELECT COUNT(*) FROM purchase_order_closure c WHERE c.po_id = po.id) AS closed
        FROM purchase_order_item i JOIN purchase_order po ON po.id = i.po_id
    """)
    lines = [l for l in cursor.fetchall() if product_pk is None or l['product_id'] == product_pk]
    cursor.execute("SELECT po_item_id, old_date, new_date FROM po_expected_date_history ORDER BY changed_at, id")
    original = {}
    for row in cursor.fetchall():
        first = row['old_date'] or row['new_date']
        if first:
            original.setdefault(row['po_item_id'], first)
    cursor.execute("""
        SELECT gi.po_item_id, DATE(g.received_at) AS day, gi.quantity FROM goods_receipt_item gi
        JOIN goods_receipt g ON g.id = gi.grn_id AND g.status='Posted'
    """)
    receipts = {}
    for row in cursor.fetchall():
        receipts.setdefault(row['po_item_id'], []).append((row['day'], int(row['quantity'])))
    cursor.execute("SELECT po_id, kind FROM po_supplier_response WHERE kind IN ('CONFIRM', 'REJECT') "
                   "ORDER BY created_at, id")
    answers = {row['po_id']: row['kind'] for row in cursor.fetchall()}

    grouped = {}
    for line in lines:
        rejected = answers.get(line['po_id']) == 'REJECT'
        po = grouped.setdefault(line['po_id'], {
            'supplier_id': line['supplier_id'], 'sent_at': line['sent_at'], 'rejected': rejected,
            'received': 0, 'lines': []})
        got = receipts.get(line['id'], [])
        po['received'] += sum(q for _, q in got)
        due = original.get(line['id']) or line['line_date'] or line['head_date']
        result = judge_line({**line, 'quantity': int(line['quantity']), 'due': due, 'closed': int(line['closed'] or 0),
                             'rejected': rejected}, got, today)
        if result:
            po['lines'].append({**result, 'due': due})
    for po in grouped.values():
        judged = po.pop('lines')
        flags = [l['on_time'] for l in judged]
        delays = [l['delay'] for l in judged]
        po['due'] = max((l['due'] for l in judged), default=None)
        po['on_time'] = False if False in flags else (True if flags and all(flags) else None)
        po['delay'] = max(delays) if delays and None not in delays else None
        po['fills'] = [l['fill'] for l in judged if l['fill'] is not None]
        po['overdue_open'] = any(l['overdue_open'] for l in judged)
    return list(grouped.values())


def percent(part, whole):
    return round(100 * part / whole, 2) if whole else None


def on_time(cursor, today):
    """{supplier_id: (tỷ lệ đúng hạn %, số PO đã đánh giá)} trên toàn bộ lịch sử (cột ở danh sách NCC)."""
    tally = {}
    for po in orders(cursor, today):
        if po['on_time'] is None:
            continue
        done, good = tally.get(po['supplier_id'], (0, 0))
        tally[po['supplier_id']] = (done + 1, good + po['on_time'])
    return {sid: (percent(good, done), done) for sid, (done, good) in tally.items()}


def risk(stats):
    """(mức hoặc None, cờ). Recent/Previous = (số PO đến hạn, số đúng hạn) của hai đoạn 90 ngày."""
    enough = stats['DuePOs'] >= MIN_SAMPLE
    flags = []
    add = lambda code, text: flags.append({'Code': code, 'Text': text})
    if stats['OverdueOpenPOs']:
        add('OVERDUE_OPEN', f"{stats['OverdueOpenPOs']} đơn mua quá hạn chưa nhận đủ")
    if enough:
        if stats['OnTimeRate'] < ON_TIME_MIN:
            add('ON_TIME_LOW', f'Đúng hạn dưới {ON_TIME_MIN}%')
        if stats['FillRate'] is not None and stats['FillRate'] < FILL_MIN:
            add('FILL_LOW', f'Đáp ứng số lượng dưới {FILL_MIN}%')
        if stats['RejectedPOs'] > REJECT_MAX:
            add('REJECTIONS', f"Đã từ chối {stats['RejectedPOs']} đơn mua")
        (now_n, now_good), (old_n, old_good) = stats['Recent'], stats['Previous']
        if min(now_n, old_n) >= TREND_SAMPLE and percent(old_good, old_n) - percent(now_good, now_n) >= TREND_DROP:
            add('DOWNTREND', f'Đúng hạn {TREND_DAYS} ngày gần đây giảm so với {TREND_DAYS} ngày trước đó')
    level = None if not enough else ('LOW', 'WATCH', 'HIGH')[min(len(flags), 2)]
    return level, flags


def rfq_answers(cursor, since, product_pk=None):
    """{supplier_id: [số lời mời tính được, [giờ trả lời]]}."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    query = ("SELECT v.supplier_id, r.published_at, r.deadline, MIN(q.submitted_at) AS first_quote "
             "FROM rfq_invite v JOIN rfq r ON r.id = v.rfq_id "
             "LEFT JOIN quote q ON q.rfq_id = v.rfq_id AND q.supplier_id = v.supplier_id "
             "WHERE r.published_at >= %s AND r.status <> 'Cancelled'")
    params = [since]
    if product_pk:
        query += " AND EXISTS (SELECT 1 FROM rfq_item i WHERE i.rfq_id = r.id AND i.product_id = %s)"
        params.append(product_pk)
    cursor.execute(query + " GROUP BY v.supplier_id, r.id, r.published_at, r.deadline", params)
    result = {}
    for row in cursor.fetchall():
        if not row['first_quote'] and row['deadline'] > now:
            continue
        entry = result.setdefault(row['supplier_id'], [0, []])
        entry[0] += 1
        if row['first_quote']:
            entry[1].append((row['first_quote'] - row['published_at']).total_seconds() / 3600)
    return result


def scorecard(cursor, months, product_pk=None, today=None):
    today = today or date.today()
    since = today - timedelta(days=round(months * 30.4375))
    by_supplier = {}
    for po in orders(cursor, today, product_pk):
        by_supplier.setdefault(po['supplier_id'], []).append(po)
    answers = rfq_answers(cursor, since, product_pk)
    lead = {}
    if product_pk:
        cursor.execute("SELECT supplier_id, COUNT(*) AS n, AVG(days) AS days FROM v_po_lead_time "
                       "WHERE product_id=%s GROUP BY supplier_id", (product_pk,))
        lead = {r['supplier_id']: (int(r['n']), round(float(r['days']), 1)) for r in cursor.fetchall()}
        cursor.execute("SELECT supplier_id FROM supplier_product WHERE product_id=%s", (product_pk,))
        linked = {r['supplier_id'] for r in cursor.fetchall()} | set(by_supplier) | set(answers)
    cursor.execute("SELECT id, code, name FROM supplier WHERE deleted_at IS NULL ORDER BY name, code")
    rows = []
    for supplier in cursor.fetchall():
        sid = supplier['id']
        if product_pk and sid not in linked:
            continue
        mine = by_supplier.get(sid, [])
        inside = [p for p in mine if p['due'] and (p['due'] >= since or p['overdue_open'])]
        judged = [p for p in inside if p['on_time'] is not None]
        delays = [p['delay'] for p in inside if p['delay'] is not None]
        fills = [f for p in inside for f in p['fills']]
        sent = [p for p in mine if p['sent_at'] and p['sent_at'].date() >= since]
        trend = {}
        for po in judged:
            month = trend.setdefault(po['due'].strftime('%Y-%m'), [0, 0])
            month[0] += 1
            month[1] += po['on_time']

        def window(first, last):
            part = [p for p in judged if first <= (today - p['due']).days < last]
            return len(part), sum(p['on_time'] for p in part)

        invited, hours = answers.get(sid, (0, []))
        good = sum(p['on_time'] for p in judged)
        stats = {
            'SupplierID': supplier['code'], 'SupplierName': supplier['name'],
            'DuePOs': len(judged), 'OnTimePOs': good, 'OnTimeRate': percent(good, len(judged)),
            'Enough': len(judged) >= MIN_SAMPLE,
            'CompletedPOs': len(delays),
            'AvgDelayDays': round(sum(delays) / len(delays), 1) if delays else None,
            'MedianDelayDays': round(float(median(delays)), 1) if delays else None,
            'FillRate': percent(sum(fills), len(fills)), 'FillLines': len(fills),
            'ReceivedQuantity': sum(p['received'] for p in inside),
            'OverdueOpenPOs': sum(p['overdue_open'] for p in inside),
            'SentPOs': len(sent), 'RejectedPOs': sum(p['rejected'] for p in sent),
            'RfqInvited': invited, 'RfqResponded': len(hours),
            'RfqMedianHours': round(median(hours), 1) if hours else None,
            'LeadTimeSamples': lead.get(sid, (0, None))[0] if product_pk else None,
            'LeadTimeAvgDays': lead.get(sid, (0, None))[1],
            'Trend': [{'Month': m, 'Due': n, 'OnTime': g} for m, (n, g) in sorted(trend.items())],
        }
        stats['Risk'], stats['Flags'] = risk({**stats, 'Recent': window(0, TREND_DAYS),
                                              'Previous': window(TREND_DAYS, 2 * TREND_DAYS)})
        rows.append(stats)
    return {'AsOf': today, 'Months': months,
            'Thresholds': {'MinSample': MIN_SAMPLE, 'OnTimeMin': ON_TIME_MIN, 'FillMin': FILL_MIN},
            'Suppliers': rows}


def price_history(cursor, product_pk, limit=500):
    """Đơn giá trước VAT: PO đã gửi (không hủy) và báo giá của RFQ đã hết hạn nộp."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    cursor.execute("""
        SELECT s.code AS SupplierID, s.name AS SupplierName, 'PO' AS Source, po.code AS DocumentID,
               po.order_date AS Date, i.unit_price AS UnitPrice, i.quantity AS Quantity
        FROM purchase_order_item i
        JOIN purchase_order po ON po.id = i.po_id
        JOIN supplier s ON s.id = po.supplier_id
        WHERE i.product_id=%s AND po.sent_at IS NOT NULL AND po.status <> 'Cancelled'
    """, (product_pk,))
    rows = cursor.fetchall()
    cursor.execute("""
        SELECT s.code AS SupplierID, s.name AS SupplierName, 'QUOTE' AS Source, r.code AS DocumentID,
               DATE(q.submitted_at) AS Date, qi.unit_price AS UnitPrice, ri.quantity AS Quantity
        FROM quote_item qi
        JOIN quote q ON q.id = qi.quote_id
        JOIN rfq_item ri ON ri.id = qi.rfq_item_id
        JOIN rfq r ON r.id = q.rfq_id
        JOIN supplier s ON s.id = q.supplier_id
        WHERE ri.product_id=%s AND r.status <> 'Cancelled' AND r.deadline <= %s
    """, (product_pk, now))
    rows += cursor.fetchall()
    rows.sort(key=lambda r: (r['Date'], r['DocumentID']))
    return rows[-limit:]
