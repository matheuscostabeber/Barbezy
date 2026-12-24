# MVP Design

**Spec**: `.specs/features/mvp/spec.md` · **Context**: `.specs/features/mvp/context.md`
**Status**: Draft (revisão de 2026-11-26: FastAPI + React/Vite, dev solo, VPS Hostinger)
**System design visual**: FigCraft, página "System design" (atualizada em 2026-11-29)
**Reviewed**: review.md

---

## Architecture Overview

Monólito modular em FastAPI, com um worker arq em processo separado, ambos na mesma VPS. O site é uma SPA React servida pelo Caddy; as rotas de página passam pelo FastAPI para receber as meta tags de prévia. O banco é a fonte da verdade para concorrência e isolamento. O Redis guarda cache, fila e rate limit, nunca verdade.

```mermaid
graph LR
  subgraph Clientes
    WEBB[Navegador / PWA<br/>cliente · barbeiro · dono]
  end

  CF[Cloudflare DNS]

  subgraph VPS["VPS Hostinger (Brasil) · Docker Compose"]
    CADDY[Caddy<br/>TLS · arquivos estáticos · proxy]
    API[FastAPI<br/>uvicorn · /api/* · páginas com OG]
    WRK[Worker arq<br/>jobs + crons + relay do outbox]
    REDIS[(Redis 7<br/>cache · fila · rate limit)]
    PG[(PostgreSQL 16<br/>RLS + exclusion constraint)]
    BKP[cron backup<br/>pg_dump]
  end

  RESEND[Resend e-mail]
  GOOGLE[Google OAuth]
  SENTRY[Sentry]
  B2[(Backblaze B2 / R2<br/>backups)]

  WEBB -->|HTTPS| CF --> CADDY
  CADDY -->|/assets/*, manifest| CADDY
  CADDY -->|/api/* e rotas de página| API
  API --> PG
  API --> REDIS
  WRK --> PG
  WRK --> REDIS
  WRK --> RESEND
  API --> GOOGLE
  API -. erros .-> SENTRY
  WRK -. erros .-> SENTRY
  BKP --> PG
  BKP --> B2
```

### Fluxo crítico: criação de agendamento

```mermaid
sequenceDiagram
  participant C as Navegador
  participant A as FastAPI
  participant DB as PostgreSQL
  participant W as Worker arq
  participant E as Resend
  C->>A: POST /api/barbershops/{id}/appointments (cookie de sessão, Idempotency-Key)
  A->>DB: BEGIN; set_config('app.barbershop_id', id, true)
  A->>DB: SELECT … FROM members WHERE id = :member_id FOR UPDATE
  A->>DB: INSERT appointment CONFIRMED ON CONFLICT (barbershop_id, client_id, idempotency_key) DO NOTHING
  alt conflito de horário (SQLSTATE 23P01)
    A->>DB: ROLLBACK
    A-->>C: 409 + 3 suggestions
  else ok
    A->>DB: INSERT outbox(appointment.confirmed); COMMIT
    A->>A: INCR versão do cache de slots (barbeiro, dia)
    A-->>C: 201 {appointment}
    W->>DB: lê outbox (FOR UPDATE SKIP LOCKED)
    W->>W: enfileira o e-mail de confirmação (_job_id outbox:{id})
    W->>E: envia e-mail (até 3 tentativas)
  end
```

### Roteamento no Caddy

| Caminho | Destino | Por quê |
| --- | --- | --- |
| `/api/*` | FastAPI | API |
| `/assets/*`, `/manifest.webmanifest`, `/sw.js`, ícones | arquivos de `frontend/dist` | Arquivos gerados pelo Vite, cache longo |
| qualquer outro caminho | FastAPI (`GET /{path}`) | Devolve `index.html`; em `/{slug}` de barbearia existente injeta `og:title`, `og:description`, `og:image` |

Site e API ficam no mesmo domínio. O cookie de sessão é first-party, sem CORS.

### Repositório

