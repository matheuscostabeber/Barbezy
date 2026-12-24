# STATE

## Decisions

### AD-001
- **Decision**: Produto é SaaS multi-tenant: um único site para todas as barbearias, tenant identificado por slug no caminho. App Expo na fase 2 (AD-008).
- **Reason**: Escala de receita e de aprendizado sem custo de N apps.
- **Trade-off**: Sem white-label; subdomínio/domínio próprio por barbearia só na fase 2.
- **Scope**: todo o produto
- **Date**: 2026-11-22 (revisado em 2026-11-26)
- **Status**: active

### AD-002
- **Decision**: Isolamento de tenant por `barbearia_id` em toda tabela de tenant + RLS no Postgres via `set_config('app.barbearia_id', id, true)` por transação, com `FORCE ROW LEVEL SECURITY`.
- **Reason**: Bug de aplicação não pode vazar dados entre barbearias.
- **Trade-off**: Toda query de tenant roda dentro de `tenant_session`; crons cross-tenant usam o role `app_admin` com BYPASSRLS auditado.
- **Scope**: backend/alembic, backend/app/core/tenancy.py
- **Date**: 2026-11-22 (revisado em 2026-11-26: `set_config` porque `SET LOCAL` não aceita parâmetro no asyncpg)
- **Status**: active

### AD-003
- **Decision**: Unicidade de horário garantida por exclusion constraint GiST no banco; Redis nunca é fonte da verdade.
- **Reason**: Única garantia correta sob concorrência real (NFR-01).
- **Trade-off**: Requer `btree_gist` e Postgres.
- **Scope**: agenda
- **Date**: 2026-11-22
- **Status**: active

### AD-004
- **Decision**: Eventos de domínio saem por transactional outbox → arq (Redis); efeitos externos (e-mail) só acontecem no worker.
- **Reason**: Nada é enviado sem commit e nada se perde se o Redis cair.
- **Trade-off**: Latência de ~1 s entre commit e envio.
- **Scope**: backend (todos os módulos)
- **Date**: 2026-11-22 (revisado em 2026-11-26: BullMQ → arq)
- **Status**: active

### AD-005
- **Decision**: Produção numa VPS Hostinger com datacenter no Brasil (mín. 2 vCPU / 4 GB), Docker Compose com Caddy, site, API, worker, Redis e PostgreSQL. DNS na Cloudflare. Backup diário `pg_dump` para Backblaze B2 ou Cloudflare R2, restauração testada todo mês. Ambientes: local + produção, deploy automático pelo GitHub Actions.
- **Reason**: Decisão do usuário em 2026-11-26. Um lugar só para cuidar; site e API no mesmo domínio; banco sempre acordado e sem limite de free tier. Substitui Vercel Hobby + Oracle Always Free + Neon.
- **Trade-off**: VPS única é ponto único de falha; backup e restauração passam a ser responsabilidade do projeto; custo mensal da VPS.
- **Scope**: infra, deploy
- **Date**: 2026-11-22 (reescrito em 2026-11-26)
- **Status**: active

### AD-006
- **Decision**: Um repositório com `backend/` (Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 assíncrono + asyncpg, Alembic, arq; gerenciado com uv) e `frontend/` (TypeScript, React + Vite, Tailwind + shadcn/ui; pnpm). `Makefile` na raiz. Sem Turborepo.
- **Reason**: Stack escolhida pelo usuário em 2026-11-26. Um repo mantém a mudança de API e o cliente gerado no mesmo commit.
- **Trade-off**: Duas linguagens; regras de negócio não são compartilhadas entre backend e frontend (ver AD-010).
- **Scope**: todo o repositório
- **Date**: 2026-11-22 (reescrito em 2026-11-26; substitui pnpm + Turborepo + NestJS + Next.js + Drizzle + Zod)
- **Status**: active

### AD-007
- **Decision**: Divisão por domínio vertical entre Mauricio, Lorenzo e Mateus.
- **Reason**: Três devs mexendo em web, app e API.
- **Trade-off**: n/a
- **Scope**: organização do time
- **Date**: 2026-11-22
- **Status**: superseded by AD-012

