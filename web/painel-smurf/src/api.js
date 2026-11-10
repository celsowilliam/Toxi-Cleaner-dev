// Conversa só com o próprio servidor local (127.0.0.1). A chave vem no fragmento da URL aberta pelo app, vale uma vez
// e é trocada por uma sessão que fica só nesta variável (sem cookie, sem localStorage). Recarregar a página perde a
// sessão: abra de novo pelo app.
let sessao = "";

async function pedir(caminho, opcoes = {}) {
  const r = await fetch(caminho, {
    ...opcoes,
    credentials: "omit",
    headers: { ...(opcoes.headers || {}), ...(sessao ? { "X-Painel": sessao } : {}) },
  });
  const dados = await r.json().catch(() => ({ ok: false, erro: "resposta" }));
  return { status: r.status, ...dados };
}

const post = (caminho, corpo) =>
  pedir(caminho, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo || {}) });

export async function abrirSessao() {
  const chave = new URLSearchParams(window.location.hash.slice(1)).get("k");
  history.replaceState(null, "", window.location.pathname);
  if (!chave) return false;
  const r = await post("/api/sessao", { chave });
  if (!r.ok || !r.sessao) return false;
  sessao = r.sessao;
  return true;
}

export async function estado() {
  const r = await pedir("/api/estado");
  if (r.status === 401) throw new Error("sem_sessao");
  if (!r.ok) throw new Error("falha");
  return r;
}

export const buscar = (filtros) => post("/api/buscar", filtros);
export const cancelar = () => post("/api/cancelar", {});

// Leitura detalhada de um par (EMAC, perfil público do Lobby e admin da GC, só leitura).
// reler: true ignora o cache do servidor (só é enviado quando pedido).
export async function iniciarPar(par, reler = false) {
  const r = await post("/api/par", { id: par.id ?? null, steam_a: par.steam_a, steam_b: par.steam_b, ...(reler ? { reler: true } : {}) });
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

export async function lerPar() {
  const r = await pedir("/api/par");
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

// Cruzamento das partidas das duas contas (só leitura).
export async function iniciarCruzar(par, meses = 3) {
  const r = await post("/api/cruzar", { steam_a: par.steam_a, steam_b: par.steam_b, meses });
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

export async function lerCruzar() {
  const r = await pedir("/api/cruzar");
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}
