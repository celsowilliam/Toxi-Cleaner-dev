import {
  Archive, ArrowLeftRight, AudioLines, CalendarDays, Clapperboard, Film, Flag, Gamepad2, Gavel, History, House, Mail,
  MessageSquare, Mic, ScanSearch, Settings, TriangleAlert, User, UserSearch, UserX, Users, type LucideIcon,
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
      { id: "toxicidade", titulo: "Limpar Toxi", apelidos: ["Toxicidade do dia", "Triagem", "Análise", "Reports", "Limpeza", "Limpar reports", "Ações incertas", "Pendências"],
        resumo: "Toxicidade do dia: os reports do dia com análise, antecedentes e nick, como o Limpar Toxi de hoje." },
      { id: "rp", titulo: "Devolver RP", apelidos: ["RP"],
        resumo: "Devolver ou retirar RP, por partida ou por jogador.",
        abas: [
          { id: "partida", titulo: "Por partida", apelidos: ["RP partida", "Devolver RP por partida"] },
          { id: "jogador", titulo: "Por jogador", apelidos: ["RP jogador", "Devolver RP por jogador"] },
        ] },
      { id: "historico", titulo: "Histórico", apelidos: ["Meu histórico", "Registros"],
        resumo: "Os registros de toxicidade e smurf, o seu trabalho, o placar e as limpezas.",
        abas: [
          { id: "registros", titulo: "Registros", apelidos: ["Punições do Garga", "Histórico do Garga", "Registros da equipe"] },
          { id: "meu", titulo: "Meu trabalho", apelidos: ["Reports GC", "Estatísticas"] },
          { id: "placar", titulo: "Placar" },
          { id: "limpezas", titulo: "Limpezas por dia", apelidos: ["Histórico GC"] },
          { id: "dia", titulo: "Hoje no Garga", apelidos: ["Placar do dia", "Nuvem", "Links punidos"] },
        ] },
    ],
  },
  {
    id: "smurf", titulo: "Smurf", icone: UserSearch,
    resumo: "A comparação de contas (conta, jogo e voz), a varredura e os pares do EMAC.",
    subs: [
      { id: "pares", titulo: "Pares do EMAC", apelidos: ["Painel de Smurf", "Suspeitos"],
        resumo: "Os pares de voz do EMAC por intervalo, com vistos, pré-leitura e o cartão do mouse." },
      { id: "comparar", titulo: "Comparar contas", apelidos: ["Scanner", "OSINT", "Hardware", "Ferramentas", "Comparar vozes", "Jogam juntos", "Caso de smurf", "Ficha", "Sinais"],
        resumo: "De 1 a 6 contas: fichas, o que bate (Windows, hardware, PC, voz), par a par e punição." },
      { id: "vozes", titulo: "Vozes do Smurf", apelidos: ["Smurf de voz", "Comparação de voz"],
        resumo: "Compare as vozes de 2 a 4 jogadores." },
    ],
  },
  {
    id: "punir", titulo: "Punir", icone: Gavel,
    resumo: "A punição por modalidade e os registros.",
    subs: [
      { id: "aplicar", titulo: "Punição", apelidos: ["Aplicar punições", "Enforcement", "Banimento", "Cartão", "Compartilhamento", "Toxicidade", "Alerta", "Garga"],
        resumo: "Smurf, compartilhamento, toxicidade e alerta, como no Garga.",
        abas: [
          { id: "smurf", titulo: "Smurf" }, { id: "compartilhamento", titulo: "Compartilhamento" },
          { id: "toxicidade", titulo: "Toxicidade" }, { id: "alerta", titulo: "Alerta" },
        ] },
    ],
  },
  {
    id: "config", titulo: "Configurações", icone: Settings, rodape: true,
    resumo: "Uma página para tudo o que hoje fica espalhado em três telas.",
    subs: [
      { id: "conta", titulo: "Minha conta", apelidos: ["Limite de pontos", "Limite por jogador", "Modo fantasma", "ID de admin", "Planilha", "Garga"],
        resumo: "O seu ID de admin, a planilha, o modo fantasma e o limite do Devolver RP." },
      { id: "logins", titulo: "Logins", apelidos: ["Entrar", "Google", "Drive"],
        resumo: "Quem está logado neste PC e o botão Entrar." },
      { id: "aparencia", titulo: "Aparência e menu", apelidos: ["Menu", "Favoritos", "Restaurar padrão"],
        resumo: "A ordem do menu e os favoritos deste PC." },
      { id: "equipe", titulo: "Equipe", apelidos: ["Cofre", "Código da equipe"],
        resumo: "A conexão deste PC com a equipe." },
      { id: "acessos", titulo: "Acessos", apelidos: ["Permissões", "Dono", "Contas da equipe"],
        resumo: "Quem entrou, quem falta e o que cada pessoa pode usar. Só o dono." },
      { id: "suporte", titulo: "Suporte", apelidos: ["Log das punições", "Logs", "Diagnóstico de voz"],
        resumo: "O log das punições e o diagnóstico de voz." },
    ],
  },
  {
    id: "replay", titulo: "Replay GC", icone: Clapperboard, discreto: true,
    resumo: "A semana do Metabase/Redash, a partida (replay 2D, voz, chat, log e provas) e as ferramentas do Replay.",
    subs: [
      { id: "semana", titulo: "Semana", apelidos: ["Reports da semana", "Reports", "Extrair", "Planilha", "Revisão manual", "Caso aberto", "Veredito"],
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
      { id: "historico", titulo: "Histórico do Replay", apelidos: ["Quadro do time", "Vereditos"],
        resumo: "O quadro do time do Replay: quem extraiu, gerou e analisou, e as decisões de cada semana." },
    ],
  },
];