### AD-008
- **Decision**: MVP reduzido para uma pessoa: página pública, agendamento "pagar no local", painéis, login (e-mail OTP, Google, senha + TOTP do dono), lembretes por e-mail, resumo mensal, LGPD básica. Fase 2: app Expo, Stripe Connect, planos/Billing, WhatsApp, relatórios completos, painel em tempo real, Grafana, testes de volume, encerramento de barbearia, homologação.
- **Reason**: Pergunta da sessão de grill de 2026-11-26: "Q1 - Tamanho do MVP para uma pessoa", opção (b) "MVP do MVP" escolhida pelo usuário. Barbearias reais usam antes e o plano de rollout já começava com pagamento no local.
- **Trade-off**: Sem receita no MVP; cliente com faltas recorrentes não é obrigado a pagar online.
- **Scope**: spec.md (stories P3 preservam os critérios adiados)
- **Date**: 2026-11-26
- **Status**: active

### AD-009
- **Decision**: Sessão guardada no banco (hash SHA-256 de token aleatório) + cookie httpOnly, `Secure`, `SameSite=Lax`, 30 dias. Sem JWT no MVP.
- **Reason**: Site e API no mesmo domínio (AD-005); revogação trivial; mais simples de entender e proteger. JWT fazia sentido com o app mobile.
- **Trade-off**: Uma consulta ao banco por requisição autenticada. Tokens para o app entram na fase 2.
- **Scope**: backend/app/modules/auth
- **Date**: 2026-11-26
- **Status**: active

### AD-010
- **Decision**: Regras de negócio só no Python (`backend/app/domain`). O frontend mostra valores calculados pela API. Contratos: Pydantic → OpenAPI → cliente TS gerado com `@hey-api/openapi-ts`; CI falha se o cliente gerado divergir. A página `/{slug}` recebe meta tags Open Graph do FastAPI.
- **Reason**: Uma implementação e um conjunto de testes por regra; a prévia do link no WhatsApp funciona sem servidor Node.
- **Trade-off**: O site depende da API para exibir prazos e faixas; SEO da SPA é mais fraco que SSR.
- **Scope**: backend, frontend
- **Date**: 2026-11-26
- **Status**: active

### AD-011
- **Decision**: Login implementado no próprio FastAPI com bibliotecas conhecidas (argon2-cffi, pyotp, Authlib), testes de cada ataque conhecido desde a primeira task de auth e `/security-review` antes do lançamento (T65).
- **Reason**: Custo zero, sem dependência de fornecedor, e o usuário quer aprender. Supabase Auth/Clerk descartados.
- **Trade-off**: Responsabilidade de segurança fica no projeto.
- **Scope**: backend/app/modules/auth
- **Date**: 2026-11-26
- **Status**: active

### AD-012
- **Decision**: Projeto feito por uma pessoa, que está aprendendo FastAPI durante o projeto. Forma de trabalho mista: Claude escreve infra e configuração explicando; as partes centrais o usuário escreve com Claude guiando, ao menos a primeira de cada tipo. Fase 0 é um mini-projeto de aprendizado. Cada task diz quem escreve e o que o usuário aprende.
- **Reason**: Decisão do usuário em 2026-11-26 ("o projeto será feito somente por mim"; "quero nesse mesmo processo aprender").
- **Trade-off**: Execução mais lenta que Claude escrevendo tudo.
- **Scope**: tasks.md, execução
- **Date**: 2026-11-26
- **Status**: superseded by AD-013

### AD-013
- **Decision**: Claude escreve todo o código e explica cada parte; o usuário revisa. O usuário escreve à mão só quando sinalizar, task a task. A Fase 0 (T1-T2, pasta `learning/`) foi removida; a execução começa na T3.
- **Reason**: Decisão do usuário em 2026-11-29: "Na maioria das vezes eu não irei fazer o código na mão. Você irá fazer o código e irá me explicar cada parte e eu irei revisar. Quando eu quiser escrever o código na mão, eu vou sinalizar. E eu quero pular essa parte de learning."
- **Trade-off**: O aprendizado vem da leitura e da revisão, não da escrita; cada task termina com a explicação das partes importantes.
- **Scope**: tasks.md, execução
- **Date**: 2026-11-29
- **Status**: active

### AD-014
- **Decision**: VPS, domínio e deploy (T10, T11) ficam para a Fase 10, depois de implementar todo o projeto. Até lá, tudo roda localmente (Docker Compose, Mailpit para e-mail) e o CI roda no GitHub Actions.
- **Reason**: Decisão do usuário em 2026-12-17: "Eu quero deixar essa parte do VPS somente lá para quando eu for fazer o deploy da aplicação. Não tem como eu implementar todo o projeto para depois ir para essa parte da VPS?"
- **Trade-off**: Problemas que só aparecem na VPS (memória, HTTPS, variáveis de ambiente, entrega de e-mail real) surgem só no fim; a Fase 10 fica maior.
- **Scope**: tasks.md (fases 1 e 10), rollout
- **Date**: 2026-12-17
- **Status**: active

