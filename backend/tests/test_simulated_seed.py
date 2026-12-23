import random
from datetime import date

import pytest

import seed_simulated_sales as sim


def test_simulation_refuses_a_remote_database(monkeypatch):
    monkeypatch.setenv("DB_HOST", "gateway01.example.tidbcloud.com")
    with pytest.raises(SystemExit):
        sim.main([])


def test_demand_is_reproducible_and_never_negative():
    def series(kind):
        rng = random.Random(1)
        return [sim.weekly_demand(kind, 10, w, 104, date(2025, 1, 6), rng) for w in range(104)]
    for _, (_, kind, _, _) in sim.PRODUCTS.items():
        assert series(kind) == series(kind) and min(series(kind)) >= 0
    assert set(series("new")[:88]) == {0}
