// Filtro de pedidos: envia inicio/fim/cliente para GET /pedidos.
let ultima = 0;

async function carregar(q) {
  const requisicao = ++ultima;
  const r = await fetch("/pedidos?" + q);
  const erro = document.getElementById("erro");
  const vazio = document.getElementById("vazio");
  const lista = document.getElementById("lista");
  if (!r.ok) {
    let msg = "";
    try { msg = (await r.json()).erro || ""; } catch (_) { /* corpo nao-JSON */ }
    if (requisicao !== ultima) return;
    erro.textContent = msg ? "Filtro invalido: " + msg : "Filtro invalido";
    vazio.textContent = "";
    lista.replaceChildren();
    return;
  }
  const { pedidos } = await r.json();
  if (requisicao !== ultima) return;
  erro.textContent = "";
  vazio.textContent = pedidos.length ? "" : "Nenhum pedido encontrado";
  lista.replaceChildren();
  for (const p of pedidos) {
    const li = document.createElement("li");
    const data = p.criado_em.replace(/^(\d+)-(\d+)-(\d+)T(\d+:\d+).*$/, "$3/$2/$1 $4");
    const total = p.total.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    li.textContent = `#${p.id} ${p.cliente} - ${data} - R$ ${total}`;
    lista.appendChild(li);
  }
}

document.getElementById("filtro").addEventListener("submit", (e) => {
  e.preventDefault();
  carregar(new URLSearchParams(new FormData(e.target)).toString());
});

carregar("");