```
barbezy/
├── backend/
│   ├── pyproject.toml          uv: dependências, ruff, mypy, pytest
│   ├── alembic.ini
│   ├── alembic/versions/       migrations (SQL explícito para RLS, roles e exclusion)
│   ├── app/
│   │   ├── main.py             cria o FastAPI, registra routers, Sentry, handlers de erro
│   │   ├── worker.py           WorkerSettings do arq (funções, crons, max_tries)
│   │   ├── core/               config, db, tenancy, rate_limit, email, errors, logging, permissions
│   │   ├── domain/             regras puras sem I/O: slots, status, assignment, policy, metrics
│   │   └── modules/            auth, catalog, agenda, notifications, reports, privacy, public_page, admin
│   │                           arquivos por assunto (ex.: auth/otp.py com rota, schemas e regra do OTP)
│   └── tests/
│       ├── unit/               domínio, schemas, adapters puros (sem banco)
│       └── integration/        rotas e serviços contra Postgres + Redis reais (testcontainers)
├── frontend/
│   ├── package.json            pnpm
│   ├── vite.config.ts          React + vite-plugin-pwa
│   ├── openapi-ts.config.ts    geração do cliente a partir de /api/openapi.json
│   ├── src/
│   │   ├── api/                cliente gerado (não editar à mão)
│   │   ├── components/ui/      componentes shadcn/ui
│   │   ├── styles/tokens.css   tokens do FigCraft no @theme do Tailwind
│   │   └── features/           public, booking, auth, account, dashboard, admin
│   └── e2e/                    Playwright
├── infra/
│   ├── docker-compose.yml      local: postgres, redis, mailpit
│   ├── docker-compose.prod.yml VPS: caddy, api, worker, redis, postgres, backup
│   ├── Caddyfile
│   └── scripts/                backup.sh, restore-check.sh
├── load/contention.js          k6
├── Makefile                    lint, typecheck, build, test-unit, test-int, test-e2e, gen-api, dev
└── .github/workflows/          ci.yml, deploy.yml
```

`backend/app/domain` é Python puro, sem banco e sem HTTP. Toda regra de negócio mora ali e é testada por unidade. A API é a única autoridade: o site recebe valores já calculados (`cancelable_until`, `reschedulable_until`, o preço "a partir de") e não recalcula regras.

---

## Code Reuse Analysis

Já existem (T3–T20): migrations 0001–0003 (roles, `users`, `barbershops`, `members` com RLS, `identities`, `sessions`, `otps`), `core/tenancy.py` (`db_session` → `tenant_session` → `current_member`), `core/rate_limit.py`, `core/email.py` (SMTP provisório), `core/errors.py`, `core/logging.py`, o domínio puro (`slots`, `status`, `policy`, `assignment`, `metrics`), os schemas de catálogo e `modules/auth/otp.py`. Tasks novas reusam esses nomes. O resto vem de bibliotecas:

| Necessidade | Biblioteca | Uso |
| --- | --- | --- |
| API HTTP + OpenAPI | FastAPI | Rotas, injeção de dependências, documentação em `/api/docs` |
| Validação e contratos | Pydantic v2 + pydantic-settings | Schemas de entrada/saída e configuração por variáveis de ambiente |
| Banco | SQLAlchemy 2.0 (async) + asyncpg | Models, sessões, transações |
| Migrations | Alembic | Versionamento do schema; `op.execute` para RLS, roles e `EXCLUDE USING gist` |
| Fila e agendamento de jobs | arq | `enqueue_job(_job_id=..., _defer_until=...)`, `cron()`, `max_tries` |
| Hash de senha | argon2-cffi (argon2id) | Dono e barbeiro |
| TOTP | pyotp | 2FA do dono |
| OAuth Google | Authlib (cliente OIDC para Starlette) | Login social |
| E-mail | SDK `resend` | E-mail transacional; Mailpit no ambiente local |
| Erros | sentry-sdk (integração FastAPI) | API e worker |
| Testes backend | pytest, pytest-asyncio, httpx `AsyncClient`, testcontainers | Unit e integração |
| Qualidade | ruff, mypy | Lint, formatação e tipos |
| Frontend | React, Vite, React Router, TanStack Query, Tailwind CSS, shadcn/ui, vite-plugin-pwa | SPA instalável |
| Cliente da API | `@hey-api/openapi-ts` (plugin TanStack Query) | Tipos e hooks gerados do OpenAPI |
| Testes frontend | Vitest + Testing Library, Playwright | Unit e e2e |

### Integration Points

| Sistema | Método |
| --- | --- |
| Resend | E-mail transacional (OTP, confirmação, lembretes, cancelamento, convite, exportação); domínio com SPF/DKIM |
| Google OAuth | Authorization Code com PKCE via Authlib; callback em `/api/auth/google/callback` |
| Sentry | DSN por variável de ambiente; API e worker |
| Backblaze B2 / Cloudflare R2 | Upload do `pg_dump` diário via API compatível com S3 |
| Cloudflare | Somente DNS, com o proxy (nuvem laranja) desligado |

