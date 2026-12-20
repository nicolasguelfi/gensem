# Hetzner Infrastructure Reference

This reference provides Hetzner Cloud data consulted by `/gse:deploy` and any
future deployment-related skill. Read this before making sizing decisions or
advising users on server configuration.

## 1. Hetzner Cloud Server Types (EUR/month excl. VAT)

> Last verified: 2026-12-20 for CAX, CX and CCX (hetzner.com/cloud/cost-optimized and hetzner.com/cloud/general-purpose, prices **including** the primary IPv4; `hcloud server-type describe` shows the price without it, e.g. CAX31 20.99 + 0.50 — hcloud output last read 2026-11-21). On 2026-12-20 the Cost-Optimized page marked every CAX and CX type "not available" (availability changes — check the live state); CCX prices now differ by location.
> These tables are indicative and go stale: the Phase 2 Gate of `/gse:deploy` always displays the **live** price from `hcloud server-type describe <type> -o json`.

### CAX Series — ARM (Ampere Altra) — Best value

| Type   | vCPU | RAM    | SSD     | Traffic | Price/mo | Indicative capacity |
|--------|------|--------|---------|---------|----------|---------------------|
| CAX11  | 2    | 4 GB   | 40 GB   | 20 TB   | ~6.49 €  | 3–5 small apps      |
| CAX21  | 4    | 8 GB   | 80 GB   | 20 TB   | ~10.99 € | 8–15 small apps     |
| CAX31  | 8    | 16 GB  | 160 GB  | 20 TB   | ~21.49 € | 15–30 small apps    |
| CAX41  | 16   | 32 GB  | 320 GB  | 20 TB   | ~41.49 € | 30–60 small apps    |

### CX Series — x86 Shared (Intel/AMD)

| Type  | vCPU | RAM    | SSD     | Price/mo  |
|-------|------|--------|---------|-----------|
| CX23  | 2    | 4 GB   | 40 GB   | ~5.99 €   |
| CX33  | 4    | 8 GB   | 80 GB   | ~8.99 €   |
| CX43  | 8    | 16 GB  | 160 GB  | ~16.49 €  |
| CX53  | 16   | 32 GB  | 320 GB  | ~29.99 €  |

(The former CX22/CX32/CX42/CX52 names are no longer offered for new servers.)

### CCX Series — Dedicated vCPU (guaranteed performance)

| Type   | vCPU (ded) | RAM     | SSD     | Price/mo HEL1 | Price/mo NBG1 |
|--------|-----------|---------|---------|---------------|---------------|
| CCX13  | 2         | 8 GB    | 80 GB   | ~36.99 €      | ~43.49 €      |
| CCX23  | 4         | 16 GB   | 160 GB  | ~73.49 €      | ~86.49 €      |
| CCX33  | 8         | 32 GB   | 240 GB  | ~117.99 €     | ~138.99 €     |
| CCX43  | 16        | 64 GB   | 360 GB  | ~234.99 €     | ~276.49 €     |
| CCX53  | 32        | 128 GB  | 600 GB  | ~453.49 €     | ~533.99 €     |

(CCX prices differ by location: Helsinki is the lowest, the page lists no
Falkenstein price for CCX, and the US and Singapore prices are higher.)

### Recommendation by use case

| Use case                 | Server                 | Why                                  |
|--------------------------|------------------------|--------------------------------------|
| Personal, testing        | CAX11                  | Cheapest, enough for 3-5 light apps  |
| Small group, training    | CAX31                  | Best value for 15-30 projects        |
| Class with 30+ students  | CAX41                  | Many concurrent sessions             |
| Production with SLA      | CCX33 (~118–139 €/mo)  | Dedicated CPU, no noisy neighbor     |
| High load                | CCX43+ (~235–276 €/mo) | 60+ projects, hundreds of users      |

## 2. Hetzner Load Balancers

> Last verified: 2026-12-20 (hetzner.com/cloud/load-balancer; connections from docs.hetzner.com/networking/load-balancers/faq; prices include the primary IPv4)

