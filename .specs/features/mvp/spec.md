# MVP Specification — Barbezy (SaaS multi-tenant de agendamento)

**Approved**: 2026-11-27 - user: "eu aprovo"
**Escopo:** Complex · **Contexto:** `.specs/features/mvp/context.md` (decisões D1–D16) · **Data:** 2026-11-26 (revisão de stack e escopo; versão original de 2026-11-22)

## Problem Statement

Barbearias pequenas e médias agendam pelo WhatsApp e pelo caderno. Perdem horários por conflito, não medem no-show e não têm agenda que o cliente consulte sozinho. O cliente não vê horários livres nem agenda fora do horário comercial. Queremos um SaaS multi-tenant em que cada barbearia tenha página pública de agendamento, agenda calculada, lembretes por e-mail e um resumo mensal. Esta revisão reduz o MVP ao que uma pessoa entrega sozinha: pagamento online, planos, WhatsApp e app mobile passam para a fase 2.

## Goals

- [ ] Barbearia sai do cadastro para a página pública aceitando agendamentos em menos de 15 minutos.
- [ ] Cliente conclui um agendamento em menos de 60 segundos a partir do link da barbearia.
- [ ] Zero agendamentos duplicados no mesmo horário sob 20 disputas simultâneas.
- [ ] Taxa de no-show mensurável por barbearia desde o primeiro mês.
- [ ] Link da barbearia compartilhado no WhatsApp mostra nome e imagem da barbearia.
- [ ] Produção roda numa única VPS, com backup diário fora dela e restauração testada.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Pagamento online (Stripe Connect, Checkout, reembolso, Pix) | Fase 2 (D2, D10). No MVP todo agendamento é "pagar no local" |
| Planos pagos, freemium, limites e downgrade (Stripe Billing) | Fase 2 (D3, D4). No MVP toda barbearia usa tudo sem limite |
| WhatsApp (OTP, lembretes, "SAIR") | Fase 2 (D7, D8). Verificação Meta e templates custam tempo; e-mail cobre o MVP |
| App mobile Expo, push nativo, Sign in with Apple | Fase 2 (D9). MVP é web responsiva instalável (PWA) |
| Relatórios completos (ocupação, comissão, filtros, CSV) | Fase 2 (D12). MVP tem resumo mensal simples |
| Painel em tempo real (SSE/WebSocket) | Polling de 30 s atende o barbeiro (D8) |
| Encerramento de barbearia com janela de 90 dias para exportação | Fase 2 (D13) |
| Testes de carga de volume (2.000 usuários, 50 agendamentos/s) | Fase 2. MVP prova só a disputa de horário (D14) |
| Ambiente de homologação | Fase 2. MVP tem local + produção (D15) |
| Marketplace / busca de barbearias | Exige busca geográfica, avaliações e moderação (D1) |
| Sinal (depósito) | Depende de pagamento online (D2) |
| Subdomínio / domínio próprio por barbearia | Fase 2 (D1) |
| Produtos, pacotes, cupons, gorjeta | Fora do MVP (D11) |
| NFS-e | Responsabilidade da barbearia (D10) |
| Marketing por e-mail | Exige consentimento (D8) |
| Múltiplos serviços por agendamento | Combos são serviços próprios (D5) |
| SMS | Custo alto e entrega pior (D7) |
| App white-label por barbearia | Plano enterprise futuro |
| Outros idiomas e moedas (tradução, câmbio) | O MVP é só pt-BR e BRL; o mercado inicial é o Brasil (Answers Q2) |
| Calendário automático de feriados | Feriados municipais variam; o dono bloqueia os dias com bloqueios avulsos (Answers Q7) |

---

## Must never

| # | Must never | Criterion |
| --- | --- | --- |
| N1 | Uma barbearia ver ou alterar dados de outra | AUTH-08, AUTH-09 |
| N2 | Dois clientes no mesmo horário do mesmo barbeiro | AGD-05, NFR-01 |
| N3 | Clique duplo criar dois agendamentos | AGD-11 |
| N4 | Alguém entrar na conta de outro chutando código ou senha, ou reusando um código | AUTH-02, AUTH-03 |
| N5 | Sessão revogada continuar entrando | AUTH-07 |
| N6 | Dono entrar no painel sem TOTP | AUTH-05 |
| N7 | Barbeiro ver faturamento, dados de outros barbeiros ou configurações | AUTH-10 |
| N8 | Admin ver nome, e-mail ou telefone de cliente | AUTH-11, ADM-01 |
| N9 | Agendamento cancelado por link adulterado ou depois do início | CAN-09, CAN-02 |
| N10 | Lembrete para quem desativou, ou e-mail de marketing | NOT-04, NOT-07 |
| N11 | E-mail ou telefone de cliente em log | NFR-08 |
| N12 | Dados pessoais de conta excluída continuarem no sistema | LGPD-01 |
| N13 | Perder a agenda sem backup restaurável | NFR-03, NFR-04 |
| N14 | Link divulgado da barbearia quebrar ao trocar o slug | TEN-03 |
| N15 | Alguém tomar a conta de outro pelo login com Google, usando um e-mail que não é mais dele | AUTH-12, AUTH-14 |

---

