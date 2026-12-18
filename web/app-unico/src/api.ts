// Cliente da API local do app (127.0.0.1, mesma origem), no contrato do Atlas (app_unico/servidor.py e
// app_unico/contrato.py):
// - POST /api/sessao {chave} -> {token, expira_em}: troca a chave de uso único do "#k=" pelo token `ler`;
// - POST /api/<secao>/<rota> com JSON; token em "Authorization: Bearer <token>";
// - 401 nao_autenticado, 403 (escopo_invalido, token_ja_usado, origem_invalida...), 501 acao_real_desligada.
//
// Garantias deste lado (REGRAS_SEGURANCA_APP.md A1, A2, A6 e E3):
// - só fala com "/api/<secao>/<rota>" da própria origem: o token nunca vai para outro endereço;
// - a chave do "#k=" some da URL antes do pedido e é trocada uma vez só;
// - o localStorage guarda SÓ o token de sessão (nada de jogador);
// - o token de ação (uso único) vai só no pedido que o usa, no lugar do token `ler`, e nunca é guardado;
// - corpo de até 64 KB; 401 da leitura apaga a sessão (o do token de ação vira ErroApi); 501 vira AcaoIndisponivel.

export const CONTRATO = {
  rotaSessao: "/api/sessao",
  chaveLocal: "app_unico_sessao",
};

export const LIMITE_CORPO = 64 * 1024;
const NOME = "[a-z][a-z0-9_]{0,40}";
// Só nestas uma falha garante que nada foi gravado. O resto (inclusive estado/andamento, com um robô rodando) é "não sei".
const SO_LEITURA = new Set(["analisar", "abrir_prova", "concluidos", "nomes", "arquivos", "buscar", "catalogo", "contagens", "detalhe", "dia", "dias", "fila", "ler", "linhas", "lista", "log",
  "partida", "quadro", "registros", "resumo", "semanas", "ultimo", "vereditos"]);
const ROTA_VALIDA = new RegExp(`^/api/${NOME}/${NOME}$`);

export class SemSessao extends Error {
  constructor() { super("sem_sessao"); this.name = "SemSessao"; }
}

export class AcaoIndisponivel extends Error {
  constructor() { super("Esta ação está indisponível neste PC."); this.name = "AcaoIndisponivel"; }
}

export type Explicacao = { o_que: string; por_que: string; fazer: string; registro?: string[]; tecnico?: string };
/** Uma falha para o aviso central. `gravou`: false = nada foi gravado; null = não dá para saber. */
export type Falha = Explicacao & { rota: string; gravou: false | null };
const ouvintes = new Set<(f: Falha) => void>();
export function aoFalhar(ouvir: (f: Falha) => void): () => void {
  ouvintes.add(ouvir);
  return () => { ouvintes.delete(ouvir); };
}
function explicacao(v: unknown): Explicacao | null {
  const e = v as Partial<Explicacao> | null | undefined;
  if (!(e && typeof e.o_que === "string" && typeof e.por_que === "string" && typeof e.fazer === "string")) return null;
  const registro = Array.isArray(e.registro) ? e.registro.filter((l): l is string => typeof l === "string").slice(-15) : undefined;
  return { o_que: e.o_que, por_que: e.por_que, fazer: e.fazer, ...(registro?.length ? { registro } : {}) };
}

/** Erro previsto do servidor: `codigo` é curto e sem dado de jogador (ex.: "escopo_invalido"). */
export class ErroApi extends Error {
  constructor(public status: number, public codigo: string) { super(codigo); this.name = "ErroApi"; }
}

export interface ClienteApi {
  /** Troca a chave do "#k=" (se houver) pelo token. true se ficou com sessão. */
  abrirSessao(): Promise<boolean>;
  temSessao(): boolean;
  /** Leitura: rota de escopo `ler`. */
  ler<T = unknown>(rota: string, params?: Record<string, unknown>): Promise<T>;
  /** Ação: com `tokenAcao` (uso único, do preparar) no lugar do token de sessão. */
  agir<T = unknown>(rota: string, params: Record<string, unknown>, tokenAcao: string): Promise<T>;
  sair(): void;
}

type Local = { hash: string; pathname: string; search: string };
type Guarda = Pick<Storage, "getItem" | "setItem" | "removeItem">;
type Opcoes = { fetch?: typeof fetch; armazenamento?: Guarda | null; local?: Local; trocarUrl?: (url: string) => void };

function rotaSegura(rota: string): string {
  if (typeof rota !== "string" || !ROTA_VALIDA.test(rota)) throw new Error("rota_invalida");
  return rota;
}

async function lerJson(r: Response): Promise<Record<string, unknown>> {
  if (!(r.headers.get("content-type") || "").includes("application/json")) return {};
  try {
    const d = await r.json();
    return d && typeof d === "object" ? (d as Record<string, unknown>) : {};
  } catch { return {}; }
}

function corpoJson(params: Record<string, unknown> | undefined): string {
  const texto = JSON.stringify(params ?? {});
  if (new TextEncoder().encode(texto).length > LIMITE_CORPO) throw new Error("corpo_grande");
  return texto;
}

