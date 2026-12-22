"""Hàm thuần (không đụng DB/Flask) dùng chung cho app.py và test.

Quy ước tiền tệ: mọi phép tính tiền dùng Decimal, làm tròn HALF_UP về 2 chữ số
thập phân (khớp DECIMAL(15,2) trong DB). Không dùng float cho tiền.
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

CENT = Decimal('0.01')
MAX_MONEY = Decimal('1000000000000')     # 1e12: dưới trần DECIMAL(18,2), đủ cho demo
MAX_QUANTITY = 1_000_000_000             # dưới trần INT của MySQL


def parse_int(value):
    """Số nguyên từ JSON/query. Không cắt cụt (1.9 là lỗi), không nhận bool. Ném ValueError."""
    if isinstance(value, bool) or value is None:
        raise ValueError('Số nguyên không hợp lệ')
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValueError('Số nguyên không hợp lệ')
    if not dec.is_finite() or abs(dec) > MAX_QUANTITY or dec != int(dec):
        raise ValueError('Số nguyên không hợp lệ')
    return int(dec)


def to_money(value, field_name='Số tiền'):
    """Chuyển giá trị bất kỳ sang Decimal(2). Ném ValueError nếu không hợp lệ."""
    if value is None or isinstance(value, bool):
        raise ValueError(f'{field_name} không hợp lệ')
    try:
        # str() để tránh sai số nhị phân khi nhận float từ JSON
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f'{field_name} không hợp lệ')
    if not dec.is_finite() or abs(dec) > MAX_MONEY:
        raise ValueError(f'{field_name} không hợp lệ')
    return dec.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_vat_rate(value, default=10):
    """VatRate phải nằm trong 0..100. Trả về Decimal."""
    if value is None or value == '':
        value = default
    try:
        rate = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError('VatRate không hợp lệ')
    if not rate.is_finite() or rate < 0 or rate > 100:
        raise ValueError('VatRate phải trong khoảng 0-100')
    return rate


def calc_line_bill(unit_price, quantity):
    """Thành tiền chưa VAT của một dòng = đơn giá × số lượng."""
    return (to_money(unit_price, 'Đơn giá') * int(quantity)).quantize(CENT, rounding=ROUND_HALF_UP)


def calc_vat(bill, vat_rate):
    """VatAmount = Bill × VatRate / 100, làm tròn HALF_UP."""
    return (to_money(bill, 'Bill') * Decimal(str(vat_rate)) / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)


def calc_refund(bill, vat_amount, order_qty, return_qty):
    """Hoàn tiền theo tỷ lệ số lượng trên TỔNG THANH TOÁN (Bill + VAT).

    Khách đã trả Bill + VatAmount nên hoàn phải gồm VAT tương ứng. Việc điều chỉnh
    chứng từ thuế cho phần VAT hoàn là nghiệp vụ riêng, không nằm ở hàm này.
    """
    order_qty = int(order_qty)
    return_qty = int(return_qty)
    if order_qty <= 0 or return_qty <= 0:
        return Decimal('0.00')
    total_paid = to_money(bill, 'Bill') + to_money(vat_amount or 0, 'VatAmount')
    return (total_paid * return_qty / order_qty).quantize(CENT, rounding=ROUND_HALF_UP)


# ── Chính sách mật khẩu (tham chiếu NIST SP 800-63B-4: độ dài + blocklist,
#    không ép ký tự đặc biệt, không bắt đổi định kỳ) ────────────────────────
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_BYTES = 72          # giới hạn của bcrypt (tiếng Việt có dấu tốn 2-3 byte/ký tự)
COMMON_PASSWORDS = frozenset({
    'password', 'password1', 'password123', '123456', '12345678', '123456789',
    '1234567890', 'qwerty', 'qwerty123', 'abc123', 'admin', 'admin123',
    'letmein', 'welcome', 'iloveyou', 'matkhau', 'matkhau123', 'chainsync',
    'supplychain', 'supplychain7vn', 'org123456', 'customer123',
})


def validate_new_password(new_password, username='', old_password=None):
    """Trả về chuỗi lỗi (tiếng Việt) hoặc None nếu mật khẩu đạt chính sách."""
    pw = new_password if isinstance(new_password, str) else ''
    if len(pw) < MIN_PASSWORD_LENGTH:
        return f'Mật khẩu phải có ít nhất {MIN_PASSWORD_LENGTH} ký tự'
    if len(pw.encode('utf-8', errors='replace')) > MAX_PASSWORD_BYTES:
        return f'Mật khẩu tối đa {MAX_PASSWORD_BYTES} byte (khoảng 72 ký tự không dấu, ít hơn nếu có dấu)'
    lowered = pw.lower()
    if lowered in COMMON_PASSWORDS:
        return 'Mật khẩu quá phổ biến, vui lòng chọn mật khẩu khác'
    if username and lowered == str(username).lower():
        return 'Mật khẩu không được trùng tên đăng nhập'
    if old_password is not None and pw == old_password:
        return 'Mật khẩu mới phải khác mật khẩu hiện tại'
    return None
