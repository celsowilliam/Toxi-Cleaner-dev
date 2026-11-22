import React, { useEffect, useRef, useState } from "react";
import { ATALHOS, formatarBr, isoLocal, lerDataHora, lerIntervalo } from "./datas.js";

// Seletor de período: um botão que abre um calendário. Clicar num dia já vale aquele dia inteiro; o segundo clique estica
// até o outro dia. As horas ficam ao lado e atalhos prontos à esquerda. Digitar/colar um intervalo também funciona.
// Guarda para fora só o formato do servidor ('AAAA-MM-DDTHH:MM'), igual ao campo antigo.
const DIA_MS = 86400000;
const p2 = (n) => String(n).padStart(2, "0");
const chave = (d) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`;
const dia = (iso) => String(iso || "").slice(0, 10);
const hora = (iso, padrao) => (String(iso || "").length >= 16 ? String(iso).slice(11, 16) : padrao);
const ATALHOS_PERIODO = [...ATALHOS, { rotulo: "Últimos 7 dias", faixa: (n) => [isoLocal(new Date(n.getTime() - 7 * DIA_MS)), isoLocal(n)] }];

export default function SeletorPeriodo({ desde, ate, aoMudar }) {
  const [aberto, setAberto] = useState(false);
  const [inicio, setInicio] = useState(null);            // primeiro clique, esperando o segundo
  const [texto, setTexto] = useState("");
  const [cursor, setCursor] = useState(() => {
    const b = lerDataHora(desde) ? new Date(`${dia(desde)}T00:00`) : new Date();
    return new Date(b.getFullYear(), b.getMonth(), 1);
  });
  const raiz = useRef(null);

  useEffect(() => {
    if (!aberto) return undefined;
    const fora = (e) => { if (raiz.current && !raiz.current.contains(e.target)) setAberto(false); };
    const tecla = (e) => { if (e.key === "Escape") setAberto(false); };
    document.addEventListener("mousedown", fora);
    window.addEventListener("keydown", tecla);
    return () => { document.removeEventListener("mousedown", fora); window.removeEventListener("keydown", tecla); };
  }, [aberto]);

  const dDesde = dia(desde), dAte = dia(ate);
  const hIni = hora(desde, "00:00"), hFim = hora(ate, "23:59");
  const abrir = () => {
    if (!aberto && lerDataHora(desde)) { const b = new Date(`${dDesde}T00:00`); setCursor(new Date(b.getFullYear(), b.getMonth(), 1)); }
    setInicio(null); setTexto(""); setAberto(!aberto);
  };

  const clicarDia = (k) => {
    if (!inicio) { setInicio(k); aoMudar(`${k}T${hIni}`, `${k}T${hFim}`); return; }
    const [a, b] = k < inicio ? [k, inicio] : [inicio, k];
    setInicio(null);
    aoMudar(`${a}T${hIni}`, `${b}T${hFim}`);
  };

  const primeiro = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
  const nDias = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0).getDate();
  const celulas = [...Array(primeiro.getDay()).fill(null), ...Array.from({ length: nDias }, (_, i) => new Date(cursor.getFullYear(), cursor.getMonth(), i + 1))];
  const hoje = chave(new Date());
  const mesTxt = primeiro.toLocaleDateString("pt-BR", { month: "long", year: "numeric" }).replace(" de ", " de ");
  const mes = mesTxt.charAt(0).toUpperCase() + mesTxt.slice(1);

  const aplicarTexto = () => {
    const par = lerIntervalo(texto);
    if (par) { aoMudar(par[0], par[1]); setTexto(""); setInicio(null); }
  };
  const dias = lerDataHora(desde) && lerDataHora(ate) ? Math.max(1, Math.round((new Date(ate) - new Date(desde)) / DIA_MS)) : null;
  const textoRuim = texto.trim() && !lerIntervalo(texto);

  return (
    <div className="periodo-wrap" ref={raiz}>
      <span className="rotulo-periodo">Período</span>
      <button type="button" className="periodo" onClick={abrir} aria-haspopup="dialog" aria-expanded={aberto}>
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="3.5" y="5" width="17" height="15.5" rx="2.5" /><path d="M3.5 10h17M8 3v4M16 3v4" />
        </svg>
        <span className="periodo-texto">{formatarBr(desde) || "início"}<i>→</i>{formatarBr(ate) || "fim"}</span>
        {dias != null && <span className="periodo-dias">{dias} {dias === 1 ? "dia" : "dias"}</span>}
      </button>

      {aberto && (
        <div className="periodo-pop" role="dialog" aria-label="Escolher período">
          <div className="periodo-atalhos">
            {ATALHOS_PERIODO.map((a) => (
              <button type="button" key={a.rotulo} onClick={() => { const [d, t] = a.faixa(new Date()); aoMudar(d, t); setInicio(null); setAberto(false); }}>
                {a.rotulo}
              </button>
            ))}
          </div>
          <div className="periodo-cal">
            <div className="cal-topo">
              <button type="button" className="mini" onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1))} aria-label="Mês anterior">‹</button>
              <b>{mes}</b>
              <button type="button" className="mini" onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1))} aria-label="Próximo mês">›</button>
            </div>
            <div className="cal-grade">
              {["D", "S", "T", "Q", "Q", "S", "S"].map((s, i) => <span key={i} className="cal-sem">{s}</span>)}
              {celulas.map((d, i) => {
                if (!d) return <span key={`v${i}`} />;
                const k = chave(d);
                const dentro = dDesde && dAte && k >= dDesde && k <= dAte;
                const ponta = k === dDesde || k === dAte;
                return (
                  <button type="button" key={k} onClick={() => clicarDia(k)}
                          className={["cal-dia", dentro && "dentro", ponta && "ponta", k === hoje && "hoje", k === inicio && "esperando"].filter(Boolean).join(" ")}>
                    {d.getDate()}
                  </button>
                );
              })}
            </div>
            <p className="cal-dica">{inicio ? "Agora clique no último dia." : "Clique no primeiro dia e depois no último."}</p>
            <div className="cal-horas">
              <label>Das <input type="time" value={hIni} onChange={(e) => e.target.value && aoMudar(`${dDesde}T${e.target.value}`, ate)} /></label>
              <label>às <input type="time" value={hFim} onChange={(e) => e.target.value && aoMudar(desde, `${dAte}T${e.target.value}`)} /></label>
            </div>
            <input className={textoRuim ? "cal-texto invalida" : "cal-texto"} value={texto} placeholder="ou cole: 18/09/2026 00:00 até 19/09/2026 10:58"
                   onChange={(e) => setTexto(e.target.value)} onBlur={aplicarTexto}
                   onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); aplicarTexto(); } }}
                   onPaste={(e) => { const par = lerIntervalo(e.clipboardData?.getData("text")); if (par) { e.preventDefault(); aoMudar(par[0], par[1]); } }} />
            <div className="cal-rodape"><button type="button" className="botao pequeno" onClick={() => setAberto(false)}>Pronto</button></div>
          </div>
        </div>
      )}
    </div>
  );
}
