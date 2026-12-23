"""Phase 4.3: phần tính thuần của đánh giá nhà cung cấp (không cần DB)."""
from datetime import date, timedelta

import supplier_stats as s

TODAY = date(2026, 6, 30)
DUE = date(2026, 6, 10)


def line(**kw):
    row = {'quantity': 10, 'due': DUE, 'status': 'Ordered', 'sent_at': DUE, 'updated_on': DUE, 'closed': 0,
           'rejected': False}
    return s.judge_line({**row, **kw}, kw.get('receipts', []), TODAY)


def test_full_delivery_on_and_after_due():
    assert line(receipts=[(DUE, 10)]) == {'on_time': True, 'delay': 0, 'fill': 1.0, 'overdue_open': False}
    late = line(receipts=[(DUE, 4), (DUE + timedelta(days=5), 6)])
    assert (late['on_time'], late['delay'], late['fill']) == (False, 5, 1.0)


def test_partial_past_due_is_late_and_open():
    assert line(receipts=[(DUE, 5)]) == {'on_time': False, 'delay': None, 'fill': 0.5, 'overdue_open': True}
    closed = line(receipts=[(DUE, 5)], closed=1)
    assert (closed['on_time'], closed['overdue_open']) == (False, False)


def test_not_yet_due_is_not_judged():
    assert line(due=TODAY) == {'on_time': None, 'delay': None, 'fill': None, 'overdue_open': False}


def test_orders_the_supplier_never_had_or_refused_are_skipped():
    assert line(sent_at=None) is None
    assert line(sent_at=None, status='Cancelled', updated_on=TODAY) is None
    assert line(status='Draft') is None
    assert line(due=None) is None
    assert line(rejected=True, status='Cancelled', updated_on=TODAY) is None
    assert line(status='Cancelled', updated_on=DUE) is None
    assert line(status='Cancelled', updated_on=TODAY)['on_time'] is False


def test_risk_needs_a_sample_but_overdue_is_always_shown():
    base = {'DuePOs': 4, 'OnTimeRate': 0, 'FillRate': 50, 'OverdueOpenPOs': 0, 'RejectedPOs': 0, 'Recent': (0, 0),
            'Previous': (0, 0)}
    assert s.risk(base) == (None, [])
    level, flags = s.risk({**base, 'OverdueOpenPOs': 1})
    assert level is None and [f['Code'] for f in flags] == ['OVERDUE_OPEN']
    good = {**base, 'DuePOs': 5, 'OnTimeRate': 80, 'FillRate': 95}
    assert s.risk(good) == ('LOW', [])
    assert s.risk({**good, 'OnTimeRate': 79})[0] == 'WATCH'
    assert s.risk({**good, 'OnTimeRate': 79, 'FillRate': 90})[0] == 'HIGH'
    trend = s.risk({**good, 'Recent': (3, 1), 'Previous': (3, 3)})
    assert [f['Code'] for f in trend[1]] == ['DOWNTREND']
