import { ArrowLeftRight, CalendarDays, Clapperboard, Flag, Gavel, GitCompareArrows, History, type LucideIcon } from "lucide-react";
import type { ClienteApi } from "../api";
import { ComConfig, DaEquipe } from "../config/TelaGarga";
import { useCliente } from "../contexto";
import { lerPendentes } from "../punir/TelaIncertas";
import { RespostaEstranha, mensagemErro, useLeituraDaChave } from "../reports/dados";
import { smurf } from "../smurf/dados";
import AvisoAtualizacao from "./AvisoAtualizacao";

// Início: atalhos para as tarefas do dia (só abrem telas) e três contagens, SÓ LEITURA. Número só aparece quando a fonte
// foi lida por inteiro; qualquer outra coisa é "não consegui ler" (nunca zero no lugar do que não se sabe).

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

type Contador = { titulo: string; href: string; ler: (c: ClienteApi) => Promise<number>; semLeitura?: string };

const CONTADORES: Contador[] = [
  {
    titulo: "Pares de smurf na lista", href: "#/smurf/pares", semLeitura: "Sem busca pronta: busque em Pares do EMAC.",
    ler: async (c) => {
      const foto = await smurf(c).estadoPares();
      if (foto?.estado !== "pronto" || !Array.isArray(foto.pares)) throw new RespostaEstranha();
      return foto.pares.length;
    },
  },
  { titulo: "Ações incertas", href: "#/toxi/toxicidade", ler: async (c) => (await lerPendentes(c)).length },
];

export default function TelaInicio() {
  const cliente = useCliente();
  return (
    <div className="tela-hist">
      {cliente && <AvisoAtualizacao cliente={cliente} />}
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
      <h3 className="hist-titulo">Pendências</h3>
      {!cliente && <p className="aviso-fonte" role="status">Sem conexão com o app.</p>}
      <div className="contadores">
        {CONTADORES.map((x) => <Cartao key={x.titulo} x={x} cliente={cliente} />)}
      </div>
    </div>
  );
}

function Cartao({ x, cliente }: { x: Contador; cliente: ClienteApi | null }) {
  const lido = useLeituraDaChave(cliente ? () => x.ler(cliente) : () => Promise.reject(new RespostaEstranha()), x.titulo, mensagemErro);
  const leu = !lido.carregando && !lido.erro && typeof lido.dados === "number";
  return (
    <a className="contador" href={x.href} aria-label={x.titulo}>
      <span className="texto-2">{x.titulo}</span>
      {lido.carregando ? <span className="texto-3">Lendo...</span>
        : leu ? <b>{lido.dados}</b>
        : <><span className="contador-erro">Não consegui ler</span>{x.semLeitura && <small className="texto-3">{x.semLeitura}</small>}</>}
    </a>
  );
}
