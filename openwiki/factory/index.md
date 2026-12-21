# Arquivos

- [Evidência, desfecho e trilha de auditoria](evidence-and-trail.md) - Como a Software Factory registra evidência tipada, trata a evidência de rodadas anteriores, calcula o desfecho de um card, valida relatórios de agentes e mantém uma trilha encadeada por hash.
- [Estados, gates e retentativas da Factory](gates-and-state.md) - As colunas do quadro, as transições permitidas, os três gates (só o de merge exige um humano), o que o card precisa para ir a review, a rodada nova aberta por rework e replan e a regra de docs depois do QA.
- [Hooks e travas de segurança](hooks-and-guards.md) - O que cada hook do harness impede, como o bash_guard analisa comandos (modo principal e estrito), o que o scope_guard permite por coluna e dono, quando os guards bloqueiam ou liberam, o adaptador do Cursor e o que é conferido na proteção da main.
