"""Testes das montagens puras do serviço: rankings, cidades, séries alinhadas, histórico e cache de overview."""
from datetime import date

from src.modules.dashboard.domain.periods import DateRange, Period, last_year_range, previous_range, resolve_period
from src.modules.dashboard.domain.workdays import load_holidays
from src.modules.dashboard.repository.records import CityRow, DailyCost, DailySales, RankRow
from src.modules.dashboard.service.geocoding import CityGeocoder, default_geocoder
from src.modules.dashboard.service.history import DailyHistory
from src.modules.dashboard.service.lists_builder import build_cities, build_rankings, city_coverage
from src.modules.dashboard.service.overview_builder import PeriodSpans, build_daily_series, build_monthly, goal_curve_for, month_buckets

CAL = load_holidays()


def test_ranking_delta_yoy_none_quando_sem_base_e_total_inclui_demais():
    current = [RankRow("1", "A", 100.0, 5), RankRow("2", "B", 50.0, 3), RankRow("3", "C", 50.0, 2)]
    last_year = [RankRow("1", "A", 80.0, 4), RankRow("2", "B", 0.0, 0)]
    data = build_rankings(current, last_year, limit=1)
    assert data["items"][0]["last_year_delta_pct"] == 0.25
    assert data["others"] == {"revenue": 100.0, "share": 0.5, "count": 2}
    assert data["total"] == 200.0
    both = build_rankings(current, last_year, limit=3)
    assert [i["last_year_delta_pct"] for i in both["items"]] == [0.25, None, None]


def test_ranking_sem_limite_retorna_todos_sem_demais():
    current = [RankRow(str(i), f"F{i}", float(100 - i), 1) for i in range(20)]
    data = build_rankings(current, [], limit=None)
    assert len(data["items"]) == 20
    assert data["others"] == {"revenue": 0.0, "share": 0.0, "count": 0}


def test_ranking_vazio():
    data = build_rankings([], [], limit=15)
    assert data["items"] == [] and data["total"] == 0.0 and data["others"]["count"] == 0


def test_cidades_mesclam_grafias_diferentes_e_somam_pedidos():
    rows = [CityRow("SAO PAULO", "SP", 100.0, 3), CityRow("São Paulo", "SP", 50.0, 2), CityRow("SALVADOR", "BA", 10.0, 1)]
    data = build_cities(rows, default_geocoder(), None)
    assert data["totals"]["cities"] == 2
    top = data["items"][0]
    assert top["city"] == "SAO PAULO" and top["revenue"] == 150.0 and top["orders"] == 5 and top["lat"] is not None


def test_cidades_filtro_uf_nao_altera_totais_gerais():
    rows = [CityRow("SALVADOR", "BA", 10.0, 1), CityRow("SAO PAULO", "SP", 30.0, 1)]
    data = build_cities(rows, default_geocoder(), "ba")
    assert [i["city"] for i in data["items"]] == ["SALVADOR"]
    assert data["totals"]["cities"] == 2 and {u["uf"] for u in data["ufs"]} == {"BA", "SP"}


def test_cidades_limite_de_500_itens():
    geo = CityGeocoder([])
    rows = [CityRow(f"CIDADE {i}", "BA", float(1000 - i), 1) for i in range(600)]
    data = build_cities(rows, geo, None)
    assert len(data["items"]) == 500 and data["totals"]["without_coords"] == 600


def test_cobertura_por_cidades_e_por_faturamento():
    geo = CityGeocoder([{"nome": "Salvador", "uf": "BA", "lat": -12.97, "lng": -38.5}])
    cov = city_coverage([CityRow("SALVADOR", "BA", 90.0, 1), CityRow("DESCONHECIDA", "BA", 10.0, 1)], geo)
    assert cov == {"cities": 2, "located": 1, "cities_pct": 0.5, "revenue_pct": 0.9}


