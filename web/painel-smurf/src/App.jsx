import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { abrirSessao, buscar, cancelar, estado as lerEstado, marcarVisto, pedirLink, preler } from "./api.js";
import ComCartao from "./CartaoSteam.jsx";
import { agora, dataHora, emac, inicioDoDia } from "./formato.js";
import Detalhe from "./Detalhe.jsx";
import Comparar from "./Comparar.jsx";
import SeletorPeriodo from "./SeletorPeriodo.jsx";
import { useNick } from "./nicks.js";
import { validarIntervalo } from "./datas.js";
import { guardar, lerGuardado } from "./guardado.js";
import { usePar } from "./usePar.js";

const chaveDe = (p) => String(p.id ?? `${p.steam_a}-${p.steam_b}`);

const COLUNAS = [
  { chave: "steam_a", rotulo: "Steam A" },
  { chave: "steam_b", rotulo: "Steam B" },
  { chave: "similaridade", rotulo: "Similaridade" },
  { chave: "mesmo_hwid", rotulo: "HWID" },
  { chave: "mesmo_ip", rotulo: "IP" },
  { chave: "criado_em", rotulo: "Criado em" },
  { chave: "login_a", rotulo: "Login A" },
  { chave: "login_b", rotulo: "Login B" },
];

// Com o quadro aberto a tabela encolhe: menos colunas, HWID/IP viram duas marcas pequenas e a data fica curta.
const COLUNAS_COMPACTAS = [
  { chave: "steam_a", rotulo: "Steam A" },
  { chave: "steam_b", rotulo: "Steam B" },
  { chave: "similaridade", rotulo: "Similaridade" },
  { chave: "mesmo_hwid", rotulo: "H · IP", titulo: "Mesmo HWID · mesmo IP" },
  { chave: "criado_em", rotulo: "Criado em" },
];

const curta = (iso) => {
  const t = dataHora(iso);
  return t === "—" ? t : `${t.slice(0, 5)} ${t.slice(11)}`;
};

function Copiar({ texto }) {
  const [ok, setOk] = useState(false);
  return (
    <button
      className="mini"
      title="Copiar"
      onClick={(e) => {
        e.stopPropagation();
        navigator.clipboard?.writeText(texto).then(() => {
          setOk(true);
          setTimeout(() => setOk(false), 1200);
        });
      }}
    >
      {ok ? "✓" : "⧉"}
    </button>
  );
}

function Steam({ steam, visto, aoVer }) {
  const nick = useNick(steam);       // nick da GC, assim que a conta foi lida nesta sessão
  return (
    <span className={visto ? "steam visto" : "steam"}>
      <span className="steam-ident">
        {nick && <b className="nick-gc" title="Nick na GC">{nick}</b>}
        <ComCartao steam={steam}>
          <a href={emac(steam)} target="_blank" rel="noopener noreferrer"
             onClick={(e) => { e.stopPropagation(); aoVer?.(steam); }}>{steam}</a>
        </ComCartao>
      </span>
      <Copiar texto={steam} />
    </span>
  );
}

function Selo({ sim }) {
  return <span className={sim ? "selo sim" : "selo nao"}>{sim ? "Sim" : "Não"}</span>;
}

function Sinais({ p }) {
  return (
    <span className="sinais-mini">
      <span className={p.mesmo_hwid ? "marca sim" : "marca"} title={p.mesmo_hwid ? "Mesmo HWID" : "HWID diferente"}>H</span>
      <span className={p.mesmo_ip ? "marca sim" : "marca"} title={p.mesmo_ip ? "Mesmo IP" : "IP diferente"}>IP</span>
    </span>
  );
}

