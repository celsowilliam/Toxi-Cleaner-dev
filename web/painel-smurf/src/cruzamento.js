// Resultado do "As partidas se cruzam?" no formato novo (N contas): {contas, partidas: {A: [...]}, pares: [...]}.
// Aceita o formato antigo de 2 contas (campos no topo). Puro: usado pela tela do cruzamento e pelos sinais.
import { dataCurta, diaDe, hhmm, msParede } from "./formato.js";

const lista = (v) => (Array.isArray(v) ? v : []);
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

// Mesmas regras do servidor (partidas.cruzar: janela_seq_min=10, margem_min=1). Um teste Python confere que continuam iguais.
export const REGRA_CRUZAMENTO = { janelaTrocaMin: 10, margemMin: 1 };
const MAX_CASOS = 10;     // casos escritos por extenso no sinal; a lista completa está na seção "Partidas: jogam juntos?"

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

function totaisDasContas(r) {
  const t = {};
  for (const p of r.pares) {
    if (p.total_a != null && Number.isFinite(Number(p.total_a))) t[p.a] = Number(p.total_a);
    if (p.total_b != null && Number.isFinite(Number(p.total_b))) t[p.b] = Number(p.total_b);
  }
  return t;
}

// " (partida #123, de_mirage, 13x9)": só o que veio; sem dado, nada.
function detalhePartida(p) {
  if (!p || typeof p !== "object") return "";
  const partes = [p.id != null ? `partida #${p.id}` : null, p.mapa || null, p.placar || null].filter(Boolean);
  return partes.length ? ` (${partes.join(", ")})` : "";
}

// Quem terminou primeiro numa troca: a conta cuja partida acaba em c.fim. Sem as partidas, usa o campo `de` do servidor.
function quemTerminou(p, c) {
  const fim = msParede(c.fim);
  if (fim != null && msParede(c.a?.fim) === fim) return { L: p.a, partida: c.a, outra: p.b, partidaOutra: c.b };
  if (fim != null && msParede(c.b?.fim) === fim) return { L: p.b, partida: c.b, outra: p.a, partidaOutra: c.a };
  if (c.de === "A") return { L: p.a, partida: c.a, outra: p.b, partidaOutra: c.b };
  if (c.de === "B") return { L: p.b, partida: c.b, outra: p.a, partidaOutra: c.a };
  return { L: "Uma conta", partida: null, outra: "a outra", partidaOutra: null };
}

const min = (v) => Math.round(Number(v) || 0);
const quando = (iso) => { const d = diaDe(iso); return d ? dataCurta(d) : "data desconhecida"; };

// As linhas que aparecem quando se clica no sinal "Jogam juntos?": de onde vêm os dados, a regra usada e cada caso achado
// (data, conta, horário e partida). Só descreve o que foi lido; não decide nada (a decisão é da staff).
export function explicarCruzamento(r) {
  const totais = totaisDasContas(r);
  const lidas = r.contas.filter((L) => totais[L] != null);
  const casosTroca = [], casosJuntas = [], mesma = [];
  for (const p of r.pares) {
    for (const c of lista(p.sequencias)) {
      const q = quemTerminou(p, c);
      casosTroca.push({
        ms: msParede(c.fim) ?? 0,
        texto: `${quando(c.fim)} · ${q.L} terminou às ${hhmm(c.fim)}${detalhePartida(q.partida)} e ${q.outra} começou às `
          + `${hhmm(c.inicio_seguinte)}${detalhePartida(q.partidaOutra)}: ${min(c.intervalo_min)} min depois`,
      });
    }
    for (const c of lista(p.sobrepostas)) {
      const ini = Math.max(msParede(c.a?.inicio) ?? 0, msParede(c.b?.inicio) ?? 0);
      const ids = [c.a?.id, c.b?.id].filter((i) => i != null).map((i) => `#${i}`);
      casosJuntas.push({
        ms: ini,
        texto: `${ini ? quando(new Date(ini).toISOString().slice(0, 19)) : "data desconhecida"} · ${p.a} e ${p.b} jogaram ao mesmo tempo por `
          + `${min(c.minutos_juntos)} min${ids.length ? ` (partidas ${ids.join(" e ")})` : ""}`,
      });
    }
    const ids = lista(p.mesma_partida);
    if (ids.length) mesma.push(`${p.a} e ${p.b} estiveram na mesma partida ${plural(ids.length, "vez", "vezes")}: ${ids.slice(0, 6).map((i) => `#${i}`).join(", ")}${ids.length > 6 ? ` e mais ${ids.length - 6}` : ""}.`);
  }
  const maisNovosPrimeiro = (a, b) => b.ms - a.ms;
  casosTroca.sort(maisNovosPrimeiro);
  casosJuntas.sort(maisNovosPrimeiro);

  const linhas = [];
  linhas.push(`De onde vem: a lista de partidas (lobby) de cada conta, lida no admin da GC, dos últimos 3 meses${
    lidas.length ? `. Partidas lidas: ${lidas.map((L) => `${L} ${totais[L]}`).join(", ")}` : ""}.`);
  linhas.push("Início e fim: a GC não informa os horários. Usamos a hora em que a partida foi criada como início (só até o minuto) "
    + "e a hora do fim do registro. Por isso os horários podem errar por cerca de 1 minuto.");
  linhas.push(`O que procuramos: (1) partidas das duas contas ao mesmo tempo, com mais de ${REGRA_CRUZAMENTO.margemMin} min juntas; `
    + `(2) troca de conta: a partida de uma conta termina e a da outra começa em até ${REGRA_CRUZAMENTO.janelaTrocaMin} min `
    + `(começar até ${REGRA_CRUZAMENTO.margemMin} min antes do fim também conta, como 0 min).`);
  if (casosTroca.length) {
    linhas.push("Por que a troca indica a mesma pessoa: uma pessoa não joga duas partidas ao mesmo tempo, então a segunda conta só aparece "
      + "depois que a primeira acaba. Duas pessoas que combinam horário também poderiam fazer isso: é indício, não prova.");
    linhas.push(`${plural(casosTroca.length, "troca", "trocas")} de conta (mais recentes primeiro):`);
    casosTroca.slice(0, MAX_CASOS).forEach((c) => linhas.push(c.texto));
    if (casosTroca.length > MAX_CASOS) linhas.push(`... e mais ${casosTroca.length - MAX_CASOS}.`);
  }
  if (casosJuntas.length) {
    linhas.push("Partidas ao mesmo tempo: duas pessoas jogando juntas, o que indica compartilhamento de conta e não a mesma pessoa trocando de conta.");
    linhas.push(`${plural(casosJuntas.length, "caso", "casos")} (mais recentes primeiro):`);
    casosJuntas.slice(0, MAX_CASOS).forEach((c) => linhas.push(c.texto));
    if (casosJuntas.length > MAX_CASOS) linhas.push(`... e mais ${casosJuntas.length - MAX_CASOS}.`);
  }
  if (!casosTroca.length && !casosJuntas.length) {
    linhas.push(`Resultado: nenhuma partida ao mesmo tempo e nenhuma troca de conta em até ${REGRA_CRUZAMENTO.janelaTrocaMin} min nas partidas lidas.`);
  }
  linhas.push(...mesma);
  if (casosTroca.length || casosJuntas.length) {
    linhas.push('Todos os casos, dia a dia, estão na linha do tempo da seção "Partidas: jogam juntos?", logo abaixo.');
  }
  return linhas;
}
