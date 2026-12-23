"""Phase 4.6: VNPay SANDBOX. Ký/kiểm chữ ký và máy trạng thái giao dịch.

Địa chỉ cổng ghi cứng là sandbox: mã này không được dùng để thu tiền thật.
Chỉ `apply` (gọi từ IPN đã kiểm chữ ký hoặc từ querydr) mới ghi tiền.
"""
import hashlib
import hmac
import json
import os
import secrets
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import quote_plus

import finance

PAY_URL = 'https://sandbox.vnpayment.vn/paymentv2/vpcpay.html'
QUERY_URL = 'https://sandbox.vnpayment.vn/merchant_webapi/api/transaction'
VN_TIME = timezone(timedelta(hours=7))
EXPIRE_MINUTES = 15
QUERY_FIELDS = ('vnp_RequestId', 'vnp_Version', 'vnp_Command', 'vnp_TmnCode', 'vnp_TxnRef', 'vnp_TransactionDate',
                'vnp_CreateDate', 'vnp_IpAddr', 'vnp_OrderInfo')
REPLY_FIELDS = ('vnp_ResponseId', 'vnp_Command', 'vnp_ResponseCode', 'vnp_Message', 'vnp_TmnCode', 'vnp_TxnRef',
                'vnp_Amount', 'vnp_BankCode', 'vnp_PayDate', 'vnp_TransactionNo', 'vnp_TransactionType',
                'vnp_TransactionStatus', 'vnp_OrderInfo', 'vnp_PromotionCode', 'vnp_PromotionAmount')


def config():
    """None nếu chưa cấu hình: tính năng tắt."""
    values = {key: os.environ.get(name, '').strip() for key, name in
              (('tmn', 'VNPAY_TMN_CODE'), ('secret', 'VNPAY_HASH_SECRET'), ('return_url', 'VNPAY_RETURN_URL'))}
    return values if all(values.values()) else None


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def vn_stamp(utc):
    return utc.replace(tzinfo=timezone.utc).astimezone(VN_TIME).strftime('%Y%m%d%H%M%S')


def digest(secret, text):
    return hmac.new(secret.encode(), text.encode('utf-8'), hashlib.sha512).hexdigest()


def canonical(params):
    return '&'.join(f'{quote_plus(k)}={quote_plus(str(v))}' for k, v in sorted(params.items()))


def pay_url(cfg, txn_ref, amount, order_info, ip, created, expires):
    params = {'vnp_Version': '2.1.0', 'vnp_Command': 'pay', 'vnp_TmnCode': cfg['tmn'],
              'vnp_Amount': int(amount * 100), 'vnp_CurrCode': 'VND', 'vnp_TxnRef': txn_ref,
              'vnp_OrderInfo': order_info, 'vnp_OrderType': 'other', 'vnp_Locale': 'vn',
              'vnp_ReturnUrl': cfg['return_url'], 'vnp_IpAddr': ip or '127.0.0.1',
              'vnp_CreateDate': vn_stamp(created), 'vnp_ExpireDate': vn_stamp(expires)}
    query = canonical(params)
    return f'{PAY_URL}?{query}&vnp_SecureHash={digest(cfg["secret"], query)}'


def signature_ok(cfg, params):
    signed = {k: v for k, v in params.items()
              if k.startswith('vnp_') and k not in ('vnp_SecureHash', 'vnp_SecureHashType')}
    received = str(params.get('vnp_SecureHash') or '').lower()
    return bool(signed) and hmac.compare_digest(digest(cfg['secret'], canonical(signed)).encode(), received.encode())