def test_base_ibge_real_cobre_municipios_conhecidos_com_grafia_do_erp():
    geo = default_geocoder()
    for city, uf in [("SALVADOR", "BA"), ("FEIRA DE SANTANA", "BA"), ("VITORIA DA CONQUISTA", "BA"), ("SAO PAULO", "SP"),
                     ("LAURO DE FREITAS", "BA"), ("SANTO ANTONIO DE JESUS", "BA"), ("CAMACARI", "BA")]:
        assert geo.locate(city, uf) is not None, (city, uf)


def _history():
    sales = [DailySales(date(2026, 3, d), 100.0 + d, 2, 6) for d in range(1, 32)]
    sales += [DailySales(date(2026, 2, d), 50.0, 1, 3) for d in range(1, 29)]
    return DailyHistory.build(sales, [DailyCost(date(2026, 3, 31), 40.0)])


def test_historico_soma_intervalos_e_cmv():
    history = _history()
    total = history.totals(DateRange(date(2026, 3, 30), date(2026, 3, 31)))
    assert total.revenue == 130.0 + 131.0 and total.invoices == 4 and total.cmv == 40.0
    assert total.margin == total.revenue - 40.0 and total.skus_per_order == 3.0
    assert history.month_totals(2026, 2).revenue == 1400.0
    assert history.month_totals(2026, 3, until=date(2026, 3, 2)).revenue == 101.0 + 102.0


def test_historico_dia_sem_venda_tem_zeros():
    assert _history().day_totals(date(2026, 4, 1)).revenue == 0.0


def test_serie_diaria_alinha_periodo_anterior_mais_curto_com_none():
    ref = date(2026, 3, 31)
    spans = PeriodSpans(resolve_period(Period.MES, ref), previous_range(Period.MES, ref), last_year_range(Period.MES, ref))
    points = build_daily_series(_history(), spans, goal_curve_for(3100.0, ref, CAL))
    assert len(points) == 31
    assert points[27]["previous"] == 50.0 and points[28]["previous"] is None  # fevereiro tem 28 dias
    assert points[0]["goal_cumulative"] is not None and points[0]["last_year"] == 0.0


def test_serie_diaria_semana_sem_meta():
    ref = date(2026, 3, 4)  # quarta
    spans = PeriodSpans(resolve_period(Period.SEMANA, ref), previous_range(Period.SEMANA, ref), last_year_range(Period.SEMANA, ref))
    points = build_daily_series(_history(), spans, goal_curve_for(None, ref, CAL))
    assert [p["label"] for p in points] == ["2026-03-02", "2026-03-03", "2026-03-04"]
    assert all(p["goal_cumulative"] is None for p in points)
    assert points[0]["previous"] == 50.0  # 23/02


def test_mensal_corta_ano_anterior_no_mesmo_dia_do_mes_corrente():
    history = DailyHistory.build(
        [DailySales(date(2025, 3, d), 10.0, 1, 1) for d in range(1, 32)] + [DailySales(date(2026, 3, d), 20.0, 1, 1) for d in range(1, 11)], [],
    )
    monthly = build_monthly(history, date(2026, 3, 10), {"2026-03": 999.0})
    march = monthly[2]
    assert march["revenue"] == 200.0 and march["last_year"] == 100.0 and march["goal"] == 999.0
    assert monthly[3]["revenue"] is None and monthly[0]["last_year"] == 0.0


def test_month_buckets_cobre_virada_de_ano():
    assert month_buckets(DateRange(date(2025, 11, 15), date(2026, 2, 3))) == [
        date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1)]


def test_overview_segunda_chamada_usa_cache_sem_novas_consultas(repo, make_client):
    client, _ = make_client(repo)
    client.get("/api/v1/dashboard/overview?period=MES&date=2026-12-09")
    first = dict(repo.calls)
    client.get("/api/v1/dashboard/overview?period=MES&date=2026-12-09")
    assert repo.calls == first
    # outro período reaproveita o histórico diário já carregado (sem nova consulta de vendas)
    client.get("/api/v1/dashboard/overview?period=ANO&date=2026-12-09")
    assert repo.calls["daily_sales"] == first["daily_sales"]