**IP do cliente**: o uvicorn roda com `--proxy-headers --forwarded-allow-ips=<IP do Caddy na rede do compose>`, e o Caddy repassa o IP de quem conectou em `X-Forwarded-For`. Com isso, `request.client.host` (usado pelo rate limit) é o IP real. Se o proxy da Cloudflare for ligado um dia, o Caddy passa a confiar só nos IPs da Cloudflare (`trusted_proxies`) e usar `CF-Connecting-IP`.

---

## Components

### Tenancy (`backend/app/core/tenancy.py`)
- **Purpose**: Resolver o tenant do request e aplicar isolamento.
- **Interfaces**:
  - Dependência `tenant_session(barbershop_id)`: abre transação e executa `SELECT set_config('app.barbershop_id', :id, true)`. `SET LOCAL` não aceita parâmetro vinculado no asyncpg, por isso `set_config(..., true)`, que tem o mesmo efeito local à transação.
  - Dependência `current_member`: valida o vínculo do usuário com a barbearia; responde 404 quando não há vínculo.
  - `outbox` e `audit_log` têm `barbershop_id` opcional (exportação, exclusão de conta e auditoria de admin não têm barbearia). A policy delas é `USING (barbershop_id = contexto)` e `WITH CHECK (barbershop_id IS NULL OR barbershop_id = contexto)`. O `relay_outbox` e as rotas do admin leem essas tabelas como `app_admin`.
- **Roles do banco**: `app_owner` (dono das tabelas, roda migrations), `app_user` (API e worker, sem BYPASSRLS), `app_admin` (crons cross-tenant e admin, com BYPASSRLS, uso auditado). Tabelas de tenant com `FORCE ROW LEVEL SECURITY`.

### Auth (`backend/app/modules/auth`)
- **Purpose**: OTP por e-mail, senha, Google, TOTP, sessões.
- **Interfaces**:
  - `POST /api/auth/otp/request {email}` → 202
  - `POST /api/auth/otp/verify {email, code}` → 204 + cookie de sessão (a T20 entrega só a validação; a T21 cria a conta e a sessão)
  - `POST /api/auth/password/login {email, password}` → 204 + cookie | `{needsTotp: true}` | `{needsTotpSetup: true}`
  - `POST /api/auth/totp/setup` → `{otpauthUri}` · `POST /api/auth/totp/verify {code}`
  - `GET /api/auth/google/login` → redirect · `GET /api/auth/google/callback` → cookie + redirect
  - `POST /api/auth/logout` · `GET /api/me/sessions` · `DELETE /api/me/sessions/{id}`
- **Sessão**: token aleatório de 32 bytes no cookie `session`; no banco (`sessions.token_hash`) fica só o SHA-256 dele. Dependência `current_user_id` busca a sessão pelo hash, confere `expires_at` e `revoked_at`.
- **Rate limit**: janela deslizante no Redis por identificador e por IP (`core/rate_limit.py`).
- **Fim de login único**: senha, OTP e Google terminam em `finish_login(user)`. Se o usuário é dono em alguma barbearia, `finish_login` não cria sessão: devolve `{needsTotp}` ou `{needsTotpSetup}` e o cookie httpOnly `pending_login` (5 min), e a sessão só nasce em `POST /api/auth/totp/verify`. Nenhum outro código cria sessão.
- **Estados pendentes (Redis, uso único com `GETDEL`)**: `pending_login:{sha256(token)}` → `user_id`, TTL 300 s; `pending_google_link:{sha256(token)}` → `sub` e e-mail do Google, TTL 600 s, consumido pelo `otp/verify` do mesmo e-mail (AUTH-14); `pending_totp_secret:{user_id}` → segredo gerado no `totp/setup`, TTL 600 s, gravado em `users.totp_secret_enc` só depois do primeiro código válido.
- **TOTP com rate limit**: `totp/verify` usa `limit_by_ip` e `hit("identifier", user_id)`, como o login.
- **Virar dono**: `POST /api/barbershops` exige TOTP configurado e um `totpCode` válido no corpo; ao criar a barbearia, a sessão é trocada por uma nova (token novo), já verificada. Daí em diante, todo login desse usuário passa pelo TOTP (N6, AUTH-04, AUTH-05).
- **Google**: o ID token vale só com assinatura do Google, `aud` = client ID, `iss` ∈ {`accounts.google.com`, `https://accounts.google.com`} e `exp` no futuro (o `iss` é conferido à mão; `verify_oauth2_token` não confere). A conta é achada por `identities(provider='google', sub)`. Sem identidade e com e-mail `@gmail.com` ou token com `hd`: vincula à conta de mesmo e-mail ou cria uma. Nos outros casos, envia OTP ao e-mail e só vincula ou cria depois do `otp/verify` (AUTH-14).
- **Seletor de barbearias**: `GET /api/me/barbershops` → barbearias em que o usuário é membro ativo, com os papéis (TEN-10).