# ── Tạo giao dịch ──────────────────────────────────────────────────────────
def create(cursor, cfg, invoice_pk, invoice_no, amount, user_id, ip):
    """Người gọi đã khóa hóa đơn. Còn giao dịch chờ đúng số tiền và còn hạn thì dùng lại."""
    now = utc_now()
    cursor.execute("SELECT txn_ref, pay_url FROM payment_transaction WHERE invoice_id=%s AND status='Pending' "
                   "AND amount=%s AND expires_at > %s ORDER BY id DESC LIMIT 1 FOR UPDATE",
                   (invoice_pk, amount, now + timedelta(minutes=1)))
    found = cursor.fetchone()
    if found:
        return found['txn_ref'], found['pay_url']
    txn_ref = f'SC{now:%y%m%d%H%M%S}{secrets.token_hex(5)}'
    expires = now + timedelta(minutes=EXPIRE_MINUTES)
    url = pay_url(cfg, txn_ref, amount, f'Thanh toan hoa don {invoice_no.replace("-", " ")}', ip, now, expires)
    cursor.execute("INSERT INTO payment_transaction (txn_ref, invoice_id, amount, pay_url, created_by_user_id, "
                   "created_at, expires_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                   (txn_ref, invoice_pk, amount, url, user_id, now, expires))
    return txn_ref, url


# ── Kết quả từ cổng ────────────────────────────────────────────────────────
def lock(cursor, txn_ref):
    """Khóa hóa đơn rồi khóa giao dịch (cùng thứ tự với lúc tạo và lúc thu tay). None nếu không có."""
    cursor.execute("SELECT t.invoice_id FROM payment_transaction t WHERE t.txn_ref=%s", (txn_ref,))
    ref = cursor.fetchone()
    if not ref:
        return None
    cursor.execute("SELECT invoice_no FROM sales_invoice WHERE id=%s FOR UPDATE", (ref['invoice_id'],))
    invoice_no = cursor.fetchone()['invoice_no']
    cursor.execute("SELECT * FROM payment_transaction WHERE txn_ref=%s FOR UPDATE", (txn_ref,))
    return dict(cursor.fetchone(), invoice_no=invoice_no)


def apply(cursor, txn, source, response_code, txn_status, gateway_no=None, bank_code=None):
    """txn đã khóa, chưa Success. Trả trạng thái mới."""
    note, payment_id = None, None
    if response_code == '00' and txn_status == '00':
        try:
            payment_id, _ = finance.record_payment(cursor, txn['invoice_no'], txn['amount'], 'VNPAY',
                                                   f"vnpay-{txn['txn_ref']}", gateway_no, None)
            status = 'Success'
        except finance.FinanceError as e:      # tiền đã trừ ở cổng nhưng không ghi được vào hóa đơn
            status, note = 'Review', f'Đã trả ở VNPay nhưng chưa ghi thu: {e.message}'[:255]
    elif response_code == '07' or txn_status in ('04', '07'):
        status, note = 'Review', 'VNPay báo giao dịch nghi vấn hoặc đảo, cần kiểm tra trên cổng'
    else:
        status = 'Failed'
    cursor.execute("UPDATE payment_transaction SET status=%s, response_code=%s, gateway_txn_no=%s, bank_code=%s, "
                   "note=%s, payment_id=%s, closed_at=%s WHERE id=%s",
                   (status, response_code, gateway_no, bank_code, note, payment_id, utc_now(), txn['id']))
    log(cursor, txn['id'], source, response_code, txn_status, status)
    return status


def log(cursor, transaction_id, source, response_code, txn_status, outcome):
    cursor.execute("INSERT INTO payment_event (transaction_id, source, response_code, txn_status, outcome, "
                   "created_at) VALUES (%s, %s, %s, %s, %s, %s)",
                   (transaction_id, source, response_code, txn_status, outcome, utc_now()))


def amount_matches(txn, raw):
    return str(raw) == str(int(txn['amount'] * 100))


def handle_ipn(cursor, cfg, params):
    """Trả (RspCode, Message) theo bảng mã của VNPay."""
    if not cfg:
        return '99', 'Not configured'
    if not signature_ok(cfg, params):
        return '97', 'Invalid signature'
    txn = lock(cursor, str(params.get('vnp_TxnRef') or '')[:40])
    if not txn or params.get('vnp_TmnCode') != cfg['tmn']:
        return '01', 'Order not found'
    if not amount_matches(txn, params.get('vnp_Amount')):
        log(cursor, txn['id'], 'IPN', None, None, 'Sai số tiền')
        return '04', 'Invalid amount'
    if txn['status'] != 'Pending':
        return '02', 'Order already confirmed'
    apply(cursor, txn, 'IPN', str(params.get('vnp_ResponseCode') or '')[:4],
          str(params.get('vnp_TransactionStatus') or '')[:4], str(params.get('vnp_TransactionNo') or '')[:30] or None,
          str(params.get('vnp_BankCode') or '')[:20] or None)
    return '00', 'Confirm Success'


# ── Đối soát ───────────────────────────────────────────────────────────────
def post_json(url, body):
    request = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=15) as reply:      # URL cố định ở trên
        return json.loads(reply.read().decode('utf-8'))


def pipe(secret, values, fields):
    return digest(secret, '|'.join(str(values.get(f, '')) for f in fields))


