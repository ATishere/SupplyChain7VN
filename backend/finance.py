"""Phase 4.0: thu tiền thủ công cho hóa đơn nội bộ.

Mọi thao tác khóa dòng hóa đơn trước rồi mới cộng số đã thu (giao dịch READ COMMITTED), nên hai lần thu
đồng thời hoặc thu trong lúc hủy đơn không thể vượt số phải thu.
"""
from decimal import Decimal, InvalidOperation


class FinanceError(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.message, self.status = message, status


def parse_amount(value):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise FinanceError('Số tiền không hợp lệ', 400)
    if not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal('0.01')):
        raise FinanceError('Số tiền phải lớn hơn 0, tối đa 2 chữ số thập phân', 400)
    return amount


def _paid(cursor, invoice_pk):
    cursor.execute("SELECT COALESCE(SUM(amount), 0) AS paid FROM payment WHERE invoice_id=%s AND status='Completed'",
                   (invoice_pk,))
    return cursor.fetchone()['paid']


def paid_for_order(cursor, order_pk):
    """Khóa hóa đơn của đơn (nếu có) và trả số đã thu."""
    cursor.execute("SELECT id FROM sales_invoice WHERE order_id=%s FOR UPDATE", (order_pk,))
    row = cursor.fetchone()
    return _paid(cursor, row['id']) if row else Decimal(0)


def record_payment(cursor, invoice_no, amount, method, client_key, reference_no, user_id):
    """Trả (payment_id, mới_tạo). Cùng ClientKey + cùng nội dung => trả bút toán cũ."""
    cursor.execute("SELECT id, order_id, status, grand_total FROM sales_invoice WHERE invoice_no=%s FOR UPDATE",
                   (invoice_no,))
    invoice = cursor.fetchone()
    if not invoice:
        raise FinanceError('Không tìm thấy hóa đơn', 404)
    cursor.execute("SELECT id, invoice_id, amount, method_code FROM payment WHERE client_key=%s", (client_key,))
    old = cursor.fetchone()
    if old:
        if (old['invoice_id'], old['amount'], old['method_code']) != (invoice['id'], amount, method):
            raise FinanceError('ClientKey đã dùng cho một bút toán khác')
        return old['id'], False
    if invoice['status'] != 'Issued':
        raise FinanceError('Hóa đơn đã hủy, không thu được')
    cursor.execute("SELECT 1 FROM payment_method WHERE code=%s", (method,))
    if not cursor.fetchone():
        raise FinanceError('Phương thức thanh toán không hợp lệ', 400)
    cursor.execute("SELECT COALESCE(SUM(reduced_subtotal + reduced_vat), 0) AS reduced FROM sales_order_closure "
                   "WHERE order_id=%s", (invoice['order_id'],))
    outstanding = invoice['grand_total'] - cursor.fetchone()['reduced'] - _paid(cursor, invoice['id'])
    if amount > outstanding:
        raise FinanceError(f'Số thu vượt số còn phải thu ({outstanding})')
    cursor.execute("INSERT INTO payment (invoice_id, method_code, amount, reference_no, recorded_by_user_id, "
                   "client_key) VALUES (%s, %s, %s, %s, %s, %s)",
                   (invoice['id'], method, amount, reference_no, user_id, client_key))
    return cursor.lastrowid, True


def void_payment(cursor, payment_id, reason, user_id):
    cursor.execute("SELECT invoice_id, method_code FROM payment WHERE id=%s", (payment_id,))
    row = cursor.fetchone()
    if not row:
        raise FinanceError('Không tìm thấy bút toán', 404)
    if row['method_code'] == 'VNPAY':
        raise FinanceError('Tiền đã vào qua VNPay, không hủy tay được')
    cursor.execute("SELECT id FROM sales_invoice WHERE id=%s FOR UPDATE", (row['invoice_id'],))
    cursor.fetchall()
    cursor.execute("SELECT status FROM payment WHERE id=%s FOR UPDATE", (payment_id,))
    if cursor.fetchone()['status'] != 'Completed':
        raise FinanceError('Bút toán đã hủy')
    cursor.execute("UPDATE payment SET status='Void' WHERE id=%s", (payment_id,))
    cursor.execute("INSERT INTO payment_void (payment_id, reason, voided_by_user_id) VALUES (%s, %s, %s)",
                   (payment_id, reason, user_id))


def receivables(cursor, limit=200):
    """Hóa đơn mới nhất trước, kèm các bút toán."""
    cursor.execute("""
        SELECT s.id AS pk, s.invoice_no AS InvoiceNo, o.code AS OrderID, c.name AS CustomerName,
               s.issue_date AS IssueDate, s.status AS Status, s.grand_total AS GrandTotal,
               s.grand_total - COALESCE(x.reduced_subtotal + x.reduced_vat, 0) AS Receivable
        FROM sales_invoice s JOIN sales_order o ON o.id = s.order_id JOIN customer c ON c.id = o.customer_id
        LEFT JOIN sales_order_closure x ON x.order_id = s.order_id
        ORDER BY s.id DESC LIMIT %s
    """, (limit,))
    invoices = cursor.fetchall()
    by_pk = {r.pop('pk'): r for r in invoices}
    for row in by_pk.values():
        row['Payments'], row['Paid'] = [], Decimal(0)
    if by_pk:
        marks = ','.join(['%s'] * len(by_pk))
        cursor.execute(f"""
            SELECT p.invoice_id, p.id AS PaymentID, p.amount AS Amount, p.method_code AS Method, p.status AS Status,
                   p.reference_no AS ReferenceNo, p.paid_at AS PaidAt, v.reason AS VoidReason
            FROM payment p LEFT JOIN payment_void v ON v.payment_id = p.id
            WHERE p.invoice_id IN ({marks}) ORDER BY p.id
        """, tuple(by_pk))
        for p in cursor.fetchall():
            row = by_pk[p.pop('invoice_id')]
            row['Payments'].append(p)
            if p['Status'] == 'Completed':
                row['Paid'] += p['Amount']
    for row in invoices:
        row['Outstanding'] = row['Receivable'] - row['Paid'] if row['Status'] == 'Issued' else Decimal(0)
    return invoices