### Catálogo (`backend/app/modules/catalog`)
- **Purpose**: Barbearia, slug, identidade visual, equipe, convites, jornadas, bloqueios, serviços e overrides.
- **Interfaces**: REST em `/api/barbershops/{id}/{services,members,invites,working-hours,blocks}`; `POST /api/barbershops` (onboarding); `PATCH /api/barbershops/{id}/slug`.

### Página pública (`backend/app/modules/public_page`)
- **Purpose**: Dados públicos da barbearia e HTML com prévia.
- **Interfaces**: `GET /api/public/{slug}` (dados da página; cada serviço traz o menor preço entre os barbeiros habilitados e se o preço varia, via `domain/assignment.py`); criar ou trocar slug confere `barbershops` e os `old_slugs` ainda válidos (TEN-02). a barbearia é achada pelo slug antes de existir contexto de tenant: `barbershops` não tem RLS, e `old_slugs` é lida pela função `resolve_slug(slug)` (`SECURITY DEFINER`, dona `app_owner`, devolve só `barbershop_id` e o slug atual); depois a rota abre `tenant_session` com o id achado. `GET /{path}` devolve `frontend/dist/index.html`, com meta tags OG quando `path` é um slug ativo, 301 quando é um slug antigo válido e 404 com "Barbearia não encontrada" quando é um slug inexistente que não é rota do SPA.

### Agenda (`backend/app/modules/agenda`)
- **Purpose**: Slots, criação de agendamento, transições, link assinado, listagens.
- **Interfaces**:
  - `GET /api/public/{slug}/slots?service=&member=&date=` → `list[Slot]` (cache Redis)
  - `POST /api/barbershops/{id}/appointments {serviceId, memberId, start}` (header `Idempotency-Key`) → 201 | 409 `{suggestions}`
  - `POST /api/appointments/{id}/{cancel|reschedule|complete|no-show}`
  - `GET /api/appointments/cancel?token=` e `POST` correspondente (link assinado HMAC, expira no início)
  - `GET /api/barbershops/{id}/schedule?from=&to=&member=` (painel) · `GET /api/me/appointments` (cliente)
- **Reuses**: `domain/slots.py`, `domain/status.py`, `domain/assignment.py`, `domain/policy.py`.

### Notificações (`backend/app/modules/notifications`)
- **Purpose**: Outbox → arq → e-mail.
- **Interfaces**:
  - Tabela `outbox` gravada na mesma transação do domínio; `relay_outbox` (cron do worker a cada segundo, `FOR UPDATE SKIP LOCKED`) enfileira jobs no arq.
  - Todo e-mail de evento (confirmação, cancelamento, remarcação, convite, exportação, OTP da exclusão de conta) nasce de uma linha do `outbox` e vira um job com `_job_id = "outbox:{outbox_id}"` (dedup: o relay pode publicar de novo sem duplicar) e `max_tries = 3`; no Resend, a mesma string vai como `Idempotency-Key`.
  - Exceção ao AD-004 (AD-017): o código de login (OTP) sai direto da rota, sem outbox. Se o envio falha (cota ou provedor fora do ar), `otp/request` responde 503 `EMAIL_UNAVAILABLE` com "Não conseguimos enviar o código agora, tente em alguns minutos", nada fica gravado e o erro vai ao Sentry (AUTH-15). Hoje sai por SMTP (`core/email.py`); a T39 troca para o Resend.
  - Lembretes: cron `queue_reminders` do worker, a cada minuto. Numa transação, seleciona `appointments` `CONFIRMED`, sem opt-out do cliente, com `reminder_24h_sent_at IS NULL`, `start − 24h <= agora` e `period_set_at <= start − 24h` (marcado com 24 h ou mais de antecedência); grava o evento no `outbox` e marca `reminder_24h_sent_at` (mesma regra para 2 h). Remarcar atualiza `period_set_at` e zera as duas marcas. Nada fica só no Redis: os lembretes sobrevivem a um Redis vazio e a um restore do backup (Q15).
  - `GET /api/reminders/opt-out?token=` mostra a confirmação e só `POST /api/reminders/opt-out {token}` desliga os lembretes: verificadores de link dos provedores de e-mail abrem links sozinhos (R18).

