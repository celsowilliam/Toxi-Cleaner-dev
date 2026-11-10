import React, { useMemo, useState } from "react";
import Cruzamento from "./Cruzamento.jsx";
import { dataHora, emac, mesCurto, quando, rotuloCampo, urlAdminGc, urlGc, valorTexto } from "./formato.js";

const LETRAS = ["A", "B", "C", "D", "E", "F"];

// Grupos de contas com o MESMO RUID, entre quaisquer contas: [["A", "C"], ...]
function gruposRuid(letras, contas) {
  const por = new Map();
  for (const L of letras) {
    const r = contas?.[L]?.emac?.system_uuid;
    if (!r) continue;
    const k = String(r).trim().toLowerCase();
    por.set(k, [...(por.get(k) || []), L]);
  }
  return [...por.values()].filter((g) => g.length > 1);
}

function Copiar({ texto }) {
  const [ok, setOk] = useState(false);
  return (
    <button className="mini" title="Copiar" onClick={() => {
      navigator.clipboard?.writeText(String(texto)).then(() => { setOk(true); setTimeout(() => setOk(false), 1200); });
    }}>{ok ? "✓" : "⧉"}</button>
  );
}

function Link({ href, children, vazio }) {
  if (!href) return <span className="link-off" title={vazio}>{children}</span>;
  return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
}

// Bloco da conta: carregando (valor ainda não chegou), não deu para ler (null) ou o conteúdo.
function Bloco({ titulo, valor, buscando, falhou, children }) {
  let corpo;
  if (valor === undefined && buscando && !falhou) corpo = <div className="esq"><span /><span /><span /></div>;
  else if (valor == null || falhou) corpo = <p className="sem-leitura">Não deu para ler este bloco.</p>;
  else corpo = children(valor);
  return (
    <section className="bloco">
      <h4>{titulo}</h4>
      {corpo}
    </section>
  );
}

function Linha({ rotulo, children, destaque }) {
  return (
    <div className={destaque ? "linha destaque" : "linha"}>
      <dt>{rotulo}</dt>
      <dd>{children}</dd>
    </div>
  );
}

// Steam64 ou ID da GC do item da lista de contas ligadas; sem nenhum dos dois, não dá para comparar.
const entradaDe = (c) => {
  const s = typeof c === "object" && c ? c.steam : c;
  if (/^\d{17}$/.test(String(s ?? ""))) return String(s);
  const g = typeof c === "object" && c ? c.gc_id : null;
  return /^\d+$/.test(String(g ?? "")) ? String(g) : null;
};

function ContasLigadas({ n, lista, comparar, excluir }) {
  const [aberto, setAberto] = useState(false);
  const itens = Array.isArray(lista) ? lista : [];
  const texto = (c) => (typeof c === "object" && c ? [c.conta ?? c.nick, c.steam, c.gc_id].filter(Boolean).join(" · ") : String(c));
  return (
    <>
      {n ?? itens.length}
      {itens.length > 0 && (
        <button className="mini texto" onClick={() => setAberto(!aberto)}>{aberto ? "ocultar" : "ver"}</button>
      )}
      {aberto && <ul className="simples">{itens.map((c, i) => {
        const entrada = comparar && !excluir?.includes(entradaDe(c)) ? entradaDe(c) : null;
        return (
          <li key={i}>{texto(c)}
            {entrada && <button className="mini texto" onClick={() => comparar(entrada)} title="Acrescentar esta conta à comparação">Comparar</button>}
          </li>
        );
      })}</ul>}
    </>
  );
}

function Emac({ e, igual, iguais, comparar, excluir }) {
  return (
    <dl>
      <Linha rotulo="GC ID">{e.gc_id ?? "—"}{e.gc_id != null && <Copiar texto={e.gc_id} />}</Linha>
      <Linha rotulo="Nick">{e.nick ?? "—"}</Linha>
      <Linha rotulo="Level">{e.level ?? "—"}</Linha>
      <Linha rotulo="Tipo de conta">{e.tipo_conta ?? "—"}</Linha>
      <Linha rotulo="Último login">{quando(e.ultimo_login)}</Linha>
      <Linha rotulo="Contas"><ContasLigadas n={e.n_contas} lista={e.contas} comparar={comparar} excluir={excluir} /></Linha>
      <Linha rotulo="HWIDs">{e.n_hwids ?? "—"}</Linha>
      <Linha rotulo="IPs">{e.n_ips ?? "—"}</Linha>
      <Linha rotulo="RUID" destaque={igual}>
        {e.system_uuid ? <><code>{e.system_uuid}</code><Copiar texto={e.system_uuid} /></> : "—"}
        {iguais?.length > 0 && <span className="etiqueta bate" title="Mesmo RUID que estas contas">= {iguais.join(", ")}</span>}
        
      </Linha>
    </dl>
  );
}

