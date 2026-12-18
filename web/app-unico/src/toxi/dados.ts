import { ErroApi, type ClienteApi } from "../api";
import { casoValido, soNumeroRuim, type Caso } from "../reports/casoAberto";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Toxicidade do dia, SÓ LEITURA: app_unico/secoes/toxicidade_dia (contrato no LEIAME.md de lá). Resposta com campo a
// mais ou a menos, valor fora da lista, conta que não fecha ou texto com link/Steam/IP/e-mail é erro: nada é mostrado.

export type Categoria = "valido" | "hack" | "smurf" | "hacksmurf" | "invalido" | "revisao" | "erro";

// mesma ordem e nomes de modulos/toxi/limpezas_por_dia.CATEGORIAS
export const CATEGORIAS: readonly (readonly [Categoria, string])[] = [
  ["valido", "Válidos"], ["hack", "Hack"], ["smurf", "Smurf"], ["hacksmurf", "Hack/Smurf"], ["invalido", "Outros inválidos"],
  ["revisao", "Revisão"], ["erro", "Erros"],
];

// situação que o servidor monta -> a categoria que ela tem de ter. Texto novo lá precisa entrar aqui.
const SITUACOES: Record<string, Categoria> = {
  "válido ✅": "valido", "Inválido - Hack/Smurf ❌": "hacksmurf", "Inválido - Hack ❌": "hack", "Inválido - Smurf ❌": "smurf",
  "Revisão Manual ⚠️": "revisao", "Erro de leitura": "erro", "Cancelado 🛑": "erro", "inválido ❌": "invalido",
};
const GRUPOS = ["aprovados", "smurf", "sem_prova", "hack", "link", "duplicado", "revisao", "outros"];
const SENSIVEL = /https?:\/\/|www\.|\b7656119\d{10}\b|\b\d{1,3}(?:\.\d{1,3}){3}\b|[\w.+-]+@[\w-]+\.[\w-]+/i;
const DATA = /^\d{2}\/\d{2}\/\d{4}$/;

export type Dia = { data: string; quantidade: number };
export type Report = {
  numero: string; resultado: string; grupo: string; categoria: Categoria; situacao: string; motivo: string; hora: string;
  em_revisao: boolean; caso: string | null;
};
/** `reports` só tem linha com número legível; as contagens são do dia inteiro e `semNumero` diz quantas ficaram fora. */
export type DoDia = {
  data: string; total: number; revisao: number; porCategoria: Partial<Record<Categoria, number>>; reports: Report[]; semNumero: number;
};
export type CasoDaFila = Caso & { data: string; etiqueta: string };
/** O último dia com limpeza completa da EQUIPE (nuvem). `dia` null = a nuvem respondeu que não há nenhum. */
export type Ultimo = { dia: string; por: string; quando: string | null } | { dia: null };
export type Fila = { casos: CasoDaFila[]; semNumero: number };

type Obj = Record<string, unknown>;
function exato(v: unknown, chaves: string[]): v is Obj {
  if (v === null || typeof v !== "object" || Array.isArray(v)) return false;
  const k = Object.keys(v);
  return k.length === chaves.length && chaves.every((c) => k.includes(c));
}
const unicos = (l: unknown[]) => new Set(l).size === l.length;
const tem = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k);

const numeroLegivel = (n: string) => /^\d{1,12}$/.test(n);

/** Confere a linha toda; do número, só que é texto (número ilegível tira a linha da lista, sem recusar o resto). */
function reportValido(r: unknown): r is Report {
  if (!exato(r, ["numero", "resultado", "grupo", "categoria", "situacao", "motivo", "hora", "em_revisao", "caso"])) return false;
  return typeof r.numero === "string"
    && typeof r.resultado === "string" && !SENSIVEL.test(r.resultado)
    && typeof r.motivo === "string" && !SENSIVEL.test(r.motivo)
    && typeof r.grupo === "string" && GRUPOS.includes(r.grupo)
    && typeof r.situacao === "string" && tem(SITUACOES, r.situacao) && r.categoria === SITUACOES[r.situacao]
    && typeof r.hora === "string" && /^(\d{2}:\d{2})?$/.test(r.hora)
    && r.em_revisao === (r.grupo === "revisao") && r.em_revisao === (r.categoria === "revisao")
    && (r.em_revisao ? typeof r.caso === "string" && /^c_[A-Za-z0-9_-]{16,64}$/.test(r.caso) : r.caso === null);
}

