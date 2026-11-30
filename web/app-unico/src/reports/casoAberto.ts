import { ErroApi, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "./dados";

// Reports > Caso aberto (passo 8b), SÓ LEITURA e SIMULAÇÃO: app_unico/secoes/caso_aberto (contrato no LEIAME.md de lá).
// A tela só mostra número do caso e letras. Por isso toda resposta é conferida por inteiro: campo a mais (um nick, por
// exemplo), texto fora da lista ou caso diferente do pedido é erro, nunca é mostrado.

export const QUEM_DECIDE = "Quem decide é o staff.";
// a mesma frase de toxigarga_core/history/presenca.py: sem resposta, nunca "ninguém"
export const PRESENCA_INDISPONIVEL = "Presença indisponível: não deu para saber se outro admin está neste report.";

// (valor, rótulo) do servidor (modulos/toxi/decisao.py + "Sem decisão"). Mudou lá, muda aqui: senão a tela recusa.
export const DECISOES: readonly (readonly [string, string])[] = [
  ["nada", "Nada"], ["alerta", "Alerta"], ["1", "C1"], ["2", "C2"], ["3", "C3"], ["4", "C4"], ["5", "C5"], ["ban", "Ban"],
  ["sem_decisao", "Sem decisão"],
];

export type Caso = { caso: string; numero: string; estado: "ok" | "nao_consegui_ler"; letras: string[] };
export type Item = { letra: string; decidir: string; punir: string; devolver_rp: string; recebe_devolucao: boolean };

type Obj = Record<string, unknown>;

/** Objeto com exatamente estas chaves. */
function exato(v: unknown, chaves: string[]): v is Obj {
  if (v === null || typeof v !== "object" || Array.isArray(v)) return false;
  const k = Object.keys(v);
  return k.length === chaves.length && chaves.every((c) => k.includes(c));
}

const CHAVES_CASO = ["caso", "numero", "estado", "letras"];
const iguais = (a: unknown, b: string[]) => Array.isArray(a) && a.length === b.length && b.every((x, i) => a[i] === x);

export function casoValido(c: Obj): boolean {
  if (typeof c.caso !== "string" || !/^c_[A-Za-z0-9_-]{16,64}$/.test(c.caso)) return false;
  if (typeof c.numero !== "string" || !/^\d{1,12}$/.test(c.numero)) return false;
  if (!Array.isArray(c.letras)) return false;
  const n = c.letras.length;
  if (!iguais(c.letras, [..."ABCDEF".slice(0, n)])) return false;
  return c.estado === "ok" ? n >= 1 : c.estado === "nao_consegui_ler" && n === 0;
}

/** Linha da lista certa em tudo, menos no número do report (texto não numérico): sai sozinha, sem derrubar as outras. */
export function soNumeroRuim(c: Obj): boolean {
  return typeof c.numero === "string" && !casoValido(c) && casoValido({ ...c, numero: "0" });
}

/** O que cada decisão tem de dizer, para a simulação nunca mostrar outra coisa. */
function itemValido(i: unknown, letra: string, valor: string, rotulo: string): boolean {
  if (!exato(i, ["letra", "decidir", "punir", "devolver_rp", "recebe_devolucao"])) return false;
  const punir = valor === "sem_decisao" ? "não aplica nada (ainda sem decisão)"
    : valor === "nada" ? "não pune" : `aplicaria ${rotulo}`;
  const papel = valor === "sem_decisao" ? "Sem decisão" : valor === "nada" ? "Reportado" : "Punido";
  return i.letra === letra && i.decidir === rotulo && i.punir === punir && i.devolver_rp === papel
    && i.recebe_devolucao === (valor === "nada");
}

export function casoAberto(cliente: ClienteApi) {
  const ler = (rota: "casos" | "caso" | "simular" | "presenca" | "presenca_sair", p: Obj) => cliente.ler<unknown>(`/api/caso_aberto/${rota}`, p);
  return {
    /** `semNumero`: quantas linhas ficaram de fora pelo número. Qualquer outro defeito recusa a lista inteira. */
    casos: async (): Promise<{ casos: Caso[]; semNumero: number }> => {
      const r = await ler("casos", {});
      if (!exato(r, ["casos"]) || !Array.isArray(r.casos)
          || !r.casos.every((c) => exato(c, CHAVES_CASO) && (casoValido(c) || soNumeroRuim(c)))) throw new RespostaEstranha();
      const todos = r.casos as Caso[];
      if (new Set(todos.map((c) => c.caso)).size !== todos.length) throw new RespostaEstranha();
      const casos = todos.filter((c) => casoValido(c));
      return { casos, semNumero: todos.length - casos.length };
    },
    /** Detalhe do caso escolhido: tem de ser o mesmo número, estado e letras da lista. */
    caso: async (pedido: Caso): Promise<Caso> => {
      const r = await ler("caso", { caso: pedido.caso });
      if (!exato(r, [...CHAVES_CASO, "decisoes", "quem_decide"]) || !casoValido(r)
          || r.caso !== pedido.caso || r.numero !== pedido.numero
          || !iguais(r.letras, pedido.letras) || r.quem_decide !== QUEM_DECIDE
          || !Array.isArray(r.decisoes) || r.decisoes.length !== DECISOES.length
          || !r.decisoes.every((d, n) => exato(d, ["valor", "texto"]) && d.valor === DECISOES[n][0] && d.texto === DECISOES[n][1])) {
        throw new RespostaEstranha();
      }
      return pedido;
    },
    /** Só aviso. Frase vazia = ninguém mais; resposta fora do formato é erro (vira "não deu para saber" na tela). */
    presenca: async (pedido: Caso): Promise<string> => {
      const r = await ler("presenca", { caso: pedido.caso });
      if (!exato(r, ["caso", "aviso"]) || r.caso !== pedido.caso || typeof r.aviso !== "string") throw new RespostaEstranha();
      return r.aviso;
    },
    sairPresenca: async (pedido: Caso): Promise<void> => { await ler("presenca_sair", { caso: pedido.caso }); },
    /** Só simula: o corpo leva o id opaco do caso, a decisão e as letras. */
    simular: async (pedido: Caso, decisao: string, letras: string[]): Promise<Item[]> => {
      const rotulo = DECISOES.find(([v]) => v === decisao)?.[1];
      const escolhidas = [...letras].sort();
      const r = await ler("simular", { caso: pedido.caso, decisao, letras: escolhidas });
      if (rotulo === undefined
          || !exato(r, ["caso", "numero", "executada", "decisao", "itens", "aviso", "quem_decide"])
          || r.caso !== pedido.caso || r.numero !== pedido.numero || r.executada !== false || r.decisao !== rotulo
          || typeof r.aviso !== "string" || r.quem_decide !== QUEM_DECIDE
          || !Array.isArray(r.itens) || r.itens.length !== escolhidas.length
          || !r.itens.every((i, n) => itemValido(i, escolhidas[n], decisao, rotulo))) {
        throw new RespostaEstranha();
      }
      return r.itens as Item[];
    },
  };
}

const MENSAGENS: Record<string, string> = {
  caso_nao_encontrado: "Não achei este caso: ele saiu da revisão ou o app foi reaberto. Use Atualizar.",
  caso_nao_consegui_ler: "Não consegui ler os jogadores deste caso, então não dá para simular.",
  config_indisponivel: "Não consegui ler a configuração do ToxiBot neste PC.",
  dados_ilegiveis: "Não consegui ler o histórico de reports. Tente de novo.",
  campos_invalidos: "O pedido foi recusado.",
  caso_invalido: "O pedido foi recusado: caso inválido.",
  decisao_invalida: "O pedido foi recusado: decisão inválida.",
  letras_invalidas: "O pedido foi recusado: letras inválidas.",
  letra_invalida: "O pedido foi recusado: este caso não tem uma das letras. Use Atualizar.",
};

export function mensagemCaso(e: unknown): string {
  if (e instanceof ErroApi) return MENSAGENS[e.codigo] ?? "Erro de leitura. Tente de novo.";
  return mensagemErro(e);
}
