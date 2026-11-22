import React, { useState } from "react";
import { montarCabecalhos, montarLinhas } from "./comparativo.js";
import { emac, urlAdminGc, urlGc } from "./formato.js";

function CopiarMini({ texto }) {
  const [ok, setOk] = useState(false);
  return (
    <button className="mini" title="Copiar" onClick={(e) => {
      e.stopPropagation();
      navigator.clipboard?.writeText(String(texto)).then(() => { setOk(true); setTimeout(() => setOk(false), 1200); });
    }}>{ok ? "✓" : "⧉"}</button>
  );
}

const curto = (t, n = 46) => (t.length > n ? `${t.slice(0, n - 1)}…` : t);

function Valor({ c, aberta }) {
  if (c.carregando) return <span className="pisca" />;
  if (c.meses) {
    return (
      <div className="meses-mini">
        {c.meses.map((m) => (
          <div key={m.mes} className="mes-mini" title={`${m.mes}: ${m.n} partidas`}>
            <span className="mes-mini-rot">{m.mes}</span>
            <span className="mes-mini-barra"><i style={{ width: `${m.n ? Math.max(4, m.pct) : 0}%` }} /></span>
            <b>{m.n}</b>
          </div>
        ))}
      </div>
    );
  }
  if (c.hw) {
    const mostrar = aberta ? c.hw.valores : c.hw.valores.filter((v) => v.bate).slice(0, 1);
    return (
      <>
        <span className="valor">{c.texto}</span> <small className="de">de {c.hw.total}</small>
        {mostrar.map((v) => <span key={v.texto} className={v.bate ? "chip-hw bate" : "chip-hw"} title={v.texto}>{aberta ? v.texto : curto(v.texto)}</span>)}
      </>
    );
  }
  if (c.valores) {
    const mostrar = aberta ? c.valores : c.valores.slice(0, 1);
    return (
      <>
        {mostrar.map((v) => <span key={v.texto} className={v.bate ? "valor-lista bate" : "valor-lista"} title={v.texto}>{v.texto}</span>)}
        {!aberta && c.valores.length > 1 && <small className="mais">+{c.valores.length - 1} {c.valores.length === 2 ? "outro" : "outros"}</small>}
      </>
    );
  }
  return (
    <>
      <span className="valor" title={c.mono ? c.texto : undefined}>{c.texto}</span>
      {c.copiar && <CopiarMini texto={c.copiar} />}
      {c.extra ? <small>{c.extra}</small> : null}
    </>
  );
}

function Linha({ l, aberta, alternar }) {
  const expansivel = l.hardware || l.lista;
  return (
    <div className={["ficha-linha", expansivel && "expansivel"].filter(Boolean).join(" ")} onClick={expansivel ? alternar : undefined}
         title={expansivel ? (aberta ? "Clique para recolher" : "Clique para ver todos os valores") : undefined}>
      <div className="ficha-rot">{expansivel && <i className={aberta ? "seta aberta" : "seta"}>▸</i>}{l.rotulo}</div>
      {l.celulas.map((c, i) => (
        <div key={i} className={["ficha-cel", c.bate && "bate", c.tom && `tom-${c.tom}`, c.mono && "mono"].filter(Boolean).join(" ")}>
          <Valor c={c} aberta={aberta} />
        </div>
      ))}
    </div>
  );
}

// Ficha comparativa: o cabeçalho de cada conta e os grupos (Conta, Situação, Atividade, Computador, Outras peças) em cartões
// separados. Linhas com vários valores (CPU, GPU, peças) mostram o principal; clicar abre todos. Verde = igual entre contas.
export default function Comparativo({ letras, steams, contas, buscando, aoReler }) {
  const [abertas, setAbertas] = useState({});
  const [todasPecas, setTodasPecas] = useState(false);
  const grupos = montarLinhas({ letras, steams, contas, buscando });
  const cab = montarCabecalhos({ letras, steams, contas });
  const estilo = { "--n": letras.length };
  const alternar = (k) => () => setAbertas({ ...abertas, [k]: !abertas[k] });

  return (
    <div className="ficha" style={estilo}>
      <div className="ficha-rolagem">
        <div className="ficha-linha ficha-cabecalho">
          <div className="ficha-rot" />
          {cab.map((h) => (
            <div key={h.letra} className={h.banida ? "conta-cartao banida" : "conta-cartao"}>
              <div className="cc-topo">
                <span className="lado">{h.letra}</span>
                <div className="cc-nome">
                  <b title={h.nick}>{h.nick}</b>
                  {h.nomeSteam && <small title="Nome que aparece abaixo do nick no EMAC (Steam)">{h.nomeSteam}</small>}
                </div>
                {h.banida && <span className="selo-banida">Banida</span>}
              </div>
              {(h.level !== "" || h.tipo) && <div className="cc-meta">{[h.level !== "" && `Level ${h.level}`, h.tipo].filter(Boolean).join(" · ")}</div>}
              <div className="cc-ids">
                {h.steam && <span><em>Steam</em><code>{h.steam}</code><CopiarMini texto={h.steam} /></span>}
                {h.gc && <span><em>GC</em><code>{h.gc}</code><CopiarMini texto={h.gc} /></span>}
              </div>
              <div className="cc-links">
                {aoReler && (
                  <button type="button" className="cc-reler" disabled={buscando} onClick={() => aoReler(h.letra)}
                          title="Lê só esta conta de novo, sem mexer nas outras">{buscando ? "Lendo..." : "Reler"}</button>
                )}
                {h.steam && <a href={emac(h.steam)} target="_blank" rel="noopener noreferrer">EMAC</a>}
                {h.steam && <a href={`https://steamcommunity.com/profiles/${h.steam}`} target="_blank" rel="noopener noreferrer" title="Conferir o nome da Steam">Steam</a>}
                {urlGc(h.gc) && <a href={urlGc(h.gc)} target="_blank" rel="noopener noreferrer">Perfil GC</a>}
                {urlAdminGc(h.gc) && <a href={urlAdminGc(h.gc)} target="_blank" rel="noopener noreferrer">Admin GC</a>}
              </div>
            </div>
          ))}
        </div>

        {grupos.map((g) => {
          const ocultas = g.linhas.filter((l) => l.oculta);
          const visiveis = g.linhas.filter((l) => !l.oculta || todasPecas);
          return (
            <section key={g.titulo} className="ficha-secao">
              <header>
                <h4>{g.titulo}</h4>
                {g.descricao && <span>{g.descricao}</span>}
                {ocultas.length > 0 && (
                  <button type="button" className="mini texto" onClick={() => setTodasPecas(!todasPecas)}>
                    {todasPecas ? "esconder peça por peça" : `ver peça por peça (${ocultas.length})`}
                  </button>
                )}
              </header>
              {visiveis.map((l) => <Linha key={l.rotulo} l={l} aberta={!!abertas[l.rotulo]} alternar={alternar(l.rotulo)} />)}
            </section>
          );
        })}
      </div>
      <p className="legenda-bate"><i />Verde: o mesmo valor aparece em mais de uma conta (valores de fábrica não contam). Clique numa linha com ▸ para ver todos os valores.</p>
    </div>
  );
}
