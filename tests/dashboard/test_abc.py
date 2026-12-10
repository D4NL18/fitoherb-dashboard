"""Testes da Curva ABC (P-186): fronteira 80/95, exclusão de ≤ 0 e ordenação."""
from src.modules.dashboard.domain.abc import AbcInput, classify_abc


def _items(*values):
    return [AbcInput(code=str(i), name=f"Item {i}", revenue=v) for i, v in enumerate(values)]


def test_cruza_80_de_79_para_81_e_a():
    result, _ = classify_abc(_items(79.0, 2.0, 10.0, 9.0))
    # ordenado: 79, 10, 9, 2 -> acumulados 79, 89, 98, 100
    assert [r.cls for r in result] == ["A", "A", "B", "C"]
    assert result[1].cumulative_share == 0.89


def test_item_que_fecha_exatamente_80_e_a_e_o_proximo_e_b():
    result, counts = classify_abc(_items(80.0, 15.0, 5.0))
    assert [r.cls for r in result] == ["A", "B", "C"]
    assert counts == {"A": 1, "B": 1, "C": 1}


def test_fronteira_95_exata():
    result, _ = classify_abc(_items(50.0, 30.0, 15.0, 5.0))
    # acumulados 50, 80, 95, 100 -> A, A, B, C
    assert [r.cls for r in result] == ["A", "A", "B", "C"]


def test_exclui_faturamento_zero_ou_negativo():
    result, counts = classify_abc(_items(100.0, 0.0, -20.0))
    assert len(result) == 1 and result[0].share == 1.0
    assert counts == {"A": 1, "B": 0, "C": 0}


def test_lista_vazia():
    result, counts = classify_abc([])
    assert result == [] and counts == {"A": 0, "B": 0, "C": 0}


def test_ordenacao_decrescente_e_rank():
    result, _ = classify_abc(_items(10.0, 50.0, 40.0))
    assert [r.name for r in result] == ["Item 1", "Item 2", "Item 0"]
    assert [r.rank for r in result] == [1, 2, 3]


def test_item_unico_e_classe_a():
    result, counts = classify_abc(_items(1.0))
    assert result[0].cls == "A" and counts["A"] == 1


def test_shares_somam_um():
    result, _ = classify_abc(_items(10.0, 20.0, 30.0, 40.0))
    assert round(sum(r.share for r in result), 4) == 1.0
    assert result[-1].cumulative_share == 1.0
