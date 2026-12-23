"""Phase 4.2: phần tính thuần của đề xuất nhập hàng (không cần DB)."""
from datetime import date, timedelta

import replenishment as r

TODAY = date(2026, 6, 30)


def history(*ago_qty):
    return {TODAY - timedelta(days=a): q for a, q in ago_qty}


def test_demand_needs_enough_history():
    ok = r.demand_stats(history((7, 14), (14, 14), (21, 14), (28, 14)), TODAY - timedelta(days=28), TODAY)
    assert (ok['Days'], ok['Total'], ok['Daily'], round(ok['StdDev'], 3), ok['Enough']) == (28, 56, 2, 4.989, True)
    short = r.demand_stats(history((1, 9), (2, 9), (3, 9), (4, 9)), TODAY - timedelta(days=4), TODAY)
    assert short['Enough'] is False
    sparse = r.demand_stats(history((60, 9)), TODAY - timedelta(days=60), TODAY)
    assert sparse['Enough'] is False
    assert r.demand_stats({}, None, TODAY)['Daily'] == 0


def test_long_history_is_capped_at_the_window():
    stats = r.demand_stats(history((10, 90)), TODAY - timedelta(days=400), TODAY)
    assert (stats['Days'], stats['Daily']) == (90, 1)


def test_safety_stock_and_reorder_point():
    assert r.levels(2, 4.989, 10, 0, 95, 30) == {'SafetyStock': 26, 'ReorderPoint': 46, 'Target': 106}
    assert r.levels(2, 0, 10, 0, 95, 30) == {'SafetyStock': 0, 'ReorderPoint': 20, 'Target': 80}
    assert r.levels(2, 0, 10, 3, 95, 30)['SafetyStock'] == 10                    # lead time dao động


def test_quantity_respects_minimum_and_pack():
    assert [r.order_quantity(q, 1, 1) for q in (0, -5, 7)] == [0, 0, 7]
    assert r.order_quantity(86, 100, 12) == 108
    assert r.order_quantity(5, 0, 12) == 12


def test_stockout_date_uses_incoming_by_date():
    assert r.stockout_date(20, {}, 2, TODAY) == TODAY + timedelta(days=11)
    assert r.stockout_date(20, {TODAY + timedelta(days=5): 10}, 2, TODAY) == TODAY + timedelta(days=16)
    assert r.stockout_date(20, {TODAY + timedelta(days=30): 100}, 2, TODAY) == TODAY + timedelta(days=11)
    assert r.stockout_date(-1, {}, 0, TODAY) == TODAY
    assert r.stockout_date(5, {}, 0, TODAY) is None