| LB   | Services | Targets | SSL Certs | Connections | Traffic (EU / US, SG) | Price/mo |
|------|----------|---------|-----------|-------------|-----------------------|----------|
| LB11 | 5        | 25      | 10        | 10,000      | 20 TB / 1 TB          | ~7.49 €  |
| LB21 | 15       | 75      | 25        | 20,000      | 20 TB / 2 TB          | ~21.49 € |
| LB31 | 30       | 150     | 50        | 40,000      | 20 TB / 3 TB          | ~42.99 € |

**For apps that use persistent WebSocket connections** (Streamlit, live chat,
realtime dashboards): sticky sessions MUST be enabled (cookie-based) on the
load balancer. Without sticky sessions, a user's requests may be routed to
different servers mid-session, breaking the long-lived connection.

## 3. Other Hetzner Pricing

> Last verified: 2026-12-20

| Resource                        | Price                                   |
|---------------------------------|-----------------------------------------|
| IPv4 (primary)                  | Included (0.50 €/mo)                    |
| Floating IPv4                   | 3 €/mo                                  |
| Floating IPv6                   | 1 €/mo                                  |
| Block Storage                   | 0.0572 €/GB/mo                          |
| Snapshots                       | 0.0143 €/GB/mo                          |
| Backups                         | +20% of server price                    |
| Extra traffic (beyond included) | 1 €/TB (EU, US); 7.40 €/TB (Singapore)  |
| Cloud Firewall                  | Free                                    |
| Private Networks                | Free                                    |

## 4. Datacenters

> Last verified: 2026-12-20 (docs.hetzner.com/cloud/general/locations; the latency columns are in-house estimates, not vendor data)

| Location       | ID   | Region     | Latency EU | Latency US | ARM available |
|----------------|------|------------|------------|------------|---------------|
| Falkenstein    | fsn1 | Germany    | ~10-20 ms  | ~100 ms    | Yes           |
| Nuremberg      | nbg1 | Germany    | ~10-20 ms  | ~100 ms    | Yes           |
| Helsinki       | hel1 | Finland    | ~30-40 ms  | ~120 ms    | Yes           |
| Ashburn        | ash  | USA (VA)   | ~80 ms     | ~10 ms     | No            |
| Hillsboro      | hil  | USA (OR)   | ~120 ms    | ~20 ms     | No            |
| Singapore      | sin  | Singapore  | —          | —          | No            |

Default recommendation: **fsn1** for EU users, **ash** for US users.

## 5. Application Resource Profiles

> In-house estimates (not vendor data), last reviewed 2026-04-22

Approximate resource consumption by application type. Use these figures to
estimate server capacity and recommend sizing.

### System overhead (incompressible)

| Component          | RAM         |
|--------------------|-------------|
| OS + Docker        | ~500 MB     |
| Coolify + Postgres | ~600 MB     |
| Traefik            | ~100 MB     |
| **Total**          | **~1.2 GB** |

### Per-application profiles

| Profile         | Typical apps                        | RAM idle | RAM per user | Users per 1 GB |
|-----------------|-------------------------------------|----------|--------------|----------------|
| **Documentation** | Static sites, docs, landing pages  | ~100 MB  | +30 MB       | 15–25          |
| **Web app**       | SPA, dashboards, interactive UI    | ~250 MB  | +80 MB       | 5–8            |
| **Data / API**    | REST APIs, DB-backed services      | ~250 MB  | +80 MB       | 5–8            |
| **AI / Multimedia** | ML models, image generation      | ~500 MB  | +150 MB      | 2–3            |

### Capacity formula

```
Available RAM     = Server RAM - 1.2 GB (overhead)
Max apps (idle)   = Available RAM / Profile RAM idle
Max concurrent    = (Available RAM - N × Profile RAM idle) / Profile RAM per user
```

### Example: CAX31 (16 GB)

