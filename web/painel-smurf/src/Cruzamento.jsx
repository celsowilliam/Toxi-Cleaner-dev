import React, { useMemo, useState } from "react";
import { dataCurta, diaDe, hhmm, msParede, somarDia } from "./formato.js";
import { MESES_CRUZAR, useCruzar } from "./useCruzar.js";

const DIA_MS = 86400000;
const PASSO = 22;   // altura de cada faixa de conta na linha do tempo (px): 14 da barra + 8 de espaço
const lista = (v) => (Array.isArray(v) ? v : []);
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

// O servidor manda {contas, partidas:{A:[..]}, pares:[{a,b,...}]}; com 2 contas também manda os campos antigos no topo.
// Aqui tudo vira o formato novo.
export function normalizar(res) {
  if (Array.isArray(res?.pares)) {
    return { contas: lista(res.contas).length ? res.contas : ["A", "B"], partidas: res.partidas || {}, pares: res.pares };
  }
  return {
    contas: ["A", "B"],
    partidas: { A: lista(res?.partidas_a), B: lista(res?.partidas_b) },
    pares: [{
      a: "A", b: "B", sobrepostas: res?.sobrepostas, sequencias: res?.sequencias, mesma_partida: res?.mesma_partida,
      sem_fim: res?.sem_fim, total_a: res?.total_a, total_b: res?.total_b, periodo: res?.periodo,
    }],
  };
}

function totaisPorConta(r) {
  const t = {};
  for (const p of r.pares) {
    if (p.total_a != null && Number.isFinite(Number(p.total_a))) t[p.a] = Number(p.total_a);
    if (p.total_b != null && Number.isFinite(Number(p.total_b))) t[p.b] = Number(p.total_b);
  }
  return t;
}

// Texto que a página mostra no topo. Descreve o que o cruzamento achou nas partidas lidas; nunca afirma "não se cruzam"
// em geral, e não decide nada (a decisão é do staff). Com 2 contas o texto é o de sempre; com 3 ou mais, cada linha diz o par.
export function veredito(r) {
  const totais = totaisPorConta(r);
  const lidas = Object.values(totais).reduce((s, n) => s + n, 0)
    || r.contas.reduce((s, L) => s + lista(r.partidas?.[L]).length, 0);
  const escopo = `${lidas ? `nas ${lidas} partidas lidas` : "nas partidas lidas"} (${MESES_CRUZAR} meses, segundo a GC)`;
  const varias = r.contas.length > 2;
  const linhas = [], semCaso = [];
  for (const p of r.pares) {
    const rot = varias ? `${p.a}×${p.b}: ` : "";
    const sobre = lista(p.sobrepostas).length;
    const seq = lista(p.sequencias);
    if (sobre) linhas.push(`${rot}${plural(sobre, "partida", "partidas")} ao mesmo tempo ${escopo}: duas pessoas jogando (indica compartilhamento)`);
    if (seq.length) {
      const ate = Math.ceil(Math.max(...seq.map((s) => Number(s.intervalo_min) || 0), 1));
      linhas.push(`${rot}${plural(seq.length, "troca", "trocas")} de conta em até ${ate} min ${escopo}: indica a mesma pessoa`);
    }
    if (!sobre && !seq.length) semCaso.push(`${p.a}×${p.b}`);
  }
  if (!linhas.length) return [`Nada se cruza ${escopo}`];
  if (varias && semCaso.length) {
    const quais = semCaso.length > 4 ? `nos outros ${semCaso.length} pares` : `em ${semCaso.join(", ")}`;
    linhas.push(`Nada se cruza ${quais} ${escopo}`);
  }
  return linhas;
}

const partidaTxt = (p) => (p ? `${hhmm(p.inicio)}–${hhmm(p.fim)} · ${p.mapa ?? "?"} · ${p.placar ?? "—"}` : "—");

// Uma faixa por conta: as partidas lidas (partidas[letra]) mais as que aparecem nos casos (sem repetir).
function faixasPorConta(r) {
  const mapas = Object.fromEntries(r.contas.map((L) => [L, new Map()]));
  const pega = (L, p) => { if (mapas[L] && p && p.id != null) mapas[L].set(String(p.id), p); };
  for (const L of r.contas) lista(r.partidas?.[L]).forEach((p) => pega(L, p));
  for (const p of r.pares) {
    for (const c of [...lista(p.sobrepostas), ...lista(p.sequencias)]) { pega(p.a, c.a); pega(p.b, c.b); }
  }
  return r.contas.map((L) => ({ letra: L, partidas: [...mapas[L].values()] }));
}

