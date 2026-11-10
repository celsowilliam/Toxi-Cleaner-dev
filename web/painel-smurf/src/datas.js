import { msParede } from "./formato.js";

// Datas do filtro: o servidor recebe 'AAAA-MM-DDTHH:MM'; a tela mostra e aceita 'dd/mm/aaaa hh:mm'.
const p2 = (n) => String(n).padStart(2, "0");
const DIA_MS = 86400000;
export const MAX_DIAS = 31;

function montar(a, m, d, h, mi) {
  if (m < 1 || m > 12 || d < 1 || h > 23 || mi > 59) return null;
  const t = new Date(Date.UTC(a, m - 1, d));
  if (t.getUTCMonth() !== m - 1 || t.getUTCDate() !== d) return null;     // 31/02 e afins
  return `${a}-${p2(m)}-${p2(d)}T${p2(h)}:${p2(mi)}`;
}

// Aceita 'dd/mm/aaaa hh:mm', 'dd/mm hh:mm' (ano de hoje), 'dd/mm' (00:00), '18/09/2026 10h' e 'AAAA-MM-DDTHH:MM'.
export function lerDataHora(texto, anoPadrao = new Date().getFullYear()) {
  const t = String(texto ?? "").trim();
  let m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{1,2}):(\d{2})$/.exec(t);
  if (m) return montar(+m[1], +m[2], +m[3], +m[4], +m[5]);
  m = /^(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}|\d{2}))?(?:[ ,T]+(\d{1,2})(?:[:h](\d{2})?)?)?$/i.exec(t);
  if (!m) return null;
  const ano = m[3] ? (m[3].length === 2 ? 2000 + +m[3] : +m[3]) : anoPadrao;
  return montar(ano, +m[2], +m[1], m[4] ? +m[4] : 0, m[5] ? +m[5] : 0);
}

// Só vale o texto completo ('dd/mm/aaaa hh:mm'): digitar não pode "adivinhar" uma data pela metade.
export const lerCompleta = (texto) => (String(texto).length === 16 ? lerDataHora(texto) : null);

export function formatarBr(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(String(iso ?? ""));
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : "";
}

// Máscara: 181120261058 -> '18/11/2026 10:58', conforme os dígitos vão entrando.
export function mascara(digitos) {
  const d = String(digitos).replace(/\D/g, "").slice(0, 12);
  let s = d.slice(0, 2);
  if (d.length > 2) s += "/" + d.slice(2, 4);
  if (d.length > 4) s += "/" + d.slice(4, 8);
  if (d.length > 8) s += " " + d.slice(8, 10);
  if (d.length > 10) s += ":" + d.slice(10, 12);
  return s;
}

// '18/09/2026 00:00 até 19/09/2026 10:58' -> [desde, ate]; qualquer outra coisa -> null.
export function lerIntervalo(texto) {
  const partes = String(texto ?? "").trim().split(/\s+(?:até|ate|a|-|–|—)\s+/i);
  if (partes.length !== 2) return null;
  const a = lerDataHora(partes[0]), b = lerDataHora(partes[1]);
  return a && b ? [a, b] : null;
}

// '' quando está tudo certo; senão a frase para mostrar embaixo dos campos.
export function validarIntervalo(desde, ate) {
  const a = msParede(desde), b = msParede(ate);
  if (a == null || b == null) return "";
  if (b < a) return "O fim é antes do início.";
  if (b - a > MAX_DIAS * DIA_MS) return `O intervalo passa de ${MAX_DIAS} dias.`;
  return "";
}

export function isoLocal(d) {
  return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}`;
}

export const ATALHOS = [
  { rotulo: "Últimas 24 h", faixa: (n) => [isoLocal(new Date(n.getTime() - DIA_MS)), isoLocal(n)] },
  { rotulo: "Ontem", faixa: (n) => {
    const o = new Date(n.getFullYear(), n.getMonth(), n.getDate() - 1);
    return [isoLocal(o), isoLocal(new Date(o.getFullYear(), o.getMonth(), o.getDate(), 23, 59))];
  } },
  { rotulo: "Hoje", faixa: (n) => [isoLocal(new Date(n.getFullYear(), n.getMonth(), n.getDate())), isoLocal(n)] },
  { rotulo: "Últimos 3 dias", faixa: (n) => [isoLocal(new Date(n.getTime() - 3 * DIA_MS)), isoLocal(n)] },
];
