// Só para conferir o visual: simula o servidor com par-exemplo.json. Nunca entra no build real (ninguém importa este arquivo).
import dados from "./par-exemplo.json";

// o api.js limpa a URL ao abrir a sessão: guarda a consulta antes
const CONSULTA = new URLSearchParams(window.location.search);
let punirAlvos = [], punirLeituras = 0;
let atual = null, chamadas = 0, cruz = 0, comparando = false, steamsAtuais = [], steamsCruzar = [];
const LETRAS = ["A", "B", "C", "D", "E", "F"];
window.__posts = [];
window.__preler = [];
const decididos = new Set(), vistos = new Set();
let marcacoes = [];
const resp = (corpo, status = 200) => Promise.resolve(new Response(JSON.stringify(corpo), { status }));
window.fetch = (url, op = {}) => {
  const corpo = op.body ? JSON.parse(op.body) : {};
  if (url === "/api/sessao") return resp({ ok: true, sessao: "teste" });
  if (url === "/api/estado") {
    if (CONSULTA.get("negar")) return resp({ ok: false, erro: "sem_sessao" }, 401);
    // ?quebrar=1: devolve um dado torto de propósito, para conferir que um erro de tela mostra mensagem e não tela preta
    marcacoes = marcacoes.map((m) => (m.estado === "marcando" && Date.now() - m.t > 1200 ? { ...m, estado: "ok", mensagem: `Marcado "${m.r}" no EMAC.` } : m));
    return resp({ ok: true, estado: "pronto", mensagem: "", vistos: [...vistos], marcacoes,
      pares: CONSULTA.get("quebrar") ? 5 : dados.pares.filter((p) => !decididos.has(p.id)) });
  }
  if (url === "/api/resumo") {
    const e = Object.values(dados.leituras).flatMap((l) => Object.values(l.contas || {})).find((c) => c?.steam === corpo.steam)?.emac;
    window.__resumos = (window.__resumos || 0) + 1;
    if (window.__resumos % 2 === 1) return resp({ ok: true, pendente: true }, 202);
    return resp({ ok: true, resumo: e ? { nick: e.nick, nome_steam: e.nome_steam, level: e.level, tipo_conta: e.tipo_conta, gc_id: e.gc_id, ultimo_login: e.ultimo_login, n_contas: e.n_contas, tempo_steam: e.tempo_steam }
      : { nick: "Na Testinha", nome_steam: "Eduardo", level: 11, tipo_conta: "Free", gc_id: "2756452", ultimo_login: "28/10/2026 10:46", n_contas: 2 } });
  }
  if (url === "/api/preler") { window.__preler.push(corpo.pares); return resp({ ok: true }, 202); }
  if (url === "/api/visto") { vistos.add(corpo.steam); return resp({ ok: true }); }
  if (url === "/api/par" && op.method === "POST") {
    window.__posts.push(corpo);
    comparando = Array.isArray(corpo.entradas) || (corpo.id == null);
    // cada entrada vira uma Steam: se já é Steam64 fica como está, senão ganha uma inventada
    steamsAtuais = (corpo.entradas || []).map((t, i) => (/^\d{17}$/.test(t) ? t : `7656119800000010${i}`));
    atual = comparando ? 101 : corpo.id; chamadas = 0; return resp({ ok: true }, 202);
  }
  if (url === "/api/par") {
    chamadas += 1;
    const l = dados.leituras[String(atual)];
    if (!l) return resp({ ok: true, estado: "erro", mensagem: "Sem dados de exemplo para este par.", id: atual });
    if (comparando) {
      if (chamadas === 1) return resp({ ok: true, estado: "buscando", mensagem: "Achando a conta da GC...", id: null, steams: null, contas: {} });
      const A = { ...l.contas.A, steam: steamsAtuais[0] }, B = { ...l.contas.B, steam: steamsAtuais[1] };
      const contas = { A, B };
      // C repete o RUID de A (para ver "A = C"); D em diante repetem B com outro RUID
      for (let i = 2; i < steamsAtuais.length; i++) {
        const base = i === 2 ? A : B;
        contas[LETRAS[i]] = { ...base, steam: steamsAtuais[i], emac: { ...base.emac, nick: `Conta${LETRAS[i]}`, gc_id: 100 + i,
          system_uuid: i === 2 ? base.emac.system_uuid : `RUID-${i}` } };
      }
      if (chamadas === 2) return resp({ ok: true, estado: "buscando", mensagem: "Lendo a conta B...", id: null, steams: steamsAtuais, contas: { A } });
      return resp({ ok: true, estado: "pronto", mensagem: "", id: null, steams: steamsAtuais, steam_a: steamsAtuais[0], steam_b: steamsAtuais[1], contas });
    }
    if (chamadas === 1) return resp({ ok: true, estado: "buscando", mensagem: "Lendo a conta A...", id: atual, contas: {} });
    if (chamadas === 2) return resp({ ok: true, estado: "buscando", mensagem: "Lendo a conta B...", id: atual, contas: { A: l.contas.A } });
    return resp(l);
  }
  if (url === "/api/cruzar" && op.method === "POST") { steamsCruzar = corpo.steams || []; cruz = 0; return resp({ ok: true }, 202); }
  if (url === "/api/cruzar") {
    cruz += 1;
    if (cruz === 1) return resp({ ok: true, estado: "buscando", mensagem: "Buscando partidas da conta A..." });
    // formato novo: contas, partidas por conta e um item por par de contas
    const base = dados.cruzamento["101"].resultado;
    const L = LETRAS.slice(0, steamsCruzar.length);
    const pares = [];
    for (let i = 0; i < L.length; i++) for (let j = i + 1; j < L.length; j++) {
      const real = i === 0 && j === 1;
      pares.push({ a: L[i], b: L[j], sobrepostas: real ? base.sobrepostas : [], sequencias: real ? base.sequencias : [],
        mesma_partida: [], sem_fim: real ? base.sem_fim : [], total_a: 97, total_b: 31, periodo: base.periodo });
    }
    const partidas = Object.fromEntries(L.map((x, i) => [x, i === 0
      ? [{ id: 9001, inicio: "2026-11-08T21:00:00", fim: "2026-11-08T21:42:00", mapa: "Mirage", placar: "13x9" }, { id: 9003, inicio: "2026-11-08T22:30:00", fim: "2026-11-08T23:10:00", mapa: "Anubis", placar: "13x11" }, { id: 9021, inicio: "2026-11-08T10:00:00", fim: "2026-11-08T10:50:00", mapa: "Nuke", placar: "13x6" }]
      : i === 1 ? [{ id: 9002, inicio: "2026-11-08T21:10:00", fim: "2026-11-08T21:55:00", mapa: "Inferno", placar: "10x13" }, { id: 9004, inicio: "2026-11-08T23:17:00", fim: "2026-11-09T00:05:00", mapa: "Dust2", placar: "13x4" }]
      : [{ id: 9030 + i, inicio: "2026-11-08T15:00:00", fim: "2026-11-08T15:40:00", mapa: "Vertigo", placar: "13x10" }]]));
    return resp({ ok: true, estado: "pronto", mensagem: "", steams: steamsCruzar, resultado: { contas: L, partidas, pares } });
  }
  // ---- punir (simulado: NADA é punido; só para ver o pop-up). ?punir=falha mostra uma conta que falha.
  if (url === "/api/punir" && (op.method || "GET") === "GET") {
    punirLeituras += 1;
    const alvos = punirAlvos.map((id, i) => ({ id, estado: punirLeituras < 2 ? "executando" : (CONSULTA.get("punir") === "falha" && i === 1 ? "falhou" : "concluido"), detalhe: punirLeituras < 2 ? "" : (i === 0 ? "Banida" : "Cartão aplicado") }));
    return resp({ ok: true, ligado: !CONSULTA.get("desligado"), niveis: [{ valor: "1", rotulo: "1 (3 dias)" }, { valor: "2", rotulo: "2 (10 dias)" }, { valor: "3", rotulo: "3 (30 dias)" }], nivel_padrao: "2",
      execucao: punirAlvos.length ? { estado: "executando", mensagem: "", em_curso: punirLeituras < 3, alvos } : null });
  }
  if (url === "/api/punir/preparar") {
    window.__steamsPunir = corpo.steams;      // a página tem de mandar os Steams que mostra
    if (corpo.decisao === "nao_punir" && corpo.confirmado) {
      decididos.add(atual); marcacoes = [...marcacoes, { id: atual, estado: "marcando", mensagem: "Marcando no EMAC...", r: "Não", t: Date.now() }];
      return resp({ ok: true, sem_acao: true, marcando: true, resumo: { decisao: "nao_punir", titulo: "Não punir", linhas: [], avisos: [], mensagem: 'Nenhuma conta será alterada. O par sai da lista e é marcado "Não" (não é smurf) no EMAC.' } });
    }
    if (corpo.decisao === "nao_punir") return resp({ ok: true, sem_acao: true, resumo: { decisao: "nao_punir", titulo: "Não punir", linhas: [], avisos: [], mensagem: "Nenhuma conta será alterada." } });
    const letras = ["A", "B", "C", "D", "E", "F"].slice(0, steamsAtuais.length || 2);
    const steams = steamsAtuais.length ? steamsAtuais : ["76561198000000001", "76561198000000002"];
    const linhas = letras.map((L, i) => ({ letra: L, nick: L === "A" ? "PrincipalBR" : "SmurfXD", steam: steams[i],
      papel: L === corpo.principal ? "principal" : corpo.smurfs.includes(L) ? "smurf" : "fora",
      acao: L === corpo.principal ? (corpo.decisao === "punir_principal" ? "Punir: cartão 2 (10 dias)" : "Sem punição: só uma observação com o link das secundárias") : corpo.smurfs.includes(L) ? "Banir (permaban automático)" : "Não será alterada" }));
    punirAlvos = [...linhas.filter((l) => l.papel === "smurf"), ...linhas.filter((l) => l.papel === "principal")].map((l) => l.steam);
    return resp({ ok: true, token: "t-simulado", validade_seg: 120, resumo: { decisao: corpo.decisao, titulo: "Punir", linhas, avisos: CONSULTA.get("aviso") ? ["A conta principal A já está banida."] : [], mensagem: "" } });
  }
  if (url === "/api/punir/confirmar") { window.__steamsConfirmar = corpo.steams; window.__confirmou = (window.__confirmou || 0) + 1; punirLeituras = 0; return resp({ ok: true }, 202); }
  return resp({ ok: false, erro: "rota" }, 404);
};
const q0 = new URLSearchParams(window.location.search);
if (!q0.get("negar")) window.location.hash = "k=teste";
import("../main.jsx");

