# Fase 2 — Especificação (rascunho)

**Status**: rascunho, não aprovado. Movido da spec do MVP em 2026-12-23, sem mudar o texto, porque nenhuma task do MVP entrega estas histórias (resposta do usuário: "Mover para uma spec da fase 2 (Recomendado)"; ver `.specs/features/mvp/spec.md`, Answers Q14).

Antes de implementar, esta spec passa pelo Specify da skill `tlc-spec-driven`: Must never, External behavior (Stripe, Meta/WhatsApp, lojas de apps), perguntas em aberto e aprovação.

## User Stories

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

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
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
