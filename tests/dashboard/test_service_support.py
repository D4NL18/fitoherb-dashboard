"""Testes de cache TTL + single-flight, geocodificação IBGE e pseudonimização HMAC."""
import hashlib
import hmac
import logging
import threading
import time
from datetime import date

import pytest

from src.modules.dashboard.service.cache import (
    TTL_CLOSED_PERIOD_SECONDS,
    TTL_CURRENT_PERIOD_SECONDS,
    SingleFlightCache,
    ttl_for_range,
)
from src.modules.dashboard.service.geocoding import CityGeocoder, default_geocoder, normalize_city
from src.modules.dashboard.service import pseudonym as pseudonym_module
from src.modules.dashboard.service.pseudonym import (
    DEV_FALLBACK_KEY,
    PSEUDONYM_LENGTH,
    pseudonymize,
    pseudonymize_seller,
)


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_ttl_por_natureza_do_periodo():
    today = date(2026, 12, 10)
    assert ttl_for_range(date(2026, 12, 10), today) == TTL_CURRENT_PERIOD_SECONDS == 300
    assert ttl_for_range(date(2026, 11, 30), today) == TTL_CLOSED_PERIOD_SECONDS == 6 * 3600


def test_cache_respeita_ttl_e_reporta_idade():
    clock = _Clock()
    cache = SingleFlightCache(clock=clock)
    calls = []
    loader = lambda: calls.append(1) or "valor"
    assert cache.get_or_load("k", 60, loader) == ("valor", 0)
    clock.now += 12
    assert cache.get_or_load("k", 60, loader) == ("valor", 12)
    clock.now += 60
    assert cache.get_or_load("k", 60, loader)[1] == 0
    assert len(calls) == 2


def test_cache_nao_guarda_erro_de_carga():
    cache = SingleFlightCache()

    def failing():
        raise RuntimeError("falha")

    with pytest.raises(RuntimeError):
        cache.get_or_load("k", 60, failing)
    assert cache.get_or_load("k", 60, lambda: "ok") == ("ok", 0)


