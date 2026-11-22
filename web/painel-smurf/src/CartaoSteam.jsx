import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { lerResumo } from "./api.js";

// Cartão que aparece com o mouse parado em cima da Steam, como o "Perfil" do EMAC: nick, nome, tipo de conta, conta e
// level da GC e último login. O app lê só a página do EMAC daquela conta (em segundo plano); o IP nunca vem.
// Guardado só na memória desta aba.
const ESPERA_MOUSE_MS = 300;
const INTERVALO_MS = 600;
const LIMITE_MS = 20000;
const conhecidos = new Map();

function Linha({ rotulo, valor }) {
  if (valor === undefined || valor === null || valor === "") return null;
  return <div className="cs-linha"><span>{rotulo}</span><b>{valor}</b></div>;
}

function Cartao({ steam, resumo, carregando, pos }) {
  const r = resumo || {};
  return (
    <div className={r.banido ? "cartao-steam banida" : "cartao-steam"} role="tooltip" style={{ top: pos.top, left: pos.left }}>
      <div className="cs-topo">
        <span className="cs-avatar">{(r.nick || "?").slice(0, 1).toUpperCase()}</span>
        <div className="cs-nome">
          <b>{r.nick || (carregando ? "Lendo no EMAC..." : "Conta")}</b>
          {r.nome_steam && <small>{r.nome_steam}</small>}
        </div>
      </div>
      <div className="cs-selos">
        {r.tipo_conta && <span className="cs-selo tipo">{r.tipo_conta}</span>}
        {r.banido === true && <span className="cs-selo ban">BANIDA</span>}
        {r.banido === false && <span className="cs-selo ok">Não banida</span>}
      </div>
      {r.banido === true && <p className="cs-ban">Conta banida{r.motivo_ban ? `: ${r.motivo_ban}` : ""}</p>}
      {carregando && !resumo && <p className="cs-aviso"><span className="girando" />Lendo a conta no EMAC...</p>}
      {r.indisponivel && <p className="cs-aviso">Não deu para ler agora. Passe o mouse de novo daqui a pouco.</p>}
      <div className="cs-linhas">
        <Linha rotulo="Steam" valor={steam} />
        <Linha rotulo="Conta GC" valor={r.gc_id} />
        <Linha rotulo="Level GC" valor={r.level} />
        <Linha rotulo="Conta Steam" valor={r.tempo_steam} />
        <Linha rotulo="Contas no EMAC" valor={r.n_contas} />
        <Linha rotulo="Último login" valor={r.ultimo_login} />
      </div>
    </div>
  );
}

export default function ComCartao({ steam, children }) {
  const alvo = useRef(null);
  const [aberto, setAberto] = useState(false);
  const [resumo, setResumo] = useState(() => conhecidos.get(steam) || null);
  const [carregando, setCarregando] = useState(false);
  const [pos, setPos] = useState({ top: 0, left: 0 });
  const timer = useRef(null);

  useEffect(() => {
    if (!aberto) return undefined;
    let vivo = true;
    let espera = null;
    const inicio = Date.now();
    const pedir = async () => {
      try {
        const r = await lerResumo(steam);
        if (!vivo) return;
        if (r.status === 200 && r.resumo) {
          if (!r.resumo.indisponivel) conhecidos.set(steam, r.resumo);
          setResumo(r.resumo); setCarregando(false); return;
        }
        if (r.status === 202 && Date.now() - inicio < LIMITE_MS) { espera = setTimeout(pedir, INTERVALO_MS); return; }
        setCarregando(false);
      } catch { if (vivo) setCarregando(false); }
    };
    if (!conhecidos.has(steam)) { setCarregando(true); pedir(); }
    return () => { vivo = false; clearTimeout(espera); };
  }, [aberto, steam]);

  const entrar = () => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      const r = alvo.current?.getBoundingClientRect();
      if (!r) return;
      const largura = 300;
      const left = Math.max(8, Math.min(window.innerWidth - largura - 8, r.left));
      const embaixo = r.bottom + 8;
      const top = embaixo + 300 > window.innerHeight ? Math.max(8, r.top - 308) : embaixo;
      setPos({ top, left });
      setAberto(true);
    }, ESPERA_MOUSE_MS);
  };
  const sair = () => { clearTimeout(timer.current); setAberto(false); };
  useEffect(() => () => clearTimeout(timer.current), []);

  return (
    <span ref={alvo} className="com-cartao" onMouseEnter={entrar} onMouseLeave={sair}>
      {children}
      {aberto && createPortal(<Cartao steam={steam} resumo={resumo || conhecidos.get(steam)} carregando={carregando} pos={pos} />,
                              document.body)}
    </span>
  );
}