### AD-015
- **Decision**: Identificadores novos em inglês, inclusive no banco: tabelas, colunas e valores (`users`, `barbershops`, `members`, `role` = `owner`/`barber`, status `CONFIRMED`...). O texto da spec e as telas seguem em português; o design.md tem a correspondência. Identificadores que já existem no código (ex.: `ambiente`, `configurar_logging`) não são renomeados.
- **Reason**: Regra do `CLAUDE.md` (identificadores em inglês) e escolha do usuário em 2026-12-21, antes da primeira migration: "Inglês (Recomendado)".
- **Trade-off**: A spec (português) e o código (inglês) usam nomes diferentes para o mesmo conceito; a tabela de correspondência no design.md evita confusão. Trocar depois exigiria migrar dados.
- **Scope**: design.md (Data Models), migrations, models, API
- **Date**: 2026-12-21
- **Status**: active

### AD-016
- **Decision**: O MVP lança no plano grátis do Resend (100 e-mails/dia, 3.000/mês). Quando o envio passar de ~70 e-mails/dia, assinar o plano pago, que tira o limite diário. E-mail recusado por cota entra nas 3 tentativas da NOT-05 e gera alerta no Sentry.
- **Reason**: Resposta do usuário em 2026-12-23: "Grátis no início, plano pago ao crescer (Recomendado)". Cada agendamento gasta 3 e-mails (confirmação e lembretes de 24 h e 2 h); o plano grátis cabe uns 30 agendamentos por dia na plataforma inteira.
- **Trade-off**: Sem custo no lançamento; acima da cota, e-mails ficam retidos até o dia seguinte ou até a troca de plano, e a troca depende de alguém acompanhar o volume.
- **Scope**: notificações (T39), rollout
- **Date**: 2026-12-23
- **Status**: active

### AD-017
- **Decision**: O código de login (OTP) sai direto da rota, sem outbox nem worker: exceção permanente ao AD-004, só para ele. Se o envio falha, o cliente vê na hora "Não conseguimos enviar o código agora, tente em alguns minutos" (503 `EMAIL_UNAVAILABLE`) e o Sentry registra (AUTH-15).
- **Reason**: Revisão do plano (R4): com a cota do Resend esgotada (AD-016), um código na fila nunca chegaria e o cliente não saberia por quê. Resposta do usuário em 2026-12-23: "Código sempre direto (Recomendado)". Substitui o "provisório" da T20.
- **Trade-off**: O `otp/request` depende do provedor de e-mail estar no ar na hora; em troca, o cliente sabe na hora quando o código não vai chegar.
- **Scope**: auth (T20, T39)
- **Date**: 2026-12-23
- **Status**: active

## Handoff

- **Feature**: `.specs/features/mvp`
- **Phase / Task**: migração do plano do MVP para o formato novo da skill `tlc-spec-driven`, na branch `docs/migrar-plano-mvp` (ainda sem PR). Feitos: suposições Q1–Q18 respondidas, IDs em todos os critérios, Must never N1–N15, External behavior, Slices S1–S54, revisão a frio do design (R1–R18 resolvidos em `review.md`). `validate_spec` e `validate_tasks` passam.
- **Completed**: T3–T20 e T67/T68 na `develop` (T19 = PR #25, T20 = PR #26)
- **In-progress** (file:line): none
- **Next step**: aprovação da spec e das tasks migradas pelo usuário (linhas `**Approved**:` com as palavras dele), push e PR para a `develop`, e então a T21 (Sessões). Feito em 2026-12-24: marcador `@pytest.mark.req` (`backend/tests/req_marker.py`, carregado pelo `addopts`) e os testes existentes marcados; todo requisito "Implementing" aparece num teste que passa, menos o AUTH-06, que a T21 prova. Neste computador a skill `tlc-spec-driven` é a 4.1.0, cujo `check_proofs.py` só roda as provas `C1`–`C3` da `## Checks`; ele não confere os IDs na saída. A cobertura por ID é conferida comparando a saída do `pytest -v` com a rastreabilidade da spec.
- **Blockers**: none
- **Uncommitted files**: none
- **Branch**: uma por task a partir da `develop`; PR para a `develop` (regras no `CLAUDE.md`)
- **Ambiente local**: `docker compose -f infra/docker-compose.yml up -d`; Postgres na porta 5433 do host (a 5432 é do Postgres instalado no Windows). Docker Desktop precisa estar aberto.
- **System design (FigCraft)**: página "System design" atualizada em 2026-11-29 para a stack e o escopo de 2026-11-26.
