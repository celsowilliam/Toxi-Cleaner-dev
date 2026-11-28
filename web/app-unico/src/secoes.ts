import {
  Archive, Clapperboard, Flag, Gavel, History, House, Settings, UserSearch, Wrench, type LucideIcon,
} from "lucide-react";

// Menu do app único, por TAREFA do staff (REPAGINACAO_PROPOSTA.md v2, seção 3). Cada subseção diz o que vai ali e em
// que passo da migração chega. Nada aqui é dado de jogador: só nomes de telas (o Ctrl+K busca só nisto).
export type Subsecao = {
  id: string;
  titulo: string;
  resumo: string;
  passo: string;
  apelidos?: string[];          // nomes antigos, para o Ctrl+K achar ("Limpar Toxi" -> Toxicidade do dia)
};

export type Secao = {
  id: string;
  titulo: string;
  icone: LucideIcon;
  resumo: string;
  subs: Subsecao[];
};

export const SECOES: Secao[] = [
  {
    id: "inicio", titulo: "Início", icone: House,
    resumo: "O painel do dia: o que está pendente, o que o robô está fazendo e os avisos. Só contagens, nunca nick ou ID.",
    subs: [
      { id: "hoje", titulo: "Hoje", passo: "Passo 0 em diante",
        resumo: "Reports pendentes, pares de smurf sem decisão e punições em curso, em números." },
      { id: "avisos", titulo: "Avisos", passo: "Passo 0 em diante",
        resumo: "Atualização disponível, login que caiu e robô ocupado, numa faixa só." },
    ],
  },
  {
    id: "reports", titulo: "Reports", icone: Flag,
    resumo: "Do report à decisão: a toxicidade do dia, a semana do Metabase/Redash e o caso aberto.",
    subs: [
      { id: "toxicidade", titulo: "Toxicidade do dia", passo: "Passo 8", apelidos: ["Limpar Toxi", "Triagem", "Análise"],
        resumo: "Os reports do dia com análise, antecedentes e nick, como o Limpar Toxi de hoje." },
      { id: "semana", titulo: "Semana", passo: "Passo 6", apelidos: ["Reports da semana", "Extrair", "Planilha"],
        resumo: "Extrair, Extrair o resto, preparar, gravar na planilha e Ver resumo." },
      { id: "caso", titulo: "Caso aberto", passo: "Passo 8", apelidos: ["Veredito", "Decidir", "Devolver RP por partida"],
        resumo: "Analisar, decidir, punir e devolver RP num fluxo só. O alvo é sempre reconferido no app antes de gravar." },
    ],
  },
  {
    id: "partida", titulo: "Partida", icone: Clapperboard,
    resumo: "Tudo de uma partida numa tela: replay 2D, voz, chat, log, alertas e provas.",
    subs: [
      { id: "replay", titulo: "Replay", passo: "Passo 7", apelidos: ["Replay GC", "Mapa 2D"],
        resumo: "Mapa 2D com jogadores, granadas, bomba, kills e TK. A conferência ID x demo continua." },
      { id: "voz", titulo: "Voz", passo: "Passo 7", apelidos: ["Falas", "Voz inteira", "Enviar áudio"],
        resumo: "Falas transcritas por jogador, volume, Voz inteira e o envio de um áudio que você já tem." },
      { id: "chat", titulo: "Chat e log", passo: "Passo 7", apelidos: ["Chat da partida", "Log"],
        resumo: "Chat da partida e log do admin organizados por round." },
      { id: "provas", titulo: "Provas", passo: "Passo 7", apelidos: ["Prova pronta"],
        resumo: "A prova pronta e o link, num lugar só (hoje aparece em duas telas)." },
    ],
  },
  {
    id: "smurf", titulo: "Smurf", icone: UserSearch,
    resumo: "Um caso de smurf numa tela: conta, jogo e voz lado a lado, com a força de cada sinal e o porquê.",
    subs: [
      { id: "pares", titulo: "Pares do EMAC", passo: "Passo 1", apelidos: ["Painel de Smurf", "Suspeitos"],
        resumo: "Os pares de voz do EMAC por intervalo, com vistos, pré-leitura e o cartão do mouse." },
      { id: "caso", titulo: "Caso de smurf", passo: "Passo 2", apelidos: ["Ficha", "Sinais", "Smurf de voz"],
        resumo: "Faixas Conta, Jogo e Voz (forte, médio, fraco ou nenhum). Sinal sem prova aparece como \"não consegui ler\"." },
      { id: "comparar", titulo: "Comparar contas", passo: "Passo 2", apelidos: ["Comparar vozes", "Jogam juntos"],
        resumo: "De 2 a 6 contas com o cruzamento de partidas e as vozes, pelas letras da ficha." },
    ],
  },
  {
    id: "punir", titulo: "Punir", icone: Gavel,
    resumo: "A fila de punições de todas as origens numa tela. Cada execução segue com a sua conferência de alvo.",
    subs: [
      { id: "fila", titulo: "Fila", passo: "Passo 8", apelidos: ["Punição", "Aplicar punições", "Enforcement"],
        resumo: "Smurf, compartilhamento, toxicidade e alerta, sempre em dois passos: resumo e confirmar." },
      { id: "rp", titulo: "Devolver RP por jogador", passo: "Passo 8", apelidos: ["Devolver RP", "RP"],
        resumo: "Devolver ou retirar RP no perfil de um jogador." },
    ],
  },
  {
    id: "historico", titulo: "Histórico", icone: History,
    resumo: "O que foi feito: o seu trabalho, o da equipe, o placar e as limpezas por dia.",
    subs: [
      { id: "meu", titulo: "Meu trabalho", passo: "Passo 3", apelidos: ["Reports GC", "Estatísticas"],
        resumo: "Os reports por período e o resultado de cada um." },
      { id: "equipe", titulo: "Equipe", passo: "Passo 3", resumo: "Quem baniu e quem puniu quem." },
      { id: "placar", titulo: "Placar", passo: "Passo 3", resumo: "O placar da equipe na nuvem." },
      { id: "limpezas", titulo: "Limpezas por dia", passo: "Passo 3", apelidos: ["Histórico GC"],
        resumo: "Os reports de cada dia limpo e os motivos de invalidação." },
      { id: "replay", titulo: "Replay", passo: "Passo 3", apelidos: ["Quadro do time", "Vereditos", "Histórico do Replay"],
        resumo: "O quadro do time do Replay: quem extraiu, gerou e analisou, e as decisões de cada semana." },
    ],
  },
  {
    id: "ferramentas", titulo: "Ferramentas", icone: Wrench,
    resumo: "O que ajuda no trabalho mas não é um caso: varredura, arquivos e diagnóstico.",
    subs: [
      { id: "scanner", titulo: "Scanner", passo: "Passo 4", apelidos: ["OSINT", "Hardware"],
        resumo: "Varredura OSINT e de hardware." },
      { id: "arquivos", titulo: "Arquivos antigos", passo: "Passo 4", apelidos: ["Limpar arquivos antigos", "Limpeza"],
        resumo: "O que passou do prazo de guarda. Só apaga o que você confirmar." },
      { id: "demos", titulo: "Demos da semana", passo: "Passo 4", apelidos: ["Limpar demos"],
        resumo: "As demos baixadas na semana, com a confirmação de hoje antes de apagar." },
      { id: "diagnostico", titulo: "Diagnóstico de voz", passo: "Passo 4",
        resumo: "Por que a voz de um jogador não sai ou não é transcrita." },
    ],
  },
  {
    id: "config", titulo: "Configurações", icone: Settings,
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
    id: "classico", titulo: "Clássico", icone: Archive,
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

export function acharSecao(id: string): Secao {
  return SECOES.find((s) => s.id === id) ?? SECOES[0];
}

export function acharSub(secao: Secao, id: string | undefined): Subsecao {
  return secao.subs.find((s) => s.id === id) ?? secao.subs[0];
}
