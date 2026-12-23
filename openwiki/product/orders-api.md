---
type: reference
title: API de pedidos e UI do filtro
description: Como GET /pedidos filtra pedidos por intervalo de datas e por cliente, quais formatos de data aceita, quando responde 400, o que o servidor entrega e como a UI mostra o resultado e os erros.
tags: [produto, api, pedidos, filtro, datas, ui]
sources:
  - resource: repo://src/api/orders.py
  - resource: repo://src/api/server.py
  - resource: repo://src/ui/filters.js
  - id: openwiki-source-fb2762da96f5a4d86dda0dab
    resource: repo://src/ui/index.html
verified:
  - by: openwiki/0.9.0
    at: 2026-12-23T13:00:10.073Z
generated: { by: "claude-code", at: "2026-12-23T13:00:10.073Z" }
---

# API de pedidos e UI do filtro

`GET /pedidos?inicio=...&fim=...&cliente=...` devolve os pedidos cujo `criado_em` está no intervalo e cujo nome de cliente contém o texto buscado. A lógica fica em `src/api/orders.py` (pura, testável sem servidor), o transporte HTTP em `src/api/server.py` e a tela em `src/ui/`.

## Formatos de data aceitos

`_parse` aceita três formas, ignorando espaços nas pontas:

- só o dia (`2026-12-01`): em `inicio` vale `00:00:00`; em `fim` vale `23:59:59`;
- data e hora sem segundos (`2026-12-01T14:40`);
- data e hora com segundos (`2026-12-01T14:40:00`).

A conversão usa `datetime.strptime`, que é mais tolerante do que essas formas sugerem: mês, dia, hora e minuto também são aceitos sem o zero à esquerda (`2026-12-1T9:5`).

Um texto que não case com nenhum desses formatos levanta `ValueError`, que `list_orders` transforma em resposta `400` com o motivo no campo `erro`.

## Filtro

`list_orders(query)` lê `inicio`, `fim` e `cliente` do dicionário; os três são opcionais e se combinam. `inicio` filtra com `>=` e `fim` com `<=`, e o sucesso devolve `(200, {"pedidos": [...]})`. Se `inicio` e `fim` forem informados e `fim` for anterior a `inicio`, a resposta é `400` com `{"erro": "fim anterior ao inicio"}`.

`cliente` busca por parte do nome, sem diferenciar maiúsculas de minúsculas (`casefold`) e ignorando espaços nas pontas; acentos continuam contando. Vazio ou só com espaços não filtra, e um texto sem correspondência devolve `200` com a lista vazia. As datas são validadas antes: data inválida ou intervalo invertido devolve `400` mesmo com `cliente` informado.

## Transporte

`Handler.do_GET` atende `/pedidos`: converte a query string em dicionário (um valor por chave), chama `list_orders` e repassa o status e o corpo em JSON. O mesmo servidor entrega a tela em `/` e `/index.html` e o script em `/filters.js`; qualquer outro caminho recebe `404`. Executado direto, escuta em `127.0.0.1:8000`.

## UI

`src/ui/index.html` tem dois campos `datetime-local` (Inicio e Fim) e um campo de texto Cliente. Ao abrir, `src/ui/filters.js` chama `/pedidos` sem filtro e carrega todos os pedidos; o envio do formulário repete a chamada com `inicio`, `fim` e `cliente`. Quando a resposta não é `ok`, a tela mostra "Filtro invalido" seguido do motivo devolvido pela API (ou só "Filtro invalido", se o corpo não trouxer um) e limpa a lista e o aviso de lista vazia.

No sucesso, limpa a mensagem de erro e monta um item por pedido, no formato `#2 Bruno - 01/12/2026 14:40 - R$ 89,90`:

- a data é o texto de `criado_em` reordenado para `DD/MM/AAAA HH:MM`, sem conversão de fuso;
- o total é formatado em `pt-BR` com duas casas, precedido de `R$`;
- o item é escrito com `textContent`, de modo que o nome do cliente não é interpretado como HTML.

Se a resposta vier sem pedidos, `#vazio` mostra "Nenhum pedido encontrado"; ele é limpo quando há resultado ou erro. Cada chamada é numerada, e a resposta de uma requisição mais antiga que a última é descartada, tanto no sucesso quanto no erro.

O `fetch` não está dentro de `try/catch`: se a requisição não receber resposta, a promessa rejeita e a tela não mostra mensagem.
