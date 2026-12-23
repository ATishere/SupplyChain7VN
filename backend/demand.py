"""Phase 4.0: dữ liệu đầu vào cho phân tích. Chỉ đọc, không sửa dữ liệu nghiệp vụ."""
from datetime import date, timedelta

REJECT_CODES = ('OUT_OF_STOCK', 'PRICE', 'CREDIT', 'CUSTOMER_REQUEST', 'OTHER')


def weekly(cursor, product_pk, weeks, today=None):
    """`weeks` tuần gần nhất (thứ Hai đầu tuần, gồm tuần này), tuần không bán ghi 0."""
    today = today or date.today()
    last = today - timedelta(days=today.weekday())
    first = last - timedelta(weeks=weeks - 1)
    totals = {first + timedelta(weeks=n): 0 for n in range(weeks)}
    cursor.execute("SELECT demand_date, quantity FROM v_demand_daily WHERE product_id=%s AND demand_date >= %s "
                   "AND demand_date < %s", (product_pk, first, last + timedelta(weeks=1)))
    for row in cursor.fetchall():
        day = row['demand_date']
        totals[day - timedelta(days=day.weekday())] += int(row['quantity'])
    return [{'WeekStart': week, 'Quantity': quantity} for week, quantity in totals.items()]


def lost(cursor, limit=200):
    """Nhu cầu bị từ chối, kèm lý do."""
    cursor.execute("""
        SELECT o.code AS OrderID, p.sku AS ProductID, i.quantity AS Quantity, o.order_date AS OrderDate,
               r.reason_code AS ReasonCode, r.note AS Note
        FROM sales_order_rejection r
        JOIN sales_order o ON o.id = r.order_id
        JOIN sales_order_item i ON i.order_id = o.id
        JOIN product p ON p.id = i.product_id
        ORDER BY r.rejected_at DESC, o.id DESC, i.line_no LIMIT %s
    """, (limit,))
    return cursor.fetchall()


def lead_times(cursor):
    cursor.execute("""
        SELECT s.code AS SupplierID, s.name AS SupplierName, p.sku AS ProductID, p.name AS ProductName,
               COUNT(*) AS Samples, ROUND(AVG(v.days), 1) AS AverageDays, MIN(v.days) AS MinDays,
               MAX(v.days) AS MaxDays
        FROM v_po_lead_time v
        JOIN supplier s ON s.id = v.supplier_id
        JOIN product p ON p.id = v.product_id
        GROUP BY s.code, s.name, p.sku, p.name
        ORDER BY s.code, p.sku
    """)
    return cursor.fetchall()
