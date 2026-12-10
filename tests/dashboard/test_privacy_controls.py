"""Controles de privacidade (LGPD): busca de clientes fora da URL (CD-1), `no-store` também em erros (OBS-3),
nenhum termo buscado nos logs (C-2/C-3) e chave de ranking de vendedores pseudonimizada (OBS-2)."""
import logging
import re
from pathlib import Path

import pytest

from src.modules.dashboard.domain.exceptions import DatabaseUnavailableError, QueryTimeoutError
from src.modules.dashboard.service.pseudonym import pseudonymize, pseudonymize_seller

BASE = "/api/v1/dashboard"
SEARCH = f"{BASE}/abc/customers/search"
SECRET_TERM = "MARIA APARECIDA SECRETA"
ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "Dockerfile"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-cloud-run.yml"
ENV_EXAMPLE = ROOT / ".env.example"
HEX_16 = re.compile(r"^[0-9a-f]{16}$")


def _body(**overrides):
    return {"period": "MES", "date": "2026-12-09", "q": "Cliente 1", **overrides}


# ------------------------------------------------------------------ CD-1: busca de clientes fora da URL
def test_get_abc_clientes_com_q_e_recusado_dsh_001_sem_ecoar_o_termo(client):
    r = client.get(f"{BASE}/abc/customers", params={"q": SECRET_TERM})
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "DSH-001" and body["fields"] == ["q"]
    assert "SECRETA" not in r.text
    assert r.headers["cache-control"] == "no-store"


def test_get_abc_produtos_continua_aceitando_q(client):
    r = client.get(f"{BASE}/abc/products", params={"q": "produto 5"})
    assert r.status_code == 200 and r.json()["data"]["items"]


def test_post_busca_de_clientes_devolve_mesma_resposta_do_get_com_no_store(client):
    r = client.post(SEARCH, json=_body(q="Cliente 1", limit=5))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert set(body) == {"data", "meta"}
    items = body["data"]["items"]
    assert items and all("cliente 1" in i["name"].lower() for i in items) and len(items) <= 5
    assert all(HEX_16.match(i["code"]) for i in items) and "900001" not in r.text
    assert set(body["data"]["counts"]) == {"A", "B", "C"} and body["data"]["total"] == 30  # independem de q
    assert body["meta"]["limit"] == 5 and body["meta"]["page"] == 1 and body["meta"]["totalItems"] == 11  # Cliente 1, 10..19
    assert body["meta"]["reference"]["period"] == "MES"
    unfiltered = client.get(f"{BASE}/abc/customers?period=MES&date=2026-12-09&limit=30").json()["data"]["items"]
    by_code = {i["code"]: i for i in unfiltered}
    assert all(by_code[i["code"]] == i for i in items)  # mesmas linhas e mesmo pseudônimo do GET


def test_post_busca_com_filtro_de_classe_e_paginacao(client):
    first = client.post(SEARCH, json=_body(q="cliente", cls="A", limit=3, offset=0)).json()
    second = client.post(SEARCH, json=_body(q="cliente", cls="A", limit=3, offset=3)).json()
    assert all(i["cls"] == "A" for i in first["data"]["items"] + second["data"]["items"])
    assert first["meta"]["page"] == 1 and second["meta"]["page"] == 2
    assert not {i["rank"] for i in first["data"]["items"]} & {i["rank"] for i in second["data"]["items"]}


def test_post_busca_usa_padroes_de_periodo_e_data(client):
    r = client.post(SEARCH, json={"q": "Cliente"})
    assert r.status_code == 200 and r.json()["meta"]["reference"]["period"] == "MES"


@pytest.mark.parametrize("payload,field", [
    ({"period": "MES"}, "q"),
    ({"q": "a"}, "q"),
    ({"q": "x" * 61}, "q"),
    ({"q": "   "}, "q"),
    ({"q": "Cliente", "limit": 201}, "limit"),
    ({"q": "Cliente", "limit": 0}, "limit"),
    ({"q": "Cliente", "offset": -1}, "offset"),
    ({"q": "Cliente", "cls": "D"}, "cls"),
    ({"q": "Cliente", "period": "QUINZENA"}, "period"),
    ({"q": "Cliente", "date": "ontem"}, "date"),
    ({"q": "Cliente", "cnpj": "00.000.000/0001-00"}, "cnpj"),
])
def test_post_busca_validacoes_dsh_001_sem_ecoar_valores(client, payload, field):
    r = client.post(SEARCH, json=payload)
    assert r.status_code == 400 and r.json()["code"] == "DSH-001" and field in r.json()["fields"]
    assert "00.000.000" not in r.text and r.headers["cache-control"] == "no-store"


def test_post_busca_com_data_futura_ou_antiga_dsh_001(client):
    for day in ("2099-01-01", "2025-01-06"):
        r = client.post(SEARCH, json=_body(date=day))
        assert r.status_code == 400 and r.json()["code"] == "DSH-001"