export function toxicidade(cliente: ClienteApi) {
  const ler = (rota: "dias" | "dia" | "fila" | "ultimo", p: Obj = {}) => cliente.ler<unknown>(`/api/toxicidade_dia/${rota}`, p);
  return {
    ultimo: async (): Promise<Ultimo> => {
      const r = await ler("ultimo");
      if (!exato(r, ["limpo", "dia", "por", "quando"]) || typeof r.limpo !== "boolean" || typeof r.por !== "string"
          || SENSIVEL.test(r.por)) throw new RespostaEstranha();
      if (!r.limpo) {
        if (r.dia !== null) throw new RespostaEstranha();
        return { dia: null };
      }
      if (typeof r.dia !== "string" || !DATA.test(r.dia)
          || !(r.quando === null || (typeof r.quando === "string" && /^\d{2}\/\d{2}\/\d{4} \d{2}:\d{2}$/.test(r.quando)))) throw new RespostaEstranha();
      return { dia: r.dia, por: r.por, quando: r.quando };
    },
    dias: async (): Promise<Dia[]> => {
      const r = await ler("dias");
      if (!exato(r, ["dias"]) || !Array.isArray(r.dias) || !r.dias.every((d) => exato(d, ["data", "quantidade"])
          && typeof d.data === "string" && DATA.test(d.data) && Number.isInteger(d.quantidade) && (d.quantidade as number) > 0)
          || !unicos(r.dias.map((d) => (d as Dia).data))) throw new RespostaEstranha();
      return r.dias as Dia[];
    },
    /** Os reports de UM dia: a data da resposta é a pedida e as contagens têm de bater com a lista. */
    dia: async (data: string): Promise<DoDia> => {
      const r = await ler("dia", { data });
      if (!exato(r, ["data", "contagens", "reports"]) || r.data !== data || !Array.isArray(r.reports)
          || !r.reports.every(reportValido) || !unicos(r.reports.map((x) => (x as Report).numero).filter(numeroLegivel))
          || !exato(r.contagens, ["total", "revisao", "por_categoria"])) throw new RespostaEstranha();
      const reports = r.reports as Report[];
      const conta: Partial<Record<Categoria, number>> = {};
      for (const x of reports) conta[x.categoria] = (conta[x.categoria] ?? 0) + 1;
      const { total, revisao, por_categoria: por } = r.contagens;
      if (total !== reports.length || revisao !== (conta.revisao ?? 0)
          || !exato(por, Object.keys(conta)) || !Object.entries(conta).every(([k, n]) => por[k] === n)) {
        throw new RespostaEstranha();
      }
      const legiveis = reports.filter((x) => numeroLegivel(x.numero));
      return {
        data, total: reports.length, revisao: conta.revisao ?? 0, porCategoria: conta,
        reports: legiveis, semNumero: reports.length - legiveis.length,
      };
    },
    /** Casos em revisão manual de todos os dias. */
    fila: async (): Promise<Fila> => {
      const r = await ler("fila");
      if (!exato(r, ["casos"]) || !Array.isArray(r.casos) || !r.casos.every((c) =>
          exato(c, ["caso", "numero", "data", "estado", "letras", "etiqueta"]) && typeof c.etiqueta === "string" && (casoValido(c) || soNumeroRuim(c))
          && typeof c.data === "string" && /^(\d{2}\/\d{2}\/\d{4}.{0,20})?$/.test(c.data))
          || !unicos(r.casos.map((c) => (c as CasoDaFila).caso))
          || !unicos(r.casos.map((c) => (c as CasoDaFila).numero).filter(numeroLegivel))) throw new RespostaEstranha();
      const todos = r.casos as CasoDaFila[];
      const casos = todos.filter((c) => casoValido(c));
      return { casos, semNumero: todos.length - casos.length };
    },
  };
}

const DA_EQUIPE: Record<string, string> = {
  equipe_nao_conectada: "Este PC não está conectado à equipe: não sei qual foi o último dia limpo.",
  limite_de_leituras: "A nuvem da equipe atingiu o limite de leituras: não consegui ler o último dia limpo. Tente mais tarde.",
};
export function mensagemUltimo(e: unknown): string {
  if (e instanceof ErroApi && e.codigo === "sem_ultimo_dia") return "";
  if (e instanceof ErroApi) return DA_EQUIPE[e.codigo] ?? "Não consegui ler o último dia limpo.";
  return mensagemErro(e);
}

export function mensagemToxi(e: unknown): string {
  if (e instanceof ErroApi) return "Não consegui ler os reports deste PC.";
  return mensagemErro(e);
}
