import { ErroApi, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Partida (passo 7), SÓ LEITURA: app_unico/secoes/partida. As páginas antigas do Replay entram num iframe, servidas por
// uma segunda escuta em ORIGEM SEPARADA. O app não ouve nada que venha de lá, e só põe no iframe um endereço conferido:
// origem certa, caminho no formato do contrato e resposta da partida e da aba pedidas.

export const ORIGEM_PAGINAS = "http://127.0.0.1:8773";     // = config.PORTA_PAGINAS e o frame-src do servidor.py

export const ABAS = [
  { id: "replay", titulo: "Replay", arquivo: "index" },
  { id: "voz", titulo: "Voz", arquivo: "voz" },
  { id: "chat", titulo: "Chat", arquivo: "chat" },
  { id: "log", titulo: "Log", arquivo: "index" },
  { id: "alertas", titulo: "Alertas", arquivo: "index" },
  { id: "provas", titulo: "Provas", arquivo: "index" },
] as const;
export type Aba = (typeof ABAS)[number]["id"];

export type Vereditos = { vereditos: { decisao: string; tom: string }[]; pendentes: number; desfocar: boolean };
export type PartidaReplay = {
  id: string; mapa: string | null; pronta: boolean; limpa: boolean; tem: { replay: boolean; voz: boolean; chat: boolean };
  conferir: boolean | null;                                         // null = info.json ilegível
  demo: { data: string | null; dias: number | null; vencida: boolean | null };
  veredito: Vereditos | null;                                       // null = não deu para ler (nunca "sem veredito")
};
export type ListaReplay = { partidas: PartidaReplay[]; erro_vereditos: string | null };
export type Aberta = { url: string; partida: PartidaReplay; erro_vereditos: string | null };

type Obj = Record<string, unknown>;
const objeto = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const ou = (v: unknown, tipo: "string" | "number" | "boolean") => v === null || typeof v === tipo;
const ID = /^[1-9]\d{4,11}$/;

const veredito = (v: unknown) => v === null || (objeto(v) && Array.isArray(v.vereditos) &&
  v.vereditos.every((x) => objeto(x) && typeof x.decisao === "string" && typeof x.tom === "string") &&
  typeof v.pendentes === "number" && typeof v.desfocar === "boolean");

// campo que falta é resposta estranha: sem `desfocar` ou `conferir` a tela mostraria a partida sem o desfoque e o aviso
function ehPartida(p: unknown): p is PartidaReplay {
  if (!objeto(p) || typeof p.id !== "string" || !ID.test(p.id)) return false;
  const { tem, demo } = p;
  return ou(p.mapa, "string") && typeof p.pronta === "boolean" && typeof p.limpa === "boolean" && ou(p.conferir, "boolean") &&
    objeto(tem) && ["replay", "voz", "chat"].every((k) => typeof tem[k] === "boolean") &&
    objeto(demo) && ou(demo.data, "string") && ou(demo.dias, "number") && ou(demo.vencida, "boolean") && veredito(p.veredito);
}

/** O endereço exato do contrato: origem fixa, `/p/<token>/<página da aba>` e, no chat, `#id=<partida>`. */
export function urlDaPagina(url: unknown, id: string, aba: Aba): url is string {
  const arquivo = ABAS.find((a) => a.id === aba)!.arquivo;
  const fim = aba === "chat" ? `#id=${id}` : "";
  const inicio = `${ORIGEM_PAGINAS}/p/`;
  if (typeof url !== "string" || !url.startsWith(inicio)) return false;
  const resto = url.slice(inicio.length);
  return /^[A-Za-z0-9_-]{43}\//.test(resto) && resto.slice(44) === `${arquivo}.html${fim}`;
}

export function partidaPaginas(cliente: ClienteApi) {
  return {
    lista: async (): Promise<ListaReplay> => {
      const r = await cliente.ler<unknown>("/api/partida/lista", {});
      if (!objeto(r) || !Array.isArray(r.partidas) || !r.partidas.every(ehPartida) || !ou(r.erro_vereditos, "string")) {
        throw new RespostaEstranha();
      }
      return r as ListaReplay;
    },
    abrir: async (id: string, aba: Aba): Promise<Aberta> => {
      const r = await cliente.ler<unknown>("/api/partida/abrir", { partida: id, aba });
      if (!objeto(r) || r.aba !== aba || r.origem !== ORIGEM_PAGINAS || !ehPartida(r.partida) || r.partida.id !== id ||
          !urlDaPagina(r.url, id, aba) || !ou(r.erro_vereditos, "string")) {
        throw new RespostaEstranha();
      }
      return r as unknown as Aberta;
    },
  };
}
export type ApiPaginas = ReturnType<typeof partidaPaginas>;

export function mensagemPartida(e: unknown): string {
  const m: Record<string, string> = {
    partida_invalida: "O pedido foi recusado: partida inválida.",
    aba_invalida: "O pedido foi recusado: aba inválida.",
    sem_replay: "Esta partida não tem replay salvo. Gere no Replay antigo.",
    replay_limpo: "O replay desta partida foi limpo: ficou só o resumo.",
    sem_chat: "Esta partida não tem chat salvo. Leia o chat no Replay antigo.",
    dados_ilegiveis: "Não consegui ler os dados do Replay. Tente de novo.",
    porta_ocupada: "A porta 8773 está ocupada por outro programa (ou outra cópia do app). Feche e tente de novo.",
    replay_ausente: "Não achei o Replay GC neste PC.",
  };
  return (e instanceof ErroApi && m[e.codigo]) || mensagemErro(e);
}