def test_post_busca_corpo_nao_json_dsh_001(client):
    r = client.post(SEARCH, content="não é json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and r.json()["code"] == "DSH-001" and "não é json" not in r.text


# ------------------------------------------------------------------ C-2/C-3: nenhum log carrega o termo buscado
def test_termo_buscado_nao_aparece_em_nenhum_log(client, caplog):
    caplog.set_level(logging.DEBUG)  # raiz
    for name in ("uvicorn.access", "uvicorn.error", "src.modules.dashboard", "src.modules.dashboard.api.error_handlers"):
        logging.getLogger(name).setLevel(logging.DEBUG)
    client.post(SEARCH, json=_body(q=SECRET_TERM))
    client.post(SEARCH, json=_body(q=SECRET_TERM + "x" * 60))  # inválido (> 60): caminho de erro
    client.get(f"{BASE}/abc/customers", params={"q": SECRET_TERM})  # recusado
    client.get(f"{BASE}/abc/customers?limit=3")
    assert caplog.records, "o teste precisa observar ao menos um log (o 400 do GET gera aviso de rota)"
    forbidden = (SECRET_TERM, "SECRETA", SECRET_TERM.lower(), "MARIA")
    server_records = [r for r in caplog.records if not r.name.startswith(("httpx", "httpcore"))]  # httpx = log do cliente de teste
    assert server_records
    for record in server_records:
        text = f"{record.getMessage()} {record.args} {record.exc_text}".upper()
        assert not any(term.upper() in text for term in forbidden), (record.name, record.getMessage())
    assert not [r for r in server_records if r.name == "uvicorn.access"]


def test_logs_do_modulo_nao_carregam_nomes_de_clientes_nem_codigos(client, caplog):
    caplog.set_level(logging.DEBUG)
    client.get(f"{BASE}/abc/customers?limit=30")
    client.get(f"{BASE}/today")
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "Cliente 1 LTDA" not in text and "900001" not in text and "VENDEDOR" not in text


def test_dockerfile_desliga_o_access_log_do_uvicorn():
    cmd_lines = [line for line in DOCKERFILE.read_text(encoding="utf-8").splitlines() if line.startswith("CMD")]
    assert len(cmd_lines) == 1 and "uvicorn" in cmd_lines[0] and "--no-access-log" in cmd_lines[0]


# ------------------------------------------------------------------ CD-2: chave de pseudônimo via Secret Manager
def test_deploy_injeta_a_chave_de_pseudonimo_pelo_secret_manager_e_nao_por_env_var():
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    secrets_line = next(line for line in lines if line.strip().startswith("--set-secrets"))
    env_vars_line = next(line for line in lines if line.strip().startswith("--set-env-vars"))
    assert "DASHBOARD_PSEUDONYM_KEY=" in secrets_line and ":latest" in secrets_line
    assert "DASHBOARD_PSEUDONYM_KEY" not in env_vars_line  # nunca em texto no deploy nem nos secrets do GitHub


def test_env_example_lista_chave_e_bucket_do_dashboard_vazios():
    entries = dict(
        line.split("=", 1) for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines() if "=" in line and not line.startswith("#")
    )
    assert entries["DASHBOARD_PSEUDONYM_KEY"] == "" and entries["DASHBOARD_GCS_BUCKET"] == ""


# ------------------------------------------------------------------ OBS-3: no-store também nas respostas de erro
@pytest.mark.parametrize("error,status", [(DatabaseUnavailableError(), 503), (QueryTimeoutError(), 504)])
def test_no_store_em_erros_de_today_e_abc_clientes(repo, make_client, error, status):
    repo.fail_with = error
    client, _ = make_client(repo)
    responses = [
        client.get(f"{BASE}/today"),
        client.get(f"{BASE}/abc/customers"),
        client.post(SEARCH, json=_body()),
    ]
    for r in responses:
        assert r.status_code == status and r.headers["cache-control"] == "no-store"
    assert client.get(f"{BASE}/abc/products").headers.get("cache-control") != "no-store"
    assert client.get(f"{BASE}/overview").headers.get("cache-control") != "no-store"


def test_no_store_em_erro_de_validacao_de_abc_clientes(client):
    r = client.get(f"{BASE}/abc/customers?limit=999")
    assert r.status_code == 400 and r.headers["cache-control"] == "no-store"
    assert client.get(f"{BASE}/abc/products?limit=999").headers.get("cache-control") != "no-store"


# ------------------------------------------------------------------ OBS-2: chave do ranking de vendedores
def test_ranking_de_vendedores_expoe_pseudonimo_e_fornecedores_mantem_o_nome(client):
    sellers = client.get(f"{BASE}/rankings?dimension=SELLER&date=2026-12-09").json()["data"]["items"]
    keys = [i["key"] for i in sellers]
    assert all(HEX_16.match(k) for k in keys) and len(set(keys)) == 3
    assert keys[0] == pseudonymize_seller("1") and keys[0] != pseudonymize("1")  # prefixo "seller:" separa os domínios
    assert not {"1", "2", "3"} & set(keys)
    suppliers = client.get(f"{BASE}/rankings?dimension=SUPPLIER&date=2026-12-09").json()["data"]["items"]
    assert [i["key"] for i in suppliers] == ["LAB X", "LAB Y"]


def test_variacao_anual_do_ranking_continua_pareando_pela_chave_crua(client):
    items = client.get(f"{BASE}/rankings?dimension=SELLER&date=2026-12-09").json()["data"]["items"]
    assert all(i["lastYearDeltaPct"] == 0.0 for i in items)
