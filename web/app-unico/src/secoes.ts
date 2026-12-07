import {
  ArrowLeftRight, CalendarDays, Clapperboard, ClipboardList, Flag, Gamepad2, Gavel, History, House, Mail, MessageSquare, Mic,
  ScanSearch, Settings, TriangleAlert, User, UserSearch, UserX, Users, type LucideIcon,
} from "lucide-react";

// Menu do app único, na ordem do USO (PLANO_TELAS.md, 29/11/2026): o app abre no ToxiCleaner. Cada subseção diz o que vai ali.
// Nada aqui é dado de jogador: só nomes de telas (o Ctrl+K busca só nisto).
export type Subsecao = {
  id: string;
  titulo: string;
  resumo: string;
  apelidos?: string[];          // nomes antigos, para o Ctrl+K achar ("Caso aberto" -> Revisão manual)
  abas?: { id: string; titulo: string; apelidos?: string[] }[];   // telas dentro da tela: "#/secao/sub/aba"
  grupo?: string;               // sai da seção na tela e no menu (o endereço não muda): ex. "Ferramentas"
};

export type Secao = {
  id: string;
  titulo: string;
  icone: LucideIcon;
  resumo: string;
  destaque?: boolean;           // as telas dela aparecem direto no menu
  discreto?: boolean;           // grupo de menor uso, apagado no menu
  rodape?: boolean;             // fica no pé do menu
  subs: Subsecao[];
};

