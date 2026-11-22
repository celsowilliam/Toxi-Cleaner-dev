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
// reler: true ignora o cache do servidor (só é enviado quando pedido). Uma lista de letras (["B"]) reler só essas
// contas; as outras vêm do cache.
// Par da lista: {id, steam_a, steam_b}. Comparar contas: {entradas: [2 a 6 textos]} (o app resolve cada Steam).
export async function iniciarPar(par, reler = false) {
  const corpo = Array.isArray(par.entradas)
    ? { entradas: par.entradas }
    : { id: par.id ?? null, steam_a: par.steam_a, steam_b: par.steam_b };
  const pedido = reler === true ? { reler: true } : (Array.isArray(reler) && reler.length ? { reler_contas: reler } : {});
  const r = await post("/api/par", { ...corpo, ...pedido });
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

export async function lerPar() {
  const r = await pedir("/api/par");
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

// Cruzamento das partidas das duas contas (só leitura).
export async function iniciarCruzar(steams, meses = 3) {
  const r = await post("/api/cruzar", { steams, meses });
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

export async function lerCruzar() {
  const r = await pedir("/api/cruzar");
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

// Punir pelo Painel (ação real: a página só PEDE; o app executa depois do pop-up de confirmação). Nunca manda ID de
// conta: só as letras (A, B...) das contas que o servidor leu. `lerPunicao` devolve as opções e o andamento.
export async function lerPunicao() {
  const r = await pedir("/api/punir");
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

export async function prepararPunicao(corpo) {
  const r = await post("/api/punir/preparar", corpo);
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

export async function confirmarPunicao(token, steams) {
  const r = await post("/api/punir/confirmar", { token, steams });
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

// Cartão do mouse em cima da Steam (como o do EMAC): 200 com o resumo, ou 202 enquanto o app lê (pergunte de novo).
export async function lerResumo(steam) {
  const r = await post("/api/resumo", { steam });
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}

// Pré-leitura das contas dos próximos pares (até 2), em segundo plano no app.
export const preler = (pares) => post("/api/preler", {
  pares: pares.map((p) => ({ id: p.id ?? null, steam_a: p.steam_a, steam_b: p.steam_b })),
}).catch(() => null);

// Steam aberta no EMAC pela lista: passa a aparecer como vista (só na memória do app).
export const marcarVisto = (steam) => post("/api/visto", { steam }).catch(() => null);

// Link de uso único (2 min) para abrir o Painel em outro navegador com a mesma sessão.
export async function pedirLink() {
  const r = await post("/api/link", {});
  if (r.status === 401) throw new Error("sem_sessao");
  return r;
}
