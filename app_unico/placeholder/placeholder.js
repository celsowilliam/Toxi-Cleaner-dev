// Troca a chave de abertura (#k=) por uma sessão e mostra o estado do app. Sem dado de jogador, sem armazenamento.
(async () => {
  const el = document.getElementById("estado");
  const chave = new URLSearchParams(location.hash.slice(1)).get("k");
  history.replaceState(null, "", location.pathname);        // a chave sai da barra de endereço
  if (!chave) { el.textContent = "Sem chave de abertura: abra pelo app."; return; }
  const post = (url, corpo, token) => fetch(url, {
    method: "POST",
    headers: Object.assign({ "Content-Type": "application/json" }, token ? { Authorization: "Bearer " + token } : {}),
    body: JSON.stringify(corpo),
  });
  try {
    const s = await post("/api/sessao", { chave });
    if (!s.ok) { el.textContent = "Chave recusada (já usada ou vencida). Feche e abra o app de novo."; return; }
    const { token } = await s.json();
    const e = await (await post("/api/nucleo/estado", {}, token)).json();
    el.textContent = "Conectado. Versão " + e.versao + (e.acoes_reais_ligadas ? "" : " (ações reais desligadas)");
  } catch (_) {
    el.textContent = "Não foi possível falar com o servidor local.";
  }
})();