export const SECOES: Secao[] = [
  {
    id: "inicio", titulo: "Início", icone: House,
    resumo: "O painel do dia, só em contagens: nunca nick ou ID.",
    subs: [
      { id: "painel", titulo: "Hoje", apelidos: ["Início", "Avisos", "Painel do dia"],
        resumo: "Reports em revisão, pares de smurf e ações incertas, em números." },
    ],
  },
  {
    id: "toxi", titulo: "ToxiCleaner", icone: Flag, destaque: true,
    resumo: "O trabalho do dia: limpar a toxicidade, a devolução de RP e o seu histórico.",
    subs: [
      { id: "toxicidade", titulo: "Limpar Toxi", apelidos: ["Toxicidade do dia", "Triagem", "Análise", "Reports", "Limpeza", "Limpar reports"],
        resumo: "Toxicidade do dia: os reports do dia com análise, antecedentes e nick, como o Limpar Toxi de hoje." },
      { id: "rp", titulo: "Devolver RP", apelidos: ["RP"],
        resumo: "Devolver ou retirar RP, por partida ou por jogador.",
        abas: [
          { id: "partida", titulo: "Por partida", apelidos: ["RP partida", "Devolver RP por partida"] },
          { id: "jogador", titulo: "Por jogador", apelidos: ["RP jogador", "Devolver RP por jogador"] },
        ] },
      { id: "historico", titulo: "Meu histórico", apelidos: ["Histórico"],
        resumo: "O seu trabalho, o da equipe, o placar e as limpezas por dia.",
        abas: [
          { id: "meu", titulo: "Meu trabalho", apelidos: ["Reports GC", "Estatísticas"] },
          { id: "equipe", titulo: "Equipe" },
          { id: "garga", titulo: "Punições do Garga", apelidos: ["Histórico do Garga"] },
          { id: "placar", titulo: "Placar" },
          { id: "limpezas", titulo: "Limpezas por dia", apelidos: ["Histórico GC"] },
        ] },
    ],
  },
  {
    id: "smurf", titulo: "Smurf", icone: UserSearch,
    resumo: "A comparação de contas (conta, jogo e voz), a varredura e os pares do EMAC.",
    subs: [
      { id: "pares", titulo: "Pares do EMAC", apelidos: ["Painel de Smurf", "Suspeitos"],
        resumo: "Os pares de voz do EMAC por intervalo, com vistos, pré-leitura e o cartão do mouse." },
      { id: "comparar", titulo: "Comparar contas", apelidos: ["Comparar vozes", "Jogam juntos", "Caso de smurf", "Ficha", "Sinais"],
        resumo: "De 2 a 6 contas com o cruzamento de partidas e as vozes, pelas letras da ficha." },
      { id: "vozes", titulo: "Vozes do Smurf", apelidos: ["Smurf de voz", "Comparação de voz"],
        resumo: "Compare as vozes de 2 a 4 jogadores." },
      { id: "scanner", titulo: "Scanner", apelidos: ["OSINT", "Hardware", "Ferramentas"],
        resumo: "Varredura OSINT e de hardware." },
    ],
  },
  {
    id: "punir", titulo: "Punir", icone: Gavel,
    resumo: "A punição por modalidade, a fila de casos e as ações incertas.",
    subs: [
      { id: "aplicar", titulo: "Punição", apelidos: ["Aplicar punições", "Enforcement", "Banimento", "Cartão", "Compartilhamento", "Toxicidade", "Alerta", "Garga"],
        resumo: "Smurf, compartilhamento, toxicidade e alerta, como no Garga.",
        abas: [
          { id: "smurf", titulo: "Smurf" }, { id: "compartilhamento", titulo: "Compartilhamento" },
          { id: "toxicidade", titulo: "Toxicidade" }, { id: "alerta", titulo: "Alerta" },
        ] },
      { id: "fila", titulo: "Fila", apelidos: ["Revisão manual", "Caso aberto", "Veredito", "Decidir"],
        resumo: "A fila de toxicidade e de smurf, sempre em dois passos: resumo e confirmar." },
      { id: "incertas", titulo: "Ações incertas", apelidos: ["Pendências", "Resultado incerto"],
        resumo: "Ações cujo resultado não foi confirmado e esperam o staff." },
      { id: "registros", titulo: "Registros", apelidos: ["Placar do dia", "Nuvem", "Links punidos"],
        resumo: "O placar do dia, a sessão e os links do Garga." },
    ],
  },
  {
    id: "config", titulo: "Configurações", icone: Settings, rodape: true,
    resumo: "Uma página para tudo o que hoje fica espalhado em três telas.",
    subs: [
      { id: "toxi", titulo: "ToxiCleaner", apelidos: ["Limite de pontos", "Limite por jogador"],
        resumo: "O limite de pontos por jogador do Devolver RP." },
      { id: "garga", titulo: "Garga", apelidos: ["Log das punições", "Logs", "Modo fantasma", "Equipe", "Cofre", "Código da equipe"],
        resumo: "O log das punições e as preferências do Garga." },
    ],
  },
  {
    id: "replay", titulo: "Replay GC", icone: Clapperboard, discreto: true,
    resumo: "A semana do Metabase/Redash, a partida (replay 2D, voz, chat, log e provas) e as ferramentas do Replay.",
    subs: [
      { id: "semana", titulo: "Semana", apelidos: ["Reports da semana", "Reports", "Extrair", "Planilha"],
        resumo: "Extrair, Extrair o resto, preparar, gravar na planilha e Ver resumo." },
      { id: "chat", grupo: "Ferramentas", titulo: "Chat", apelidos: ["Chat da partida", "Log", "Alertas"],
        resumo: "O chat e o log de uma partida, com a prova das mensagens." },
      { id: "voz", grupo: "Ferramentas", titulo: "Voz", apelidos: ["Falas", "Transcrever", "Áudio", "Demo"],
        resumo: "A voz de uma partida, de um áudio ou de uma demo do PC." },
      { id: "partida", grupo: "Ferramentas", titulo: "Partida",
        apelidos: ["Partidas", "Replay GC", "Replay", "Mapa 2D", "Provas", "Prova pronta"],
        resumo: "Abra a partida e escolha a aba: replay 2D, voz, chat, log, alertas ou provas." },
      { id: "demos", titulo: "Demos da semana", apelidos: ["Limpar demos", "Ferramentas do Replay"],
        resumo: "As demos baixadas na semana, com a confirmação de hoje antes de apagar." },
      { id: "arquivos", titulo: "Arquivos antigos", apelidos: ["Limpar arquivos antigos", "Limpeza", "Ferramentas do Replay"],
        resumo: "O que passou do prazo de guarda. Só apaga o que você confirmar." },
      { id: "diagnostico", titulo: "Diagnóstico de voz", apelidos: ["Ferramentas do Replay"],
        resumo: "Por que a voz de um jogador não sai ou não é transcrita." },
      { id: "historico", titulo: "Histórico do Replay", apelidos: ["Quadro do time", "Vereditos"],
        resumo: "O quadro do time do Replay: quem extraiu, gerou e analisou, e as decisões de cada semana." },
    ],
  },
];

export const SECAO_INICIAL = "toxi";

// O menu lateral, igual ao do ToxiBot antigo (app/shell.py): lista plana, com cabeçalhos pequenos em caixa alta; sem abrir
// nem fechar. Cada item abre uma tela e fica marcado também nas telas irmãs dela (`ativo`: "secao/sub", ou só "secao").
// O resto das telas (Comparar contas, Vozes do Smurf, Fila, Arquivos...) abre pelas abas da página e pelo Ctrl+K.
export type ItemMenu =
  | { tipo: "item"; titulo: string; icone: LucideIcon; secao: string; sub?: string; aba?: string; ativo: string[] }
  | { tipo: "grupo"; titulo: string }
  | { tipo: "espaco" };

