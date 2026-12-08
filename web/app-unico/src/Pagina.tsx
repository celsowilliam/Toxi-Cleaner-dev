import type { ComponentType } from "react";
import { ChevronRight } from "lucide-react";
import type { Secao, Subsecao } from "./secoes";
import TelaComparar from "./smurf/TelaComparar";
import TelaPares from "./smurf/TelaPares";
import TelaVozes from "./smurf/TelaVozes";
import TelaSemana from "./reports/TelaSemana";
import TelaPartidas from "./partida/TelaPartidas";
import TelaVoz from "./replay/TelaVoz";
import TelaChat from "./replay/TelaChat";
import { TelaArquivos, TelaDemos } from "./ferramentas/Telas";
import { TelaReplay } from "./historico/Telas";
import TelaMeuHistorico from "./historico/MeuHistorico";
import TelaInicio from "./inicio/TelaInicio";
import { TelaAcessos } from "./config/Contas";
import { TelaAparencia, TelaConta, TelaEquipeConfig, TelaLogins, TelaSuporte } from "./config/Telas";
import TelaLimparToxi from "./toxi/TelaLimparToxi";
import TelaDevolverRp from "./toxi/TelaDevolverRp";
import TelaPunir from "./punir/TelaPunir";
import PaginaDoReplay, { PAGINAS_DO_REPLAY } from "./replay/PaginaDoReplay";

// Telas que já existem (o resto mostra o que vem). Tela pronta: as outras telas da seção viram abas.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const TELAS: Record<string, ComponentType<any>> = {
  "inicio/painel": TelaInicio,
  "toxi/toxicidade": TelaLimparToxi, "toxi/rp": TelaDevolverRp,
  "toxi/historico": TelaMeuHistorico,
  "smurf/comparar": TelaComparar, "smurf/vozes": TelaVozes, "smurf/pares": TelaPares,
  "punir/aplicar": TelaPunir, 
  "replay/semana": TelaSemana, "replay/partida": TelaPartidas, "replay/voz": TelaVoz, "replay/chat": TelaChat, "replay/arquivos": TelaArquivos, "replay/demos": TelaDemos,
  "replay/historico": TelaReplay, "config/conta": TelaConta, "config/logins": TelaLogins, "config/aparencia": TelaAparencia,
  "config/equipe": TelaEquipeConfig, "config/acessos": TelaAcessos, "config/suporte": TelaSuporte,
};

// Página de uma seção no padrão lista + detalhe: à esquerda as telas da seção, à direita o que vai na escolhida.
// Tela que ainda não existe mostra só o mapa (o que vem); cada tela nova entra no lugar do "detalhe".
type Props = { secao: Secao; sub: Subsecao; aba?: string; aoEscolher: (id: string) => void; aoAba?: (id: string) => void };

export default function Pagina({ secao, sub, aba, aoEscolher, aoAba }: Props) {
  const Icone = secao.icone;
  const chave = `${secao.id}/${sub.id}`;
  const Tela = TELAS[chave];
  const pagina = PAGINAS_DO_REPLAY[chave];
  if (Tela) {
    const titulo = sub.grupo ?? secao.titulo;
    const irmas = secao.subs.filter((s) => s.grupo === sub.grupo);
    return (
      <section className={chave === "replay/semana" ? "pagina larga sem-moldura" : "pagina larga"} aria-labelledby="titulo-secao">
        <header className="pagina-topo compacto">
          {chave !== "punir/aplicar" && chave !== "replay/semana" && <span className="pagina-icone" aria-hidden="true"><Icone size={20} /></span>}
          {/* Punir tem o próprio cabeçalho (desenho B): aqui o título fica só para o leitor de tela */}
          <div className={chave === "punir/aplicar" || chave === "replay/semana" ? "so-leitor" : undefined}><h1 id="titulo-secao">{titulo}</h1></div>
          {irmas.length > 1 && (
            <nav className="abas" aria-label={`Telas de ${titulo}`}>
              {irmas.map((s) => (
                <button key={s.id} className={s.id === sub.id ? "aba atual" : "aba"} aria-current={s.id === sub.id ? "true" : undefined}
                        onClick={() => aoEscolher(s.id)}>{s.titulo}</button>
              ))}
            </nav>
          )}
        </header>
        <h2 id="titulo-sub" className="so-leitor">{sub.titulo}</h2>
        {pagina ? (
          // Reports por semana é a página original, sem nada nosso em cima
          <PaginaDoReplay key={chave} caminho={pagina} titulo={sub.titulo} pura={chave === "replay/semana"}>
            <Tela />
          </PaginaDoReplay>
        ) : <Tela {...(sub.abas ? { aba, aoAba } : {})} />}
      </section>
    );
  }
  return (
    <section className="pagina" aria-labelledby="titulo-secao">
      <header className="pagina-topo">
        <span className="pagina-icone" aria-hidden="true"><Icone size={20} /></span>
        <div>
          <h1 id="titulo-secao">{secao.titulo}</h1>
          <p className="texto-2">{secao.resumo}</p>
        </div>
      </header>
      <div className="lista-detalhe">
        <nav className="lista" aria-label={`Telas de ${secao.titulo}`}>
          <ul>
            {secao.subs.map((s) => (
              <li key={s.id}>
                <button className={s.id === sub.id ? "item atual" : "item"} aria-current={s.id === sub.id ? "true" : undefined}
                        onClick={() => aoEscolher(s.id)}>
                  <span className="item-titulo">{s.titulo}</span>
                  <ChevronRight size={15} aria-hidden="true" className="item-seta" />
                </button>
              </li>
            ))}
          </ul>
        </nav>
        <article className="detalhe" aria-labelledby="titulo-sub">
          <div className="detalhe-topo">
            <h2 id="titulo-sub">{sub.titulo}</h2>
          </div>
          <p className="detalhe-resumo">{sub.resumo}</p>
          {sub.apelidos?.length ? (
            <p className="texto-3 pequeno">Hoje: {sub.apelidos.join(" · ")}</p>
          ) : null}
          <div className="vazio" aria-hidden="true">
            <div className="vazio-linha larga" /><div className="vazio-linha" /><div className="vazio-linha curta" />
          </div>
          <p className="texto-3 pequeno">Tela indisponível.</p>
        </article>
      </div>
    </section>
  );
}
