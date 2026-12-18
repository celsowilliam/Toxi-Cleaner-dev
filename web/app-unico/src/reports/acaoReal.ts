import { AcaoIndisponivel, ErroApi, SemSessao, type ClienteApi } from "../api";
import { RespostaEstranha } from "./dados";
import type { Caso } from "./casoAberto";

// Ação real de toxi.punir em dois passos (app_unico/CONTRATO_8C.md). 501 = indisponível neste PC.
// O corpo leva o id opaco do caso e letras; a resposta é conferida por inteiro; e, na dúvida sobre ter gravado, a tela
// trava o caso e manda conferir no site (nunca repete sozinha).

export const CONFIRMACAO = "Entendo que não pode ser desfeita";
export const LIMITE_DADO = 2000;

export const PUNICOES: readonly (readonly [string, string])[] = [
  ["alerta", "Alerta"], ["1", "C1"], ["2", "C2"], ["3", "C3"], ["4", "C4"], ["5", "C5"], ["ban", "Ban"],
];
export const RESULTADOS: readonly (readonly [string, string])[] = [["invalido", "Inválido"], ["insuficiente", "Insuficiente"]];

// ids do site: modulos/garga/core.MOTIVOS_PUNICAO. Mudou lá, muda aqui.
export const MOTIVOS: readonly (readonly [string, string])[] = [
  ["2", "Discurso de ódio"], ["3", "Conduta de má fé"], ["4", "Antijogo"], ["5", "Mau uso do chat"],
  ["7", "Apelido inapropriado"], ["8", "Texto ou imagens ofensivas no perfil Gamers Club"], ["9", "Ofensa suporte"],
  ["10", "Entrar em contato com a administração"], ["11", "Mau uso do chat site (lobby/vetos)"],
  ["12", "Mau uso do chat (4fun)"], ["22", "Antijogo(4fun)"], ["23", "Mau uso do chat (voice)"], ["24", "Tag Ofensiva"],
  ["25", "Mau uso de chat (campeonato)"], ["26", "Permaneceu como espectador sendo coach"], ["27", "Avatar Inapropriado"],
  ["28", "Antijogo + Mau uso de chat"], ["29", "Compartilhamento de conta"], ["30", "Denúncia falsa"],
  ["32", "Uso de contas secundárias (smurf)"],
];
// chaves de modulos/garga/alertas.ALERTAS. Vazio = o padrão do motivo.
export const ALERTAS: readonly (readonly [string, string])[] = [
  ["denuncia_ok", "Denúncia bem-sucedida"], ["denuncia_ok_smurfs", "Denúncia bem-sucedida (smurfs)"], ["padrao", "Alerta padrão"],
  ["toxicidade_reportante", "Toxicidade por parte do reportante"], ["toxicidade_antijogo", "Toxicidade por antijogo"],
  ["falta_comunicacao", "Falta de comunicação"], ["votekick", "Votekick indevido"], ["complete_votekick", "Complete após votekick"],
  ["fuga_round_faca", "Fuga do combate no round faca"], ["avatar_nick", "Avatar/nick inapropriado"],
  ["denuncia_falsa", "Denúncia falsa"], ["canais_atendimento", "Uso indevido dos canais de atendimento"],
  ["chat_partida", "Uso indevido do chat da partida"],
];

export type Dados = {
  motivo_id: string; prova: string; descricao: string; staff: string; alerta: string; avisar_denunciante: "" | "sim";
  motivo_ban: string;          // só com ban na decisão; sem ban vai "" (a chave vai sempre)
  por_letra?: string;          // só no "Responder": motivo, prova, descrição e alerta de cada jogador (JSON)
};
export type Corpo = { tipo: "toxi.punir"; caso: string; decisao: string | Record<string, string>; letras: string[]; dados: Dados };
export type Conta = { id: string; nick: string };
export type Linha = { letra: string; salvo: Conta; pagina: Conta; bate: boolean };
export type Resumo = { numero: string; numero_na_pagina: string; letras: Linha[]; dados: Dados };
export type Preparado = { corpo: Corpo; resumo: Resumo; token: string | null; recente?: string };   // token null = bloqueado

