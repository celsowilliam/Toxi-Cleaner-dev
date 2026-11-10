// Só para conferir o visual: simula o servidor com par-exemplo.json. Nunca entra no build real (ninguém importa este arquivo).
import dados from "./par-exemplo.json";

// o api.js limpa a URL ao abrir a sessão: guarda a consulta antes
const CONSULTA = new URLSearchParams(window.location.search);
let atual = null, chamadas = 0, cruz = 0, comparando = false;
window.__posts = [];
const resp = (corpo, status = 200) => Promise.resolve(new Response(JSON.stringify(corpo), { status }));
window.fetch = (url, op = {}) => {
  const corpo = op.body ? JSON.parse(op.body) : {};
  if (url === "/api/sessao") return resp({ ok: true, sessao: "teste" });
  if (url === "/api/estado") {
    if (CONSULTA.get("negar")) return resp({ ok: false, erro: "sem_sessao" }, 401);
    // ?quebrar=1: devolve um dado torto de propósito, para conferir que um erro de tela mostra mensagem e não tela preta
    return resp({ ok: true, estado: "pronto", mensagem: "", pares: CONSULTA.get("quebrar") ? 5 : dados.pares });
  }
  if (url === "/api/par" && op.method === "POST") {
    window.__posts.push(corpo);
    comparando = corpo.entrada_a != null || (corpo.id == null);
    atual = comparando ? 101 : corpo.id; chamadas = 0; return resp({ ok: true }, 202);
  }
  if (url === "/api/par") {
    chamadas += 1;
    const l = dados.leituras[String(atual)];
    if (!l) return resp({ ok: true, estado: "erro", mensagem: "Sem dados de exemplo para este par.", id: atual });
    if (comparando) {
      if (chamadas === 1) return resp({ ok: true, estado: "buscando", mensagem: "Achando a conta da GC...", id: null, steam_a: null, steam_b: null, contas: {} });
      if (chamadas === 2) return resp({ ok: true, estado: "buscando", mensagem: "Lendo a conta A...", id: null, steam_a: "76561198000000009", steam_b: "76561198000000001", contas: {} });
      return resp({ ...l, id: null, steam_a: "76561198000000009", steam_b: "76561198000000001" });
    }
    if (chamadas === 1) return resp({ ok: true, estado: "buscando", mensagem: "Lendo a conta A...", id: atual, contas: {} });
    if (chamadas === 2) return resp({ ok: true, estado: "buscando", mensagem: "Lendo a conta B...", id: atual, contas: { A: l.contas.A } });
    return resp(l);
  }
  if (url === "/api/cruzar" && op.method === "POST") return resp({ ok: true }, 202);
  if (url === "/api/cruzar") {
    cruz += 1;
    if (cruz === 1) return resp({ ok: true, estado: "buscando", mensagem: "Buscando partidas da conta A..." });
    return resp({ steam_a: "76561198000000001", steam_b: "76561198000000002", ...dados.cruzamento["101"] });
  }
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
}
// ?digitar=1: vai na aba Comparar contas, digita duas entradas e clica em Comparar.
if (q.get("digitar")) {
  setTimeout(() => achar("Comparar contas")?.click(), 500);
  setTimeout(() => {
    const [i1, i2] = document.querySelectorAll(".comparar-form input");
    const set = (el, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, v); el.dispatchEvent(new Event("input", { bubbles: true })); };
    set(i1, "https://gamersclub.com.br/player/998877"); set(i2, "76561198000000001");
  }, 900);
  setTimeout(() => achar("Comparar")?.click(), 1300);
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
