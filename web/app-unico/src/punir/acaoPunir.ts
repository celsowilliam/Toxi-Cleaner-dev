import type { ClienteApi } from "../api";
import { RespostaEstranha } from "../reports/dados";
import type { Rascunho } from "./dados";

// Confirmar uma punição sem report (garga.punir e smurf.punir, app_unico/caminho_garga.py); sem a chave deste PC o
// servidor responde 501. O pedido leva só o rascunho e as letras; o que o preparar devolve tem de ser a MESMA punição que a tela simulou.

export type CorpoPunir = { tipo: string; caso: string; decisao: "aplicar"; letras: string[] };
export type LinhaViva = { letra: string; papel: string; entrada: string; acao: string; id: string; nick: string; banido: boolean };
export type ResumoPunir = { nome: string; admin_id: string; linhas: LinhaViva[] };
export type PreparadoPunir = { corpo: CorpoPunir; resumo: ResumoPunir; token: string; recente?: string };
export type Alvo = { letra: string; estado: string; detalhe: string; print: string };
export type Alerta = { letra: string; nome: string; print: string };
export type Andamento = {
  estado: "parado" | "executando" | "feito" | "erro"; caso: string; mensagem: string; alvos: Alvo[]; alertas: Alerta[];
};

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const txts = (o: Obj, ...c: string[]) => c.every((k) => typeof o[k] === "string");
const steam64 = (v: string) => /^7656\d{13}$/.test(v);

function resumoValido(x: unknown, r: Rascunho): x is ResumoPunir {
  if (!obj(x) || x.rascunho !== r.caso || x.modalidade !== r.modalidade || !txts(x, "nome", "admin_id")
      || !Array.isArray(x.linhas) || x.linhas.length !== r.contas.length) return false;
  const textos = x.textos;
  if (!obj(textos) || Object.keys(textos).length !== Object.keys(r.textos).length
      || !Object.entries(r.textos).every(([k, v]) => textos[k] === v)) return false;
  const linhas = x.linhas as unknown[];
  const certas = linhas.every((l, n) => {
    const s = r.contas[n];
    return obj(l) && l.letra === s.letra && l.papel === s.papel && l.entrada === s.entrada && l.acao === s.acao
      && typeof l.nick === "string" && typeof l.id === "string" && /^\d{1,12}$/.test(l.id) && typeof l.banido === "boolean"
      // digitou o ID da GC: é ele mesmo; smurf já banida não se pune
      && (steam64(s.entrada) || !/^\d{1,12}$/.test(s.entrada) || l.id === s.entrada)
      && !(l.papel === "smurf" && l.banido);
  });
  return certas && new Set(linhas.map((l) => (l as LinhaViva).id)).size === linhas.length;
}

export async function prepararPunicao(cliente: ClienteApi, r: Rascunho): Promise<PreparadoPunir> {
  const corpo: CorpoPunir = { tipo: r.tipo, caso: r.caso, decisao: "aplicar", letras: r.contas.map((c) => c.letra) };
  // daqui só sai punição sem report: um rascunho de outro tipo nunca é preparado
  if (r.tipo !== "garga.punir" && r.tipo !== "smurf.punir") throw new RespostaEstranha();
  const x = await cliente.ler<unknown>("/api/acao/preparar", corpo);
  // estes tipos nunca respondem "bloqueado": o que não bate vira erro
  if (obj(x) && x.bloqueado === undefined && typeof x.token === "string" && x.token && typeof x.expira_em === "number"
      && resumoValido(x.resumo, r)) return { corpo, resumo: x.resumo, token: x.token, ...(typeof x.recente === "string" ? { recente: x.recente } : {}) };
  throw new RespostaEstranha();
}

const ESTADOS = ["parado", "executando", "feito", "erro"];
export async function lerAndamento(cliente: ClienteApi): Promise<Andamento> {
  const x = await cliente.ler<unknown>("/api/punir/andamento", {});
  if (!obj(x) || !ESTADOS.includes(x.estado as string) || !txts(x, "caso", "mensagem") || !Array.isArray(x.alvos)
      || !x.alvos.every((a) => obj(a) && txts(a, "letra", "estado", "detalhe")
        && (a.print === undefined || (typeof a.print === "string" && /^(https?:\/\/\S+)?$/.test(a.print))))
      || !Array.isArray(x.alertas) || !x.alertas.every((a) => obj(a) && txts(a, "letra", "nome", "print")
        && /^\p{L}$/u.test(a.letra as string) && /^https?:\/\/\S+$/.test(a.print as string))) {
    throw new RespostaEstranha();
  }
  return { ...x, alvos: (x.alvos as Obj[]).map((a) => ({ ...a, print: a.print ?? "" })) } as unknown as Andamento;
}
