import React, { useEffect, useMemo, useState } from "react";
import Cruzamento from "./Cruzamento.jsx";
import Punicao from "./Punicao.jsx";
import Comparativo from "./Comparativo.jsx";
import Sinais from "./Sinais.jsx";
import { gruposRuidReais } from "./comparativo.js";
import { montarSinais } from "./sinais.js";
import { useCruzar } from "./useCruzar.js";
import { lembrarNick } from "./nicks.js";
import { dataHora, quando, rotuloCampo, valorTexto } from "./formato.js";

const LETRAS = ["A", "B", "C", "D", "E", "F"];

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

function ContasLigadas({ n, lista, comparar, excluir, soLista, aberta = false }) {
  const [aberto, setAberto] = useState(aberta);
  const itens = Array.isArray(lista) ? lista : [];
  const texto = (c) => (typeof c === "object" && c ? [c.conta ?? c.nick, c.steam, c.gc_id].filter(Boolean).join(" · ") : String(c));
  const corpo = aberto && (
    <ul className="simples">{itens.map((c, i) => {
      const entrada = comparar && !excluir?.includes(entradaDe(c)) ? entradaDe(c) : null;
      return (
        <li key={i}>{texto(c)}
          {entrada && <button className="mini texto" onClick={() => comparar(entrada)} title="Acrescentar esta conta à comparação">Comparar</button>}
        </li>
      );
    })}</ul>
  );
  if (soLista) {
    if (itens.length < 2) return null;     // só a própria conta: nada a mostrar
    return (
      <div className="ligadas">
        <button className="mini texto" onClick={() => setAberto(!aberto)}>{aberto ? "ocultar contas ligadas" : `ver as ${itens.length} contas ligadas`}</button>
        {corpo}
      </div>
    );
  }
  return (
    <>
      {n ?? itens.length}
      {itens.length > 0 && <button className="mini texto" onClick={() => setAberto(!aberto)}>{aberto ? "ocultar" : "ver"}</button>}
      {corpo}
    </>
  );
}

function ListaCompacta({ itens, resumo, detalhes, vazio, limite = 3 }) {
  const [todas, setTodas] = useState(false);
  const [abertos, setAbertos] = useState({});
  if (!itens.length) return <p className="vazio-suave">{vazio}</p>;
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

// Detalhes que não cabem na tabela: contas ligadas, punições, observações e erro de leitura do Admin. Só aparecem as
// contas que têm algo a mostrar; sem nada, uma linha só (nada de cartão vazio).
function Detalhes({ letras, steams, contas, buscando, aoComparar, aoReler }) {
  const blocos = letras.map((L) => {
    const c = contas[L];
    const e = c?.emac;
    const a = c?.admin;
    const pun = Array.isArray(a?.punicoes) ? a.punicoes : [];
    const obs = Array.isArray(a?.observacoes) ? a.observacoes : [];
    const ligadas = !!e && Array.isArray(e.contas) && e.contas.length > 1;
    const adminFalhou = !buscando && !!c && (a == null || (Array.isArray(c.falhas) && c.falhas.includes("admin")));
    return { L, e, pun, obs, ligadas, adminFalhou, tem: ligadas || pun.length > 0 || obs.length > 0 || adminFalhou };
  }).filter((b) => b.tem);
  if (!blocos.length) return <p className="vazio-suave detalhes-vazio">Nenhuma punição, observação ou conta ligada para detalhar.</p>;
  return (
    <div className="detalhes-grade">
      {blocos.map((b) => (
        <section className="detalhe-conta" key={b.L}>
          <h4><span className="lado mini-lado">{b.L}</span>{b.e?.nick || `Conta ${b.L}`}</h4>
          {b.adminFalhou && (
            <p className="sem-leitura">Não deu para ler o Admin GC desta conta. Tente o botão Reler.
              {aoReler && <> <button type="button" className="mini texto" disabled={buscando} onClick={() => aoReler(b.L)}>Reler só esta conta</button></>}
            </p>
          )}
          {b.ligadas && (
            <>
              <h5>Contas ligadas <span className="cont">{b.e.contas.length}</span></h5>
              <ContasLigadas n={b.e.n_contas} lista={b.e.contas} soLista aberta excluir={steams}
                             comparar={aoComparar ? (entrada) => aoComparar(entrada, steams) : null} />
            </>
          )}
          {b.pun.length > 0 && (
            <>
              <h5>Punições <span className="cont">{b.pun.length}</span></h5>
              <ListaCompacta itens={b.pun} vazio="" resumo={resumoPunicao}
                detalhes={(p) => <dl>{Object.entries(p).map(([k, v]) => <Linha key={k} rotulo={rotuloCampo(k)}>{valorTexto(v)}</Linha>)}</dl>} />
            </>
          )}
          {b.obs.length > 0 && (
            <>
              <h5>Observações <span className="cont">{b.obs.length}</span></h5>
              <ListaCompacta itens={b.obs} vazio=""
                resumo={(o) => <>{o.data ? <em>{quando(o.data)}</em> : null} {o.texto}</>}
                detalhes={(o) => <p className="texto-cheio">{o.texto}{o.data ? <small>{quando(o.data)}</small> : null}</p>} />
            </>
          )}
        </section>
      ))}
    </div>
  );
}

const SECOES = [["sec-comparacao", "Contas"], ["sec-sinais", "Sinais"], ["sec-partidas", "Partidas"], ["sec-detalhes", "Detalhes"], ["sec-decisao", "Decisão"]];
const irPara = (id) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });

