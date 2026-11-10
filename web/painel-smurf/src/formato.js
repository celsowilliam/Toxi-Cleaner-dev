export function dataHora(iso) {
  if (!iso) return "—";
  const [d, h] = iso.split("T");
  const [a, m, dia] = d.split("-");
  return `${dia}/${m}/${a} ${h.slice(0, 5)}`;
}

export function inicioDoDia(deslocamentoDias = 0) {
  const d = new Date();
  d.setDate(d.getDate() + deslocamentoDias);
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T00:00`;
}

export function agora() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

export const emac = (steam) => `https://ac.gcsys.ws/panel/user/${steam}`;

// Data vinda do EMAC/GC: se vier em ISO, formata; se vier em outro formato, mostra como veio (nunca quebra).
export function quando(v) {
  if (!v) return "—";
  const s = String(v);
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(s) ? dataHora(s) : s;
}

const soDigitos = (v) => (/^\d+$/.test(String(v ?? "")) ? String(v) : null);
export const urlGc = (gc) => (soDigitos(gc) ? `https://gamersclub.com.br/player/${soDigitos(gc)}` : null);
export const urlAdminGc = (gc) => (soDigitos(gc) ? `https://gamersclub.com.br/admins/membros/view/${soDigitos(gc)}` : null);

export const mesCurto = (m) => {
  const [a, mes] = String(m).split("-");
  return mes ? `${mes}/${(a || "").slice(2)}` : String(m);
};

// Campos das punições/observações vêm como o servidor mandar: mostrar como texto, sem interpretar.
export function valorTexto(v) {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Sim" : "Não";
  if (typeof v === "object") return JSON.stringify(v);
  return quando(v);
}

export const rotuloCampo = (k) => {
  const t = String(k).replace(/_/g, " ").trim();
  return t.charAt(0).toUpperCase() + t.slice(1);
};

// Datas do cruzamento vêm em horário de Brasília, sem fuso. Aqui viram "tempo de parede" (nenhuma conversão para o fuso do
// navegador): serve para comparar e posicionar, nunca para mostrar como data do navegador.
export function msParede(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/.exec(String(iso || ""));
  return m ? Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0)) : null;
}
export const diaDe = (iso) => (msParede(iso) == null ? null : String(iso).slice(0, 10));
export const hhmm = (iso) => (msParede(iso) == null ? "—" : String(iso).slice(11, 16));
export const dataCurta = (dia) => { const [a, m, d] = String(dia).split("-"); return d ? `${d}/${m}/${a}` : String(dia); };
export function somarDia(dia, n) {
  const [a, m, d] = dia.split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, d + n)).toISOString().slice(0, 10);
}
