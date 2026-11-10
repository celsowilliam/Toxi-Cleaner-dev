import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { abrirSessao, buscar, cancelar, estado as lerEstado } from "./api.js";
import { agora, dataHora, emac, inicioDoDia } from "./formato.js";
import Detalhe from "./Detalhe.jsx";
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

function Filtros({ filtros, setFiltros, buscando, aoBuscar, aoCancelar }) {
  const mudar = (campo) => (e) =>
    setFiltros({ ...filtros, [campo]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  return (
    <form className="filtros cartao" onSubmit={(e) => { e.preventDefault(); aoBuscar(); }}>
      <label>De<input type="datetime-local" value={filtros.desde} onChange={mudar("desde")} required /></label>
      <label>Até<input type="datetime-local" value={filtros.ate} onChange={mudar("ate")} required /></label>
      <label className="check"><input type="checkbox" checked={filtros.hwid} onChange={mudar("hwid")} />Mesmo HWID</label>
      <label className="check"><input type="checkbox" checked={filtros.ip} onChange={mudar("ip")} />Mesmo IP</label>
      <div className="espaco" />
      {buscando
        ? <button type="button" className="botao secundario" onClick={aoCancelar}>Cancelar</button>
        : <button type="submit" className="botao">Buscar pares</button>}
    </form>
  );
}

export default function App() {
  const [sessao, setSessao] = useState("abrindo");
  const [filtros, setFiltros] = useState({ desde: inicioDoDia(-1), ate: agora(), hwid: true, ip: true });
  const [dados, setDados] = useState({ estado: "parado", mensagem: "", pares: [] });
  const [erro, setErro] = useState("");
  const [busca, setBusca] = useState("");
  const [ordem, setOrdem] = useState({ chave: "criado_em", desc: true });
  const [escolhido, setEscolhido] = useState(null);
  const [foco, setFoco] = useState(null);
  const timer = useRef(null);
  const semSessao = useCallback(() => setSessao("negada"), []);
  const { leitura, repetir } = usePar(escolhido, semSessao);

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
    });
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
  nav.current = { linhas, foco, escolhido };
  useEffect(() => {
    const aoTecla = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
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

  if (sessao === "negada") {
    return (
      <main className="centro">
        <div className="cartao">
          <h1>Painel fechado</h1>
          <p className="muted">Abra de novo pelo app: Garga → Painel de Smurf. Este endereço só vale para a janela aberta pelo app.</p>
        </div>
      </main>
    );
  }

  const buscando = dados.estado === "buscando";
  return (
    <main>
      <header className="topo">
        <div>
          <h1>Painel de Smurf</h1>
          <p className="muted">Pares de voz do EMAC por intervalo (criado em, horário de Brasília). Só leitura.</p>
        </div>
      </header>

      <Filtros filtros={filtros} setFiltros={setFiltros} buscando={buscando} aoBuscar={aoBuscar}
               aoCancelar={() => cancelar().then(atualizar)} />

      {(erro || dados.mensagem) && (
        <p className={erro || dados.estado === "erro" ? "status erro" : "status"}>
          {buscando && <span className="girando" />}
          {erro || dados.mensagem}
        </p>
      )}

      <div className={escolhido ? "grade com-detalhe" : "grade"}>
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
                  {COLUNAS.map((c) => (
                    <th key={c.chave}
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
                    <td><Selo sim={p.mesmo_hwid} /></td>
                    <td><Selo sim={p.mesmo_ip} /></td>
                    <td>{dataHora(p.criado_em)}</td>
                    <td>{dataHora(p.login_a)}</td>
                    <td>{dataHora(p.login_b)}</td>
                  </tr>
                ))}
                {!linhas.length && (
                  <tr><td colSpan={COLUNAS.length} className="vazio">
                    {buscando ? "Buscando..." : "Escolha o intervalo e clique em Buscar pares."}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
        <Detalhe par={escolhido} leitura={leitura} repetir={repetir} aoSemSessao={semSessao} fechar={() => setEscolhido(null)} />
      </div>
    </main>
  );
}
