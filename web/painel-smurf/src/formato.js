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

// "Partidas por mês" pode chegar de dois jeitos: lista [{mes: "10/2026", partidas: 7}] (o servidor real) ou dicionário
// {"2026-10": 7} (o exemplo do contrato). Aqui vira sempre {"AAAA-MM": n}: ordena certo entre anos e nunca devolve
// objeto onde a tela espera número (isso derrubava a tela com o erro #31 do React).
function chaveMes(m) {
  const s = String(m ?? "").trim();
  const br = /^(\d{1,2})\/(\d{4})$/.exec(s);                 // MM/AAAA
  if (br) return `${br[2]}-${br[1].padStart(2, "0")}`;
  return /^\d{4}-\d{1,2}/.test(s) ? s.slice(0, 7) : s;       // AAAA-MM ou o que vier
}

export function mesesNormalizados(pm) {
  const saida = {};
  const somar = (mes, n) => {
    const v = Number(n);
    if (mes == null || mes === "" || !Number.isFinite(v)) return;
    const k = chaveMes(mes);
    saida[k] = (saida[k] || 0) + v;
  };
  if (Array.isArray(pm)) {
    for (const item of pm) {
      if (Array.isArray(item)) somar(item[0], item[1]);
      else if (item && typeof item === "object") somar(item.mes ?? item.month, item.partidas ?? item.total ?? item.n);
    }
  } else if (pm && typeof pm === "object") {
    for (const [mes, n] of Object.entries(pm)) somar(mes, n);
  }
  return saida;
}

// Os últimos `n` meses (o atual e os anteriores), do mais novo para o mais antigo, como "AAAA-MM". Mês sem partida aparece
// com zero: a lista é sempre a mesma janela (como no Garga), e não só os meses que o admin devolveu.
export function ultimosMeses(n = 3, hoje = new Date()) {
  const saida = [];
  for (let i = 0; i < n; i++) {
    const d = new Date(hoje.getFullYear(), hoje.getMonth() - i, 1);
    saida.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
  }
  return saida;
}

// "há 5 dias" a partir de uma data do EMAC/GC ('dd/mm/aaaa hh:mm' ou ISO). Sem data legível devolve null (a tela mostra
// só o texto original). `agora` entra para o teste.
export function haQuanto(texto, agora = new Date()) {
  const s = String(texto ?? "").trim();
  let d = null;
  let m = /^(\d{2})\/(\d{2})\/(\d{4})(?:\s+(\d{2}):(\d{2}))?/.exec(s);
  if (m) d = new Date(+m[3], +m[2] - 1, +m[1], +(m[4] || 0), +(m[5] || 0));
  else if (/^\d{4}-\d{2}-\d{2}/.test(s)) d = new Date(s);
  if (!d || Number.isNaN(d.getTime())) return null;
  const min = Math.floor((agora - d) / 60000);
  if (min < 0) return null;
  if (min < 2) return "agora";
  if (min < 60) return `há ${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return `há ${h} h`;
  const dias = Math.floor(h / 24);
  if (dias < 60) return dias === 1 ? "há 1 dia" : `há ${dias} dias`;
  const meses = Math.floor(dias / 30);
  return meses < 24 ? `há ${meses} meses` : `há ${Math.floor(dias / 365)} anos`;
}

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
