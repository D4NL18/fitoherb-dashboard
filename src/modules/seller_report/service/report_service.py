"""Orquestração do Dashboard Mensal de Vendedores (list_suppliers, get_calendar, generate_report)."""
from __future__ import annotations

import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from src.modules.seller_report.domain import dias_uteis as calendario_util
from src.modules.seller_report.domain import indicadores
from src.modules.seller_report.domain.exceptions import (
    BancoIndisponivel,
    CorpoInvalido,
    FocoInvalido,
    FornecedorInexistente,
    MesInvalido,
    SemVendedores,
)
from src.modules.seller_report.domain.ramos import GRUPOS
from src.modules.seller_report.repository import report_repository as repo
from src.modules.seller_report.service.simulated_data import build_simulated_erp_data, build_simulated_suppliers

logger = logging.getLogger(__name__)

FUSO_BRASILIA = timezone(timedelta(hours=-3))
ANO_MINIMO = 2020
MESES_DO_ANO = 12
MESES_LISTA_FORNECEDORES = 12
MAX_FOCO = 500
CASAS_VALOR = 2
CASAS_PERCENTUAL = 4
_MES_REGEX = re.compile(r"^(\d{4})-(\d{2})$")


@dataclass(frozen=True)
class Janelas:
    inicio_ano_anterior: date
    inicio_ano: date
    fim_ano: date
    inicio_historico: date
    inicio_mes: date
    inicio_12_meses: date
    fim: date


def hoje_brasilia() -> date:
    return datetime.now(FUSO_BRASILIA).date()


def _is_production() -> bool:
    return os.getenv("ENVIRONMENT", "").strip().lower() == "production"


def _allow_simulated_fallback() -> bool:
    return False


def parse_month(month: str, hoje: Optional[date] = None) -> Tuple[int, int]:
    """Valida 'AAAA-MM' de 2020 até o mês atual de `hoje`."""
    hoje_ref = hoje or hoje_brasilia()
    match = _MES_REGEX.match((month or "").strip())
    if not match:
        raise MesInvalido(f"Informe um mês no formato AAAA-MM, de {ANO_MINIMO} até o mês atual.")
    ano, mes = int(match.group(1)), int(match.group(2))
    if ano >= ANO_MINIMO and 1 <= mes <= MESES_DO_ANO and (ano, mes) <= (hoje_ref.year, hoje_ref.month):
        return ano, mes
    raise MesInvalido(f"Informe um mês no formato AAAA-MM, de {ANO_MINIMO} até o mês atual.")


def normalizar_nome(texto: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c))
    return " ".join(sem_acento.casefold().split())