function casos(r) {
  const todos = [];
  for (const p of r.pares) {
    lista(p.sobrepostas).forEach((c) => todos.push({ tipo: "juntas", c, p, ini: msParede(c.a?.inicio) ?? 0 }));
    lista(p.sequencias).forEach((c) => todos.push({ tipo: "troca", c, p, ini: msParede(c.fim) ?? 0 }));
  }
  return todos.sort((x, y) => y.ini - x.ini);
}

function diaDoCaso(k) {
  if (k.tipo === "juntas") {
    const ms = Math.max(msParede(k.c.a?.inicio) ?? 0, msParede(k.c.b?.inicio) ?? 0);
    return ms ? new Date(ms).toISOString().slice(0, 10) : null;
  }
  return diaDe(k.c.fim);
}

// Quem terminou primeiro numa troca: a conta cuja partida acaba em c.fim (não depende de como o servidor escreve 'de').
const quemTerminou = (k) => (msParede(k.c.a?.fim) === msParede(k.c.fim) ? k.p.a : k.p.b);

function LinhaDoTempo({ dia, faixas, r }) {
  const ini = msParede(`${dia}T00:00`);
  const fim = ini + DIA_MS;
  const pct = (ms) => ((ms - ini) / DIA_MS) * 100;
  const trecho = (s, e) => {
    if (s == null || e == null) return null;
    const a = Math.max(s, ini), b = Math.min(e, fim);
    return b > a ? { left: `${pct(a)}%`, width: `${Math.max(pct(b) - pct(a), 0.35)}%` } : null;
  };
  const linha = Object.fromEntries(r.contas.map((L, i) => [L, i]));
  const marcas = [];
  r.pares.forEach((p, pi) => {
    const poe = (chave, cls, est, texto) => {
      if (est) [p.a, p.b].forEach((L) => marcas.push({ k: `${chave}-${L}`, cls, est: { ...est, top: linha[L] * PASSO - 2 }, t: texto }));
    };
    lista(p.sobrepostas).forEach((c, i) => poe(`s${pi}-${i}`, "faixa sobre", trecho(
      Math.max(msParede(c.a?.inicio) ?? 0, msParede(c.b?.inicio) ?? 0), Math.min(msParede(c.a?.fim) ?? 0, msParede(c.b?.fim) ?? 0)),
      `${p.a}×${p.b}: as duas contas jogando ao mesmo tempo`));
    lista(p.sequencias).forEach((c, i) => poe(`q${pi}-${i}`, "faixa troca", trecho(msParede(c.fim), msParede(c.inicio_seguinte)),
      `${p.a}×${p.b}: troca de conta`));
  });

  return (
    <div className="tl">
      <div className="tl-rotulos" style={{ gridTemplateRows: `repeat(${faixas.length}, 14px)` }}>
        {faixas.map((f) => <span key={f.letra}>{f.letra}</span>)}
      </div>
      <div className="tl-pistas">
        {faixas.map((f) => (
          <div className="pista" key={f.letra}>
            {f.partidas.map((p) => {
              const est = trecho(msParede(p.inicio), msParede(p.fim));
              return est && <i key={p.id} style={est} title={`${f.letra} #${p.id} · ${partidaTxt(p)}`} />;
            })}
          </div>
        ))}
        {marcas.map((m) => <span key={m.k} className={m.cls} style={m.est} title={m.t} />)}
        <div className="tl-horas">{[0, 3, 6, 9, 12, 15, 18, 21].map((h) => (
          <span key={h} style={{ left: `${(h / 24) * 100}%` }}>{String(h).padStart(2, "0")}h</span>))}</div>
      </div>
    </div>
  );
}

