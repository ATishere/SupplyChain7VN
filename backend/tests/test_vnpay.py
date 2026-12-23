"""Ký và kiểm chữ ký VNPay (không cần DB, không gọi mạng)."""
import hashlib
import hmac
from datetime import datetime
from decimal import Decimal
from urllib.parse import parse_qsl, urlsplit

import vnpay

CFG = {'tmn': 'TESTTMN1', 'secret': 'test-secret', 'return_url': 'http://localhost:3000/'}


def test_off_until_all_three_settings_exist(monkeypatch):
    for name in ('VNPAY_TMN_CODE', 'VNPAY_HASH_SECRET', 'VNPAY_RETURN_URL'):
        monkeypatch.delenv(name, raising=False)
    assert vnpay.config() is None
    monkeypatch.setenv('VNPAY_TMN_CODE', 'A')
    monkeypatch.setenv('VNPAY_HASH_SECRET', 'B')
    assert vnpay.config() is None
    monkeypatch.setenv('VNPAY_RETURN_URL', 'http://x/')
    assert vnpay.config()['tmn'] == 'A'


def test_pay_url_is_sandbox_signed_sorted_in_vietnam_time():
    url = vnpay.pay_url(CFG, 'SC1', Decimal('10800.50'), 'Thanh toan hoa don INV 1', '10.0.0.1',
                        datetime(2026, 12, 24, 20, 0, 0), datetime(2026, 12, 24, 20, 15, 0))
    assert url.startswith('https://sandbox.vnpayment.vn/')
    query = urlsplit(url).query
    signed, signature = query.rsplit('&vnp_SecureHash=', 1)
    assert signature == hmac.new(b'test-secret', signed.encode(), hashlib.sha512).hexdigest()
    names = [pair.split('=')[0] for pair in signed.split('&')]
    assert names == sorted(names) and 'Thanh+toan+hoa+don+INV+1' in signed
    params = dict(parse_qsl(query))
    assert params['vnp_Amount'] == '1080050' and params['vnp_CreateDate'] == '20261225030000'
    assert vnpay.signature_ok(CFG, params)


def test_signature_rejects_any_change():
    params = {'vnp_TxnRef': 'SC1', 'vnp_Amount': '100', 'vnp_OrderInfo': "a b&c=d"}
    params['vnp_SecureHash'] = vnpay.digest(CFG['secret'], vnpay.canonical(params))
    assert vnpay.signature_ok(CFG, dict(params, utm_source='x'))          # tham số ngoài vnp_ bị bỏ qua
    assert not vnpay.signature_ok(CFG, dict(params, vnp_Amount='200'))
    assert not vnpay.signature_ok(CFG, dict(params, vnp_SecureHash='é'))
    assert not vnpay.signature_ok(CFG, {'vnp_SecureHash': 'abc'})
    assert not vnpay.signature_ok(dict(CFG, secret='other'), params)


def test_query_reply_must_be_signed(monkeypatch):
    reply = {'vnp_ResponseCode': '00', 'vnp_TxnRef': 'SC1', 'vnp_TransactionStatus': '00', 'vnp_Amount': '100'}
    good = dict(reply, vnp_SecureHash=vnpay.pipe(CFG['secret'], reply, vnpay.REPLY_FIELDS))
    now = datetime(2026, 12, 24)
    for answer, expected in ((good, good), (dict(good, vnp_Amount='999'), None), (reply, None)):
        monkeypatch.setattr(vnpay, 'post_json', lambda url, body, a=answer: a)
        assert vnpay.query(CFG, 'SC1', now, None) == expected

    def down(url, body):
        raise OSError('timeout')
    monkeypatch.setattr(vnpay, 'post_json', down)
    assert vnpay.query(CFG, 'SC1', now, None) is None
