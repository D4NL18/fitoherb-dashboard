"""Indicadores puros do Dashboard Mensal de Vendedores (portado de api-folha/dashboard/indicadores.py).

Recebe as linhas das consultas R1..R9 (listas de dict) e devolve números prontos para o contrato da API.
Sem I/O, sem banco. Percentuais são FRAÇÕES (0.75 = 75%). Sem dado devolve None/vazio, nunca zero inventado (P-433).
"""
from __future__ import annotations

import calendar
import re
import unicodedata
from bisect import bisect_left
from collections import Counter
from datetime import date, timedelta
from functools import cached_property
from typing import Any, Iterable, Mapping, Optional, Sequence

from src.modules.seller_report.domain.dias_uteis import dias_decorridos, dias_padrao as dias_uteis_padrao
from src.modules.seller_report.domain.ramos import GRUPOS, grupo_ramo

CODIGO_DIRETO = 14  # P-405: vendas DIRETO não são de vendedor; só entram na soma FITOHERB da equipe
# P-405a: entram nos dados e totais da equipe, mas com has_individual_dashboard = False
NOMES_SEM_DASHBOARD = frozenset({"venda direta", "direto"})
PRIMEIROS_NOMES_SEM_DASHBOARD = frozenset({"ivete"})
NOME_TOTAL_EQUIPE = "FITOHERB"
PROIBIDOS_EM_ARQUIVO = re.compile(r'[\\/:*?"<>|]')

CARTEIRA_DIAS_PADRAO = 120
REATIVADO_DIAS_PADRAO = 120
CORTE_PARETO_PADRAO = 0.85
FORNECEDORES_EXCLUIDOS_PADRAO = (131,)  # 131 = brindes Fitoherb (fora de Pareto e Foco)
FORNECEDOR_EXCLUIDO = 131
META_POSITIVACAO_PADRAO = 0.70
META_POSITIVACAO_ALTA_PADRAO = 0.80
FAIXAS_VELOCIMETRO_PADRAO = (40, 70, 100)
TOLERANCIA_FLUTUANTE = 1e-9
MESES_DO_ANO = 12

Linhas = Sequence[Mapping[str, Any]]


def _normalizar(texto: Optional[str], remover_espacos: bool = False) -> str:
    """Chave de comparação de nomes: sem acento, sem caixa e sem espaços nas pontas (ou em nenhum lugar)."""
    sem_acento = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c)).casefold()
    return "".join(sem_acento.split()) if remover_espacos else sem_acento.strip()


def _ym_do_mes(ano: int, mes: int) -> int:
    return ano * 100 + mes


def _ano_mes(ym: int) -> tuple[int, int]:
    return ym // 100, ym % 100


def _primeiro_e_ultimo_dia(ym: int) -> tuple[date, date]:
    ano, mes = _ano_mes(ym)
    return date(ano, mes, 1), date(ano, mes, calendar.monthrange(ano, mes)[1])


# --------------------------------------------------------------------------- vendedores (P-405)
def _cods_com_meta(r8: Linhas, ym: int) -> set[int]:
    return {int(linha["cod"]) for linha in r8 if linha["ym"] == ym and (linha["meta"] or 0) > 0}


def _cods_com_venda(r1: Linhas, ym: int) -> set[int]:
    return {int(linha["cod"]) for linha in r1 if linha["ym"] == ym and (linha["liquida"] or 0) != 0}


def _chave_de_nome(nome: str) -> str:
    return " ".join(PROIBIDOS_EM_ARQUIVO.sub(" ", _normalizar(nome)).split())