```
Available: 16 - 1.2 = 14.8 GB
Web apps (idle): 14.8 GB / 250 MB = ~60 (theoretical max)
Practical limit: ~20-30 web apps with moderate concurrent usage
```

## 6. State file

Deployment state lives in `.gse/deploy.json` at the project root. Its schema
is documented in `gse-one-implementation-design.md` §5.18 (State schema) — a
maintainer-side pointer (methodology source repo; the deploy tool writes and
owns the schema at runtime).
Credentials (tokens, SSH keys) never live in the state file; they live in
`.env` which MUST be gitignored.

## 7. Coolify API Endpoints Reference

> Last verified: 2026-12-20 (documentation review against coolify.io/docs/api, Coolify 4.7.13; endpoints cross-checked against deploy.py / coolify_client.py usage — live Coolify behavior not re-tested)

| Operation | Method | Endpoint |
|-----------|--------|----------|
| List applications | GET | `/api/v1/applications` |
| Get application | GET | `/api/v1/applications/{uuid}` |
| Create application (public repo) | POST | `/api/v1/applications/public` |
| Create application (private repo, GitHub App) | POST | `/api/v1/applications/private-github-app` |
| List servers (server_uuid resolution) | GET | `/api/v1/servers` |
| Update application | PATCH | `/api/v1/applications/{uuid}` |
| Delete application | DELETE | `/api/v1/applications/{uuid}` |
| Rebuild (full) | POST | `/api/v1/applications/{uuid}/start` |
| Restart (quick) | POST | `/api/v1/applications/{uuid}/restart` |
| Stop | POST | `/api/v1/applications/{uuid}/stop` |
| Get env vars | GET | `/api/v1/applications/{uuid}/envs` |
| Set env var | POST | `/api/v1/applications/{uuid}/envs` |
| Get runtime logs | GET | `/api/v1/applications/{uuid}/logs?lines={n}` (token needs `read:sensitive`) |
| Deploy (webhook) | POST | `/api/v1/deploy?uuid={uuid}` (GET answers 405 since Coolify 4.7) |
| List projects | GET | `/api/v1/projects` |
| Create project | POST | `/api/v1/projects` |
| Create environment | POST | `/api/v1/projects/{uuid}/environments` |
| Delete project | DELETE | `/api/v1/projects/{uuid}` |
| Coolify version (API reachability check) | GET | `/api/v1/version` |
| Get server | GET | `/api/v1/servers/{uuid}` |
| Validate server (starts the proxy) | POST | `/api/v1/servers/{uuid}/validate` (body `{"install": false}`; GET on versions before 4.7) |

**Prerequisites (self-hosted, verified 2026-11-21 on Coolify 4.7.6):** the API is
**disabled by default** — enable it in Settings → Advanced → API Access. Token
permissions: `root`, or `read` + `write` + `delete` + `deploy` + `read:sensitive`
(runtime logs `GET /applications/{uuid}/logs` require `read:sensitive`; server
validation requires `write` + `deploy`; every `DELETE` call — `--destroy`,
`--training-reap` — requires `delete` or `root` since Coolify 4.6.0, per
coolify.io/docs/api/permissions read on 2026-12-20: documentation, not
live-tested).

**CRITICAL**: the canonical rebuild trigger for code updates is the deploy
webhook — `POST /api/v1/deploy?uuid={uuid}&force=true` (what
`CoolifyClient.trigger_deploy` calls). `/start` is the underlying endpoint
(full rebuild: pull git, rebuild Docker, install deps). `/restart` = reuse
existing container (no code update) — never use it for code updates.

### Duplicate-project cleanup

Two `deploy-app` calls run in parallel for the same `DEPLOY_USER` can create
two Coolify projects with the same name (`gse-{DEPLOY_USER}`): the API has no
atomic get-or-create. To remove the extra one, run these commands in the
project directory (`jq` formats the output):

