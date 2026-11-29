import { useEffect, useState } from "react";
import { ErroApi, SemSessao, type ClienteApi } from "../api";

// Reports > Semana (passo 6), SÓ LEITURA: app_unico/secoes/reports_semana (contrato no LEIAME.md de lá).
// Regra da tela: erro de leitura é erro, nunca semana vazia; e dado de outra semana ou partida nunca aparece como o pedido.
// Por isso toda resposta é conferida (formato e "cabeçalho": a semana ou a partida que voltou é a pedida).

export type Situacao = "extraida" | "gravada" | "ilegivel" | null;
export type Semana = { nome: string; situacao: Situacao; jogadores: number; partidas: number; reports: number; sem_veredito: number; ignorados: number };
export type Report = { por: string; id_reporter: string; motivo: string; round: string; hora: string };
export type Partida = {
  id: string; mapa: string; lobby: string; reporters: number; tem_demo_link: boolean; demo_no_pc: boolean; replay_pronto: boolean;
  limpa: boolean; sem_log: boolean; mapa_replay: string; conferencia: string[]; info_ilegivel: boolean; tem_veredito: boolean;
  decisao: string; reports: Report[];
};
export type Jogador = {
  id_gc: string; nick: string; num: string; banido: boolean; finalizado: boolean; decisao_final: string; total: number;
  reporters: number; toxi: number; anti: number; sem_veredito: number; partidas: Partida[];
};
export type Linhas = { semana: string; jogadores: Jogador[] };
export type Veredito = { id_gc: string; partida: string; decisao: string; texto: string; provas: string[]; quando: string };
export type Rascunho = { partida: string; id_gc: string; nome: string; texto: string; provas: string[] };
export type Final = { id_gc: string; decisao: string; partidas: string[]; texto: string; obs: string; quando: string };
export type Vereditos = { semana: string; vereditos: Veredito[]; rascunhos: Rascunho[]; finais: Final[] };
export type Resumo = {
  partida: string; mapa: string; limpo_em: string;
  reports: { por: string; reportado: string; motivo: string; round: string; data: string }[];
  jogadores: { j: string; nome: string; id_gc: string }[];
  falas: { j: string; linhas: { ini: number; fim: number; texto: string }[] }[];
  chat: { tick: number; j: string; nome: string; time: boolean; texto: string }[];
  tks: { tick: number; autor: string; vitima: string; arma: string }[];
  saidas: { tick: number; j: string; motivo: string }[];
};

export const ENDERECO_CLASSICO = "http://127.0.0.1:8771/report";

export class RespostaEstranha extends Error {
  constructor() { super("resposta_estranha"); this.name = "RespostaEstranha"; }
}

const lista = (v: unknown): v is Record<string, unknown>[] => Array.isArray(v) && v.every((x) => x !== null && typeof x === "object");

function conferir<T>(d: unknown, ok: (r: Record<string, unknown>) => boolean): T {
  const r = d as Record<string, unknown> | null;
  if (!r || r.ok !== true || !ok(r)) throw new RespostaEstranha();
  return r as T;
}

export function reportsSemana(cliente: ClienteApi) {
  const ler = (rota: string, p: Record<string, unknown> = {}) => cliente.ler<unknown>(`/api/reports_semana/${rota}`, p);
  return {
    semanas: async () => conferir<{ semanas: Semana[] }>(await ler("semanas"), (r) => lista(r.semanas)),
    linhas: async (semana: string) => conferir<Linhas>(await ler("linhas", { semana }), (r) =>
      r.semana === semana && lista(r.jogadores) && r.jogadores.every((j) => {
        const ps = j.partidas;
        return lista(ps) && ps.every((p) => lista(p.reports) && Array.isArray(p.conferencia));
      })),
    vereditos: async (semana: string) => conferir<Vereditos>(await ler("vereditos", { semana }), (r) =>
      r.semana === semana && [r.vereditos, r.rascunhos, r.finais].every(lista)),
    resumo: async (partida: string) => conferir<Resumo>(await ler("resumo", { partida }), (r) =>
      r.partida === partida && [r.reports, r.jogadores, r.falas, r.chat, r.tks, r.saidas].every(lista)),
  };
}

