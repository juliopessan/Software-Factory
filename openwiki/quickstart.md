---
type: orientation-guide
title: Quickstart
description: Orientação de entrada do repositório pedidos-demo (produto de exemplo operado pela Software Factory) e mapa para as páginas da wiki.
tags: [quickstart, orientacao, pedidos-demo, software-factory]
sources:
  - resource: repo://README.md
  - resource: repo://CLAUDE.md
  - id: openwiki-source-164e2da859b5277df81c7d94
    resource: repo://.github/workflows/ci.yml
  - id: openwiki-source-f0713b0ddc621cc598611676
    resource: repo://docs/specs/factory-spec.md
  - id: openwiki-source-5dee345929f96fd5370340ec
    resource: repo://factory/ci_identify.py
verified:
  - by: openwiki/0.9.0
    at: 2026-12-22T01:01:21.711Z
generated: { by: "claude-code", at: "2026-12-22T01:01:21.711Z" }
---

# Quickstart

O repositório junta duas coisas: um **produto de exemplo** (API de pedidos em Python e uma UI estática) e a **Software Factory**, a fábrica de agentes que o opera do pedido até o pull request pronto para revisão e merge no GitHub (sem paradas no terminal). A única ação humana é revisar e mesclar o PR no GitHub.

## Para onde ir

| Quero entender… | Página |
|---|---|
| como o filtro de datas funciona e o que a UI faz | [API de pedidos e UI do filtro](product/orders-api.md) |
| colunas, gates, retentativas e a regra de docs depois do QA | [Estados, gates e retentativas](factory/gates-and-state.md) |
| evidência, desfecho e trilha de auditoria | [Evidência, desfecho e trilha](factory/evidence-and-trail.md) |
| o que cada hook impede | [Hooks e travas de segurança](factory/hooks-and-guards.md) |

## Comandos essenciais

- Rodar a fábrica: `claude --agent chief-of-staff` (o orquestrador precisa ser o agente principal).
- Testes do produto: `python3 -m unittest tests.test_orders tests.test_product_live tests.test_product_screen`. O job `product-tests` do CI os executa, mas é dispensado quando a mudança é só em `openwiki/`, `docs/` ou `README.md`; sem CI observado, ficam `NOT_RUN`.
- Testes da fábrica: `python3 -m unittest discover -s tests`.

## Mapa rápido

`src/api/` é do backend e `src/ui/` do frontend; `factory/` é o núcleo da fábrica; `.claude/` guarda agentes, hooks e comandos; `docs/specs/` guarda as regras (a fonte da verdade).