export const MENU: ItemMenu[] = [
  { tipo: "item", titulo: "Início", icone: House, secao: "inicio", sub: "painel", ativo: ["inicio"] },
  { tipo: "grupo", titulo: "ToxiCleaner" },
  { tipo: "item", titulo: "Limpar Toxi", icone: Flag, secao: "toxi", sub: "toxicidade", ativo: ["toxi/toxicidade"] },
  { tipo: "item", titulo: "Devolver RP", icone: ArrowLeftRight, secao: "toxi", sub: "rp", ativo: ["toxi/rp"] },
  { tipo: "item", titulo: "Por partida", icone: Gamepad2, secao: "toxi", sub: "rp", aba: "partida", ativo: [] },
  { tipo: "item", titulo: "Por jogador", icone: User, secao: "toxi", sub: "rp", aba: "jogador", ativo: [] },
  { tipo: "grupo", titulo: "Garga" },
  { tipo: "item", titulo: "Scanner", icone: ScanSearch, secao: "smurf", sub: "scanner", ativo: ["smurf/scanner"] },
  { tipo: "item", titulo: "Punição", icone: Gavel, secao: "punir", sub: "aplicar", ativo: ["punir/aplicar", "punir/fila", "punir/incertas"] },
  { tipo: "item", titulo: "Smurf", icone: UserX, secao: "punir", sub: "aplicar", aba: "smurf", ativo: [] },
  { tipo: "item", titulo: "Compartilhamento", icone: Users, secao: "punir", sub: "aplicar", aba: "compartilhamento", ativo: [] },
  { tipo: "item", titulo: "Toxicidade", icone: TriangleAlert, secao: "punir", sub: "aplicar", aba: "toxicidade", ativo: [] },
  { tipo: "item", titulo: "Alerta", icone: Mail, secao: "punir", sub: "aplicar", aba: "alerta", ativo: [] },
  { tipo: "item", titulo: "Registros", icone: ClipboardList, secao: "punir", sub: "registros", ativo: ["punir/registros"] },
  { tipo: "item", titulo: "Painel de Smurf", icone: UserSearch, secao: "smurf", sub: "pares", ativo: ["smurf/pares", "smurf/comparar", "smurf/vozes"] },
  { tipo: "item", titulo: "Histórico", icone: History, secao: "toxi", sub: "historico", ativo: ["toxi/historico", "replay/historico"] },
  { tipo: "grupo", titulo: "Replay GC" },
  { tipo: "item", titulo: "Reports por semana", icone: CalendarDays, secao: "replay", sub: "semana",
    ativo: ["replay/semana", "replay/demos", "replay/arquivos", "replay/diagnostico"] },
  { tipo: "grupo", titulo: "Ferramentas" },
  { tipo: "item", titulo: "Chat", icone: MessageSquare, secao: "replay", sub: "chat", ativo: ["replay/chat"] },
  { tipo: "item", titulo: "Voz", icone: Mic, secao: "replay", sub: "voz", ativo: ["replay/voz"] },
  { tipo: "item", titulo: "Partida", icone: Clapperboard, secao: "replay", sub: "partida", ativo: ["replay/partida"] },
  { tipo: "espaco" },
  { tipo: "item", titulo: "Configurações", icone: Settings, secao: "config", ativo: ["config"] },
];

/** O item marcado na rota atual: o filho da aba aberta (Por jogador, Alerta...) ou o item que reconhece a tela. */
export function itemAtual(secao: string, sub: string, aba?: string): ItemMenu | undefined {
  const filho = aba ? MENU.find((m) => m.tipo === "item" && m.aba === aba && m.secao === secao && m.sub === sub) : undefined;
  return filho ?? MENU.find((m) => m.tipo === "item" && m.ativo.some((a) => (a.includes("/") ? a === `${secao}/${sub}` : a === secao)));
}

// Endereços dos menus anteriores -> onde a tela está agora. Tela que mudar de lugar entra aqui.
export const ROTAS_ANTIGAS: Record<string, string> = {
  "config/fantasma": "config/garga", "config/equipe": "config/garga", "config/nome": "replay/semana",
  "reports": "toxi", "reports/toxicidade": "toxi/toxicidade", "reports/semana": "replay/semana", "reports/caso": "punir/fila",
  "partida": "replay/partida", "partida/replay": "replay/partida",
  "punir/rp": "toxi/rp",
  "toxi/revisao": "punir/fila", "toxi/limpeza": "toxi/toxicidade", "smurf/caso": "smurf/comparar",
  "historico": "toxi/historico", "historico/meu": "toxi/historico/meu", "historico/equipe": "toxi/historico/equipe",
  "historico/placar": "toxi/historico/placar", "historico/limpezas": "toxi/historico/limpezas",
  "historico/replay": "replay/historico",
  "ferramentas": "smurf/scanner", "ferramentas/scanner": "smurf/scanner", "ferramentas/arquivos": "replay/arquivos",
  "ferramentas/demos": "replay/demos", "ferramentas/diagnostico": "replay/diagnostico",
};

export function acharSecao(id: string): Secao {
  return SECOES.find((s) => s.id === id) ?? SECOES.find((s) => s.id === SECAO_INICIAL)!;
}

export function acharSub(secao: Secao, id: string | undefined): Subsecao {
  return secao.subs.find((s) => s.id === id) ?? secao.subs[0];
}