def _desambiguar_nomes(vendedores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Homônimo (no ERP ou por apelido) ou igual ao total da equipe ganha ' (cod)'."""
    repetidos = Counter(_chave_de_nome(vendedor["nome"]) for vendedor in vendedores)
    repetidos[_chave_de_nome(NOME_TOTAL_EQUIPE)] += 1
    return [
        {"cod": v["cod"], "nome": f"{v['nome']} ({v['cod']})"}
        if repetidos[_chave_de_nome(v["nome"])] > 1
        else v
        for v in vendedores
    ]


def vendedores_do_mes(
    r1: Linhas,
    r8: Linhas,
    r9: Linhas,
    ym: int,
    apelidos: Optional[Mapping[str, str]] = None,
) -> list[dict[str, Any]]:
    """Vendedores que aparecem no mês (meta > 0 ou venda líquida != 0), sem o DIRETO (14), ordenados por código."""
    cods = (_cods_com_meta(r8, ym) | _cods_com_venda(r1, ym)) - {CODIGO_DIRETO}
    nomes_erp = {int(linha["cod"]): (linha["nome"] or "").strip() for linha in r9}
    apelidos_normalizados = {_normalizar(nome): apelido for nome, apelido in (apelidos or {}).items()}
    resultado: list[dict[str, Any]] = []
    for cod in sorted(cods):
        nome_erp = nomes_erp.get(cod) or str(cod)
        resultado.append({"cod": cod, "nome": apelidos_normalizados.get(_normalizar(nome_erp), nome_erp)})
    return _desambiguar_nomes(resultado)


def _e_nome_sem_dashboard(nome: Optional[str]) -> bool:
    palavras = _normalizar(nome).split()
    if not palavras:
        return False
    return " ".join(palavras) in NOMES_SEM_DASHBOARD or palavras[0] in PRIMEIROS_NOMES_SEM_DASHBOARD


def _cods_por_nome(r9: Linhas, apelidos: Optional[Mapping[str, str]], criterio) -> set[int]:
    apelidos_normalizados = {_normalizar(nome): apelido for nome, apelido in (apelidos or {}).items()}
    return {
        int(linha["cod"])
        for linha in r9
        if criterio(linha["nome"]) or criterio(apelidos_normalizados.get(_normalizar(linha["nome"])))
    }


def cods_sem_dashboard(r9: Linhas, apelidos: Optional[Mapping[str, str]] = None) -> set[int]:
    """P-405a: códigos sem dashboard individual (ex: IVETE, VENDA DIRETA, DIRETO=14)."""
    return _cods_por_nome(r9, apelidos, _e_nome_sem_dashboard) | {CODIGO_DIRETO}


def cods_venda_direta(
    r9: Linhas,
    cods_da_equipe: set[int],
    apelidos: Optional[Mapping[str, str]] = None,
) -> set[int]:
    """P-405: código 14 e demais códigos de venda direta que não estão na equipe."""
    diretos = _cods_por_nome(r9, apelidos, lambda nome: _normalizar(nome) in NOMES_SEM_DASHBOARD)
    return (diretos - cods_da_equipe) | {CODIGO_DIRETO}


def apelidos_dos_vendedores(apelidos: Mapping[str, str], r9: Linhas, cods: Iterable[int]) -> dict[str, str]:
    """Filtra apelidos apenas para os códigos presentes na equipe."""
    escolhidos = set(cods)
    nomes = {_normalizar(linha["nome"]) for linha in r9 if int(linha["cod"]) in escolhidos}
    return {nome_erp: apelido for nome_erp, apelido in apelidos.items() if _normalizar(nome_erp) in nomes}


# --------------------------------------------------------------------------- positivação / ticket
def positivados(r2: Linhas, cod: int, ym: int) -> set[int]:
    """Clientes do vendedor com soma de venda líquida > 0 no mês."""
    return Apuracao(r2=r2).positivados(cod, ym)


def ticket_medio(fat: Optional[float], n: Optional[int]) -> Optional[float]:
    """Faturamento por cliente positivado; None sem base."""
    if fat is None or not n:
        return None
    return fat / n


def pct_positivacao(pos: Optional[int], carteira: Optional[int]) -> Optional[float]:
    """Positivados / carteira ativa; pode passar de 1.0; None se a carteira é vazia."""
    if pos is None or not carteira:
        return None
    return pos / carteira


def meta_positivacao_alta(meta_positivacao: float = META_POSITIVACAO_PADRAO) -> float:
    """P80: max(0.80, meta_positivacao)."""
    return max(META_POSITIVACAO_ALTA_PADRAO, float(meta_positivacao))


# --------------------------------------------------------------------------- carteira (P-416)
def carteira_ativa(r3: Linhas, cod: int, ancora: date, carteira_dias: int = CARTEIRA_DIAS_PADRAO) -> set[int]:
    """Clientes que o vendedor atendeu na janela (ancora - W, ancora]."""
    return Apuracao(r3=r3).carteira(cod, ancora, carteira_dias)


# --------------------------------------------------------------------------- novos (P-418)
def _primeira_compra_global(r4: Linhas) -> dict[int, date]:
    """Menor `primeira` do cliente entre todos os vendedores: 'novo' vale para a empresa."""
    primeiras: dict[int, date] = {}
    for linha in r4:
        cli = int(linha["cliente"])
        atual = primeiras.get(cli)
        if atual is None or linha["primeira"] < atual:
            primeiras[cli] = linha["primeira"]
    return primeiras


def clientes_novos(r2: Linhas, r4: Linhas, cod: int, ym: int) -> set[int]:
    """Positivados do vendedor cuja primeira compra global cai no mês."""
    return set(Apuracao(r2=r2, r4=r4).novos(cod, ym))


def meta_novos_acumulada(mes: int, meta: Optional[Mapping[str, int]]) -> Optional[int]:
    """P-451: quantidade por mês x meses de `mes_inicial` até `mes`. None sem meta ou antes do mês inicial."""
    if not meta or mes < meta["mes_inicial"]:
        return None
    return int(meta["quantidade"]) * (mes - int(meta["mes_inicial"]) + 1)


def novos_faltantes(meta_acumulada: Optional[int], novos_no_periodo: int) -> Optional[int]:
    """Quanto falta para a meta acumulada; nunca fica negativo."""
    if meta_acumulada is None:
        return None
    return max(0, meta_acumulada - novos_no_periodo)


# --------------------------------------------------------------------------- reativados (P-419)
def clientes_reativados(
    r2: Linhas,
    r3: Linhas,
    r4: Linhas,
    cod: int,
    ym: int,
    reativado_dias: int = REATIVADO_DIAS_PADRAO,
) -> set[int]:
    """Positivados no mês que já eram clientes antes dele e estavam parados há mais de `reativado_dias`."""
    return set(Apuracao(r2=r2, r3=r3, r4=r4).reativados(cod, ym, reativado_dias))


# --------------------------------------------------------------------------- índices reutilizáveis (desempenho)
class Apuracao:
    """R2..R5 agrupadas uma vez (sob demanda) e novos/reativados memorizados por (vendedor, mês)."""

    def __init__(
        self,
        r2: Linhas = (),
        r3: Linhas = (),
        r4: Linhas = (),
        r5: Linhas = (),
    ) -> None:
        self._r2, self._r3, self._r4, self._r5 = r2, r3, r4, r5
        self._novos: dict[tuple[int, int], frozenset[int]] = {}
        self._reativados: dict[tuple[int, int, int], frozenset[int]] = {}

    @cached_property
    def _liquidas(self) -> dict[tuple[int, int], dict[int, float]]:
        grupos: dict[tuple[int, int], dict[int, float]] = {}
        for linha in self._r2:
            totais = grupos.setdefault((int(linha["cod"]), int(linha["ym"])), {})
            cli = int(linha["cliente"])
            totais[cli] = totais.get(cli, 0.0) + float(linha["liquida"] or 0.0)
        return grupos

    @cached_property
    def _primeiras(self) -> dict[int, date]:
        return _primeira_compra_global(self._r4)

    @cached_property
    def _dias_do_cliente(self) -> dict[int, list[date]]:
        dias: dict[int, list[date]] = {}
        for linha in self._r3:
            dias.setdefault(int(linha["cliente"]), []).append(linha["dia"])
        return {cliente: sorted(lista) for cliente, lista in dias.items()}

    @cached_property
    def _compras_do_vendedor(self) -> dict[int, list[tuple[date, int]]]:
        compras: dict[int, list[tuple[date, int]]] = {}
        for linha in self._r3:
            compras.setdefault(int(linha["cod"]), []).append((linha["dia"], int(linha["cliente"])))
        return compras

    @cached_property
    def _ramo_do_cliente(self) -> dict[int, Optional[int]]:
        return {int(linha["cliente"]): linha["ramo"] for linha in self._r5}

    def positivados(self, cod: int, ym: int) -> set[int]:
        return {cliente for cliente, total in self._liquidas.get((cod, ym), {}).items() if total > 0}

    def carteira(self, cod: int, ancora: date, carteira_dias: int) -> set[int]:
        inicio_exclusivo = ancora - timedelta(days=carteira_dias)
        return {cliente for dia, cliente in self._compras_do_vendedor.get(cod, ()) if inicio_exclusivo < dia <= ancora}

    def novos(self, cod: int, ym: int) -> frozenset[int]:
        if (cod, ym) not in self._novos:
            primeiro_dia, ultimo_dia = _primeiro_e_ultimo_dia(ym)
            primeiras = self._primeiras
            self._novos[(cod, ym)] = frozenset(
                cliente
                for cliente in self.positivados(cod, ym)
                if cliente in primeiras and primeiro_dia <= primeiras[cliente] <= ultimo_dia
            )
        return self._novos[(cod, ym)]

    def reativados(self, cod: int, ym: int, reativado_dias: int) -> frozenset[int]:
        chave = (cod, ym, reativado_dias)
        if chave not in self._reativados:
            primeiro_dia, ultimo_dia = _primeiro_e_ultimo_dia(ym)
            self._reativados[chave] = frozenset(
                cliente
                for cliente in self.positivados(cod, ym)
                if self._estava_parado(cliente, primeiro_dia, ultimo_dia, reativado_dias)
            )
        return self._reativados[chave]

    def _estava_parado(self, cliente: int, primeiro_dia: date, ultimo_dia: date, reativado_dias: int) -> bool:
        primeira = self._primeiras.get(cliente)
        if primeira is None or primeira >= primeiro_dia:
            return False
        dias = self._dias_do_cliente.get(cliente, ())
        posicao = bisect_left(dias, primeiro_dia)
        ultima = dias[posicao - 1] if posicao else primeira
        return (ultimo_dia - ultima).days > reativado_dias

    def carteira_por_ramo(
        self,
        cod: int,
        ancora: date,
        carteira_dias: int,
        mapa: Optional[Mapping[int, str]] = None,
    ) -> dict[str, int]:
        contagens = dict.fromkeys(GRUPOS, 0)
        for cliente in self.carteira(cod, ancora, carteira_dias):
            contagens[grupo_ramo(self._ramo_do_cliente.get(cliente), mapa)] += 1
        return contagens

    def ramos(
        self,
        cod: int,
        ym: int,
        mapa: Optional[Mapping[int, str]] = None,
    ) -> dict[str, dict[str, Any]]:
        grupos = {grupo: {"positivados": 0, "faturamento": 0.0} for grupo in GRUPOS}
        for cliente, total in self._liquidas.get((cod, ym), {}).items():
            if total <= 0:
                continue
            grupo = grupos[grupo_ramo(self._ramo_do_cliente.get(cliente), mapa)]
            grupo["positivados"] += 1
            grupo["faturamento"] += total
        return grupos


def apurar(dados: Mapping[str, Any]) -> Apuracao:
    return dados.get("apuracao") or Apuracao(dados["r2"], dados["r3"], dados["r4"], dados["r5"])


# --------------------------------------------------------------------------- pareto / foco (P-421, P-423)
def _fornecedores_com_venda(r6: Linhas, cod: int, excluir: Iterable[int]) -> list[Mapping[str, Any]]:
    excluidos = set(excluir)
    linhas = [
        linha
        for linha in r6
        if int(linha["cod"]) == cod and int(linha["fornecedor_cod"]) not in excluidos and (linha["venda"] or 0) > 0
    ]
    return sorted(linhas, key=lambda linha: (-float(linha["venda"]), str(linha["fornecedor"])))


def _montar_itens_pareto(linhas: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    total = sum(float(linha["venda"]) for linha in linhas)
    itens: list[dict[str, Any]] = []
    vendido = 0.0
    for linha in linhas:
        venda = float(linha["venda"])
        vendido += venda
        itens.append(
            {
                "fornecedor_cod": int(linha["fornecedor_cod"]),
                "fornecedor": linha["fornecedor"],
                "venda": venda,
                "pct": venda / total,
                "acumulado": vendido / total,
            }
        )
    return itens


def _n_para_corte(itens: Sequence[Mapping[str, Any]], corte: float) -> Optional[int]:
    for posicao, item in enumerate(itens, start=1):
        if item["acumulado"] >= corte - TOLERANCIA_FLUTUANTE:
            return posicao
    return None


def pareto(
    r6: Linhas,
    cod: int,
    corte: float = CORTE_PARETO_PADRAO,
    excluir: Iterable[int] = FORNECEDORES_EXCLUIDOS_PADRAO,
) -> dict[str, Any]:
    """Curva ABC de fornecedores do vendedor; `n_para_corte` é None quando não há venda a classificar."""
    itens = _montar_itens_pareto(_fornecedores_com_venda(r6, cod, excluir))
    return {"itens": itens, "n_fornecedores": len(itens), "n_para_corte": _n_para_corte(itens, corte)}


def _metricas_foco(linha: Optional[Mapping[str, Any]], nome: str) -> dict[str, Any]:
    if linha is None:
        return {"fornecedor": nome, "positivacao": None, "unidades": None, "itens_por_pedido": None}
    positivacao, unidades = linha["positivacao"], linha["unidades"]
    itens_por_pedido = unidades / positivacao if positivacao and unidades is not None else None
    return {
        "fornecedor": nome,
        "positivacao": positivacao,
        "unidades": unidades,
        "itens_por_pedido": itens_por_pedido,
    }


def foco(
    r6: Linhas,
    cod: int,
    nomes: Iterable[str],
    excluir: Iterable[int] = FORNECEDORES_EXCLUIDOS_PADRAO,
) -> list[dict[str, Any]]:
    """Métricas dos fornecedores-foco, na ordem pedida; fornecedor 131 excluído."""
    excluidos = set(excluir)
    por_nome: dict[str, Mapping[str, Any]] = {}
    for linha in r6:
        if int(linha["cod"]) == cod and int(linha["fornecedor_cod"]) not in excluidos:
            por_nome.setdefault(_normalizar(linha["fornecedor"], remover_espacos=True), linha)
    return [_metricas_foco(por_nome.get(_normalizar(nome, remover_espacos=True)), nome) for nome in nomes]


# --------------------------------------------------------------------------- projeção (P-450, P-453)
def projecao(
    fat_ate_hoje: Optional[float],
    data_ref: date,
    mes_fechado: bool,
    dias_uteis: Optional[Sequence[date]] = None,
) -> Optional[float]:
    """Mês fechado: o próprio faturamento. Aberto: fat / dias_decorridos * total_dias_uteis."""
    if fat_ate_hoje is None:
        return None
    if mes_fechado:
        return float(fat_ate_hoje)
    dias = dias_uteis_padrao(data_ref.year, data_ref.month) if dias_uteis is None else dias_uteis
    decorridos = dias_decorridos(dias, data_ref)
    if decorridos == 0:
        return None
    return float(fat_ate_hoje) / decorridos * len(dias)


def projecao_acima_da_meta(valor_projetado: Optional[float], meta: Optional[float]) -> Optional[bool]:
    """P-453: True = seta verde para cima; False = vermelha para baixo; None = sem base, sem seta."""
    if valor_projetado is None or meta is None:
        return None
    return valor_projetado > meta


# --------------------------------------------------------------------------- ramos (P-425, P-426)
def agrupar_por_ramo(
    r2: Linhas,
    r5: Linhas,
    cod: int,
    ym: int,
    mapa: Optional[Mapping[int, str]] = None,
) -> dict[str, dict[str, Any]]:
    return Apuracao(r2=r2, r5=r5).ramos(cod, ym, mapa)


# --------------------------------------------------------------------------- séries e comparativo (P-407, P-412)
def _liquida_por_ym(r1: Linhas, cod: int) -> dict[int, float]:
    totais: dict[int, float] = {}
    for linha in r1:
        if int(linha["cod"]) == cod:
            ym = int(linha["ym"])
            totais[ym] = totais.get(ym, 0.0) + float(linha["liquida"] or 0.0)
    return totais


def serie_mensal(r1: Linhas, cod: int, ano: int, ate_mes: int) -> list[Optional[float]]:
    """12 posições (jan..dez): venda líquida do mês, ou None para mês sem linha ou posterior a `ate_mes`."""
    por_ym = _liquida_por_ym(r1, cod)
    return [
        por_ym.get(_ym_do_mes(ano, mes)) if mes <= ate_mes else None
        for mes in range(1, MESES_DO_ANO + 1)
    ]


def _meta_do_mes(r8: Linhas, cod: int, ym: int) -> Optional[float]:
    """Meta do vendedor no mês; ausente, nula ou <= 0 vira None."""
    total = sum(float(linha["meta"] or 0) for linha in r8 if int(linha["cod"]) == cod and int(linha["ym"]) == ym)
    return total if total > 0 else None


def _razao(numerador: Optional[float], denominador: Optional[float]) -> Optional[float]:
    if numerador is None or not denominador:
        return None
    return numerador / denominador


def comparativo_mes(r1: Linhas, r8: Linhas, cod: int, ano: int, mes: int) -> dict[str, Optional[float]]:
    """Mês atual x mesmo mês do ano anterior x meta: valores, % da meta e crescimento (None sem base)."""
    por_ym = _liquida_por_ym(r1, cod)
    atual = por_ym.get(_ym_do_mes(ano, mes))
    anterior = por_ym.get(_ym_do_mes(ano - 1, mes))
    meta = _meta_do_mes(r8, cod, _ym_do_mes(ano, mes))
    razao_anterior = _razao(atual, anterior)
    return {
        "anterior": anterior,
        "atual": atual,
        "meta": meta,
        "pct_meta": _razao(atual, meta),
        "crescimento": None if razao_anterior is None else razao_anterior - 1.0,
    }