```bash
# Export COOLIFY_URL and COOLIFY_API_TOKEN from .env without printing them
set -a && . ./.env && set +a
NAME="gse-<DEPLOY_USER>"

# 1. List the projects that carry this name
curl -s -H "Authorization: Bearer $COOLIFY_API_TOKEN" "$COOLIFY_URL/api/v1/projects" \
  | jq --arg n "$NAME" '.[] | select(.name == $n) | {uuid, name, created_at}'

# 2. Delete one duplicate (repeat per duplicate, one at a time)
curl -s -X DELETE -H "Authorization: Bearer $COOLIFY_API_TOKEN" \
  "$COOLIFY_URL/api/v1/projects/<PROJECT-UUID>"

# 3. Run command 1 again: exactly one project must remain
```

Which one to keep: the project whose UUID is recorded in `.gse/deploy.json`
(`applications[].coolify.project_uuid`); if none is recorded, keep the oldest
(`created_at`). Coolify refuses to delete a project that still contains
applications: delete only empty duplicates. Do not pipe the UUIDs into a batch
of DELETE calls — delete one, check the answer, then the next. If a value in
`.env` contains spaces (e.g. an `SSH_KEY` path), the first command fails: set
`COOLIFY_URL` and `COOLIFY_API_TOKEN` in your own terminal instead.

### Docker cache-bust (universal best practice)

Every Dockerfile built by Coolify SHOULD include an `ARG SOURCE_COMMIT=unknown`
declaration **before** the dependency install layer. Coolify passes
`SOURCE_COMMIT` automatically with the git commit hash. Without this ARG,
Docker caches the dependency install layer aggressively and may skip
reinstalling packages when a new commit only changes application code but
also requires a refreshed dependency tree.

**Symptom if missing**: deployed app runs with stale dependencies, even though
the image rebuilds; the lock file may have changed but the cached layer is
reused.

**Rule**: when generating a Dockerfile for a new project, always include
`ARG SOURCE_COMMIT=unknown` as the first ARG after the base image.

## 8. GitHub Actions Integration

> Last verified: 2026-12-20 (documentation review against coolify.io/docs/applications/deployments/manual-webhooks and coolify.io/docs/core/automation/deploy-webhooks — live Coolify behavior not re-tested)

Coolify can redeploy applications via webhook on git push. Two patterns:

1. **Auto-deploy in Coolify**: in the application settings, enable "Auto Deploy"
   and copy the webhook URL. In GitHub, add this URL as a webhook on push events.
   Set a webhook secret first: on the application's **Webhooks** page in
   Coolify, enter a long random value (at least 16 characters) in **Webhook
   secret** (GitHub section), save, and give GitHub the same value as the
   webhook's **Secret**. An application connected through a GitHub App needs
   no manual webhook. No GitHub Actions workflow needed. Simplest setup.

2. **Workflow-based**: a GitHub Actions workflow polls for a condition (e.g.,
   package published on PyPI or npm) before calling the Coolify deploy API.
   Uses `COOLIFY_API_TOKEN` as a GitHub secret. Better control but more setup.

For the default `/gse:deploy` flow, pattern 1 is sufficient. Pattern 2 belongs
to projects with external release dependencies.

## 9. Security Checklist

- [ ] Non-root user with SSH key (`deploy`)
- [ ] Root login refused from the internet (`sshd_config.d/00-gse-hardening.conf`), allowed by key only from Docker networks (`Match Address` block — Coolify manages its host as root)
- [ ] Password authentication disabled (`sshd -T` confirms)
- [ ] UFW active with ports 22, 80, 443 open only
- [ ] `ufw-docker` installed after Docker (pinned commit + SHA-256), with `ufw route allow` for container ports 80, 443 (and 8080 until port 8000 is closed)
- [ ] fail2ban active (sshd jail: 3 attempts → 1h ban; `ignoreip` covers Docker networks)
- [ ] Unattended security upgrades enabled
- [ ] Coolify dashboard behind HTTPS (port 8000 closed after domain setup)
- [ ] No credentials in `.gse/deploy.json` or git
- [ ] `.env` gitignored