function Lobby({ p, lidoEm }) {
  const hora = typeof lidoEm === "string" && /^\d{2}:\d{2}:\d{2}$/.test(lidoEm) ? ` (lido às ${lidoEm})` : "";
  const n = (v) => (v == null ? "—" : v);
  return (
    <>
      <div className="numeros">
        <div><b>{n(p.lobby_partidas)}</b><span>Partidas</span></div>
        <div><b>{n(p.vitorias)}</b><span>Vitórias</span></div>
        <div><b>{n(p.derrotas)}</b><span>Derrotas</span></div>
      </div>
      {p.em_partida === true && <p className="em-partida">Em partida agora{hora}</p>}
      {p.em_partida === false && <p className="em-partida fora">Sem partida ao vivo segundo a GC{hora}</p>}
      {p.em_partida !== true && p.em_partida !== false && <p className="em-partida nv">Em partida: não verificado</p>}
    </>
  );
}

function Meses({ porMes, meses, maximo }) {
  if (!meses.length) return <p className="sem-leitura">Sem partidas registradas.</p>;
  return (
    <div className="meses">
      {meses.map((m) => {
        const v = porMes?.[m] ?? 0;
        return (
          <div className="mes" key={m} title={`${m}: ${v}`}>
            <span className="mes-nome">{mesCurto(m)}</span>
            <span className="barra"><i style={{ width: `${maximo ? Math.max(v ? 3 : 0, (v / maximo) * 100) : 0}%` }} /></span>
            <span className="mes-n">{v}</span>
          </div>
        );
      })}
    </div>
  );
}

// Lista compacta: mostra poucas linhas de resumo; cada uma abre os detalhes; "ver todas" abre o resto.
function ListaCompacta({ itens, resumo, detalhes, vazio, limite = 3 }) {
  const [todas, setTodas] = useState(false);
  const [abertos, setAbertos] = useState({});
  if (!itens.length) return <p className="sem-leitura">{vazio}</p>;
  const mostrados = todas ? itens : itens.slice(0, limite);
  return (
    <div className="compacta">
      {mostrados.map((it, i) => (
        <div className="item" key={i}>
          <button className="item-topo" aria-expanded={!!abertos[i]} onClick={() => setAbertos({ ...abertos, [i]: !abertos[i] })}>
            <span className="seta">{abertos[i] ? "▾" : "▸"}</span>
            <span className="resumo">{resumo(it)}</span>
          </button>
          {abertos[i] && <div className="item-corpo">{detalhes(it)}</div>}
        </div>
      ))}
      {itens.length > limite && (
        <button className="mini texto" onClick={() => setTodas(!todas)}>{todas ? "mostrar menos" : `ver todas (${itens.length})`}</button>
      )}
    </div>
  );
}

const resumoPunicao = (p) =>
  Object.values(p || {}).filter((v) => v !== null && v !== undefined && v !== "" && typeof v !== "object")
    .slice(0, 4).map(valorTexto).join(" · ") || "—";

function Admin({ a, meses, maximo }) {
  const obs = Array.isArray(a.observacoes) ? a.observacoes : [];
  const pun = Array.isArray(a.punicoes) ? a.punicoes : [];
  return (
    <>
      <h5>Partidas por mês</h5>
      <Meses porMes={a.partidas_por_mes} meses={meses} maximo={maximo} />
      <h5>Punições ({pun.length})</h5>
      <ListaCompacta itens={pun} vazio="Nenhuma punição." resumo={resumoPunicao}
        detalhes={(p) => (
          <dl>{Object.entries(p).map(([k, v]) => <Linha key={k} rotulo={rotuloCampo(k)}>{valorTexto(v)}</Linha>)}</dl>
        )} />
      <h5>Observações ({obs.length})</h5>
      <ListaCompacta itens={obs} vazio="Nenhuma observação."
        resumo={(o) => <>{o.data ? <em>{quando(o.data)}</em> : null} {o.texto}</>}
        detalhes={(o) => <p className="texto-cheio">{o.texto}{o.data ? <small>{quando(o.data)}</small> : null}</p>} />
    </>
  );
}