def test_single_flight_uma_carga_para_requisicoes_concorrentes():
    cache = SingleFlightCache()
    calls = []

    def slow_loader():
        calls.append(1)
        time.sleep(0.15)
        return "dados"

    results = []
    threads = [threading.Thread(target=lambda: results.append(cache.get_or_load("k", 60, slow_loader)[0])) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(calls) == 1 and results == ["dados"] * 8


def test_cache_limita_numero_de_entradas():
    cache = SingleFlightCache(max_entries=3)
    for i in range(10):
        cache.get_or_load(i, 60, lambda i=i: i)
    assert len(cache._entries) <= 3


def test_normalize_city_remove_acento_e_pontuacao():
    assert normalize_city("São Luís do Quitunde") == "SAO LUIS DO QUITUNDE"
    assert normalize_city("Santa Bárbara d'Oeste") == "SANTA BARBARA D OESTE"
    assert normalize_city("  salvador ") == "SALVADOR"


def test_geocoder_com_base_real_encontra_salvador_e_ignora_caixa_e_acento():
    geo = default_geocoder()
    assert geo.locate("SALVADOR", "BA") is not None
    assert geo.locate("Sao Goncalo do Amarante", "RN") is not None or geo.locate("SAO GONCALO DO AMARANTE", "CE") is not None
    assert geo.locate("Salvador", "SP") is None  # UF diferente não casa
    assert geo.locate("CIDADE INEXISTENTE", "BA") is None


def test_geocoder_cidade_truncada_em_30_caracteres_usa_prefixo_unico():
    geo = CityGeocoder([{"nome": "Municipio De Nome Extremamente Longo", "uf": "BA", "lat": -12.0, "lng": -38.0}])
    truncated = "MUNICIPIO DE NOME EXTREMAMENTE"[:30]
    assert geo.locate(truncated, "BA") is not None
    assert geo.locate("MUNICIPIO", "BA") is None  # curto demais: sem match por prefixo


def test_pseudonimo_e_estavel_hex_e_nao_expoe_o_codigo(monkeypatch):
    monkeypatch.setenv("DASHBOARD_PSEUDONYM_KEY", "chave-de-teste")
    first = pseudonymize(123456)
    assert first == pseudonymize("123456") and len(first) == 16 and "123456" not in first
    monkeypatch.setenv("DASHBOARD_PSEUDONYM_KEY", "outra-chave")
    assert pseudonymize(123456) != first


def _hmac_with(key: bytes, text: str) -> str:
    return hmac.new(key, text.encode("utf-8"), hashlib.sha256).hexdigest()[:PSEUDONYM_LENGTH]


@pytest.mark.parametrize("environment", ["production", "", "prod", "produção", "staging", "developmnt", "PRODUCTION"])
def test_pseudonimo_sem_chave_fora_de_dev_explicito_usa_chave_efemera(monkeypatch, caplog, environment):
    """Fail-closed (CD-2): produção, ausente ou digitado errado nunca usa a chave fixa pública do repositório."""
    monkeypatch.delenv("DASHBOARD_PSEUDONYM_KEY", raising=False)
    if environment:
        monkeypatch.setenv("ENVIRONMENT", environment)
    else:
        monkeypatch.delenv("ENVIRONMENT", raising=False)
    with caplog.at_level(logging.WARNING):
        value = pseudonymize(1)
    assert value == pseudonymize(1)  # estável dentro do processo
    assert value != _hmac_with(DEV_FALLBACK_KEY, "1")  # nunca a chave conhecida
    assert value != _hmac_with(pseudonym_module._ephemeral_key(), "2")  # (sanidade) depende do código
    assert value == _hmac_with(pseudonym_module._ephemeral_key(), "1")


@pytest.mark.parametrize("environment", ["development", "dev", "test", "local", "DEV", " Local "])
def test_pseudonimo_sem_chave_em_ambiente_dev_explicito_usa_chave_fixa(monkeypatch, environment):
    monkeypatch.delenv("DASHBOARD_PSEUDONYM_KEY", raising=False)
    monkeypatch.setenv("ENVIRONMENT", environment)
    assert pseudonymize(1) == _hmac_with(DEV_FALLBACK_KEY, "1")


def test_pseudonimo_com_chave_configurada_ignora_ambiente(monkeypatch):
    monkeypatch.setenv("DASHBOARD_PSEUDONYM_KEY", "segredo-do-secret-manager")
    for environment in ("production", "development", ""):
        monkeypatch.setenv("ENVIRONMENT", environment)
        assert pseudonymize(7) == _hmac_with(b"segredo-do-secret-manager", "7")


def test_aviso_de_chave_efemera_e_emitido_uma_unica_vez(monkeypatch, caplog):
    monkeypatch.delenv("DASHBOARD_PSEUDONYM_KEY", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    pseudonym_module._key_for.cache_clear()
    with caplog.at_level(logging.WARNING, logger=pseudonym_module.logger.name):
        for code in range(200):  # até 200 itens por requisição da Curva ABC
            pseudonymize(code)
    warnings = [r for r in caplog.records if "DASHBOARD_PSEUDONYM_KEY" in r.getMessage()]
    assert len(warnings) == 1
    assert "1" not in warnings[0].getMessage().replace("DASHBOARD_PSEUDONYM_KEY", "")  # sem código nem valor no aviso


def test_pseudonimo_de_vendedor_usa_prefixo_de_dominio(monkeypatch):
    monkeypatch.setenv("DASHBOARD_PSEUDONYM_KEY", "chave-de-teste")
    assert pseudonymize_seller(1) == _hmac_with(b"chave-de-teste", "seller:1")
    assert pseudonymize_seller(1) != pseudonymize(1)  # mesmo número, domínios diferentes: não colidem
    assert len(pseudonymize_seller(1)) == PSEUDONYM_LENGTH


def test_cache_nao_descarta_chave_em_carga_na_evicao_e_mantem_single_flight_na_recarga():
    """R-7: a evicção de outra chave durante uma recarga não pode apagar a trava da chave em carga."""
    cache = SingleFlightCache(max_entries=2)
    release = threading.Event()
    started = threading.Event()
    loads = []

    def slow_reload():
        loads.append("slow")
        started.set()
        release.wait(5)
        return "recarregado"

    cache.get_or_load("lenta", 0.0, lambda: "inicial")  # entrada expirada (ttl 0): toda leitura recarrega
    results = []
    first = threading.Thread(target=lambda: results.append(cache.get_or_load("lenta", 0.0, slow_reload)[0]))
    first.start()
    assert started.wait(5)
    cache.get_or_load("a", 60, lambda: "A")
    cache.get_or_load("b", 60, lambda: "B")  # lotado: evicta a entrada mais antiga que NÃO esteja em carga
    assert "lenta" in cache._slots and "lenta" in cache._entries  # a chave em carga sobreviveu
    second = threading.Thread(target=lambda: results.append(cache.get_or_load("lenta", 0.0, slow_reload)[0]))
    second.start()
    time.sleep(0.1)
    release.set()
    first.join(5)
    second.join(5)
    assert results == ["recarregado", "recarregado"]
    assert loads.count("slow") == 2  # ttl 0: cada leitura recarrega, mas nunca duas cargas simultâneas da mesma chave
    assert len(cache._entries) <= 2


def test_cache_recarga_expirada_concorrente_executa_uma_carga():
    cache = SingleFlightCache()
    cache.get_or_load("k", 1, lambda: "v0")
    cache._entries["k"].loaded_at -= 100  # expira
    calls = []

    def reload():
        calls.append(1)
        time.sleep(0.15)
        return "v1"

    out = []
    threads = [threading.Thread(target=lambda: out.append(cache.get_or_load("k", 1, reload)[0])) for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(calls) == 1 and out == ["v1"] * 8


def test_cache_clear_durante_carga_nao_regrava_valor_obsoleto():
    cache = SingleFlightCache()
    inside = threading.Event()
    proceed = threading.Event()

    def loader():
        inside.set()
        proceed.wait(5)
        return "antigo"

    out = []
    worker = threading.Thread(target=lambda: out.append(cache.get_or_load("k", 60, loader)[0]))
    worker.start()
    assert inside.wait(5)
    cache.clear()
    proceed.set()
    worker.join(5)
    assert out == ["antigo"]  # quem pediu recebe o que carregou...
    assert "k" not in cache._entries and "k" not in cache._slots  # ...mas o cache não guarda o valor invalidado


def test_cache_nao_acumula_travas_de_chaves_com_falha():
    cache = SingleFlightCache()
    for i in range(5):
        with pytest.raises(RuntimeError):
            cache.get_or_load(i, 60, lambda: (_ for _ in ()).throw(RuntimeError("falha")))
    assert not cache._slots
