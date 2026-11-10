// Só para conferir o visual: simula o servidor com par-exemplo.json. Nunca entra no build real (ninguém importa este arquivo).
import dados from "./par-exemplo.json";

let atual = null, chamadas = 0, cruz = 0;
const resp = (corpo, status = 200) => Promise.resolve(new Response(JSON.stringify(corpo), { status }));
window.fetch = (url, op = {}) => {
  const corpo = op.body ? JSON.parse(op.body) : {};
  if (url === "/api/sessao") return resp({ ok: true, sessao: "teste" });
  if (url === "/api/estado") return resp({ ok: true, estado: "pronto", mensagem: "", pares: dados.pares });
  if (url === "/api/par" && op.method === "POST") { atual = corpo.id; chamadas = 0; return resp({ ok: true }, 202); }
  if (url === "/api/par") {
    chamadas += 1;
    const l = dados.leituras[String(atual)];
    if (!l) return resp({ ok: true, estado: "erro", mensagem: "Sem dados de exemplo para este par.", id: atual });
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
window.location.hash = "k=teste";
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
