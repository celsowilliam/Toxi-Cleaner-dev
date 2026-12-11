import type { Celula, LinhaHw, Maquina } from "../ferramentas/scanner";

// Lógica pura da tela "Caça de smurf" (comparar contas): coincidência de partidas, filtro de período e agrupamento de máquinas.
// Só cálculo sobre o que já está na tela; nada aqui fala com o servidor.

/** A lista de partidas do admin só traz o INÍCIO. Uma partida conta como 42 min (certo) e pode ter acabado até os 55 (provável). */
export const DURACAO_MIN = 42;
export const ATE_MIN = 55;
const MIN = 60_000;

export type Partida = { conta: string; lobby: string; inicio: number };
export type Coincidencia = { a: Partida; b: Partida; tipo: "certa" | "provavel"; minutos: number };

const paraMs = (iso: string): number => new Date(iso).getTime();

/** Partidas de todas as contas (o horário vem como "AAAA-MM-DDTHH:MM:SS", hora do PC). Linhas com data inválida ficam de fora. */
export function partidasDe(contas: { letra: string; partidas_horarios?: { data: string; lobby: string }[] }[]): Partida[] {
  const saida: Partida[] = [];
  for (const c of contas) {
    for (const m of c.partidas_horarios ?? []) {
      const inicio = paraMs(m.data);
      if (Number.isFinite(inicio)) saida.push({ conta: c.letra, lobby: m.lobby, inicio });
    }
  }
  return saida.sort((x, y) => x.inicio - y.inicio);
}

const sobra = (a0: number, a1: number, b0: number, b1: number) => Math.min(a1, b1) - Math.max(a0, b0);

/** Pares de partidas de contas DIFERENTES que se sobrepõem: "certa" pelos 42 min; "provável" só se juntar pela janela até 55 min. */
export function coincidencias(partidas: Partida[]): Coincidencia[] {
  const saida: Coincidencia[] = [];
  for (let i = 0; i < partidas.length; i++) {
    for (let j = i + 1; j < partidas.length; j++) {
      const a = partidas[i], b = partidas[j];
      if (a.conta === b.conta) continue;
      if (b.inicio - a.inicio > ATE_MIN * MIN) break;              // ordenadas por início: o resto está longe demais
      const certa = sobra(a.inicio, a.inicio + DURACAO_MIN * MIN, b.inicio, b.inicio + DURACAO_MIN * MIN);
      if (certa > 0) { saida.push({ a, b, tipo: "certa", minutos: Math.round(certa / MIN) }); continue; }
      const provavel = sobra(a.inicio, a.inicio + ATE_MIN * MIN, b.inicio, b.inicio + ATE_MIN * MIN);
      if (provavel > 0) saida.push({ a, b, tipo: "provavel", minutos: 0 });
    }
  }
  return saida;
}