export function criarCliente(op: Opcoes = {}): ClienteApi {
  const buscar = op.fetch ?? ((...a: Parameters<typeof fetch>) => fetch(...a));
  const guarda = op.armazenamento === undefined ? localStorageSeguro() : op.armazenamento;
  const local = op.local ?? window.location;
  const trocarUrl = op.trocarUrl ?? ((url: string) => window.history.replaceState(null, "", url));

  let token = "";
  try { token = guarda?.getItem(CONTRATO.chaveLocal) || ""; } catch { token = ""; }
  const guardar = (valor: string) => {
    token = valor;
    try {
      if (valor) guarda?.setItem(CONTRATO.chaveLocal, valor);
      else guarda?.removeItem(CONTRATO.chaveLocal);
    } catch { /* sem localStorage: vale só nesta aba */ }
  };

  const jaAvisado = new Map<string, string>();     // o andamento é lido várias vezes: avisa cada falha uma vez
  const postar = async <T>(rota: string, corpo: string, credencial: string, deAcao = false): Promise<T> => {
    const avisar = (e: Explicacao) => ouvintes.forEach((ouvir) => ouvir({ tecnico: "", ...e, rota, gravou: !deAcao && SO_LEITURA.has(rota.split("/").pop()!) ? false : null }));
    const r = await buscar(rota, {
      method: "POST", body: corpo, cache: "no-store", credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(credencial ? { Authorization: `Bearer ${credencial}` } : {}) },
    }).catch((e) => {
      avisar({ o_que: "O app não respondeu", por_que: "ele foi fechado ou travou", fazer: "feche a janela e abra de novo" });
      throw e;
    });
    const dados = await lerJson(r);
    if (r.status === 401 && !deAcao) { guardar(""); throw new SemSessao(); }
    if (r.status === 501) throw new AcaoIndisponivel();
    // 4xx é recusa prevista (a própria tela explica); 5xx é falha, e ganha o aviso completo
    if (r.status >= 500) avisar({ ...(explicacao(dados.falha) ?? { o_que: "Aconteceu um erro inesperado", por_que: "não identificada", fazer: "tente de novo; se repetir, avise o time" }),
      tecnico: `HTTP ${r.status}${typeof dados.erro === "string" ? ` ${dados.erro}` : ""}${typeof dados.tecnico === "string" ? `; ${dados.tecnico}` : ""}` });
    if (!r.ok) throw new ErroApi(r.status, typeof dados.erro === "string" ? dados.erro : "erro");
    const fundo = explicacao(dados.falha);
    if (!fundo) jaAvisado.delete(rota);
    else if (jaAvisado.get(rota) !== JSON.stringify(dados.falha)) {
      jaAvisado.set(rota, JSON.stringify(dados.falha));
      const gravou = (dados.falha as { gravou?: unknown }).gravou === false ? false : null;
      ouvintes.forEach((ouvir) => ouvir({ ...fundo, rota, gravou }));
    }
    return dados as T;
  };

  // uma troca só por carga da página (o StrictMode e duas chamadas seguidas não gastam a chave duas vezes)
  let abrindo: Promise<boolean> | null = null;
  const abrir = async (): Promise<boolean> => {
    const hash = local.hash || "";
    const m = /(?:^#|&)k=([A-Za-z0-9_-]{16,})/.exec(hash);
    if (!m) return Boolean(token);
    const resto = hash.replace(/(^#|&)k=[A-Za-z0-9_-]+/, "$1").replace(/^#&/, "#");
    trocarUrl(local.pathname + local.search + (resto === "#" ? "" : resto));     // a chave sai da URL antes de tudo
    const r = await buscar(CONTRATO.rotaSessao, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ chave: m[1] }),
      cache: "no-store", credentials: "same-origin",
    });
    const dados = await lerJson(r);
    if (r.ok && typeof dados.token === "string" && dados.token) { guardar(dados.token); return true; }
    guardar("");
    return false;
  };

  const abrirUmaVez = (): Promise<boolean> => {
    abrindo = abrindo ?? abrir().catch((e) => { abrindo = null; throw e; });
    return abrindo;
  };

  return {
    abrirSessao: abrirUmaVez,
    temSessao: () => Boolean(token),
    // async: rota ou corpo inválidos viram promessa rejeitada (quem chama trata igual a um erro do servidor)
    ler: async <T>(rota: string, params?: Record<string, unknown>) => {
      const destino = rotaSegura(rota), corpo = corpoJson(params);
      // a tela lê ao montar, ANTES de o App pedir a sessão: sem esperar a troca da chave, a primeira leitura sairia sem
      // token (ou com o velho) e o 401 diria "a sessão terminou" (e apagaria o token novo)
      await abrirUmaVez().catch(() => false);
      return postar<T>(destino, corpo, token);
    },
    agir: async <T>(rota: string, params: Record<string, unknown>, tokenAcao: string) => {
      if (typeof tokenAcao !== "string" || !tokenAcao) throw new Error("sem_token_acao");
      return postar<T>(rotaSegura(rota), corpoJson(params), tokenAcao, true);
    },
    sair: () => { abrindo = null; guardar(""); },
  };
}

/** 2ª abertura do app: a janela recebe uma chave nova e só o "#" da URL muda, então nada recarrega e a sessão velha (já
    derrubada) ficaria para sempre. Recarregar faz a troca da chave nova. */
export function vigiarChaveNova(janela: Pick<Window, "addEventListener"> & { location: { hash: string; reload(): void } } = window) {
  janela.addEventListener("hashchange", () => { if (/(?:^#|&)k=[A-Za-z0-9_-]{16,}/.test(janela.location.hash)) janela.location.reload(); });
}

function localStorageSeguro(): Storage | null {
  try { return window.localStorage; } catch { return null; }
}