// Tudo que depende do par aberto e do cruzamento das partidas. Recriado a cada par (key): nada de um par aparece em outro.
function Analise({ par, letras, steams, contas, buscando, todasLidas, aoSemSessao, aoComparar, aoReler }) {
  const cruz = useCruzar(steams, aoSemSessao);
  const podeCruzar = todasLidas && letras.every((L) => contas[L]?.emac?.gc_id != null) && !buscando;
  const motivo = buscando ? "Espere a leitura das contas terminar." : "Precisa do GC ID de todas as contas (EMAC lido).";
  const sinais = montarSinais({ par, letras, steams, contas, cruz: cruz.estado, podeCruzar, motivo });
  return (
    <>
      <section id="sec-comparacao" className="secao primeira">
        <Comparativo letras={letras} steams={steams} contas={contas} buscando={buscando} aoReler={aoReler} />
      </section>
      <section id="sec-sinais" className="secao"><Sinais sinais={sinais} aoCruzar={cruz.iniciar} /></section>
      <section id="sec-partidas" className="secao">
        <h3 className="secao-titulo">Partidas: jogam juntos?</h3>
        <Cruzamento estado={cruz.estado} iniciar={cruz.iniciar} podeCruzar={podeCruzar} motivo={motivo} />
      </section>
      <section id="sec-detalhes" className="secao">
        <h3 className="secao-titulo">Contas ligadas, punições e observações</h3>
        <Detalhes letras={letras} steams={steams} contas={contas} buscando={buscando} aoComparar={aoComparar} aoReler={aoReler} />
      </section>
    </>
  );
}

