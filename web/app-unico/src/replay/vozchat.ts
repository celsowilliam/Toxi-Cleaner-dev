import type { ClienteApi } from "../api";
import { RespostaEstranha } from "../reports/dados";

// Voz, Chat e arquivos do PC: app_unico/secoes/replay (LEIAME). O jogador é um `ref` opaco; frase e mensagem se marcam
// pela posição `i` mais o valor que a tela viu (se mudou, o app responde tela_desatualizada). Prova fica só neste PC.

export type Frase = { i: number; ini: number; fim: number; texto: string };
export type ItemVoz = { item: string; nome: string; partida: string; quando: string; demo: boolean; pronta: boolean; quantos: number };
export type VozItem = {
  item: string; nome: string; demo: boolean; frases: Frase[] | null; jogadores: { ref: string; nome: string; segundos: number }[] | null;
};
export type JogadorVoz = { ref: string; nome: string; id_gc: string; tem_audio: boolean; frases: Frase[] };
export type Mensagem = { i: number; hora: string; nome: string; texto: string; time: number | null; reportado: boolean; comando: boolean };
export type LinhaLog = { hora: string; round: number | string; tipo: string; nome: string; texto: string; alerta: string };
export type Chat =
  | { estado: "nada" | "lendo" | "erro"; msg: string }
  | { estado: "lido"; quando: string; mensagens: Mensagem[]; times: { nome: string }[]; log: LinhaLog[] };
export type Arquivo = { ref: string; nome: string; pasta: string; demo: boolean; bytes: number; quando: string };
export type Prova = { titulo: string; erro: string | null };

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const textos = (o: Obj, campos: string[]) => campos.every((c) => typeof o[c] === "string");
const cada = <T>(v: unknown, ok: (o: Obj) => boolean): v is T[] => Array.isArray(v) && v.every((x) => obj(x) && ok(x));
const frase = (o: Obj) => typeof o.i === "number" && typeof o.ini === "number" && typeof o.texto === "string";
const prova = (o: Obj) => typeof o.titulo === "string" && (o.erro === null || typeof o.erro === "string");
function exigir(cond: unknown): asserts cond { if (!cond) throw new RespostaEstranha(); }

export function vozChat(cliente: ClienteApi) {
  const pedir = async (rota: string, corpo: Obj): Promise<Obj> => {
    const r = await cliente.ler<unknown>(`/api/replay/${rota}`, corpo);
    exigir(obj(r) && r.ok !== false);
    return r;
  };
  /** Escrita só neste PC: só vale com `ok: true`. */
  const escrever = async (rota: string, corpo: Obj) => { const r = await pedir(rota, corpo); exigir(r.ok === true); return r; };
  return {
    vozes: async () => {
      const r = await pedir("vozes", {});
      exigir(cada<ItemVoz>(r.vozes, (o) => textos(o, ["item", "nome", "partida", "quando"]) && typeof o.pronta === "boolean"));
      return r.vozes as unknown as ItemVoz[];
    },
    item: async (item: string) => {
      const r = await pedir("voz_item", { item });
      exigir(r.item === item && typeof r.nome === "string" && typeof r.demo === "boolean"
        && (r.frases === null || cada(r.frases, frase))
        && (r.jogadores === null || cada(r.jogadores, (o) => textos(o, ["ref", "nome"]))));
      return r as unknown as VozItem;
    },
    partida: async (partida: string) => {
      const r = await pedir("voz_partida", { partida });
      exigir(r.partida === partida && cada<JogadorVoz>(r.jogadores, (o) => textos(o, ["ref", "nome", "id_gc"])
        && typeof o.tem_audio === "boolean" && cada(o.frases, frase)));
      return r.jogadores as unknown as JogadorVoz[];
    },
    audio: async (corpo: Obj) => {
      const r = await pedir("voz_audio", corpo);
      exigir(typeof r.url === "string" && /^\/arquivo\/[A-Za-z0-9_-]{8,64}\?t=[A-Za-z0-9_.-]+$/.test(r.url));
      return r.url as string;
    },
    extrair: (corpo: Obj) => escrever("voz_extrair", corpo),
    transcrever: (item: string) => escrever("voz_transcrever", { item }),
    daDemo: async (item: string, ref: string) => {
      const r = await escrever("voz_da_demo", { item, ref });
      exigir(typeof r.item === "string" && r.item);
      return r.item as string;
    },
    prova: async (corpo: Obj) => {
      const r = await escrever("voz_prova", corpo);
      exigir(prova(r) && typeof r.texto === "string" && typeof r.faltando === "number");
      return r as unknown as Prova & { texto: string; faltando: number };
    },
    provaJunta: async (corpo: Obj) => {
      const r = await escrever("prova_partida", corpo);
      exigir(prova(r) && typeof r.texto === "string" && typeof r.faltando === "number");
      return r as unknown as Prova & { texto: string; faltando: number };
    },
    momentos: async (partida: string, ref: string, tempos: number[]) => {
      const r = await escrever("prova_momentos", { partida, momentos: tempos.map((t) => ({ t, refs: [ref] })) });
      exigir(typeof r.salvos === "number" && r.salvos > 0);
    },
    abrirProva: (tipo: "partida" | "avulsa" | "chat", ref: string, titulo: string) => escrever("voz_abrir_prova", { tipo, ref, titulo }),
    chat: async (partida: string): Promise<Chat> => {
      const r = await pedir("chat_partida", { partida });
      if (r.estado === "lido") {
        exigir(typeof r.quando === "string" && cada(r.mensagens, (o) => typeof o.i === "number" && textos(o, ["hora", "nome", "texto"]))
          && cada(r.times, (o) => typeof o.nome === "string") && cada(r.log, (o) => textos(o, ["hora", "tipo", "nome", "texto", "alerta"])));
      } else {
        exigir((r.estado === "nada" || r.estado === "lendo" || r.estado === "erro") && typeof r.msg === "string");
      }
      return r as unknown as Chat;
    },
    lerChat: (partida: string) => escrever("chat_ler", { partida }),
    provaDoChat: async (partida: string, mensagens: { i: number; hora: string }[]) => {
      const r = await escrever("chat_prova", { partida, mensagens });
      exigir(cada<Prova & { nome: string }>(r.jogadores, (o) => typeof o.nome === "string" && prova(o)));
      return r.jogadores as unknown as (Prova & { nome: string })[];
    },
    arquivos: async () => {
      const r = await pedir("arquivos", {});
      exigir(cada<Arquivo>(r.arquivos, (o) => textos(o, ["ref", "nome", "pasta", "quando"]) && typeof o.demo === "boolean" && typeof o.bytes === "number"));
      return r.arquivos as unknown as Arquivo[];
    },
    enviarArquivo: async (corpo: Obj) => {
      const r = await escrever("arquivo_enviar", corpo);
      exigir(typeof r.item === "string" && r.item);
      return r.item as string;
    },
  };
}
export type ApiVozChat = ReturnType<typeof vozChat>;
