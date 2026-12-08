import { ErroApi, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Punir: app_unico/secoes/punir (CONTRATO_PUNIR.md). SÓ LEITURA: o catálogo das opções e o rascunho (o que aconteceria).
// A ação real fica em acaoPunir.ts (/api/acao/*), que hoje responde 501.

export type Modalidade = { id: string; nome: string; explicacao: string; tipo: string };
export type Catalogo = {
  modalidades: Modalidade[]; niveis: { valor: string; rotulo: string }[]; nivel_ban: string; nivel_padrao: string;
  motivos: { valor: string; rotulo: string }[]; alertas: { chave: string; nome: string; assunto: string; texto: string }[];
  admin_id: string; max_contas: number;
  motivos_ban: { valor: string; rotulo: string }[]; motivo_ban_padrao: Record<string, string>;
};
export type Linha = { letra: string; papel: string; entrada: string; acao: string };
export type Rascunho = {
  caso: string; tipo: string; modalidade: string; contas: Linha[]; textos: Record<string, string>; avisos: string[];
};

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const lista = (v: unknown, campos: string[]) => Array.isArray(v) && v.every((x) => obj(x) && campos.every((c) => typeof x[c] === "string"));

export type PedidoEscrita =
  | { acao: "placar"; admin_id: string; smurfs: number }
  | { acao: "nuvem"; admin_id: string }
  | { acao: "planilha"; admin_id: string; planilha: string }
  | { acao: "emac"; marca: string; resposta: "sim" | "nao"; invisivel: boolean };
export type RascunhoEscrita = { caso: string; tipo: string; pedido: PedidoEscrita } & (
  | { acao: "placar"; foto: { atual: number; novo: number } }
  | { acao: "nuvem"; foto: { smurfs: number; principais: number } }
  | { acao: "planilha"; foto: { planilha: string; total: number; ja_enviado: number | null } }
  | { acao: "emac"; foto: { steam_a: string; steam_b: string; resposta: string; rotulo: string } });

const TIPO_DA_ESCRITA = { placar: "garga.placar", nuvem: "garga.placar", planilha: "garga.planilha", emac: "emac.marcar" } as const;

/** A foto tem de ser do que foi pedido: outro número, outra planilha ou outra resposta é erro. */
function fotoConfere(p: PedidoEscrita, f: Obj): boolean {
  if (p.acao === "placar") return Number.isInteger(f.atual) && f.novo === p.smurfs;
  if (p.acao === "nuvem") return Number.isInteger(f.smurfs) && Number.isInteger(f.principais);
  if (p.acao === "planilha") return f.planilha === p.planilha && Number.isInteger(f.total) && (f.ja_enviado === null || Number.isInteger(f.ja_enviado));
  return typeof f.steam_a === "string" && typeof f.steam_b === "string" && f.resposta === p.resposta && typeof f.rotulo === "string";
}

export function punir(cliente: ClienteApi) {
  return {
    /** Confere o pedido de uma escrita e devolve o que mudaria. Não grava (quem grava é o preparar + confirmar). */
    rascunhoEscrita: async (pedido: PedidoEscrita): Promise<RascunhoEscrita> => {
      const r = await cliente.ler<unknown>("/api/punir/rascunho_escrita", pedido);
      if (!obj(r) || typeof r.caso !== "string" || !/^c_[A-Za-z0-9_-]{16,64}$/.test(r.caso)
          || r.tipo !== TIPO_DA_ESCRITA[pedido.acao] || r.decisao !== "aplicar" || !obj(r.foto) || !fotoConfere(pedido, r.foto)) {
        throw new RespostaEstranha();
      }
      return { acao: pedido.acao, caso: r.caso, tipo: r.tipo, pedido, foto: r.foto } as unknown as RascunhoEscrita;
    },
    catalogo: async (): Promise<Catalogo> => {
      const r = await cliente.ler<unknown>("/api/punir/catalogo", {});
      if (!obj(r) || !lista(r.modalidades, ["id", "nome", "explicacao", "tipo"]) || !lista(r.niveis, ["valor", "rotulo"])
          || !lista(r.motivos, ["valor", "rotulo"]) || !lista(r.alertas, ["chave", "nome", "assunto", "texto"])
          || typeof r.nivel_ban !== "string" || typeof r.nivel_padrao !== "string" || typeof r.admin_id !== "string"
          || typeof r.max_contas !== "number") throw new RespostaEstranha();
      // sem a lista (app mais antigo) fica vazia e nenhuma tela deixa pedir ban; lista ou padrão estranhos são erro
      const bans = r.motivos_ban ?? [], padrao = r.motivo_ban_padrao ?? {};
      if (!lista(bans, ["valor", "rotulo"]) || !obj(padrao)
          || !Object.values(padrao).every((v) => (bans as { valor: string }[]).some((m) => m.valor === v))) throw new RespostaEstranha();
      return { ...r, motivos_ban: bans, motivo_ban_padrao: padrao } as unknown as Catalogo;
    },
    /** Valida e devolve o que aconteceria. A modalidade da resposta pode ser "sem punir" quando o par pede só observação. */
    rascunho: async (corpo: Obj): Promise<Rascunho> => {
      const r = await cliente.ler<unknown>("/api/punir/rascunho", corpo);
      const pediu = corpo.modalidade as string;
      if (!obj(r) || typeof r.caso !== "string" || !/^c_[A-Za-z0-9_-]{16,64}$/.test(r.caso)
          || !(r.modalidade === pediu || (corpo.so_observacao === true && r.modalidade === "smurf_sem_punicao"))
          || r.decisao !== "aplicar" || !lista(r.contas, ["letra", "papel", "entrada", "acao"]) || !(r.contas as Linha[]).length
          || !Array.isArray(r.letras) || r.letras.join() !== (r.contas as Linha[]).map((c) => c.letra).join()
          || !obj(r.textos) || !Object.values(r.textos).every((t) => typeof t === "string")
          || !Array.isArray(r.avisos) || !r.avisos.every((a) => typeof a === "string")
          // o motivo do banimento volta igual ao que foi pedido
          || (r.textos as Obj).motivo_ban !== corpo.motivo_ban) throw new RespostaEstranha();
      return r as unknown as Rascunho;
    },
  };
}

const MENSAGENS: Record<string, string> = {
  admin_invalido: "Confira o seu ID de admin (só números).",
  conta_invalida: "Alguma conta não foi reconhecida: use o ID da GC, o Steam64 ou o link do perfil.",
  conta_repetida: "Há uma conta repetida.",
  contas_vazias: "Preencha pelo menos uma conta.",
  contas_demais: "Há contas demais para um pedido só.",
  principal_vazia: "Preencha a conta principal.",
  principal_invalida: "A conta principal não foi reconhecida.",
  smurf_vazia: "Preencha pelo menos uma smurf.",
  smurf_invalida: "Escolha as contas smurf.",
  principal_e_smurf: "A mesma conta não pode ser a principal e smurf.",
  conta_atual_invalida: "Confira a conta punida hoje.",
  conta_nova_vazia: "Preencha a outra conta (a que será banida).",
  nivel_invalido: "Escolha o nível da punição.",
  motivo_invalido: "Escolha o motivo.",
  descricao_vazia: "Escreva o que o jogador disse ou fez.",
  prova_vazia: "Cole o link da prova.",
  toxicidade_so_id_gc: "Na toxicidade use o ID ou link da GC, não o da Steam.",
  ban_um_reportante: "No ban de toxicidade vai um denunciante só, pelo ID da GC.",
  ban_sem_partida: "No ban de toxicidade a partida é obrigatória.",
  ban_prova_link: "No ban de toxicidade a prova é o link (https://) do que o jogador falou.",
  reportante_invalido: "Preencha quem denunciou (ID ou link).",
  partida_invalida: "A partida precisa ter o número.",
  jogadores_invalidos: "Confira os jogadores e a punição de cada um.",
  alerta_invalido: "Escolha o tipo de alerta.",
  mensagem_incompleta: "Para editar a mensagem, preencha o assunto e o texto.",
  campo_invalido: "Algum campo passou do tamanho permitido.",
  campos_invalidos: "O pedido foi recusado.",
  par_mudou: "O par aberto no app mudou. Abra o par de novo antes de punir.",
  leitura_em_andamento: "Espere a leitura das contas terminar.",
  leitura_velha: "A leitura das contas está velha: releia o par antes de punir.",
  conta_nao_lida: "Uma das contas não foi lida no EMAC: releia o par.",
  admin_nao_lido: "Não li o Admin GC de uma smurf, então não sei se ela já está banida: releia o par.",
  smurf_ja_banida: "Uma das smurfs já está banida.",
  modalidade_nao_confere: "A opção escolhida não bate com o que o par permite.",
  pedido_invalido: "O pedido foi recusado.",
  acao_invalida: "O pedido foi recusado.",
  numero_invalido: "Use um número de 0 a 100000.",
  planilha_invalida: "Escolha uma planilha da lista.",
  resposta_invalida: "O pedido foi recusado.",
  nada_para_enviar: "Não há nada para enviar hoje.",
  sem_par_do_emac: "Só dá para marcar um par da busca em Pares do EMAC.",
  par_ja_decidido: "Este par já foi decidido.",
  nao_consegui_ler: "Não consegui ler os dados deste PC.",
  placar_corrigido: "O número de hoje foi corrigido à mão: a nuvem não é consultada.",
  mesma_steam: "Duas contas do pedido têm a mesma Steam. Pare e confira no site.",
  motivo_ban_obrigatorio: "Escolha o motivo do banimento.",
  motivo_ban_invalido: "O motivo do banimento não é aceito. Leia as opções de novo.",
  motivo_ban_sem_ban: "Não há ban neste pedido: o motivo do banimento foi recusado.",
};

export function mensagemPunir(e: unknown): string {
  if (e instanceof ErroApi) return MENSAGENS[e.codigo] ?? "Não consegui montar o pedido.";
  return mensagemErro(e);
}
