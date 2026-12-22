# Arquivos

- [Evidência, desfecho e trilha de auditoria](evidence-and-trail.md) - Como a Software Factory registra evidência tipada, quando uma verificação vence, como trata segredos e falhas de escopo, calcula o desfecho, gera o relatório do card e mantém uma trilha encadeada por hash.
- [Estados, gates e retentativas da Factory](gates-and-state.md) - As colunas do quadro, as transições permitidas, os três gates (só o de merge exige um humano), a versão vista pelo QA e a verificada, a entrega e a prova de merge, o desbloqueio de card, a regra de docs depois do QA e o worktree do card.
- [Hooks e travas de segurança](hooks-and-guards.md) - O que cada hook do harness impede, como o bash_guard analisa comandos (modo principal e estrito) e detecta segredos, o que o scope_guard permite por coluna e dono, quando os guards bloqueiam ou liberam, o adaptador do Cursor e o que é conferido na proteção da main.
