// Conversa só com o próprio servidor local (127.0.0.1). A chave vem no fragmento da URL aberta pelo app e vale uma
// vez: ela é trocada pela sessão do servidor, que fica no localStorage DESTA origem (127.0.0.1:porta). Assim F5,
// Alt+Tab e várias abas continuam funcionando. Reabrir o app gera outra sessão e a guardada deixa de valer.
const CHAVE_LOCAL = "painel_smurf_sessao";

function lerGuardada() {
  try { return window.localStorage.getItem(CHAVE_LOCAL) || ""; } catch { return ""; }
}
function guardar(valor) {
  try {
    if (valor) window.localStorage.setItem(CHAVE_LOCAL, valor);
    else window.localStorage.removeItem(CHAVE_LOCAL);
  } catch { /* sem localStorage: vale só nesta aba */ }
}

let sessao = lerGuardada();

async function pedir(caminho, opcoes = {}) {
  const r = await fetch(caminho, {
    ...opcoes,
    credentials: "omit",
    headers: { ...(opcoes.headers || {}), ...(sessao ? { "X-Painel": sessao } : {}) },
  });
  const dados = await r.json().catch(() => ({ ok: false, erro: "resposta" }));
  if (r.status === 401 && dados.erro === "sem_sessao") {
    sessao = "";
    guardar("");
  }
  return { status: r.status, ...dados };
}

const post = (caminho, corpo) =>
  pedir(caminho, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo || {}) });

export async function abrirSessao() {
  const chave = new URLSearchParams(window.location.hash.slice(1)).get("k");
  if (window.location.hash) history.replaceState(null, "", window.location.pathname);
  if (chave) {
    const r = await post("/api/sessao", { chave });
    if (r.ok && r.sessao) {
      sessao = r.sessao;
      guardar(sessao);
      return true;
    }
  }
  if (!sessao) sessao = lerGuardada();      // outra aba pode ter aberto a sessão
  if (!sessao) return false;
  const teste = await pedir("/api/estado");
  return teste.status === 200;
}

// Outra aba abriu o painel pelo app: esta aba passa a usar a mesma sessão.
try {
  window.addEventListener("storage", (e) => { if (e.key === CHAVE_LOCAL && e.newValue) sessao = e.newValue; });
} catch { /* ignore */ }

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
// Par da lista: {id, steam_a, steam_b}. Comparar contas: {entrada_a, entrada_b} (texto livre; o app resolve a Steam).
export async function iniciarPar(par, reler = false) {
  const corpo = par.entrada_a != null
    ? { entrada_a: par.entrada_a, entrada_b: par.entrada_b }
    : { id: par.id ?? null, steam_a: par.steam_a, steam_b: par.steam_b };
  const r = await post("/api/par", { ...corpo, ...(reler ? { reler: true } : {}) });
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
