import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { abrirSessao, buscar, cancelar, estado as lerEstado } from "./api.js";
import { agora, dataHora, emac, inicioDoDia } from "./formato.js";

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

function Detalhe({ par, fechar }) {
  if (!par) {
    return (
      <aside className="detalhe cartao vazio">
        <p>Clique num par para ver as duas contas aqui.</p>
      </aside>
    );
  }
  return (
    <aside className="detalhe cartao">
      <div className="detalhe-topo">
        <h2>Par #{par.id ?? "—"}</h2>
        <button className="mini" onClick={fechar} title="Fechar">✕</button>
      </div>
      <p className="muted">Similaridade {par.similaridade?.toFixed(6) ?? "—"} · criado em {dataHora(par.criado_em)}</p>
      <div className="contas">
        {[["A", par.steam_a, par.login_a], ["B", par.steam_b, par.login_b]].map(([lado, steam, login]) => (
          <div className="conta" key={lado}>
            <h3>Conta {lado}</h3>
            <Steam steam={steam} />
            <p className="muted">Último login: {dataHora(login)}</p>
            <a className="botao secundario pequeno" href={emac(steam)} target="_blank" rel="noopener noreferrer">
              Abrir no EMAC
            </a>
          </div>
        ))}
      </div>
      <p className="aviso">Em breve: GC, admin (já banido, observações, punições), card do Lobby, RUID e a decisão,
        tudo aqui. Punir continua sendo no app, com a confirmação de sempre.</p>
    </aside>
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
  const timer = useRef(null);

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
      setErro(r.erro === "sem_sessao" ? "Sessão expirada: abra o painel de novo pelo app." : r.erro || "Falhou.");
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

      <div className="grade">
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
                  <tr key={p.id ?? `${p.steam_a}-${p.steam_b}`}
                      className={escolhido && escolhido.id === p.id ? "ativa" : ""}
                      onClick={() => setEscolhido(p)}>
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
        <Detalhe par={escolhido} fechar={() => setEscolhido(null)} />
      </div>
    </main>
  );
}
