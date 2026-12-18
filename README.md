# Super-AS-Stats

**Português** · [English](README.en.md)

[![Release](https://img.shields.io/github/v/release/thiagoe/super-as-stats)](https://github.com/thiagoe/super-as-stats/releases)
![NetFlow v9 | IPFIX](https://img.shields.io/badge/NetFlow%20v9-IPFIX-0e7c6b)
![Docker Compose](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)
![ClickHouse](https://img.shields.io/badge/ClickHouse-FFCC01?logo=clickhouse&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Vue 3](https://img.shields.io/badge/Vue%203-4FC08D?logo=vuedotjs&logoColor=white)

Super-AS-Stats é uma reescrita moderna do [AS-Stats](https://github.com/manuelkasper/AS-Stats): monitoramento de tráfego **por AS (Autonomous System)** a partir de NetFlow v9 / IPFIX exportado pelos roteadores de borda. Mostra quais redes mais trocam tráfego com você, por qual link (trânsito, IX, PNI), em IPv4 e IPv6, entrada e saída.

Roda em containers, guarda o tráfego no ClickHouse, a configuração no PostgreSQL e é administrado inteiramente pela web — sem arquivos de configuração para editar.

![Demonstração: tooltip com o tráfego por link e zoom por arraste no gráfico de um AS](docs/screenshots/demo.gif)

---

## Sumário

- [Telas](#telas)
- [Funcionalidades](#funcionalidades)
- [Comparado ao AS-Stats original](#comparado-ao-as-stats-original)
- [Arquitetura](#arquitetura)
- [Como funciona](#como-funciona)
- [Instalação](#instalação)
- [Primeiros passos](#primeiros-passos)
- [Configuração (variáveis de ambiente)](#configuração-variáveis-de-ambiente)
- [Usando a interface](#usando-a-interface)
- [API](#api)
- [Operação](#operação)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Licença e créditos](#licença-e-créditos)

---

## Telas

### Top AS

Os ASes com mais volume no período, ranqueados por bytes. Cada card traz o AS, o país, o volume total por protocolo e sentido, links para PeeringDB/HE/RIPEstat e os gráficos IPv4 e IPv6 empilhados por link — entrada para cima, saída para baixo. A barra lateral filtra os links considerados.

![Top AS: os ASes com mais tráfego nas últimas 24 horas, empilhados por link, IPv4 e IPv6](docs/screenshots/top-as.png)

### Tooltip

Passando o mouse sobre o gráfico, o tooltip mostra o tráfego de cada link naquele intervalo de 5 minutos, nos dois sentidos, e o total.

![Tooltip com o tráfego por link em um instante](docs/screenshots/tooltip.png)

### Zoom por arraste

Arraste sobre qualquer gráfico para ampliar o trecho selecionado. O sistema busca os dados de novo com resolução maior (por exemplo, de buckets de 30 min no período de 7 dias para 5 min no trecho ampliado). **Voltar** desfaz os zooms.

![Seleção de um trecho do gráfico para dar zoom](docs/screenshots/zoom.png)

### Período personalizado

Além de 24h, 7d, 30d e 90d, **Personalizado…** aceita início e fim exatos. O intervalo escolhido fica na URL e pode ser compartilhado.

![Seletor de período personalizado](docs/screenshots/range-picker.png)

### Ver AS

Histórico de um AS específico em blocos Diário, Semanal, Mensal e Anual, com a linha P95 de cada sentido e links de referência externos.

![Tela Ver AS com o histórico do AS15169](docs/screenshots/ver-as.png)

### Uso do link

Um painel por link monitorado mostrando quem mais usa aquele trânsito, IX ou PNI. Cada AS mantém a mesma cor em todos os painéis.

![Painel de um link com os Top 10 ASes em IPv4 e IPv6](docs/screenshots/uso-do-link.png)

---

## Funcionalidades

### Telas

| Tela | O que mostra |
|---|---|
| **Top AS** | Os N ASes (padrão 20) com mais volume no período, ranqueados por bytes. Um gráfico por AS, empilhado por link, IPv4 e IPv6 lado a lado. Clique abre o histórico do AS em nova aba. |
| **Ver AS** | Busca por número de AS. Mostra blocos **Diário, Semanal, Mensal e Anual** do AS, com links de referência (PeeringDB, HE BGP, RIPEstat, Qrator…). |
| **Uso do link** | Um painel por link monitorado com os Top 10 ASes empilhados, IPv4 e IPv6. Cada AS mantém a mesma cor em todos os painéis. |
| **Configuração** | (admin) Roteadores, links, listeners do coletor, usuários, parâmetros do sistema e trilha de auditoria. |

### Gráficos

- **Entrada para cima, saída para baixo**, com linha **P95** rotulada em cada sentido.
- Cada link tem uma **cor fixa** usada em todas as telas.
- **Tooltip** ao passar o mouse: valores por link/AS e total naquele instante.
- **Zoom por arraste**: arraste sobre qualquer gráfico para ampliar o trecho; os dados são buscados de novo com resolução maior. **Voltar** desfaz os zooms.
- **Períodos**: `24h`, `7d`, `30d`, `90d` ou **Personalizado…** (data/hora de início e fim).
- Resolução automática conforme o período (5 min até 24h; 30 min até 7d; 2 h até 30d; 6 h até 90d; 1 dia acima disso).
- Horários exibidos no **fuso local do navegador** (indicado ao lado da hora de atualização).

### Operação do dia a dia

- **Atualização automática** a cada 5 min (pausa quando a aba está em segundo plano), com indicação de "Atualizado às HH:MM".
- **Status da coleta** no topo: *Coleta OK*, *Dados atrasados* (nada gravado há mais de 20 min), *Lacunas* ou *Coletor parado*.
- **Estado na URL**: período, filtro de links e AS buscado ficam na URL — dá para recarregar, favoritar e compartilhar a visão exata.
- **Filtro de links** na tela Top AS (incluindo "só este link").
- **Exportação CSV** dos dados brutos de 5 minutos.

### Administração

- **Configuração versionada**: toda alteração de link cria uma nova versão (`valid_from`/`valid_to`); o tráfego histórico continua apontando para a versão vigente na época. Mudar a taxa de amostragem ou a cor não reescreve o passado.
- **Importação em massa** de links colando uma lista em texto (uma linha por link).
- **Exclusão segura**: desativar um link apenas fecha a versão; a remoção definitiva (com ou sem o tráfego) mostra antes uma prévia do que será apagado.
- **Usuários** com perfis `admin` e `leitura`; várias sessões simultâneas por usuário (vários navegadores/abas).
- **Auditoria** de todas as alterações de configuração (quem, quando, antes/depois).
- **Peer AS**: identifica por qual vizinho BGP o tráfego entrou/saiu (via next-hop + PeeringDB).

---

## Comparado ao AS-Stats original

| | AS-Stats original | Super-AS-Stats |
|---|---|---|
| Coleta | NetFlow v5/v8/v9 e sFlow (Perl) | NetFlow v9 e IPFIX (Python) — **sem sFlow** |
| Armazenamento | Um arquivo RRD por AS | ClickHouse: 5 min (90 dias), 1 h (180 dias), 1 dia (5 anos) |
| Gráficos | Imagens PNG geradas pelo rrdtool | Interativos no navegador: tooltip, zoom por arraste, período livre |
| Configuração | Arquivo `knownlinks` | Interface web, com histórico de versões e auditoria (importa `knownlinks`) |
| Acesso | Sem autenticação própria | Login com usuários administradores e somente leitura |
| Instalação | Manual (Perl, PHP, rrdtool, cron) | `docker compose up` |

---

## Arquitetura

```
 Roteadores ──NetFlow v9 / IPFIX (UDP)──▶ collector ──▶ ClickHouse ◀── backend (FastAPI) ◀── frontend (Vue, nginx)
                                             │                            │
                                             └────────▶ PostgreSQL ◀──────┘
                                              (lê config)        (config, usuários, auditoria)
```

| Container | Imagem / stack | Papel | Porta |
|---|---|---|---|
| `frontend` | Vue 3 + Vite + TypeScript, servido por nginx | Interface web; faz proxy de `/api` para o backend | `18080` |
| `backend` | Python 3 + FastAPI + SQLAlchemy 2 | API REST, autenticação, jobs em segundo plano | `18000` |
| `collector` | Python 3 (`netflow`) | Recebe UDP dos roteadores, agrega em janelas de 5 min, grava no ClickHouse | portas configuradas na web; `network_mode: host` |
| `clickhouse` | ClickHouse 24.8 | Séries temporais de tráfego | `127.0.0.1:8123` |
| `db` | PostgreSQL 16 + TimescaleDB | Configuração, usuários, sessões, auditoria, cache de nomes de AS | `127.0.0.1:5432` |

### Onde fica cada dado

**ClickHouse** (tráfego):

| Tabela | Conteúdo | Retenção |
|---|---|---|
| `traffic_5m` | bytes por link × AS × janela de 5 min, colunas `bytes_v4_in/out`, `bytes_v6_in/out` | 90 dias |
| `traffic_1h` | mesmo formato, agregado por hora | 180 dias |
| `traffic_1d` | mesmo formato, agregado por dia | 5 anos |
| `traffic_peer_5m` | tráfego por AS × peer AS (vizinho BGP) | 30 dias |

A retenção é feita pelo TTL nativo do ClickHouse. Todas as tabelas são `ReplacingMergeTree`: reinserir a mesma janela (ex.: após uma queda do coletor) substitui em vez de duplicar.

**PostgreSQL** (configuração): `router`, `monitored_link` (versionada), `collector_listener`, `user_account`, `user_session`, `system_setting`, `audit_log`, `as_info_cache`, `bgp_next_hop_peer`.

Dois papéis de banco: `as_stats_backend` (leitura e escrita) e `as_stats_collector` (somente leitura no PostgreSQL — o coletor só escreve no ClickHouse).

---

## Como funciona

### 1. Coleta

1. Os **listeners** (porta UDP + protocolo `netflow_v9` ou `ipfix`) são cadastrados na web. O coletor relê a configuração periodicamente e abre/fecha portas sem precisar reiniciar.
2. Cada fluxo recebido é associado a um **link monitorado** pela chave `IP do roteador + ifIndex + VLAN`. Fluxos sem link correspondente são ignorados.
3. O **sentido** (entrada/saída) vem da interface: `ifIndex` de entrada = tráfego de entrada; de saída = tráfego de saída. O **AS** é o de origem (entrada) ou de destino (saída), exportado pelo roteador.
4. Os bytes são multiplicados pela **taxa de amostragem** do link (separada para entrada e saída).
5. O coletor acumula em memória por janela de **5 minutos** e grava em lotes no ClickHouse. O estado parcial é salvo em disco (`COLLECTOR_STATE_FILE`) e recuperado após reinício.

O coletor usa `network_mode: host` para enxergar o IP real dos roteadores (a rede bridge do Docker trocaria o IP de origem).

### 2. Agregação

O job `traffic_rollup` (a cada 5 min) gera `traffic_1h` e `traffic_1d` a partir de `traffic_5m`, preenchendo dias faltantes e recalculando a janela recente. Consultas longas leem das tabelas agregadas, então um gráfico de 1 ano continua rápido.

### 3. Consulta

O backend escolhe a tabela e o tamanho do bucket pelo tamanho do período pedido, consulta o ClickHouse com `FINAL` (deduplicação) e devolve séries por link/AS. O frontend preenche os intervalos vazios com zero e desenha os gráficos em SVG.

### 4. Peer AS

Os roteadores normalmente não exportam o AS vizinho (campos 128/129), só o **next-hop BGP**. O coletor resolve o vizinho assim:

- **Links de trânsito** (um único vizinho): usa o `peer_asn` cadastrado no link.
- **Links de IX**: o job `peeringdb_sync` (diário) baixa do PeeringDB a relação *IP do participante → ASN* e preenche `bgp_next_hop_peer`. Entradas manuais (`source='manual'`) nunca são sobrescritas.

### Jobs em segundo plano (backend)

| Job | Intervalo | Função |
|---|---|---|
| `traffic_rollup` | 5 min | Gera as tabelas `traffic_1h` / `traffic_1d` |
| `bucket_gap_detector` | 5 min | Detecta janelas de 5 min sem dados por link (alimenta o status "Lacunas") |
| `as_info_refresh` | 1 h | Atualiza nomes e países dos ASes (`data/asinfo.txt` + RIPEstat) |
| `retention_sync` | 1 h | Registra a configuração de retenção |
| `peeringdb_sync` | 24 h | Atualiza o mapa next-hop → AS a partir do PeeringDB |

Todos rodam uma vez logo na inicialização.

---

## Instalação

### Requisitos

- Linux com Docker e Docker Compose v2
- Roteadores exportando **NetFlow v9** ou **IPFIX** com campos de AS (`SRC_AS`/`DST_AS` ou `bgpSourceAsNumber`/`bgpDestinationAsNumber`), `ifIndex` de entrada/saída e, para Peer AS, o next-hop BGP
- Portas UDP liberadas no firewall do servidor para os roteadores

### Passo a passo

```bash
git clone git@github.com:thiagoe/super-as-stats.git
cd super-as-stats

# 1. Senha inicial do administrador
mkdir -p .secrets
openssl rand -base64 18 > .secrets/bootstrap_admin_password.txt
chmod 600 .secrets/bootstrap_admin_password.txt

# 2. Variáveis de ambiente
cp .env.example .env
#    edite .env: troque TODAS as senhas e o JWT_SECRET_KEY
#    (gere um com: openssl rand -hex 32)

# 3. Subir
docker compose up -d --build

# 4. Conferir
docker compose ps
curl -s http://127.0.0.1:18000/health
```

### Primeiro acesso

Não existe senha padrão: o administrador é criado automaticamente na primeira vez que o backend sobe, com o usuário do `.env` e a senha do arquivo criado no passo 1.

1. **Descubra a senha** gerada no passo 1:
   ```bash
   cat .secrets/bootstrap_admin_password.txt
   ```
2. **Abra** `http://<servidor>:18080` no navegador.
3. **Entre** com:
   - **Usuário:** o valor de `BOOTSTRAP_ADMIN_USERNAME` no `.env` — `admin`, se você não alterou o exemplo
   - **Senha:** o conteúdo do arquivo acima
4. **Troque a senha** em Configuração → Usuários (menu do usuário, canto superior direito) — você será desconectado e entra de novo com a senha nova. Depois disso o arquivo de senha não é mais lido; você pode esvaziá-lo com `: > .secrets/bootstrap_admin_password.txt`, mas **não o apague** — o `docker compose` exige que ele exista.

Prefere escolher a senha em vez de gerar uma aleatória? No passo 1, use `echo 'sua-senha' > .secrets/bootstrap_admin_password.txt`.

**Como funciona:** o `docker-compose.yml` entrega o arquivo ao backend como *secret* (`/run/secrets/bootstrap_admin_password`). Ao iniciar, se **não existir nenhum administrador**, o backend cria um com `BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_EMAIL` e essa senha.

#### O login não funciona

| Situação | O que fazer |
|---|---|
| Usuário ou senha inválidos logo na primeira vez | Confira se `.env` tem `BOOTSTRAP_ADMIN_USERNAME` **e** `BOOTSTRAP_ADMIN_EMAIL` preenchidos e se o arquivo de senha não está vazio. Sem qualquer um deles o admin não é criado (sem mensagem de erro). Corrija e rode `docker compose restart backend` |
| Mudei o arquivo de senha e a senha não mudou | Esperado: o arquivo só é usado para **criar** o admin. Depois disso, troque pela tela de Usuários ou use o comando abaixo |
| `docker compose up` falha citando `bootstrap_admin_password` | O arquivo `.secrets/bootstrap_admin_password.txt` não existe; refaça o passo 1 |
| Esqueci a senha do admin | Rode o comando abaixo; ele pede a nova senha sem mostrá-la na tela |

```bash
docker compose exec backend python -c "
from getpass import getpass
from app.db.base import SessionLocal
from app.models.user import User
from app.core.security import hash_password
db = SessionLocal()
u = db.query(User).filter_by(username='admin').one()
u.password_hash = hash_password(getpass('Nova senha: '))
u.is_active = True
db.commit()
print('Senha alterada para', u.username)"
```

Troque `'admin'` pelo nome do usuário, se for outro.

> **Importante:** `CLICKHOUSE_PASSWORD` não pode ficar vazio — com senha vazia o ClickHouse desativa o acesso de rede do usuário `default` e backend/coletor não conectam.

> As senhas dos papéis `as_stats_backend` e `as_stats_collector` são definidas em `db/init/01-init.sql` e precisam bater com `BACKEND_DATABASE_URL` e `COLLECTOR_DATABASE_URL`. Esse script só roda na **primeira** criação do volume do banco.

### Atrás de proxy reverso (HTTPS)

Publique apenas a porta do frontend (`18080`); ele já encaminha `/api` ao backend. Com HTTPS, defina `SECURE_COOKIES=true`, inclua a URL pública em `CORS_ALLOWED_ORIGINS` e o IP do proxy em `TRUSTED_PROXY_IPS`.

---

## Primeiros passos

Depois de entrar como admin, em **Configuração** (menu do usuário, canto superior direito):

1. **Listeners** — cadastre a porta UDP e o protocolo que os roteadores vão usar (ex.: `9995` / `netflow_v9`, `4739` / `ipfix`).
2. **Roteadores** — cadastre cada roteador pelo IP de origem dos pacotes de flow.
3. **Links monitorados** — para cada interface monitorada: roteador, `ifIndex`, VLAN (opcional), tag, descrição, cor, taxa de amostragem de entrada/saída e, em links de trânsito, o `peer_asn` do vizinho.
   - Para cadastrar vários de uma vez, use **Importar** e cole uma linha por link separada por tabulação: `IP⇥ifindex[/VLAN]⇥tag⇥descrição⇥cor⇥amostragem`.
4. **Configure os roteadores** para exportar flows para `IP-do-servidor:porta`.
5. Em até 5–10 minutos o status no topo deve mostrar **Coleta OK** e os primeiros dados aparecem em **Top AS**.

Para descobrir o `ifIndex` de uma interface: `show snmp mib ifmib ifindex` (Cisco), `show interfaces <if> | match SNMP` (Juniper), `display interface <if>` (Huawei).

---

## Configuração (variáveis de ambiente)

Definidas em `.env` (veja `.env.example`).

### Geral / portas

| Variável | Padrão | Descrição |
|---|---|---|
| `HOST_FRONTEND_PORT` | `18080` | Porta publicada da interface web |
| `HOST_BACKEND_PORT` | `18000` | Porta publicada da API |
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | — | Banco e superusuário do PostgreSQL |
| `CLICKHOUSE_PASSWORD` | — | Senha do ClickHouse (**obrigatória, não vazia**) |

### Backend

| Variável | Padrão | Descrição |
|---|---|---|
| `BACKEND_DATABASE_URL` | — | `postgresql+psycopg://as_stats_backend:...@db:5432/as_stats` |
| `JWT_SECRET_KEY` | — | Segredo dos tokens (256 bits) |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Validade do token de acesso |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | `30` | Validade da sessão (cookie HTTP-only) |
| `CORS_ALLOWED_ORIGINS` | — | Origens permitidas, separadas por vírgula |
| `TRUSTED_PROXY_IPS` | `127.0.0.1` | Proxies confiáveis (para IP real na auditoria) |
| `SECURE_COOKIES` | `false` | `true` quando servido por HTTPS |
| `BOOTSTRAP_ADMIN_USERNAME` / `_EMAIL` / `_PASSWORD_FILE` | — | Admin criado na primeira inicialização |

### Coletor

| Variável | Padrão | Descrição |
|---|---|---|
| `COLLECTOR_DATABASE_URL` | — | Conexão somente leitura (usa `127.0.0.1`, pois o coletor está na rede do host) |
| `CONFIG_POLL_INTERVAL_SECONDS` | `30` | Intervalo para reler listeners e links |
| `BUCKET_INTERVAL_MINUTES` | `5` | Tamanho da janela de agregação |
| `COLLECTOR_STATE_FILE` | `/var/lib/as-stats/collector-state.json` | Estado parcial para recuperação após queda |
| `QUEUE_MAXSIZE` | `10000` | Fila de pacotes entre recepção e parsing |
| `FLUSH_BATCH_SIZE` | `5000` | Linhas por inserção no ClickHouse |
| `GRACEFUL_SHUTDOWN_TIMEOUT_SECONDS` | `30` | Tempo para gravar o que está em memória ao parar |
| `COLLECTOR_HEALTH_PORT` | `8080` | Porta HTTP de `/health` e `/metrics` do coletor |

### Parâmetros na web (Configuração → Retenção e sistema)

Retenção do tráfego em dias (padrão 90; a retenção efetiva é aplicada pelo TTL do ClickHouse). Alterações ficam registradas com histórico. Outros parâmetros internos (`peer_collection_enabled`, `peer_history_retention_days`) ficam em `system_setting`.

---

## Usando a interface

- **Top AS** — escolha o período e quais links considerar. Cada card mostra o AS, país, volume total e os gráficos IPv4/IPv6. Com a barra lateral fechada, a legenda de cores dos links aparece acima dos gráficos.
- **Ver AS** — digite o número do AS (com ou sem "AS") e **Buscar**. Arrastar sobre um gráfico abre um bloco **Intervalo selecionado** no topo, que pode ser fechado.
- **Uso do link** — visão por link: quem mais usa cada trânsito/IX.
- **Zoom** — arraste horizontalmente sobre o gráfico (mínimo 30 min). Um clique simples continua sendo clique.
- **Personalizado…** — escolha início e fim exatos; o intervalo vai para a URL (`?from=2026-12-17T20:00&to=2026-12-18T02:00`, hora local).
- **Atualizar** — botão ao lado da hora da última atualização; a caixa *auto 5 min* liga/desliga a atualização automática (lembrada por tela).

Perfil **leitura** vê todas as telas de tráfego; apenas **admin** acessa a Configuração.

---

## API

Documentação interativa (OpenAPI) em `http://<servidor>:18000/docs`. Todas as rotas exigem `Authorization: Bearer <token>`, exceto login e health.

### Autenticação

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/api/auth/login` | Usuário e senha → token de acesso + cookie de sessão |
| `POST` | `/api/auth/refresh` | Renova o token pelo cookie |
| `POST` | `/api/auth/logout` | Encerra apenas a sessão atual |
| `GET` | `/api/auth/me` | Usuário logado |

### Tráfego

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/api/traffic/links` | Links ativos com cor, tag e descrição |
| `GET` | `/api/traffic/top-as?from=&to=&link_ids=&limit=` | Top N ASes (até 100) com séries por link |
| `GET` | `/api/traffic/as-history?asn=&from=&to=&link_ids=` | Séries por link de um AS |
| `GET` | `/api/traffic/link-usage?from=&to=&link_ids=&limit=` | Top N ASes (até 50) por link |
| `GET` | `/api/traffic/export?from=&to=&link_ids=&asn=` | CSV com linhas brutas de 5 min (até 100 mil) |

`from`/`to` em ISO 8601. Os horários de `bucket_start` nas respostas estão em **UTC sem indicação de fuso** — trate-os como UTC.

### Configuração (admin)

`/api/routers`, `/api/links` (inclui `/import`, `/{id}/versions`, `/{id}/delete-preview`, `/{id}/purge`), `/api/collector/listeners`, `/api/users` (inclui `/{id}/reset-password`), `/api/settings` (inclui `/history`), `/api/audit`.

### Saúde

| Rota | Descrição |
|---|---|
| `GET /health` | Backend no ar |
| `GET /ready` | Backend pronto para receber requisições |
| `GET /health/collector` | Status do coletor, último bucket gravado, links ativos |
| `GET /health/gaps` | Links com lacunas de dados na última hora |

---

## Operação

### Comandos úteis

```bash
docker compose ps                         # estado dos containers
docker compose logs -f collector          # pacotes recebidos, templates, erros de parsing
docker compose logs -f backend            # API e jobs
docker compose up -d --build frontend     # publicar alteração no frontend
docker compose up -d --build backend      # publicar alteração no backend
curl -s http://127.0.0.1:8080/metrics     # métricas do coletor (rede do host)
```

### Backup

```bash
# Configuração (PostgreSQL)
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -Fc as_stats > backup-pg.dump

# Tráfego (ClickHouse), uma tabela por arquivo
for t in traffic_5m traffic_1h traffic_1d traffic_peer_5m; do
  docker compose exec -T clickhouse clickhouse-client --password "$CLICKHOUSE_PASSWORD" \
    -q "SELECT * FROM as_stats.$t FORMAT Native" | zstd > "$t.native.zst"
done
```

Guarde também `.env` e `.secrets/`. Restauração: `pg_restore` no banco recém-criado e `INSERT INTO ... FORMAT Native` no ClickHouse.

### Problemas comuns

| Sintoma | Causa provável |
|---|---|
| Status **Coletor parado** | Container `collector` caído ou `COLLECTOR_HEALTH_PORT` diferente entre coletor e backend |
| Coleta OK mas um link sem dados | IP do roteador, `ifIndex` ou VLAN não batem com o flow; confira nos logs do coletor |
| Volumes muito baixos/altos | Taxa de amostragem do link errada (o roteador amostra 1:N e o link está com 1) |
| Logs com *template not recognized* | Normal nos primeiros minutos: o roteador ainda não reenviou o template v9/IPFIX |
| Backend não conecta no ClickHouse | `CLICKHOUSE_PASSWORD` vazio ou diferente entre os serviços |
| Peer AS desconhecido em IX | Next-hop ainda não está no PeeringDB; cadastre manualmente em `bgp_next_hop_peer` |

---

## Estrutura do repositório

```
frontend/         Vue 3 + Vite + TypeScript + Pinia; gráficos em SVG próprio
  src/views/        Top AS, Ver AS, Uso do link, Configuração, Login
  src/components/   TrafficChart, RangePicker, RefreshStatus, CollectorStatus, config/*
  src/composables/  chartUtils (modelo e desenho dos gráficos), timeRange, autoRefresh
backend/          FastAPI
  app/api/          rotas (auth, traffic, links, routers, users, settings, audit…)
  app/jobs/         jobs em segundo plano
  app/models/       SQLAlchemy
  app/db/           conexões, setup do PostgreSQL e ClickHouse
collector/        receptor NetFlow v9 / IPFIX
db/init/          SQL inicial do PostgreSQL (papéis, permissões)
db/clickhouse/    SQL inicial do ClickHouse
scripts/          utilitários de desenvolvimento
data/             asinfo.txt (nomes e países dos ASes)
docker-compose.yml
```

---

## Licença e créditos

Baseado no [AS-Stats](https://github.com/manuelkasper/AS-Stats) de Manuel Kasper, distribuído sob licença BSD — veja [`LICENSE-AS-Stats.txt`](LICENSE-AS-Stats.txt).

Nomes e países de AS: `data/asinfo.txt`, complementado pelo RIPEstat. Dados de peering: [PeeringDB](https://www.peeringdb.com/).