/** O que ainda falta para preparar, na ordem da tela. Lista vazia = dá para preparar. */
export function faltaPreparar(caso: Caso, resultado: string, porLetra: Record<string, string>, dados: Dados): string[] {
  const falta: string[] = [];
  if (!resultado) {
    const valores = caso.letras.map((l) => porLetra[l]).filter(Boolean);
    if (!valores.length) falta.push("a ação de pelo menos um jogador");
    if (valores.some((v) => v !== "ban") && !dados.motivo_id) falta.push("o motivo");
    if (valores.includes("ban") && !dados.motivo_ban) falta.push("o motivo do banimento");
    const links = dados.prova.trim().split(/\s+/);
    if (!dados.prova.trim()) falta.push("a prova (link)");
    else if (!links.every((u) => /^https?:\/\/\S+$/.test(u))) falta.push("a prova só com links http:// ou https://");
  }
  if (!dados.staff.trim()) falta.push("o staff");
  return falta;
}

/** O formulário vira o corpo do pedido; null enquanto falta algo obrigatório. `resultado` vazio = punir por letra. */
export function montarCorpo(caso: Caso, resultado: string, porLetra: Record<string, string>, dados: Dados): Corpo | null {
  if (faltaPreparar(caso, resultado, porLetra, dados).length) return null;
  const base = { tipo: "toxi.punir" as const, caso: caso.caso };
  if (resultado) {
    return { ...base, decisao: resultado, letras: [...caso.letras], dados: { ...dados, alerta: "", avisar_denunciante: "", motivo_ban: "" } };
  }
  const letras = caso.letras.filter((l) => porLetra[l]);
  const valores = letras.map((l) => porLetra[l]);
  return {
    ...base, decisao: Object.fromEntries(letras.map((l) => [l, porLetra[l]])), letras,
    dados: { ...dados, alerta: valores.includes("alerta") ? dados.alerta : "", motivo_ban: valores.includes("ban") ? dados.motivo_ban : "" },
  };
}

type Obj = Record<string, unknown>;
function exato(v: unknown, chaves: string[]): v is Obj {
  if (v === null || typeof v !== "object" || Array.isArray(v)) return false;
  const k = Object.keys(v);
  return k.length === chaves.length && chaves.every((c) => k.includes(c));
}
const conta = (v: unknown): v is Conta => exato(v, ["id", "nick"])
  && typeof v.id === "string" && /^\d{0,12}$/.test(v.id) && typeof v.nick === "string" && v.nick.length <= 200;
// parecido com o casefold do servidor; na dúvida, recusa
const nick = (n: string) => n.trim().split(/\s+/).join(" ").toUpperCase().toLowerCase();

/** A letra extra do resumo: a conta do denunciante, só quando o aviso foi pedido (CONTRATO_8C.md). */
export const DENUNCIANTE = "R";

function resumoValido(r: unknown, caso: Caso, corpo: Corpo): r is Resumo {
  if (!exato(r, ["numero", "numero_na_pagina", "letras", "dados"])) return false;
  const d = r.dados;
  const chaves = Object.keys(corpo.dados) as (keyof Dados)[];
  const letras = corpo.dados.avisar_denunciante === "sim" ? [...corpo.letras, DENUNCIANTE] : corpo.letras;
  return r.numero === caso.numero
    && typeof r.numero_na_pagina === "string" && /^\d{0,12}$/.test(r.numero_na_pagina)
    && exato(d, chaves) && chaves.every((c) => d[c] === corpo.dados[c])
    && Array.isArray(r.letras) && r.letras.length === letras.length
    && r.letras.every((l, n) => exato(l, ["letra", "salvo", "pagina", "bate"]) && l.letra === letras[n]
      && conta(l.salvo) && conta(l.pagina) && typeof l.bate === "boolean");
}

/** Linha que confere de verdade: o servidor diz que bate E os dois lados mostram o mesmo ID e o mesmo nick. */
/** Na letra R (denunciante) só o ID vale: o report salvo não guarda o nick dele. */
export const confere = (l: Linha) => l.bate && l.salvo.id !== "" && l.salvo.id === l.pagina.id
  && (l.letra === DENUNCIANTE || nick(l.salvo.nick) === nick(l.pagina.nick));

