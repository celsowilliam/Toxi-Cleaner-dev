import { ArrowLeftRight, CalendarDays, Clapperboard, Flag, Gavel, GitCompareArrows, History, type LucideIcon } from "lucide-react";
import { ComConfig, DaEquipe } from "../config/TelaGarga";
import { useCliente } from "../contexto";

// Início: só atalhos para as tarefas do dia (abrem telas). Sem contagens de pendência.

type Atalho = { titulo: string; ajuda: string; href: string; icone: LucideIcon };

export const ATALHOS: { grupo: string; itens: Atalho[] }[] = [
  { grupo: "Trabalho do dia", itens: [
    { titulo: "Limpar Toxi", ajuda: "Os reports do dia", href: "#/toxi/toxicidade", icone: Flag },
    { titulo: "Devolver RP", ajuda: "Por partida ou por jogador", href: "#/toxi/rp", icone: ArrowLeftRight },
    { titulo: "Smurf", ajuda: "Comparar contas", href: "#/smurf/comparar", icone: GitCompareArrows },
    { titulo: "Punir", ajuda: "Smurf, toxicidade e alerta", href: "#/punir/aplicar", icone: Gavel },
  ] },
  { grupo: "Replay e consulta", itens: [
    { titulo: "Reports da semana", ajuda: "Planilha e demos", href: "#/replay/semana", icone: CalendarDays },
    { titulo: "Partidas", ajuda: "Replay 2D, voz e chat", href: "#/replay/partida", icone: Clapperboard },
    { titulo: "Meu histórico", ajuda: "Seu trabalho e a equipe", href: "#/toxi/historico", icone: History },
  ] },
];

export default function TelaInicio() {
  const cliente = useCliente();
  return (
    <div className="tela-hist">
      {/* PC novo: pede o código da equipe aqui mesmo, na primeira abertura (some quando já está conectado) */}
      {cliente && <ComConfig>{(api, dados) => dados.equipe.conectada ? null : (
        <div className="bloco" role="region" aria-label="Conectar este PC à equipe">
          <p className="texto-2"><b>Primeiro uso:</b> conecte este PC à equipe. Cole o código que o Celso enviou, seu ID de admin (GCID) e seu nome.</p>
          <DaEquipe api={api} inicial={dados.equipe} />
        </div>)}</ComConfig>}
      {ATALHOS.map((g) => (
        <nav key={g.grupo} aria-label={g.grupo}>
          <h3 className="hist-titulo">{g.grupo}</h3>
          <ul className="atalhos">
            {g.itens.map(({ titulo, ajuda, href, icone: Icone }) => (
              <li key={href}>
                <a className="atalho" href={href}>
                  <span className="pagina-icone" aria-hidden="true"><Icone size={18} /></span>
                  <span><b>{titulo}</b><small className="texto-3">{ajuda}</small></span>
                </a>
              </li>
            ))}
          </ul>
        </nav>
      ))}
    </div>
  );
}