function Resultado({ bruto }) {
  const r = useMemo(() => normalizar(bruto), [bruto]);
  const faixas = useMemo(() => faixasPorConta(r), [r]);
  const todos = useMemo(() => casos(r), [r]);
  const diasComCaso = useMemo(() => [...new Set(todos.map(diaDoCaso).filter(Boolean))].sort(), [todos]);
  const [dia, setDia] = useState(diasComCaso[diasComCaso.length - 1] || null);
  const [todosVisiveis, setTodosVisiveis] = useState(false);
  const periodo = r.pares.find((p) => p.periodo?.de && p.periodo?.ate)?.periodo;
  const limites = [diaDe(periodo?.de), diaDe(periodo?.ate)];
  const vai = (d) => {
    if (limites[0] && d < limites[0]) return;
    if (limites[1] && d > limites[1]) return;
    setDia(d);
  };
  const varias = r.contas.length > 2;
  const totais = totaisPorConta(r);
  const juntasNaMesma = r.pares.map((p) => [p, lista(p.mesma_partida).length]).filter(([, n]) => n > 0);
  const semFim = new Set(r.pares.flatMap((p) => lista(p.sem_fim).map((x) => String(x?.id ?? JSON.stringify(x)))));
  const mostrados = todosVisiveis ? todos : todos.slice(0, 6);
  const rot = (p) => (varias ? `${p.a}×${p.b} · ` : "");

  return (
    <div className="cruzamento-res">
      <div className={todos.length ? "veredito com" : "veredito"}>
        {veredito(r).map((l) => <p key={l}>{l}</p>)}
      </div>
      <p className="muted pequeno">Início e fim das partidas são inferidos dos dados da GC.</p>
      <p className="muted pequeno">
        {periodo ? `Período ${dataCurta(diaDe(periodo.de))} a ${dataCurta(diaDe(periodo.ate))} · ` : ""}
        {Object.keys(totais).length
          ? `${r.contas.filter((L) => totais[L] != null).map((L) => `${L}: ${totais[L]}`).join(" · ")} partidas`
          : ""}
        {juntasNaMesma.map(([p, n]) => ` · ${varias ? `${p.a}×${p.b}: ` : ""}${plural(n, "partida com as duas contas juntas", "partidas com as duas contas juntas")} (mesma partida)`)}
        {semFim.size ? ` · ${plural(semFim.size, "partida sem horário de fim ficou", "partidas sem horário de fim ficaram")} de fora` : ""}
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
          <LinhaDoTempo dia={dia} faixas={faixas} r={r} />
          <p className="legenda muted pequeno">
            <span className="amostra sobre" /> ao mesmo tempo <span className="amostra troca" /> troca de conta
          </p>

          <div className="casos">
            {mostrados.map((k, i) => (
              <button key={i} className="caso" onClick={() => diaDoCaso(k) && setDia(diaDoCaso(k))}>
                {k.tipo === "juntas" ? (
                  <b>{rot(k.p)}{dataCurta(diaDoCaso(k) || "")} · {Math.round(Number(k.c.minutos_juntos) || 0)} min juntos</b>
                ) : (
                  <b>{rot(k.p)}{dataCurta(diaDe(k.c.fim) || "")} · {quemTerminou(k)} terminou {hhmm(k.c.fim)}, a outra começou {hhmm(k.c.inicio_seguinte)}
                    {" "}({Math.round(Number(k.c.intervalo_min) || 0)} min)</b>
                )}
                <span>{k.p.a} {partidaTxt(k.c.a)}</span>
                <span>{k.p.b} {partidaTxt(k.c.b)}</span>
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

export default function Cruzamento({ steams, podeCruzar, motivo, aoSemSessao }) {
  const { estado, iniciar } = useCruzar(steams, aoSemSessao);
  const buscando = estado.fase === "buscando";
  return (
    <section className="cruzamento">
      <div className="cruzamento-topo">
        <button className="botao secundario" disabled={!podeCruzar || buscando} onClick={iniciar}
                title={podeCruzar ? "Compara as partidas das contas nos últimos 3 meses" : motivo}>
          As partidas se cruzam?
        </button>
        <span className="muted pequeno">
          {buscando ? <><span className="girando" /> {estado.mensagem || "Buscando as partidas..."}</>
            : estado.fase === "ocioso" ? (podeCruzar ? "Últimos 3 meses" : motivo) : ""}
        </span>
      </div>
      {estado.fase === "erro" && <p className="status erro">{estado.mensagem}</p>}
      {estado.fase === "pronto" && <Resultado bruto={estado.resultado} />}
    </section>
  );
}
