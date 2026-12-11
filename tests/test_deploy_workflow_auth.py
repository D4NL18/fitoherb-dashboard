"""B1: o deploy não pode ligar a sessão do hub sem o JWKS de produção no ar (ADR-012)."""
from pathlib import Path

import yaml

WORKFLOW = Path(".github/workflows/deploy-cloud-run.yml")


def _deploy_job():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["build-and-deploy"]


def test_auth_mode_padrao_do_deploy_e_basic_ate_o_corte():
    env = _deploy_job()["env"]
    assert env["AUTH_MODE"] == "${{ vars.AUTH_MODE || 'basic' }}"
    assert env["AUTH_JWKS_URL"].endswith("'https://api.fitoherb.com.br/.well-known/jwks.json' }}")


def test_gate_do_jwks_roda_antes_do_build_e_do_deploy():
    names = [step.get("name", "") for step in _deploy_job()["steps"]]
    gate = next(i for i, name in enumerate(names) if name.startswith("Verificar JWKS do hub"))
    assert gate < next(i for i, name in enumerate(names) if name.startswith("Build e Push"))
    assert gate < next(i for i, name in enumerate(names) if name.startswith("Deploy no Google Cloud Run"))
    script = _deploy_job()["steps"][gate]["run"]
    assert '!= "basic"' in script  # qualquer modo que não seja basic é hub no app (falha fechada)
    assert "--proto '=https'" in script and "200" in script and "exit 1" in script and "keys" in script


def test_deploy_envia_as_variaveis_do_hub():
    deploy = next(s for s in _deploy_job()["steps"] if s.get("name", "").startswith("Deploy no Google Cloud Run"))
    for var in ("AUTH_MODE", "AUTH_JWKS_URL", "AUTH_ISSUER", "AUTH_COOKIE_NAME", "AUTH_LOGIN_URL", "AUTH_HUB_URL", "PUBLIC_BASE_URL"):
        assert f"{var}=${{{var}}}" in deploy["run"], var