### Resumo mensal (`backend/app/modules/reports`)
- **Interfaces**: `GET /api/barbershops/{id}/summary?month=YYYY-MM` → contagem por status, faturamento, taxa de no-show. Barbeiro recebe só os próprios números.
- **Reuses**: `domain/metrics.py` (o banco agrega quantidade e soma de preços por status; o domínio calcula faturamento e taxa).

### Privacidade (`backend/app/modules/privacy`)
- **Interfaces**: `POST /api/me/deletion` (exige OTP), `POST /api/me/export`; crons `lgpd_anonymize` e `lgpd_retention`; `record_audit(action, target, actor, before, after)`.
- **Sem dado pessoal fora de `users`**: `audit_log.before/after`, `audit_log.target` e `outbox.payload` guardam só IDs e campos não pessoais (preço, papel, status); o job busca o e-mail do destinatário na hora de enviar. Assim o admin lê a auditoria sem ver dados de clientes (N8) e a anonimização só precisa limpar `users` e as tabelas de identidade (N12).

### Admin da plataforma (`backend/app/modules/admin`)
- **Quem é admin**: `users.is_platform_admin` (booleano, padrão falso), ligado só por SQL direto no banco; não há tela nem rota que o altere. A dependência `require_admin` (T24) confere a coluna; quem não é admin recebe 404.
- **Interfaces**: `GET /api/admin/barbershops?q=` (nome ou slug) → nome, slug, `suspended_at`, `created_at`, quantidade de membros ativos e de agendamentos; `POST /api/admin/barbershops/{id}/suspend` e `/reactivate`; `GET /api/admin/audit?cursor=`.
- **Sessão**: as rotas do admin leem várias barbearias, então rodam como `app_admin` (BYPASSRLS) numa dependência própria, `admin_session`. As consultas selecionam colunas explícitas da barbearia e contagens; nenhuma lê `users` de clientes.
- **Suspensão**: grava ou limpa `barbershops.suspended_at` (coluna já existente na migration 0001) e chama `record_audit` com `barbershop.suspend` ou `barbershop.reactivate`. Com `suspended_at` preenchido: `GET /api/public/{slug}` responde 200 `{name, suspended: true}` sem serviços, e a tela mostra "Barbearia indisponível"; a lista de slots responde vazia; `POST /api/barbershops/{id}/appointments` responde 409 `BARBERSHOP_SUSPENDED`. Agendamentos já marcados, transições e painel seguem iguais (ADM-02).

### Frontend (`frontend/src/features`)
- Rotas: `/{slug}` (página pública), `/{slug}/agendar`, `/entrar`, `/conta`, `/cancelar`, `/painel/*`, `/admin/*`.
- O painel guarda a barbearia ativa no estado global; o seletor (T72) aparece só para quem é membro de mais de uma.
- Dados via hooks gerados (`@hey-api/openapi-ts` + TanStack Query). O painel usa `refetchInterval: 30_000`.
- Componentes shadcn/ui pintados com os tokens do FigCraft (`styles/tokens.css`).
- PWA via vite-plugin-pwa: manifest, ícones, service worker só para arquivos estáticos (sem cache de API).

---

## Data Models

Nomes do banco e do código em inglês (AD-015); o texto da spec e as telas seguem em português. Tabelas no plural em snake_case (`users`, `barbershops`, `members`...).

Todas as tabelas de tenant têm `barbershop_id` + policy RLS `USING (barbershop_id = current_setting('app.barbershop_id')::uuid)`. Horários em `timestamptz` (UTC). Notação abaixo é a forma dos models SQLAlchemy.

