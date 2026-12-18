"""Agrupamento de ramos de atividade do cliente para o Dashboard Mensal de Vendedores (P-425, P-426)."""
from __future__ import annotations

from types import MappingProxyType
from typing import Mapping, Optional

GRUPO_OUTROS = "OUTROS"
FARMACIA = "FARMÁCIA"
CASA_PROD_NATURAIS = "CASA PROD NATURAIS"
MERCADO = "MERCADO"
ACADEMIA = "ACADEMIA/SUPLEMENTOS"

GRUPOS = (FARMACIA, CASA_PROD_NATURAIS, MERCADO, ACADEMIA, GRUPO_OUTROS)

# P-425: id em Ramo_atividade -> grupo exibido. Ids ausentes (6..9, sem ramo) caem em OUTROS.
MAPA_PADRAO: Mapping[int, str] = MappingProxyType({
    1: FARMACIA,
    2: FARMACIA,
    3: CASA_PROD_NATURAIS,
    5: MERCADO,
    11: MERCADO,
    4: ACADEMIA,
    10: ACADEMIA,
})


def grupo_ramo(id_ramo: Optional[int], mapa: Optional[Mapping[int, str]] = None) -> str:
    """Grupo do ramo; `mapa` customizado sobrepõe o padrão (mescla, sem mutar). None/desconhecido -> OUTROS."""
    if not mapa:
        return MAPA_PADRAO.get(id_ramo, GRUPO_OUTROS) if id_ramo is not None else GRUPO_OUTROS
    mapa_efetivo = {**MAPA_PADRAO, **mapa}
    return mapa_efetivo.get(id_ramo, GRUPO_OUTROS) if id_ramo is not None else GRUPO_OUTROS


def agrupar(dados: Mapping[Optional[int], float], mapa: Optional[Mapping[int, str]] = None) -> dict[str, float]:
    """Soma por grupo, devolvendo sempre todos os grupos na ordem de GRUPOS (zerados quando vazios)."""
    totais = dict.fromkeys(GRUPOS, 0.0)
    for id_ramo, valor in dados.items():
        totais[grupo_ramo(id_ramo, mapa)] += float(valor or 0.0)
    return totais
