import React, { useMemo, useState } from "react";
import { dataCurta, diaDe, hhmm, msParede, somarDia } from "./formato.js";
import { MESES_CRUZAR, useCruzar } from "./useCruzar.js";

const DIA_MS = 86400000;
const lista = (v) => (Array.isArray(v) ? v : []);
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

// Texto que a página mostra no topo. Descreve o que o cruzamento achou nas partidas lidas; nunca afirma "não se cruzam"
// em geral, e não decide nada (a decisão é do staff).
export function veredito(res) {
  const lidas = (Number(res?.total_a) || 0) + (Number(res?.total_b) || 0)
    || lista(res?.partidas_a).length + lista(res?.partidas_b).length;
  const escopo = `${lidas ? `nas ${lidas} partidas lidas` : "nas partidas lidas"} (${MESES_CRUZAR} meses, segundo a GC)`;
  const sobre = lista(res?.sobrepostas).length;
  const seq = lista(res?.sequencias);
  const linhas = [];
  if (sobre) linhas.push(`${plural(sobre, "partida", "partidas")} ao mesmo tempo ${escopo}: duas pessoas jogando (indica compartilhamento)`);
  if (seq.length) {
    const ate = Math.ceil(Math.max(...seq.map((s) => Number(s.intervalo_min) || 0), 1));
    linhas.push(`${plural(seq.length, "troca", "trocas")} de conta em até ${ate} min ${escopo}: indica a mesma pessoa`);
  }
  return linhas.length ? linhas : [`Nada se cruza ${escopo}`];
}

const partidaTxt = (p) => (p ? `${hhmm(p.inicio)}–${hhmm(p.fim)} · ${p.mapa ?? "?"} · ${p.placar ?? "—"}` : "—");

// Linha do tempo: todas as partidas de cada conta (partidas_a/partidas_b). Sem elas, cai nas partidas dos casos.
function juntar(res) {
  if (Array.isArray(res.partidas_a) && Array.isArray(res.partidas_b)) return { A: res.partidas_a, B: res.partidas_b };
  const A = new Map(), B = new Map();
  const pega = (mapa, p) => { if (p && p.id != null) mapa.set(String(p.id), p); };
  for (const c of lista(res.sobrepostas)) { pega(A, c.a); pega(B, c.b); }
  for (const c of lista(res.sequencias)) { pega(A, c.a); pega(B, c.b); }
  return { A: [...A.values()], B: [...B.values()] };
}

function casos(res) {
  const todos = [
    ...lista(res.sobrepostas).map((c) => ({ tipo: "juntas", c, ini: msParede(c.a?.inicio) ?? 0 })),
    ...lista(res.sequencias).map((c) => ({ tipo: "troca", c, ini: msParede(c.fim) ?? 0 })),
  ];
  return todos.sort((x, y) => y.ini - x.ini);
}

function diaDoCaso(k) {
  if (k.tipo === "juntas") {
    const ms = Math.max(msParede(k.c.a?.inicio) ?? 0, msParede(k.c.b?.inicio) ?? 0);
    return ms ? new Date(ms).toISOString().slice(0, 10) : null;
  }
  return diaDe(k.c.fim);
}

function LinhaDoTempo({ dia, partidas, res }) {
  const ini = msParede(`${dia}T00:00`);
  const fim = ini + DIA_MS;
  const pct = (ms) => ((ms - ini) / DIA_MS) * 100;
  const trecho = (s, e) => {
    if (s == null || e == null) return null;
    const a = Math.max(s, ini), b = Math.min(e, fim);
    return b > a ? { left: `${pct(a)}%`, width: `${Math.max(pct(b) - pct(a), 0.35)}%` } : null;
  };
  const barras = (ps, lado) => ps.map((p) => {
    const est = trecho(msParede(p.inicio), msParede(p.fim));
    return est && <i key={`${lado}${p.id}`} style={est} title={`${lado} #${p.id} · ${partidaTxt(p)}`} />;
  });
  const faixas = [
    ...lista(res.sobrepostas).map((c, i) => ({
      k: `s${i}`, cls: "faixa sobre", est: trecho(Math.max(msParede(c.a?.inicio) ?? 0, msParede(c.b?.inicio) ?? 0),
        Math.min(msParede(c.a?.fim) ?? 0, msParede(c.b?.fim) ?? 0)), t: "As duas contas jogando ao mesmo tempo",
    })),
    ...lista(res.sequencias).map((c, i) => ({
      k: `q${i}`, cls: "faixa troca", est: trecho(msParede(c.fim), msParede(c.inicio_seguinte)), t: "Troca de conta",
    })),
  ].filter((f) => f.est);

  return (
    <div className="tl">
      <div className="tl-rotulos"><span>A</span><span>B</span></div>
      <div className="tl-pistas">
        <div className="pista">{barras(partidas.A, "A")}</div>
        <div className="pista">{barras(partidas.B, "B")}</div>
        {faixas.map((f) => <span key={f.k} className={f.cls} style={f.est} title={f.t} />)}
        <div className="tl-horas">{[0, 3, 6, 9, 12, 15, 18, 21].map((h) => (
          <span key={h} style={{ left: `${(h / 24) * 100}%` }}>{String(h).padStart(2, "0")}h</span>))}</div>
      </div>
    </div>
  );
}