```python
# Identidade (global, sem RLS de tenant)
class User:         id: UUID; name: str | None; email: str | None; password_hash: str | None; totp_secret_enc: str | None
                    reminders_opt_out: bool; anonymized_at: datetime | None; created_at: datetime
                    is_platform_admin: bool = False                                   # migration na T24
class Identity:     id: UUID; user_id: UUID; provider: Literal["google"]; sub: str            # unique(provider, sub)
class Session:      id: UUID; user_id: UUID; token_hash: str; created_at: datetime; last_used_at: datetime
                    expires_at: datetime; revoked_at: datetime | None; user_agent: str
class Otp:          id: UUID; email: str; code_hash: str; attempts: int; expires_at: datetime; used_at: datetime | None

# Tenant
class Barbershop:   id: UUID; slug: str; slug_changed_at: datetime | None; name: str; timezone: str
                    logo_url: str | None; cover_url: str | None; accent_color: str
                    min_notice_min: int = 120; max_advance_days: int = 30; reschedule_window_min: int = 240
                    suspended_at: datetime | None
class OldSlug:      slug: str; barbershop_id: UUID; valid_until: datetime
class Member:       id: UUID; barbershop_id: UUID; user_id: UUID; role: Literal["owner", "barber"]; active: bool
class Invite:       id: UUID; barbershop_id: UUID; email: str; token_hash: str; expires_at: datetime; used_at: datetime | None
class WorkingHours: id: UUID; barbershop_id: UUID; member_id: UUID; weekday: int; start: time; end: time
class Block:        id: UUID; barbershop_id: UUID; member_id: UUID | None; period: TSTZRANGE; reason: str | None
class Service:      id: UUID; barbershop_id: UUID; name: str; description: str | None
                    category: Literal["haircut", "beard", "combo", "other"]; duration_min: int; price_cents: int
                    photo_url: str | None; active: bool
class ServiceMember: service_id: UUID; member_id: UUID; barbershop_id: UUID; enabled: bool
                     price_cents: int | None; duration_min: int | None

class Appointment:  id: UUID; barbershop_id: UUID; client_id: UUID | None; member_id: UUID; service_id: UUID
                    period: TSTZRANGE; price_cents: int; duration_min: int              # congelados
                    status: Literal["CONFIRMED", "COMPLETED", "CANCELED_BY_CLIENT", "CANCELED_BY_SHOP", "NO_SHOW"]
                    onsite_payment_method: Literal["cash", "pix", "card"] | None
                    idempotency_key: str; created_at: datetime
                    period_set_at: datetime; reminder_24h_sent_at: datetime | None; reminder_2h_sent_at: datetime | None
# EXCLUDE USING gist (member_id WITH =, period WITH &&) WHERE (status IN ('CONFIRMED','COMPLETED','NO_SHOW'))
# UNIQUE (barbershop_id, client_id, idempotency_key)

class Outbox:       id: int; barbershop_id: UUID | None; type: str; payload: dict; published_at: datetime | None
class AuditLog:     id: int; barbershop_id: UUID | None; actor_id: UUID; action: str; target: str
                    before: dict | None; after: dict | None; at: datetime
```

**Relationships**: Barbershop 1—N Member, Service, Appointment; Member N—N Service via ServiceMember; User 1—N Member (papéis acumuláveis).

Correspondência com a spec: barbearia = barbershop, membro = member, dono = owner, barbeiro = barber, agendamento = appointment, CONFIRMADO = CONFIRMED, CONCLUIDO = COMPLETED, CANCELADO_CLIENTE = CANCELED_BY_CLIENT, CANCELADO_BARBEARIA = CANCELED_BY_SHOP.

**Fase 2** adiciona por migration: `PENDENTE_PAGAMENTO` e `EXPIRADO` no status, `hold_expira_em`, tabelas `pagamento`, `assinatura`, `uso_mensal`, `webhook_evento`, colunas Stripe e plano em `barbearia`.

---

## Algoritmos-chave

### Slots (`domain/slots.py`), puro
```
entrada: faixas_do_dia, bloqueios, ocupados (períodos), duracao, fuso, agora, antecedencia_min, antecedencia_max
1. livres = união(faixas do dia local convertidas para UTC) − bloqueios − ocupados
2. para cada t na grade de 15 min dentro de cada intervalo livre:
     se t >= agora + antecedencia_min e t <= fim_do_dia(hoje + antecedencia_max) e [t, t+duracao) ⊆ livre → slot
```
Cache: chave `slots:v{versao(membro,data)}:{membro}:{data}:{duracao}`, TTL 60 s; `INCR` da versão em toda mudança de agenda (NFR-02).

### Criação (concorrência)
1. `tenant_session` abre a transação com o tenant. Sem o header `Idempotency-Key` → 422.
2. `SELECT … FROM members WHERE id = :member_id FOR UPDATE`: trava o barbeiro. A criação de bloqueio faz o mesmo antes de conferir conflitos, então bloqueio e agendamento do mesmo barbeiro nunca passam ao mesmo tempo (R16).
3. `INSERT … ON CONFLICT (barbershop_id, client_id, idempotency_key) DO NOTHING RETURNING`; se não retornou linha, busca o agendamento dessa chave **do mesmo cliente**: com serviço, barbeiro e início iguais, devolve-o (AGD-11); diferentes, 409 `IDEMPOTENCY_MISMATCH`.
4. Violação `23P01` (exclusion) → 409 + `suggestions` (3 próximos slots do mesmo serviço e barbeiro).