function Conta({ lado, steam, steamsQuadro, conta, buscando, igualRuid, iguais, meses, maximo, loginEmTabela, reservaBanner, aoComparar }) {
  const e = conta?.emac;
  const banido = conta?.admin?.banido === true;
  const falhas = Array.isArray(conta?.falhas) ? conta.falhas : [];
  return (
    <article className={banido ? "conta-quadro banida" : "conta-quadro"}>
      {!banido && reservaBanner && <div className="banido-vazio" />}
      {banido && (
        <div className="banido">
          <strong>JÁ BANIDO</strong>
          {conta.admin.motivo_ban && <span>{conta.admin.motivo_ban}</span>}
        </div>
      )}
      <header>
        <span className="lado">{lado}</span>
        <div className="id">
          <div className="steam-linha">
            <b>{e?.nick ?? "Conta " + lado}</b>
            {e?.level != null && <span className="etiqueta">lvl {e.level}</span>}
          </div>
          <div className="muted pequeno">{steam ?? "achando a conta..."}{steam && <Copiar texto={steam} />}{loginEmTabela ? ` · login ${dataHora(loginEmTabela)}` : ""}</div>
        </div>
      </header>
      <nav className="links">
        <Link href={steam ? emac(steam) : null} vazio="Conta ainda não encontrada">EMAC</Link>
        <Link href={urlGc(e?.gc_id)} vazio="Sem GC ID: o EMAC não foi lido">Perfil GC</Link>
        <Link href={urlAdminGc(e?.gc_id)} vazio="Sem GC ID: o EMAC não foi lido">Admin GC</Link>
      </nav>

      <Bloco titulo="EMAC" valor={conta?.emac} buscando={buscando} falhou={falhas.includes("emac")}>{(v) => <Emac e={v} igual={igualRuid} iguais={iguais} excluir={steamsQuadro}
        comparar={aoComparar ? (entrada) => aoComparar(entrada, steamsQuadro) : null} />}</Bloco>
      <Bloco titulo="Lobby" valor={conta?.perfil_publico} buscando={buscando} falhou={falhas.includes("perfil_publico")}>{(v) => <Lobby p={v} lidoEm={conta?.lido_em} />}</Bloco>
      {conta?.admin == null || falhas.includes("admin")
        ? <Bloco titulo="Admin GC" valor={conta?.admin} buscando={buscando} falhou={falhas.includes("admin")}>{() => null}</Bloco>
        : <section className="bloco"><h4>Admin GC</h4><Admin a={conta.admin} meses={meses} maximo={maximo} /></section>}
    </article>
  );
}