function Resultado({ res }) {
  const partidas = useMemo(() => juntar(res), [res]);
  const todos = useMemo(() => casos(res), [res]);
  const diasComCaso = useMemo(() => [...new Set(todos.map(diaDoCaso).filter(Boolean))].sort(), [todos]);
  const [dia, setDia] = useState(diasComCaso[diasComCaso.length - 1] || null);
  const [todosVisiveis, setTodosVisiveis] = useState(false);
  const limites = [diaDe(res.periodo?.de), diaDe(res.periodo?.ate)];
  const vai = (d) => {
    if (limites[0] && d < limites[0]) return;
    if (limites[1] && d > limites[1]) return;
    setDia(d);
  };
  const mesma = lista(res.mesma_partida), semFim = lista(res.sem_fim);
  const mostrados = todosVisiveis ? todos : todos.slice(0, 6);

  return (
    <div className="cruzamento-res">
      <div className={todos.length ? "veredito com" : "veredito"}>
        {veredito(res).map((l) => <p key={l}>{l}</p>)}
      </div>
      <p className="muted pequeno">Início e fim das partidas são inferidos dos dados da GC.</p>
      <p className="muted pequeno">
        {res.periodo?.de && res.periodo?.ate ? `Período ${dataCurta(diaDe(res.periodo.de))} a ${dataCurta(diaDe(res.periodo.ate))} · ` : ""}
        A: {res.total_a ?? "—"} partidas · B: {res.total_b ?? "—"} partidas
        {mesma.length ? ` · ${plural(mesma.length, "partida com as duas contas juntas", "partidas com as duas contas juntas")} (mesma partida)` : ""}
        {semFim.length ? ` · ${plural(semFim.length, "partida sem horário de fim ficou", "partidas sem horário de fim ficaram")} de fora` : ""}
      </p>

      {todos.length > 0 && dia && (
        <>
          <div className="tl-nav">
            <button className="mini" onClick={() => vai(somarDia(dia, -1))} title="Dia anterior">‹</button>
            <strong>{dataCurta(dia)}</strong>
            <button className="mini" onClick={() => vai(somarDia(dia, 1))} title="Próximo dia">›</button>
            <span className="tl-dias">
              {diasComCaso.map((d) => (
                <button key={d} className={d === dia ? "dia ativo" : "dia"} onClick={() => setDia(d)}>{dataCurta(d).slice(0, 5)}</button>
              ))}
            </span>
          </div>
          <LinhaDoTempo dia={dia} partidas={partidas} res={res} />
          <p className="legenda muted pequeno">
            <span className="amostra sobre" /> ao mesmo tempo <span className="amostra troca" /> troca de conta
          </p>

          <div className="casos">
            {mostrados.map((k, i) => (
              <button key={i} className="caso" onClick={() => diaDoCaso(k) && setDia(diaDoCaso(k))}>
                {k.tipo === "juntas" ? (
                  <>
                    <b>{dataCurta(diaDoCaso(k) || "")} · {Math.round(Number(k.c.minutos_juntos) || 0)} min juntos</b>
                    <span>A {partidaTxt(k.c.a)}</span>
                    <span>B {partidaTxt(k.c.b)}</span>
                  </>
                ) : (
                  <>
                    <b>{dataCurta(diaDe(k.c.fim) || "")} · {k.c.de} terminou {hhmm(k.c.fim)}, a outra começou {hhmm(k.c.inicio_seguinte)}
                      {" "}({Math.round(Number(k.c.intervalo_min) || 0)} min)</b>
                    <span>A {partidaTxt(k.c.a)}</span>
                    <span>B {partidaTxt(k.c.b)}</span>
                  </>
                )}
              </button>
            ))}
            {todos.length > 6 && (
              <button className="mini texto" onClick={() => setTodosVisiveis(!todosVisiveis)}>
                {todosVisiveis ? "mostrar menos" : `ver todos (${todos.length})`}
              </button>
            )}
          </div>
        </>
      )}
    </div>
  );
}

export default function Cruzamento({ par, podeCruzar, motivo, aoSemSessao }) {
  const { estado, iniciar } = useCruzar(par, aoSemSessao);
  const buscando = estado.fase === "buscando";
  return (
    <section className="cruzamento">
      <div className="cruzamento-topo">
        <button className="botao secundario" disabled={!podeCruzar || buscando} onClick={iniciar}
                title={podeCruzar ? "Compara as partidas das duas contas nos últimos 3 meses" : motivo}>
          As partidas se cruzam?
        </button>
        <span className="muted pequeno">
          {buscando ? <><span className="girando" /> {estado.mensagem || "Buscando as partidas..."}</>
            : estado.fase === "ocioso" ? (podeCruzar ? "Últimos 3 meses" : motivo) : ""}
        </span>
      </div>
      {estado.fase === "erro" && <p className="status erro">{estado.mensagem}</p>}
      {estado.fase === "pronto" && <Resultado res={estado.resultado} />}
    </section>
  );
}