function Filtros({ filtros, setFiltros, buscando, aoBuscar, aoCancelar }) {
  const aviso = validarIntervalo(filtros.desde, filtros.ate);
  const invalido = !filtros.desde || !filtros.ate || !!aviso;
  const intervalo = (desde, ate) => setFiltros({ ...filtros, desde, ate });
  const marcar = (campo) => (e) => setFiltros({ ...filtros, [campo]: e.target.checked });
  return (
    <form className="filtros cartao" onSubmit={(e) => { e.preventDefault(); if (!invalido && !buscando) aoBuscar(); }}>
      <div className="filtros-linha">
        <SeletorPeriodo desde={filtros.desde} ate={filtros.ate} aoMudar={intervalo} />
        <label className="check"><input type="checkbox" checked={filtros.hwid} onChange={marcar("hwid")} />Mesmo HWID</label>
        <label className="check"><input type="checkbox" checked={filtros.ip} onChange={marcar("ip")} />Mesmo IP</label>
        <div className="espaco" />
        {buscando
          ? <button type="button" className="botao secundario" onClick={aoCancelar}>Cancelar</button>
          : <button type="submit" className="botao" disabled={invalido}>Buscar pares</button>}
      </div>
      {aviso && <div className="filtros-atalhos"><span className="erro-campo">{aviso}</span></div>}
    </form>
  );
}

// "Outro navegador": copia um link de uso único (vale 2 min) para colar em outro navegador
function OutroNavegador({ aoSemSessao }) {
  const [msg, setMsg] = useState("");
  const copiar = async () => {
    try {
      const r = await pedirLink();
      if (!r.ok || !r.link) { setMsg("Não deu para gerar o link."); return; }
      try { await navigator.clipboard.writeText(r.link); setMsg("Link copiado: cole em outro navegador em até 2 min (vale 1 vez)."); }
      catch { window.prompt("Copie o link (vale 1 vez, por 2 min):", r.link); setMsg(""); }
    } catch (e) { if (e.message === "sem_sessao") aoSemSessao(); else setMsg("Não deu para gerar o link."); }
    setTimeout(() => setMsg(""), 8000);
  };
  return (
    <span className="outro-nav">
      <button className="botao secundario pequeno" onClick={copiar} title="Copia um link para abrir o Painel em outro navegador">Abrir em outro navegador</button>
      {msg && <span className="muted pequeno">{msg}</span>}
    </span>
  );
}