/** "AAAA-MM-DD" (dia local) de um instante. */
export const diaDe = (ms: number): string => {
  const d = new Date(ms);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

/** Dias que têm partida, do mais antigo ao mais novo. */
export const diasComPartida = (partidas: Partida[]): string[] => [...new Set(partidas.map((p) => diaDe(p.inicio)))].sort();

// ------------------------------------------------------------------ período do hardware e do HWID
export type Periodo = "ult3" | "3meses" | "tudo";
export const PERIODOS: [Periodo, string][] = [["ult3", "Últimos 3 de cada conta"], ["3meses", "Últimos 3 meses"], ["tudo", "Tudo"]];

const tresMesesAntes = (agora: Date): number => { const d = new Date(agora); d.setMonth(d.getMonth() - 3); return d.getTime(); };

/** Mantém, por conta, os registros do período. Cada conta sempre fica com o registro mais recente (a coluna nunca some por causa do filtro). */
export function filtrarPorConta<T>(porConta: Record<string, T[]>, data: (x: T) => string | null, periodo: Periodo, agora: Date): Record<string, T[]> {
  const saida: Record<string, T[]> = {};
  const corte = tresMesesAntes(agora);
  for (const [conta, itens] of Object.entries(porConta)) {
    const ordenados = [...itens].sort((x, y) => (paraMs(data(y) ?? "") || 0) - (paraMs(data(x) ?? "") || 0));
    if (periodo === "tudo") saida[conta] = ordenados;
    else if (periodo === "ult3") saida[conta] = ordenados.slice(0, 3);
    else saida[conta] = ordenados.filter((x, i) => i === 0 || (paraMs(data(x) ?? "") || 0) >= corte);
  }
  return saida;
}

export type LinhaMaquina = { chave: string; cpu: string; gpu: string; ram: string; windows: string; nome: string; porConta: Record<string, string | null>; recente: number };

/** Uma linha por conjunto igual de CPU, GPU, RAM, Windows e nome do PC; a célula de cada conta é o login mais recente com ele. */
export function linhasDeMaquinas(porConta: Record<string, Maquina[]>, periodo: Periodo, agora: Date): LinhaMaquina[] {
  const f = filtrarPorConta(porConta, (m) => m.data, periodo, agora);
  const mapa = new Map<string, LinhaMaquina>();
  for (const [conta, itens] of Object.entries(f)) {
    for (const m of itens) {
      const chave = [m.cpu, m.gpu, m.ram, m.windows, m.nome].join("|");
      let l = mapa.get(chave);
      if (!l) { l = { chave, cpu: m.cpu, gpu: m.gpu, ram: m.ram, windows: m.windows, nome: m.nome, porConta: {}, recente: 0 }; mapa.set(chave, l); }
      const ms = paraMs(m.data ?? "") || 0;
      const atual = l.porConta[conta] ? paraMs(l.porConta[conta]!) || 0 : -1;
      if (ms >= atual) l.porConta[conta] = m.data;
      l.recente = Math.max(l.recente, ms);
    }
  }
  return [...mapa.values()].sort((x, y) => y.recente - x.recente);
}

export type LinhaId = { tipo: string; rotulo: string; valor: string; generica: boolean; celulas: Record<string, Celula>; recente: number };

/** HWID: Windows primeiro, depois o resto, cada bloco do uso mais recente ao mais antigo. O período vale por conta e por tipo. */
export function linhasDeHwid(windows: LinhaHw[], hardware: LinhaHw[], periodo: Periodo, agora: Date): LinhaId[] {
  const todas = [...windows, ...hardware];
  const corte = tresMesesAntes(agora);
  // por conta e por tipo: os valores dela, do uso mais recente para o mais antigo
  const mantidos = new Set<string>();
  const contas = new Set(todas.flatMap((l) => Object.keys(l.celulas)));
  for (const conta of contas) {
    const tipos = new Set(todas.map((l) => l.tipo));
    for (const tipo of tipos) {
      const dela = todas.filter((l) => l.tipo === tipo && l.celulas[conta])
        .sort((x, y) => (paraMs(y.celulas[conta].ultimo ?? "") || 0) - (paraMs(x.celulas[conta].ultimo ?? "") || 0));
      dela.forEach((l, i) => {
        const ms = paraMs(l.celulas[conta].ultimo ?? "") || 0;
        const fica = periodo === "tudo" || (periodo === "ult3" ? i < 3 : i === 0 || ms >= corte);
        if (fica) mantidos.add(`${conta}|${l.tipo}|${l.valor}`);
      });
    }
  }
  const saida: LinhaId[] = [];
  for (const l of todas) {
    const celulas: Record<string, Celula> = {};
    for (const [conta, c] of Object.entries(l.celulas)) if (mantidos.has(`${conta}|${l.tipo}|${l.valor}`)) celulas[conta] = c;
    if (!Object.keys(celulas).length) continue;
    const recente = Math.max(0, ...Object.values(celulas).map((c) => paraMs(c.ultimo ?? "") || 0));
    saida.push({ tipo: l.tipo, rotulo: l.rotulo, valor: l.valor, generica: l.generica, celulas, recente });
  }
  const eh = (l: LinhaId) => (l.tipo === "WINDOWS" ? 0 : 1);
  return saida.sort((x, y) => eh(x) - eh(y) || y.recente - x.recente);
}
