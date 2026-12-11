import { useEffect, useState } from "react";
import { ErroApi, SemSessao, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Ferramentas > Scanner (passo 4), SÓ LEITURA: app_unico/secoes/ferramentas_scanner/api.py. O dado de jogador fica só na
// memória da tela: nada vai para console, localStorage ou URL. O login é sempre feito à mão, na janela do navegador.

export type Situacao = "parado" | "lendo" | "login" | "pronto" | "erro";
export type Estado = { estado: Situacao; codigo: string; feitos: number; total: number; contas: number; mensagem: string };
export type Conta = {
  letra: string; nick: string; steam_id: string; gc_id: string; login_steam: string; criado_em: string; horas_cs: string;
  verificado: boolean; assinante: string; ban: { rotulo: string; data: string; detalhe: string } | null;
  partidas_meses: [string, number][]; contas_ligadas: number; voz: { texto: string; confirmados: number };
  level?: string; nome?: string; email?: string; partidas_horarios?: { data: string; lobby: string }[];   // 11/12: nome e e-mail só na tela
};
export type Maquina = { cpu: string; gpu: string; ram: string; windows: string; nome: string; data: string | null };
export type Celula = { primeiro: string | null; ultimo: string | null; detalhe: string };
export type LinhaHw = { tipo: string; rotulo: string; valor: string; curto: string; bate: boolean; generica: boolean; celulas: Record<string, Celula> };
export type Par = { score: number | null; status: string; hwid: boolean; ip: boolean; data: string };
export type LinhaVoz = { parceiro: string; rotulo: string; no_scan: boolean; bate: boolean; pares: Record<string, Par> };
export const FILTROS = [["windows", "Windows"], ["hardware", "Hardware"], ["pc", "Nome do PC"], ["voz", "Voz"]] as const;
export type Filtro = (typeof FILTROS)[number][0];
export type Ordem = "acesso" | "nome";
export type Matriz = { filtro: "voz"; linhas: LinhaVoz[] } | { filtro: Exclude<Filtro, "voz">; linhas: LinhaHw[] };
export type Resumo = {
  batem: Record<Filtro, number>;
  ligadas: { grupo: number; recentes: number; lidas: number; pendentes: number; pendentes_recentes: number; sugestao: number; meses: number };
  vinculos: { a: string; b: string; windows: number; hardware: number; pcs: number }[];
  texto: string;
};

// ------------------------------------------------------------------ entrada (as mesmas regras do `_validar`)
export const MAX_ENTRADAS = 12;
export const MAX_LIMITE = 40;
export const MAX_TEXTO = 300;
// Steam64, URL com player/view/membros ou ID da GC solto; o limite de palavra é o do Python (letra acentuada conta)
const IDS = [/(?<![\p{L}\p{N}_])7656119\d{10}(?![\p{L}\p{N}_])/u, /(?:player|view|membros)\/\d{4,8}/,
  /(?<![\p{L}\p{N}_])\d{4,8}(?![\p{L}\p{N}_])/u];

export type Pedido = { entradas: string[]; limite: number; invisivel: boolean };

/** O pedido pronto ou a frase do que está errado. */
export function validar(texto: string, limite: string, invisivel: boolean): Pedido | string {
  const entradas = texto.split("\n").map((l) => l.trim()).filter(Boolean);
  if (entradas.length < 1 || entradas.length > MAX_ENTRADAS) return mensagemScanner(new ErroApi(400, "informe_de_1_a_12_contas"));
  if (entradas.some((e) => [...e].length > MAX_TEXTO)) return mensagemScanner(new ErroApi(400, "entrada_invalida"));
  const ruim = entradas.findIndex((e) => !IDS.some((r) => r.test(e)));
  if (ruim >= 0) return `Linha ${ruim + 1}: ${mensagemScanner(new ErroApi(400, "nao_achei_steam_nem_id_da_gc"))}`;
  const n = /^\d+$/.test(limite.trim()) ? Number(limite.trim()) : NaN;
  if (!(n >= 0 && n <= MAX_LIMITE)) return mensagemScanner(new ErroApi(400, "limite_de_0_a_40"));
  return { entradas, limite: n, invisivel };
}

export function mensagemScanner(e: unknown): string {
  if (e instanceof ErroApi) {
    const m: Record<string, string> = {
      informe_de_1_a_12_contas: "Informe de 1 a 12 contas, uma por linha.",
      entrada_invalida: "Há uma linha com mais de 300 caracteres ou vazia.",
      nao_achei_steam_nem_id_da_gc: "não achei Steam64 nem ID da GC.",
      limite_de_0_a_40: "O limite é um número inteiro de 0 a 40.",
      pedido_invalido: "O pedido foi recusado.",
      varredura_em_andamento: "Já há uma varredura em andamento. Nada novo foi iniciado.",
      contas_demais: "A varredura trouxe contas demais para comparar. Limpe e use um limite menor.",
      filtro_invalido: "O pedido foi recusado: filtro inválido.",
      ordem_invalida: "O pedido foi recusado: ordem inválida.",
    };
    return m[e.codigo] ?? "Não consegui fazer isso agora.";
  }
  return mensagemErro(e);
}

// ------------------------------------------------------------------ rotas
type Obj = Record<string, unknown>;
const objeto = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const cada = (v: unknown, ok: (x: Obj) => boolean) => Array.isArray(v) && v.every((x) => objeto(x) && ok(x));
const textos = (r: Obj, campos: string[]) => campos.every((c) => typeof r[c] === "string");
const numeros = (r: unknown, campos: string[]) => objeto(r) && campos.every((c) => typeof r[c] === "number");
const valores = (v: unknown, ok: (x: Obj) => boolean) => objeto(v) && Object.values(v).every((x) => objeto(x) && ok(x));

const valores2 = (v: unknown, ok: (x: unknown) => boolean) => objeto(v) && Object.values(v).every(ok);

function conferir<T>(d: unknown, ok: (r: Obj) => boolean): T {
  if (!objeto(d) || !ok(d)) throw new RespostaEstranha();
  return d as T;
}

const ehConta = (c: Obj) => textos(c, ["letra", "nick", "steam_id", "gc_id", "login_steam", "criado_em", "horas_cs", "assinante"]) &&
  typeof c.verificado === "boolean" && typeof c.contas_ligadas === "number" &&
  (c.ban === null || (objeto(c.ban) && textos(c.ban, ["rotulo", "data", "detalhe"]))) &&
  Array.isArray(c.partidas_meses) && c.partidas_meses.every(Array.isArray) &&
  objeto(c.voz) && typeof c.voz.texto === "string" && typeof c.voz.confirmados === "number" &&
  (c.level === undefined || typeof c.level === "string") && (c.nome === undefined || typeof c.nome === "string") && (c.email === undefined || typeof c.email === "string") &&
  (c.partidas_horarios === undefined || cada(c.partidas_horarios, (m) => textos(m, ["data", "lobby"])));

export function scanner(cliente: ClienteApi) {
  const ler = (rota: string, p: Obj = {}) => cliente.ler<unknown>(`/api/ferramentas_scanner/${rota}`, p);
  return {
    iniciar: async (p: Pedido) => { await ler("iniciar", p); },
    estado: async () => conferir<Estado>(await ler("estado"), (r) =>
      ["parado", "lendo", "login", "pronto", "erro"].includes(r.estado as string) && textos(r, ["codigo", "mensagem"]) &&
      numeros(r, ["feitos", "total", "contas"])),
    trazerJanela: async () => conferir<{ pedido: boolean }>(await ler("trazer_janela"), (r) => typeof r.pedido === "boolean"),
    limpar: async () => { await ler("limpar"); },
    contas: async () => conferir<{ contas: Conta[] }>(await ler("contas"), (r) => cada(r.contas, ehConta)),
    matriz: async (filtro: Filtro, ordem: Ordem) => conferir<Matriz>(await ler("matriz", { filtro, ordem }), (r) =>
      r.filtro === filtro && cada(r.linhas, filtro === "voz"
        ? (l) => textos(l, ["parceiro", "rotulo"]) && typeof l.bate === "boolean" &&
          valores(l.pares, (p) => typeof p.status === "string" && (p.score === null || typeof p.score === "number"))
        : (l) => textos(l, ["tipo", "rotulo", "valor", "curto"]) && typeof l.bate === "boolean" &&
          typeof l.generica === "boolean" && valores(l.celulas, (c) => typeof c.detalhe === "string"))),
    maquinas: async () => conferir<{ contas: Record<string, Maquina[]> }>(await ler("maquinas"), (r) =>
      valores2(r.contas, (l) => cada(l, (m) => textos(m, ["cpu", "gpu", "ram", "windows", "nome"]) && (m.data === null || typeof m.data === "string")))),
    resumo: async () => conferir<Resumo>(await ler("resumo"), (r) =>
      numeros(r.batem, FILTROS.map(([k]) => k)) && typeof r.texto === "string" &&
      numeros(r.ligadas, ["grupo", "recentes", "lidas", "pendentes", "pendentes_recentes", "sugestao", "meses"]) &&
      cada(r.vinculos, (v) => textos(v, ["a", "b"]) && numeros(v, ["windows", "hardware", "pcs"]))),
  };
}
export type ApiScanner = ReturnType<typeof scanner>;

export const INTERVALO_MS = 1500;
export const emAndamento = (e: Estado) => e.estado === "lendo" || e.estado === "login";

/** Pergunta o estado e repete só enquanto a varredura anda, um pedido de cada vez (o próximo sai depois da resposta). */
export function useEstado(api: ApiScanner | null, vez: number): { dados?: Estado; erro?: string } | null {
  const [lido, setLido] = useState<{ vez: number; dados?: Estado; erro?: string } | null>(null);
  useEffect(() => {
    if (!api) return;
    let vale = true;
    let espera: ReturnType<typeof setTimeout> | undefined;
    let ultimo: Estado | undefined;
    const perguntar = () => {
      api.estado().then(
        (dados) => {
          if (!vale) return;
          ultimo = dados; setLido({ vez, dados });
          if (emAndamento(dados)) espera = setTimeout(perguntar, INTERVALO_MS);
        },
        (e) => {
          if (!vale) return;
          setLido({ vez, dados: ultimo, erro: mensagemScanner(e) });
          if (ultimo && emAndamento(ultimo) && !(e instanceof SemSessao)) espera = setTimeout(perguntar, INTERVALO_MS);
        });
    };
    perguntar();
    return () => { vale = false; clearTimeout(espera); };
  }, [api, vez]);
  return lido && lido.vez === vez ? lido : null;
}

/** `sem_resultado` não é erro: não há o que mostrar (null). */
export async function ouVazio<T>(pedido: Promise<T>): Promise<T | null> {
  try { return await pedido; } catch (e) {
    if (e instanceof ErroApi && e.status === 409 && e.codigo === "sem_resultado") return null;
    throw e;
  }
}