export async function preparar(cliente: ClienteApi, caso: Caso, corpo: Corpo): Promise<Preparado> {
  const r = await cliente.ler<unknown>("/api/acao/preparar", corpo);
  if (exato(r, ["bloqueado", "resumo"]) && r.bloqueado === true && resumoValido(r.resumo, caso, corpo)) {
    const x = r.resumo;
    // bloqueio sem nenhuma diferença para mostrar é resposta estranha
    if (x.numero_na_pagina !== x.numero || !x.letras.every((l) => l.bate)) return { corpo, resumo: x, token: null };
  }
  const { recente, ...x } = (r && typeof r === "object" ? r : {}) as Record<string, unknown>;   // aviso opcional: nunca bloqueia
  if (exato(x, ["token", "expira_em", "resumo"]) && typeof x.token === "string" && x.token
      && typeof x.expira_em === "number" && resumoValido(x.resumo, caso, corpo)
      && x.resumo.numero_na_pagina === x.resumo.numero && x.resumo.letras.every(confere)) {
    return { corpo, resumo: x.resumo, token: x.token, ...(typeof recente === "string" ? { recente } : {}) };
  }
  throw new RespostaEstranha();
}

/** `trava`: o caso não pode ser oferecido de novo nesta tela. */
export type Desfecho = { texto: string; erro: boolean; trava: boolean; desligada?: boolean };

export const DESLIGADA = "Esta ação está indisponível neste PC: nada foi feito.";
export const INCERTO = "Resultado incerto: confira no site, não repita.";

// códigos em que o servidor garante que nada foi gravado
const NADA_FEITO: Record<string, string> = {
  campos_invalidos: "O pedido foi recusado.",
  caso_invalido: "O pedido foi recusado: caso inválido. Use Atualizar.",
  letras_invalidas: "O pedido foi recusado: letras inválidas.",
  letra_invalida: "Este caso não tem uma das letras. Use Atualizar.",
  decisao_invalida: "O pedido foi recusado: decisão inválida.",
  dados_invalidos: "O pedido foi recusado: confira os campos.",
  texto_longo_demais: "Um texto passou de 2000 caracteres (prova ou descrição). Encurte e tente de novo.",
  motivo_invalido: "O pedido foi recusado: escolha de novo o motivo de cada jogador.",
  alerta_invalido: "O pedido foi recusado: escolha de novo o tipo de alerta.",
  prova_invalida: "Uma prova não é link. Use só endereços que começam com http:// ou https://.",
  confirmacao_ausente: "O pedido foi recusado: faltou a confirmação.",
  pedido_vencido: "O pedido venceu. Prepare de novo.",
  nao_autenticado: "O pedido venceu ou a sessão terminou. Prepare de novo.",
  pedido_diferente: "O pedido mudou. Prepare de novo.",
  token_ja_usado: "Este pedido já foi usado. Confira no site antes de preparar de novo.",
  escopo_invalido: "O pedido foi recusado.",
  caso_nao_encontrado: "O caso saiu da revisão. Use Atualizar.",
  caso_nao_consegui_ler: "Não consegui ler os jogadores deste caso.",
  aguarde_15s: "Outra ação acabou de ser aceita. Aguarde 15 segundos e prepare de novo.",
  outra_acao_em_andamento: "Há outra ação em andamento. Aguarde e prepare de novo.",
  conta_ja_punida_neste_report: "Uma das contas já foi punida neste report. Não repita.",
  ficha_velha: "A leitura do site ficou velha. Prepare de novo e confira.",
  ficha_mudou: "O site ou a ficha mudou. Prepare de novo e confira.",
  alvo_nao_conferido: "A página não bate com o alvo. Confira no site.",
  nada_aplicado: "Nada foi gravado. Pode preparar de novo.",
  sem_ficha: "Ficha incompleta: não há ação para este caso.",
  sem_report: "Ficha sem número de report: não há ação para este caso.",
  conta_sem_identificador: "Jogador sem identificador: não há ação para este caso.",
  jogador_sem_id: "Jogador sem identificador: não há ação para este caso.",
  jogador_repetido: "Jogador repetido na ficha: não há ação para este caso.",
  leitura_indisponivel: "Não consegui ler a página (navegador, login ou perfil em uso). Tente mais tarde.",
  registro_indisponivel: "Não consegui ler o registro de ações. Tente mais tarde.",
  denunciante_sem_punicao: "Inválido e Insuficiente não avisam o denunciante. Desmarque o aviso.",
  denunciante_reportado: "O denunciante também é um dos reportados. Desmarque o aviso e confira o report.",
  denunciante_ja_avisado: "O denunciante já foi avisado neste report. Desmarque o aviso.",
  // toxi.resultado (B4)
  staff_vazio: "Escreva o staff.",
  report_resolvido: "Este report já está resolvido no site. Nada a gravar.",
  report_em_duvida: "Não deu para ter certeza de que o report está pendente. Confira no site.",
  report_nao_confere: "A página aberta é de outro report. Confira no site.",
  resultado_recusado: "O Resultado foi recusado.",
  motivo_ban_obrigatorio: "Escolha o motivo do banimento.",
  motivo_ban_invalido: "O motivo do banimento não é aceito. Prepare de novo.",
  motivo_ban_sem_ban: "Não há ban na decisão: o motivo do banimento foi recusado.",
  // garga.punir e smurf.punir (F5)
  rascunho_vencido: "O pedido venceu. Clique em \"Aplicar punição\" de novo.",
  tipo_diferente: "O pedido foi recusado.",
  smurf_ja_banida: "Uma das smurfs já está banida.",
  conta_nao_lida: "Não consegui ler uma das contas no site.",
  admin_nao_lido: "Não li o Admin GC de uma conta.",
  conta_repetida: "Há uma conta repetida.",
  mesma_steam: "Duas contas do pedido têm a mesma Steam. Pare e confira no site.",
};

