import React, { useState } from "react";
import { NIVEIS, resumoSinais } from "./sinais.js";

// Ícones de traço (sem biblioteca externa: o Painel não carrega nada de fora).
const ICONES = {
  voz: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></>,
  partidas: <><path d="M4 8h13l-3-3M20 16H7l3 3" /></>,
  hardware: <><rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /></>,
  ligadas: <><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1" /><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" /></>,
  conta_nova: <><path d="M12 3l2.6 5.3 5.9.9-4.2 4.1 1 5.8L12 16.4 6.7 19.1l1-5.8L3.5 9.2l5.9-.9z" /></>,
  historico: <><path d="M12 3l8 3v6c0 4.4-3.4 8.2-8 9-4.6-.8-8-4.6-8-9V6z" /><path d="M9 12l2 2 4-4" /></>,
};

const Icone = ({ id }) => (
  <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.7"
       strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONES[id]}</svg>
);

function LinhaSinal({ s, aoCruzar }) {
  const [aberto, setAberto] = useState(false);
  const temDetalhe = s.linhas?.length > 0;
  return (
    <li className={`sinal-linha nivel-${s.nivel}${aberto ? " aberta" : ""}`}>
      <div className="sl-topo" onClick={temDetalhe ? () => setAberto(!aberto) : undefined} role={temDetalhe ? "button" : undefined}
           aria-expanded={temDetalhe ? aberto : undefined} tabIndex={temDetalhe ? 0 : undefined}
           onKeyDown={temDetalhe ? (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setAberto(!aberto); } } : undefined}>
        <span className="sl-icone"><Icone id={s.id} /></span>
        <span className="sl-titulo">{s.titulo}</span>
        <span className={`nivel-pill ${s.nivel}`}>{s.carregando ? <><span className="girando" />lendo</> : NIVEIS[s.nivel]}</span>
        <span className="sl-resumo">{s.resumo}</span>
        {s.acao?.tipo === "link" && (
          <a className="sinal-acao" href={s.acao.href} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}>{s.acao.rotulo} ↗</a>
        )}
        {s.acao?.tipo === "cruzar" && (
          <button type="button" className="sinal-acao" disabled={s.acao.desligado} title={s.acao.desligado ? s.acao.motivo : undefined}
                  onClick={(e) => { e.stopPropagation(); aoCruzar(); }}>{s.acao.rotulo}</button>
        )}
        {temDetalhe ? <i className={aberto ? "seta aberta" : "seta"} aria-hidden="true">▸</i> : <i className="seta vazia" />}
      </div>
      {aberto && temDetalhe && <ul className="sl-detalhes">{s.linhas.map((l, i) => <li key={i}>{l}</li>)}</ul>}
    </li>
  );
}

// Sinais de smurf: uma linha por sinal, na ordem da análise da staff, sem nota. Clique para ver o porquê.
export default function Sinais({ sinais, aoCruzar }) {
  const r = resumoSinais(sinais);
  return (
    <section className="sinais-bloco" aria-label="Sinais de smurf">
      <div className="sinais-cabecalho">
        <h3>Sinais de smurf</h3>
        <span className="sinais-contagem">
          <span className="c forte"><i />{r.forte} {r.forte === 1 ? "forte" : "fortes"}</span>
          <span className="c atencao"><i />{r.atencao} de atenção</span>
          <span className="c fraco"><i />{r.fraco} {r.fraco === 1 ? "fraco" : "fracos"}</span>
          {r.sem_dado > 0 && <span className="c sem_dado"><i />{r.sem_dado} sem dado</span>}
        </span>
        <span className="sinais-nota">Sem nota: quem decide é a staff.</span>
      </div>
      <ul className="sinais-lista">
        {sinais.map((s) => <LinhaSinal key={s.id} s={s} aoCruzar={aoCruzar} />)}
      </ul>
    </section>
  );
}