def _primeiro_dia(ano: int, mes: int, deslocamento: int = 0) -> date:
    indice = ano * MESES_DO_ANO + (mes - 1) + deslocamento
    return date(indice // MESES_DO_ANO, indice % MESES_DO_ANO + 1, 1)


def _mes_e_corrente(ano: int, mes: int, hoje: date) -> bool:
    return (ano, mes) == (hoje.year, hoje.month)


def _janelas(ano: int, mes: int, hoje: date, dias_historico: int) -> Janelas:
    primeiro_do_mes = _primeiro_dia(ano, mes)
    fim = hoje + timedelta(days=1) if _mes_e_corrente(ano, mes, hoje) else _primeiro_dia(ano, mes, 1)
    return Janelas(
        inicio_ano_anterior=date(ano - 1, 1, 1),
        inicio_ano=date(ano, 1, 1),
        fim_ano=date(ano + 1, 1, 1),
        inicio_historico=date(ano, 1, 1) - timedelta(days=dias_historico),
        inicio_mes=primeiro_do_mes,
        inicio_12_meses=_primeiro_dia(ano, mes, 1 - MESES_LISTA_FORNECEDORES),
        fim=fim,
    )


def _arredondar(valor: Optional[float], casas: int) -> Optional[float]:
    return None if valor is None else round(valor, casas)


def _validar_foco(focus_suppliers: Sequence[str]) -> None:
    quantidade = len(focus_suppliers)
    if 0 <= quantidade <= MAX_FOCO:
        return
    raise FocoInvalido(
        f"Escolha no máximo {MAX_FOCO} fornecedores foco (recebidos: {quantidade}).",
        {"quantidade": quantidade, "maximo": MAX_FOCO},
    )


def _resolver_foco(
    focus_suppliers: Sequence[str],
    fornecedores_12_meses: Sequence[Mapping[str, Any]],
    *,
    ignore_unknown: bool = False,
) -> List[str]:
    if not focus_suppliers:
        return []
    nome_no_erp = {
        normalizar_nome(linha["fornecedor"]): linha["fornecedor"]
        for linha in fornecedores_12_meses
        if int(linha["fornecedor_cod"]) != indicadores.FORNECEDOR_EXCLUIDO
    }
    if ignore_unknown:
        return [nome_no_erp[normalizar_nome(nome)] for nome in focus_suppliers if normalizar_nome(nome) in nome_no_erp]
    desconhecidos = [nome.strip() for nome in focus_suppliers if normalizar_nome(nome) not in nome_no_erp]
    if desconhecidos:
        raise FornecedorInexistente(
            f"{len(desconhecidos)} fornecedor(es) foco sem venda nos últimos 12 meses.",
            {"desconhecidos": desconhecidos},
        )
    return [nome_no_erp[normalizar_nome(nome)] for nome in focus_suppliers]


def _parse_business_days(business_days: Optional[Sequence[Any]], ano: int, mes: int) -> Tuple[date, ...]:
    if business_days is None:
        return calendario_util.dias_padrao(ano, mes)
    parsed: List[date] = []
    for item in business_days:
        if isinstance(item, date):
            parsed.append(item)
        elif isinstance(item, str):
            try:
                parsed.append(date.fromisoformat(item.strip()))
            except ValueError as exc:
                raise CorpoInvalido(calendario_util.MENSAGEM_DIAS_INVALIDOS, {"campos": ["business_days"]}) from exc
        else:
            raise CorpoInvalido(calendario_util.MENSAGEM_DIAS_INVALIDOS, {"campos": ["business_days"]})
    return calendario_util.validar(parsed, ano, mes)


def _normalize_parameters(
    parameters: Optional[Mapping[str, Any]],
    new_clients_goal: Optional[Mapping[str, int]],
    dias_uteis: Tuple[date, ...],
) -> Dict[str, Any]:
    params_in = dict(parameters or {})
    meta_positivacao = float(params_in.get("meta_positivacao", indicadores.META_POSITIVACAO_PADRAO))
    carteira_dias = int(params_in.get("janela_carteira_dias", indicadores.CARTEIRA_DIAS_PADRAO))
    reativado_dias = int(params_in.get("janela_reativacao_dias", indicadores.REATIVADO_DIAS_PADRAO))
    corte_pareto = float(params_in.get("corte_pareto", indicadores.CORTE_PARETO_PADRAO))

    if carteira_dias <= 0 or reativado_dias <= 0 or not (0 < meta_positivacao <= 1.0) or not (0 < corte_pareto <= 1.0):
        raise CorpoInvalido("Parâmetros numéricos fora do intervalo válido.", {"campos": ["parameters"]})

    meta_novos_dict: Optional[Dict[str, int]] = None
    if new_clients_goal is not None:
        mes_inicial = int(new_clients_goal.get("mes_inicial", 0))
        quantidade = int(new_clients_goal.get("quantidade", -1))
        if not (1 <= mes_inicial <= MESES_DO_ANO) or quantidade < 0:
            raise CorpoInvalido("Meta de clientes novos inválida.", {"campos": ["new_clients_goal"]})
        meta_novos_dict = {"mes_inicial": mes_inicial, "quantidade": quantidade}

    return {
        "carteira_dias": carteira_dias,
        "reativado_dias": reativado_dias,
        "meta_positivacao": meta_positivacao,
        "meta_positivacao_alta": indicadores.meta_positivacao_alta(meta_positivacao),
        "corte_pareto": corte_pareto,
        "faixas_velocimetro": list(indicadores.FAIXAS_VELOCIMETRO_PADRAO),
        "dias_uteis": dias_uteis,
        "meta_novos": meta_novos_dict,
    }


def _consultar_erp(janelas: Janelas, ym: int) -> Dict[str, Any]:
    conexao = repo.conectar()
    try:
        r1 = repo.faturamento_mensal(conexao, janelas.inicio_ano_anterior, janelas.fim)
        r8 = repo.metas(conexao, janelas.inicio_ano, janelas.fim_ano)
        r9 = repo.vendedores(conexao)
        if not indicadores.vendedores_do_mes(r1, r8, r9, ym):
            raise SemVendedores("Nenhum vendedor com meta ou venda no mês de referência.")
        return {
            "r1": r1,
            "r8": r8,
            "r9": r9,
            "r2": repo.vendas_cliente_mes(conexao, janelas.inicio_ano, janelas.fim),
            "r5": repo.ramo_clientes(conexao),
            "r3": repo.compras_cliente_dia(conexao, janelas.inicio_historico, janelas.fim),
            "r4": repo.primeira_compra(conexao, janelas.fim),
            "r6": repo.fornecedores_mes(conexao, janelas.inicio_mes, janelas.fim),
            "r7": repo.fornecedores_12_meses(conexao, janelas.inicio_12_meses, janelas.fim),
            "movimentos_sem_pedido": repo.movimentos_sem_pedido(conexao, janelas.inicio_mes, janelas.fim),
        }
    finally:
        conexao.close()


def _apelidos_por_nome_erp(aliases: Optional[Mapping[Any, str]], r9: Sequence[Mapping[str, Any]]) -> Dict[str, str]:
    if not aliases:
        return {}
    nomes_por_cod = {int(linha["cod"]): (linha["nome"] or "").strip() for linha in r9}
    resultado: Dict[str, str] = {}
    for chave, apelido in aliases.items():
        if isinstance(chave, int) or (isinstance(chave, str) and chave.isdigit()):
            cod = int(chave)
            if cod in nomes_por_cod:
                resultado[nomes_por_cod[cod]] = str(apelido).strip()
        elif isinstance(chave, str):
            resultado[chave.strip()] = str(apelido).strip()
    return resultado


def _novos_no_periodo_meta(
    apuracao: indicadores.Apuracao,
    cod: int,
    ano: int,
    mes: int,
    meta_novos: Optional[Mapping[str, int]],
) -> int:
    if not meta_novos or mes < meta_novos["mes_inicial"]:
        return len(apuracao.novos(cod, ano * 100 + mes))
    return sum(len(apuracao.novos(cod, ano * 100 + m)) for m in range(meta_novos["mes_inicial"], mes + 1))


def _build_seller_payload(
    vendedor: Mapping[str, Any],
    dados: Mapping[str, Any],
    params: Mapping[str, Any],
    excluidos_dashboard: set[int],
) -> Dict[str, Any]:
    cod = int(vendedor["cod"])
    ano, mes = dados["ano"], dados["mes"]
    ym = dados["ym"]
    apuracao: indicadores.Apuracao = dados["apuracao"]

    comp = indicadores.comparativo_mes(dados["r1"], dados["r8"], cod, ano, mes)
    proj = indicadores.projecao(comp["atual"], dados["data_ref"], dados["mes_fechado"], params["dias_uteis"])
    proj_acima = indicadores.projecao_acima_da_meta(proj, comp["meta"])

    pos_set = apuracao.positivados(cod, ym)
    pos_count = len(pos_set)
    carteira_set = apuracao.carteira(cod, dados["data_ref"], params["carteira_dias"])
    carteira_count = len(carteira_set)

    novos_mes = len(apuracao.novos(cod, ym))
    reativados_mes = len(apuracao.reativados(cod, ym, params["reativado_dias"]))
    meta_novos_acum = indicadores.meta_novos_acumulada(mes, params["meta_novos"])
    novos_periodo = _novos_no_periodo_meta(apuracao, cod, ano, mes, params["meta_novos"])
    faltantes = indicadores.novos_faltantes(meta_novos_acum, novos_periodo)

    pareto_res = indicadores.pareto(dados["r6"], cod, corte=params["corte_pareto"])
    foco_res = indicadores.foco(dados["r6"], cod, params["fornecedores_foco"])
    ramos_fat = apuracao.ramos(cod, ym)
    ramos_carteira = apuracao.carteira_por_ramo(cod, dados["data_ref"], params["carteira_dias"])

    ramos_lista = [
        {
            "ramo": grupo,
            "positivados": ramos_fat[grupo]["positivados"],
            "faturamento": round(ramos_fat[grupo]["faturamento"], CASAS_VALOR),
            "carteira_ativa": ramos_carteira[grupo],
        }
        for grupo in GRUPOS
    ]

    serie_ant = [
        _arredondar(v, CASAS_VALOR) for v in indicadores.serie_mensal(dados["r1"], cod, ano - 1, MESES_DO_ANO)
    ]
    serie_atu = [_arredondar(v, CASAS_VALOR) for v in indicadores.serie_mensal(dados["r1"], cod, ano, mes)]

    return {
        "cod": cod,
        "nome": vendedor["nome"],
        "has_individual_dashboard": cod not in excluidos_dashboard,
        "faturamento": _arredondar(comp["atual"], CASAS_VALOR),
        "faturamento_ano_anterior": _arredondar(comp["anterior"], CASAS_VALOR),
        "meta": _arredondar(comp["meta"], CASAS_VALOR),
        "pct_meta": _arredondar(comp["pct_meta"], CASAS_PERCENTUAL),
        "crescimento_yoy": _arredondar(comp["crescimento"], CASAS_PERCENTUAL),
        "projecao": _arredondar(proj, CASAS_VALOR),
        "projecao_acima_da_meta": proj_acima,
        "positivados": pos_count,
        "ticket_medio": _arredondar(indicadores.ticket_medio(comp["atual"], pos_count), CASAS_VALOR),
        "carteira_ativa": carteira_count,
        "pct_positivacao": _arredondar(indicadores.pct_positivacao(pos_count, carteira_count), CASAS_PERCENTUAL),
        "novos": novos_mes,
        "novos_no_periodo_meta": novos_periodo,
        "meta_novos_acumulada": meta_novos_acum,
        "novos_faltantes": faltantes,
        "reativados": reativados_mes,
        "pareto": {
            "corte": params["corte_pareto"],
            "n_fornecedores": pareto_res["n_fornecedores"],
            "n_para_corte": pareto_res["n_para_corte"],
            "itens": [
                {
                    "fornecedor_cod": item["fornecedor_cod"],
                    "fornecedor": item["fornecedor"],
                    "venda": round(item["venda"], CASAS_VALOR),
                    "pct": round(item["pct"], CASAS_PERCENTUAL),
                    "acumulado": round(item["acumulado"], CASAS_PERCENTUAL),
                }
                for item in pareto_res["itens"]
            ],
        },
        "foco": [
            {
                "fornecedor": item["fornecedor"],
                "positivacao": item["positivacao"],
                "unidades": _arredondar(item["unidades"], CASAS_VALOR),
                "itens_por_pedido": _arredondar(item["itens_por_pedido"], CASAS_VALOR),
            }
            for item in foco_res
        ],
        "ramos": ramos_lista,
        "serie_mensal": {
            "ano_anterior": serie_ant,
            "ano_atual": serie_atu,
        },
    }


def _soma_opcional(valores: Sequence[Optional[float]]) -> Optional[float]:
    presentes = [v for v in valores if v is not None]
    return sum(presentes) if presentes else None


def _build_team_summary(
    sellers_payload: Sequence[Mapping[str, Any]],
    dados: Mapping[str, Any],
    params: Mapping[str, Any],
    cods_direto: set[int],
) -> Dict[str, Any]:
    """Consolida a equipe (FITOHERB) somando vendedores + códigos de venda direta (ex: 14)."""
    ano, mes = dados["ano"], dados["mes"]
    ym_atual = ano * 100 + mes
    ym_anterior = (ano - 1) * 100 + mes

    # Venda direta (código 14 etc.) entra na soma FITOHERB
    direto_atual = sum(
        float(l["liquida"] or 0.0)
        for l in dados["r1"]
        if int(l["cod"]) in cods_direto and int(l["ym"]) == ym_atual
    )
    direto_anterior = sum(
        float(l["liquida"] or 0.0)
        for l in dados["r1"]
        if int(l["cod"]) in cods_direto and int(l["ym"]) == ym_anterior
    )
    has_direto_atual = any(int(l["cod"]) in cods_direto and int(l["ym"]) == ym_atual for l in dados["r1"])
    has_direto_ant = any(int(l["cod"]) in cods_direto and int(l["ym"]) == ym_anterior for l in dados["r1"])

    fat_vendedores = _soma_opcional([s["faturamento"] for s in sellers_payload])
    fat_total = (fat_vendedores or 0.0) + (direto_atual if has_direto_atual else 0.0)
    if fat_vendedores is None and not has_direto_atual:
        fat_total_opt: Optional[float] = None
    else:
        fat_total_opt = fat_total

    ant_vendedores = _soma_opcional([s["faturamento_ano_anterior"] for s in sellers_payload])
    ant_total = (ant_vendedores or 0.0) + (direto_anterior if has_direto_ant else 0.0)
    if ant_vendedores is None and not has_direto_ant:
        ant_total_opt: Optional[float] = None
    else:
        ant_total_opt = ant_total

    meta_total = _soma_opcional([s["meta"] for s in sellers_payload])
    pct_meta = (fat_total_opt / meta_total) if (fat_total_opt is not None and meta_total) else None
    crescimento = ((fat_total_opt / ant_total_opt) - 1.0) if (fat_total_opt is not None and ant_total_opt) else None

    proj_total = indicadores.projecao(fat_total_opt, dados["data_ref"], dados["mes_fechado"], params["dias_uteis"])
    proj_acima = indicadores.projecao_acima_da_meta(proj_total, meta_total)

    total_pos = sum(int(s["positivados"]) for s in sellers_payload)
    total_carteira = sum(int(s["carteira_ativa"]) for s in sellers_payload)
    total_novos = sum(int(s["novos"]) for s in sellers_payload)
    total_reativados = sum(int(s["reativados"]) for s in sellers_payload)
    novos_periodo_total = sum(int(s["novos_no_periodo_meta"]) for s in sellers_payload)
    meta_novos_unit = indicadores.meta_novos_acumulada(mes, params["meta_novos"])
    meta_novos_equipe = (meta_novos_unit * len(sellers_payload)) if meta_novos_unit is not None else None
    faltantes_equipe = indicadores.novos_faltantes(meta_novos_equipe, novos_periodo_total)

    # Série mensal consolidada (vendedores + venda direta)
    serie_ant: List[Optional[float]] = []
    serie_atu: List[Optional[float]] = []
    for idx in range(MESES_DO_ANO):
        m = idx + 1
        d_ant = sum(
            float(l["liquida"] or 0.0)
            for l in dados["r1"]
            if int(l["cod"]) in cods_direto and int(l["ym"]) == (ano - 1) * 100 + m
        )
        v_ant = _soma_opcional([s["serie_mensal"]["ano_anterior"][idx] for s in sellers_payload])
        serie_ant.append(_arredondar((v_ant or 0.0) + d_ant if (v_ant is not None or d_ant) else None, CASAS_VALOR))

        if m <= mes:
            d_atu = sum(
                float(l["liquida"] or 0.0)
                for l in dados["r1"]
                if int(l["cod"]) in cods_direto and int(l["ym"]) == ano * 100 + m
            )
            v_atu = _soma_opcional([s["serie_mensal"]["ano_atual"][idx] for s in sellers_payload])
            serie_atu.append(_arredondar((v_atu or 0.0) + d_atu if (v_atu is not None or d_atu) else None, CASAS_VALOR))
        else:
            serie_atu.append(None)

    ramos_equipe = []
    for idx, grupo in enumerate(GRUPOS):
        ramos_equipe.append(
            {
                "ramo": grupo,
                "positivados": sum(int(s["ramos"][idx]["positivados"]) for s in sellers_payload),
                "faturamento": round(sum(float(s["ramos"][idx]["faturamento"]) for s in sellers_payload), CASAS_VALOR),
                "carteira_ativa": sum(int(s["ramos"][idx]["carteira_ativa"]) for s in sellers_payload),
            }
        )

    return {
        "nome": indicadores.NOME_TOTAL_EQUIPE,
        "faturamento": _arredondar(fat_total_opt, CASAS_VALOR),
        "faturamento_ano_anterior": _arredondar(ant_total_opt, CASAS_VALOR),
        "venda_direta": round(direto_atual, CASAS_VALOR),
        "venda_direta_ano_anterior": round(direto_anterior, CASAS_VALOR),
        "meta": _arredondar(meta_total, CASAS_VALOR),
        "pct_meta": _arredondar(pct_meta, CASAS_PERCENTUAL),
        "crescimento_yoy": _arredondar(crescimento, CASAS_PERCENTUAL),
        "projecao": _arredondar(proj_total, CASAS_VALOR),
        "projecao_acima_da_meta": proj_acima,
        "positivados": total_pos,
        "ticket_medio": _arredondar(indicadores.ticket_medio(fat_total_opt, total_pos), CASAS_VALOR),
        "carteira_ativa": total_carteira,
        "pct_positivacao": _arredondar(indicadores.pct_positivacao(total_pos, total_carteira), CASAS_PERCENTUAL),
        "novos": total_novos,
        "novos_no_periodo_meta": novos_periodo_total,
        "meta_novos_acumulada": meta_novos_equipe,
        "novos_faltantes": faltantes_equipe,
        "reativados": total_reativados,
        "ramos": ramos_equipe,
        "serie_mensal": {
            "ano_anterior": serie_ant,
            "ano_atual": serie_atu,
        },
    }


class SellerReportService:
    """Serviço de aplicação para o Dashboard Mensal de Vendedores."""

    def list_suppliers(self, month: str, hoje: Optional[date] = None) -> Dict[str, Any]:
        """Fornecedores com venda nos últimos 12 meses até `month`, em ordem alfabética, exceto 131."""
        hoje_ref = hoje or hoje_brasilia()
        ano, mes = parse_month(month, hoje_ref)
        janelas = _janelas(ano, mes, hoje_ref, 0)

        data_source = "ERP"
        try:
            conexao = repo.conectar()
            try:
                linhas = repo.fornecedores_12_meses(conexao, janelas.inicio_12_meses, janelas.fim)
            finally:
                conexao.close()
        except BancoIndisponivel:
            if not _allow_simulated_fallback():
                raise
            logger.warning("ERP indisponível; retornando fornecedores simulados (dev local).")
            linhas = build_simulated_suppliers()
            data_source = "SIMULATED"

        validas = [l for l in linhas if int(l["fornecedor_cod"]) != indicadores.FORNECEDOR_EXCLUIDO]
        validas.sort(key=lambda l: (str(l["fornecedor"]).casefold(), int(l["fornecedor_cod"])))
        suppliers = [
            {
                "codigo": int(l["fornecedor_cod"]),
                "nome": l["fornecedor"],
                "venda_12m": round(float(l["venda"]), CASAS_VALOR),
            }
            for l in validas
        ]
        return {
            "month": f"{ano:04d}-{mes:02d}",
            "suppliers": suppliers,
            "data_source": data_source,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_calendar(self, month: str, hoje: Optional[date] = None) -> Dict[str, Any]:
        """Calendário pré-preenchido (dias úteis padrão seg–sex menos feriados de Lauro de Freitas)."""
        hoje_ref = hoje or hoje_brasilia()
        ano, mes = parse_month(month, hoje_ref)
        return {
            "month": f"{ano:04d}-{mes:02d}",
            "dias_uteis": [dia.isoformat() for dia in calendario_util.dias_padrao(ano, mes)],
            "feriados": [
                {"data": f.data.isoformat(), "nome": f.nome, "ambito": f.ambito}
                for f in calendario_util.feriados(ano, mes)
            ],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def generate_report(
        self,
        month: str,
        focus_suppliers: Sequence[str],
        business_days: Optional[Sequence[Any]] = None,
        new_clients_goal: Optional[Mapping[str, int]] = None,
        parameters: Optional[Mapping[str, Any]] = None,
        aliases: Optional[Mapping[Any, str]] = None,
        hoje: Optional[date] = None,
        ignore_unknown_focus: bool = False,
    ) -> Dict[str, Any]:
        """Gera o payload JSON completo (`team_summary` + `sellers[]`) do Dashboard Mensal."""
        hoje_ref = hoje or hoje_brasilia()
        ano, mes = parse_month(month, hoje_ref)
        _validar_foco(focus_suppliers)
        dias_uteis = _parse_business_days(business_days, ano, mes)
        params = _normalize_parameters(parameters, new_clients_goal, dias_uteis)

        janelas = _janelas(ano, mes, hoje_ref, max(params["carteira_dias"], params["reativado_dias"]))
        ym = ano * 100 + mes
        mes_fechado = not _mes_e_corrente(ano, mes, hoje_ref)
        data_ref = janelas.fim - timedelta(days=1)

        data_source = "ERP"
        try:
            erp_dados = _consultar_erp(janelas, ym)
        except BancoIndisponivel:
            if not _allow_simulated_fallback():
                raise
            logger.warning("ERP indisponível; gerando relatório mensal simulado (dev local).")
            erp_dados = build_simulated_erp_data(ano, mes, data_ref)
            data_source = "SIMULATED"

        dados: Dict[str, Any] = {
            "ano": ano,
            "mes": mes,
            "ym": ym,
            "mes_fechado": mes_fechado,
            "data_ref": data_ref,
            **erp_dados,
        }
        dados["apuracao"] = indicadores.apurar(dados)
        params["fornecedores_foco"] = _resolver_foco(
            focus_suppliers,
            dados["r7"],
            ignore_unknown=ignore_unknown_focus,
        )
        apelidos_norm = _apelidos_por_nome_erp(aliases, dados["r9"])

        equipe = indicadores.vendedores_do_mes(dados["r1"], dados["r8"], dados["r9"], ym, apelidos_norm)
        excluidos_dashboard = indicadores.cods_sem_dashboard(dados["r9"], apelidos_norm)
        cods_direto = indicadores.cods_venda_direta(dados["r9"], {int(v["cod"]) for v in equipe}, apelidos_norm)

        sellers_payload = [
            _build_seller_payload(vendedor, dados, params, excluidos_dashboard)
            for vendedor in equipe
        ]
        team_summary = _build_team_summary(sellers_payload, dados, params, cods_direto)

        warnings = [
            f"{s['nome']} sem meta em {mes:02d}/{ano}"
            for s in sellers_payload
            if s["meta"] is None
        ]
        if dados.get("movimentos_sem_pedido", 0) > 0:
            warnings.append(
                f"{dados['movimentos_sem_pedido']} movimento(s) sem pedido foram desconsiderados dos indicadores de cliente."
            )

        return {
            "month": f"{ano:04d}-{mes:02d}",
            "reference_date": data_ref.isoformat(),
            "is_closed_month": mes_fechado,
            "business_days_total": len(dias_uteis),
            "business_days_elapsed": len(dias_uteis) if mes_fechado else calendario_util.dias_decorridos(dias_uteis, data_ref),
            "parameters": {
                "janela_carteira_dias": params["carteira_dias"],
                "janela_reativacao_dias": params["reativado_dias"],
                "meta_positivacao": params["meta_positivacao"],
                "meta_positivacao_alta": params["meta_positivacao_alta"],
                "corte_pareto": params["corte_pareto"],
                "faixas_velocimetro": params["faixas_velocimetro"],
                "focus_suppliers": params["fornecedores_foco"],
                "new_clients_goal": params["meta_novos"],
            },
            "team_summary": team_summary,
            "sellers": sellers_payload,
            "warnings": warnings,
            "data_source": data_source,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
