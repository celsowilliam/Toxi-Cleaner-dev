import { ErroApi, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Garga > Registros e log: app_unico/secoes/punir (CONTRATO_PUNIR.md). SÓ LEITURA. Número só aparece quando veio certo.

export type Linha = { id: string; tipo: string; status: string; data: string; nivel: string; prova: string; perfil: string };
type Grupo = { total_links: number; links: Linha[]; sessao: Linha[] };
/** Punição sem report e sem resultado confirmado: só modalidade, dia e letras (nenhuma conta). */
export type Incerta = { id: number; tipo: string; modalidade: string; dia: string; letras: string[]; desde: string };
export type Registros = {
  incertas: Incerta[] | null;            // null: o app não conseguiu ler o registro de ações
  admin_id: string; placar: { smurfs: number; principais: number; corrigido: boolean } | null; planilhas: string[]; planilha: string;
  lido_em: string; smurf: Grupo;
  toxicidade: Grupo & { resumo: { punidos: number; banidos: number; alertas: number; por_nivel: Record<string, number> } };
};

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const num = (...v: unknown[]) => v.every((x) => Number.isInteger(x) && (x as number) >= 0);
const linha = (l: unknown) => obj(l) && ["id", "tipo", "status", "data", "nivel", "prova", "perfil"].every((c) => typeof l[c] === "string")
  && /^(https?:\/\/\S+( https?:\/\/\S+)*)?$/.test(l.prova as string);
const grupo = (g: unknown): g is Obj => obj(g) && num(g.total_links) && Array.isArray(g.links) && g.links.every(linha)
  && Array.isArray(g.sessao) && g.sessao.every(linha);

const incerta = (x: unknown) => obj(x) && Number.isInteger(x.id) && typeof x.tipo === "string"
  && typeof x.modalidade === "string" && /^[a-z_]{1,40}$/.test(x.modalidade)
  && typeof x.dia === "string" && /^\d{2}\/\d{2}\/\d{4}$/.test(x.dia) && typeof x.desde === "string" && /^\d{2}\/\d{2} \d{2}:\d{2}$/.test(x.desde)
  && Array.isArray(x.letras) && x.letras.every((l) => typeof l === "string" && /^\p{L}$/u.test(l));

export function registros(cliente: ClienteApi) {
  return {
    ler: async (): Promise<Registros> => {
      const r = await cliente.ler<unknown>("/api/punir/registros", {});
      if (!obj(r) || typeof r.admin_id !== "string" || typeof r.planilha !== "string" || typeof r.lido_em !== "string"
          || !Array.isArray(r.planilhas) || !r.planilhas.every((p) => typeof p === "string")
          || !(r.placar === null || (obj(r.placar) && num(r.placar.smurfs, r.placar.principais) && typeof r.placar.corrigido === "boolean"))
          || !(r.incertas === null || (Array.isArray(r.incertas) && r.incertas.every(incerta)))
          || !grupo(r.smurf) || !grupo(r.toxicidade)) throw new RespostaEstranha();
      const t = r.toxicidade.resumo;
      if (!obj(t) || !num(t.punidos, t.banidos, t.alertas) || !obj(t.por_nivel) || !num(...Object.values(t.por_nivel))) throw new RespostaEstranha();
      return r as unknown as Registros;
    },
    log: async (linhas: number) => {
      const r = await cliente.ler<unknown>("/api/punir/log", { linhas });
      if (!obj(r) || typeof r.texto !== "string" || typeof r.existe !== "boolean") throw new RespostaEstranha();
      return { texto: r.texto, existe: r.existe };
    },
  };
}

export function mensagemRegistros(e: unknown): string {
  if (e instanceof ErroApi) return "Não consegui ler os registros deste PC.";
  return mensagemErro(e);
}