// Aviso da marcação "É smurf? Sim/Não" no EMAC depois do veredito (a mais recente; some sozinho quando deu certo)
function Marcacoes({ lista }) {
  const ultima = (lista || [])[(lista || []).length - 1];
  const [escondida, setEscondida] = useState(null);
  const chave = ultima ? `${ultima.id}-${ultima.estado}` : "";
  useEffect(() => {
    if (ultima?.estado !== "ok") return undefined;
    const t = setTimeout(() => setEscondida(chave), 6000);
    return () => clearTimeout(t);
  }, [chave]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (!ultima || escondida === chave) return null;
  const classe = ultima.estado === "falhou" ? "status erro" : "status";
  return (
    <p className={`${classe} marcacao`}>
      {ultima.estado === "marcando" && <span className="girando" />}
      {ultima.estado === "ok" && <span className="ok-marca">✓</span>}
      Par nº {ultima.id}: {ultima.mensagem}
      {ultima.estado === "falhou" && <a href="https://ac.gcsys.ws/panel/smurfs" target="_blank" rel="noopener noreferrer">Abrir o EMAC</a>}
      <button className="mini" onClick={() => setEscondida(chave)} title="Fechar">✕</button>
    </p>
  );
}

export default function App() {
  const [sessao, setSessao] = useState("abrindo");
  // Só datas/filtros e a aba sobrevivem ao F5 (nunca dados de contas): ver guardado.js
  const [filtros, setFiltros] = useState(() => {
    const g = lerGuardado();
    return { desde: g.desde ?? inicioDoDia(-1), ate: g.ate ?? agora(), hwid: g.hwid ?? true, ip: g.ip ?? true };
  });
  const [dados, setDados] = useState({ estado: "parado", mensagem: "", pares: [] });
  const [erro, setErro] = useState("");
  const [busca, setBusca] = useState("");
  const [ordem, setOrdem] = useState({ chave: "criado_em", desc: true });
  const [escolhido, setEscolhido] = useState(null);
  const [foco, setFoco] = useState(null);
  // Com um par aberto o quadro ocupa a tela; a lista vira uma gaveta que abre por cima (☰ Pares)
  const [listaAberta, setListaAberta] = useState(false);
  // Só em memória: Steam já vistas (pinta de outra cor) e pares com veredito (somem na hora; o app confirma depois)
  const [vistosLocal, setVistosLocal] = useState(() => new Set());
  const [decididosLocal, setDecididosLocal] = useState(() => new Set());
  const timer = useRef(null);
  const semSessao = useCallback(() => setSessao("negada"), []);
  const [aba, setAba] = useState(() => lerGuardado().aba ?? "pares");
  useEffect(() => { guardar({ filtros, aba }); }, [filtros, aba]);
  // Só em memória (nada em localStorage/cookie): as entradas do Comparar contas (2 a 6) e a comparação aberta lá
  const [entradas, setEntradas] = useState(["", ""]);
  const [comparado, setComparado] = useState(null);
  // Só a aba aberta lê: o app tem uma leitura por vez, e duas abas lendo juntas dariam 409
  const { leitura, repetir } = usePar(aba === "pares" ? escolhido : null, semSessao);
  // "Comparar" numa conta ligada: acrescenta ela às contas do quadro (no máximo 6) e já lê
  const abrirComparar = useCallback((entradaLigada, doQuadro) => {
    const lista = [...doQuadro, entradaLigada].slice(0, 6);
    setEntradas(lista);
    setComparado({ entradas: lista });
    setAba("comparar");
  }, []);

  const atualizar = useCallback(async () => {
    try {
      const d = await lerEstado();
      setDados(d);
      clearTimeout(timer.current);
      const marcando = (d.marcacoes || []).some((m) => m.estado === "marcando");
      if (d.estado === "buscando" || marcando) timer.current = setTimeout(atualizar, marcando ? 1500 : 1000);
    } catch (e) {
      if (e.message === "sem_sessao") setSessao("negada");
    }
  }, []);

  useEffect(() => {
    abrirSessao().then((ok) => {
      setSessao(ok ? "ok" : "negada");
      if (ok) atualizar();
    }).catch(() => setSessao("negada"));
    return () => clearTimeout(timer.current);
  }, [atualizar]);

  const aoBuscar = async () => {
    setErro("");
    setEscolhido(null);
    const r = await buscar(filtros);
    if (!r.ok) {
      setErro(r.erro === "sem_sessao" ? "Sessão expirada: abra o painel de novo pelo app." : r.mensagem || r.erro || "Falhou.");
      return;
    }
    clearTimeout(timer.current);
    atualizar();
  };

  const linhas = useMemo(() => {
    const termo = busca.trim();
    let lista = (dados.pares || []).filter((p) => !decididosLocal.has(chaveDe(p)));
    if (termo) lista = lista.filter((p) => p.steam_a.includes(termo) || p.steam_b.includes(termo));
    const { chave, desc } = ordem;
    return [...lista].sort((x, y) => {
      const a = x[chave], b = y[chave];
      const r = a === b ? 0 : a > b ? 1 : -1;
      return desc ? -r : r;
    });
  }, [dados.pares, busca, ordem, decididosLocal]);

  const vistos = useMemo(() => new Set([...(dados.vistos || []), ...vistosLocal]), [dados.vistos, vistosLocal]);
  const verSteam = useCallback((steam) => {
    setVistosLocal((v) => new Set(v).add(steam));
    marcarVisto(steam);
  }, []);
  const abrirPar = useCallback((p) => {
    setFoco(chaveDe(p)); setEscolhido(p);
    setVistosLocal((v) => new Set(v).add(p.steam_a).add(p.steam_b));
  }, []);

  // pré-leitura: com o par aberto já lido, o app lê os 2 próximos em segundo plano (a seta abre na hora)
  const preLido = useRef("");
  useEffect(() => {
    if (aba !== "pares" || !escolhido || leitura?.estado !== "pronto") return;
    const i = linhas.findIndex((p) => chaveDe(p) === chaveDe(escolhido));
    const proximos = i >= 0 ? linhas.slice(i + 1, i + 3) : [];
    const chave = proximos.map(chaveDe).join(",");
    if (!proximos.length || preLido.current === chave) return;
    preLido.current = chave;
    preler(proximos);
  }, [aba, escolhido, leitura?.estado, linhas]);

  // veredito dado (punido ou não punido): o par some e o próximo abre
  const aoDecidido = useCallback((par) => {
    const k = chaveDe(par);
    const ls = nav.current.linhas;
    const i = ls.findIndex((p) => chaveDe(p) === k);
    const prox = ls[i + 1] || ls[i - 1] || null;
    setDecididosLocal((d) => new Set(d).add(k));
    if (prox && chaveDe(prox) !== k) { setFoco(chaveDe(prox)); setEscolhido(prox); setVistosLocal((v) => new Set(v).add(prox.steam_a).add(prox.steam_b)); }
    else setEscolhido(null);
    setTimeout(atualizar, 400);
  }, [atualizar]);

  const nav = useRef({});
  nav.current = { linhas, foco, escolhido, aba, listaAberta, abrirPar };
  useEffect(() => {
    const aoTecla = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (document.querySelector('[role="dialog"]')) return;   // pop-up aberto (punição): o teclado é dele, a lista de trás não mexe
      if (nav.current.aba !== "pares") return;
      const alvo = e.target;
      const tag = alvo?.tagName;
      const ehBusca = alvo?.classList?.contains("filtro-texto");
      if (["INPUT", "TEXTAREA", "SELECT"].includes(tag) && !ehBusca) return;
      const { linhas: ls, foco: f, escolhido: esc, listaAberta: gaveta } = nav.current;
      if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && esc && !ehBusca) {
        // ← → trocam de par com o quadro aberto (sem precisar da lista)
        const i = ls.findIndex((p) => chaveDe(p) === chaveDe(esc));
        const prox = ls[i + (e.key === "ArrowRight" ? 1 : -1)];
        if (i >= 0 && prox) { e.preventDefault(); nav.current.abrirPar(prox); }
        return;
      }
      if (e.key === "Escape" && gaveta) { setListaAberta(false); return; }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!ls.length) return;
        e.preventDefault();
        const atual = ls.findIndex((p) => chaveDe(p) === f);
        const prox = atual < 0 ? 0 : Math.min(ls.length - 1, Math.max(0, atual + (e.key === "ArrowDown" ? 1 : -1)));
        const k = chaveDe(ls[prox]);
        setFoco(k);
        requestAnimationFrame(() => document.querySelector(`tr[data-k="${CSS.escape(k)}"]`)?.scrollIntoView({ block: "nearest" }));
      } else if (e.key === "Enter") {
        if (["BUTTON", "A"].includes(tag)) return;
        const p = ls.find((x) => chaveDe(x) === f);
        if (p) { e.preventDefault(); nav.current.abrirPar(p); setListaAberta(false); }
      } else if (e.key === "Escape" && esc) {
        setEscolhido(null);
      }
    };
    window.addEventListener("keydown", aoTecla);
    return () => window.removeEventListener("keydown", aoTecla);
  }, []);

  if (sessao === "abrindo") {
    return (
      <main className="centro">
        <div className="cartao"><p className="status"><span className="girando" />Abrindo o painel...</p></div>
      </main>
    );
  }
  if (sessao === "negada") {
    return (
      <main className="centro">
        <div className="cartao">
          <h1>Painel fechado</h1>
          <p className="muted">Abra pelo app: Garga → Painel de Smurf. Depois, F5 e outras abas funcionam.</p>
          <p className="muted pequeno">Outro navegador: copiar a URL não basta. No Painel já aberto, clique em
            <b> Abrir em outro navegador</b> e cole aqui o link copiado.</p>
          <button className="botao secundario pequeno" onClick={() => window.location.reload()}>Recarregar</button>
        </div>
      </main>
    );
  }

  const buscando = dados.estado === "buscando";
  const compacto = !!escolhido;
  // navegação do quadro em tela cheia: ‹ anterior · n de N · próximo › e o botão que abre a lista
  const iEscolhido = escolhido ? linhas.findIndex((p) => chaveDe(p) === chaveDe(escolhido)) : -1;
  const irPara = abrirPar;
  const navPar = escolhido ? {
    indice: Math.max(0, iEscolhido), total: linhas.length,
    anterior: iEscolhido > 0 ? () => irPara(linhas[iEscolhido - 1]) : null,
    proximo: iEscolhido >= 0 && iEscolhido < linhas.length - 1 ? () => irPara(linhas[iEscolhido + 1]) : null,
    abrirLista: () => setListaAberta(true),
  } : null;
  const colunas = compacto ? COLUNAS_COMPACTAS : COLUNAS;
  return (
    <main>
      <header className="topo">
        <h1>Painel de Smurf</h1>
        <nav className="abas" role="tablist">
          <button role="tab" aria-selected={aba === "pares"} className={aba === "pares" ? "aba ativa" : "aba"}
                  onClick={() => setAba("pares")}>Pares de voz</button>
          <button role="tab" aria-selected={aba === "comparar"} className={aba === "comparar" ? "aba ativa" : "aba"}
                  onClick={() => setAba("comparar")}>Comparar contas</button>
        </nav>
        <span className="nota-topo"><OutroNavegador aoSemSessao={semSessao} /> <span className="muted pequeno">Horário de Brasília</span></span>
      </header>

      {aba === "comparar" && (
        <Comparar entradas={entradas} setEntradas={setEntradas} comparado={comparado} setComparado={setComparado}
                  aoSemSessao={semSessao} aoComparar={abrirComparar} />
      )}

      <div hidden={aba !== "pares"}>
      <Filtros filtros={filtros} setFiltros={setFiltros} buscando={buscando} aoBuscar={aoBuscar}
               aoCancelar={() => cancelar().then(atualizar)} />

      {(erro || dados.mensagem) && (
        <p className={erro || dados.estado === "erro" ? "status erro" : "status"}>
          {buscando && <span className="girando" />}
          {erro || dados.mensagem}
        </p>
      )}

      <Marcacoes lista={dados.marcacoes} />

      {compacto && listaAberta && <div className="gaveta-fundo" onClick={() => setListaAberta(false)} />}
      <div className={compacto ? `grade foco${listaAberta ? " gaveta-aberta" : ""}` : "grade"}>
        <section className="cartao tabela-cartao">
          <div className="tabela-topo">
            <strong>{linhas.length} pares</strong>
            <input className="filtro-texto" placeholder="Procurar Steam..." value={busca}
                   onChange={(e) => setBusca(e.target.value)} />
          </div>
          <div className="rolagem">
            <table>
              <thead>
                <tr>
                  {colunas.map((c) => (
                    <th key={c.chave} title={c.titulo}
                        onClick={() => setOrdem({ chave: c.chave, desc: ordem.chave === c.chave ? !ordem.desc : true })}>
                      {c.rotulo}{ordem.chave === c.chave ? (ordem.desc ? " ▾" : " ▴") : ""}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {linhas.map((p) => (
                  <tr key={chaveDe(p)} data-k={chaveDe(p)}
                      className={[escolhido && chaveDe(escolhido) === chaveDe(p) ? "ativa" : "", foco === chaveDe(p) ? "foco" : ""].join(" ").trim()}
                      onClick={() => { abrirPar(p); setListaAberta(false); }}>
                    <td><Steam steam={p.steam_a} visto={vistos.has(p.steam_a)} aoVer={verSteam} /></td>
                    <td><Steam steam={p.steam_b} visto={vistos.has(p.steam_b)} aoVer={verSteam} /></td>
                    <td className="num" title={p.similaridade?.toFixed(6)}>
                      {p.similaridade == null ? "—" : (
                        <span className="sim"><span className="barra"><i style={{ width: `${Math.min(100, Math.max(2, p.similaridade * 100))}%` }} /></span>{p.similaridade.toFixed(3)}</span>
                      )}
                    </td>
                    {compacto ? (
                      <>
                        <td><Sinais p={p} /></td>
                        <td>{curta(p.criado_em)}</td>
                      </>
                    ) : (
                      <>
                        <td><Selo sim={p.mesmo_hwid} /></td>
                        <td><Selo sim={p.mesmo_ip} /></td>
                        <td>{dataHora(p.criado_em)}</td>
                        <td>{dataHora(p.login_a)}</td>
                        <td>{dataHora(p.login_b)}</td>
                      </>
                    )}
                  </tr>
                ))}
                {!linhas.length && (
                  <tr><td colSpan={colunas.length} className="vazio">
                    {buscando ? "Buscando..." : "Escolha o intervalo e clique em Buscar pares."}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
        <Detalhe par={escolhido} leitura={leitura} repetir={repetir} aoSemSessao={semSessao} aoComparar={abrirComparar}
                 fechar={() => { setEscolhido(null); setListaAberta(false); }} nav={navPar} aoDecidido={aoDecidido} />
      </div>
      </div>
    </main>
  );
}
