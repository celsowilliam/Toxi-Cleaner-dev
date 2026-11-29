import type { ComponentType } from "react";
import { ChevronRight } from "lucide-react";
import type { Secao, Subsecao } from "./secoes";
import TelaCaso from "./smurf/TelaCaso";
import TelaComparar from "./smurf/TelaComparar";
import TelaPares from "./smurf/TelaPares";
import TelaSemana from "./reports/TelaSemana";
import TelaIncertas from "./punir/TelaIncertas";
import TelaCasoAberto from "./reports/TelaCasoAberto";
import TelaPartidas from "./partida/TelaPartidas";
import { TelaArquivos, TelaDemos, TelaDiagnostico } from "./ferramentas/Telas";
import TelaScanner from "./ferramentas/TelaScanner";
import { TelaReplay } from "./historico/Telas";
import TelaMeuHistorico from "./historico/MeuHistorico";
import TelaInicio from "./inicio/TelaInicio";
import TelaLimparToxi from "./toxi/TelaLimparToxi";
import TelaLimpeza from "./toxi/TelaLimpeza";
import TelaDevolverRp from "./toxi/TelaDevolverRp";
import TelaFila from "./punir/TelaFila";

// Telas que já existem (o resto mostra o que vem e em que passo). Tela pronta: as outras telas da seção viram abas.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const TELAS: Record<string, ComponentType<any>> = {
  "inicio/painel": TelaInicio,
  "toxi/toxicidade": TelaLimparToxi, "toxi/revisao": TelaCasoAberto, "toxi/rp": TelaDevolverRp, "toxi/limpeza": TelaLimpeza,
  "toxi/historico": TelaMeuHistorico,
  "smurf/pares": TelaPares, "smurf/caso": TelaCaso, "smurf/comparar": TelaComparar, "smurf/scanner": TelaScanner,
  "punir/fila": TelaFila, "punir/incertas": TelaIncertas,
  "replay/semana": TelaSemana, "replay/partida": TelaPartidas, "replay/arquivos": TelaArquivos, "replay/demos": TelaDemos,
  "replay/diagnostico": TelaDiagnostico, "replay/historico": TelaReplay,
};

const COM_ACAO = new Set(["toxi/revisao"]);

// Página de uma seção no padrão lista + detalhe: à esquerda as telas da seção, à direita o que vai na escolhida.
// No passo 0 é só o mapa (o que vem e em que passo); cada tela nova entra no lugar do "detalhe".
type Props = { secao: Secao; sub: Subsecao; aba?: string; aoEscolher: (id: string) => void; aoAba?: (id: string) => void };

export default function Pagina({ secao, sub, aba, aoEscolher, aoAba }: Props) {
  const Icone = secao.icone;
  const Tela = TELAS[`${secao.id}/${sub.id}`];
  if (Tela) {
    return (
      <section className="pagina larga" aria-labelledby="titulo-secao">
        <header className="pagina-topo compacto">
          <span className="pagina-icone" aria-hidden="true"><Icone size={20} /></span>
          <div><h1 id="titulo-secao">{secao.titulo}</h1></div>
          {secao.subs.length > 1 && (
            <nav className="abas" aria-label={`Telas de ${secao.titulo}`}>
              {secao.subs.map((s) => (
                <button key={s.id} className={s.id === sub.id ? "aba atual" : "aba"} aria-current={s.id === sub.id ? "true" : undefined}
                        onClick={() => aoEscolher(s.id)}>{s.titulo}</button>
              ))}
            </nav>
          )}
          <span className="selo">{sub.passo}</span>
          {!COM_ACAO.has(`${secao.id}/${sub.id}`) && <span className="selo selo-neutro">Só leitura</span>}
        </header>
        <h2 id="titulo-sub" className="so-leitor">{sub.titulo}</h2>
        <Tela {...(sub.abas ? { aba, aoAba } : {})} />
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
                  <span className="item-passo">{s.passo}</span>
                  <ChevronRight size={15} aria-hidden="true" className="item-seta" />
                </button>
              </li>
            ))}
          </ul>
        </nav>
        <article className="detalhe" aria-labelledby="titulo-sub">
          <div className="detalhe-topo">
            <h2 id="titulo-sub">{sub.titulo}</h2>
            <span className="selo">{sub.passo}</span>
          </div>
          <p className="detalhe-resumo">{sub.resumo}</p>
          {sub.apelidos?.length ? (
            <p className="texto-3 pequeno">Hoje: {sub.apelidos.join(" · ")}</p>
          ) : null}
          <div className="vazio" aria-hidden="true">
            <div className="vazio-linha larga" /><div className="vazio-linha" /><div className="vazio-linha curta" />
          </div>
          <p className="texto-3 pequeno">Esta tela ainda está sendo construída. Até lá, use a do Clássico.</p>
        </article>
      </div>
    </section>
  );
}