## External behavior

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| Resend aceita até 10 requisições/s por time, somadas entre todas as chaves de API; acima disso responde 429 com `retry-after` | doc | 2026-12-23 https://resend.com/docs/api-reference/rate-limit |
| Plano grátis do Resend: 3.000 e-mails/mês e 100 e-mails/dia (zera à meia-noite UTC); acima, 429 `daily_quota_exceeded` ou `monthly_quota_exceeded` | doc | 2026-12-23 https://resend.com/pricing e https://resend.com/docs/api-reference/rate-limit |
| `Idempotency-Key` no envio do Resend fica guardada 24 h: a mesma chave com o mesmo conteúdo devolve a mesma resposta sem reenviar; com conteúdo diferente, 409 `invalid_idempotent_request` | doc | 2026-12-23 https://resend.com/docs/dashboard/emails/idempotency-keys |
| Sem domínio verificado, o Resend só envia para o e-mail do dono da conta; enviar para clientes exige verificar o domínio | doc | 2026-12-23 https://resend.com/docs/knowledge-base/403-error-resend-dev-domain |
| Google: o `sub` é único, nunca muda e nunca é reutilizado; o `email` pode mudar e não deve ser o identificador da conta | doc | 2026-12-23 https://developers.google.com/identity/openid-connect/openid-connect |
| Google só é autoridade sobre o e-mail quando ele termina em `@gmail.com` ou o token traz `hd` (Google Workspace); fora disso, `email_verified` pode ser `true` mesmo que a posse do e-mail tenha mudado | doc | 2026-12-23 https://developers.google.com/identity/gsi/web/guides/verify-google-id-token |
| O ID token do Google vale só com assinatura do Google, `aud` igual ao client ID, `iss` igual a `accounts.google.com` ou `https://accounts.google.com` e `exp` no futuro; o `verify_oauth2_token` do Python não confere o `iss` | doc | 2026-12-23 https://developers.google.com/identity/gsi/web/guides/verify-google-id-token |
| Sentry: `traces_sample_rate` amostra só os traces; os erros vão todos (`sample_rate` padrão 1.0) | doc | 2026-12-23 https://docs.sentry.io/platforms/python/configuration/sampling/ |
| Sentry, por padrão, envia IP, dados do usuário, cookies, corpo das requisições, variáveis locais e parâmetros de SQL; cada item é desligado pela opção `data_collection` | doc, test | 2026-12-23 https://docs.sentry.io/platforms/python/data-management/data-collected/; `backend/tests/integration/test_errors.py::test_logs_enviados_ao_sentry_saem_sem_dados_pessoais` |
| Plano grátis do Sentry (Developer): 1 usuário, 5 mil erros e 5 milhões de spans por mês, sem pagamento por uso | doc | 2026-12-23 https://sentry.io/pricing/ |
| Plano grátis do UptimeRobot: 50 monitores, checagem a cada 5 min, uso comercial permitido; HTTP 2xx/3xx conta como no ar, timeout padrão de 30 s e até 3 novas tentativas antes de marcar fora do ar | doc | 2026-12-23 https://uptimerobot.com/pricing/ e https://help.uptimerobot.com/en/articles/11358466-how-to-debug-a-monitor-showing-as-down-in-uptimerobot |
| Plano grátis do UptimeRobot manda e-mail quando o monitor cai e quando volta (NFR-09) | assumed | blocks: Answers Q11 - nenhuma página oficial diz se o e-mail está no plano grátis (tentadas https://uptimerobot.com/pricing/, https://uptimerobot.com/pricing.md e a central de ajuda) |
| Backblaze B2 e Cloudflare R2: 10 GB grátis e API compatível com S3 (endpoint + chaves de acesso) | doc | 2026-12-23 https://www.backblaze.com/cloud-storage/pricing, https://www.backblaze.com/docs/cloud-storage-s3-compatible-api, https://developers.cloudflare.com/r2/pricing/, https://developers.cloudflare.com/r2/api/s3/api/ |
| Para apagar backups antigos: o B2 guarda versões antigas sempre e só aceita regra de ciclo de vida pelo console ou pela API nativa; o R2 não tem versionamento e aceita regra de ciclo de vida pela API S3 | doc | 2026-12-23 https://www.backblaze.com/docs/cloud-storage-s3-compatible-api-bucket-versions e https://developers.cloudflare.com/r2/api/s3/api/ |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Forma de pagamento no MVP | Todo agendamento é "pagar no local"; a página não mostra opção online | Stripe adiado para a fase 2 | y |
| Limites por plano no MVP | Nenhum: barbeiros e agendamentos ilimitados para toda barbearia; sem selo de plano na página | Planos adiados para a fase 2 | y |
| Login do cliente no MVP | Código por e-mail ou Google; sem WhatsApp e sem Sign in with Apple | WhatsApp e app adiados | y |
| Falta recorrente no MVP | `NO_SHOW` só fica registrado; nenhuma restrição ao cliente | A restrição exige pagamento online | y |
| Sessão de login | Sessão guardada no banco + cookie httpOnly, `Secure`, `SameSite=Lax`, validade 30 dias | Site e API no mesmo domínio; mais simples que JWT (D7) | y |
| Infra | 1 VPS Hostinger (Brasil) com Docker Compose: Caddy, site, API, worker, Redis, PostgreSQL; DNS na Cloudflare | Decisão do usuário em 2026-11-26 (D15) | y |
| Backup | `pg_dump` diário enviado para Backblaze B2 ou Cloudflare R2; restauração testada todo mês | Banco na VPS exige backup fora dela (D15) | y |
| Provedor de e-mail | Resend, com SPF/DKIM no domínio próprio | Faixa gratuita e API simples | y |
| Painel do barbeiro | Atualiza por polling a cada 30 s | Simplificação aceita (D8) | y |
| Prévia do link | FastAPI devolve `index.html` com meta tags Open Graph preenchidas em `/{slug}` | Prévia no WhatsApp sem servidor Node (D9) | y |

**Open questions:**

- Q11 (blocks NFR-09 apenas): o plano grátis do UptimeRobot manda e-mail quando o monitor cai e quando volta? Resolvida na T69, que derruba a API em produção e confere o e-mail; se não chegar, o alerta vai por outro canal do plano grátis (ex.: Discord).

---

## Answers

Perguntas da migração do plano (2026-12-23), respondidas pelo usuário:

- Q1 Fuso horário (cada barbearia com fuso IANA, padrão `America/Sao_Paulo`; horários em UTC no banco, exibidos no fuso da barbearia): "Confirmo (Recomendado)" - criteria AGD-01, REL-01, Edge Cases (troca de dia no fuso)
- Q2 Idioma e moeda (só pt-BR e BRL): "Só pt-BR e BRL (Recomendado)" - Out of Scope
- Q3 Múltiplas unidades (cada unidade é uma barbearia separada; o dono alterna por seletor no painel): "Confirmo (Recomendado)" - criteria TEN-10
- Q4 Onboarding (conta → 2FA → nome, slug, endereço, fuso e logo → primeiro serviço → jornada própria → página no ar): "Confirmo (Recomendado)" - criteria TEN-01
- Q5 Slug (3 a 40 caracteres a-z, 0-9 e hífen; único; sem palavras reservadas; troca 1 vez a cada 30 dias com o link antigo redirecionando): "Confirmo (Recomendado)" - criteria TEN-02, TEN-03, TEN-04
- Q6 Admin da plataforma (listar e buscar barbearias, suspender ou reativar por abuso, ver o registro de auditoria; sem dados pessoais de clientes, só contagens): "Confirmo (Recomendado)" - criteria ADM-01, ADM-02, ADM-03, AUTH-11
- Q7 Feriados (bloqueios avulsos criados pelo dono; sem calendário automático): "Confirmo (Recomendado)" - criteria AGD-01, Edge Cases (bloqueio sobre agendamentos), Out of Scope
- Q8 Cancelamento após o início (cliente recebe 409; o barbeiro marca concluído ou no-show): "Confirmo (Recomendado)" - criteria CAN-02, CAN-09
- Q9 Efeito da suspensão (página pública mostra "Barbearia indisponível" e recusa novos agendamentos; agendamentos já marcados continuam; dono e barbeiros seguem no painel; reativar volta ao normal): "Página fora, painel aberto (Recomendado)" - criteria ADM-02
- Q10 O que nunca pode acontecer (lista de 14 itens proposta): "Aprovo a lista (Recomendado)" - criteria AUTH-02, AUTH-03, AUTH-05, AUTH-07, AUTH-08, AUTH-09, AUTH-10, AUTH-11, ADM-01, AGD-05, AGD-11, NFR-01, CAN-02, CAN-09, NOT-04, NOT-07, NFR-03, NFR-04, NFR-08, LGPD-01, TEN-03 (Must never N1–N14)
- Q11 Alerta por e-mail do UptimeRobot no plano grátis (nenhuma página oficial confirma): "Conferir na T69 (Recomendado)" - criteria NFR-09; Open questions Q11
- Q12 Login com Google num e-mail que não é do Google (`email_verified` só é confiável para `@gmail.com` ou com `hd`): "Vincular só se confiável (Recomendado)" - criteria AUTH-12, AUTH-14; Must never N15
- Q13 Limite do plano grátis do Resend (100 e-mails/dia, 3.000/mês): "Grátis no início, plano pago ao crescer (Recomendado)" - AD-016; criteria NOT-05

## User Stories

### P1: Cadastro e configuração da barbearia ⭐ MVP

**User Story**: As a dono, I want cadastrar minha barbearia com equipe, serviços e jornadas so that minha página pública fique pronta para receber agendamentos.

**Why P1**: Sem tenant configurado não existe produto.

**Acceptance Criteria**:

1. **TEN-01** WHEN o dono conclui o onboarding (conta → 2FA → nome, slug, endereço, fuso e logo → primeiro serviço → jornada própria) THEN o sistema SHALL criar a barbearia com página pública ativa em `/{slug}`.
2. **TEN-02** IF o slug informado já existe, é reservado ou não casa `^[a-z0-9-]{3,40}$` THEN o sistema SHALL rejeitar com a mensagem "Endereço indisponível" sem criar a barbearia.
3. **TEN-03** WHEN o dono altera o slug THEN o sistema SHALL responder 301 do slug antigo para o novo por 12 meses.
4. **TEN-04** IF o dono tenta alterar o slug menos de 30 dias após a última alteração THEN o sistema SHALL rejeitar a alteração.
5. **TEN-05** WHEN o dono envia convite a um e-mail THEN o sistema SHALL enviar link de convite válido por 7 dias.
6. **TEN-06** IF um convite expirado ou já usado é aberto THEN o sistema SHALL exibir "Convite inválido" e não criar vínculo.
7. **TEN-07** WHEN o dono salva a jornada semanal de um barbeiro THEN o sistema SHALL rejeitar faixas sobrepostas.
8. **TEN-08** WHEN o dono personaliza logo, capa e cor de destaque THEN a página pública SHALL exibi-los no próximo carregamento.
9. **TEN-09** WHEN a URL `/{slug}` é requisitada THEN o sistema SHALL devolver HTML com `og:title` igual ao nome da barbearia e `og:image` igual à capa, ou ao logo quando não há capa.
10. **TEN-10** WHILE o usuário é membro de mais de uma barbearia o painel SHALL oferecer um seletor para alternar entre elas, cada uma com equipe, serviços e agenda próprios.

**Independent Test**: Criar barbearia, convidar barbeiro, cadastrar jornada e serviço, abrir `/{slug}` e ver o serviço listado; colar o link no WhatsApp e ver nome e imagem.

---

### P1: Serviços e preços ⭐ MVP

**User Story**: As a dono, I want cadastrar serviços com preço e duração, inclusive por barbeiro, so that a agenda e o preço reflitam a realidade da casa.

**Why P1**: Slots dependem de duração; o cliente decide pelo preço.

**Acceptance Criteria**:

1. **SRV-01** WHEN o dono cria um serviço THEN o sistema SHALL exigir nome, duração múltipla de 15 min entre 15 e 240 min, preço ≥ R$ 0 e categoria em {Cabelo, Barba, Combo, Outros}.
2. **SRV-02** WHEN o dono define override de preço ou duração para um barbeiro THEN o sistema SHALL usar o override para agendamentos com aquele barbeiro.
3. **SRV-03** WHEN o dono desabilita um barbeiro para um serviço THEN o sistema SHALL excluir aquele barbeiro dos slots daquele serviço.
4. **SRV-04** WHEN um agendamento é criado THEN o sistema SHALL gravar preço e duração vigentes no agendamento (preço congelado).
5. **SRV-05** WHEN o dono altera o preço de um serviço THEN o sistema SHALL manter o preço dos agendamentos já criados.
6. **SRV-06** WHEN o dono desativa um serviço THEN o sistema SHALL removê-lo da página pública e manter seus agendamentos futuros.
7. **SRV-07** IF o dono tenta excluir um serviço com agendamentos THEN o sistema SHALL recusar e oferecer desativação.

**Independent Test**: Criar serviço com override para um barbeiro, agendar com ele, mudar o preço base e conferir que o agendamento manteve o valor.

---

### P1: Agendamento pelo cliente ⭐ MVP

**User Story**: As a cliente, I want escolher serviço, barbeiro e horário livre so that eu agende sem trocar mensagens.

**Why P1**: É o núcleo do produto.

**Acceptance Criteria**:

1. **AGD-01** The system SHALL calcular slots a partir da jornada e dos bloqueios do barbeiro menos agendamentos ocupantes, em grade de 15 minutos, no fuso da barbearia.
2. **AGD-02** The system SHALL oferecer apenas slots com início ≥ agora + antecedência mínima (padrão 2 h) e ≤ hoje + antecedência máxima (padrão 30 dias).
3. **AGD-03** WHEN o cliente agenda THEN o sistema SHALL exigir que ele escolha um barbeiro habilitado para o serviço, sem opção "qualquer um".
4. **AGD-04** WHEN a página pública lista um serviço THEN o sistema SHALL exibir o preço exato se todos os barbeiros habilitados cobram o mesmo, ou "a partir de" o menor preço entre eles se os preços diferem, e o preço do barbeiro escolhido antes da confirmação.
5. **AGD-05** The system SHALL garantir no banco que dois agendamentos ocupantes do mesmo barbeiro nunca se sobreponham no tempo.
6. **AGD-06** IF a criação falha por conflito de horário THEN o sistema SHALL responder 409 com a mensagem "Esse horário acabou de ser reservado" e até 3 slots livres mais próximos.
7. **AGD-07** WHEN o cliente confirma o agendamento THEN o sistema SHALL criá-lo em `CONFIRMADO` com forma "Pagar no local".
8. **AGD-08** IF o cliente não está autenticado ao confirmar THEN o sistema SHALL exigir login antes de criar o agendamento, preservando a seleção.
9. **AGD-09** The system SHALL permitir apenas as transições `CONFIRMADO→CONCLUIDO|CANCELADO_CLIENTE|CANCELADO_BARBEARIA|NO_SHOW`.
10. **AGD-10** IF uma transição fora da lista é solicitada THEN o sistema SHALL responder 409 e não alterar o agendamento.
11. **AGD-11** IF a mesma requisição de criação chega duas vezes com o mesmo `Idempotency-Key` THEN o sistema SHALL devolver o mesmo agendamento sem criar outro.

**Independent Test**: Duas abas agendando o mesmo slot ao mesmo tempo → uma confirma, a outra recebe 409 com sugestões.

---

### P1: Cancelamento, remarcação e no-show ⭐ MVP

**User Story**: As a cliente ou barbearia, I want cancelar e remarcar com regras claras so that ninguém seja surpreendido.

**Why P1**: Sem política, a agenda fica cheia de horários fantasmas.

**Acceptance Criteria**:

1. **CAN-01** WHEN o cliente cancela um agendamento antes do início THEN o sistema SHALL movê-lo para `CANCELADO_CLIENTE` sem cobrança.
2. **CAN-02** IF o cliente tenta cancelar depois do início THEN o sistema SHALL responder 409 e não alterar o agendamento.
3. **CAN-03** WHEN a barbearia cancela um agendamento THEN o sistema SHALL movê-lo para `CANCELADO_BARBEARIA`.
4. **CAN-04** WHEN o cliente remarca com antecedência ≥ janela (padrão 4 h) THEN o sistema SHALL mover o agendamento para o novo slot.
5. **CAN-05** IF o cliente tenta remarcar com antecedência < janela THEN o sistema SHALL recusar a remarcação.
6. **CAN-06** WHEN o barbeiro marca no-show até 24 h após o início THEN o sistema SHALL mover o agendamento para `NO_SHOW`.
7. **CAN-07** IF o barbeiro tenta marcar no-show antes do início ou mais de 24 h após o início THEN o sistema SHALL recusar.
8. **CAN-08** WHEN o cliente abre o link de cancelamento do e-mail antes do início do atendimento THEN o sistema SHALL permitir cancelar sem login.
9. **CAN-09** IF o link de cancelamento é aberto após o início do atendimento ou tem assinatura inválida THEN o sistema SHALL exibir "Link expirado".

**Independent Test**: Agendar para daqui a 5 h, remarcar (aceito); agendar para daqui a 3 h, remarcar (recusado); cancelar pelo link do e-mail sem login.

---

### P1: Autenticação e papéis ⭐ MVP

**User Story**: As a usuário, I want entrar de forma rápida e segura conforme meu papel so that eu acesse só o que me cabe.

**Why P1**: Multi-tenant sem isolamento é vazamento de dados.

**Acceptance Criteria**:

1. **AUTH-01** WHEN o cliente solicita código por e-mail THEN o sistema SHALL enviar OTP de 6 dígitos válido por 10 minutos.
2. **AUTH-02** IF um identificador ou IP excede 5 tentativas de login/OTP em 15 minutos THEN o sistema SHALL responder 429 até o fim da janela.
3. **AUTH-03** WHEN o OTP é usado com sucesso THEN o sistema SHALL invalidá-lo para qualquer uso posterior.
4. **AUTH-04** WHEN um dono faz login sem 2FA configurado THEN o sistema SHALL exigir configuração de TOTP antes de acessar o painel.
5. **AUTH-05** WHILE o usuário tem papel de dono o sistema SHALL exigir TOTP válido em todo login.
6. **AUTH-06** WHEN o login conclui THEN o sistema SHALL criar uma sessão no banco e devolver cookie httpOnly, `Secure`, `SameSite=Lax`, com validade de 30 dias.
7. **AUTH-07** WHEN o usuário revoga uma sessão no painel THEN o sistema SHALL responder 401 a requisições com o cookie daquela sessão.
8. **AUTH-08** The system SHALL filtrar toda leitura e escrita de dados de tenant pela barbearia do contexto, com RLS no Postgres como segunda barreira.
9. **AUTH-09** IF um usuário acessa recurso de outra barbearia THEN o sistema SHALL responder 404.
10. **AUTH-10** WHILE o usuário é barbeiro o sistema SHALL negar acesso ao faturamento da casa, a dados de outros barbeiros e às configurações.
11. **AUTH-11** The admin da plataforma SHALL ter acesso negado a dados pessoais de clientes.
12. **AUTH-12** WHEN o usuário entra com Google THEN o sistema SHALL identificar a conta pelo `sub` do Google, vincular a identidade à conta com o mesmo e-mail quando o e-mail termina em `@gmail.com` ou o token traz `hd`, e criar uma conta nova quando não existir conta com esse e-mail.
13. **AUTH-13** WHEN o dono ou barbeiro entra com e-mail e senha corretos THEN o sistema SHALL autenticá-lo comparando com o hash argon2id armazenado.
14. **AUTH-14** IF o e-mail do login com Google já pertence a uma conta e não termina em `@gmail.com` nem traz `hd` THEN o sistema SHALL exigir o código OTP enviado a esse e-mail antes de vincular a identidade Google à conta.

**Independent Test**: Dono da barbearia A tenta GET de agendamento da barbearia B → 404; consulta direta no banco com o role da aplicação e `barbearia_id` de A não retorna linhas de B.

---

### P1: Notificações por e-mail ⭐ MVP

**User Story**: As a cliente, I want ser avisado e lembrado do meu horário so that eu não esqueça nem falte.

**Why P1**: Lembrete é a maior alavanca contra no-show.

**Acceptance Criteria**:

1. **NOT-01** WHEN um agendamento é criado em `CONFIRMADO` THEN o sistema SHALL enviar e-mail de confirmação ao cliente com link de cancelamento.
2. **NOT-02** WHEN faltam 24 horas e 2 horas para um agendamento `CONFIRMADO` THEN o sistema SHALL enviar lembrete por e-mail.
3. **NOT-03** WHEN um agendamento é cancelado ou remarcado THEN o sistema SHALL enviar e-mail ao cliente e ao barbeiro.
4. **NOT-04** IF o cliente desativou lembretes pelo link do e-mail THEN o sistema SHALL suspender lembretes e manter confirmações e cancelamentos.
5. **NOT-05** IF o envio de uma notificação falha THEN o sistema SHALL tentar novamente até 3 vezes com backoff e registrar a falha sem alterar o agendamento.
6. **NOT-06** WHEN um agendamento é criado, cancelado ou alterado THEN o painel do barbeiro e do dono SHALL refletir a mudança sem recarregar a página em até 30 segundos.
7. **NOT-07** The system SHALL não enviar mensagens de marketing.

**Independent Test**: Criar agendamento para daqui a 25 h e avançar o relógio da fila → lembretes de 24 h e 2 h disparam uma vez cada.

---

### P1: Resumo mensal ⭐ MVP

**User Story**: As a dono, I want ver um resumo do mês so that eu saiba quanto a casa atendeu e quanto faltaram.

**Why P1**: Dor real do dono e base para os relatórios completos da fase 2.

**Acceptance Criteria**:

1. **REL-01** WHEN o dono abre o resumo de um mês THEN o sistema SHALL exibir a contagem de agendamentos por status no mês, no fuso da barbearia.
2. **REL-02** The system SHALL calcular o faturamento do mês como a soma do preço congelado dos agendamentos `CONCLUIDO`.
3. **REL-03** The system SHALL calcular a taxa de no-show como `NO_SHOW / (CONCLUIDO + NO_SHOW)` no mês.
4. **REL-04** WHEN o barbeiro marca `CONCLUIDO` um agendamento THEN o sistema SHALL exigir a forma de pagamento em {dinheiro, pix, cartão}.
5. **REL-05** WHILE o usuário é barbeiro o sistema SHALL exibir apenas os próprios atendimentos no resumo.

**Independent Test**: Seed com 10 concluídos (R$ 50) e 2 no-shows → faturamento R$ 500,00 e taxa de no-show 16,7%.

---

### P1: Privacidade e LGPD ⭐ MVP

**User Story**: As a cliente, I want controlar meus dados so that eu confie na plataforma.

**Why P1**: Exigência legal.

**Acceptance Criteria**:

1. **LGPD-01** WHEN o cliente solicita exclusão de conta e confirma por OTP THEN o sistema SHALL cancelar agendamentos futuros e anonimizar os dados pessoais em até 15 dias.
2. **LGPD-02** The system SHALL manter agendamentos passados de contas excluídas com cliente exibido como "Cliente removido".
3. **LGPD-03** WHEN o cliente solicita exportação THEN o sistema SHALL enviar por e-mail, em até 24 horas, um JSON com conta e agendamentos.
4. **LGPD-04** The system SHALL reter registros de atendimento por 5 anos e logs de acesso por 6 meses, apagando o que passar do prazo.
5. **LGPD-05** The system SHALL registrar em audit log mudanças de preço, papel, exportações e exclusões, com autor e data.
6. **LGPD-06** The system SHALL não coletar CPF, data de nascimento ou endereço do cliente.

**Independent Test**: Cliente com 1 agendamento passado e 1 futuro exclui a conta → futuro cancelado, passado aparece como "Cliente removido", e-mail sem PII após o job de anonimização.

---

### P1: Admin da plataforma ⭐ MVP

**User Story**: As a admin da plataforma, I want encontrar e suspender barbearias que abusam do serviço so that a plataforma continue confiável, sem eu acessar dados pessoais de clientes.

**Why P1**: Sem um jeito de suspender, um caso de abuso exige mexer direto no banco de produção.

**Acceptance Criteria**:

1. **ADM-01** WHEN o admin lista ou busca barbearias por nome ou slug THEN o sistema SHALL mostrar nome, slug, situação (ativa ou suspensa), data de criação e contagens de membros e agendamentos, sem dados pessoais de clientes.
2. **ADM-02** WHILE uma barbearia está suspensa o sistema SHALL mostrar "Barbearia indisponível" em `/{slug}` e recusar novos agendamentos, mantendo os agendamentos já marcados e o acesso de dono e barbeiros ao painel; WHEN o admin reativa a barbearia THEN a página pública SHALL voltar a aceitar agendamentos.
3. **ADM-03** WHEN o admin abre o registro de auditoria THEN o sistema SHALL listar as entradas do audit log (LGPD-05) e as suspensões e reativações, com autor e data.

**Independent Test**: Admin busca uma barbearia pelo slug, suspende, confere o efeito, reativa e vê as duas ações no registro de auditoria.

---

### P1: Operação e confiabilidade ⭐ MVP

**User Story**: As a plataforma, I want aguentar disputas sem duplicar agendamentos e recuperar dados após falha so that crescer não quebre a confiança.

**Why P1**: Uma VPS única exige backup e prova de concorrência.

**Acceptance Criteria**:

1. **NFR-01** WHEN 20 requisições simultâneas tentam o mesmo slot THEN o sistema SHALL confirmar exatamente 1 e responder 409 às demais.
2. **NFR-02** WHEN um agendamento ou bloqueio altera a agenda de um barbeiro em um dia THEN o sistema SHALL invalidar o cache de slots daquele barbeiro e dia.
3. **NFR-03** WHEN o job diário de backup roda THEN o sistema SHALL enviar o dump do banco para um storage fora da VPS.
4. **NFR-04** WHEN o script de restauração roda sobre o último backup THEN o sistema SHALL restaurar o banco num container limpo e passar o smoke test.
5. **NFR-05** IF a API lança uma exceção não tratada THEN o sistema SHALL responder 500 sem detalhes internos e registrar o erro no Sentry.
6. **NFR-06** WHILE o Sentry está configurado (`SENTRY_DSN` definido) THE sistema SHALL enviar ao Sentry o trace de 10% das requisições da API (`traces_sample_rate` = 0.1).
7. **NFR-07** WHEN a API escreve um log THEN o sistema SHALL escrever uma linha JSON no stdout com horário, nível, origem e mensagem.
8. **NFR-08** IF um log contém um e-mail ou um telefone THEN o sistema SHALL trocá-lo por `[removido]` antes de escrever; os logs identificam pessoas e registros só por ID.
9. **NFR-09** WHEN o `/api/health` de produção deixa de responder 200 THEN o monitor externo (UptimeRobot) SHALL avisar o dono por e-mail.

**Independent Test**: Rodar o cenário k6 `contention.js` → 1 sucesso, 19 × 409, zero duplicados no banco.

---

### P3: Pagamento online do cliente (Stripe Connect) — fase 2

**User Story**: As a dono, I want receber online pelos agendamentos so that eu reduza no-show e receba direto na minha conta.

**Why P3**: Adiado para a fase 2 (dev solo). Critérios preservados da versão de 2026-11-22.

**Acceptance Criteria**:

1. **PAG-01** WHEN o dono clica "Conectar Stripe" THEN o sistema SHALL criar conta Connect Express e redirecionar ao onboarding hospedado pelo Stripe.
2. **PAG-02** WHILE a conta conectada não tem `charges_enabled` o sistema SHALL manter a barbearia no modo "Só no local".
3. **PAG-03** WHERE a barbearia está no modo "Cliente escolhe" the system SHALL exibir as formas "Pagar agora" (pré-selecionada) e "Pagar no local" antes da confirmação.
4. **PAG-04** WHEN o cliente confirma com a forma "Pagar agora" THEN o sistema SHALL criar o agendamento em `PENDENTE_PAGAMENTO` com expiração em 10 minutos.
5. **PAG-05** WHILE o agendamento está em `PENDENTE_PAGAMENTO` o sistema SHALL tratá-lo como ocupante do horário.
6. **PAG-06** WHEN a expiração de um `PENDENTE_PAGAMENTO` é atingida sem pagamento THEN o sistema SHALL movê-lo para `EXPIRADO` e liberar o horário.
7. **PAG-07** WHEN o webhook de pagamento bem-sucedido chega para um agendamento `PENDENTE_PAGAMENTO` THEN o sistema SHALL movê-lo para `CONFIRMADO`.
8. **PAG-08** IF o webhook de pagamento bem-sucedido chega para um agendamento `EXPIRADO` THEN o sistema SHALL emitir reembolso integral e notificar o cliente.
9. **PAG-09** The system SHALL processar cada evento de webhook no máximo uma vez, identificado pelo id do evento.
10. **PAG-10** IF a assinatura do webhook é inválida THEN o sistema SHALL responder 400 e não processar o evento.
11. **PAG-11** The system SHALL nunca receber, armazenar ou registrar em log dados de cartão.
12. **PAG-12** WHEN o cliente cancela um agendamento pago online com antecedência ≥ janela THEN o sistema SHALL emitir reembolso integral.
13. **PAG-13** WHEN o cliente cancela um agendamento pago online com antecedência < janela THEN o sistema SHALL cancelar sem reembolso.
14. **PAG-14** WHEN a barbearia cancela um agendamento pago online THEN o sistema SHALL emitir reembolso integral.
15. **PAG-15** WHEN um cliente com 2 `NO_SHOW` nos últimos 90 dias agenda numa barbearia "Cliente escolhe" THEN o sistema SHALL oferecer apenas "Pagar agora".
16. **PAG-16** WHERE pagamento online está habilitado o sistema SHALL rejeitar preço de serviço menor que R$ 5,00.
17. **PAG-17** WHERE a flag Pix está ligada e a conta conectada tem a capability Pix ativa o sistema SHALL oferecer Pix.

**Independent Test**: Em modo teste do Stripe, agendar com cartão de teste → webhook confirma → `CONFIRMADO`; reenviar o mesmo evento → nenhum efeito.

---

### P3: Planos, freemium e downgrade — fase 2

**User Story**: As a plataforma, I want cobrar assinatura com plano gratuito limitado so that barbearias validem de graça e paguem para crescer.

**Why P3**: Adiado para a fase 2. Critérios preservados da versão de 2026-11-22.

**Acceptance Criteria**:

1. **PLN-01** WHEN o dono assina Pro ou Plus na web THEN o sistema SHALL criar assinatura no Stripe Billing e aplicar o plano ao receber o webhook de assinatura ativa.
2. **PLN-02** WHILE a barbearia está no plano Free o sistema SHALL impedir mais de 1 barbeiro ativo.
3. **PLN-03** WHILE a barbearia está no plano Pro o sistema SHALL impedir mais de 5 barbeiros ativos.
4. **PLN-04** WHEN a contagem mensal de uma barbearia Free atinge 16 THEN o sistema SHALL notificar o dono (80%).
5. **PLN-05** WHEN a contagem mensal de uma barbearia Free atinge 20 THEN o sistema SHALL notificar o dono e ocultar os slots do mês com "Agenda indisponível online".
6. **PLN-06** IF a barbearia Free já tem 20 agendamentos no mês THEN o sistema SHALL recusar novos agendamentos com 403 e manter os existentes.
7. **PLN-07** WHEN uma cobrança de assinatura falha THEN o sistema SHALL marcar a barbearia em carência por 7 dias e exibir banner ao dono.
8. **PLN-08** WHEN a carência termina sem pagamento THEN o sistema SHALL rebaixar a barbearia para Free.
9. **PLN-09** WHEN uma barbearia é rebaixada com mais barbeiros ativos que o limite THEN o sistema SHALL pedir ao dono que escolha quais permanecem ativos.
10. **PLN-10** IF o dono não escolhe em 48 horas THEN o sistema SHALL manter ativo o barbeiro com mais agendamentos nos últimos 30 dias.
11. **PLN-11** WHILE a barbearia está no plano Free a página pública SHALL exibir o selo da plataforma.

**Independent Test**: Barbearia Pro com 3 barbeiros; simular falha de cobrança e avançar 7 dias → Free; após 48 h sem escolha, só o barbeiro mais ocupado fica ativo.

---

### P3: WhatsApp — fase 2

**User Story**: As a cliente, I want receber código e lembretes no WhatsApp so that eu use o canal que já leio.

**Why P3**: Adiado para a fase 2 (verificação Meta e templates).

**Acceptance Criteria**:

1. **WPP-01** WHEN o cliente solicita código por WhatsApp THEN o sistema SHALL enviar OTP de 6 dígitos pelo template `auth_code`.
2. **WPP-02** IF o envio por WhatsApp falha THEN o sistema SHALL oferecer "Receber por e-mail" na mesma tela.
3. **WPP-03** WHEN faltam 24 horas e 2 horas para um agendamento `CONFIRMADO` de cliente com canal WhatsApp THEN o sistema SHALL enviar lembrete por WhatsApp.
4. **WPP-04** IF o cliente respondeu "SAIR" no WhatsApp THEN o sistema SHALL suspender lembretes e manter confirmações.

**Independent Test**: Com número de teste da Meta, pedir OTP por WhatsApp e entrar.

---

### P3: App mobile — fase 2

**User Story**: As a cliente ou barbeiro, I want um app nas lojas so that eu agende e acompanhe a agenda com push.

**Why P3**: Adiado para a fase 2. A web responsiva (PWA) cobre o MVP.

**Acceptance Criteria**:

1. **APP-01** WHERE o app iOS oferece login com Google o app SHALL oferecer Sign in with Apple.
2. **APP-02** WHERE o app está instalado com permissão de push o sistema SHALL enviar push ao barbeiro para novo agendamento e cancelamento.
3. **APP-03** The app mobile SHALL oferecer exclusão de conta sem sair do app.
4. **APP-04** The app mobile SHALL não oferecer compra ou troca de plano.

**Independent Test**: Build de preview instalada; barbeiro recebe push ao criar agendamento pela web.

---

### P3: Relatórios completos e encerramento — fase 2

**User Story**: As a dono, I want relatórios detalhados e comissão so that eu pague a equipe sem planilha.

**Why P3**: Adiado para a fase 2.

**Acceptance Criteria**:

1. **RPT-01** The system SHALL calcular ocupação por barbeiro como minutos ocupados por `CONFIRMADO`/`CONCLUIDO` sobre minutos da jornada no período.
2. **RPT-02** The system SHALL calcular comissão do barbeiro como percentual configurado × soma do preço congelado dos seus `CONCLUIDO` no período.
3. **RPT-03** WHERE a barbearia está no plano Plus o sistema SHALL permitir exportar o relatório em CSV.
4. **RPT-04** WHEN uma barbearia encerra a conta THEN o sistema SHALL desativar a página pública imediatamente e anonimizar dados não financeiros após 90 dias.
5. **RPT-05** WHILE o sistema recebe 2.000 usuários simultâneos no cenário k6 de referência a consulta de slots SHALL manter p95 < 300 ms.

**Independent Test**: Seed com 10 concluídos (R$ 50) para barbeiro com 40% → comissão R$ 200,00.

---

## Edge Cases

- IF o relógio do cliente está errado THEN o sistema SHALL usar sempre o horário do servidor para antecedência e janelas.
- IF um bloqueio é criado sobre agendamentos existentes THEN o sistema SHALL recusar o bloqueio e listar os agendamentos conflitantes.
- IF o barbeiro é inativado com agendamentos futuros THEN o sistema SHALL mantê-los e exibir aviso ao dono.
- WHEN um slot cruza a troca de dia no fuso da barbearia THEN o sistema SHALL contar o agendamento no dia de início.
- IF o serviço tem duração maior que o restante da jornada THEN o sistema SHALL não oferecer aquele slot.
- IF o cliente agenda no mesmo horário em barbearias diferentes THEN o sistema SHALL permitir (não há restrição cross-tenant).
- IF o slug requisitado em `/{slug}` não existe THEN o sistema SHALL responder 404 com a página "Barbearia não encontrada".

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| TEN-01 | P1: Cadastro | Tasks | Pending |
| TEN-02 | P1: Cadastro | Tasks | Implementing |
| TEN-03 | P1: Cadastro | Tasks | Pending |
| TEN-04 | P1: Cadastro | Tasks | Pending |
| TEN-05 | P1: Cadastro | Tasks | Pending |
| TEN-06 | P1: Cadastro | Tasks | Pending |
| TEN-07 | P1: Cadastro | Tasks | Implementing |
| TEN-08 | P1: Cadastro | Tasks | Pending |
| TEN-09 | P1: Cadastro | Tasks | Pending |
| TEN-10 | P1: Cadastro | Tasks | Pending |
| SRV-01 | P1: Serviços | Tasks | Implementing |
| SRV-02 | P1: Serviços | Tasks | Implementing |
| SRV-03 | P1: Serviços | Tasks | Pending |
| SRV-04 | P1: Serviços | Tasks | Pending |
| SRV-05 | P1: Serviços | Tasks | Pending |
| SRV-06 | P1: Serviços | Tasks | Pending |
| SRV-07 | P1: Serviços | Tasks | Pending |
| AGD-01 | P1: Agendamento | Tasks | Implementing |
| AGD-02 | P1: Agendamento | Tasks | Implementing |
| AGD-03 | P1: Agendamento | Tasks | Pending |
| AGD-04 | P1: Agendamento | Tasks | Implementing |
| AGD-05 | P1: Agendamento | Tasks | Pending |
| AGD-06 | P1: Agendamento | Tasks | Pending |
| AGD-07 | P1: Agendamento | Tasks | Pending |
| AGD-08 | P1: Agendamento | Tasks | Pending |
| AGD-09 | P1: Agendamento | Tasks | Implementing |
| AGD-10 | P1: Agendamento | Tasks | Pending |
| AGD-11 | P1: Agendamento | Tasks | Pending |
| CAN-01 | P1: Cancelamento | Tasks | Pending |
| CAN-02 | P1: Cancelamento | Tasks | Pending |
| CAN-03 | P1: Cancelamento | Tasks | Pending |
| CAN-04 | P1: Cancelamento | Tasks | Implementing |
| CAN-05 | P1: Cancelamento | Tasks | Implementing |
| CAN-06 | P1: Cancelamento | Tasks | Implementing |
| CAN-07 | P1: Cancelamento | Tasks | Implementing |
| CAN-08 | P1: Cancelamento | Tasks | Pending |
| CAN-09 | P1: Cancelamento | Tasks | Pending |
| AUTH-01 | P1: Autenticação | Tasks | Implementing |
| AUTH-02 | P1: Autenticação | Tasks | Implementing |
| AUTH-03 | P1: Autenticação | Tasks | Implementing |
| AUTH-04 | P1: Autenticação | Tasks | Pending |
| AUTH-05 | P1: Autenticação | Tasks | Pending |
| AUTH-06 | P1: Autenticação | Tasks | Implementing |
| AUTH-07 | P1: Autenticação | Tasks | Pending |
| AUTH-08 | P1: Autenticação | Tasks | Implementing |
| AUTH-09 | P1: Autenticação | Tasks | Implementing |
| AUTH-10 | P1: Autenticação | Tasks | Pending |
| AUTH-11 | P1: Autenticação | Tasks | Pending |
| AUTH-12 | P1: Autenticação | Tasks | Pending |
| AUTH-13 | P1: Autenticação | Tasks | Pending |
| AUTH-14 | P1: Autenticação | Tasks | Pending |
| NOT-01 | P1: Notificações | Tasks | Pending |
| NOT-02 | P1: Notificações | Tasks | Pending |
| NOT-03 | P1: Notificações | Tasks | Pending |
| NOT-04 | P1: Notificações | Tasks | Pending |
| NOT-05 | P1: Notificações | Tasks | Pending |
| NOT-06 | P1: Notificações | Tasks | Pending |
| NOT-07 | P1: Notificações | Tasks | Pending |
| REL-01 | P1: Resumo mensal | Tasks | Pending |
| REL-02 | P1: Resumo mensal | Tasks | Implementing |
| REL-03 | P1: Resumo mensal | Tasks | Implementing |
| REL-04 | P1: Resumo mensal | Tasks | Pending |
| REL-05 | P1: Resumo mensal | Tasks | Pending |
| LGPD-01 | P1: Privacidade | Tasks | Pending |
| LGPD-02 | P1: Privacidade | Tasks | Pending |
| LGPD-03 | P1: Privacidade | Tasks | Pending |
| LGPD-04 | P1: Privacidade | Tasks | Pending |
| LGPD-05 | P1: Privacidade | Tasks | Pending |
| LGPD-06 | P1: Privacidade | Tasks | Pending |
| ADM-01 | P1: Admin da plataforma | Tasks | Pending |
| ADM-02 | P1: Admin da plataforma | Tasks | Pending |
| ADM-03 | P1: Admin da plataforma | Tasks | Pending |
| NFR-01 | P1: Operação | Tasks | Pending |
| NFR-02 | P1: Operação | Tasks | Pending |
| NFR-03 | P1: Operação | Tasks | Pending |
| NFR-04 | P1: Operação | Tasks | Pending |
| NFR-05 | P1: Operação | Tasks | Implementing |
| NFR-06 | P1: Operação | Tasks | Implementing |
| NFR-07 | P1: Operação | Tasks | Implementing |
| NFR-08 | P1: Operação | Tasks | Implementing |
| NFR-09 | P1: Operação | Tasks | Pending |
| PAG-01 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-02 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-03 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-04 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-05 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-06 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-07 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-08 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-09 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-10 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-11 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-12 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-13 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-14 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-15 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-16 | P3: Pagamento online | - | Deferred (fase 2) |
| PAG-17 | P3: Pagamento online | - | Deferred (fase 2) |
| PLN-01 | P3: Planos | - | Deferred (fase 2) |
| PLN-02 | P3: Planos | - | Deferred (fase 2) |
| PLN-03 | P3: Planos | - | Deferred (fase 2) |
| PLN-04 | P3: Planos | - | Deferred (fase 2) |
| PLN-05 | P3: Planos | - | Deferred (fase 2) |
| PLN-06 | P3: Planos | - | Deferred (fase 2) |
| PLN-07 | P3: Planos | - | Deferred (fase 2) |
| PLN-08 | P3: Planos | - | Deferred (fase 2) |
| PLN-09 | P3: Planos | - | Deferred (fase 2) |
| PLN-10 | P3: Planos | - | Deferred (fase 2) |
| PLN-11 | P3: Planos | - | Deferred (fase 2) |
| WPP-01 | P3: WhatsApp | - | Deferred (fase 2) |
| WPP-02 | P3: WhatsApp | - | Deferred (fase 2) |
| WPP-03 | P3: WhatsApp | - | Deferred (fase 2) |
| WPP-04 | P3: WhatsApp | - | Deferred (fase 2) |
| APP-01 | P3: App mobile | - | Deferred (fase 2) |
| APP-02 | P3: App mobile | - | Deferred (fase 2) |
| APP-03 | P3: App mobile | - | Deferred (fase 2) |
| APP-04 | P3: App mobile | - | Deferred (fase 2) |
| RPT-01 | P3: Relatórios completos | - | Deferred (fase 2) |
| RPT-02 | P3: Relatórios completos | - | Deferred (fase 2) |
| RPT-03 | P3: Relatórios completos | - | Deferred (fase 2) |
| RPT-04 | P3: Relatórios completos | - | Deferred (fase 2) |
| RPT-05 | P3: Relatórios completos | - | Deferred (fase 2) |

**ID format:** `[CATEGORIA]-[NN]`, onde NN é o número do critério dentro da story (ex.: `AGD-05` = critério 5 de Agendamento). Os IDs foram renumerados na revisão de 2026-11-26; nenhuma task tinha sido executada.

**Coverage:** 72 P1 total, 72 mapped to tasks (ver `## Checks` em tasks.md), 0 unmapped. 41 critérios P3 adiados.

---

## Success Criteria

- [ ] Fluxo ponta a ponta (cadastro → agendamento → e-mail de confirmação → lembrete → conclusão → resumo do mês) demonstrável na web, no celular e no desktop.
- [ ] Cenário k6 de contenção: 0 duplicados.
- [ ] Teste de isolamento entre tenants: 0 vazamentos.
- [ ] Restauração do backup testada com sucesso antes do lançamento.