// ?teclas=1 simula ↓ ↓ Enter (testa o teclado); ?teclas=1&ok=1 abre o primeiro par.
const q = new URLSearchParams(window.location.search);
if (q.get("teclas")) {
  const tecla = (key) => window.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
  setTimeout(() => tecla("ArrowDown"), 800);
  if (q.get("segundo")) setTimeout(() => tecla("ArrowDown"), 1000);
  setTimeout(() => tecla("Enter"), 1300);
}

// ?cruzar=1 clica no botão do cruzamento depois que o par abre.
if (q.get("cruzar")) setTimeout(() => [...document.querySelectorAll("button")].find((b) => b.textContent.includes("se cruzam"))?.click(), 5500);

const achar = (t) => [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === t);
// ?link=1: abre o par 101, expande "ver" nas contas ligadas e clica no primeiro "Comparar" da lista.
if (q.get("link")) {
  setTimeout(() => achar("ver")?.click(), 4500);
  setTimeout(() => achar("Comparar")?.click(), 5000);
  // depois da leitura, pede o cruzamento do quadro novo
  if (q.get("cruzar")) setTimeout(() => achar("As partidas se cruzam?")?.click(), 11000);
}
// ?digitar=1: vai na aba Comparar contas, digita duas entradas e clica em Comparar.
if (q.get("digitar")) {
  setTimeout(() => achar("Comparar contas")?.click(), 500);
  setTimeout(() => {
    const [i1, i2] = document.querySelectorAll(".comparar-form input");
    const set = (el, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, v); el.dispatchEvent(new Event("input", { bubbles: true })); };
    set(i1, "https://gamersclub.com.br/player/998877"); set(i2, "76561198000000001");
    if (q.get("seis")) {
      for (let k = 0; k < 4; k++) setTimeout(() => achar("+ Adicionar conta")?.click(), 100 + k * 100);
      setTimeout(() => document.querySelectorAll(".comparar-form input").forEach((c, k) => { if (k >= 2) set(c, `7656119800000030${k}`); }), 700);
    }
    if (q.get("tres")) { achar("+ Adicionar conta")?.click(); setTimeout(() => { const c = document.querySelectorAll(".comparar-form input")[2]; set(c, "76561198000000003"); }, 100); }
  }, 900);
  setTimeout(() => achar("Comparar")?.click(), 2600);
  if (q.get("cruzar")) setTimeout(() => achar("As partidas se cruzam?")?.click(), 9000);
}

// ?colar=ok cola um intervalo inteiro no campo De; ?colar=ruim cola um intervalo com fim antes do início.
if (q.get("colar")) {
  setTimeout(() => {
    const campo = document.querySelector(".filtros input.data");
    const dt = new DataTransfer();
    dt.setData("text", q.get("colar") === "ok" ? "18/09/2026 00:00 até 19/09/2026 10:58" : "19/09/2026 10:00 até 18/09/2026 00:00");
    campo.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
  }, 600);
}