export function mensagemErro(e: unknown): string {
  if (e instanceof SemSessao) return "A sessão terminou. Abra o app de novo pelo atalho.";
  if (e instanceof RespostaEstranha) return "Erro de leitura: a resposta não é a que a tela pediu. Tente de novo.";
  if (e instanceof ErroApi) {
    const m: Record<string, string> = {
      sem_planilha: "Nenhuma planilha neste PC. Extraia a semana no Replay clássico.",
      planilha_ilegivel: "A planilha está sendo gravada ou está com defeito. Tente de novo.",
      semana_nao_encontrada: "Não achei esta semana na planilha. Tente de novo.",
      sem_resumo: "Não achei o resumo desta partida.",
      replay_ausente: "Não achei o Replay GC neste PC.",
      semana_invalida: "O pedido foi recusado: semana inválida.",
      partida_invalida: "O pedido foi recusado: partida inválida.",
      pedido_invalido: "O pedido foi recusado.",
      vereditos_ilegiveis: "Não consegui ler os vereditos. Tente de novo.",
      rascunhos_ilegiveis: "Não consegui ler os rascunhos. Tente de novo.",
      finais_ilegiveis: "Não consegui ler os fechamentos. Tente de novo.",
      banidos_ilegivel: "Não consegui ler a lista de banidos. Tente de novo.",
      resumo_ilegivel: "Não consegui ler o resumo desta partida. Tente de novo.",
    };
    return m[e.codigo] ?? "Erro de leitura. Tente de novo.";
  }
  return "Não consegui falar com o app.";
}

export type Leitura<T> = { carregando: boolean; dados?: T; erro?: string };

/** Leitura amarrada à chave: o que foi lido para outra chave (outra semana, ou antes do "Atualizar") nunca é devolvido,
 *  nem no primeiro desenho depois da troca; resposta atrasada é descartada. `chave` null = ainda não há o que ler. */
export function useLeituraDaChave<T>(ler: () => Promise<T>, chave: string | null,
                                     traduzir: (e: unknown) => string = mensagemErro): Leitura<T> {
  const [estado, setEstado] = useState<{ chave: string; dados?: T; erro?: string } | null>(null);
  useEffect(() => {
    if (chave === null) return;
    let vale = true;
    setEstado(null);
    ler().then((dados) => { if (vale) setEstado({ chave, dados }); },
               (e) => { if (vale) setEstado({ chave, erro: traduzir(e) }); });
    return () => { vale = false; };
  }, [chave]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (!estado || estado.chave !== chave) return { carregando: true };
  return { carregando: false, dados: estado.dados, erro: estado.erro };
}

// ------------------------------------------------------------------ como o clássico mostra e monta
export function roundTela(round: string): string {
  return /^\d+$/.test(round) ? String(Number(round) + 1) : round || "?";
}

export function mapaTela(p: Pick<Partida, "mapa" | "mapa_replay">): string {
  const m = [p.mapa, p.mapa_replay].find((x) => /^de_./.test(x || ""));
  return m ? m.charAt(3).toUpperCase() + m.slice(4) : "Mapa não informado";
}

export function situacaoDemo(p: Partida): string {
  if (p.limpa) return "limpa: ficou só o resumo";
  if (p.demo_no_pc) return "demo no PC";
  if (p.replay_pronto) return "replay salvo no PC";
  return p.tem_demo_link ? "demo não baixada" : "demo sem link na planilha";
}

export function textoReport(p: Partida, v: Veredito): string {
  const quem = [...new Set(p.reports.map((r) => r.id_reporter))].join(", ");
  return [v.provas.join(" "), v.texto || v.decisao, `Partida ${p.id}`, `Reportado por ${quem}`].filter(Boolean).join(" - ");
}

export function tomDaDecisao(decisao: string): string {
  if (/^nada\b/i.test(decisao)) return "nada";
  if (/\bban/i.test(decisao)) return "ban";
  if (/^alerta/i.test(decisao)) return "alerta";
  if (/cart[aã]o\s*[12]\b/i.test(decisao)) return "cartao";
  if (/cart[aã]o\s*\d/i.test(decisao)) return "forte";
  return "";
}

export function tempo(segundos: number): string {
  const z = (n: number) => String(Math.floor(n)).padStart(2, "0");
  return `${z(segundos / 60)}:${z(segundos % 60)}`;
}