def test_overview_numero_constante_de_consultas_por_chamada(repo, make_client):
    client, _ = make_client(repo)
    client.get("/api/v1/dashboard/overview?period=MES&date=2026-12-09")
    assert sum(repo.calls.values()) <= 10  # 2 históricos + hoje (2) + 3 clientes + ERP; sem N+1


def test_goals_apos_gravar_invalida_cache_do_overview(repo, make_client):
    client, _ = make_client(repo)
    before = client.get("/api/v1/dashboard/overview?period=MES&date=2026-12-09").json()["data"]["goal"]["source"]
    client.put("/api/v1/dashboard/goals/2026-12", json={"value": 1_000_000})
    after = client.get("/api/v1/dashboard/overview?period=MES&date=2026-12-09").json()["data"]["goal"]["source"]
    assert (before, after) == ("ERP_SELLERS", "DASHBOARD")


def test_month_weeks_segunda_a_domingo_cortadas_no_intervalo():
    from datetime import date as _d
    from src.modules.dashboard.domain.periods import DateRange as _R
    from src.modules.dashboard.service.series_builder import _same_days, month_weeks

    weeks = month_weeks(_R(_d(2026, 12, 1), _d(2026, 12, 31)))
    assert [(w.start.day, w.end.day) for w in weeks] == [(1, 6), (7, 13), (14, 20), (21, 27), (28, 31)]
    previous = _R(_d(2026, 11, 1), _d(2026, 11, 30))
    assert _same_days(previous, weeks[-1]) == _R(_d(2026, 11, 28), _d(2026, 11, 30))
    february = _R(_d(2027, 2, 1), _d(2027, 2, 28))
    assert _same_days(february, _R(_d(2027, 3, 29), _d(2027, 3, 31))) is None
    assert _same_days(_R(_d(2026, 11, 1), _d(2026, 11, 9)), weeks[1]) == _R(_d(2026, 11, 7), _d(2026, 11, 9))
    assert _same_days(None, weeks[0]) is None


def test_ranking_de_vendedores_traz_meta_e_percentual_atingido():
    current = [RankRow("A1", "ANA", 150.0, 5), RankRow("B2", "BIA", 40.0, 3), RankRow("C3", "CLO", 10.0, 1)]
    goals = {"A1": 200.0, "B2": 40.0}
    data = build_rankings(current, [], limit=3, goal_of=goals.get)
    por_nome = {i["name"]: i for i in data["items"]}
    assert por_nome["ANA"]["goal"] == 200.0 and por_nome["ANA"]["goal_pct"] == 0.75
    assert por_nome["BIA"]["goal_pct"] == 1.0
    assert por_nome["CLO"]["goal"] is None and por_nome["CLO"]["goal_pct"] is None


def test_ranking_sem_goal_of_mantem_campos_de_meta_nulos():
    data = build_rankings([RankRow("1", "A", 10.0, 1)], [], limit=1)
    assert data["items"][0]["goal"] is None and data["items"][0]["goal_pct"] is None


def test_margem_com_bonificacoes_de_fornecedor():
    from src.modules.dashboard.service.overview_builder import CustomerCounts, build_kpis

    day = date(2026, 12, 10)
    history = DailyHistory.build(
        [DailySales(day, revenue=1000.0, invoices=5, sku_lines=10)],
        [DailyCost(day, cmv=600.0, supplier_bonuses=50.0)],
    )
    span = DateRange(day, day)
    kpis = build_kpis(history, PeriodSpans(span, None, DateRange(date(2025, 12, 10), date(2025, 12, 10))), CustomerCounts(3, None, 0))
    assert kpis["gross_margin"]["value"] == 400.0
    assert kpis["gross_margin_pct"]["value"] == 0.4
    assert kpis["supplier_bonuses"] == 50.0
    assert kpis["gross_margin_with_bonuses"] == 450.0
    assert kpis["gross_margin_with_bonuses_pct"] == 0.45
