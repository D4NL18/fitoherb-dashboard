"""Constantes nomeadas do domínio do Dashboard de Vendas (P-174, P-185, P-187, P-192; D-02)."""
from datetime import date, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

BUSINESS_TZ_NAME = "America/Bahia"
BUSINESS_UTC_OFFSET_HOURS = -3  # fallback quando a base tzdata não está instalada (Bahia sem horário de verão)
BUSINESS_START = time(8, 0)
BUSINESS_END = time(18, 0)
BUSINESS_HOURS_PER_DAY = 10.0
MIN_ELAPSED_HOURS_FOR_PACE = 0.5  # antes disso o ritmo é instável: projeção = previsão (sem extrapolar)

MIN_DATE = date(2025, 1, 7)
MAX_GOAL_VALUE = 100_000_000.0
GOAL_MONTHS_BACK = 1
GOAL_MONTHS_AHEAD = 12

ABC_CLASS_A_LIMIT = 0.80
ABC_CLASS_B_LIMIT = 0.95

ON_TRACK_MIN_PCT = 1.0
ATTENTION_MIN_PCT = 0.80

DEFAULT_LY_PLUS_PCT = 0.10
DEFAULT_AVG3_PLUS_PCT = 0.05
MAX_SUGGESTION_PCT = 1.0

MONTHS_IN_YEAR = 12
DAYS_IN_WEEK = 7
PCT_TO_PP = 100.0
MONEY_DECIMALS = 2
RATIO_DECIMALS = 4


def business_tz() -> tzinfo:
    """Retorna o fuso comercial (America/Bahia) com fallback para UTC-3 fixo."""
    try:
        return ZoneInfo(BUSINESS_TZ_NAME)
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=BUSINESS_UTC_OFFSET_HOURS))