### Máquina de estados (`domain/status.py`)
Tabela fechada de transições (AGD-09). Toda transição passa por `transition(status, event)`, que lança `InvalidTransition` → 409.

---

## Must never: mecanismos

O que impede cada linha do `## Must never` da spec.

| # | Mecanismo |
| --- | --- |
| N1 | RLS com `FORCE ROW LEVEL SECURITY` em toda tabela de tenant; `tenant_session` grava `app.barbershop_id` por transação e a API roda como `app_user`; `current_member` responde 404 sem vínculo; o teste-guardião (T7) falha se uma tabela de tenant nascer sem policy. |
| N2 | `EXCLUDE USING gist (member_id WITH =, period WITH &&)` em `appointments` para os status ocupantes; o 23P01 vira 409 com sugestões. O banco decide, não o código. |
| N3 | `UNIQUE (barbershop_id, client_id, idempotency_key)`; a segunda requisição do mesmo cliente com a mesma chave devolve o agendamento já criado, e com outro conteúdo recebe 409. |
| N4 | Rate limit no Redis (5 em 15 min por identificador e por IP, script Lua atômico, também no `totp/verify`), com o IP real do cliente atrás do proxy (R17); OTP guardado como HMAC com a `SECRET_KEY`, só o último vale, uso único com `FOR UPDATE`, morre em 5 erros; senha com argon2id. |
| N5 | Sessão no banco: `current_user_id` busca a sessão pelo hash do cookie a cada requisição e recusa `revoked_at` ou `expires_at` vencido. Sem JWT, nada fica válido depois da revogação. |
| N6 | `finish_login(user)` é o único caminho para criar sessão; para dono, a sessão só nasce depois do TOTP válido, em qualquer forma de login (senha, OTP ou Google); `POST /api/barbershops` exige `totpCode` válido e troca a sessão, então ninguém vira dono com uma sessão sem TOTP. |
| N7 | Dependências `require_owner` e `require_member` (T24) nas rotas; as consultas de barbeiro filtram por `member_id` do próprio membro; teste da matriz papel × rota. |
| N8 | Rotas do admin selecionam só colunas da barbearia e contagens, nunca `users` de clientes; `audit_log` e `outbox` não guardam dados pessoais; `is_platform_admin` não abre as rotas de barbearia (sem vínculo em `members`, `current_member` dá 404); teste confere os campos da resposta. |
| N9 | Link de cancelamento assinado com HMAC (id + início), conferido com `compare_digest` e vencido no início; `domain/policy.py` recusa cancelar depois do início (409). |
| N10 | O cron `queue_reminders` só seleciona agendamentos de clientes sem `users.reminders_opt_out`, e o job relê o opt-out na hora de enviar; os templates da T39 são só transacionais, não existe envio em massa. |
| N11 | Filtro do `logging` (T68) troca e-mails e telefones por `[removido]`, inclusive no log de acesso; Sentry com `data_collection` desligando IP, cookies, corpos, variáveis locais e parâmetros de SQL. |
| N12 | Cron `lgpd_anonymize` sobrescreve nome, e-mail e telefone, apaga `identities`, `sessions` e `otps` do usuário e mantém os agendamentos passados como "Cliente removido". |
| N13 | `pg_dump` diário enviado para fora da VPS (B2 ou R2) e restauração testada todo mês em container limpo (Check C2). |
| N14 | `old_slugs` guarda o slug antigo por 12 meses e a rota `/{slug}` responde 301 para o novo; criar ou trocar slug confere `barbershops` e `old_slugs` válidos (só a própria barbearia pode voltar ao seu slug antigo); a troca é limitada a uma a cada 30 dias. |
| N15 | Google: conta achada pelo `sub`; vínculo ou criação por e-mail só para `@gmail.com` ou com `hd`; nos outros casos, OTP no e-mail antes de vincular ou criar (AUTH-14); token com assinatura, `aud`, `iss` e `exp` conferidos. |

---

## Error Handling Strategy

