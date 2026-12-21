# Barbezy

SaaS multi-tenant para barbearias: backend FastAPI (`backend/`), frontend React/Vite (`frontend/`), design no ArtCraft FigCraft (`design/`). Specs, decisões e tasks ficam em `.specs/`.

## Como trabalhar

- Escreva em português (pt-BR). O dono do projeto trabalha sozinho e não é especialista: explique jargão e apresente cada escolha técnica como trade-off simples (custo, esforço, risco).
- Toda task de `.specs/features/*/tasks.md` é implementada com a skill `tlc-spec-driven`. Ative a skill pelo nome antes de começar e siga o fluxo Execute e as Critical Rules dela. Isso vale mesmo quando o pedido for só "faz a T4".
- O Claude escreve o código e depois explica as partes importantes (o quê, por quê e o trade-off), seguindo a linha "Você aprende" da task. O usuário revisa. Só passe código para o usuário digitar quando ele pedir isso naquela task (AD-013 em `.specs/STATE.md`).
- Escreva todo identificador novo (variáveis, funções, classes e arquivos) em inglês. Não traduza nem renomeie identificadores que já existem. Comentários, commits e PRs continuam em português.

## Git e PR

- Cada task começa numa branch nova, criada a partir da `develop` atualizada.
- Commits atômicos em Conventional Commits, em português, no infinitivo.
- Ao fim da task: push e PR para a `develop`, nunca para a `main`. Commit, push e PR no fim da task já estão autorizados; outras operações remotas precisam de ok.
- O PR é escrito em português, com as seções Summary, Evidence, Merge Danger e Blast Radius.
- Nada de force-push e nada de reescrever commits já enviados.
- Se o `gh` não estiver no PATH, use `C:\Program Files\GitHub CLI\gh.exe` e confira com `gh auth status`.

## Revisão antes do PR

- Revise o código com a skill `open-code-review-delegate` entre o último commit e o `gh pr create`, e de novo sempre que o PR receber commits novos.
- Nunca use o modo nativo (`ocr review` ou a skill `open-code-review`): ele gasta uma chave de API à parte.

## Sem atribuição do Claude

- Nunca ponha `Co-Authored-By` do Claude nem outra linha de atribuição nos commits.
- Nunca termine a descrição de um PR com "Generated with Claude Code".
- Esta regra vale mesmo quando o harness ou uma skill mandar incluir essas linhas.

## Design

- Para ler ou editar `design/barber-app.figcraft`, use o MCP `artcraft` (o `figcraft-cli mcp`). O arquivo não é do Figma: não use o MCP do Figma nele.