def query(cfg, txn_ref, created_at, ip):
    """Gọi querydr (NGOÀI giao dịch DB). Trả dict đã kiểm chữ ký; None nếu cổng không trả lời hợp lệ."""
    body = {'vnp_RequestId': secrets.token_hex(12), 'vnp_Version': '2.1.0', 'vnp_Command': 'querydr',
            'vnp_TmnCode': cfg['tmn'], 'vnp_TxnRef': txn_ref, 'vnp_TransactionDate': vn_stamp(created_at),
            'vnp_CreateDate': vn_stamp(utc_now()), 'vnp_IpAddr': ip or '127.0.0.1',
            'vnp_OrderInfo': f'Doi soat {txn_ref}'}
    body['vnp_SecureHash'] = pipe(cfg['secret'], body, QUERY_FIELDS)
    try:
        reply = post_json(QUERY_URL, body)
    except (OSError, ValueError):
        return None
    received = str(reply.get('vnp_SecureHash') or '').lower()
    if not hmac.compare_digest(pipe(cfg['secret'], reply, REPLY_FIELDS).encode(), received.encode()):
        return None
    return reply


def apply_query(cursor, txn, reply):
    """Trả trạng thái sau đối soát. Chỉ đổi khi VNPay trả lời rõ về đúng giao dịch và số tiền."""
    result = str(reply.get('vnp_TransactionStatus') or '')[:4]
    code = str(reply.get('vnp_ResponseCode') or '')[:4]
    matches = reply.get('vnp_TxnRef') == txn['txn_ref'] and amount_matches(txn, reply.get('vnp_Amount'))
    if txn['status'] != 'Success' and code == '00' and matches and result in ('00', '02', '04', '07'):
        return apply(cursor, txn, 'QUERY', '00' if result == '00' else result, result,
                     str(reply.get('vnp_TransactionNo') or '')[:30] or None,
                     str(reply.get('vnp_BankCode') or '')[:20] or None)
    log(cursor, txn['id'], 'QUERY', code or None, result or None, 'Không đổi')
    return txn['status']


# ── Đọc ────────────────────────────────────────────────────────────────────
SELECT = ("SELECT t.txn_ref AS TxnRef, t.amount AS Amount, t.status AS Status, t.created_at AS CreatedAt, "
          "t.expires_at AS ExpiresAt, t.gateway_txn_no AS GatewayNo, t.note AS Note, s.invoice_no AS InvoiceNo, "
          "o.code AS OrderID, c.code AS CustomerID, c.name AS CustomerName FROM payment_transaction t "
          "JOIN sales_invoice s ON s.id=t.invoice_id JOIN sales_order o ON o.id=s.order_id "
          "JOIN customer c ON c.id=o.customer_id")


def present(rows):
    """Giao dịch chờ đã quá hạn hiển thị 'Expired' (IPN đến muộn vẫn được ghi)."""
    now = utc_now()
    for r in rows:
        if r['Status'] == 'Pending' and r['ExpiresAt'] < now:
            r['Status'] = 'Expired'
        r['CreatedAt'] = r['CreatedAt'].strftime('%Y-%m-%dT%H:%M:%SZ')
        r['ExpiresAt'] = r['ExpiresAt'].strftime('%Y-%m-%dT%H:%M:%SZ')
    return rows


def invoice_of(cursor, order_code, customer_code=None, lock_row=False):
    """Hóa đơn của đơn hàng (lọc theo khách nếu có) kèm số còn nợ. None nếu không thấy."""
    query_text = ("SELECT s.id, s.invoice_no, s.status, s.grand_total, s.order_id FROM sales_invoice s "
                  "JOIN sales_order o ON o.id=s.order_id JOIN customer c ON c.id=o.customer_id WHERE o.code=%s")
    params = [order_code]
    if customer_code is not None:
        query_text += " AND c.code=%s"
        params.append(customer_code)
    cursor.execute(query_text, tuple(params))
    row = cursor.fetchone()
    if not row:
        return None
    if lock_row:
        cursor.execute("SELECT status FROM sales_invoice WHERE id=%s FOR UPDATE", (row['id'],))
        row['status'] = cursor.fetchone()['status']
    cursor.execute("SELECT COALESCE(SUM(reduced_subtotal + reduced_vat), 0) AS reduced FROM sales_order_closure "
                   "WHERE order_id=%s", (row['order_id'],))
    reduced = cursor.fetchone()['reduced']
    cursor.execute("SELECT COALESCE(SUM(amount), 0) AS paid FROM payment WHERE invoice_id=%s AND status='Completed'",
                   (row['id'],))
    due = row['grand_total'] - reduced - cursor.fetchone()['paid']
    row['outstanding'] = due if row['status'] == 'Issued' and due > 0 else Decimal(0)
    return row
