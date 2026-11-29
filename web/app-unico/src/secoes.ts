import {
  Archive, Clapperboard, Flag, Gavel, House, Settings, UserSearch, type LucideIcon,
} from "lucide-react";

// Menu do app único, na ordem do USO (PLANO_TELAS.md, 29/11/2026): o app abre no ToxiCleaner. Cada subseção diz o que vai ali e em
// que passo da migração chega. Nada aqui é dado de jogador: só nomes de telas (o Ctrl+K busca só nisto).
export type Subsecao = {
  id: string;
  titulo: string;
  resumo: string;
  passo: string;
  apelidos?: string[];          // nomes antigos, para o Ctrl+K achar ("Caso aberto" -> Revisão manual)
  abas?: { id: string; titulo: string; apelidos?: string[] }[];   // telas dentro da tela: "#/secao/sub/aba"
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
      { id: "painel", titulo: "Hoje", passo: "Passo 0 em diante", apelidos: ["Início", "Avisos", "Painel do dia"],
        resumo: "Reports em revisão, pares de smurf e ações incertas, em números." },
    ],
  },
  {
    id: "toxi", titulo: "ToxiCleaner", icone: Flag, destaque: true,
    resumo: "O trabalho do dia: limpar a toxicidade, a revisão manual, a devolução de RP, a limpeza e o seu histórico.",
    subs: [
      { id: "toxicidade", titulo: "Limpar Toxi", passo: "Passo 8", apelidos: ["Toxicidade do dia", "Triagem", "Análise", "Reports"],
        resumo: "Toxicidade do dia: os reports do dia com análise, antecedentes e nick, como o Limpar Toxi de hoje." },
      { id: "revisao", titulo: "Revisão manual", passo: "Passo 8", apelidos: ["Caso aberto", "Veredito", "Decidir", "Reports"],
        resumo: "Analisar, decidir, punir e devolver RP num fluxo só. O alvo é sempre reconferido no app antes de gravar." },
      { id: "rp", titulo: "Devolver RP", passo: "Passo 8", apelidos: ["RP"],
        resumo: "Devolver ou retirar RP, por partida ou por jogador.",
        abas: [
          { id: "partida", titulo: "Por partida", apelidos: ["RP partida", "Devolver RP por partida"] },
          { id: "jogador", titulo: "Por jogador", apelidos: ["RP jogador", "Devolver RP por jogador"] },
        ] },
      { id: "limpeza", titulo: "Limpeza", passo: "Passo 8", apelidos: ["Limpar reports", "ToxiCleaner"],
        resumo: "A limpeza dos reports, como no ToxiCleaner de hoje." },
      { id: "historico", titulo: "Meu histórico", passo: "Passo 3", apelidos: ["Histórico"],
        resumo: "O seu trabalho, o da equipe, o placar e as limpezas por dia.",
        abas: [
          { id: "meu", titulo: "Meu trabalho", apelidos: ["Reports GC", "Estatísticas"] },
          { id: "equipe", titulo: "Equipe" },
          { id: "placar", titulo: "Placar" },
          { id: "limpezas", titulo: "Limpezas por dia", apelidos: ["Histórico GC"] },
        ] },
    ],
  },
  {
    id: "smurf", titulo: "Smurf", icone: UserSearch,
    resumo: "Um caso de smurf numa tela: os pares, o caso (conta, jogo e voz), a comparação e a varredura.",
    subs: [
      { id: "pares", titulo: "Pares do EMAC", passo: "Passo 1", apelidos: ["Painel de Smurf", "Suspeitos"],
        resumo: "Os pares de voz do EMAC por intervalo, com vistos, pré-leitura e o cartão do mouse." },
      { id: "caso", titulo: "Caso de smurf", passo: "Passo 2", apelidos: ["Ficha", "Sinais", "Smurf de voz"],
        resumo: "Faixas Conta, Jogo e Voz (forte, médio, fraco ou nenhum). Sinal sem prova aparece como \"não consegui ler\"." },
      { id: "comparar", titulo: "Comparar contas", passo: "Passo 2", apelidos: ["Comparar vozes", "Jogam juntos"],
        resumo: "De 2 a 6 contas com o cruzamento de partidas e as vozes, pelas letras da ficha." },
      { id: "scanner", titulo: "Scanner", passo: "Passo 4", apelidos: ["OSINT", "Hardware", "Ferramentas"],
        resumo: "Varredura OSINT e de hardware." },
    ],
  },
  {
    id: "punir", titulo: "Punir", icone: Gavel,
    resumo: "A fila de punições numa tela. Cada execução segue com a sua conferência de alvo.",
    subs: [
      { id: "fila", titulo: "Fila", passo: "Passo 8", apelidos: ["Punição", "Aplicar punições", "Enforcement"],
        resumo: "A fila de toxicidade e de smurf, sempre em dois passos: resumo e confirmar." },
      { id: "incertas", titulo: "Ações incertas", passo: "Passo 8", apelidos: ["Pendências", "Resultado incerto"],
        resumo: "Ações cujo resultado não foi confirmado e esperam o staff." },
    ],
  },
  {
    id: "replay", titulo: "Replay GC", icone: Clapperboard, discreto: true,
    resumo: "A semana do Metabase/Redash, a partida (replay 2D, voz, chat, log e provas) e as ferramentas do Replay.",
    subs: [
      { id: "semana", titulo: "Semana", passo: "Passo 6", apelidos: ["Reports da semana", "Reports", "Extrair", "Planilha"],
        resumo: "Extrair, Extrair o resto, preparar, gravar na planilha e Ver resumo." },
      { id: "partida", titulo: "Partida", passo: "Passo 7",
        apelidos: ["Partidas", "Replay GC", "Replay", "Mapa 2D", "Voz", "Falas", "Chat da partida", "Log", "Alertas", "Provas", "Prova pronta"],
        resumo: "Abra a partida e escolha a aba: replay 2D, voz, chat, log, alertas ou provas." },
      { id: "arquivos", titulo: "Arquivos antigos", passo: "Passo 4", apelidos: ["Limpar arquivos antigos", "Limpeza", "Ferramentas do Replay"],
        resumo: "O que passou do prazo de guarda. Só apaga o que você confirmar." },
      { id: "demos", titulo: "Demos da semana", passo: "Passo 4", apelidos: ["Limpar demos", "Ferramentas do Replay"],
        resumo: "As demos baixadas na semana, com a confirmação de hoje antes de apagar." },
      { id: "diagnostico", titulo: "Diagnóstico de voz", passo: "Passo 4", apelidos: ["Ferramentas do Replay"],
        resumo: "Por que a voz de um jogador não sai ou não é transcrita." },
      { id: "historico", titulo: "Histórico do Replay", passo: "Passo 3", apelidos: ["Quadro do time", "Vereditos"],
        resumo: "O quadro do time do Replay: quem extraiu, gerou e analisou, e as decisões de cada semana." },
    ],
  },
  {
    id: "config", titulo: "Configurações", icone: Settings, rodape: true,
    resumo: "Uma página para tudo o que hoje fica espalhado em três telas.",
    subs: [
      { id: "logins", titulo: "Logins e navegador", passo: "Passo 0 em diante", apelidos: ["Login", "EMAC", "Google", "Drive"],
        resumo: "O que já está logado (GC, EMAC, Google, Drive, Metabase, Redash). Quem digita a senha é você." },
      { id: "fantasma", titulo: "Modo fantasma", passo: "Passo 0 em diante", resumo: "Navegador do robô visível ou escondido." },
      { id: "nome", titulo: "Nome", passo: "Passo 0 em diante", resumo: "Como você aparece no quadro do time." },
      { id: "ia", titulo: "IA", passo: "Passo 7", resumo: "Sugestão de punição: o que sai do PC e se fica ligada." },
      { id: "equipe", titulo: "Equipe", passo: "Passo 3", apelidos: ["Cofre", "Código da equipe"],
        resumo: "Cofre e código da equipe." },
      { id: "atualizacao", titulo: "Atualização", passo: "Passo 0 em diante", resumo: "Versão instalada e a próxima." },
    ],
  },
  {
    id: "classico", titulo: "Clássico", icone: Archive, rodape: true,
    resumo: "As telas antigas continuam funcionando até a nova de cada uma ter teste equivalente.",
    subs: [
      { id: "toxi", titulo: "ToxiCleaner", passo: "Até o passo 8", resumo: "Limpar Toxi e Devolver RP no app antigo." },
      { id: "garga", titulo: "Garga", passo: "Até o passo 8", resumo: "Scanner, Punição e Registros no app antigo." },
      { id: "painel", titulo: "Painel de Smurf antigo", passo: "Até o passo 2",
        resumo: "O Painel no navegador. A punição continua lá até as travas virem para cá." },
      { id: "replay", titulo: "Replay GC", passo: "Até o passo 7", resumo: "O ReplayGC.exe, em paralelo." },
    ],
  },
];

export const SECAO_INICIAL = "toxi";

// Endereços dos menus anteriores -> onde a tela está agora. Tela que mudar de lugar entra aqui.
export const ROTAS_ANTIGAS: Record<string, string> = {
  "reports": "toxi", "reports/toxicidade": "toxi/toxicidade", "reports/semana": "replay/semana", "reports/caso": "toxi/revisao",
  "partida": "replay/partida", "partida/replay": "replay/partida",
  "punir/rp": "toxi/rp",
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
