import { useEffect, useState } from "react";
import { ErroApi, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Partida (passo 5), SÓ LEITURA: app_unico/secoes/partida_dados (partidas importadas do Replay GC).
// Erro de leitura é erro, nunca lista vazia; e o detalhe só aceita linhas da partida pedida (a resposta de `partida`
// não repete a chave no topo, então a conferência é linha a linha).

export type PartidaLista = { id: string; data: string | null; mapa: string | null; tem_resumo: boolean; vereditos: number };
export type Situacao = "nunca" | "importando" | "concluida" | "falhou";
export type Importacao = {
  situacao: Situacao; erro: string | null; tipos: Record<string, { pulados?: Record<string, number> }>; avisos: string[];
  tem_dados: boolean; ultima_importacao: string | null;
};
export type Veredito = { semana: string; jogador: string; partida: string; decisao: string; texto: string; prova: string; quando: string };
export type Rascunho = { partida: string; jogador: string; texto: string; prova: string; nome: string; gc: string };
export type Quadro = {
  tipo: string; ident: string; pessoa: string; fonte: string; estado: string; semana: string; quando: string;
  analisados: string; vereditos: string;      // JSON em texto
};
/** `fora`: saiu dos dados importados (as listas vêm vazias e não querem dizer "sem veredito"). */
export type Fora = "apagada" | "expirada";
export type Detalhe = { vereditos: Veredito[]; rascunhos: Rascunho[]; quadro: Quadro[]; fora?: Fora };

type Obj = Record<string, unknown>;
const objeto = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const lista = (v: unknown): v is Obj[] => Array.isArray(v) && v.every(objeto);
const textos = (r: Obj, campos: string[]) => campos.every((c) => typeof r[c] === "string");
const textoOuNulo = (v: unknown) => v === null || typeof v === "string";

/** `ok: false` vem com HTTP 200: vira erro com o código, nunca dado. */
function conferir<T>(d: unknown, ok: (r: Obj) => boolean): T {
  if (objeto(d) && d.ok === false && typeof d.erro === "string") throw new ErroApi(200, d.erro);
  if (!objeto(d) || d.ok !== true || !ok(d)) throw new RespostaEstranha();
  return d as T;
}

export function partidaDados(cliente: ClienteApi) {
  const ler = (rota: string, p: Obj = {}) => cliente.ler<unknown>(`/api/partida_dados/${rota}`, p);
  return {
    lista: async () => conferir<{ partidas: PartidaLista[] }>(await ler("lista"), (r) =>
      lista(r.partidas) && r.partidas.every((p) => typeof p.id === "string" && /^\d+$/.test(p.id) && textoOuNulo(p.data) &&
        textoOuNulo(p.mapa) && typeof p.tem_resumo === "boolean" && typeof p.vereditos === "number")),
    // `pulados` malformado é erro: sem ele a importação parcial pareceria completa
    importacao: async () => conferir<Importacao>(await ler("importacao"), (r) =>
      ["nunca", "importando", "concluida", "falhou"].includes(r.situacao as string) && textoOuNulo(r.erro) &&
      objeto(r.tipos) && Object.values(r.tipos).every((t) => objeto(t) && (t.pulados === undefined ||
        (objeto(t.pulados) && Object.values(t.pulados).every((n) => typeof n === "number")))) &&
      Array.isArray(r.avisos) && r.avisos.every((a) => typeof a === "string") &&
      typeof r.tem_dados === "boolean" && textoOuNulo(r.ultima_importacao)),
    partida: async (id: string) => conferir<Detalhe>(await ler("partida", { partida: id }), (r) =>
      (r.fora === undefined || r.fora === "apagada" || r.fora === "expirada") &&
      lista(r.vereditos) && r.vereditos.every((v) => v.partida === id &&
        textos(v, ["semana", "jogador", "decisao", "texto", "prova", "quando"])) &&
      lista(r.rascunhos) && r.rascunhos.every((v) => v.partida === id && textos(v, ["jogador", "texto", "prova", "nome"])) &&
      lista(r.quadro) && r.quadro.every((q) => q.tipo === "partida" && q.ident === id &&
        textos(q, ["pessoa", "fonte", "estado", "semana", "quando", "analisados", "vereditos"]))),
  };
}
export type Api = ReturnType<typeof partidaDados>;

export const INTERVALO_MS = 2000;

/** Estado da importação. Enquanto "importando", pergunta de novo; uma falha no meio não para as perguntas. */
export function useImportacao(api: Api, vez: number): { vez: number; dados?: Importacao; erro?: string } | null {
  const [estado, setEstado] = useState<{ vez: number; dados?: Importacao; erro?: string } | null>(null);
  useEffect(() => {
    let vale = true;
    let espera: ReturnType<typeof setTimeout> | undefined;
    let ultimo: Importacao | undefined;
    const perguntar = () => {
      const de_novo = () => { if (ultimo?.situacao === "importando") espera = setTimeout(perguntar, INTERVALO_MS); };
      api.importacao().then(
        (dados) => { if (!vale) return; ultimo = dados; setEstado({ vez, dados }); de_novo(); },
        (e) => { if (!vale) return; setEstado({ vez, dados: ultimo, erro: mensagemErro(e) }); de_novo(); });
    };
    perguntar();
    return () => { vale = false; clearTimeout(espera); };
  }, [api, vez]);
  return estado && estado.vez === vez ? estado : null;
}

const TIPOS: Record<string, string> = {
  vereditos: "vereditos", rascunhos: "rascunhos", finais: "fechamentos", banidos: "banidos", reports: "reports",
  partidas: "partidas", quadro_local: "quadro", quadro_drive: "quadro do Drive", perfil: "perfil",
};

/** Uma linha por tipo e motivo com algo pulado. */
export function pulados(tipos: Importacao["tipos"]): string[] {
  return Object.entries(tipos).flatMap(([tipo, t]) => Object.entries(t.pulados ?? {}).filter(([, n]) => n > 0)
    .map(([motivo, n]) => `${TIPOS[tipo] ?? tipo}: ${n} (${motivo === "em_uso" ? "em uso" : motivo})`));
}

const NAO_APAGOU: Record<string, string> = {
  origem_ausente: "não achei a pasta do Replay GC",
  pasta_dados_ausente: "não achei a pasta de dados do Replay",
  planilha_ausente: "não achei a planilha do Replay",
  arquivo_sumiu: "um arquivo já importado sumiu do Replay",
  leitura_pulada: "algum item não pôde ser lido",
  pasta_vazia: "a pasta de dados do Replay está sem partidas",
  teto: "partidas demais sumiram do Replay de uma vez",
};

export function textoAviso(codigo: string): string {
  const motivo = /^nada_apagado_(.+)$/.exec(codigo)?.[1];
  if (motivo) return `Nada foi apagado dos dados importados: ${NAO_APAGOU[motivo] ?? `motivo ${motivo}`}.`;
  // vem depois de gravar: o apagamento pode ter acontecido, só o arquivo temporário do banco ficou por esvaziar
  if (codigo === "wal_nao_truncado") {
    return "O banco estava em uso: o arquivo temporário não foi esvaziado e ainda pode guardar o que saiu. A próxima importação tenta de novo.";
  }
  if (codigo === "origem_ausente") return "Não achei a pasta do Replay GC neste PC.";
  if (codigo === "copias_dpapi_nao_lidas") return "As cópias de segurança cifradas não são lidas.";
  return `Aviso da importação: ${codigo}`;
}

export function mapaImportado(mapa: string | null): string {
  if (!mapa) return "Mapa não informado";
  return /^de_./.test(mapa) ? mapa.charAt(3).toUpperCase() + mapa.slice(4) : mapa;
}

/** Quantos analisados e o dicionário de decisões do quadro; null = não consegui ler (nunca zero). */
export function lerQuadro(q: Quadro): { analisados: number | null; decisoes: Record<string, { decisao: string }> | null } {
  const ler = (t: string): unknown => { try { return JSON.parse(t); } catch { return null; } };
  const a = ler(q.analisados), v = ler(q.vereditos);
  return { analisados: Array.isArray(a) ? a.length : null, decisoes: objeto(v) ? (v as Record<string, { decisao: string }>) : null };
}