export const SECAO_INICIAL = "toxi";

// O menu lateral (plano de 07/12): Início, três grupos e o rodapé. A ordem aqui é a PADRÃO; cada PC pode arrastar os grupos e
// os itens e marcar favoritos (menuPreferencias.ts). Item com `filhos` só abre e fecha, sem tela própria. O item fica marcado
// também nas telas irmãs (`ativo`: "secao/sub", ou só "secao"). O resto abre pelas abas da página e pelo Ctrl+K.
export type ItemMenu = {
  id: string; titulo: string; icone: LucideIcon; secao: string; sub?: string; aba?: string; ativo: string[]; filhos?: ItemMenu[];
};
export type GrupoMenu = { id: string; titulo: string; itens: ItemMenu[] };

const item = (id: string, titulo: string, icone: LucideIcon, secao: string, sub?: string, aba?: string,
              ativo: string[] = aba ? [] : [sub ? `${secao}/${sub}` : secao], filhos?: ItemMenu[]): ItemMenu =>
  ({ id, titulo, icone, secao, sub, aba, ativo, filhos });

export const MENU: { inicio: ItemMenu; grupos: GrupoMenu[]; rodape: ItemMenu[] } = {
  inicio: item("inicio", "Início", House, "inicio", "painel", undefined, ["inicio"]),
  grupos: [
    { id: "toxi", titulo: "ToxiCleaner", itens: [
      item("limpar", "Limpar Toxi", Flag, "toxi", "toxicidade"),
      item("punirtoxi", "Punir toxicidade", TriangleAlert, "punir", "aplicar", "toxicidade"),
      item("rp", "Devolver RP", ArrowLeftRight, "toxi", "rp", undefined, [], [
        item("rppartida", "Por partida", Gamepad2, "toxi", "rp", "partida"),
        item("rpjogador", "Por jogador", User, "toxi", "rp", "jogador"),
      ]),
    ] },
    { id: "replaygc", titulo: "Replay GC", itens: [
      item("semana", "Reports por semana", CalendarDays, "replay", "semana"),
      item("demos", "Demos da semana", Film, "replay", "demos"),
      item("arquivos", "Arquivos antigos", Archive, "replay", "arquivos"),
    ] },
    { id: "garga", titulo: "Garga", itens: [
      item("pares", "Painel de Smurf", UserSearch, "smurf", "pares"),
      item("comparar", "Comparar contas", ScanSearch, "smurf", "comparar"),
      item("vozes", "Vozes do Smurf", AudioLines, "smurf", "vozes"),
      item("punir", "Punir", Gavel, "punir", "aplicar", undefined, [], [
        item("punirsmurf", "Smurf", UserX, "punir", "aplicar", "smurf"),
        item("punircompartilhamento", "Compartilhamento", Users, "punir", "aplicar", "compartilhamento"),
      ]),
    ] },
    { id: "ferramentas", titulo: "Ferramentas", itens: [
      item("alerta", "Alerta", Mail, "punir", "aplicar", "alerta"),
      item("partida", "Partida", Clapperboard, "replay", "partida"),
      item("chat", "Chat", MessageSquare, "replay", "chat"),
      item("voz", "Voz", Mic, "replay", "voz"),
    ] },
  ],
  rodape: [
    item("historico", "Histórico", History, "toxi", "historico", undefined, ["toxi/historico", "replay/historico"]),
    item("config", "Configurações", Settings, "config", undefined, undefined, ["config"]),
  ],
};