export default function Detalhe({ par, leitura, repetir, fechar, aoSemSessao, aoComparar }) {
  const contas = leitura?.contas || {};
  const buscando = leitura?.estado === "buscando";
  // Par da lista: sempre A e B. Comparar contas: de 2 a 6, na ordem das entradas.
  const letras = par?.comparar ? LETRAS.slice(0, par.entradas.length) : ["A", "B"];
  const steams = par?.comparar ? letras.map((_, i) => par.steams?.[i] ?? null) : [par?.steam_a ?? null, par?.steam_b ?? null];
  const grupos = useMemo(() => gruposRuid(letras, leitura?.contas), [letras.length, leitura?.contas]);   // eslint-disable-line react-hooks/exhaustive-deps
  // hora real da leitura, vinda do servidor (a mais antiga entre as contas); sem ela, a hora em que a página recebeu
  const horas = letras.map((L) => contas[L]?.lido_em).filter((h) => typeof h === "string" && /^\d{2}:\d{2}:\d{2}$/.test(h)).sort();
  const lidoAs = horas[0] || leitura?.lidoEm?.toLocaleTimeString("pt-BR");
  const algumBanido = letras.some((L) => contas[L]?.admin?.banido === true);

  const { meses, maximo } = useMemo(() => {
    const todos = new Set();
    let max = 0;
    for (const L of letras) {
      const pm = leitura?.contas?.[L]?.admin?.partidas_por_mes;
      if (pm) for (const [m, v] of Object.entries(pm)) { todos.add(m); max = Math.max(max, Number(v) || 0); }
    }
    return { meses: [...todos].sort().reverse().slice(0, 12), maximo: max };
  }, [letras.length, leitura?.contas]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (!par) {
    return (
      <aside className="detalhe cartao vazio">
        <p>Use ↑ ↓ e Enter, ou clique num par, para ver as duas contas aqui.</p>
      </aside>
    );
  }

  const todosRuid = letras.every((L) => contas[L]?.emac?.system_uuid);
  const selosRuid = grupos.length
    ? grupos.map((g) => (letras.length === 2 ? "Mesmo RUID" : `RUID igual: ${g.join(" = ")}`))
    : [todosRuid ? "RUIDs diferentes" : buscando ? "RUID: lendo..." : "RUID não disponível"];
  const todasLidas = steams.every(Boolean);
  const varias = letras.length > 2;

  return (
    <aside className="detalhe cartao">
      <div className="detalhe-topo">
        <h2>{par.comparar ? "Comparar contas" : `Par #${par.id ?? "—"}`}</h2>
        <div className="sinais">
          {selosRuid.map((t) => <span key={t} className={grupos.length ? "selo sim" : "selo nao"}>{t}</span>)}
          {!par.comparar && <span className={par.mesmo_hwid ? "selo sim" : "selo nao"}>HWID {par.mesmo_hwid ? "igual" : "diferente"}</span>}
          {!par.comparar && <span className={par.mesmo_ip ? "selo sim" : "selo nao"}>IP {par.mesmo_ip ? "igual" : "diferente"}</span>}
        </div>
        <button className="mini" onClick={fechar} title="Fechar (Esc)">✕</button>
      </div>
      {!par.comparar && <p className="muted pequeno">Similaridade {par.similaridade?.toFixed(6) ?? "—"} · criado em {dataHora(par.criado_em)}</p>}

      <p className="leitura muted pequeno">
        {buscando ? "Lendo..." : leitura?.lidoEm ? `Lido às ${lidoAs}` : "Não lido"}
        <button className="botao secundario pequeno" disabled={buscando} onClick={() => repetir(true)}
                title="Lê de novo, ignorando os dados guardados pelo app">Reler</button>
      </p>

      {leitura?.estado === "erro" && (
        <p className="status erro">
          {leitura.mensagem || "Não deu para ler este par."}
          <button className="botao secundario pequeno" onClick={() => repetir()}>Tentar de novo</button>
        </p>
      )}
      {buscando && leitura.mensagem && <p className="status"><span className="girando" />{leitura.mensagem}</p>}

      <div className={varias ? "contas-rolagem" : undefined}>
        <div className={varias ? "contas-quadro varias" : "contas-quadro"}
             style={varias ? { gridTemplateColumns: `repeat(${letras.length}, minmax(300px, 1fr))` } : undefined}>
          {letras.map((L, i) => {
            const g = grupos.find((x) => x.includes(L));
            return (
              <Conta key={L} lado={L} steam={steams[i]} steamsQuadro={steams} conta={contas[L]} buscando={buscando}
                     igualRuid={!!g} iguais={g ? g.filter((x) => x !== L) : []} meses={meses} maximo={maximo}
                     loginEmTabela={par.comparar ? null : [par.login_a, par.login_b][i]} reservaBanner={algumBanido}
                     aoComparar={todasLidas && letras.length < LETRAS.length ? aoComparar : null} />
            );
          })}
        </div>
      </div>

      <Cruzamento key={par.id ?? steams.join("-")} steams={steams} aoSemSessao={aoSemSessao}
                  podeCruzar={todasLidas && letras.every((L) => contas[L]?.emac?.gc_id != null) && !buscando}
                  motivo={buscando ? "Espere a leitura das contas terminar." : "Precisa do GC ID de todas as contas (EMAC lido)."} />

      {!par.comparar && <footer className="decisao">
        <button className="botao secundario" disabled title="Fase 3: a decisão será confirmada no app">Punir a principal</button>
        <button className="botao secundario" disabled title="Fase 3: a decisão será confirmada no app">Sem punir a principal</button>
        <button className="botao secundario" disabled title="Fase 3: a decisão será confirmada no app">Não punir</button>
        <span className="muted pequeno">A decisão será confirmada no app; esta página não pune.</span>
      </footer>}
    </aside>
  );
}
