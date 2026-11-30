import { useEffect, useRef, useState } from "react";
import { ErroApi, SemSessao, type ClienteApi } from "../api";

// Histórico (passo 3), SÓ LEITURA: app_unico/secoes/historico (Toxi: reports GC, limpezas, equipe, placar) e
// app_unico/secoes/historico_replay (Replay: resumo, semanas, quadro do time). Regra da tela: nick e ID de jogador
// só no detalhe de um caso (número de report é número de caso e pode aparecer).

export type Grupo = { chave: string; rotulo: string };
export type ReportsGc = {
  periodo: string; grupos: Grupo[];
  kpis: { total: number; media: number; pico_valor: number; pico_rotulo: string; aprovados: number; por_grupo: Record<string, number> };
  barras: { rotulo: string; grupos: Record<string, number> }[];
};
export type DiaLimpeza = { data: string; quantidade: number };
export type ReportLimpeza = { id: string; data_report: string; status: string; motivo: string };
export type RegistroEquipe = { id: string; acao: string; quando: string; quem: string; tipo: string; titulo: string; detalhes: string[] };
export type LinhaPlacar = { dia: string; nome: string; smurfs: number; principais: number };
export type ResumoReplay = { jogadores: number; partidas: number; casos: number; sem_veredito: number; importado_em: string };
export type SemanaReplay = { semana: string; casos: number; jogadores: number; com_veredito: number };
export type LinhaQuadro = { tipo: string; ident: string; pessoa: string; fonte: string; estado: string; semana: string; quando: string;
  n_analisados: number; decisoes: Record<string, { decisao: string; quando: string }> };

export const PERIODOS = [["dia", "Dia"], ["semana", "Semana"], ["mes", "Mês"], ["trimestre", "Últimos 3 meses"], ["ano", "Ano"]] as const;
export const ACOES = [["todos", "Todas"], ["ban", "Ban"], ["cartao", "Cartão"], ["observacao", "Observação"], ["alerta", "Alerta"]] as const;
export const ROTULO_ACAO: Record<string, string> = {
  ban: "Ban", cartao: "Cartão", desbanir_e_cartao: "Desbaniu e cartão", observacao: "Observação", alerta: "Alerta",
};

export function historico(cliente: ClienteApi) {
  const toxi = <T>(rota: string, p: Record<string, unknown> = {}) => cliente.ler<T>(`/api/historico/${rota}`, p);
  const replay = <T>(rota: string, p: Record<string, unknown> = {}) => cliente.ler<T>(`/api/historico_replay/${rota}`, p);
  return {
    reportsGc: (periodo: string) => toxi<ReportsGc>("reports_gc", { periodo }),
    dias: () => toxi<{ dias: DiaLimpeza[] }>("limpezas_dias"),
    dia: (data: string) => toxi<{ data: string; reports: ReportLimpeza[] }>("limpezas_dias", { data }),
    equipe: (acao: string, busca = "", modulo: "todos" | "garga" = "todos") => toxi<{ registros: RegistroEquipe[] }>("equipe",
      { acao, limite: 300, ...(busca ? { busca } : {}), ...(modulo !== "todos" ? { modulo } : {}) }),
    placar: (desde: string, ate: string) => toxi<{ linhas: LinhaPlacar[] }>("placar", { desde, ate }),
    resumoReplay: () => replay<ResumoReplay>("resumo"),
    semanasReplay: () => replay<{ semanas: SemanaReplay[] }>("semanas"),
    quadro: (tipo: "semana" | "partida") => replay<{ quadro: LinhaQuadro[] }>("quadro", { tipo }),
  };
}

/** Erro previsto do servidor -> frase curta para a tela (o código nunca traz dado de jogador). */
export function mensagemErro(e: unknown): string {
  if (e instanceof SemSessao) return "A sessão terminou. Abra o app de novo pelo atalho.";
  if (e instanceof ErroApi) {
    const m: Record<string, string> = {
      fonte_indisponivel: "Esta fonte ainda não está ligada no app novo.",
      config_indisponivel: "Não consegui ler a configuração do app.",
      equipe_nao_conectada: "O app não está conectado à equipe. Configure o código em Configurações > Equipe.",
      codigo_recusado: "O código da equipe foi recusado.",
      limite_de_leituras: "A equipe atingiu o limite de leituras por hora. Tente daqui a pouco.",
      banco_nao_importado: "Os dados do Replay ainda não foram importados para o app novo.",
      banco_indisponivel: "Não consegui abrir os dados do Replay.",
      periodo_invalido: "Período inválido.",
    };
    return m[e.codigo] ?? "Não consegui ler agora.";
  }
  return "Não consegui falar com o app.";
}

/** Leitura simples com estado de carregando/erro; descarta resposta velha quando a chave muda. */
export function useLeitura<T>(ler: (() => Promise<T>) | null, chave: string) {
  const [estado, setEstado] = useState<{ dados?: T; erro?: string; carregando: boolean }>({ carregando: true });
  const vez = useRef(0);
  useEffect(() => {
    if (!ler) { setEstado({ carregando: false, erro: "Abra pelo app para ver o histórico." }); return; }
    const minha = ++vez.current;
    setEstado((s) => ({ ...s, carregando: true, erro: undefined }));
    ler().then((dados) => { if (vez.current === minha) setEstado({ dados, carregando: false }); },
               (e) => { if (vez.current === minha) setEstado({ erro: mensagemErro(e), carregando: false }); });
  }, [chave]);   // eslint-disable-line react-hooks/exhaustive-deps
  return estado;
}

export function hojeIso(d = new Date()) {
  const z = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}`;
}