Todo erro da API responde `{"code": "...", "message": "..."}` (`app/core/errors.py`). `code` é estável e em inglês (AD-015), para o frontend decidir o que fazer; `message` é em português e pode ir direto para a tela. Erros de validação (422) trazem também `errors: [{field, type}]`, sem o valor enviado. Códigos genéricos: `UNAUTHENTICATED` (401), `FORBIDDEN` (403), `NOT_FOUND` (404), `METHOD_NOT_ALLOWED` (405), `VALIDATION_ERROR` (422), `INTERNAL_ERROR` (500).

| Error Scenario | Handling | User Impact |
| --- | --- | --- |
| Conflito de slot (23P01) | 409 + 3 sugestões | "Esse horário acabou de ser reservado" + chips de horários |
| Requisição de criação repetida | Mesmo agendamento pela `Idempotency-Key` | Nenhum (clique duplo não duplica) |
| Transição inválida | 409 `INVALID_TRANSITION` | Toast com o estado atual |
| Cancelar após o início | 409 `OUT_OF_WINDOW` | "Esse atendimento já começou" |
| Remarcar dentro da janela | 409 `OUT_OF_WINDOW` | "Remarcação só até X h antes" |
| E-mail falha | 3 tentativas com backoff; depois registra e alerta no Sentry | Nenhum no agendamento |
| Envio do código de login falha | 503 `EMAIL_UNAVAILABLE` na hora + Sentry (AUTH-15) | "Não conseguimos enviar o código agora, tente em alguns minutos" |
| Rate limit | 429 + `Retry-After` | "Muitas tentativas, aguarde X min" |
| Recurso de outro tenant | 404 (nunca 403) | "Não encontrado" |
| Sessão expirada ou revogada | 401 | Redireciona para `/entrar` preservando a página |
| Erro não tratado | 500 genérico + Sentry | "Algo deu errado, tente de novo" |
| Slug inexistente em `/{slug}` | 404 | Página "Barbearia não encontrada" |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| Primeiro contato com FastAPI e login feito à mão | `modules/auth` | Falha de segurança expõe contas | Testes de cada ataque conhecido (força bruta, OTP reutilizado, sessão revogada, fixação de sessão); `/security-review` antes do lançamento (T65) |
| SQLAlchemy assíncrono: carregar relação fora da sessão gera `MissingGreenlet` | todo o backend | Erros confusos para quem está aprendendo | `expire_on_commit=False`, `selectinload` explícito, explicado na T6 |
| VPS única é ponto único de falha | infra | Queda da VPS derruba o site | `restart: always`, healthchecks, alerta de uptime externo; backup fora da VPS com restauração testada |
| Banco na mesma VPS | infra | Perda de dados se o disco falhar | Backup diário para B2/R2 (T62) + teste de restauração (T63) |
| RLS esquecida em tabela nova | migrations | Vazamento entre tenants | Teste-guardião falha se tabela com `barbershop_id` não tiver policy (T7) |
| Dono das tabelas ignora RLS | banco | RLS sem efeito | API conecta como `app_user`; tabelas com `FORCE ROW LEVEL SECURITY` |
| E-mail cair no spam | notificações | OTP e lembretes não chegam | SPF + DKIM + DMARC no domínio via Resend antes do primeiro envio real (T10) |
| PWA no iPhone tem limitações (instalação manual, push restrito) | frontend | Experiência pior no iOS | Aceito no MVP; app Expo na fase 2 |
| Cliente gerado desatualizado | frontend | Tipos divergentes da API | `make gen-api` no CI falha se houver diff (T9) |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| Unicidade de horário | Exclusion constraint GiST em `(member_id, period)` filtrada por status ocupante | Garantia no banco sob qualquer concorrência (NFR-01) |
| Tenant por transação | `set_config('app.barbershop_id', id, true)` | Equivale a `SET LOCAL` e aceita parâmetro no asyncpg |
| Eventos de domínio | Transactional outbox + arq | E-mail nunca é perdido nem enviado sem commit |
| Sessão | Registro no banco + cookie httpOnly | Mesmo domínio; revogação trivial; mais simples que JWT |
| Prévia do link | FastAPI injeta OG no `index.html` | Prévia no WhatsApp sem servidor Node |
| Regras de negócio | Só no backend | Uma implementação, um conjunto de testes |
| Monólito modular | FastAPI único + worker arq | Uma pessoa, uma VPS; módulos por domínio permitem extrair depois |
| Infra | VPS Hostinger + Cloudflare DNS | Decisão do usuário (D15) |

Project-level → STATE.md AD-001..AD-016.
