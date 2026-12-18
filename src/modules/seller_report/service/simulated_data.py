"""Dados simulados coerentes para desenvolvimento local quando o SQL Server do ERP está indisponível."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List


def build_simulated_suppliers() -> List[Dict[str, Any]]:
    """Fornecedores simulados (sem o código 131) para dev local."""
    return [
        {"fornecedor_cod": 10, "fornecedor": "HERBARIUM", "venda": 185000.0},
        {"fornecedor_cod": 20, "fornecedor": "VITAFOR", "venda": 240000.0},
        {"fornecedor_cod": 30, "fornecedor": "CATARINENSE", "venda": 142000.0},
        {"fornecedor_cod": 40, "fornecedor": "UNILIFE", "venda": 98000.0},
        {"fornecedor_cod": 50, "fornecedor": "MAXINUTRI", "venda": 76000.0},
    ]


def build_simulated_erp_data(ano: int, mes: int, data_ref: date) -> Dict[str, Any]:
    """Gera conjuntos R1..R9 coerentes para o mês de referência (inclui código 14 e IVETE)."""
    ym_atual = ano * 100 + mes
    ym_anterior = (ano - 1) * 100 + mes

    r9 = [
        {"cod": 101, "nome": "CARLOS SILVA", "meta_novos": 3, "status": "A"},
        {"cod": 102, "nome": "MARIA SOUZA", "meta_novos": 3, "status": "A"},
        {"cod": 103, "nome": "IVETE SANTOS", "meta_novos": 0, "status": "A"},
        {"cod": 14, "nome": "VENDA DIRETA", "meta_novos": 0, "status": "A"},
    ]

    r1: List[Dict[str, Any]] = []
    r8: List[Dict[str, Any]] = []
    for m in range(1, mes + 1):
        ym_cur = ano * 100 + m
        ym_prev = (ano - 1) * 100 + m
        r1.extend([
            {"cod": 101, "ym": ym_cur, "liquida": 42000.0 + m * 1000.0},
            {"cod": 101, "ym": ym_prev, "liquida": 38000.0 + m * 800.0},
            {"cod": 102, "ym": ym_cur, "liquida": 35000.0 + m * 900.0},
            {"cod": 102, "ym": ym_prev, "liquida": 31000.0 + m * 700.0},
            {"cod": 103, "ym": ym_cur, "liquida": 12000.0},
            {"cod": 14, "ym": ym_cur, "liquida": 15000.0},
            {"cod": 14, "ym": ym_prev, "liquida": 11000.0},
        ])
        r8.extend([
            {"cod": 101, "ym": ym_cur, "meta": 50000.0},
            {"cod": 102, "ym": ym_cur, "meta": 40000.0},
        ])

    # Clientes (R2, R3, R4, R5)
    mes_ini_dt = date(ano, mes, 1)
    r2 = [
        {"cod": 101, "ym": ym_atual, "cliente": 1001, "liquida": 18000.0},
        {"cod": 101, "ym": ym_atual, "cliente": 1002, "liquida": 15000.0},
        {"cod": 101, "ym": ym_atual, "cliente": 1003, "liquida": 11000.0},  # novo
        {"cod": 102, "ym": ym_atual, "cliente": 2001, "liquida": 22000.0},
        {"cod": 102, "ym": ym_atual, "cliente": 2002, "liquida": 14800.0},  # reativado
        {"cod": 103, "ym": ym_atual, "cliente": 3001, "liquida": 12000.0},
    ]
    r3 = [
        {"cod": 101, "cliente": 1001, "dia": data_ref - timedelta(days=5)},
        {"cod": 101, "cliente": 1002, "dia": data_ref - timedelta(days=10)},
        {"cod": 101, "cliente": 1003, "dia": data_ref - timedelta(days=2)},
        {"cod": 101, "cliente": 1004, "dia": data_ref - timedelta(days=45)},
        {"cod": 102, "cliente": 2001, "dia": data_ref - timedelta(days=4)},
        {"cod": 102, "cliente": 2002, "dia": mes_ini_dt - timedelta(days=150)},
        {"cod": 102, "cliente": 2002, "dia": data_ref - timedelta(days=3)},
        {"cod": 103, "cliente": 3001, "dia": data_ref - timedelta(days=6)},
    ]
    r4 = [
        {"cliente": 1001, "cod": 101, "primeira": date(ano - 1, 2, 10)},
        {"cliente": 1002, "cod": 101, "primeira": date(ano - 1, 5, 12)},
        {"cliente": 1003, "cod": 101, "primeira": mes_ini_dt},
        {"cliente": 1004, "cod": 101, "primeira": date(ano - 1, 3, 1)},
        {"cliente": 2001, "cod": 102, "primeira": date(ano - 1, 1, 20)},
        {"cliente": 2002, "cod": 102, "primeira": date(ano - 2, 6, 15)},
        {"cliente": 3001, "cod": 103, "primeira": date(ano - 1, 8, 1)},
    ]
    r5 = [
        {"cliente": 1001, "ramo": 1},   # FARMÁCIA
        {"cliente": 1002, "ramo": 3},   # CASA PROD NATURAIS
        {"cliente": 1003, "ramo": 5},   # MERCADO
        {"cliente": 1004, "ramo": 4},   # ACADEMIA/SUPLEMENTOS
        {"cliente": 2001, "ramo": 2},   # FARMÁCIA
        {"cliente": 2002, "ramo": None},  # OUTROS
        {"cliente": 3001, "ramo": 1},
    ]
    r6 = [
        {"cod": 101, "fornecedor_cod": 20, "fornecedor": "VITAFOR", "venda": 25000.0, "unidades": 120.0, "positivacao": 3},
        {"cod": 101, "fornecedor_cod": 10, "fornecedor": "HERBARIUM", "venda": 14000.0, "unidades": 80.0, "positivacao": 2},
        {"cod": 101, "fornecedor_cod": 30, "fornecedor": "CATARINENSE", "venda": 5000.0, "unidades": 30.0, "positivacao": 1},
        {"cod": 102, "fornecedor_cod": 20, "fornecedor": "VITAFOR", "venda": 21000.0, "unidades": 95.0, "positivacao": 2},
        {"cod": 102, "fornecedor_cod": 10, "fornecedor": "HERBARIUM", "venda": 15800.0, "unidades": 70.0, "positivacao": 2},
    ]
    r7 = build_simulated_suppliers()
    return {
        "r1": r1,
        "r2": r2,
        "r3": r3,
        "r4": r4,
        "r5": r5,
        "r6": r6,
        "r7": r7,
        "r8": r8,
        "r9": r9,
        "movimentos_sem_pedido": 0,
        "ym_anterior": ym_anterior,
    }
