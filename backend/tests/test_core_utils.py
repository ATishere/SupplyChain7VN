from decimal import Decimal

import pytest

from core_utils import (
    to_money, parse_vat_rate, calc_line_bill, calc_vat, calc_refund, validate_new_password,
)


def test_to_money_rounds_half_up_and_rejects_garbage():
    assert to_money("10.005") == Decimal("10.01")
    assert to_money(0.1) + to_money(0.2) == Decimal("0.30")   # float sẽ cho 0.30000000000000004
    for bad in (None, "abc", "", True, float("nan"), "inf"):
        with pytest.raises(ValueError):
            to_money(bad)


def test_vat_rate_bounds():
    assert parse_vat_rate(None) == Decimal(10)
    assert parse_vat_rate("8") == Decimal(8)
    for bad in (-1, 101, "x", float("nan")):
        with pytest.raises(ValueError):
            parse_vat_rate(bad)


def test_line_bill_and_vat_are_exact():
    bill = calc_line_bill("33333.33", 3)
    assert bill == Decimal("99999.99")
    assert calc_vat(bill, 10) == Decimal("10000.00")     # 9999.999 -> 10000.00


def test_refund_includes_vat_proportionally():
    # Đơn 4 sp: Bill 400.000 + VAT 40.000 = 440.000 -> trả 1 sp hoàn 110.000 (không phải 100.000)
    assert calc_refund(Decimal("400000"), Decimal("40000"), 4, 1) == Decimal("110000.00")
    assert calc_refund(Decimal("400000"), Decimal("40000"), 4, 4) == Decimal("440000.00")
    assert calc_refund(100, None, 3, 1) == Decimal("33.33")
    assert calc_refund(100, 0, 0, 1) == Decimal("0.00")


def test_password_policy():
    assert validate_new_password("short") is not None
    assert validate_new_password("password123") is not None            # phổ biến (dù >= 10? 11 ký tự)
    assert validate_new_password("Admin", username="admin") is not None
    assert validate_new_password("abcdefghij", username="abcdefghij") is not None
    assert validate_new_password("same-password-1", old_password="same-password-1") is not None
    assert validate_new_password("x" * 129) is not None
    # không ép ký tự đặc biệt (NIST): cụm từ dài toàn chữ thường vẫn hợp lệ
    assert validate_new_password("con meo ngoi tren mai nha") is None
