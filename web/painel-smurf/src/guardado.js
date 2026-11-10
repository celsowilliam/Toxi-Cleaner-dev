// O que sobrevive ao F5: só as datas/filtros da busca e a aba ativa. NUNCA dados de contas, pares ou entradas do Comparar.
// Tudo com try/catch: sem localStorage (janela privada, bloqueio) a página funciona igual, só não lembra.
const CHAVE = "painel_smurf_estado";
const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/;

export function lerGuardado() {
  try {
    const o = JSON.parse(window.localStorage.getItem(CHAVE) || "{}");
    const r = {};
    if (typeof o.desde === "string" && ISO.test(o.desde)) r.desde = o.desde;
    if (typeof o.ate === "string" && ISO.test(o.ate)) r.ate = o.ate;
    if (typeof o.hwid === "boolean") r.hwid = o.hwid;
    if (typeof o.ip === "boolean") r.ip = o.ip;
    if (o.aba === "pares" || o.aba === "comparar") r.aba = o.aba;
    return r;
  } catch { return {}; }
}

export function guardar({ filtros, aba }) {
  try {
    const o = { hwid: !!filtros.hwid, ip: !!filtros.ip, aba };
    if (ISO.test(filtros.desde)) o.desde = filtros.desde;
    if (ISO.test(filtros.ate)) o.ate = filtros.ate;
    window.localStorage.setItem(CHAVE, JSON.stringify(o));
  } catch { /* sem localStorage: segue sem lembrar */ }
}
