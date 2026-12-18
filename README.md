# Super-AS-Stats

**English** · [Português](README.pt-BR.md)

[![Release](https://img.shields.io/github/v/release/thiagoe/super-as-stats)](https://github.com/thiagoe/super-as-stats/releases)
![NetFlow v9 | IPFIX](https://img.shields.io/badge/NetFlow%20v9-IPFIX-0e7c6b)
![Docker Compose](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)
![ClickHouse](https://img.shields.io/badge/ClickHouse-FFCC01?logo=clickhouse&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Vue 3](https://img.shields.io/badge/Vue%203-4FC08D?logo=vuedotjs&logoColor=white)

Super-AS-Stats is a modern rewrite of [AS-Stats](https://github.com/manuelkasper/AS-Stats): **per-AS (Autonomous System) traffic monitoring** built from NetFlow v9 / IPFIX exported by edge routers. It shows which networks exchange the most traffic with you, over which link (transit, IX, PNI), for IPv4 and IPv6, inbound and outbound.

It runs in containers, stores traffic in ClickHouse and configuration in PostgreSQL, and is managed entirely from the web UI — no configuration files to edit.

> The user interface is in Brazilian Portuguese. Screen and button names below are given as they appear in the UI, with an English translation in parentheses where helpful.

![Demo: tooltip with per-link traffic and drag-to-zoom on an AS chart](docs/screenshots/demo.gif)

---

## Contents

- [Screens](#screens)
- [Features](#features)
- [Compared to the original AS-Stats](#compared-to-the-original-as-stats)
- [Architecture](#architecture)
- [How it works](#how-it-works)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Configuration (environment variables)](#configuration-environment-variables)
- [Using the interface](#using-the-interface)
- [API](#api)
- [Operations](#operations)
- [Repository layout](#repository-layout)
- [License and credits](#license-and-credits)

---

## Screens

### Top AS

The ASes with the most traffic in the selected period, ranked by bytes. Each card shows the AS, its country, total volume per protocol and direction, links to PeeringDB/HE/RIPEstat, and IPv4 and IPv6 charts stacked by link — inbound up, outbound down. The sidebar filters which links are included.

![Top AS: the ASes with the most traffic in the last 24 hours, stacked by link, IPv4 and IPv6](docs/screenshots/top-as.png)

### Tooltip

Hovering over a chart shows each link's traffic for that 5-minute interval, in both directions, plus the total.

![Tooltip with per-link traffic at one point in time](docs/screenshots/tooltip.png)

### Drag to zoom

Drag across any chart to zoom into the selected span. Data is fetched again at a finer resolution (for example, from 30-minute buckets over 7 days to 5-minute buckets in the zoomed span). **Voltar** (Back) undoes the zooms.

![Selecting a span of the chart to zoom into](docs/screenshots/zoom.png)

### Custom range

Besides 24h, 7d, 30d and 90d, **Personalizado…** (Custom…) accepts an exact start and end. The chosen range is kept in the URL and can be shared.

![Custom range picker](docs/screenshots/range-picker.png)

### Ver AS (View AS)

History of a single AS in Daily, Weekly, Monthly and Yearly blocks, with the P95 line for each direction and external reference links.

![Ver AS screen showing the history of AS15169](docs/screenshots/ver-as.png)

### Uso do link (Link usage)

One panel per monitored link showing who uses that transit, IX or PNI the most. Each AS keeps the same color across all panels.

![A link panel with the Top 10 ASes for IPv4 and IPv6](docs/screenshots/uso-do-link.png)

---

## Features

### Screens

| Screen | What it shows |
|---|---|
| **Top AS** | The top N ASes (default 20) by volume in the period, ranked by bytes. One chart per AS, stacked by link, IPv4 and IPv6 side by side. Clicking opens the AS history in a new tab. |
| **Ver AS** (View AS) | Search by AS number. Shows **Daily, Weekly, Monthly and Yearly** blocks for the AS, with reference links (PeeringDB, HE BGP, RIPEstat, Qrator…). |
| **Uso do link** (Link usage) | One panel per monitored link with the Top 10 ASes stacked, IPv4 and IPv6. Each AS keeps the same color in every panel. |
| **Configuração** (Settings) | (admin) Routers, links, collector listeners, users, system parameters and audit trail. |

### Charts

- **Inbound up, outbound down**, with a labelled **P95** line for each direction.
- Each link has a **fixed color** used on every screen.
- **Tooltip** on hover: values per link/AS and the total at that moment.
- **Drag to zoom**: drag across any chart to zoom in; data is re-fetched at a finer resolution. **Voltar** (Back) undoes the zooms.
- **Ranges**: `24h`, `7d`, `30d`, `90d` or **Personalizado…** (Custom…, start and end date/time).
- Automatic resolution by range (5 min up to 24h; 30 min up to 7d; 2 h up to 30d; 6 h up to 90d; 1 day beyond that).
- Times shown in the **browser's local time zone** (shown next to the last-update time).

### Day-to-day operation

- **Auto refresh** every 5 min (paused while the tab is in the background), showing "Atualizado às HH:MM" (Updated at).
- **Collection status** at the top: *Coleta OK* (OK), *Dados atrasados* (data delayed — nothing written for more than 20 min), *Lacunas* (gaps) or *Coletor parado* (collector down).
- **State in the URL**: range, link filter and searched AS live in the URL — reload, bookmark and share the exact view.
- **Link filter** on the Top AS screen (including "only this link").
- **CSV export** of the raw 5-minute data.

### Administration

- **Versioned configuration**: every link change creates a new version (`valid_from`/`valid_to`); historical traffic keeps pointing to the version active at the time. Changing the sampling rate or color does not rewrite the past.
- **Bulk import** of links by pasting a text list (one line per link).
- **Safe deletion**: disabling a link only closes its version; permanent removal (with or without its traffic) first shows a preview of what will be deleted.
- **Users** with `admin` and `leitura` (read-only) roles; several concurrent sessions per user (multiple browsers/tabs).
- **Audit log** of every configuration change (who, when, before/after).
- **Peer AS**: identifies which BGP neighbour the traffic came in from / went out to (via next-hop + PeeringDB).

---

## Compared to the original AS-Stats

| | Original AS-Stats | Super-AS-Stats |
|---|---|---|
| Collection | NetFlow v5/v8/v9 and sFlow (Perl) | NetFlow v9 and IPFIX (Python) — **no sFlow** |
| Storage | One RRD file per AS | ClickHouse: 5 min (90 days), 1 h (180 days), 1 day (5 years) |
| Charts | PNG images rendered by rrdtool | Interactive in the browser: tooltip, drag-to-zoom, custom range |
| Configuration | `knownlinks` file | Web UI, with version history and audit log (imports `knownlinks`) |
| Access | No built-in authentication | Login with admin and read-only users |
| Installation | Manual (Perl, PHP, rrdtool, cron) | `docker compose up` |

---

## Architecture

```
 Routers ──NetFlow v9 / IPFIX (UDP)──▶ collector ──▶ ClickHouse ◀── backend (FastAPI) ◀── frontend (Vue, nginx)
                                          │                            │
                                          └────────▶ PostgreSQL ◀──────┘
                                         (reads config)      (config, users, audit)
```

| Container | Image / stack | Role | Port |
|---|---|---|---|
| `frontend` | Vue 3 + Vite + TypeScript, served by nginx | Web UI; proxies `/api` to the backend | `18080` |
| `backend` | Python 3 + FastAPI + SQLAlchemy 2 | REST API, authentication, background jobs | `18000` |
| `collector` | Python 3 (`netflow`) | Receives UDP from routers, aggregates into 5-min windows, writes to ClickHouse | ports configured in the UI; `network_mode: host` |
| `clickhouse` | ClickHouse 24.8 | Traffic time series | `127.0.0.1:8123` |
| `db` | PostgreSQL 16 + TimescaleDB | Configuration, users, sessions, audit, AS name cache | `127.0.0.1:5432` |

### Where data lives

**ClickHouse** (traffic):

| Table | Contents | Retention |
|---|---|---|
| `traffic_5m` | bytes per link × AS × 5-min window, columns `bytes_v4_in/out`, `bytes_v6_in/out` | 90 days |
| `traffic_1h` | same layout, aggregated per hour | 180 days |
| `traffic_1d` | same layout, aggregated per day | 5 years |
| `traffic_peer_5m` | traffic per AS × peer AS (BGP neighbour) | 30 days |

Retention uses ClickHouse's native TTL. All tables are `ReplacingMergeTree`: re-inserting the same window (e.g. after a collector crash) replaces rows instead of duplicating them.

**PostgreSQL** (configuration): `router`, `monitored_link` (versioned), `collector_listener`, `user_account`, `user_session`, `system_setting`, `audit_log`, `as_info_cache`, `bgp_next_hop_peer`.

Two database roles: `as_stats_backend` (read/write) and `as_stats_collector` (read-only on PostgreSQL — the collector only writes to ClickHouse).

---

## How it works

### 1. Collection

1. **Listeners** (UDP port + protocol `netflow_v9` or `ipfix`) are configured in the UI. The collector re-reads its configuration periodically and opens/closes ports without a restart.
2. Each received flow is matched to a **monitored link** by the key `router IP + ifIndex + VLAN`. Flows with no matching link are ignored.
3. **Direction** (in/out) comes from the interface: input `ifIndex` = inbound traffic; output = outbound. The **AS** is the source AS (inbound) or destination AS (outbound), as exported by the router.
4. Bytes are multiplied by the link's **sampling rate** (separate for inbound and outbound).
5. The collector accumulates in memory per **5-minute** window and writes to ClickHouse in batches. Partial state is saved to disk (`COLLECTOR_STATE_FILE`) and recovered after a restart.

The collector uses `network_mode: host` so it sees the routers' real IP addresses (Docker's bridge network would rewrite the source IP).

### 2. Aggregation

The `traffic_rollup` job (every 5 min) builds `traffic_1h` and `traffic_1d` from `traffic_5m`, backfilling missing days and recomputing the recent window. Long ranges read from the aggregated tables, so a one-year chart stays fast.

### 3. Querying

The backend picks the table and bucket size from the requested range, queries ClickHouse with `FINAL` (deduplication) and returns series per link/AS. The frontend zero-fills empty intervals and draws the charts as SVG.

### 4. Peer AS

Routers usually do not export the neighbour AS (fields 128/129), only the **BGP next-hop**. The collector resolves the neighbour as follows:

- **Transit links** (single neighbour): uses the `peer_asn` configured on the link.
- **IX links**: the `peeringdb_sync` job (daily) downloads the *participant IP → ASN* mapping from PeeringDB into `bgp_next_hop_peer`. Manual entries (`source='manual'`) are never overwritten.

### Background jobs (backend)

| Job | Interval | Purpose |
|---|---|---|
| `traffic_rollup` | 5 min | Builds the `traffic_1h` / `traffic_1d` tables |
| `bucket_gap_detector` | 5 min | Detects 5-min windows with no data per link (feeds the "Lacunas" / gaps status) |
| `as_info_refresh` | 1 h | Updates AS names and countries (`data/asinfo.txt` + RIPEstat) |
| `retention_sync` | 1 h | Logs the retention settings |
| `peeringdb_sync` | 24 h | Updates the next-hop → AS map from PeeringDB |

All jobs run once immediately at startup.

---

## Installation

### Requirements

- Linux with Docker and Docker Compose v2
- Routers exporting **NetFlow v9** or **IPFIX** with AS fields (`SRC_AS`/`DST_AS` or `bgpSourceAsNumber`/`bgpDestinationAsNumber`), input/output `ifIndex` and, for Peer AS, the BGP next-hop
- UDP ports open in the server firewall for the routers

### Step by step

```bash
git clone git@github.com:thiagoe/super-as-stats.git
cd super-as-stats

# 1. Initial admin password
mkdir -p .secrets
openssl rand -base64 18 > .secrets/bootstrap_admin_password.txt
chmod 600 .secrets/bootstrap_admin_password.txt

# 2. Environment variables
cp .env.example .env
#    edit .env: change ALL passwords and JWT_SECRET_KEY
#    (generate one with: openssl rand -hex 32)

# 3. Start
docker compose up -d --build

# 4. Check
docker compose ps
curl -s http://127.0.0.1:18000/health
```

### First login

There is no default password: the administrator is created automatically the first time the backend starts, using the username from `.env` and the password from the file created in step 1.

1. **Get the password** generated in step 1:
   ```bash
   cat .secrets/bootstrap_admin_password.txt
   ```
2. **Open** `http://<server>:18080` in a browser.
3. **Log in** with:
   - **Username:** the value of `BOOTSTRAP_ADMIN_USERNAME` in `.env` — `admin` if you kept the example
   - **Password:** the contents of the file above
4. **Change the password** under Configuração → Usuários (Settings → Users, user menu at the top right) — you will be logged out and log back in with the new password. After that the password file is no longer read; you can empty it with `: > .secrets/bootstrap_admin_password.txt`, but **don't delete it** — `docker compose` requires it to exist.

Rather pick your own password than a random one? In step 1, use `echo 'your-password' > .secrets/bootstrap_admin_password.txt`.

**How it works:** `docker-compose.yml` hands the file to the backend as a *secret* (`/run/secrets/bootstrap_admin_password`). On startup, if **no administrator exists**, the backend creates one with `BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_EMAIL` and that password.

#### Login doesn't work

| Situation | What to do |
|---|---|
| Invalid username or password on the very first try | Check that `.env` has both `BOOTSTRAP_ADMIN_USERNAME` **and** `BOOTSTRAP_ADMIN_EMAIL` set and that the password file is not empty. If any is missing the admin is not created (no error message). Fix it and run `docker compose restart backend` |
| I changed the password file but the password didn't change | Expected: the file is only used to **create** the admin. Afterwards, change it in the Users screen or use the command below |
| `docker compose up` fails mentioning `bootstrap_admin_password` | `.secrets/bootstrap_admin_password.txt` does not exist; redo step 1 |
| I forgot the admin password | Run the command below; it asks for the new password without echoing it |

```bash
docker compose exec backend python -c "
from getpass import getpass
from app.db.base import SessionLocal
from app.models.user import User
from app.core.security import hash_password
db = SessionLocal()
u = db.query(User).filter_by(username='admin').one()
u.password_hash = hash_password(getpass('New password: '))
u.is_active = True
db.commit()
print('Password changed for', u.username)"
```

Replace `'admin'` with the username if it is different.

> **Important:** `CLICKHOUSE_PASSWORD` must not be empty — with an empty password ClickHouse disables network access for the `default` user and the backend/collector cannot connect.

> The passwords for the `as_stats_backend` and `as_stats_collector` roles are set in `db/init/01-init.sql` and must match `BACKEND_DATABASE_URL` and `COLLECTOR_DATABASE_URL`. That script only runs when the database volume is **first** created.

### Behind a reverse proxy (HTTPS)

Expose only the frontend port (`18080`); it already forwards `/api` to the backend. With HTTPS, set `SECURE_COOKIES=true`, add the public URL to `CORS_ALLOWED_ORIGINS` and the proxy IP to `TRUSTED_PROXY_IPS`.

---

## Getting started

After logging in as admin, open **Configuração** (Settings — user menu, top right):

1. **Listeners** — add the UDP port and protocol the routers will use (e.g. `9995` / `netflow_v9`, `4739` / `ipfix`).
2. **Roteadores** (Routers) — add each router by the source IP of its flow packets.
3. **Links monitorados** (Monitored links) — for each monitored interface: router, `ifIndex`, VLAN (optional), tag, description, color, inbound/outbound sampling rate and, for transit links, the neighbour's `peer_asn`.
   - To add many at once, use **Importar** (Import) and paste one tab-separated line per link: `IP⇥ifindex[/VLAN]⇥tag⇥description⇥color⇥sampling`.
4. **Configure the routers** to export flows to `server-IP:port`.
5. Within 5–10 minutes the status at the top should show **Coleta OK** and the first data appears in **Top AS**.

To find an interface's `ifIndex`: `show snmp mib ifmib ifindex` (Cisco), `show interfaces <if> | match SNMP` (Juniper), `display interface <if>` (Huawei).

---

## Configuration (environment variables)

Set in `.env` (see `.env.example`).

### General / ports

| Variable | Default | Description |
|---|---|---|
| `HOST_FRONTEND_PORT` | `18080` | Published web UI port |
| `HOST_BACKEND_PORT` | `18000` | Published API port |
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | — | PostgreSQL database and superuser |
| `CLICKHOUSE_PASSWORD` | — | ClickHouse password (**required, non-empty**) |

### Backend

| Variable | Default | Description |
|---|---|---|
| `BACKEND_DATABASE_URL` | — | `postgresql+psycopg://as_stats_backend:...@db:5432/as_stats` |
| `JWT_SECRET_KEY` | — | Token signing secret (256 bits) |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Access token lifetime |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | `30` | Session lifetime (HTTP-only cookie) |
| `CORS_ALLOWED_ORIGINS` | — | Allowed origins, comma-separated |
| `TRUSTED_PROXY_IPS` | `127.0.0.1` | Trusted proxies (for the real client IP in the audit log) |
| `SECURE_COOKIES` | `false` | `true` when served over HTTPS |
| `BOOTSTRAP_ADMIN_USERNAME` / `_EMAIL` / `_PASSWORD_FILE` | — | Admin created on first startup |

### Collector

| Variable | Default | Description |
|---|---|---|
| `COLLECTOR_DATABASE_URL` | — | Read-only connection (uses `127.0.0.1`, since the collector runs on the host network) |
| `CONFIG_POLL_INTERVAL_SECONDS` | `30` | How often listeners and links are re-read |
| `BUCKET_INTERVAL_MINUTES` | `5` | Aggregation window size |
| `COLLECTOR_STATE_FILE` | `/var/lib/as-stats/collector-state.json` | Partial state for crash recovery |
| `QUEUE_MAXSIZE` | `10000` | Packet queue between receiving and parsing |
| `FLUSH_BATCH_SIZE` | `5000` | Rows per ClickHouse insert |
| `GRACEFUL_SHUTDOWN_TIMEOUT_SECONDS` | `30` | Time allowed to flush in-memory data on stop |
| `COLLECTOR_HEALTH_PORT` | `8080` | HTTP port for the collector's `/health` and `/metrics` |

### Settings in the UI (Configuração → Retenção e sistema)

Traffic retention in days (default 90; actual expiry is enforced by ClickHouse TTL). Changes are recorded with history. Other internal parameters (`peer_collection_enabled`, `peer_history_retention_days`) live in `system_setting`.

---

## Using the interface

- **Top AS** — choose the range and which links to include. Each card shows the AS, country, total volume and the IPv4/IPv6 charts. With the sidebar closed, the link color legend appears above the charts.
- **Ver AS** (View AS) — type the AS number (with or without "AS") and click **Buscar** (Search). Dragging across a chart opens an **Intervalo selecionado** (Selected range) block at the top, which can be closed.
- **Uso do link** (Link usage) — per-link view: who uses each transit/IX the most.
- **Zoom** — drag horizontally across a chart (minimum 30 min). A plain click is still a click.
- **Personalizado…** (Custom…) — pick an exact start and end; the range goes into the URL (`?from=2026-12-17T20:00&to=2026-12-18T02:00`, local time).
- **Refresh** — button next to the last-update time; the *auto 5 min* checkbox toggles auto refresh (remembered per screen).

The **leitura** (read-only) role sees all traffic screens; only **admin** can open Configuração.

---

## API

Interactive documentation (OpenAPI) at `http://<server>:18000/docs`. Every route requires `Authorization: Bearer <token>`, except login and health.

### Authentication

| Method | Route | Description |
|---|---|---|
| `POST` | `/api/auth/login` | Username and password → access token + session cookie |
| `POST` | `/api/auth/refresh` | Renews the token using the cookie |
| `POST` | `/api/auth/logout` | Ends only the current session |
| `GET` | `/api/auth/me` | Current user |

### Traffic

| Method | Route | Description |
|---|---|---|
| `GET` | `/api/traffic/links` | Active links with color, tag and description |
| `GET` | `/api/traffic/top-as?from=&to=&link_ids=&limit=` | Top N ASes (up to 100) with per-link series |
| `GET` | `/api/traffic/as-history?asn=&from=&to=&link_ids=` | Per-link series for one AS |
| `GET` | `/api/traffic/link-usage?from=&to=&link_ids=&limit=` | Top N ASes (up to 50) per link |
| `GET` | `/api/traffic/export?from=&to=&link_ids=&asn=` | CSV of raw 5-min rows (up to 100k) |

`from`/`to` are ISO 8601. `bucket_start` times in responses are **UTC without a time-zone suffix** — treat them as UTC.

### Configuration (admin)

`/api/routers`, `/api/links` (including `/import`, `/{id}/versions`, `/{id}/delete-preview`, `/{id}/purge`), `/api/collector/listeners`, `/api/users` (including `/{id}/reset-password`), `/api/settings` (including `/history`), `/api/audit`.

### Health

| Route | Description |
|---|---|
| `GET /health` | Backend is up |
| `GET /ready` | Backend is ready to serve requests |
| `GET /health/collector` | Collector status, last bucket written, active links |
| `GET /health/gaps` | Links with data gaps in the last hour |

---

## Operations

### Useful commands

```bash
docker compose ps                         # container status
docker compose logs -f collector          # packets received, templates, parse errors
docker compose logs -f backend            # API and jobs
docker compose up -d --build frontend     # deploy a frontend change
docker compose up -d --build backend      # deploy a backend change
curl -s http://127.0.0.1:8080/metrics     # collector metrics (host network)
```

### Backup

```bash
# Configuration (PostgreSQL)
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -Fc as_stats > backup-pg.dump

# Traffic (ClickHouse), one file per table
for t in traffic_5m traffic_1h traffic_1d traffic_peer_5m; do
  docker compose exec -T clickhouse clickhouse-client --password "$CLICKHOUSE_PASSWORD" \
    -q "SELECT * FROM as_stats.$t FORMAT Native" | zstd > "$t.native.zst"
done
```

Also keep `.env` and `.secrets/`. To restore: `pg_restore` into a freshly created database and `INSERT INTO ... FORMAT Native` in ClickHouse.

### Troubleshooting

| Symptom | Likely cause |
|---|---|
| Status **Coletor parado** (collector down) | `collector` container down, or `COLLECTOR_HEALTH_PORT` differs between collector and backend |
| Collection OK but one link has no data | Router IP, `ifIndex` or VLAN don't match the flows; check the collector logs |
| Volumes far too low/high | Wrong sampling rate on the link (router samples 1:N but the link is set to 1) |
| *template not recognized* in the logs | Normal for the first minutes: the router hasn't re-sent its v9/IPFIX template yet |
| Backend can't connect to ClickHouse | `CLICKHOUSE_PASSWORD` empty or different between services |
| Unknown Peer AS on an IX | Next-hop not in PeeringDB yet; add it manually to `bgp_next_hop_peer` |

---

## Repository layout

```
frontend/         Vue 3 + Vite + TypeScript + Pinia; hand-made SVG charts
  src/views/        Top AS, Ver AS, Uso do link, Configuração, Login
  src/components/   TrafficChart, RangePicker, RefreshStatus, CollectorStatus, config/*
  src/composables/  chartUtils (chart model and drawing), timeRange, autoRefresh
backend/          FastAPI
  app/api/          routes (auth, traffic, links, routers, users, settings, audit…)
  app/jobs/         background jobs
  app/models/       SQLAlchemy
  app/db/           connections, PostgreSQL and ClickHouse setup
collector/        NetFlow v9 / IPFIX receiver
db/init/          initial PostgreSQL SQL (roles, grants)
db/clickhouse/    initial ClickHouse SQL
scripts/          development utilities
data/             asinfo.txt (AS names and countries)
docker-compose.yml
```

---

## License and credits

Based on [AS-Stats](https://github.com/manuelkasper/AS-Stats) by Manuel Kasper, distributed under the BSD license — see [`LICENSE-AS-Stats.txt`](LICENSE-AS-Stats.txt).

AS names and countries: `data/asinfo.txt`, complemented by RIPEstat. Peering data: [PeeringDB](https://www.peeringdb.com/).
