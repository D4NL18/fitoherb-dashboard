# Migração para `fitoherb-dashboard` (10/12/2026)

Situação de partida:
- O repositório já foi renomeado para `D4NL18/fitoherb-dashboard`. A variável `CLOUD_RUN_SERVICE` vale `fitoherb-dashboard`.
- O serviço `fitoherb-dashboard` (us-central1, público) já existe, com a mesma imagem de `fitoherb-sales`.
- O mapeamento `dashboard.fitoherb.com.br` → `fitoherb-dashboard` já foi criado no Cloud Run e aguarda o DNS.

Todos os comandos usam o projeto `fitoherb`, a região `us-central1` e a conta de serviço de runtime `973619276831-compute@developer.gserviceaccount.com`.

## 1. Antes de mesclar o PR (o merge na `main` dispara o deploy)

### 1.1 Segredo do pseudônimo (LGPD)
Sem este segredo, o `gcloud run deploy` falha.

```bash
openssl rand -base64 48 | gcloud secrets create fitoherb-dashboard-pseudonym-key --data-file=- --project fitoherb
gcloud secrets add-iam-policy-binding fitoherb-dashboard-pseudonym-key --project fitoherb \
  --member=serviceAccount:973619276831-compute@developer.gserviceaccount.com --role=roles/secretmanager.secretAccessor
```

### 1.2 Bucket das metas mensais
Sem o bucket, salvar uma meta em produção responde DSH-005.

```bash
gcloud storage buckets create gs://fitoherb-dashboard-metas --project fitoherb --location us-central1 --uniform-bucket-level-access
gcloud storage buckets add-iam-policy-binding gs://fitoherb-dashboard-metas \
  --member=serviceAccount:973619276831-compute@developer.gserviceaccount.com --role=roles/storage.objectAdmin
gh variable set DASHBOARD_GCS_BUCKET --body fitoherb-dashboard-metas --repo D4NL18/fitoherb-dashboard
```

## 2. Registro.br: criar `dashboard.fitoherb.com.br`
1. Entre em https://registro.br, abra o domínio **fitoherb.com.br** e depois **DNS → Editar zona**.
2. Em **Nova entrada**, preencha:
   - Tipo: `CNAME`
   - Nome: `dashboard`
   - Dados: `ghs.googlehosted.com.`
3. Salve. A propagação costuma levar de 15 a 60 minutos.
4. O certificado HTTPS é emitido sozinho depois que o DNS propaga. Para acompanhar:
   ```bash
   gcloud beta run domain-mappings describe --domain dashboard.fitoherb.com.br --region us-central1 --format="value(status.conditions)"
   ```
   Espere todas as condições ficarem `True`.

## 3. Mesclar o PR e validar
1. Faça o merge do PR na `main`. O workflow publica em `fitoherb-dashboard`.
2. Abra https://dashboard.fitoherb.com.br, faça login e confira:
   - o Relatório do Dia;
   - a troca entre Dia, Semana, Mês e Ano;
   - salvar uma meta.

## 4. Keep-alive
No repositório `gcp-keepalive-dispatcher` (serviço `ping-dispatcher`), troque o alvo:
- de: `https://fitoherb-sales-nkrtrtj5hq-uc.a.run.app/api/v1/pricing/health`
- para: `https://dashboard.fitoherb.com.br/api/v1/pricing/health`

## 5. Derrubar o antigo (só depois que o passo 3 estiver ok)
```bash
gcloud beta run domain-mappings delete --domain sales.fitoherb.com.br --region us-central1 --project fitoherb
gcloud run services delete fitoherb-sales --region us-central1 --project fitoherb
```
- No Registro.br, em **DNS → Editar zona**, apague a entrada `CNAME sales → ghs.googlehosted.com.`
- Opcional (FinOps): apague as imagens antigas em `us-central1-docker.pkg.dev/fitoherb/fitoherb-repo/fitoherb-sales`:
  ```bash
  gcloud artifacts docker images delete us-central1-docker.pkg.dev/fitoherb/fitoherb-repo/fitoherb-sales --delete-tags
  ```

## 6. Outros clones do repositório
```bash
git remote set-url origin https://github.com/D4NL18/fitoherb-dashboard.git
```
