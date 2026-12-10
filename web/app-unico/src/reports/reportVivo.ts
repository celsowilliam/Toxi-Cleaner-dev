import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "./dados";
import { RESULTADOS, type Conta } from "./acaoReal";

// B4, "Analisar" do Limpar Toxi (CONTRATO_PUNIR.md, "report ao vivo" e toxi.resultado). A leitura ao vivo e o Resultado
// estão DESLIGADOS no servidor (501). O report vai pelo id opaco; o que volta tem de ser do mesmo número (186184).

export type Pendente = { numero: string; caso: string; grupo: "aprovados" | "revisao" | "analise" };
export type Situacao = "pendente" | "resolvido" | "duvida";
export type Jogador = Conta & { letra: string };
export type Pagina = {
  outros_do_dia?: string[];   // outros pendentes do dia com algum dos mesmos reportados
  caso: string; numero: string; situacao: Situacao; jogadores: Jogador[]; reportante: Conta; tipo: string;
  modo_jogo: string; partida: string; descricao: string; provas: string; links: string[]; lido_em: string;
  classes?: ("confiavel" | "desconhecido" | "suspeito" | "perigoso")[];   // de cada link; o app só abre o confiável
};
export type DadosResultado = { staff: string; obs: string; notificar?: "sim" };
export type CorpoResultado = {
  tipo: "toxi.resultado"; caso: string; decisao: "invalido" | "insuficiente"; letras: string[]; dados: DadosResultado;
};
export type ResumoResultado = {
  notificar: boolean;   // decisão 23: o jogador será notificado antes do Salvar
  numero: string; resultado: string; comentario: string; letras: Jogador[]; dados: DadosResultado;
};
export type PreparadoResultado = { corpo: CorpoResultado; resumo: ResumoResultado; token: string | null };

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const txts = (o: Obj, ...c: string[]) => c.every((k) => typeof o[k] === "string");
const CASO = /^c_[A-Za-z0-9_-]{16,64}$/;
const SITUACOES = ["pendente", "resolvido", "duvida"];
const jogador = (v: unknown, n: number): v is Jogador => obj(v) && v.letra === "ABCDEF"[n] && txts(v, "id", "nick")
  && /^\d{1,12}$/.test(v.id as string);

export async function lerPendentes(cliente: ClienteApi, data: string): Promise<Pendente[]> {
  const r = await cliente.ler<unknown>("/api/report_vivo/pendentes", { data });
  if (!obj(r) || r.data !== data || !Array.isArray(r.reports)
      || !r.reports.every((x) => obj(x) && typeof x.numero === "string" && /^\d{1,12}$/.test(x.numero)
        && typeof x.caso === "string" && CASO.test(x.caso) && (x.grupo === "aprovados" || x.grupo === "revisao"))) {
    throw new RespostaEstranha();
  }
  return r.reports as Pendente[];
}

export async function lerAoVivo(cliente: ClienteApi, p: Pendente): Promise<Pagina> {
  const r = await cliente.ler<unknown>("/api/report_vivo/ler", { caso: p.caso });
  if (!obj(r) || r.caso !== p.caso || r.numero !== p.numero || !SITUACOES.includes(r.situacao as string)
      || !Array.isArray(r.jogadores) || r.jogadores.length < 1 || r.jogadores.length > 6 || !r.jogadores.every(jogador)
      || !obj(r.reportante) || !txts(r.reportante, "id", "nick")
      || !txts(r, "tipo", "modo_jogo", "partida", "descricao", "provas", "lido_em")
      || !Array.isArray(r.links) || !r.links.every((u) => typeof u === "string")) throw new RespostaEstranha();
  return r as unknown as Pagina;
}

const exato = (v: unknown, chaves: string[]): v is Obj => obj(v) && Object.keys(v).length === chaves.length
  && chaves.every((c) => c in v);
const rotuloDe = (decisao: string) => RESULTADOS.find(([v]) => v === decisao)?.[1];

function resumoValido(r: unknown, pagina: Pagina, corpo: CorpoResultado): r is ResumoResultado {
  return exato(r, ["numero", "resultado", "comentario", "letras", "dados", "notificar"]) && typeof r.notificar === "boolean"
    && r.numero === pagina.numero && r.resultado === rotuloDe(corpo.decisao) && typeof r.comentario === "string"
    && exato(r.dados, Object.keys(corpo.dados)) && r.dados.staff === corpo.dados.staff && r.dados.obs === corpo.dados.obs
    && r.dados.notificar === corpo.dados.notificar
    && Array.isArray(r.letras) && r.letras.length === corpo.letras.length
    // as contas da conferência são as mesmas, na mesma letra, que a leitura mostrou
    && r.letras.every((l, n) => jogador(l, n) && l.id === pagina.jogadores[n].id);
}

export async function prepararResultado(cliente: ClienteApi, pagina: Pagina, corpo: CorpoResultado): Promise<PreparadoResultado> {
  const r = await cliente.ler<unknown>("/api/acao/preparar", corpo);
  if (exato(r, ["bloqueado", "resumo"]) && r.bloqueado === true && resumoValido(r.resumo, pagina, corpo)) {
    return { corpo, resumo: r.resumo, token: null };
  }
  if (exato(r, ["token", "expira_em", "resumo"]) && typeof r.token === "string" && r.token
      && typeof r.expira_em === "number" && resumoValido(r.resumo, pagina, corpo)) {
    return { corpo, resumo: r.resumo, token: r.token };
  }
  throw new RespostaEstranha();
}

const MENSAGENS: Record<string, string> = {
  report_nao_confere: "A página aberta é de outro report. Nada foi lido: confira no site.",
  caso_nao_consegui_ler: "Não consegui ler os jogadores deste report. Confira no site.",
  caso_nao_encontrado: "Este report não está mais entre os pendentes. Use Atualizar.",
  leitura_indisponivel: "Não consegui ler a página (navegador, login ou perfil em uso). Tente mais tarde.",
  dados_ilegiveis: "Não consegui ler os reports salvos deste PC.",
};

export const LEITURA_DESLIGADA = "Analisar está indisponível neste PC.";

export function mensagemVivo(e: unknown): string {
  if (e instanceof AcaoIndisponivel) return LEITURA_DESLIGADA;
  if (e instanceof ErroApi) return MENSAGENS[e.codigo] ?? "Não consegui ler o report.";
  return mensagemErro(e);
}