/** Todos os itens do menu na ordem padrão, com os filhos. */
export const ITENS_DO_MENU: ItemMenu[] = [MENU.inicio, ...MENU.grupos.flatMap((g) => g.itens), ...MENU.rodape]
  .flatMap((m) => [m, ...(m.filhos ?? [])]);

/** O item marcado na rota atual: o da aba aberta (Por jogador, Alerta...) ou o item que reconhece a tela. */
export function itemAtual(secao: string, sub: string, aba?: string): ItemMenu | undefined {
  const daAba = aba ? ITENS_DO_MENU.find((m) => m.aba === aba && m.secao === secao && m.sub === sub) : undefined;
  return daAba ?? ITENS_DO_MENU.find((m) => m.ativo.some((a) => (a.includes("/") ? a === `${secao}/${sub}` : a === secao)));
}

// Endereços dos menus anteriores -> onde a tela está agora. Tela que mudar de lugar entra aqui.
export const ROTAS_ANTIGAS: Record<string, string> = {
  "config/fantasma": "config/conta", "config/toxi": "config/conta", "config/garga": "config/conta", "punir/registros": "toxi/historico/dia",
  "replay/diagnostico": "config/suporte", "config/nome": "replay/semana",
  "reports": "toxi", "reports/toxicidade": "toxi/toxicidade", "reports/semana": "replay/semana", "reports/caso": "replay/semana",
  "punir/fila": "replay/semana", "punir/incertas": "toxi/toxicidade",
  "partida": "replay/partida", "partida/replay": "replay/partida",
  "punir/rp": "toxi/rp",
  "toxi/revisao": "replay/semana", "toxi/limpeza": "toxi/toxicidade", "smurf/caso": "smurf/comparar",
  "historico": "toxi/historico", "historico/meu": "toxi/historico/meu", "historico/equipe": "toxi/historico",
  "historico/placar": "toxi/historico/placar", "historico/limpezas": "toxi/historico/limpezas",
  "historico/replay": "replay/historico",
  "ferramentas": "smurf/comparar", "ferramentas/scanner": "smurf/comparar", "smurf/scanner": "smurf/comparar", "ferramentas/arquivos": "replay/arquivos",
  "ferramentas/demos": "replay/demos", "ferramentas/diagnostico": "config/suporte",
};

export function acharSecao(id: string): Secao {
  return SECOES.find((s) => s.id === id) ?? SECOES.find((s) => s.id === SECAO_INICIAL)!;
}

export function acharSub(secao: Secao, id: string | undefined): Subsecao {
  return secao.subs.find((s) => s.id === id) ?? secao.subs[0];
}