export default function Detalhe({ par, leitura, repetir, fechar, aoSemSessao, aoComparar, nav, aoDecidido }) {
  const contas = leitura?.contas || {};
  const buscando = leitura?.estado === "buscando";
  const [modal, setModal] = useState(null);     // decisão aberta no pop-up de punição (ou null)
  // Par da lista: sempre A e B. Comparar contas: de 2 a 6, na ordem das entradas.
  const letras = par?.comparar ? LETRAS.slice(0, par.entradas.length) : ["A", "B"];
  const steams = par?.comparar ? letras.map((_, i) => par.steams?.[i] ?? null) : [par?.steam_a ?? null, par?.steam_b ?? null];
  useEffect(() => {      // a lista de pares passa a mostrar o nick das contas já lidas (só em memória)
    letras.forEach((L, i) => lembrarNick(steams[i], leitura?.contas?.[L]?.emac?.nick));
  }, [leitura?.contas]);   // eslint-disable-line react-hooks/exhaustive-deps
  const grupos = useMemo(() => gruposRuidReais(letras, leitura?.contas), [letras.length, leitura?.contas]);   // eslint-disable-line react-hooks/exhaustive-deps
  // hora real da leitura, vinda do servidor (a mais antiga entre as contas); sem ela, a hora em que a página recebeu
  const horas = letras.map((L) => contas[L]?.lido_em).filter((h) => typeof h === "string" && /^\d{2}:\d{2}:\d{2}$/.test(h)).sort();
  const lidoAs = horas[0] || leitura?.lidoEm?.toLocaleTimeString("pt-BR");

  if (!par) {
    return (
      <aside className="detalhe cartao vazio">
        <p>Use ↑ ↓ e Enter, ou clique num par, para ver as contas aqui.</p>
      </aside>
    );
  }

  const todosRuid = letras.every((L) => contas[L]?.emac?.system_uuid);
  const selosRuid = grupos.length
    ? grupos.map((g) => (letras.length === 2 ? "Mesmo RUID" : `RUID igual: ${g.join(" = ")}`))
    : [todosRuid ? "RUIDs diferentes" : buscando ? "RUID: lendo..." : "RUID não disponível"];
  const todasLidas = steams.every(Boolean);
  // os Steams que ESTA aba leu (o Comparar contas com ID da GC só os conhece depois da leitura)
  const steamsDaAba = Array.isArray(leitura?.steams) && leitura.steams.length === letras.length && leitura.steams.every(Boolean)
    ? leitura.steams : steams;
  // decidir só com TODAS as contas lidas (EMAC): na dúvida não há o que decidir
  const podeDecidir = todasLidas && leitura?.estado === "pronto" && letras.every((L) => contas[L]?.emac);
  const motivoDecisao = buscando ? "Espere a leitura das contas terminar." : "Precisa de todas as contas lidas (EMAC) para decidir.";
  const titulo = letras.map((L) => contas[L]?.emac?.nick || `Conta ${L}`);

  return (
    <aside className="detalhe cartao">
      <header className="quadro-topo">
        <div className="quadro-linha">
          {nav && (
            <div className="nav-par">
              <button className="nav-lista" onClick={nav.abrirLista} title="Mostrar a lista de pares">☰ <span>Pares</span></button>
              <button className="nav-seta" disabled={!nav.anterior} onClick={nav.anterior} title="Par anterior (←)">‹</button>
              <span className="nav-pos">{nav.indice + 1} <small>de {nav.total}</small></span>
              <button className="nav-seta" disabled={!nav.proximo} onClick={nav.proximo} title="Próximo par (→)">›</button>
            </div>
          )}
          <h2 title={par.comparar ? undefined : `Par nº ${par.id ?? "—"} no EMAC`}>
            {titulo.map((t, i) => <React.Fragment key={i}>{i > 0 && <span className="vs">×</span>}<span className="nick-titulo">{t}</span></React.Fragment>)}
          </h2>
          <div className="quadro-acoes">
            <button className="botao secundario pequeno" disabled={buscando} onClick={() => repetir(true)}
                    title="Lê de novo, ignorando os dados guardados pelo app">{buscando ? "Lendo..." : "Reler"}</button>
            <button className="mini fechar" onClick={fechar} title="Fechar (Esc)">✕</button>
          </div>
        </div>
        <div className="quadro-sub">
          <span className="sinais">
            {selosRuid.map((t) => <span key={t} className={grupos.length ? "selo sim" : "selo nao"}>{t}</span>)}
            {!par.comparar && <span className={par.mesmo_hwid ? "selo sim" : "selo nao"}>HWID {par.mesmo_hwid ? "igual" : "diferente"}</span>}
            {!par.comparar && <span className={par.mesmo_ip ? "selo sim" : "selo nao"}>IP {par.mesmo_ip ? "igual" : "diferente"}</span>}
          </span>
          <span className="muted">
            {!par.comparar && <>Par nº {par.id ?? "—"} no EMAC · voz {par.similaridade?.toFixed(3) ?? "—"} · apareceu em {dataHora(par.criado_em)} · </>}
            {buscando ? "lendo as contas..." : leitura?.lidoEm ? `lido às ${lidoAs}` : "não lido"}
          </span>
        </div>
        <nav className="secoes" aria-label="Seções do quadro">
          {SECOES.map(([id, rotulo]) => <button key={id} type="button" onClick={() => irPara(id)}>{rotulo}</button>)}
        </nav>
      </header>

      {leitura?.estado === "erro" && (
        <p className="status erro">
          {leitura.mensagem || "Não deu para ler este par."}
          <button className="botao secundario pequeno" onClick={() => repetir()}>Tentar de novo</button>
        </p>
      )}
      {buscando && leitura.mensagem && <p className="status"><span className="girando" />{leitura.mensagem}</p>}

      <Analise key={par.id ?? steams.join("-")} par={par} letras={letras} steams={steams} contas={contas} buscando={buscando}
               todasLidas={todasLidas} aoSemSessao={aoSemSessao}
               aoComparar={todasLidas && letras.length < LETRAS.length ? aoComparar : null}
               aoReler={(L) => repetir([L])} />

      <footer id="sec-decisao" className="decisao secao">
        <h3 className="secao-titulo">Decisão</h3>
        <div className="decisao-botoes">
          <button className="botao perigo" disabled={!podeDecidir} onClick={() => setModal("punir_principal")}
                  title={podeDecidir ? "Banir o smurf e punir a principal" : motivoDecisao}>Punir a principal</button>
          <button className="botao secundario" disabled={!podeDecidir} onClick={() => setModal("sem_punir_principal")}
                  title={podeDecidir ? "Banir o smurf; a principal só recebe uma observação" : motivoDecisao}>Sem punir a principal</button>
          <button className="botao secundario" disabled={!podeDecidir} onClick={() => setModal("nao_punir")}
                  title={podeDecidir ? "Não punir nenhuma conta" : motivoDecisao}>Não punir</button>
          <span className="muted pequeno">{podeDecidir ? "Antes de punir, um pop-up mostra o resumo e pede a sua confirmação." : motivoDecisao}</span>
        </div>
      </footer>
      {modal && (
        <Punicao decisao={modal} letras={letras} steams={steamsDaAba} contas={contas} aoSemSessao={aoSemSessao}
                 aoFechar={(executou, decidido) => {
                   setModal(null);
                   if (decidido && !par.comparar && aoDecidido) aoDecidido(par);      // veredito dado: o par sai da lista
                   else if (executou) repetir(true);
                 }} />
      )}
    </aside>
  );
}
