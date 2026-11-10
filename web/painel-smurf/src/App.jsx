import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { abrirSessao, buscar, cancelar, estado as lerEstado } from "./api.js";
import { agora, dataHora, emac, inicioDoDia } from "./formato.js";
import Detalhe from "./Detalhe.jsx";
import Comparar from "./Comparar.jsx";
import CampoData from "./CampoData.jsx";
import { ATALHOS, validarIntervalo } from "./datas.js";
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

function Steam({ steam }) {
  return (
    <span className="steam">
      <a href={emac(steam)} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}
         title="Abrir no EMAC">{steam}</a>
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
        <CampoData rotulo="De" valor={filtros.desde} aoMudar={(v) => setFiltros({ ...filtros, desde: v })} aoColarIntervalo={intervalo} />
        <CampoData rotulo="Até" valor={filtros.ate} aoMudar={(v) => setFiltros({ ...filtros, ate: v })} aoColarIntervalo={intervalo} />
        <label className="check"><input type="checkbox" checked={filtros.hwid} onChange={marcar("hwid")} />Mesmo HWID</label>
        <label className="check"><input type="checkbox" checked={filtros.ip} onChange={marcar("ip")} />Mesmo IP</label>
        <div className="espaco" />
        {buscando
          ? <button type="button" className="botao secundario" onClick={aoCancelar}>Cancelar</button>
          : <button type="submit" className="botao" disabled={invalido}>Buscar pares</button>}
      </div>
      <div className="filtros-atalhos">
        {ATALHOS.map((a) => (
          <button type="button" key={a.rotulo} className="atalho" onClick={() => { const [d, t] = a.faixa(new Date()); intervalo(d, t); }}>
            {a.rotulo}
          </button>
        ))}
        {aviso && <span className="erro-campo">{aviso}</span>}
      </div>
    </form>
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
      if (d.estado === "buscando") timer.current = setTimeout(atualizar, 1000);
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
    let lista = dados.pares || [];
    if (termo) lista = lista.filter((p) => p.steam_a.includes(termo) || p.steam_b.includes(termo));
    const { chave, desc } = ordem;
    return [...lista].sort((x, y) => {
      const a = x[chave], b = y[chave];
      const r = a === b ? 0 : a > b ? 1 : -1;
      return desc ? -r : r;
    });
  }, [dados.pares, busca, ordem]);

  const nav = useRef({});
  nav.current = { linhas, foco, escolhido, aba };
  useEffect(() => {
    const aoTecla = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (nav.current.aba !== "pares") return;
      const alvo = e.target;
      const tag = alvo?.tagName;
      const ehBusca = alvo?.classList?.contains("filtro-texto");
      if (["INPUT", "TEXTAREA", "SELECT"].includes(tag) && !ehBusca) return;
      const { linhas: ls, foco: f, escolhido: esc } = nav.current;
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
        if (p) { e.preventDefault(); setEscolhido(p); }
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
          <button className="botao secundario pequeno" onClick={() => window.location.reload()}>Recarregar</button>
        </div>
      </main>
    );
  }

  const buscando = dados.estado === "buscando";
  const compacto = !!escolhido;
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
        <span className="muted pequeno nota-topo">Horário de Brasília · só leitura</span>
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

      <div className={compacto ? "grade com-detalhe" : "grade"}>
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
                      onClick={() => { setFoco(chaveDe(p)); setEscolhido(p); }}>
                    <td><Steam steam={p.steam_a} /></td>
                    <td><Steam steam={p.steam_b} /></td>
                    <td className="num">{p.similaridade?.toFixed(6) ?? "—"}</td>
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
                 fechar={() => setEscolhido(null)} />
      </div>
      </div>
    </main>
  );
}
