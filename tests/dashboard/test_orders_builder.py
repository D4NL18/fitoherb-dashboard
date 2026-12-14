"""Pedidos do dia: lista por etapa e métricas por pessoa/papel."""
from datetime import date, datetime

from src.modules.dashboard.repository.records import OpenOrderRow, PersonOrdersRow
from src.modules.dashboard.service.orders_builder import TOP_PEOPLE_PER_ROLE, build_open_orders, build_people_metrics

DAY = date(2026, 12, 14)


def _order(number, status, started=None, **kw):
    base = dict(customer="CLIENTE", seller="ANA", operator="RIVAN", separator="", checker="", packer="", total=100.0)
    base.update(kw)
    return OpenOrderRow(number, status, started_at=started, **base)


def test_open_orders_groups_stages_in_flow_order_and_skips_unknown_status():
    rows = [_order(1, "3"), _order(2, "0"), _order(3, "3", total=50.0), _order(4, "C")]
    data = build_open_orders(rows, DAY)
    assert [(s["stage"], s["count"], s["total"]) for s in data["stages"]] == [("DIGITACAO", 1, 100.0), ("EM_SEPARACAO", 2, 150.0)]
    assert [o["number"] for o in data["orders"]] == [1, 2, 3]


def test_open_orders_blank_people_become_none_and_old_start_is_hidden():
    rows = [_order(1, "3", started=datetime(2026, 12, 14, 9, 5), separator="MARCIO"), _order(2, "0", started=datetime(2025, 5, 8, 16, 5))]
    first, second = build_open_orders(rows, DAY)["orders"]
    assert first["separator"] == "MARCIO" and first["checker"] is None and first["started_at"] == "09:05"
    assert second["started_at"] is None


def test_people_metrics_sorted_by_orders_per_role_and_capped():
    rows = [PersonOrdersRow("SELLER", f"V{i}", i, float(i)) for i in range(1, TOP_PEOPLE_PER_ROLE + 11)] + [PersonOrdersRow("PACKER", "DANIEL", 4, 10.0)]
    data = build_people_metrics(rows)
    seller = next(r for r in data["roles"] if r["role"] == "SELLER")
    assert len(seller["people"]) == TOP_PEOPLE_PER_ROLE and seller["people"][0]["name"] == f"V{TOP_PEOPLE_PER_ROLE + 10}"
    assert [r["role"] for r in data["roles"]] == ["SELLER", "PACKER"]


def test_people_metrics_skips_roles_without_people():
    assert build_people_metrics([]) == {"roles": []}