/** Erro do passo 1: nada é gravado ao preparar. */
export function erroAoPreparar(e: unknown, extras: Record<string, string> = {}): Desfecho {
  const d = (texto: string): Desfecho => ({ texto, erro: true, trava: false });
  if (e instanceof AcaoIndisponivel) return { ...d(DESLIGADA), desligada: true };
  if (e instanceof SemSessao) return d("A sessão terminou. Feche e abra o app de novo.");
  if (e instanceof RespostaEstranha) return d("Erro de leitura: a resposta não é a que a tela pediu. Nada a confirmar.");
  if (e instanceof ErroApi) return d(extras[e.codigo] ?? NADA_FEITO[e.codigo] ?? "Não consegui preparar. Nada a confirmar.");
  return d("Não consegui falar com o app. Nada a confirmar.");
}

/** Passo 2, uma vez só. Nunca levanta: o que não é certeza de "nada foi feito" vira incerto. */
/** `extras`: recusas próprias daquela ação, dadas antes de qualquer gravação (depois dela o app responde 502). */
export async function confirmar(cliente: ClienteApi, p: { corpo: object; token: string },
                                extras: Record<string, string> = {}): Promise<Desfecho> {
  const nada = { ...NADA_FEITO, ...extras };
  const incerto: Desfecho = { texto: INCERTO, erro: true, trava: true };
  try {
    const r = await cliente.agir<unknown>("/api/acao/confirmar", { ...p.corpo, confirmacao: CONFIRMACAO }, p.token);
    if (exato(r, ["executada", "estado"]) && r.executada === true && r.estado === "feito") {
      return { texto: "Ação gravada.", erro: false, trava: true };
    }
    if (exato(r, ["executada", "estado", "hora"]) && r.executada === false && typeof r.hora === "string" && /^\d{2}:\d{2}$/.test(r.hora)) {
      if (r.estado === "feito") return { texto: `Nada foi feito agora: já estava gravada desde ${r.hora}. Não repita.`, erro: true, trava: true };
      if (r.estado === "incerto" || r.estado === "em_andamento") return incerto;
    }
    return incerto;
  } catch (e) {
    if (e instanceof AcaoIndisponivel) return { texto: DESLIGADA, erro: true, trava: false, desligada: true };
    // 500, 502 e qualquer código desconhecido: incerto
    if (e instanceof ErroApi && (e.status < 500 || e.status === 503)
        && Object.prototype.hasOwnProperty.call(nada, e.codigo)) {
      return { texto: nada[e.codigo], erro: true, trava: false };
    }
    return incerto;
  }
}
